# SPDX-License-Identifier: GPL-3.0-or-later
"""Instalador de RedIFC (RedAire y RedAgua) para FreeCAD (Windows; también funciona en Linux/macOS).

Se compila con PyInstaller a ``Instalar_RedIFC.exe`` (ver .github/workflows/instalador.yml).
Lleva dentro una copia del banco de trabajo y la copia en la carpeta ``Mod`` de usuario
de FreeCAD. Si ya hay una versión, guarda antes una copia de seguridad.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import sys
import time

NOMBRE = "RedIFC"        # el conjunto: RedAire y RedAgua
APP = "RedAire"          # carpeta en Mod: no se cambia, para sustituir la instalación anterior y no duplicarla
DOWNLOAD_FREECAD = "https://www.freecad.org/downloads.php"


# ----------------------------------------------------------------- datos empaquetados
def payload_dir() -> str:
    """Carpeta con el banco de trabajo (dentro del .exe o junto al script)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "RedAire")
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def payload_version(src: str) -> str:
    """Versión (<version> de package.xml) de una carpeta RedAire; '?' si no se puede leer."""
    try:
        with open(os.path.join(src, "package.xml"), encoding="utf-8") as f:
            m = re.search(r"<version>\s*([^<\s]+)\s*</version>", f.read())
            return m.group(1) if m else "?"
    except OSError:
        return "?"


# ----------------------------------------------------------------- FreeCAD
def freecad_user_dirs(home: str = None, appdata: str = None) -> list:
    """Carpetas de usuario de FreeCAD existentes (1.0: FreeCAD/; 1.1+: FreeCAD/v1-1/...)."""
    roots = []
    if sys.platform.startswith("win") or appdata:
        appdata = appdata or os.environ.get("APPDATA", "")
        if appdata:
            roots.append(os.path.join(appdata, "FreeCAD"))
    else:
        home = home or os.path.expanduser("~")
        roots += [os.path.join(home, ".local", "share", "FreeCAD"), os.path.join(home, ".FreeCAD"),
                  os.path.join(home, "Library", "Application Support", "FreeCAD")]
    out = []
    for r in roots:
        if not os.path.isdir(r):
            continue
        versioned = sorted(d for d in glob.glob(os.path.join(r, "v*")) if os.path.isdir(d))
        out += versioned or [r]
    return out


def freecad_installed() -> bool:
    """True si se encuentra un FreeCAD instalado (Program Files / LOCALAPPDATA o PATH)."""
    if not sys.platform.startswith("win"):
        return bool(shutil.which("freecad") or shutil.which("FreeCAD"))
    pats = [os.path.join(os.environ.get(v, ""), "FreeCAD*", "bin", "FreeCAD.exe")
            for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    return any(glob.glob(p) for p in pats if p)


# ----------------------------------------------------------------- instalar
SKIP = {".git", ".github", "tests", "installer", "__pycache__", "dist", "build"}


def install(src: str, user_dir: str, backup_root: str = None) -> tuple:
    """Copia el banco en <user_dir>/Mod/RedAire. Devuelve (destino, copia_de_seguridad|None)."""
    mod = os.path.join(user_dir, "Mod")
    dest = os.path.join(mod, APP)
    os.makedirs(mod, exist_ok=True)
    backup = None
    if os.path.exists(dest):
        if os.path.exists(os.path.join(dest, ".git")):
            raise RuntimeError(f"{dest} es un clon de git: actualízalo con git pull / GitHub Desktop.")
        backup_root = backup_root or os.path.join(user_dir, "RedAire_copias")
        os.makedirs(backup_root, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = shutil.make_archive(os.path.join(backup_root, f"RedAire_{payload_version(dest)}_{stamp}"),
                                     "zip", dest)
        shutil.rmtree(dest)
    shutil.copytree(src, dest, ignore=lambda d, names: [n for n in names if n in SKIP or n.endswith(".pyc")])
    return dest, backup


def uninstall(user_dir: str) -> bool:
    """Borra <user_dir>/Mod/RedAire (nunca si es un clon de git). True si borró algo."""
    dest = os.path.join(user_dir, "Mod", APP)
    if os.path.isdir(dest) and not os.path.exists(os.path.join(dest, ".git")):
        shutil.rmtree(dest)
        return True
    return False


# ----------------------------------------------------------------- interfaz
def run_gui():
    """Ventana Tkinter del instalador: elegir carpeta de FreeCAD, Instalar o Desinstalar."""
    import tkinter as tk
    from tkinter import messagebox, ttk

    src = payload_dir()
    ver = payload_version(src)
    dirs = freecad_user_dirs()

    root = tk.Tk()
    root.title(f"Instalar {NOMBRE} {ver}")
    root.resizable(False, False)
    frm = ttk.Frame(root, padding=16)
    frm.grid()
    ttk.Label(frm, text=f"{NOMBRE} {ver} — RedAire y RedAgua para FreeCAD",
              font=("Segoe UI", 11, "bold")).grid(column=0, row=0, columnspan=2, sticky="w")

    if not freecad_installed():
        ttk.Label(frm, foreground="#b00",
                  text="No encuentro FreeCAD instalado. Instala FreeCAD 1.0 o superior\n"
                       f"({DOWNLOAD_FREECAD}), ábrelo una vez y vuelve a ejecutar este instalador.") \
            .grid(column=0, row=1, columnspan=2, sticky="w", pady=(8, 0))

    ttk.Label(frm, text="Carpeta de usuario de FreeCAD:").grid(column=0, row=2, sticky="w", pady=(12, 2))
    choice = tk.StringVar(value=dirs[-1] if dirs else "")
    combo = ttk.Combobox(frm, textvariable=choice, values=dirs, width=60)
    combo.grid(column=0, row=3, columnspan=2, sticky="we")
    if not dirs:
        ttk.Label(frm, text="(No hay ninguna: abre FreeCAD una vez para que la cree,\n"
                            "o escribe la ruta, p. ej. %APPDATA%\\FreeCAD)").grid(column=0, row=4, sticky="w")

    def do_install():
        """Botón Instalar: copia el banco y muestra destino y copia de seguridad."""
        d = os.path.expandvars(choice.get().strip())
        if not d:
            messagebox.showwarning(NOMBRE, "Indica la carpeta de usuario de FreeCAD.")
            return
        try:
            dest, backup = install(src, d)
        except Exception as e:  # mostrar cualquier fallo al usuario
            messagebox.showerror(NOMBRE, f"No se pudo instalar:\n\n{e}")
            return
        msg = f"{NOMBRE} {ver} instalado en:\n{dest}\n\n"
        if backup:
            msg += f"Copia de la versión anterior:\n{backup}\n\n"
        msg += ("Abre (o reinicia) FreeCAD y elige RedAire Conductos o RedAgua.\n"
                "Las siguientes versiones: menú RedAire → Buscar actualizaciones.")
        messagebox.showinfo(NOMBRE, msg)
        root.destroy()

    def do_uninstall():
        """Botón Desinstalar: pide confirmación y quita RedIFC de la carpeta elegida."""
        d = os.path.expandvars(choice.get().strip())
        if d and messagebox.askyesno(NOMBRE, f"¿Quitar {NOMBRE} (RedAire y RedAgua) de\n{d}?"):
            ok = uninstall(d)
            messagebox.showinfo(NOMBRE, f"{NOMBRE} desinstalado." if ok else "No estaba instalado ahí.")

    btns = ttk.Frame(frm)
    btns.grid(column=0, row=5, columnspan=2, sticky="e", pady=(16, 0))
    ttk.Button(btns, text="Desinstalar", command=do_uninstall).grid(column=0, row=0, padx=4)
    ttk.Button(btns, text="Instalar", command=do_install).grid(column=1, row=0, padx=4)
    root.mainloop()


def run_cli(args):
    """Modo consola (--cli [carpeta]): instala sin ventana; útil para scripts y pruebas."""
    src = payload_dir()
    dirs = [args[1]] if len(args) > 1 else freecad_user_dirs()
    if not dirs:
        print("No encuentro la carpeta de usuario de FreeCAD. Uso: instalar_redaire.py --cli <carpeta>")
        return 1
    dest, backup = install(src, dirs[-1])
    print(f"{NOMBRE} {payload_version(src)} instalado en {dest}" + (f" (copia: {backup})" if backup else ""))
    return 0


if __name__ == "__main__":
    if "--cli" in sys.argv:
        sys.exit(run_cli([a for a in sys.argv if a != "--cli"]))
    run_gui()
