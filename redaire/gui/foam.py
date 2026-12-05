# SPDX-License-Identifier: GPL-3.0-or-later
"""OpenFOAM para el barrido del aire, sin salir de RedAire: lo busca, lo instala (Windows) y da el comando para
ejecutar el Allrun de un caso.

Dónde lo busca, por orden:
  1. La carpeta guardada en las preferencias de RedAire (``FoamDir``), puesta al instalarlo desde RedAire.
  2. Windows: OpenFOAM de ESI para Windows (MinGW, el que instala RedAire) en %APPDATA%\\ESI-OpenCFD\\OpenFOAM\\v* o
     en C:\\Program Files\\ESI-OpenCFD\\OpenFOAM\\v*. Se ejecuta con su bash (msys64) y su etc/bashrc, igual que
     hace CfdOF con ese mismo OpenFOAM (runtime «MinGW»).
  3. Linux / macOS: ``simpleFoam`` en el PATH, o un etc/bashrc en las carpetas habituales (/usr/lib/openfoam,
     /opt/openfoam*, ~/OpenFOAM, /usr/share/openfoam).
  4. CfdOF, si está instalado y tiene OpenFOAM configurado (su ``makeRunCommand`` en el shell de Linux).

El caso de RedAire usa la sintaxis de OpenFOAM de ESI (v1912 en adelante; probado con v1912). El OpenFOAM de
la Foundation (blueCFD, el que CfdOF propone por defecto en Windows) cambia nombres de ficheros y del solver:
si es el único que hay, RedAire avisa y ofrece instalar el de ESI.
"""
from __future__ import annotations

import glob
import os
import platform
import shutil
import subprocess
import threading
from dataclasses import dataclass
from typing import Dict, List, Optional

import FreeCAD as App

PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"
WIN_VERSION = "v2212"          # la última versión para Windows que CfdOF da por buena (MAX_MINGW_VERSION)
WIN_URL = (f"https://sourceforge.net/projects/openfoam/files/{WIN_VERSION}/"
           f"OpenFOAM-{WIN_VERSION}-windows-mingw.exe/download")
LINUX_HELP = ("En Linux, instala OpenFOAM de ESI con el gestor de paquetes (Ubuntu/Debian: "
              "«sudo apt install openfoam», o los paquetes de openfoam.com) y vuelve a pulsar el botón.")


@dataclass
class Foam:
    kind: str                       # path | bashrc | mingw | cfdof
    root: str = ""                  # carpeta de instalación
    bashrc: str = ""                # etc/bashrc (ruta propia del sistema)
    label: str = ""                 # para el técnico
    foundation: bool = False        # OpenFOAM de la Foundation (no ESI)


def _param():
    try:
        return App.ParamGet(PARAMS)
    except Exception:
        return None


def saved_dir() -> str:
    p = _param()
    return p.GetString("FoamDir", "") if p is not None else ""


def save_dir(path: str) -> None:
    p = _param()
    if p is not None:
        p.SetString("FoamDir", path or "")


def _mingw(root: str) -> Optional[Foam]:
    """OpenFOAM de ESI para Windows (MinGW): <root>\\msys64\\usr\\bin\\bash.exe y
    <root>\\msys64\\home\\ofuser\\OpenFOAM\\OpenFOAM-v*\\etc\\bashrc."""
    bash = os.path.join(root, "msys64", "usr", "bin", "bash.exe")
    rcs = sorted(glob.glob(os.path.join(root, "msys64", "home", "ofuser", "OpenFOAM", "OpenFOAM-v*", "etc",
                                        "bashrc")))
    if os.path.exists(bash) and rcs:
        return Foam("mingw", root, rcs[-1], f"OpenFOAM {os.path.basename(os.path.dirname(os.path.dirname(rcs[-1])))}"
                    " para Windows")
    return None


def _unix_bashrc(path: str) -> Optional[Foam]:
    rc = path if path.endswith("bashrc") else os.path.join(path, "etc", "bashrc")
    if os.path.exists(rc):
        root = os.path.dirname(os.path.dirname(rc))
        return Foam("bashrc", root, rc, f"OpenFOAM ({root})", is_foundation(rc))
    return None


def is_foundation(bashrc: str) -> bool:
    """OpenFOAM de la Foundation: su etc/bashrc pone WM_PROJECT_VERSION sin «v» (12, dev); el de ESI, v2212..."""
    import re
    try:
        txt = open(bashrc, encoding="utf-8", errors="replace").read()
    except OSError:
        return False
    m = re.search(r"WM_PROJECT_VERSION=([^\s;]+)", txt)
    return bool(m) and not m.group(1).lstrip("\"'").startswith("v")


def find() -> Optional[Foam]:
    """El OpenFOAM con el que se lanzará el caso, o None."""
    saved = saved_dir()
    win = platform.system() == "Windows"
    if saved:
        f = _mingw(saved) if win else _unix_bashrc(saved)
        if f:
            return f
    if win:
        bases = [os.path.join(os.environ.get("APPDATA", ""), "ESI-OpenCFD", "OpenFOAM", "v*"),
                 os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "ESI-OpenCFD", "OpenFOAM", "v*")]
        for b in bases:
            for root in sorted(glob.glob(b), reverse=True):
                f = _mingw(root)
                if f:
                    return f
    else:
        on_path = bool(shutil.which("simpleFoam") and shutil.which("snappyHexMesh"))
        if on_path and os.environ.get("WM_PROJECT_DIR"):          # entorno de OpenFOAM ya cargado
            return Foam("path", label="OpenFOAM del sistema")
        pats = ["/usr/lib/openfoam/openfoam*/etc/bashrc", "/opt/openfoam*/etc/bashrc",
                os.path.expanduser("~/openfoam/OpenFOAM-v*/etc/bashrc"),
                os.path.expanduser("~/OpenFOAM/OpenFOAM-*/etc/bashrc"), "/usr/share/openfoam/etc/bashrc"]
        for pat in pats:
            for rc in sorted(glob.glob(pat), reverse=True):
                f = _unix_bashrc(rc)
                if f:
                    return f
        if on_path:
            return Foam("path", label="OpenFOAM del sistema")
    cf = _cfdof()
    return cf


def _cfdof_tools():
    for mod in ("CfdOF.CfdTools", "CfdTools"):
        try:
            return __import__(mod, fromlist=["makeRunCommand"])
        except Exception:
            continue
    return None


def _cfdof() -> Optional[Foam]:
    tools = _cfdof_tools()
    if tools is None:
        return None
    try:
        d = tools.getFoamDir()
        rt = tools.getFoamRuntime()
    except Exception:
        return None
    if not d and rt != "PosixDocker":
        return None
    return Foam("cfdof", d or "", "", f"OpenFOAM de CfdOF ({rt})", foundation=rt.startswith("BlueCFD"))


def _msys_path(p: str) -> str:
    """C:\\a\\b → /c/a/b (bash de msys)."""
    drive, tail = os.path.splitdrive(os.path.abspath(p))
    return "/" + drive[:-1].lower() + tail.replace("\\", "/") if drive else tail.replace("\\", "/")


def command(foam: Foam, case: str):
    """(cmd, env) para ejecutar ``sh Allrun`` en la carpeta del caso."""
    if foam.kind == "path":
        return ["sh", "Allrun"], None
    if foam.kind == "bashrc":
        return ["bash", "-c", f'source "{foam.bashrc}" >/dev/null 2>&1; cd "{case}" && sh Allrun'], None
    if foam.kind == "mingw":
        bash = os.path.join(foam.root, "msys64", "usr", "bin", "bash.exe")
        rc = "$HOME/OpenFOAM/" + os.path.basename(os.path.dirname(os.path.dirname(foam.bashrc))) + "/etc/bashrc"
        script = (f"source {rc} >/dev/null 2>&1; "
                  "export PATH=$FOAM_LIBBIN/msmpi:$FOAM_LIBBIN:"
                  "$WM_THIRD_PARTY_DIR/platforms/linux64MingwDPInt32/lib:$PATH; "
                  f'cd "{_msys_path(case)}" && sh Allrun')
        env = dict(os.environ, MSYSTEM="MSYS", USERNAME="ofuser", USER="ofuser", HOME="/home/ofuser")
        return [bash, "--login", "-O", "expand_aliases", "-c", script], env
    tools = _cfdof_tools()
    cmd = tools.makeRunCommand("sh Allrun", case, source_env=True, linux_shell=True)
    env = tools.getRunEnvironment(True) if hasattr(tools, "getRunEnvironment") else None
    return cmd, (dict(os.environ, **env) if env else None)


def start(foam: Foam, case: str, log_name: str = "log.Allrun") -> subprocess.Popen:
    """Lanza el Allrun en segundo plano, sin ventana de consola en Windows."""
    cmd, env = command(foam, case)
    log = open(os.path.join(case, log_name), "w")
    kw = {}
    if platform.system() == "Windows":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return subprocess.Popen(cmd, cwd=case, env=env, stdout=log, stderr=subprocess.STDOUT, **kw)


def stop(p: subprocess.Popen) -> None:
    """Para el cálculo y todo lo que cuelga de él (bash → snappyHexMesh / simpleFoam)."""
    if p is None or p.poll() is not None:
        return
    try:
        if platform.system() == "Windows":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
        else:
            p.terminate()
    except Exception:
        try:
            p.kill()
        except Exception:
            pass


# ------------------------------------------------------------------ instalación (Windows)
def can_install() -> bool:
    """RedAire instala OpenFOAM solo en Windows (en Linux va por el gestor de paquetes, con permisos)."""
    return platform.system() == "Windows"


class Download:
    """Descarga en un hilo, con avance para la barra de progreso de RedAire."""

    def __init__(self, url: str = WIN_URL, dest: Optional[str] = None):
        import tempfile
        self.url = url
        self.dest = dest or os.path.join(tempfile.gettempdir(), f"OpenFOAM-{WIN_VERSION}-windows-mingw.exe")
        self.done = 0
        self.total = 0
        self.error = ""
        self.finished = False
        self.cancel = False
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def _run(self):
        import urllib.request
        try:
            req = urllib.request.Request(self.url, headers={"User-Agent": "RedAire"})
            with urllib.request.urlopen(req, timeout=60) as r, open(self.dest + ".part", "wb") as f:
                self.total = int(r.headers.get("Content-Length", 0) or 0)
                while not self.cancel:
                    b = r.read(1 << 16)
                    if not b:
                        break
                    f.write(b)
                    self.done += len(b)
            if self.cancel:
                self.error = "Descarga cancelada"
            else:
                if os.path.exists(self.dest):
                    os.remove(self.dest)
                os.replace(self.dest + ".part", self.dest)
        except Exception as e:  # sin red, proxy...
            self.error = f"No se pudo descargar OpenFOAM: {e}"
        self.finished = True

    def text(self) -> str:
        mb = self.done / 1048576
        return (f"Descargando OpenFOAM {WIN_VERSION}: {mb:.0f} de {self.total / 1048576:.0f} MB" if self.total
                else f"Descargando OpenFOAM {WIN_VERSION}: {mb:.0f} MB")


def run_installer(path: str) -> None:
    """Abre el instalador de OpenFOAM (el técnico acepta las opciones por defecto: carpeta de usuario, sin
    permisos de administrador)."""
    if platform.system() == "Windows":
        os.startfile(path)  # noqa: S606  (instalador descargado por RedAire)
    else:
        subprocess.Popen([path])


def status_lines(foam: Optional[Foam]) -> List[str]:
    """Estado para el cuadro de RedAire."""
    if foam is None:
        if platform.system() == "Windows":
            return ["No hay OpenFOAM en este ordenador.",
                    f"RedAire puede descargar e instalar OpenFOAM {WIN_VERSION} para Windows (ESI, unos 400 MB). "
                    "En el instalador deja las opciones por defecto; no hace falta ser administrador."]
        return ["No hay OpenFOAM en este ordenador.", LINUX_HELP]
    out = [f"OpenFOAM listo: {foam.label}."]
    if foam.foundation:
        out.append("Es el OpenFOAM de la Foundation (p. ej. blueCFD de CfdOF): el caso de RedAire es para el de "
                   "ESI y puede fallar. Mejor instala el de ESI desde aquí.")
    return out


def env_info() -> Dict[str, str]:
    return {"system": platform.system(), "saved": saved_dir()}
