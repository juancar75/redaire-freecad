# SPDX-License-Identifier: GPL-3.0-or-later
"""Zona de garaje: el contorno real del garaje en cada planta, dibujado por clics (modo guiado), tomado de
una polilínea cerrada del DXF o **pinchando dentro** (contorno cerrado sacado de muros, pilares y puertas del
plano, ``gui/arq_tool.region_at``; los núcleos y pilares que quedan dentro se descuentan si el técnico lo dice). Su área es la superficie útil de la planta y su contorno el de las zonas de
extracción (Voronoi)."""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui
import Part

from ..core import garage as gar
from . import objects
from .qt import QtWidgets
from .route_tool import keys_label, plane_point, show_step, step_label

TYPE = "RedAire_GarageZone"
CLOSE_PX = 12          # clic a menos de estos píxeles de la primera esquina: cierra


class GarageZone(objects._Proxy):
    """Contorno cerrado de la zona de garaje de una planta (Puntos en planta, a la cota del suelo)."""
    TYPE = TYPE

    def __init__(self, obj):
        super().__init__(obj)
        g = "Zona de garaje"
        obj.addProperty("App::PropertyVectorList", "Puntos", g, "Esquinas del contorno (cerrado)")
        obj.addProperty("App::PropertyString", "Planta", g, "Planta a la que pertenece")
        obj.addProperty("App::PropertyFloat", "Area", g, "Área de la zona (m²)")
        obj.setEditorMode("Area", 1)
        _discount_prop(obj)
        obj.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
        obj.RedAirePlantilla = True

    def execute(self, obj):
        pts = list(obj.Puntos)
        if len(pts) < 3:
            return
        obj.Area = gar.polygon_area([(p.x, p.y) for p in pts]) / 1e6 - float(getattr(obj, "Descuento", 0.0) or 0.0)
        w = Part.makePolygon(pts + [pts[0]])
        try:
            obj.Shape = Part.Face(w)
        except Exception:
            obj.Shape = w


def _discount_prop(obj) -> None:
    if not hasattr(obj, "Descuento"):
        obj.addProperty("App::PropertyFloat", "Descuento", "Zona de garaje",
                        "Superficie que se descuenta del contorno (m²): núcleos, pilares y huecos que quedan dentro, "
                        "si el técnico lo eligió al pinchar dentro")


def make_zone(points, floor=None, doc=None, discount: float = 0.0):
    """Crea la zona con sus esquinas [(x, y)] a la cota del suelo de ``floor`` y pone su área (sumada a las
    otras zonas de la planta) como superficie útil de la planta. ``discount``: m² que se restan (huecos)."""
    doc = doc or App.ActiveDocument
    z = float(floor.Cota) + 5.0 if floor is not None else 0.0
    obj = doc.addObject("Part::FeaturePython", "ZonaGaraje")
    GarageZone(obj)
    obj.Puntos = [App.Vector(x, y, z) for x, y in points]
    obj.Planta = floor.Label if floor is not None else ""
    obj.Label = f"Zona garaje {obj.Planta}".strip()
    if discount:
        _discount_prop(obj)
        obj.Descuento = float(discount)
    try:
        obj.ViewObject.ShapeColor = (0.95, 0.85, 0.35)
        obj.ViewObject.Transparency = 75
        obj.ViewObject.LineColor = (0.85, 0.55, 0.0)
        obj.ViewObject.LineWidth = 3.0
    except Exception:
        pass
    obj.Proxy.execute(obj)
    if floor is not None and hasattr(floor, "SuperficieUtil"):
        floor.SuperficieUtil = round(floor_area(doc, floor), 1)
    doc.recompute()
    return obj


def zones_of(doc, floor):
    """Zonas de garaje de la planta."""
    return [o for o in doc.Objects if objects.proxy_type(o) == TYPE and getattr(o, "Planta", "") == floor.Label]


def floor_area(doc, floor) -> float:
    """Suma de las áreas (m²) de las zonas de garaje de la planta."""
    return sum(gar.polygon_area([(p.x, p.y) for p in o.Puntos]) / 1e6 - float(getattr(o, "Descuento", 0.0) or 0.0)
               for o in zones_of(doc, floor))


#: área mínima de una polilínea seleccionada para tomarla como zona de garaje (mm²): 20 m², criterio RedAire para
#: no tomar por error la cara de un pilar o de un cuadro
MIN_ZONE_MM2 = 20.0e6
#: área mínima de la polilínea de un local (zonas comunes, viviendas): 1 m² (un aseo pequeño), criterio RedAire para
#: no tomar el contorno de un símbolo o de una caja del DXF
MIN_ROOM_MM2 = 1.0e6


def selected_closed_wire(min_area_mm2: float = MIN_ZONE_MM2):
    """Esquinas [(x, y)] de la polilínea cerrada seleccionada (objeto propio o la del DXF que contiene la arista
    pinchada); None si no hay. ``min_area_mm2``: área mínima (garaje 20 m²; locales y viviendas, la suya)."""
    try:
        sels = Gui.Selection.getSelectionEx()
    except Exception:
        return None
    for sel in sels:
        if objects.proxy_type(sel.Object):
            continue          # un objeto de RedAire (cuadro, detector…) que quedó seleccionado de un clic anterior
        shape = getattr(sel.Object, "Shape", None)
        if shape is None:
            continue
        picked = [s for s in getattr(sel, "SubObjects", []) if getattr(s, "ShapeType", "") == "Edge"]
        for w in getattr(shape, "Wires", []) or []:
            if not w.isClosed():
                continue
            if picked:
                mids = {tuple(round(c) for c in e.CenterOfMass) for e in w.Edges}
                if not any(tuple(round(c) for c in e.CenterOfMass) in mids for e in picked):
                    continue
            pts = [(v.Point.x, v.Point.y) for v in w.OrderedVertexes]
            zs = [v.Point.z for v in w.OrderedVertexes]
            if len(pts) >= 3 and max(zs) - min(zs) < 1.0 and gar.polygon_area(pts) >= min_area_mm2:
                return pts            # contorno horizontal y de tamaño de garaje (no la cara de una caja)
    return None


class ZonePanel:
    """Panel de tarea: recuadro amarillo, teclas y botones."""

    def getStandardButtons(self):
        """Aceptar, Cancelar y Ayuda («?»: ficha de la herramienta)."""
        from .qt import QtWidgets
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        from .whatsthis import show
        show(getattr(self.tool, "HELP", "RedAire_GarageArea"))

    def __init__(self, tool):
        self.tool = tool
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle(getattr(tool, "TITLE", "RedAire · zona de garaje"))
        lay = QtWidgets.QVBoxLayout(w)
        self.step = step_label()
        lay.addWidget(self.step)
        lay.addWidget(keys_label("Teclas: Retroceso deshace la última esquina · I pinchar dentro · L elegir "
                                 "polilínea · Enter termina · Esc cancela"))
        self.inside = QtWidgets.QPushButton("▣ Pinchar dentro (contorno sacado del plano)")
        self.inside.setCheckable(True)
        self.inside.setToolTip("Un clic dentro del recinto: RedAire saca su contorno cerrado de los muros, pilares y "
                               "puertas del plano y te enseña el área para que la aceptes.")
        self.inside.toggled.connect(tool.set_inside)
        lay.addWidget(self.inside)
        self.poly = QtWidgets.QPushButton("⬚ Elegir una polilínea cerrada del plano")
        self.poly.setCheckable(True)
        self.poly.setToolTip("Un clic sobre (o dentro de) una polilínea cerrada del DXF: su contorno pasa a ser el del "
                             "recinto y ves su área para aceptarla.")
        self.poly.toggled.connect(tool.set_poly)
        lay.addWidget(self.poly)
        b = QtWidgets.QPushButton(getattr(tool, "FINISH", "✔ Terminar la zona"))
        b.setMinimumHeight(30)
        b.clicked.connect(tool.finish)
        lay.addWidget(b)

    def accept(self):
        self.tool.finish()
        return True

    def reject(self):
        self.tool.cancel()
        return True


class ZoneTool:
    """Dibujar el contorno de la zona de garaje por clics en la planta activa."""

    def __init__(self, doc, floor, view=None):
        self.doc, self.floor = doc, floor
        self.view = view or Gui.ActiveDocument.ActiveView
        self.z = float(floor.Cota) if floor is not None else 0.0
        self.pts = []
        self.result = None
        self.region = None             # recinto sacado del plano al pinchar dentro (arq.Region)
        self.preview = None
        self.inside = False
        self.polymode = False
        self.panel = ZonePanel(self)
        self.cb = self.view.addEventCallback("SoEvent", self.on_event)
        try:
            Gui.Control.showDialog(self.panel)
        except Exception:
            pass
        self.hint()

    def hint(self):
        area = gar.polygon_area(self.pts) / 1e6 if len(self.pts) >= 3 else 0.0
        show_step(self.panel.step, gar.zone_hint(len(self.pts), area))

    # ---------------------------------------------------------- pinchar dentro
    def set_inside(self, on: bool) -> None:
        """Modo «pinchar dentro»: el siguiente clic saca el contorno del plano."""
        from . import arq_tool
        if on and not arq_tool.has_plan(self.floor):
            show_step(self.panel.step, "Esta planta no tiene plano cargado: carga su DXF, DWG o PDF en «Plantas», o "
                                       "pincha las esquinas.")
            self.panel.inside.setChecked(False)
            return
        self.inside = bool(on)
        if self.panel.inside.isChecked() != self.inside:
            self.panel.inside.setChecked(self.inside)
        if on and self.polymode:
            self.set_poly(False)
        if on:
            show_step(self.panel.step, "Pincha DENTRO del recinto: saco su contorno de los muros, pilares y puertas "
                                       "del plano y te enseño el área.")
        else:
            self.hint()

    #: área mínima de la polilínea elegida (garaje 20 m²; locales, la suya)
    MIN_MM2 = MIN_ZONE_MM2

    def set_poly(self, on: bool) -> None:
        """Modo «elegir polilínea»: el siguiente clic toma la polilínea cerrada del plano que toca."""
        from . import arq_tool
        if on and not arq_tool.has_plan(self.floor):
            show_step(self.panel.step, "Esta planta no tiene plano cargado: carga su DXF, DWG o PDF en «Plantas», o "
                                       "pincha las esquinas.")
            self.panel.poly.setChecked(False)
            return
        self.polymode = bool(on)
        if self.panel.poly.isChecked() != self.polymode:
            self.panel.poly.setChecked(self.polymode)
        if on and self.inside:
            self.set_inside(False)
        if on:
            show_step(self.panel.step, "Pincha SOBRE una polilínea cerrada del plano (o dentro de ella): tomo su "
                                       "contorno y te enseño el área.")
        else:
            self.hint()

    def pick_poly(self, x: float, y: float):
        """Contorno de la polilínea cerrada del plano junto al clic; queda como esquinas propuestas."""
        from . import arq_tool
        try:
            reg = arq_tool.polyline_at(self.floor, x, y, self.MIN_MM2)
        except (OSError, ValueError) as e:
            show_step(self.panel.step, f"No se pudo leer el plano: {e}")
            return None
        if reg is None:
            show_step(self.panel.step, f"Ahí no hay una polilínea cerrada de al menos {self.MIN_MM2 / 1e6:g} m². "
                      "Pincha sobre otra, usa «Pinchar dentro» (I) si el contorno son líneas sueltas, o pincha las "
                      "esquinas.")
            return None
        self.region = reg
        self.pts = list(reg.outline)
        self._show_preview()
        self.hint()
        show_step(self.panel.step, f"Polilínea del plano: {len(self.pts)} esquinas, {reg.area_m2:.2f} m².\nSi es esta, "
                  "Enter o «Terminar». Si no, pincha otra; Retroceso la quita.")
        return reg

    def _show_preview(self) -> None:
        from . import arq_tool
        arq_tool.remove_obj(self.doc, self.preview)
        self.preview = None
        if len(self.pts) < 3:
            return
        z = self.z + 15.0
        o = self.preview = self.doc.addObject("Part::Feature", "ContornoPropuesto")
        o.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
        o.RedAirePlantilla = True
        o.Shape = Part.makePolygon([App.Vector(x, y, z) for x, y in self.pts + [self.pts[0]]])
        try:
            o.ViewObject.LineColor = (0.95, 0.4, 0.0)
            o.ViewObject.LineWidth = 4.0
        except Exception:
            pass
        try:
            self.doc.recompute()
        except Exception:
            pass

    def pick_inside(self, x: float, y: float):
        """Contorno del recinto alrededor de (x, y) desde el plano de la planta; queda como esquinas propuestas."""
        from . import arq_tool
        try:
            reg, how = arq_tool.region_at(self.floor, x, y)
        except (OSError, ValueError) as e:
            show_step(self.panel.step, f"No se pudo leer el plano: {e}")
            return None
        if reg is None:
            show_step(self.panel.step, "Ahí no hay un recinto cerrado en el plano (" + how + "). Pincha en otro "
                      "sitio, revisa las capas en «Reconocer plano» o desactiva «Pinchar dentro» y pincha las "
                      "esquinas.")
            return None
        self.region = reg
        self.pts = list(reg.outline)
        self._show_preview()
        self.hint()
        show_step(self.panel.step, f"Contorno sacado del plano: {arq_tool.region_text(reg)} ({how}).\nSi es este, "
                  "Enter o «Terminar». Si no, pincha dentro de otro sitio; Retroceso lo quita.")
        return reg

    def on_event(self, info):
        t = info.get("Type")
        if t == "SoKeyboardEvent" and info.get("State") == "DOWN":
            k = str(info.get("Key", "")).upper()
            if k in ("RETURN", "ENTER"):
                self.finish()
            elif k == "ESCAPE":
                self.cancel()
            elif k in ("BACKSPACE", "DELETE") and self.pts:
                if self.region is not None:        # el contorno del plano se quita entero
                    self.pts, self.region = [], None
                else:
                    self.pts.pop()
                self._show_preview()
                self.hint()
            elif k == "I":
                self.set_inside(not self.inside)
            elif k == "L":
                self.set_poly(not self.polymode)
            return
        if not (t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN"):
            return
        pos = info["Position"]
        x, y, _ = plane_point(self.view, pos, self.z)
        if self.inside:
            self.pick_inside(x, y)
            return
        if self.polymode:
            self.pick_poly(x, y)
            return
        if self.region is not None:                # se sigue a mano: el contorno propuesto pasa a esquinas
            self.region = None
        from .floors import draft_snap
        x, y = draft_snap(pos, x, y, self.z)
        if len(self.pts) >= 3:
            a = self.view.getPoint(*pos)
            b = self.view.getPoint(pos[0] + CLOSE_PX, pos[1])
            tol = max((b - a).Length, 1.0)
            if ((x - self.pts[0][0]) ** 2 + (y - self.pts[0][1]) ** 2) ** 0.5 <= tol:
                self.finish()
                return
        self.pts.append((x, y))
        self.hint()

    def _stop(self):
        from . import arq_tool
        arq_tool.remove_obj(self.doc, self.preview)
        self.preview = None
        try:
            self.view.removeEventCallback("SoEvent", self.cb)
        except Exception:
            pass
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass

    def finish(self):
        if len(self.pts) < 3:
            show_step(self.panel.step, "Faltan esquinas: pincha al menos 3 (o Esc para salir).")
            return None
        discount = self.ask_discount()
        if discount is None:
            return None
        self._stop()
        objects.begin(self.doc, "Zona de garaje")
        self.result = make_zone(self.pts, self.floor, self.doc, discount)
        objects.end(self.doc)
        extra = f", descontados {discount:.2f} m² de núcleos y pilares" if discount else ""
        App.Console.PrintMessage(f"RedAire: {self.result.Label}: {self.result.Area:.1f} m² "
                                 f"(superficie útil de la planta{extra}).\n")
        return self.result

    def ask_discount(self):
        """Si el contorno salió del plano con huecos dentro (núcleos, pilares): ¿se descuentan? 0, m² o None."""
        reg = self.region
        if reg is None or not reg.holes:
            return 0.0
        try:
            from .qt import QtWidgets
            mb = QtWidgets.QMessageBox
            ans = mb.question(Gui.getMainWindow(), "RedAire · Superficie útil",
                              f"El contorno mide {reg.area_m2:.2f} m² y dentro hay {len(reg.holes)} núcleo(s), pilar(es) o "
                              f"hueco(s) que suman {reg.holes_m2:.2f} m².\n\n¿Los descuento de la superficie útil? "
                              f"(Sí: {reg.net_m2:.2f} m²; No: {reg.area_m2:.2f} m²)",
                              mb.Yes | mb.No | mb.Cancel, mb.Yes)
        except Exception:
            return reg.holes_m2
        if ans == mb.Cancel:
            return None
        return reg.holes_m2 if ans == mb.Yes else 0.0

    def cancel(self):
        self._stop()


def start(doc=None, view=None):
    """Zona de garaje de la planta activa: de la polilínea cerrada seleccionada o por clics."""
    from . import floors as fl
    doc = doc or App.ActiveDocument
    fls = fl.floors(doc)
    floor = next((x for x in fls if x.Label == fl._active_label()), fls[0] if fls else None)
    pts = selected_closed_wire()
    if pts:
        objects.begin(doc, "Zona de garaje")
        z = make_zone(pts, floor, doc)
        objects.end(doc)
        msg = (f"{z.Label}: tomada de la polilínea seleccionada, {gar.polygon_area(pts) / 1e6:.1f} m² (superficie "
               "útil de la planta). Si no era esa, deshaz (Ctrl+Z) y pincha las esquinas.")
        App.Console.PrintMessage("RedAire: " + msg + "\n")
        try:
            Gui.getMainWindow().statusBar().showMessage("RedAire: " + msg, 20000)
        except Exception:
            pass
        return z
    Gui.Selection.clearSelection()
    return ZoneTool(doc, floor, view)
