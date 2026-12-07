# SPDX-License-Identifier: GPL-3.0-or-later
"""Panel fijo «RedAire VMC · Pasos» del banco RedAire VMC (pasos de ``core/vmc.STEPS``).

Como el panel «Pasos» de RedAire: un botón por paso (✓ hecho, ➜ el que toca, ○ por hacer), la explicación del
que toca y su «?». Se pone al día solo cada segundo mirando el documento. Es otro panel (otro nombre de objeto):
el de RedAire no cambia, y al activar RedAire VMC se esconde el de RedAire (y al revés).
"""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

from ..core import vmc as M
from .qt import QtCore, QtWidgets

PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"
DOCK_PARAM = "PanelPasosVMC"
DOCK_NAME = "RedAireVMCPasos"
_DOCK = None            # (QDockWidget, PasosPanel, QTimer)


def state(doc) -> dict:
    """Lo que ``core.vmc.done_steps`` necesita del documento."""
    st = {"plantas": 0, "viviendas": 0, "recintos": 0, "sin_recintos": 0, "con_avisos": 0, "sin_caudales": 0,
          "sin_recuperador": 0, "sin_colectores": 0, "bocas_pendientes": 0}
    if doc is None:
        return st
    from . import floors as fl
    from . import vmc
    from . import vmc_equipos as eq
    st["plantas"] = len(fl.floors(doc))
    vs = vmc.viviendas(doc)
    st["viviendas"] = len(vs)
    st["recintos"] = len(vmc.recintos(doc))
    for v in vs:
        d = vmc.definicion(v)
        st["sin_recintos"] += 0 if d.recintos else 1
        st["con_avisos"] += 1 if d.avisos else 0
        st["sin_caudales"] += 0 if vmc.caudales_revisados(v) else 1
        st["sin_recuperador"] += 0 if eq.recuperador_de(v) is not None else 1
        st["sin_colectores"] += 0 if len(eq.colectores_de(v)) == 2 else 1
        if d.recintos and not d.avisos:
            st["bocas_pendientes"] += len(eq.estado_bocas(v)[1])
        else:
            st["bocas_pendientes"] += 1
    return st


def _run(cmd: str) -> None:
    try:
        Gui.runCommand(cmd)
    except Exception:
        from .commands import COMMANDS
        if cmd in COMMANDS:
            COMMANDS[cmd].Activated()


class PasosPanel:
    """Un botón por paso y la explicación del que toca."""

    def __init__(self):
        from .whatsthis import help_button
        self.form = w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        head = QtWidgets.QLabel("<b>Vivienda con doble flujo, paso a paso</b><br>Pulsa el paso resaltado. Se "
                                "marca solo cuando está hecho.")
        head.setWordWrap(True)
        lay.addWidget(head)
        self.buttons = []
        for s in M.STEPS:
            row = QtWidgets.QHBoxLayout()
            b = QtWidgets.QPushButton()
            b.setMinimumHeight(30)
            b.setToolTip(s.help)
            b.redaire_command = s.command
            b.clicked.connect(lambda _=False, c=s.command: _run(c))
            row.addWidget(b, 1)
            row.addWidget(help_button(s.command))
            lay.addLayout(row)
            self.buttons.append(b)
        self.help = QtWidgets.QLabel()
        self.help.setWordWrap(True)
        self.help.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px;"
                                " padding: 6px; color: #3a2a00; }")
        lay.addWidget(self.help)
        self.avisos = QtWidgets.QLabel()
        self.avisos.setWordWrap(True)
        self.avisos.setStyleSheet("QLabel { color: #a05000; }")
        lay.addWidget(self.avisos)
        lay.addStretch(1)
        self.last = None
        self.refresh(App.ActiveDocument)

    def refresh(self, doc):
        st = state(doc)
        avisos = []
        if doc is not None:
            from . import vmc
            for v in vmc.viviendas(doc):
                avisos += [f"{v.Label}: {a}" for a in vmc.definicion(v).avisos]
                if vmc.caudales_revisados(v) and not vmc.definicion(v).avisos:
                    from . import vmc_equipos as eq
                    avisos += [f"{v.Label}: {a}" for a in eq.estado_bocas(v)[2]]
        key = tuple(sorted(st.items())) + tuple(avisos) + (doc is None,)
        if key == self.last:
            return
        self.last = key
        done = M.done_steps(st)
        nxt = M.next_step(st)
        for i, (s, b) in enumerate(zip(M.STEPS, self.buttons), 1):
            mark = "✓" if done[s.key] else ("➜" if s.key == nxt.key else "○")
            b.setText(f"{mark}  {i}. {s.title}")
            b.setStyleSheet("text-align: left; padding: 4px 8px;"
                            + (" font-weight: bold; background: #ffd27a;" if s.key == nxt.key else "")
                            + (" color: #2e7d32;" if done[s.key] else ""))
        if doc is None:
            self.help.setText("<b>Ahora:</b> pulsa «Planta de la vivienda»: se crea el documento y se abre el "
                              "asistente de plantas.")
        elif all(done.values()):
            self.help.setText("<b>Vivienda definida y caudales revisados.</b> Lo siguiente (recuperador, colectores "
                              "y bocas) llega en la próxima funcionalidad del banco.")
        else:
            self.help.setText(f"<b>Ahora:</b> {nxt.title}.<br>{nxt.help}")
        self.avisos.setText(("<b>Falta:</b><br>• " + "<br>• ".join(avisos[:8])) if avisos else "")


def _build_dock():
    global _DOCK
    mw = Gui.getMainWindow()
    panel = PasosPanel()
    dock = QtWidgets.QDockWidget("RedAire VMC · Pasos", mw)
    dock.setObjectName(DOCK_NAME)
    dock.setWidget(panel.form)
    mw.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock)
    timer = QtCore.QTimer(dock)
    timer.timeout.connect(lambda: dock.isVisible() and panel.refresh(App.ActiveDocument))
    timer.start(1000)
    _DOCK = (dock, panel, timer)
    return _DOCK


def start():
    """Abre (o trae delante) el panel."""
    if _DOCK is None:
        _build_dock()
    dock, panel, _ = _DOCK
    panel.last = None
    panel.refresh(App.ActiveDocument)
    dock.show()
    dock.raise_()
    _set_wanted(True)
    return panel


def refresh():
    if _DOCK is not None:
        _DOCK[1].refresh(App.ActiveDocument)


def _get_wanted() -> bool:
    try:
        return App.ParamGet(PARAMS).GetBool(DOCK_PARAM, True)
    except Exception:
        return True


def _set_wanted(v: bool) -> None:
    try:
        App.ParamGet(PARAMS).SetBool(DOCK_PARAM, bool(v))
    except Exception:
        pass


def _redaire_pasos():
    mw = Gui.getMainWindow()
    return mw.findChild(QtWidgets.QDockWidget, "RedAirePasos") if mw is not None else None


def on_activate():
    """Al activar RedAire VMC: su panel (si se dejó abierto; por defecto, sí) y el «Pasos» de RedAire escondido
    sin tocar su preferencia (vuelve al activar RedAire)."""
    from . import guide_panel
    other = _redaire_pasos()
    if other is not None and other.isVisible():
        keep = None
        try:
            keep = App.ParamGet(PARAMS).GetBool(guide_panel.DOCK_PARAM, True)
        except Exception:
            pass
        other.hide()
        if keep is not None:
            try:
                App.ParamGet(PARAMS).SetBool(guide_panel.DOCK_PARAM, keep)
            except Exception:
                pass
    if _get_wanted():
        start()


def on_deactivate():
    """Al salir de RedAire VMC: su panel se esconde (sin olvidar si estaba abierto)."""
    if _DOCK is not None:
        wanted = _DOCK[0].isVisible()
        _DOCK[0].hide()
        _set_wanted(wanted)
