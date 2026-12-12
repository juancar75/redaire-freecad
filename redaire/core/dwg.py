# SPDX-License-Identifier: GPL-3.0-or-later
"""Planos DWG como plantilla: se pasan a DXF con un conversor instalado en el equipo y se leen con core/dxf.py.

El formato DWG es cerrado: RedAire no lo lee directamente. Usa, por este orden, el primero que encuentre:
  1. el conversor que el técnico haya elegido en RedAire (ruta guardada);
  2. el **ODA File Converter** que FreeCAD ya tenga configurado (Preferencias → Importar/Exportar → DWG);
  3. el **ODA File Converter** en su carpeta habitual (Windows, macOS, Linux) o en el PATH (gratuito, de la
     Open Design Alliance: https://www.opendesign.com/guestfiles/oda_file_converter);
  4. ``dwg2dxf`` de **LibreDWG** (libre, GPL) en el PATH.
Si no hay ninguno, el técnico puede guardar el plano como DXF desde GstarCAD o AutoCAD («Guardar como» → DXF)
o instalar el ODA File Converter; RedAire se lo explica y no supone nada.

Sin FreeCAD: la ruta que FreeCAD tenga configurada se pasa como argumento.

El DXF convertido se guarda en una caché (carpeta ``redaire_dwg`` de los temporales) por ruta, tamaño y fecha del
DWG y conversor: cambiar de planta, contar plazas o pinchar dentro no vuelve a convertir el plano, y solo se
guardan los :data:`CACHE_MAX` últimos (cada DXF de un garaje real pesa 20-40 MB).
"""
from __future__ import annotations

import glob
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from typing import List, Optional

ODA_URL = "https://www.opendesign.com/guestfiles/oda_file_converter"
LIBREDWG_URL = "https://www.gnu.org/software/libredwg/"
TIMEOUT_S = 300
ODA_VERSION = "ACAD2018"        # versión del DXF que pide al ODA (la lee core/dxf.py)
CACHE_MAX = 8                   # DXF convertidos que se guardan (los más recientes)

HOW_TO = ("Para cargar un DWG, RedAire necesita un conversor a DXF en tu equipo:\n"
          f"  · ODA File Converter (gratuito): {ODA_URL}\n"
          "    Instálalo y pulsa «Buscar el conversor…» (o ponlo en FreeCAD: Preferencias → Importar/Exportar → DWG).\n"
          "  · o, desde GstarCAD o AutoCAD: «Guardar como» → tipo «DXF» (AutoCAD 2018 DXF o anterior) y carga el DXF.")


def _oda_globs() -> List[str]:
    if sys.platform.startswith("win"):
        roots = [os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")]
        return [os.path.join(r, "ODA", "ODAFileConverter*", "ODAFileConverter.exe") for r in roots if r]
    if sys.platform == "darwin":
        return ["/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter"]
    return ["/usr/bin/ODAFileConverter", "/usr/local/bin/ODAFileConverter", "/opt/ODAFileConverter*/ODAFileConverter*"]


def is_oda(exe: str) -> bool:
    """¿Es el ODA File Converter (por el nombre del ejecutable)?"""
    return "odafileconverter" in os.path.basename(exe or "").lower().replace(" ", "")


def candidates(chosen: str = "", freecad_oda: str = "") -> List[str]:
    """Conversores encontrados, en orden de preferencia (rutas existentes, sin repetir)."""
    out: List[str] = []

    def add(p):
        if p and os.path.isfile(p) and p not in out:
            out.append(p)

    add(chosen)
    add(freecad_oda)
    for g in _oda_globs():
        for p in sorted(glob.glob(g), reverse=True):     # la versión más nueva primero
            add(p)
    for name in ("ODAFileConverter", "dwg2dxf"):
        add(shutil.which(name) or "")
    return out


def find(chosen: str = "", freecad_oda: str = "") -> Optional[str]:
    """Primer conversor disponible o None."""
    c = candidates(chosen, freecad_oda)
    return c[0] if c else None


def label(exe: str) -> str:
    """Nombre legible del conversor."""
    return "ODA File Converter" if is_oda(exe) else ("LibreDWG dwg2dxf" if "dwg2dxf" in os.path.basename(exe)
                                                     else os.path.basename(exe))


def command(exe: str, dwg: str, outdir: str) -> List[str]:
    """Orden para convertir ``dwg`` a DXF en ``outdir``.

    ODA File Converter: ``ODAFileConverter <carpeta entrada> <carpeta salida> <versión> DXF <recursivo 0>
    <auditar 1> <filtro>``. dwg2dxf: ``dwg2dxf -y -o <salida.dxf> <entrada.dwg>``."""
    base = os.path.splitext(os.path.basename(dwg))[0]
    if is_oda(exe):
        return [exe, os.path.dirname(os.path.abspath(dwg)), outdir, ODA_VERSION, "DXF", "0", "1",
                os.path.basename(dwg)]
    return [exe, "-y", "-o", os.path.join(outdir, base + ".dxf"), dwg]


def cache_root() -> str:
    """Carpeta de la caché de DXF convertidos."""
    return os.path.join(tempfile.gettempdir(), "redaire_dwg")


def cache_dir(dwg: str, exe: str) -> str:
    """Carpeta de la caché para este DWG (ruta, tamaño y fecha) y este conversor."""
    st = os.stat(dwg)
    key = f"{os.path.abspath(dwg)}|{st.st_size}|{st.st_mtime_ns}|{os.path.abspath(exe)}"
    return os.path.join(cache_root(), hashlib.sha1(key.encode("utf-8")).hexdigest()[:16])


def _prune(keep: str, n: int = CACHE_MAX) -> None:
    """Borra de la caché lo más antiguo, salvo ``keep``, hasta dejar ``n`` carpetas."""
    root = cache_root()
    try:
        dirs = [os.path.join(root, x) for x in os.listdir(root)]
    except OSError:
        return
    dirs = sorted((d for d in dirs if os.path.isdir(d) and d != keep), key=os.path.getmtime, reverse=True)
    for d in dirs[max(0, n - 1):]:
        shutil.rmtree(d, ignore_errors=True)


def convert(dwg: str, exe: str, outdir: Optional[str] = None) -> str:
    """Convierte el DWG a DXF con ``exe``. Devuelve la ruta del DXF. ValueError si falla.

    Sin ``outdir``, usa la caché: si el mismo DWG (sin cambios) ya se convirtió con ese conversor, devuelve ese
    DXF sin volver a convertir."""
    if not os.path.isfile(dwg):
        raise ValueError(f"no encuentro el DWG «{dwg}»")
    if not exe or not os.path.isfile(exe):
        raise ValueError("no hay conversor de DWG a DXF.\n" + HOW_TO)
    base = os.path.splitext(os.path.basename(dwg))[0]
    cached = not outdir
    if cached:
        outdir = cache_dir(dwg, exe)
        hit = os.path.join(outdir, base + ".dxf")
        if os.path.isfile(hit) and os.path.getsize(hit) > 0:
            os.utime(outdir)                      # recién usado: lo último que se borra
            return hit
        _prune(outdir)
    os.makedirs(outdir, exist_ok=True)
    target = os.path.join(outdir, base + ".dxf")
    if os.path.exists(target):
        os.remove(target)
    env = dict(os.environ)
    if is_oda(exe) and not sys.platform.startswith("win") and not env.get("DISPLAY"):
        env.setdefault("QT_QPA_PLATFORM", "offscreen")     # el ODA de Linux es una aplicación Qt
    try:
        try:
            r = subprocess.run(command(exe, dwg, outdir), capture_output=True, text=True, timeout=TIMEOUT_S,
                               env=env)
        except subprocess.TimeoutExpired:
            raise ValueError(f"{label(exe)} no terminó en {TIMEOUT_S} s")
        except OSError as e:
            raise ValueError(f"no se pudo ejecutar {label(exe)}: {e}")
        if not os.path.exists(target):
            hits = glob.glob(os.path.join(outdir, "*.dxf"))
            if len(hits) == 1 and not cached:
                target = hits[0]
            elif len(hits) == 1:
                os.replace(hits[0], target)     # en la caché, con el nombre que se busca la próxima vez
            else:
                msg = (r.stderr or r.stdout or "").strip().splitlines()[-3:]
                raise ValueError(f"{label(exe)} no generó el DXF" + (": " + " ".join(msg) if msg else ""))
    except ValueError:
        if cached:                              # nada a medias en la caché
            shutil.rmtree(outdir, ignore_errors=True)
        raise
    return target
