# SPDX-License-Identifier: GPL-3.0-or-later
"""Ayuda, versión y actualización desde GitHub."""
from __future__ import annotations

import os
import zipfile
import threading

import FreeCAD as App
import FreeCADGui as Gui

from .. import CONJUNTO, __version__, updater
from .qt import QtCore, QtWidgets

HELP_FILE = os.path.join(updater.install_root(), "HELP.md")
SHEET_FILE = os.path.join(updater.install_root(), "HOJA_AYUDA.md")
PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"
REPO_URL = f"https://github.com/{updater.REPO}"


# ----------------------------------------------------------------- token
def _params():
    """Grupo de preferencias de FreeCAD de RedAire (None fuera de FreeCAD)."""
    try:
        return App.ParamGet(PARAMS)
    except Exception:
        return None


def get_token() -> str:
    """Token de GitHub guardado en las preferencias ('' si no hay)."""
    p = _params()
    return p.GetString("GitHubToken", "") if p else ""


def set_token(tok: str):
    """Guarda el token de GitHub en las preferencias de FreeCAD."""
    p = _params()
    if p:
        p.SetString("GitHubToken", tok.strip())


TOKEN_URL = "https://github.com/settings/personal-access-tokens/new"


def ask_token(parent=None, why: str = "") -> str:
    """Pide el token al usuario (campo oculto), lo guarda y lo devuelve ('' si cancela).

    El token lo crea y lo pega el usuario; RedAire solo lo guarda en las preferencias de FreeCAD."""
    tok, ok = QtWidgets.QInputDialog.getText(
        parent or Gui.getMainWindow(), f"{CONJUNTO} · token de GitHub",
        (why + "\n\n" if why else "") +
        "Pega un token de GitHub de solo lectura. Créalo en\n" + TOKEN_URL + "\n"
        f"Repository access: Only select repositories → {updater.REPO_NAME}\n"
        "Permissions → Contents: Read-only. Caducidad: la que quieras (al caducar, se pide otro).",
        QtWidgets.QLineEdit.Password)
    if ok and tok.strip():
        set_token(tok)
        return tok.strip()
    return ""


# ----------------------------------------------------------------- ayuda
def help_text(path: str = HELP_FILE) -> str:
    """Contenido de HELP.md u HOJA_AYUDA.md (o un texto mínimo si falta)."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return f"# Ayuda de RedAire\n\nNo se encuentra {os.path.basename(path)}. Consulta {REPO_URL}"


def _browser(txt: str):
    """Visor de markdown (texto plano si Qt es antiguo)."""
    view = QtWidgets.QTextBrowser()
    view.setOpenExternalLinks(True)
    if hasattr(view, "setMarkdown"):
        view.setMarkdown(txt)
    else:
        view.setPlainText(txt)
    return view


class HelpDialog(QtWidgets.QDialog):
    """Diálogo de ayuda: versión, enlace, pestañas Hoja de ayuda / Ayuda completa y botón de actualizar."""
    def __init__(self, parent=None, tab: int = 0):
        super().__init__(parent or Gui.getMainWindow())
        self.setWindowTitle(f"Ayuda de RedAire · {CONJUNTO} {__version__}")
        self.resize(640, 600)
        lay = QtWidgets.QVBoxLayout(self)
        head = QtWidgets.QLabel(f"<b>{CONJUNTO} {__version__}</b> (RedAire y RedAgua) · <a href='{REPO_URL}'>{REPO_URL}</a>")
        head.setOpenExternalLinks(True)
        lay.addWidget(head)
        self.tabs = QtWidgets.QTabWidget()
        self.sheet = _browser(help_text(SHEET_FILE))
        self.view = _browser(help_text())
        self.tabs.addTab(self.sheet, "Hoja de ayuda")
        self.tabs.addTab(self.view, "Ayuda completa")
        self.tabs.setCurrentIndex(tab)
        lay.addWidget(self.tabs)
        row = QtWidgets.QHBoxLayout()
        self.btn_update = QtWidgets.QPushButton("Buscar actualizaciones")
        self.btn_update.clicked.connect(lambda: check_and_install(self))
        close = QtWidgets.QPushButton("Cerrar")
        close.clicked.connect(self.accept)
        row.addWidget(self.btn_update)
        btn_tok = QtWidgets.QPushButton("Cambiar token")
        btn_tok.clicked.connect(lambda: ask_token(self))
        row.addWidget(btn_tok)
        btn_zip = QtWidgets.QPushButton("Instalar desde zip")
        btn_zip.clicked.connect(lambda: install_zip_dialog(self))
        row.addWidget(btn_zip)
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)


_sheet = None


def show_help(tab: int = 1):
    """Abre el diálogo de ayuda (modal) en la pestaña ``tab`` (0 hoja de ayuda, 1 ayuda completa)."""
    d = HelpDialog(tab=tab)
    d.exec() if hasattr(d, "exec") else d.exec_()


def show_sheet():
    """Hoja de ayuda en una ventana que no bloquea: se puede tener abierta mientras se dibuja."""
    global _sheet
    if _sheet is None:
        _sheet = HelpDialog(tab=0)
        _sheet.setModal(False)
        _sheet.resize(560, 720)
    _sheet.tabs.setCurrentIndex(0)
    _sheet.show()
    _sheet.raise_()


# ----------------------------------------------------------------- actualizar
def _info(parent, msg):
    """Mensaje informativo modal."""
    QtWidgets.QMessageBox.information(parent or Gui.getMainWindow(), CONJUNTO, msg)


_asked = False      # el token se pide como mucho una vez por sesión de FreeCAD
_used_token = None  # token con el que se consultó (None: sin token), para descargar igual


def _latest(parent):
    """Versión publicada. Primero sin token (repositorio público: un clic, sin preguntas);
    si GitHub lo niega, con el token guardado; solo si no hay o GitHub lo rechaza, se pide
    una vez por sesión. Un token sin permiso no se borra: se cambia desde Ayuda."""
    global _asked, _used_token
    tok = get_token()
    try:
        rel, _used_token = updater.find_latest(tok or None)
        return rel
    except updater.UpdateError as e:
        if not str(e).startswith("token:") or _asked:
            raise updater.UpdateError(str(e).replace("token: ", "", 1) +
                                      "\n\nPuedes cambiar el token o instalar desde un zip en Ayuda.") from e
        _asked = True
        if "rechaza" in str(e):
            set_token("")                   # caducado o mal copiado: no sirve guardarlo
        tok = ask_token(parent, str(e)[7:])
        if not tok:
            raise updater.UpdateError(str(e)[7:] + "\n\nTambién puedes instalar desde un zip "
                                      "(Ayuda → Instalar desde zip).") from e
    rel, _used_token = updater.find_latest(tok)
    return rel


def check_and_install(parent=None):
    """Flujo completo: consultar, comparar, confirmar, descargar, instalar y pedir reinicio."""
    parent = parent or Gui.getMainWindow()
    try:
        rel = _latest(parent)
    except updater.UpdateError as e:
        _info(parent, f"No se pudo consultar la última versión.\n\n{e}")
        return
    if not rel.get("version"):
        _info(parent, "No hay ninguna versión publicada todavía.")
        return
    if not updater.is_newer(rel["version"]):
        _info(parent, f"Tienes la última versión ({__version__}).")
        return
    notes = rel["notes"].strip() or "(sin notas)"
    ans = QtWidgets.QMessageBox.question(
        parent, f"{CONJUNTO} · nueva versión",
        f"Hay una versión nueva: {rel['version']} (tienes {__version__}).\n\n{notes[:1500]}\n\n"
        "¿Descargar e instalar ahora? Se guarda una copia de la versión actual.")
    if ans != QtWidgets.QMessageBox.Yes:
        return
    try:
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        zpath = updater.download(rel["zip_url"], _used_token)
        backup = updater.install_from_zip(zpath, backup_dir=os.path.join(App.getUserAppDataDir(), "RedAire_copias"))
        os.remove(zpath)
    except (updater.UpdateError, OSError) as e:
        QtWidgets.QApplication.restoreOverrideCursor()
        _info(parent, f"No se pudo instalar.\n\n{e}")
        return
    QtWidgets.QApplication.restoreOverrideCursor()
    _info(parent, f"{CONJUNTO} {rel['version']} instalado.\n\nReinicia FreeCAD para usarlo.\n"
                  f"Copia de la versión anterior: {backup}")


def install_zip_dialog(parent=None):
    """Instala RedAire desde un zip descargado a mano (GitHub → Code → Download ZIP), sin token."""
    parent = parent or Gui.getMainWindow()
    path, _ = QtWidgets.QFileDialog.getOpenFileName(parent, f"Zip de {CONJUNTO}", os.path.expanduser("~/Downloads"),
                                                    "Zip (*.zip)")
    if not path:
        return
    try:
        backup = updater.install_from_zip(path, backup_dir=os.path.join(App.getUserAppDataDir(), "RedAire_copias"))
    except (updater.UpdateError, OSError, zipfile.BadZipFile) as e:
        _info(parent, f"No se pudo instalar.\n\n{e}")
        return
    _info(parent, f"{CONJUNTO} instalado desde {os.path.basename(path)}.\n\nReinicia FreeCAD para usarlo.\n"
                  f"Copia de la versión anterior: {backup}")


# ----------------------------------------------------------------- aviso al arrancar
_checked = False


def check_in_background():
    """Al activar el banco, avisa en la consola si hay versión nueva (sin bloquear)."""
    global _checked
    if _checked:
        return
    _checked = True
    tok = get_token()
    box = {}

    def work():
        """Hilo: consulta GitHub sin tocar Qt."""
        try:
            box["rel"] = updater.find_latest(tok or None)[0]
        except Exception as e:  # sin red, sin token...: no molestar
            box["err"] = e

    th = threading.Thread(target=work, daemon=True)
    th.start()

    def report():
        """Hilo principal: espera al hilo y avisa en la consola si hay versión nueva."""
        if th.is_alive():
            QtCore.QTimer.singleShot(2000, report)
            return
        rel = box.get("rel")
        if rel and rel.get("version") and updater.is_newer(rel["version"]):
            App.Console.PrintWarning(f"{CONJUNTO}: hay una versión nueva {rel['version']} (tienes {__version__}). "
                                     "Menú RedAire → Buscar actualizaciones.\n")

    QtCore.QTimer.singleShot(2000, report)
