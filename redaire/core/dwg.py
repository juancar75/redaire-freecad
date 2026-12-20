# SPDX-License-Identifier: GPL-3.0-or-later
"""Planos DWG como plantilla: se pasan a DXF con un conversor y se leen con core/dxf.py.

Usa, por este orden, el primero que encuentre:
  1. el conversor que el técnico haya elegido en RedAire (ruta guardada);
  2. el **conversor de RedAire** (``redaire-dwg2dxf``, en Rust con la librería acadrust, MPL-2.0; código en
     tools/redaire-dwg2dxf). No hace falta instalar nada: se descarga con un clic la primera vez desde las
     versiones de GitHub (:func:`download_own`) y se guarda fuera de la carpeta del banco de trabajo
     (:func:`data_dir`), para que «Buscar actualizaciones» no lo borre;
  3. el **ODA File Converter** que FreeCAD ya tenga configurado (Preferencias → Importar/Exportar → DWG);
  4. el **ODA File Converter** en su carpeta habitual (Windows, macOS, Linux) o en el PATH (gratuito, de la
     Open Design Alliance: https://www.opendesign.com/guestfiles/oda_file_converter);
  5. ``dwg2dxf`` de **LibreDWG** (libre, GPL) en el PATH.
Si no hay ninguno, RedAire ofrece descargar el suyo; si no hay red, el técnico puede guardar el plano como DXF
desde GstarCAD o AutoCAD («Guardar como» → DXF) o instalar el ODA File Converter. RedAire se lo explica y no
supone nada.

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
import urllib.request
from typing import List, Optional

ODA_URL = "https://www.opendesign.com/guestfiles/oda_file_converter"
LIBREDWG_URL = "https://www.gnu.org/software/libredwg/"
TIMEOUT_S = 300
ODA_VERSION = "ACAD2018"        # versión del DXF que pide al ODA (la lee core/dxf.py)
REPO = "juancar75/redaire-freecad"
OWN_NAME = "redaire-dwg2dxf"
OWN_VERSION = "1.0.0"           # la de tools/redaire-dwg2dxf/Cargo.toml (una prueba lo comprueba)
OWN_TAG = f"conversor-dwg-{OWN_VERSION}"   # versión de GitHub con los ejecutables (workflow conversor-dwg.yml)
CACHE_MAX = 8                   # DXF convertidos que se guardan (los más recientes)

HOW_TO = ("Para cargar un DWG, RedAire necesita un conversor a DXF en tu equipo:\n"
          "  · el conversor de RedAire (recomendado): se descarga una sola vez con un clic, sin instalar nada;\n"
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


def platform_tag() -> str:
    """Sistema y procesador, como en el nombre de los ejecutables publicados (``windows-x86_64``…)."""
    import platform
    m = platform.machine().lower()
    arch = "arm64" if m in ("arm64", "aarch64") else "x86_64"
    if sys.platform.startswith("win"):
        return "windows-x86_64"
    if sys.platform == "darwin":
        return "macos-" + arch
    return "linux-" + arch


def _exe_suffix() -> str:
    return ".exe" if sys.platform.startswith("win") else ""


def data_dir() -> str:
    """Carpeta de RedAire fuera del banco de trabajo para sus programas (no la toca «Buscar actualizaciones»)."""
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    elif sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "RedAire", "bin")


def own_path() -> str:
    """Dónde está (o estará) el conversor de RedAire de esta versión."""
    return os.path.join(data_dir(), f"{OWN_NAME}-{OWN_VERSION}{_exe_suffix()}")


def asset_name(tag: str = "") -> str:
    """Nombre del ejecutable publicado en GitHub para este equipo."""
    return f"{OWN_NAME}-{tag or platform_tag()}{'.exe' if (tag or platform_tag()).startswith('windows') else ''}"


def own_url(tag: str = "") -> str:
    """Dirección de descarga del conversor de RedAire (versión pública de GitHub, sin token)."""
    return f"https://github.com/{REPO}/releases/download/{OWN_TAG}/{asset_name(tag)}"


def download_own(url: str = "", dest: str = "", timeout: float = 120.0) -> str:
    """Descarga el conversor de RedAire, comprueba que arranca (``--version``) y lo deja en :func:`own_path`.
    Devuelve su ruta. ValueError (con la explicación para el técnico) si no se puede."""
    url = url or own_url()
    dest = dest or own_path()
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".descarga"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "RedAire-FreeCAD"})
        with urllib.request.urlopen(req, timeout=timeout) as r, open(part, "wb") as fh:
            shutil.copyfileobj(r, fh)
    except Exception as e:
        _rm(part)
        raise ValueError(f"no se pudo descargar el conversor de RedAire ({e}).\n" + HOW_TO)
    if not sys.platform.startswith("win"):
        os.chmod(part, 0o755)
    try:
        r = subprocess.run([part, "--version"], capture_output=True, text=True, timeout=30)
        ok = r.returncode == 0 and OWN_NAME in r.stdout
    except OSError:
        ok = False
    if not ok:
        _rm(part)
        raise ValueError("el conversor de RedAire descargado no arranca en este equipo.\n" + HOW_TO)
    os.replace(part, dest)
    return dest


def older_own() -> List[str]:
    """Conversores de RedAire de otras versiones que quedan en :func:`data_dir` (el más nuevo primero)."""
    try:
        names = os.listdir(data_dir())
    except OSError:
        return []
    mine = os.path.basename(own_path())
    out = [os.path.join(data_dir(), n) for n in names
           if n.startswith(OWN_NAME + "-") and n != mine and not n.endswith(".descarga")]
    return sorted(out, key=os.path.getmtime, reverse=True)


def update_own(download=None) -> tuple:
    """Si hay un conversor de RedAire de otra versión y falta el de esta, trae el nuevo y borra los viejos.
    Devuelve (ruta o "", mensaje para el técnico o ""). Si no se puede descargar, sigue con el viejo y lo dice."""
    if os.path.isfile(own_path()):
        return own_path(), ""
    old = older_own()
    if not old:
        return "", ""
    try:
        exe = (download or download_own)()
    except ValueError as e:
        return old[0], (f"Hay una versión nueva del conversor de DWG de RedAire ({OWN_VERSION}), pero no se pudo "
                        f"descargar ({str(e).splitlines()[0]}); sigo con la que tenías.")
    for o in old:
        _rm(o)
    return exe, f"Conversor de DWG de RedAire actualizado a la versión {OWN_VERSION}."


def _rm(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def is_own(exe: str) -> bool:
    """¿Es el conversor de RedAire?"""
    return os.path.basename(exe or "").lower().startswith(OWN_NAME)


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
    add(own_path())
    for o in older_own():          # uno de otra versión, mejor que nada (update_own lo renueva)
        add(o)
    add(freecad_oda)
    for g in _oda_globs():
        for p in sorted(glob.glob(g), reverse=True):     # la versión más nueva primero
            add(p)
    for name in (OWN_NAME, "ODAFileConverter", "dwg2dxf"):
        add(shutil.which(name) or "")
    return out


def find(chosen: str = "", freecad_oda: str = "") -> Optional[str]:
    """Primer conversor disponible o None."""
    c = candidates(chosen, freecad_oda)
    return c[0] if c else None


def label(exe: str) -> str:
    """Nombre legible del conversor."""
    if is_own(exe):
        return "conversor de RedAire"
    return "ODA File Converter" if is_oda(exe) else ("LibreDWG dwg2dxf" if "dwg2dxf" in os.path.basename(exe)
                                                     else os.path.basename(exe))


def command(exe: str, dwg: str, outdir: str) -> List[str]:
    """Orden para convertir ``dwg`` a DXF en ``outdir``.

    Conversor de RedAire: ``redaire-dwg2dxf <entrada.dwg> <salida.dxf>``. ODA File Converter: ``ODAFileConverter <carpeta entrada> <carpeta salida> <versión> DXF <recursivo 0>
    <auditar 1> <filtro>``. dwg2dxf: ``dwg2dxf -y -o <salida.dxf> <entrada.dwg>``."""
    base = os.path.splitext(os.path.basename(dwg))[0]
    if is_own(exe):
        return [exe, dwg, os.path.join(outdir, base + ".dxf")]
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
