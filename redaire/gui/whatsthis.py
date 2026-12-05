# SPDX-License-Identifier: GPL-3.0-or-later
"""Botón «?» de RedAire: ayuda de cada herramienta sin salir del programa.

- Pulsas «?» y luego cualquier botón de RedAire (o un paso del panel Pasos): sale su ficha (qué hace, cómo se
  usa, dónde está, normativa y criterios, y lo que dice la hoja de ayuda). Esc o clic fuera de un botón: sale.
- En la misma ventana: buscador y lista de todas las herramientas por barra.
- Los cuadros de RedAire llevan su propio botón «?» (``help_button``) que abre la ficha de su herramienta.
Las fichas las monta ``core/helpdoc.py`` con los textos del código.
"""
from __future__ import annotations

import FreeCADGui as Gui

from ..core import guide, helpdoc
from . import help as rhelp
from . import toolbars
from .qt import QtCore, QtGui, QtWidgets

STATE = {"dialog": None, "picker": None}


def commands():
    """nombre → (menú, tooltip) de todos los comandos de RedAire."""
    from .commands import COMMANDS
    return {n: (getattr(c, "MENU", "") or n, getattr(c, "TIP", "")) for n, c in COMMANDS.items()}


def toolbars_of(name: str):
    return [t for t, cs in toolbars.GROUPS if name in cs]


def card_md(name: str) -> str:
    from .commands import COMMANDS
    c = COMMANDS.get(name)
    if c is None:
        return f"## {name}\n\nNo es una herramienta de RedAire."
    return helpdoc.card(name, getattr(c, "MENU", ""), getattr(c, "TIP", ""), type(c).__doc__ or "",
                        getattr(c, "ACCEL", ""), toolbars_of(name), rhelp.help_text(rhelp.SHEET_FILE),
                        list(guide.STEPS) + list(guide.STEPS_GARAJE))


class AskDialog(QtWidgets.QDialog):
    """Ventana «? Ayuda de RedAire»: botón para señalar, buscador, lista por barras y la ficha."""

    def __init__(self):
        super().__init__(Gui.getMainWindow())
        self.setWindowTitle("RedAire · ? ¿Qué es esto?")
        self.setModal(False)
        self.resize(820, 600)
        lay = QtWidgets.QVBoxLayout(self)
        tip = QtWidgets.QLabel("Pulsa «Señalar un botón» y haz clic en cualquier botón de RedAire: aquí sale qué "
                               "hace, cómo se usa y qué norma aplica. También puedes buscar o elegir en la lista.")
        tip.setWordWrap(True)
        tip.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; "
                          "padding: 6px; }")
        lay.addWidget(tip)
        row = QtWidgets.QHBoxLayout()
        self.btn_pick = QtWidgets.QPushButton("? Señalar un botón")
        self.btn_pick.clicked.connect(start_pick)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Buscar: detector, pantalón, CFD, BC3…")
        self.search.textChanged.connect(self.filter)
        row.addWidget(self.btn_pick)
        row.addWidget(self.search, 1)
        lay.addLayout(row)
        split = QtWidgets.QSplitter()
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.itemClicked.connect(lambda it, _c: it.data(0, QtCore.Qt.UserRole) and
                                      self.show_card(it.data(0, QtCore.Qt.UserRole)))
        self.view = QtWidgets.QTextBrowser()
        self.view.setOpenExternalLinks(True)
        split.addWidget(self.tree)
        split.addWidget(self.view)
        split.setSizes([260, 560])
        lay.addWidget(split, 1)
        close = QtWidgets.QPushButton("Cerrar")
        close.clicked.connect(self.close)
        lay.addWidget(close, 0, QtCore.Qt.AlignRight)
        self.fill()
        self.view.setMarkdown("## ? Ayuda de RedAire\n\nSeñala un botón, busca o elige una herramienta.") \
            if hasattr(self.view, "setMarkdown") else None

    def fill(self, only=None):
        self.tree.clear()
        cmds = commands()
        try:                                        # solo lo del perfil y ambiente actuales
            from . import profiles
            vis = set(toolbars.visible(profiles.current(), profiles.current_ambiente()))
        except Exception:
            vis = None
        seen = set()
        groups = [g for g in toolbars.GROUPS if vis is None or g[0] in vis]
        for title, names in groups + [("Menú RedAire", [c for c in toolbars.EXTRA_MENU
                                                                 if c != "Separator"])]:
            names = [n for n in names if n in cmds and (only is None or n in only)]
            if not names:
                continue
            top = QtWidgets.QTreeWidgetItem([title.replace("RedAire · ", "")])
            for n in names:
                it = QtWidgets.QTreeWidgetItem([cmds[n][0]])
                it.setData(0, QtCore.Qt.UserRole, n)
                it.setToolTip(0, cmds[n][1])
                top.addChild(it)
                seen.add(n)
            self.tree.addTopLevelItem(top)
            top.setExpanded(only is not None)
        return seen

    def filter(self, text):
        text = text.strip()
        self.fill(set(helpdoc.find(commands(), text)) if text else None)

    def show_card(self, name: str):
        md = card_md(name)
        if hasattr(self.view, "setMarkdown"):
            self.view.setMarkdown(md)
        else:
            self.view.setPlainText(md)
        self.current = name
        self.show()
        self.raise_()


def show(name: str = ""):
    """Abre (o trae delante) la ventana «?» y, si se da, la ficha de ``name``."""
    d = STATE["dialog"]
    if d is None:
        d = AskDialog()
        STATE["dialog"] = d
    d.show()
    d.raise_()
    if name:
        d.show_card(name)
    return d


# ------------------------------------------------------------------ modo «señalar un botón»
def _action_of(widget):
    """Acción de FreeCAD de un botón de barra o de menú (o None)."""
    w = widget
    for _ in range(3):
        if w is None:
            return None
        if isinstance(w, QtWidgets.QToolButton) and w.defaultAction() is not None:
            return w.defaultAction()
        w = w.parentWidget()
    return None


class Picker(QtCore.QObject):
    """Filtro de eventos: el siguiente clic sobre un botón de RedAire abre su ficha en vez de ejecutarlo."""

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QtCore.QEvent.KeyPress and ev.key() == QtCore.Qt.Key_Escape:
            stop_pick()
            return True
        if t == QtCore.QEvent.MouseButtonPress:
            name = None
            if isinstance(obj, QtWidgets.QMenu):
                act = obj.actionAt(ev.pos())
            else:
                act = _action_of(obj) if isinstance(obj, QtWidgets.QWidget) else None
            if act is not None:
                name = helpdoc.resolve(act.objectName(), act.text(), commands())
            w = obj
            for _ in range(3):                    # botones del panel Pasos y de los cuadros de RedAire
                if name or w is None:
                    break
                name = getattr(w, "redaire_command", None)
                w = w.parent() if isinstance(w, QtCore.QObject) else None
            stop_pick()
            if name:
                show(name)
                return True
            return False
        return False


def start_pick():
    """Entra en el modo «señalar»: cursor de interrogación hasta el próximo clic (Esc sale)."""
    app = QtWidgets.QApplication.instance()
    if app is None or STATE["picker"] is not None:
        return
    p = Picker()
    STATE["picker"] = p
    app.installEventFilter(p)
    QtWidgets.QApplication.setOverrideCursor(QtGui.QCursor(QtCore.Qt.WhatsThisCursor))
    try:
        Gui.getMainWindow().statusBar().showMessage("RedAire ?: haz clic en un botón de RedAire (Esc para salir)",
                                                    8000)
    except Exception:
        pass


def stop_pick():
    app = QtWidgets.QApplication.instance()
    p = STATE["picker"]
    if p is None:
        return
    STATE["picker"] = None
    if app is not None:
        app.removeEventFilter(p)
    QtWidgets.QApplication.restoreOverrideCursor()


def help_button(command: str, parent=None, text: str = "?") -> QtWidgets.QPushButton:
    """Botón «?» para los cuadros de RedAire: abre la ficha de su herramienta."""
    b = QtWidgets.QPushButton(text, parent)
    b.setToolTip("Ayuda de esta herramienta: qué hace, cómo se usa y qué norma aplica")
    b.setFixedWidth(32 if text == "?" else b.sizeHint().width())
    b.clicked.connect(lambda: show(command))
    return b


def add_help(button_box, command: str):
    """Añade el botón «?» a la fila de botones (QDialogButtonBox) de un cuadro de RedAire."""
    b = help_button(command)
    button_box.addButton(b, QtWidgets.QDialogButtonBox.HelpRole)
    return b
