# SPDX-License-Identifier: GPL-3.0-or-later
"""Inicio de RedAire: «¿Qué vas a hacer?».

Al activar el banco sin documento, o con un documento vacío sin ambiente, se pregunta qué
proyecto se va a hacer (ventilación de garajes, viviendas, climatización…) y se prepara: documento
nuevo, ambiente (circuito, sección, datos de planta, barras) y el siguiente paso.
Elegir «Red de conductos libre» guarda el ambiente «libre» y no se vuelve a preguntar en ese
documento. La pregunta se puede quitar (casilla) y siempre está en el menú: Nuevo proyecto.
"""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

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
    """Botones grandes, uno por tipo de proyecto (los que faltan, en preparación)."""

    def __init__(self, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        self.setWindowTitle("RedAire · ¿Qué vas a hacer?")
        self.choice = None
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel("<b>¿Qué vas a hacer?</b>"))
        for key, (name, norma, ready) in ambientes.AMBIENTES.items():
            b = QtWidgets.QPushButton(f"{name}   ·   {norma}" + ("" if ready else "   (en preparación)"))
            b.setEnabled(ready)
            b.setMinimumHeight(36)
            b.clicked.connect(lambda _=False, k=key: self._pick(k))
            lay.addWidget(b)
        b = QtWidgets.QPushButton("Red de conductos libre (sin ambiente)")
        b.setMinimumHeight(36)
        b.clicked.connect(lambda _=False: self._pick(LIBRE))
        lay.addWidget(b)
        self.ask = QtWidgets.QCheckBox("Preguntar al empezar")
        self.ask.setChecked(ask_enabled())
        lay.addWidget(self.ask)
        close = QtWidgets.QPushButton("Ahora no")
        close.clicked.connect(self.reject)
        lay.addWidget(close)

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
