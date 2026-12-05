# SPDX-License-Identifier: GPL-3.0-or-later
"""Copiar o mover una red (o parte), acompañando al técnico paso a paso, como en EasyDuct:

  1. Qué copias: pincha un conducto y se coge su red entera (tramos, rejillas, compuertas y equipo), o usa lo
     que ya tengas seleccionado.
  2. Opciones en el panel: copiar o mover, planta de destino, giro y simetría.
  3. Punto base (p. ej. la boca del ventilador).
  4. Destino: la vista previa sigue al ratón; clic y queda hecho y calculado.
Retroceso vuelve un paso; Esc cancela. La copia en sí la hace ``copy_area.copy_zone``."""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

from ..core import copy_xform as cx
from . import copy_area, objects
from .floors import floors
from .qt import QtWidgets
from .route_tool import keys_label, plane_point, show_step, step_label

STEPS = {
    "elegir": "Paso 1 de 3 · ¿Qué copias? Pincha un CONDUCTO: se coge su red entera (tramos, rejillas, "
              "compuertas y equipo). O selecciona a mano y pulsa «Usar la selección».",
    "base": "Paso 2 de 3 · {what}. Elige en el panel copiar o mover, planta, giro y simetría. Ahora pincha el "
            "PUNTO BASE (p. ej. la boca del ventilador).",
    "destino": "Paso 3 de 3 · Pincha el DESTINO{where}. La vista previa (en gris) sigue al ratón.",
}
KEYS = "Teclas: Retroceso vuelve un paso · Esc cancela"


def network_items(doc, line):
    """La red entera de un tramo: sus líneas y los terminales y equipos junto a ellas."""
    from .route_tool import existing_lines
    net = copy_area.network_of(doc, line)
    if net is None:
        lines = [line]
    elif getattr(net, "LineasAuto", False):
        lines = list(objects.auto_lines(doc, net))
    else:
        lines = list(getattr(net, "Lineas", []) or [])
    names = {o.Name for o in lines}
    segs = [ln for ln, o in existing_lines(doc) if o.Name in names]
    items = [o for o in doc.Objects if objects.proxy_type(o) in copy_area.KINDS
             and cx.near(tuple(o.Placement.Base), segs)]
    return lines + items


class CopyPanel:
    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        from .whatsthis import show
        show("RedAire_CopyArea")

    def reject(self):
        self.tool.cancel()
        return True

    def __init__(self, tool):
        self.tool = tool
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · copiar o mover red")
        lay = QtWidgets.QVBoxLayout(w)
        self.step = step_label()
        lay.addWidget(self.step)
        lay.addWidget(keys_label(KEYS))
        self.use_sel = QtWidgets.QPushButton("Usar la selección")
        self.use_sel.clicked.connect(tool.use_selection)
        lay.addWidget(self.use_sel)
        form = QtWidgets.QFormLayout()
        lay.addLayout(form)
        self.op = QtWidgets.QComboBox()
        self.op.addItems(["Copiar", "Mover"])
        form.addRow("Operación", self.op)
        self.floor = QtWidgets.QComboBox()
        self.floors = floors(tool.doc)
        self.floor.addItems(["(la misma planta)"] + [f"{f.Label} (suelo {f.Cota:.0f})" for f in self.floors])
        form.addRow("Planta de destino", self.floor)
        self.angle = QtWidgets.QComboBox()
        self.angle.addItems([f"{a:.0f}°" for a in cx.ANGLES])
        form.addRow("Giro", self.angle)
        self.mirror = QtWidgets.QComboBox()
        self.mirror.addItems(list(cx.MIRRORS))
        form.addRow("Simetría", self.mirror)
        for wdg in (self.op, self.floor, self.angle, self.mirror):
            wdg.currentIndexChanged.connect(lambda _i: tool.refresh())
        self.info = QtWidgets.QLabel("")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)

    def target(self):
        i = self.floor.currentIndex()
        return self.floors[i - 1] if i > 0 else None


class CopyTool:
    def __init__(self, doc, view=None, items=None):
        self.doc = doc
        self.view = view or Gui.ActiveDocument.ActiveView
        self.items = list(items or [])
        self.base = None
        self.preview = None
        self.result = None
        self.panel = CopyPanel(self)
        self.cb = self.view.addEventCallback("SoEvent", self.on_event)
        try:
            Gui.Control.closeDialog()
            Gui.Control.showDialog(self.panel)
        except Exception:
            pass
        self.refresh()

    # ---- estado
    def stage(self) -> str:
        if not self.items:
            return "elegir"
        return "base" if self.base is None else "destino"

    def lines_items(self):
        ln = [o for o in self.items if copy_area.is_line(o)]
        return ln, [o for o in self.items if o not in ln]

    def opts(self):
        p = self.panel
        return (p.op.currentIndex() == 1, p.target(), cx.ANGLES[p.angle.currentIndex()],
                cx.MIRRORS[p.mirror.currentIndex()])

    def z_from(self) -> float:
        return copy_area.zone_z(self.items) if self.items else 0.0

    def dz(self) -> float:
        return copy_area.floor_offset(self.doc, self.items, self.opts()[1]) if self.items else 0.0

    def refresh(self):
        st = self.stage()
        ln, it = self.lines_items()
        move, target, angle, mirror = self.opts()
        what = cx.summary(len(ln), len(it), "Mover" if move else "Copiar", target.Label if target else None,
                          angle, mirror).rstrip(".")
        where = f" en {target.Label}" if target else ""
        show_step(self.panel.step, STEPS[st].format(what=what, where=where))
        self.panel.use_sel.setVisible(st == "elegir")
        self.panel.info.setText(what + "." if self.items else "")

    # ---- acciones
    def use_selection(self):
        items = copy_area.zone_items(Gui.Selection.getSelection())
        if not items:
            show_step(self.panel.step, "No hay nada útil seleccionado: pincha un conducto en la vista.")
            return
        self.items = items
        self.refresh()

    def _pick(self, pos):
        """Tramo de conducto bajo el ratón (o None)."""
        from .route_pick import snap_click
        from .route_tool import existing_lines
        lines = existing_lines(self.doc)
        hit = None
        try:
            oi = self.view.getObjectInfo(pos)
            if oi:
                hit = (oi["x"], oi["y"], oi["z"])
        except Exception:
            pass
        if hit is None:
            from .commands import _work_point_z
            hit = plane_point(self.view, pos, _work_point_z(self.doc))
        q = snap_click(hit, [ln for ln, _o in lines])
        if q is None:
            return None
        for ln, o in lines:
            if snap_click(q, [ln], tol=5.0) is not None:
                return o
        return None

    def _point(self, pos, z):
        x, y, _ = plane_point(self.view, pos, z)
        try:
            sp = Gui.Snapper.snap(pos, active=True)
            if sp is not None and getattr(Gui.Snapper, "snapInfo", None):
                x, y = sp.x, sp.y
        except Exception:
            pass
        return x, y

    def on_event(self, info):
        t = info.get("Type")
        if t == "SoKeyboardEvent" and info.get("State") == "DOWN":
            k = str(info.get("Key", "")).upper()
            if k == "ESCAPE":
                self.cancel()
            elif k == "BACKSPACE":
                self.back()
            return
        st = self.stage()
        if t == "SoLocation2Event" and st == "destino":
            self.show_preview(info["Position"])
            return
        if not (t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN"):
            return
        pos = info["Position"]
        if st == "elegir":
            line = self._pick(pos)
            if line is None:
                show_step(self.panel.step, "Ahí no hay conducto: " + STEPS["elegir"])
                return
            self.items = network_items(self.doc, line)
            self.refresh()
        elif st == "base":
            self.base = self._point(pos, self.z_from())
            self.refresh()
        else:
            self.finish(self._point(pos, self.z_from() + self.dz()))

    def back(self):
        if self.base is not None:
            self.base = None
            self._clear_preview()
        else:
            self.items = []
        self.refresh()

    def show_preview(self, pos):
        import Part
        x, y = self._point(pos, self.z_from() + self.dz())
        _move, _t, angle, mirror = self.opts()
        dx, dy, dz = x - self.base[0], y - self.base[1], self.dz()
        edges = []
        for o in self.lines_items()[0]:
            for e in getattr(o.Shape, "Edges", []):
                a = cx.transform(tuple(e.Vertexes[0].Point), self.base, dx, dy, dz, angle, mirror)
                b = cx.transform(tuple(e.Vertexes[-1].Point), self.base, dx, dy, dz, angle, mirror)
                edges.append(Part.LineSegment(App.Vector(*a), App.Vector(*b)).toShape())
        if not edges:
            return
        if self.preview is None:
            self.preview = self.doc.addObject("Part::Feature", "RedAire_VistaPrevia")
            try:
                self.preview.ViewObject.LineColor = (0.55, 0.55, 0.55)
                self.preview.ViewObject.LineWidth = 2
            except Exception:
                pass
        self.preview.Shape = Part.makeCompound(edges)

    def _clear_preview(self):
        if self.preview is not None:
            try:
                self.doc.removeObject(self.preview.Name)
            except Exception:
                pass
            self.preview = None

    def _stop(self):
        self._clear_preview()
        try:
            self.view.removeEventCallback("SoEvent", self.cb)
        except Exception:
            pass
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass

    def cancel(self):
        self._stop()
        show_step(self.panel.step, "Copia cancelada.")

    def finish(self, dest):
        move, target, angle, mirror = self.opts()
        dx, dy, dz = dest[0] - self.base[0], dest[1] - self.base[1], self.dz()
        self._stop()
        objects.begin(self.doc, "Mover red" if move else "Copiar red")
        made = copy_area.copy_zone(self.doc, self.items, dx, dy, dz, move, base=self.base, angle=angle,
                                   mirror=mirror)
        self.doc.recompute()
        from .commands import auto_calculate, next_hint
        try:
            auto_calculate(self.doc, show=False)
        finally:
            objects.end(self.doc)
        ln, it = self.lines_items()
        where = f" en {target.Label}" if target else ""
        own = [o for o in made if objects.proxy_type(o) == "RedAire_Network"]
        msg = (f"{'Movida' if move else 'Copiada'}{where}: {len(ln)} tramos y {len(it)} terminales/equipos"
               + (f", red nueva «{own[0].Label}»" if own else "") + ". Calculada. " + next_hint(self.doc))
        self.result = made
        show_step(self.panel.step, msg)
        App.Console.PrintMessage("RedAire: " + msg + "\n")
        return made


def start(doc=None, view=None):
    doc = doc or App.ActiveDocument
    items = copy_area.zone_items(Gui.Selection.getSelection()) if Gui.Selection.getSelection() else []
    return CopyTool(doc, view, items)


__all__ = ["start", "CopyTool", "network_items"]
