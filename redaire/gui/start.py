# SPDX-License-Identifier: GPL-3.0-or-later
"""Inicio de RedAire Conductos: «¿Qué vas a hacer?».

Al activar el banco sin documento, o con un documento vacío sin ambiente, se pregunta el uso del edificio
(garaje, oficinas, gimnasio, colegio, viviendas, residencias; lista en core/usos.py) y, si el uso tiene varios
tipos de proyecto, cuál (viviendas: ventilación, climatización o zonas comunes; garaje: nuevo o as-built). Se
prepara: documento nuevo, ambiente (normas, circuito, sección, datos de planta, barras y Pasos) y el siguiente paso.
Elegir «Red de conductos libre» guarda el ambiente «libre» y no se vuelve a preguntar en ese
documento. La pregunta se puede quitar (casilla) y siempre está en el menú: Nuevo proyecto.
"""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

from .. import CONJUNTO
from . import ambientes
from .qt import QtWidgets

PARAM = "User parameter:BaseApp/Preferences/Mod/RedAire"
LIBRE = "libre"
_asked = set()          # documentos ya preguntados en esta sesión (aunque se cancele)


def ask_enabled() -> bool:
    try:
        return App.ParamGet(PARAM).GetBool("PreguntarInicio", True)
    except Exception:
        return True


def set_ask(on: bool) -> None:
    try:
        App.ParamGet(PARAM).SetBool("PreguntarInicio", bool(on))
    except Exception:
        pass


def _has_redaire(doc) -> bool:
    """El documento ya tiene trabajo de RedAire (redes, líneas, terminales…)."""
    from .objects import proxy_type
    return any(proxy_type(o).startswith("RedAire_") for o in doc.Objects)


def needs_ask(doc) -> bool:
    """Hay que preguntar: sin documento, o documento sin ambiente y sin trabajo de RedAire."""
    if doc is None:
        return True
    if doc.Name in _asked or ambientes.current(doc):
        return False
    return not _has_redaire(doc)


def start(doc, key: str):
    """Prepara el proyecto elegido. Devuelve el documento."""
    if doc is None:
        name = ambientes.AMBIENTES[key][0] if key in ambientes.AMBIENTES else "Proyecto"
        doc = App.newDocument("".join(ch for ch in name.title() if ch.isalnum()) or "Proyecto")
        doc.Label = name
    _asked.add(doc.Name)
    if key == LIBRE:
        ambientes.set_current(doc, LIBRE)
        try:
            from . import profiles
            profiles.apply(ambiente=LIBRE)
        except Exception:
            pass
    else:
        ambientes.apply(doc, key)
    return doc


class StartDialog(QtWidgets.QDialog):
    """Dos preguntas: primero el uso del edificio (garaje, oficinas, gimnasio, colegio, viviendas…) y, si ese uso
    tiene varios tipos de proyecto, cuál (con «← Volver»). Un uso con uno solo se prepara directamente."""

    def __init__(self, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        self.setWindowTitle(f"{CONJUNTO} · RedAire Conductos · ¿Qué vas a hacer?")
        self.choice = None
        self.uso = None
        lay = QtWidgets.QVBoxLayout(self)
        self.title = QtWidgets.QLabel("")
        self.title.setWordWrap(True)
        lay.addWidget(self.title)
        self.box = QtWidgets.QWidget(self)
        self.box_lay = QtWidgets.QVBoxLayout(self.box)
        self.box_lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.box)
        self.ask = QtWidgets.QCheckBox("Preguntar al empezar")
        self.ask.setChecked(ask_enabled())
        lay.addWidget(self.ask)
        close = QtWidgets.QPushButton("Ahora no")
        close.clicked.connect(self.reject)
        lay.addWidget(close)
        self.show_usos()

    def _clear(self):
        while self.box_lay.count():
            w = self.box_lay.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _button(self, text, slot, enabled=True):
        b = QtWidgets.QPushButton(text)
        b.setEnabled(enabled)
        b.setMinimumHeight(36)
        b.clicked.connect(slot)
        self.box_lay.addWidget(b)
        return b

    def show_usos(self):
        """Primera pregunta: el uso del edificio."""
        from ..core import usos
        self.uso = None
        self._clear()
        self.title.setText("<b>¿Qué edificio o local vas a hacer?</b><br>Elige el uso: RedAire carga sus normas, "
                           "sus barras y la forma de hacer las redes.")
        for u in usos.USOS:
            ok = [k for k, _ in u.ambientes if ambientes.AMBIENTES.get(k, ("", "", False))[2]]
            self._button(u.nombre + ("" if ok else "   (en preparación)"),
                         lambda _=False, x=u: self._pick_uso(x), bool(ok))
        self._button("Red de conductos libre (sin uso: sin normas ni barras propias)",
                     lambda _=False: self._pick(LIBRE))

    def _pick_uso(self, u):
        opts = [(k, t) for k, t in u.ambientes if ambientes.AMBIENTES.get(k, ("", "", False))[2]]
        if len(opts) == 1:
            return self._pick(opts[0][0])
        self.uso = u
        self._clear()
        self.title.setText(f"<b>{u.nombre}: ¿qué proyecto?</b>")
        for k, t in opts:
            self._button(f"{t}   ·   {ambientes.AMBIENTES[k][1]}", lambda _=False, x=k: self._pick(x))
        self._button("← Volver", lambda _=False: self.show_usos())

    def _pick(self, key):
        self.choice = key
        self.accept()

    def done(self, r):
        set_ask(self.ask.isChecked())
        super().done(r)


def show(force: bool = True):
    """Pregunta y prepara el proyecto. ``force`` = desde el menú (aunque el documento ya tenga ambiente:
    entonces crea un documento nuevo)."""
    doc = App.ActiveDocument
    if doc is not None:
        _asked.add(doc.Name)
    d = StartDialog()
    ok = d.exec() if hasattr(d, "exec") else d.exec_()
    if not ok or not d.choice:
        return None
    if force and doc is not None and (ambientes.current(doc) or _has_redaire(doc)):
        doc = None                                   # proyecto nuevo, no tocar el abierto
    doc = start(doc, d.choice)
    if d.choice != LIBRE:
        from .whatsthis import message               # con «? Ayuda» del ambiente
        message(Gui.getMainWindow(), "RedAire", ambientes.applied_message(doc, d.choice), "RedAire_Ambiente")
    return doc


def show_if_wanted():
    """Al activar el banco: pregunta si hace falta y está activada la pregunta."""
    try:
        if ask_enabled() and needs_ask(App.ActiveDocument):
            show(force=False)
    except Exception as e:
        App.Console.PrintWarning(f"RedAire: inicio no disponible ({e})\n")
