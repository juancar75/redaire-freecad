# SPDX-License-Identifier: GPL-3.0-or-later
"""Cambio de perfil de RedAire: red de aire, tuberías de agua o tuberías de gas.

El perfil elegido se guarda en las preferencias y enseña sus barras (las comunes siempre).
"""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

from . import toolbars
from .qt import QtWidgets

PARAM = "User parameter:BaseApp/Preferences/Mod/RedAire"


def current() -> str:
    try:
        p = App.ParamGet(PARAM).GetString("Perfil", "aire")
    except Exception:
        p = "aire"
    return p if p in toolbars.PROFILES else "aire"


def set_profile(key: str, apply_now: bool = True) -> str:
    if key not in toolbars.PROFILES:
        key = "aire"
    try:
        App.ParamGet(PARAM).SetString("Perfil", key)
    except Exception:
        pass
    if apply_now:
        apply(key)
    return key


def current_ambiente() -> str:
    """Ambiente del documento activo ("" si no hay documento o no tiene ambiente)."""
    try:
        from . import ambientes
        doc = App.ActiveDocument
        return ambientes.current(doc) if doc is not None else ""
    except Exception:
        return ""


def apply(key: str = None, ambiente: str = None):
    """Enseña las barras del perfil (y del ambiente del documento activo) y oculta las demás.
    Devuelve cuántas cambió."""
    key = key or current()
    amb = current_ambiente() if ambiente is None else ambiente
    show, hide = set(toolbars.visible(key, amb)), set(toolbars.hidden(key, amb))
    n = 0
    try:
        mw = Gui.getMainWindow()
        # FreeCAD guarda y restaura la visibilidad de cada barra por su nombre (p. ej. al abrir la vista del primer
        # documento de la sesión vuelve a enseñar las del banco): se deja escrita la de RedAire
        try:
            tbp = App.ParamGet("User parameter:BaseApp/MainWindow/Toolbars")
            for nm in show:
                tbp.SetBool(nm, True)
            for nm in hide:
                tbp.SetBool(nm, False)
        except Exception:
            pass
        for tb in mw.findChildren(QtWidgets.QToolBar):
            name = tb.objectName() or tb.windowTitle()
            if name in hide and tb.isVisible():
                tb.setVisible(False)
                n += 1
            elif name in show and not tb.isVisible():
                tb.setVisible(True)
                n += 1
        # menú RedAire: lo que no aplica a este perfil/ambiente tampoco sale ahí (garaje: sin fancoil, UTA...)
        from .commands import COMMANDS
        from .qt import QtGui
        off = set(toolbars.hidden_commands(key, amb))
        off_text = {COMMANDS[c].MENU for c in off if c in COMMANDS}
        on_text = {getattr(c, "MENU", "") for n, c in COMMANDS.items() if n not in off}
        qaction = getattr(QtWidgets, "QAction", None) or QtGui.QAction
        for act in mw.findChildren(qaction):
            nm, tx = act.objectName(), act.text().replace("&", "")
            if nm in COMMANDS or tx in off_text or tx in on_text:
                act.setVisible(not (nm in off or (nm not in COMMANDS and tx in off_text)))
        name, desc = toolbars.PROFILES[key]
        msg = f"RedAire: perfil «{name}»"
        if amb:
            from . import ambientes
            msg += f" · ambiente «{ambientes.AMBIENTES.get(amb, (amb,))[0]}»"
        if not toolbars.BY_PROFILE.get(key):
            msg += " — sus herramientas están en preparación"
        mw.statusBar().showMessage(msg, 6000)
        App.Console.PrintMessage(msg + "\n")
    except Exception:
        pass
    return n
