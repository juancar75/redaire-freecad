# SPDX-License-Identifier: GPL-3.0-or-later
"""*Consultar* (clic en un tramo, pieza o rejilla → su cálculo) y *avisos* marcados en el modelo.

Como «consultar resultados» y «mostrar/ocultar resultados» de EasyDuct. La lógica está en
``core/inspect.py``; aquí la selección de FreeCAD, el panel y las marcas.
"""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui
import Part

from ..core import inspect
from . import objects
from .qt import QtWidgets

MARKS = "RedAireAvisos"
MARK_R = 140.0                       # radio de la marca de aviso (mm, criterio)


def _calculated(doc):
    from .commands import _networks
    return [(n, *objects.RESULTS[n.Name]) for n in _networks(doc) if n.Name in objects.RESULTS]


def lookup(doc, point, obj=None):
    """(red, tipo, id) del elemento pinchado: por objeto si es un terminal; si no, por cercanía."""
    nets = _calculated(doc)
    if obj is not None and objects.proxy_type(obj) == "RedAire_Terminal":
        for n, net, res in nets:
            for t in res.terminals.values():
                if t.name == obj.Label:
                    return n, "term", t.id
    best = None
    for n, net, res in nets:
        hit = inspect.nearest(net, res, point)
        if hit and (best is None or hit[2] < best[3]):
            best = (n, hit[0], hit[1], hit[2])
    return None if best is None else best[:3]


class InspectPanel:
    def __init__(self, doc):
        self.doc = doc
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · consultar")
        lay = QtWidgets.QVBoxLayout(w)
        self.view = QtWidgets.QTextBrowser()
        self.view.setMinimumHeight(320)
        lay.addWidget(self.view)
        self.marks = QtWidgets.QCheckBox("Marcar los avisos en el modelo")
        self.marks.setChecked(doc.getObject(MARKS) is not None)
        self.marks.toggled.connect(lambda on: show_marks(doc, on))
        lay.addWidget(self.marks)
        self.view.setHtml("<p>Pincha un tramo, una pieza o una rejilla.</p>")
        Gui.Selection.addObserver(self)

    # observador de la selección de FreeCAD
    def addSelection(self, doc, obj, sub, pnt):
        try:                                  # documento cerrado o panel cerrado por FreeCAD: dejar de escuchar
            mine = self.doc.Name
            self.form.isVisible()
            open_panel = Gui.Control.activeDialog() if hasattr(Gui.Control, "activeDialog") else True
        except (ReferenceError, RuntimeError):
            open_panel = False
        if not open_panel:
            self._close()
            return
        if doc != mine:                       # selección en otro documento abierto
            return
        d = App.getDocument(doc) if hasattr(App, "getDocument") else self.doc
        o = d.getObject(obj) if d is not None else None
        self.show_at(tuple(pnt), o)

    def show_at(self, point, obj=None):
        hit = lookup(self.doc, point, obj)
        if hit is None:
            self.view.setHtml("<p>Ahí no hay nada calculado. Pincha un tramo, una pieza o una rejilla.</p>")
            return None
        n, kind, ident = hit
        net, res = objects.RESULTS[n.Name][:2]
        title, rows, warns = inspect.describe(net, res, kind, ident)
        self.view.setHtml(inspect.html(f"{title} <small>({n.Label})</small>", rows, warns))
        return hit

    def _close(self):
        try:
            Gui.Selection.removeObserver(self)
        except Exception:
            pass

    def accept(self):
        self._close()
        Gui.Control.closeDialog()
        return True

    def reject(self):
        return self.accept()

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Close | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        """Botón «?» (Ayuda) del panel: ficha de la herramienta sin salir de RedAire."""
        from .whatsthis import show
        show(getattr(self, "HELP_CMD", "RedAire_Query"))


def start(doc=None):
    from .commands import auto_calculate
    doc = doc or App.ActiveDocument
    auto_calculate(doc, show=False)
    panel = InspectPanel(doc)
    try:
        Gui.Control.showDialog(panel)
    except Exception:
        pass
    return panel


@objects.undoable("Marcas de avisos")
def show_marks(doc, on=True):
    """Marcas rojas en los elementos con avisos (on=False las quita). Devuelve cuántas."""
    old = doc.getObject(MARKS)
    if old is not None:
        doc.removeObject(old.Name)
    if not on:
        return 0
    pts = []
    for n, net, res in _calculated(doc):
        pts += [p for p, *_ in inspect.warn_points(net, res)]
    if not pts:
        return 0
    o = doc.addObject("Part::Feature", MARKS)
    o.Label = "Avisos RedAire"
    o.Shape = Part.makeCompound([Part.makeSphere(MARK_R, App.Vector(*p) + App.Vector(0, 0, 400)) for p in pts])
    vo = getattr(o, "ViewObject", None)
    if vo is not None:
        try:
            vo.ShapeColor = (0.9, 0.18, 0.12)
            vo.Transparency = 10
        except Exception:
            pass
    return len(pts)
