# SPDX-License-Identifier: GPL-3.0-or-later
"""Suelo en pendiente (rampas, zonas inclinadas): contorno + punto bajo y punto alto con su altura sobre la cota de
la planta. El cálculo avisa si bajo un conducto no queda la altura libre de paso (core/slope.py). Solo aviso."""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui
import Part

from ..core.slope import FloorSlope
from . import objects
from .route_tool import plane_point, show_step
from .zone_tool import ZoneTool

TYPE = "RedAire_FloorSlope"


class FloorSlopeObj(objects._Proxy):
    """Zona de suelo en pendiente de una planta."""
    TYPE = TYPE

    def __init__(self, obj):
        super().__init__(obj)
        g = "Suelo en pendiente"
        obj.addProperty("App::PropertyVectorList", "Puntos", g, "Contorno de la zona en planta")
        obj.addProperty("App::PropertyString", "Planta", g, "Planta a la que pertenece")
        obj.addProperty("App::PropertyVector", "PuntoBajo", g, "Punto bajo (x, y) y su cota absoluta (z), mm")
        obj.addProperty("App::PropertyVector", "PuntoAlto", g, "Punto alto (x, y) y su cota absoluta (z), mm")
        obj.addProperty("App::PropertyFloat", "Pendiente", g, "Pendiente (%), del punto bajo al alto")
        obj.setEditorMode("Pendiente", 1)
        obj.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
        obj.RedAirePlantilla = True

    def execute(self, obj):
        pts = list(obj.Puntos)
        if len(pts) < 3:
            return
        s = to_core(obj)
        obj.Pendiente = round(s.percent, 2)
        vs = [App.Vector(p.x, p.y, s.z_at(p.x, p.y) + 5.0) for p in pts]   # el contorno sobre el suelo inclinado
        w = Part.makePolygon(vs + [vs[0]])
        try:
            obj.Shape = Part.Face(w)
        except Exception:
            obj.Shape = w


def to_core(o) -> FloorSlope:
    lo, hi = o.PuntoBajo, o.PuntoAlto
    return FloorSlope(o.Label, [(p.x, p.y) for p in o.Puntos], (lo.x, lo.y, lo.z), (hi.x, hi.y, hi.z))


def slopes(doc) -> list:
    """[core.slope.FloorSlope] del documento."""
    return [to_core(o) for o in doc.Objects if objects.proxy_type(o) == TYPE and len(o.Puntos) >= 3]


def make_slope(points, low, high, floor=None, doc=None):
    """Crea la zona: ``points`` [(x, y)], ``low``/``high`` (x, y, altura sobre la cota de la planta en mm)."""
    doc = doc or App.ActiveDocument
    z0 = float(floor.Cota) if floor is not None else 0.0
    obj = doc.addObject("Part::FeaturePython", "SueloPendiente")
    FloorSlopeObj(obj)
    obj.Puntos = [App.Vector(x, y, z0) for x, y in points]
    obj.Planta = floor.Label if floor is not None else ""
    obj.PuntoBajo = App.Vector(low[0], low[1], z0 + low[2])
    obj.PuntoAlto = App.Vector(high[0], high[1], z0 + high[2])
    obj.Label = f"Suelo en pendiente {obj.Planta}".strip()
    try:
        obj.ViewObject.ShapeColor = (0.75, 0.6, 0.95)
        obj.ViewObject.Transparency = 70
        obj.ViewObject.LineColor = (0.45, 0.2, 0.75)
        obj.ViewObject.LineWidth = 3.0
    except Exception:
        pass
    obj.Proxy.execute(obj)
    doc.recompute()
    return obj


class SlopeTool(ZoneTool):
    """Guiado: 1) esquinas de la zona (Enter); 2) clic en el punto BAJO y su altura; 3) clic en el ALTO y la suya."""
    TITLE = "RedAire · suelo en pendiente"
    FINISH = "✔ Terminar el contorno"
    HELP = "RedAire_FloorSlope"

    def __init__(self, doc, floor, view=None):
        self.stage, self.low = "contorno", None
        super().__init__(doc, floor, view)

    def hint(self):
        if getattr(self, "stage", "contorno") == "contorno":
            show_step(self.panel.step, f"1/3 Pincha las esquinas de la zona con pendiente (rampa, zona inclinada): "
                                       f"llevas {len(self.pts)}. Enter termina el contorno.")
        elif self.stage == "bajo":
            show_step(self.panel.step, "2/3 Pincha el punto MÁS BAJO del suelo de la zona. Luego te pido su altura "
                                       "sobre la cota de la planta (0 si está a la cota).")
        else:
            show_step(self.panel.step, "3/3 Pincha el punto MÁS ALTO del suelo de la zona y te pido su altura. "
                                       "RedAire avisará donde bajo un conducto no quede la altura libre de paso.")

    def _ask(self, what: str):
        from .qt import QtWidgets
        v, ok = QtWidgets.QInputDialog.getDouble(Gui.getMainWindow(), "RedAire · suelo en pendiente",
                                                 f"Altura del suelo en el punto {what} sobre la cota de la planta (m):",
                                                 0.0, -5.0, 5.0, 3)
        return v * 1000.0 if ok else None

    def on_event(self, info):
        if self.stage == "contorno":
            return super().on_event(info)
        if self._panel_gone():
            return
        t = info.get("Type")
        if t == "SoKeyboardEvent" and info.get("State") == "DOWN" and str(info.get("Key", "")).upper() == "ESCAPE":
            self.cancel()
            return
        if not (t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN"):
            return
        x, y, _ = plane_point(self.view, info["Position"], self.z)
        self.pick(x, y)

    def pick(self, x: float, y: float, h=None):
        """Punto bajo o alto (``h`` en mm; sin ella, se pregunta)."""
        h = self._ask("bajo" if self.stage == "bajo" else "alto") if h is None else h
        if h is None:
            return None
        if self.stage == "bajo":
            self.low, self.stage = (x, y, h), "alto"
            self.hint()
            return None
        self._stop()
        objects.begin(self.doc, "Suelo en pendiente")
        self.result = make_slope(self.pts, self.low, (x, y, h), self.floor, self.doc)
        objects.end(self.doc)
        App.Console.PrintMessage(f"RedAire: {self.result.Label}: pendiente {self.result.Pendiente:.1f} %. Al calcular, "
                                 "se avisa si bajo un conducto no queda la altura libre de paso.\n")
        return self.result

    def finish(self):
        if self.stage != "contorno":
            return None
        if len(self.pts) < 3:
            show_step(self.panel.step, "Faltan esquinas: pincha al menos 3 (o Esc para salir).")
            return None
        self.stage = "bajo"
        self.hint()
        return None


def start(doc=None, view=None):
    from . import floors as fl
    doc = doc or App.ActiveDocument
    floor = fl.work_floor(doc, what="suelo en pendiente")
    if fl.floors(doc) and floor is None:
        return None
    Gui.Selection.clearSelection()
    return SlopeTool(doc, floor, view)
