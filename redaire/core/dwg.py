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
"""
from __future__ import annotations

import glob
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


def convert(dwg: str, exe: str, outdir: Optional[str] = None) -> str:
    """Convierte el DWG a DXF con ``exe``. Devuelve la ruta del DXF. ValueError si falla."""
    if not os.path.isfile(dwg):
        raise ValueError(f"no encuentro el DWG «{dwg}»")
    if not exe or not os.path.isfile(exe):
        raise ValueError("no hay conversor de DWG a DXF.\n" + HOW_TO)
    outdir = outdir or tempfile.mkdtemp(prefix="redaire_dwg_")
    os.makedirs(outdir, exist_ok=True)
    base = os.path.splitext(os.path.basename(dwg))[0]
    target = os.path.join(outdir, base + ".dxf")
    if os.path.exists(target):
        os.remove(target)
    env = dict(os.environ)
    if is_oda(exe) and not sys.platform.startswith("win") and not env.get("DISPLAY"):
        env.setdefault("QT_QPA_PLATFORM", "offscreen")     # el ODA de Linux es una aplicación Qt
    try:
        r = subprocess.run(command(exe, dwg, outdir), capture_output=True, text=True, timeout=TIMEOUT_S, env=env)
    except subprocess.TimeoutExpired:
        raise ValueError(f"{label(exe)} no terminó en {TIMEOUT_S} s")
    except OSError as e:
        raise ValueError(f"no se pudo ejecutar {label(exe)}: {e}")
    if not os.path.exists(target):
        hits = glob.glob(os.path.join(outdir, "*.dxf"))
        if len(hits) == 1:
            target = hits[0]
        else:
            msg = (r.stderr or r.stdout or "").strip().splitlines()[-3:]
            raise ValueError(f"{label(exe)} no generó el DXF" + (": " + " ".join(msg) if msg else ""))
    return target
