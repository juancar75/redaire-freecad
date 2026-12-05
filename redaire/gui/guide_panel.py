# SPDX-License-Identifier: GPL-3.0-or-later
"""Panel fijo «RedAire · Pasos»: el modo guiado para dibujar una red.

Una lista con los pasos (``core/guide.STEPS``): los hechos con ✓, el que toca resaltado con su
explicación, y cada paso es un botón que lanza su herramienta. Se actualiza solo cada segundo
mirando el documento (equipos, conductos, terminales, si hay cálculo), así que no hay que decirle
nada: basta con ir trabajando. Se abre con el botón «Pasos» de la barra Dibujo y vuelve al activar
RedAire si se dejó abierto (por defecto, sí).
"""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

from ..core import guide
from . import objects
from .qt import QtCore, QtWidgets

PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"
DOCK_PARAM = "PanelPasos"
_DOCK = None            # (QDockWidget, GuidePanel, QTimer)

_EQUIPOS = ("RedAire_Source", "RedAire_Recovery")


def state(doc) -> dict:
    """Lo que ``core.guide`` necesita saber del documento (sin calcular nada)."""
    st = {"equipos": 0, "lineas": 0, "tes": 0, "terminales": 0, "calculada": False}
    if doc is None:
        return st
    for o in doc.Objects:
        t = objects.proxy_type(o)
        if t in _EQUIPOS:
            st["equipos"] += 1
        elif t == "RedAire_Terminal":
            st["terminales"] += 1
        elif t == "RedAire_Network" and o.Name in objects.RESULTS:
            st["calculada"] = True
            res = objects.RESULTS[o.Name][1]
            st["tes"] += sum(1 for f in getattr(res, "fittings", {}).values()
                             if getattr(f, "kind", "") == "derivacion")
    try:
        from .route_tool import existing_lines
        st["lineas"] = len(existing_lines(doc))
    except Exception:
        pass
    return st


def _run(cmd: str) -> None:
    """Lanza el comando de FreeCAD de un paso."""
    try:
        Gui.runCommand(cmd)
    except Exception:
        from .commands import COMMANDS
        if cmd in COMMANDS:
            COMMANDS[cmd].Activated()


class GuidePanel:
    """Contenido del panel: un botón por paso y la explicación del que toca."""

    def __init__(self):
        self.form = w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        head = QtWidgets.QLabel("<b>Dibujar una red, paso a paso</b><br>"
                                "Pulsa el paso resaltado. Se marca solo cuando está hecho.")
        head.setWordWrap(True)
        lay.addWidget(head)
        self.buttons = []
        for s in guide.STEPS:
            b = QtWidgets.QPushButton()
            b.setMinimumHeight(30)
            b.setStyleSheet("text-align: left; padding: 4px 8px;")
            b.setToolTip(s.help)
            b.clicked.connect(lambda _=False, c=s.command: _run(c))
            lay.addWidget(b)
            self.buttons.append(b)
        self.help = QtWidgets.QLabel()
        self.help.setWordWrap(True)
        self.help.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px;"
                                " padding: 6px; color: #3a2a00; }")
        lay.addWidget(self.help)
        lay.addStretch(1)
        self.last = None
        self.refresh(App.ActiveDocument)

    def refresh(self, doc):
        """Marca hechos, resalta el siguiente y pone su explicación (solo si algo cambió)."""
        st = state(doc)
        key = tuple(sorted(st.items()))
        if key == self.last:
            return
        self.last = key
        done = guide.done_steps(st)
        nxt = guide.next_step(st)
        for i, (s, b) in enumerate(zip(guide.STEPS, self.buttons), 1):
            mark = "✓" if done[s.key] else ("➜" if s.key == nxt.key else "○")
            b.setText(f"{mark}  {i}. {s.title}" + ("  (si hay)" if s.optional else ""))
            b.setStyleSheet("text-align: left; padding: 4px 8px;"
                            + (" font-weight: bold; background: #ffd27a;" if s.key == nxt.key else "")
                            + (" color: #2e7d32;" if done[s.key] else ""))
        if doc is None:
            self.help.setText("Abre o crea un documento para empezar.")
        else:
            self.help.setText(f"<b>Ahora:</b> {nxt.title}.<br>{nxt.help}")


def _build_dock():
    """Crea el panel fijo a la derecha y el temporizador que lo mantiene al día."""
    global _DOCK
    mw = Gui.getMainWindow()
    panel = GuidePanel()
    dock = QtWidgets.QDockWidget("RedAire · Pasos", mw)
    dock.setObjectName("RedAirePasos")
    dock.setWidget(panel.form)
    mw.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock)
    timer = QtCore.QTimer(dock)
    timer.timeout.connect(lambda: dock.isVisible() and panel.refresh(App.ActiveDocument))
    timer.start(1000)

    def visible(v):
        try:
            App.ParamGet(PARAMS).SetBool(DOCK_PARAM, bool(v))
        except Exception:
            pass
    dock.visibilityChanged.connect(visible)
    _DOCK = (dock, panel, timer)
    return _DOCK


def start():
    """Abre (o trae delante) el panel de pasos."""
    if _DOCK is None:
        _build_dock()
    dock, panel, _ = _DOCK
    panel.last = None
    panel.refresh(App.ActiveDocument)
    dock.show()
    dock.raise_()
    return panel


def refresh():
    """Refresca el panel si está abierto (tras trazar, sin esperar al temporizador)."""
    if _DOCK is not None:
        _DOCK[1].refresh(App.ActiveDocument)


def show_if_wanted():
    """Al activar RedAire: el panel de pasos vuelve si estaba abierto (por defecto, sí)."""
    try:
        if App.ParamGet(PARAMS).GetBool(DOCK_PARAM, True):
            start()
    except Exception:
        pass
