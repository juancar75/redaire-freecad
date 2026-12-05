# SPDX-License-Identifier: GPL-3.0-or-later
"""Vigas y pilares: el técnico los dibuja sobre el DXF (clics o contornos cerrados del DXF) con su descuelgue y
su sección. RedAire los tiene en cuenta al trazar conductos (recuadro amarillo, core/structure.py) y en
*Interferencias y pasos de muro*."""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui
import Part

from ..core import structure as st
from . import objects
from .qt import QtWidgets
from .route_tool import keys_label, plane_point, show_step, step_label

TYPE = "RedAire_Structure"
PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"


def ceiling_of(floor) -> float:
    """Cota del techo de la planta: suelo + altura libre (garaje) o, sin ella, el suelo de la de encima
    (o suelo + 3500 mm, criterio RedAire)."""
    from . import floors as fl
    h = getattr(floor, "AlturaLibre", 0)
    h = float(getattr(h, "Value", h) or 0)
    if h > 0:
        return float(floor.Cota) + h
    fls = fl.floors(floor.Document)
    up = [f for f in fls if f.Cota > floor.Cota]
    return float(up[0].Cota) if up else float(floor.Cota) + 3500.0


class StructElement(objects._Proxy):
    """Viga (descuelgue) o pilar: huella en planta (Puntos) y alturas."""
    TYPE = TYPE

    def __init__(self, obj, kind: str = "viga"):
        super().__init__(obj)
        g = "Estructura"
        obj.addProperty("App::PropertyEnumeration", "Tipo", g, "viga o pilar")
        obj.Tipo = ["viga", "pilar"]
        obj.Tipo = kind
        obj.addProperty("App::PropertyVectorList", "Puntos", g, "Huella en planta (contorno cerrado)")
        obj.addProperty("App::PropertyString", "Planta", g, "Planta")
        obj.addProperty("App::PropertyFloat", "Suelo", g, "Cota del suelo de la planta (mm)")
        obj.addProperty("App::PropertyFloat", "Techo", g,
                        "Cota del techo (mm): suelo + altura libre de la planta o, sin ella, suelo de la de encima")
        obj.addProperty("App::PropertyFloat", "Descuelgue", g,
                        "Viga: lo que baja bajo el techo (mm). Sin altura libre en la planta, el canto con forjado")
        obj.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
        obj.RedAirePlantilla = True

    def element(self, obj) -> st.Element:
        poly = [(p.x, p.y) for p in obj.Puntos]
        z0 = obj.Techo - obj.Descuelgue if obj.Tipo == "viga" else obj.Suelo
        return st.Element(obj.Tipo, obj.Label, poly, z0, obj.Techo)

    def execute(self, obj):
        pts = list(obj.Puntos)
        if len(pts) < 3:
            return
        e = self.element(obj)
        base = [App.Vector(x, y, e.z0) for x, y in e.poly]
        try:
            face = Part.Face(Part.makePolygon(base + [base[0]]))
            obj.Shape = face.extrude(App.Vector(0, 0, max(e.z1 - e.z0, 1.0)))
        except Exception:
            obj.Shape = Part.makePolygon(base + [base[0]])


def make_element(kind, poly, floor, doc=None, descuelgue: float = 0.0, name: str = ""):
    """Crea una viga o un pilar con su huella ``poly`` [(x, y)] en la planta ``floor``."""
    doc = doc or App.ActiveDocument
    obj = doc.addObject("Part::FeaturePython", "Viga" if kind == "viga" else "Pilar")
    StructElement(obj, kind)
    z = float(floor.Cota) if floor is not None else 0.0
    obj.Puntos = [App.Vector(x, y, z) for x, y in poly]
    obj.Planta = floor.Label if floor is not None else ""
    obj.Suelo = z
    obj.Techo = ceiling_of(floor) if floor is not None else 3000.0
    obj.Descuelgue = float(descuelgue)
    n = sum(1 for o in doc.Objects if objects.proxy_type(o) == TYPE and o.Tipo == kind)
    obj.Label = name or f"{'V' if kind == 'viga' else 'P'}-{n}"
    try:
        obj.ViewObject.ShapeColor = (0.6, 0.6, 0.62) if kind == "viga" else (0.45, 0.45, 0.5)
        obj.ViewObject.Transparency = 50
    except Exception:
        pass
    obj.Proxy.execute(obj)
    return obj


def elements(doc, with_bim: bool = True) -> list:
    """Vigas y pilares dibujados del documento como core.structure.Element (``with_bim`` False: sin los
    tomados del modelo BIM, que Interferencias ya cruza como sólidos)."""
    out = []
    for o in doc.Objects if doc is not None else []:
        if not with_bim and getattr(o, "OrigenBIM", ""):
            continue
        if objects.proxy_type(o) == TYPE and len(o.Puntos) >= 3:
            out.append(o.Proxy.element(o))
    return out


BIM_TYPES = {"Beam": "viga", "Column": "pilar"}


def bim_members(doc) -> list:
    """Vigas y pilares del modelo BIM importado (IfcType Beam / Column, p. ej. de un IFC de estructura):
    [(objeto, tipo, huella, z0, z1)]."""
    out = []
    for o in doc.Objects:
        kind = BIM_TYPES.get(str(getattr(o, "IfcType", "") or ""))
        if kind is None or objects.proxy_type(o):
            continue
        sh = getattr(o, "Shape", None)
        try:
            if sh is None or sh.isNull():
                continue
            pts = [(v.Point.x, v.Point.y) for v in sh.Vertexes]
            bb = sh.BoundBox
        except Exception:
            continue
        poly = st.oriented_rect(pts)
        if len(poly) == 4:
            out.append((o, kind, poly, float(bb.ZMin), float(bb.ZMax)))
    return out


def from_bim(doc) -> int:
    """Crea (o pone al día) las vigas y pilares de RedAire desde los del modelo BIM. Devuelve cuántos."""
    from . import floors as fl
    have = {getattr(o, "OrigenBIM", ""): o for o in doc.Objects if objects.proxy_type(o) == TYPE}
    n = 0
    for src, kind, poly, z0, z1 in bim_members(doc):
        floor = fl.floor_for_z(doc, z0 + 1.0)
        o = have.get(src.Name)
        if o is None:
            o = make_element(kind, poly, floor, doc, name=f"{src.Label}")
            o.addProperty("App::PropertyString", "OrigenBIM", "Estructura", "Objeto del modelo BIM del que sale")
            o.OrigenBIM = src.Name
        else:
            o.Puntos = [App.Vector(x, y, z0) for x, y in poly]
        o.Suelo, o.Techo = z0, z1
        o.Descuelgue = z1 - z0 if kind == "viga" else 0.0
        o.Proxy.execute(o)
        try:
            o.ViewObject.Visibility = False             # ya se ve el del BIM
        except Exception:
            pass
        n += 1
    doc.recompute()
    return n


def selected_closed_polys():
    """Contornos cerrados seleccionados (del DXF o sueltos): [[(x, y)]]."""
    out = []
    try:
        sels = Gui.Selection.getSelectionEx()
    except Exception:
        return out
    for sel in sels:
        shape = getattr(sel.Object, "Shape", None)
        if shape is None:
            continue
        picked = [s for s in getattr(sel, "SubObjects", []) if getattr(s, "ShapeType", "") == "Edge"]
        mids = {tuple(round(c) for c in e.CenterOfMass) for e in picked}
        for w in getattr(shape, "Wires", []) or []:
            if not w.isClosed():
                continue
            if mids and not any(tuple(round(c) for c in e.CenterOfMass) in mids for e in w.Edges):
                continue
            pts = [(v.Point.x, v.Point.y) for v in w.OrderedVertexes]
            if len(pts) >= 3:
                out.append(pts)
    return out


def _param(name, default):
    try:
        return App.ParamGet(PARAMS).GetFloat(name, default)
    except Exception:
        return default


def _set_param(name, v):
    try:
        App.ParamGet(PARAMS).SetFloat(name, float(v))
    except Exception:
        pass


class StructPanel:
    def getStandardButtons(self):
        """Aceptar, Cancelar y Ayuda («?»: ficha de la herramienta)."""
        from .qt import QtWidgets
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        from .whatsthis import show
        show("RedAire_Structure")

    def __init__(self, tool):
        self.tool = tool
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · vigas y pilares")
        lay = QtWidgets.QFormLayout(w)
        self.step = step_label()
        lay.addRow(self.step)
        lay.addRow(keys_label("Teclas: Retroceso deshace el último · Enter o Esc termina"))
        self.mode = QtWidgets.QComboBox()
        self.mode.addItems(["viga", "pilar"])
        self.mode.setCurrentText(tool.kind)
        self.mode.currentTextChanged.connect(tool.set_mode)
        lay.addRow("Dibujar", self.mode)

        def spin(name, default, tip):
            sp = QtWidgets.QDoubleSpinBox()
            sp.setRange(0, 5000)
            sp.setDecimals(0)
            sp.setSingleStep(50)
            sp.setSuffix(" mm")
            sp.setValue(_param(name, default))
            sp.setToolTip(tip)
            sp.valueChanged.connect(lambda v, n=name: _set_param(n, v))
            return sp
        self.width = spin("VigaAncho", 400.0, "Ancho de la viga (mm)")
        lay.addRow("Ancho de viga", self.width)
        self.depth = spin("VigaDescuelgue", 600.0, "Lo que baja la viga bajo el techo (mm)")
        lay.addRow("Descuelgue de viga", self.depth)
        self.ca = spin("PilarA", 400.0, "Lado a (o Ø) del pilar (mm)")
        lay.addRow("Pilar: lado a / Ø", self.ca)
        self.cb = spin("PilarB", 400.0, "Lado b del pilar (mm)")
        lay.addRow("Pilar: lado b", self.cb)
        self.circ = QtWidgets.QCheckBox("Pilar circular")
        lay.addRow(self.circ)
        take = QtWidgets.QPushButton("Tomar del DXF (contornos cerrados seleccionados)")
        take.clicked.connect(tool.from_selection)
        lay.addRow(take)
        bim = QtWidgets.QPushButton("Tomar del modelo BIM (vigas y pilares del IFC)")
        bim.clicked.connect(tool.take_bim)
        lay.addRow(bim)
        end = QtWidgets.QPushButton("✔ Terminar")
        end.clicked.connect(tool.finish)
        lay.addRow(end)
        self.status = QtWidgets.QLabel("")
        self.status.setWordWrap(True)
        lay.addRow(self.status)

    def accept(self):
        self.tool.finish()
        return True

    def reject(self):
        self.tool.finish()
        return True


class StructTool:
    """Clics en la planta activa: viga = inicio y final del eje; pilar = su centro."""

    def __init__(self, doc, floor, view=None, kind: str = "viga"):
        self.doc, self.floor, self.kind = doc, floor, kind
        self.view = view or Gui.ActiveDocument.ActiveView
        self.z = float(floor.Cota) if floor is not None else 0.0
        self.start_pt = None
        self.made = []
        self.panel = StructPanel(self)
        self.cb = self.view.addEventCallback("SoEvent", self.on_event)
        try:
            Gui.Control.showDialog(self.panel)
        except Exception:
            pass
        self.hint()

    def hint(self):
        txt = st.tool_hint(self.kind, 1 if self.start_pt else 0)
        n = len(bim_members(self.doc))
        if n and not self.made:
            txt += f"\nHay {n} vigas o pilares en el modelo BIM: pulsa «Tomar del modelo BIM»."
        show_step(self.panel.step, txt)
        self.panel.status.setText(f"{len(self.made)} elemento(s) dibujados")

    def set_mode(self, kind):
        self.kind = kind
        self.start_pt = None
        self.hint()

    def _add(self, kind, poly):
        self.doc.openTransaction("Viga" if kind == "viga" else "Pilar")
        o = make_element(kind, poly, self.floor, self.doc, self.panel.depth.value() if kind == "viga" else 0.0)
        self.doc.commitTransaction()
        self.made.append(o)
        return o

    def take_bim(self):
        n = from_bim(self.doc)
        self.panel.status.setText(f"{n} vigas y pilares tomados del modelo BIM")
        return n

    def from_selection(self):
        polys = selected_closed_polys()
        for p in polys:
            self._add(self.kind, p)
        self.doc.recompute()
        self.hint()
        return len(polys)

    def on_event(self, info):
        t = info.get("Type")
        if t == "SoKeyboardEvent" and info.get("State") == "DOWN":
            k = str(info.get("Key", "")).upper()
            if k in ("RETURN", "ENTER", "ESCAPE"):
                self.finish()
            elif k in ("BACKSPACE", "DELETE"):
                if self.start_pt is not None:
                    self.start_pt = None
                elif self.made:
                    o = self.made.pop()
                    self.doc.removeObject(o.Name)
                self.hint()
            return
        if not (t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN"):
            return
        pos = info["Position"]
        x, y, _ = plane_point(self.view, pos, self.z)
        try:
            sp = Gui.Snapper.snap(pos, active=True)
            if sp is not None and getattr(Gui.Snapper, "snapInfo", None):
                x, y = sp.x, sp.y
        except Exception:
            pass
        p = self.panel
        if self.kind == "pilar":
            self._add("pilar", st.column_footprint((x, y), p.ca.value(), p.cb.value(), p.circ.isChecked()))
        elif self.start_pt is None:
            self.start_pt = (x, y)
        else:
            poly = st.beam_footprint(self.start_pt, (x, y), p.width.value())
            self.start_pt = None
            if poly:
                self._add("viga", poly)
        self.doc.recompute()
        self.hint()

    def finish(self):
        try:
            self.view.removeEventCallback("SoEvent", self.cb)
        except Exception:
            pass
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        return self.made


def start(doc=None, view=None, kind: str = "viga"):
    """Vigas y pilares en la planta activa."""
    from . import floors as fl
    doc = doc or App.ActiveDocument
    fls = fl.floors(doc)
    floor = next((x for x in fls if x.Label == fl._active_label()), fls[0] if fls else None)
    return StructTool(doc, floor, view, kind)
