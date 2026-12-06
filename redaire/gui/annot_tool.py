# SPDX-License-Identifier: GPL-3.0-or-later
"""Texto libre y cotas en el plano (como «Insertar texto», «Poner cota» y «Medir» de EasyDuct), guiados:

* **Texto en el plano**: escribe el texto (varias líneas), elige tamaño y giro y pincha dónde va; cada clic pone
  otro igual hasta Esc.
* **Medir y acotar**: pincha el primer punto y el segundo (se enganchan a la plantilla) y RedAire dice la
  distancia; con «Solo medir» termina ahí, si no, el tercer clic coloca la línea de cota.

Salen en la vista, en el DXF de cada planta (capas RA_TEXTOS y RA_COTAS) y en las láminas con cajetín. Cada
texto o cota es un paso de Ctrl+Z."""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

from ..core import annot
from . import objects
from .qt import QtWidgets
from .route_tool import keys_label, plane_point, show_step, step_label

TAG = "RedAireAnotacion"


def _h_model() -> float:
    """Altura del texto de las etiquetas (mm de modelo): la de la configuración."""
    try:
        from ..core import labels, load_config
        return float(labels._cfg(load_config(objects.CONFIG_PATH))["altura_texto"])
    except Exception:
        return 150.0


def _floor_z(doc) -> float:
    """Cota del plano de la planta activa (su suelo), un poco por encima para verse sobre la plantilla."""
    from . import floors as fl
    fls = fl.floors(doc)
    f = next((x for x in fls if x.Label == fl._active_label()), fls[0] if fls else None)
    return (float(f.Cota) if f is not None else 0.0) + 10.0


def _props(o, kind):
    o.addProperty("App::PropertyString", TAG, "RedAire", "Anotación del plano: texto | cota")
    setattr(o, TAG, kind)


def _view_text(doc, at, text, name="Texto"):
    """Texto visible en la vista 3D (anotación de FreeCAD)."""
    t = doc.addObject("App::Annotation", name)
    try:
        t.LabelText = (text or "").split("\n")
        t.Position = App.Vector(*at)
    except Exception:
        pass
    return t


@objects.undoable("Texto en el plano")
def make_text(doc, at, text: str, size: str = "normal", angle: float = 0.0):
    """Texto libre en el punto ``at`` (x, y, z)."""
    o = _view_text(doc, at, text)
    _props(o, "texto")
    o.addProperty("App::PropertyString", "Texto", "RedAire", "Texto (varias líneas con \\n)")
    o.addProperty("App::PropertyString", "Tamano", "RedAire", "normal | grande | muy grande (× altura de etiquetas)")
    o.addProperty("App::PropertyFloat", "Angulo", "RedAire", "Giro del texto en planta (grados)")
    o.addProperty("App::PropertyVector", "Punto", "RedAire", "Punto de inserción (centro del texto)")
    o.Texto, o.Tamano, o.Angulo, o.Punto = text, size if size in annot.SIZES else "normal", float(angle), App.Vector(*at)
    o.Label = "Texto: " + (text.split("\n")[0][:30] if text else "")
    return o


@objects.undoable("Cota")
def make_dim(doc, p1, p2, q=None, unit: str = "m"):
    """Cota entre p1 y p2 (x, y, z); la línea de cota pasa por q (o a una altura de texto si no se da)."""
    import Part
    h = _h_model()
    off = annot.offset_for(p1[:2], p2[:2], q[:2]) if q is not None else 2 * h
    n = annot.Note("cota", p1[2], p1=p1[:2], p2=p2[:2], offset=off, unit=unit)
    lines, txs = annot.geometry(n, h)
    z = p1[2]
    o = doc.addObject("Part::Feature", "Cota")
    o.Shape = Part.makeCompound([Part.LineSegment(App.Vector(a[0], a[1], z), App.Vector(b[0], b[1], z)).toShape()
                                 for a, b in lines])
    _props(o, "cota")
    for nm, doc_ in (("P1", "Primer punto"), ("P2", "Segundo punto")):
        o.addProperty("App::PropertyVector", nm, "RedAire", doc_)
    o.addProperty("App::PropertyFloat", "Desfase", "RedAire", "Distancia de la línea de cota a los puntos (mm)")
    o.addProperty("App::PropertyString", "Unidad", "RedAire", "m | mm | cm")
    o.addProperty("App::PropertyString", "TextoCota", "RedAire", "Texto en vez de la medida (vacío = la medida)")
    o.P1, o.P2, o.Desfase, o.Unidad = App.Vector(*p1), App.Vector(*p2), float(off), unit
    val = annot.fmt(annot.distance(p1[:2], p2[:2]), unit)
    o.Label = f"Cota {val} {unit}"
    if txs:
        (tx, ty), _t, _h, _a = txs[0]
        t = _view_text(doc, (tx, ty, z), val, "CotaTexto")
        o.addProperty("App::PropertyLink", "TextoVista", "RedAire", "Texto de la medida en la vista")
        o.TextoVista = t
    try:
        o.ViewObject.LineColor = (0.55, 0.45, 0.0)
    except Exception:
        pass
    return o


def collect(doc):
    """[annot.Note] de los textos y cotas del documento."""
    out = []
    for o in doc.Objects:
        kind = getattr(o, TAG, "")
        try:
            if kind == "texto":
                p = o.Punto
                out.append(annot.Note("texto", float(p.z), at=(p.x, p.y), text=str(o.Texto or ""),
                                      size=annot.SIZES.get(str(o.Tamano), 1.0), angle=float(o.Angulo or 0.0)))
            elif kind == "cota":
                a, b = o.P1, o.P2
                out.append(annot.Note("cota", float(a.z), p1=(a.x, a.y), p2=(b.x, b.y), offset=float(o.Desfase),
                                      unit=str(o.Unidad or "m"), text=str(getattr(o, "TextoCota", "") or "")))
        except Exception:
            continue
    return out


# ---------------------------------------------------------------- herramientas guiadas
TEXT_STEPS = {
    "escribe": "Paso 1 de 2 · Escribe el texto (Intro = otra línea), elige tamaño y giro.",
    "clic": "Paso 2 de 2 · Pincha en el plano dónde va el texto (su centro). Cada clic pone otro igual.",
}
DIM_STEPS = {
    1: "Paso 1 de 3 · Pincha el PRIMER punto que quieres medir (se engancha a la plantilla).",
    2: "Paso 2 de 3 · Pincha el SEGUNDO punto.",
    3: "Paso 3 de 3 · Pincha dónde va la LÍNEA DE COTA (a un lado de los puntos).",
}


class _Panel:
    HELP = ""

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Close | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        from .whatsthis import show
        show(self.HELP)

    def reject(self):
        self.tool.finish()
        return True

    def accept(self):
        return self.reject()


class TextPanel(_Panel):
    HELP = "RedAire_Text"

    def __init__(self, tool):
        self.tool = tool
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · texto en el plano")
        lay = QtWidgets.QVBoxLayout(w)
        self.step = step_label()
        lay.addWidget(self.step)
        lay.addWidget(keys_label("Teclas: Esc termina · Ctrl+Z quita el último texto"))
        self.text = QtWidgets.QPlainTextEdit()
        self.text.setPlaceholderText("Ej.: Sala de ventiladores / Ver detalle 3")
        self.text.setMaximumHeight(90)
        self.text.textChanged.connect(tool.refresh)
        lay.addWidget(self.text)
        f = QtWidgets.QFormLayout()
        self.size = QtWidgets.QComboBox()
        self.size.addItems(list(annot.SIZES))
        self.angle = QtWidgets.QDoubleSpinBox()
        self.angle.setRange(-360, 360)
        self.angle.setSuffix(" °")
        f.addRow("Tamaño", self.size)
        f.addRow("Giro", self.angle)
        lay.addLayout(f)
        self.info = QtWidgets.QLabel("")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)


class DimPanel(_Panel):
    HELP = "RedAire_Dimension"

    def __init__(self, tool):
        self.tool = tool
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · medir y acotar")
        lay = QtWidgets.QVBoxLayout(w)
        self.step = step_label()
        lay.addWidget(self.step)
        lay.addWidget(keys_label("Teclas: Retroceso quita el último punto · Esc termina · Ctrl+Z quita la última cota"))
        f = QtWidgets.QFormLayout()
        self.only = QtWidgets.QCheckBox("Solo medir (no dejar cota en el plano)")
        self.unit = QtWidgets.QComboBox()
        self.unit.addItems(list(annot.UNITS))
        f.addRow("", self.only)
        f.addRow("Unidad de la cota", self.unit)
        lay.addLayout(f)
        self.result = QtWidgets.QLabel("")
        self.result.setWordWrap(True)
        self.result.setStyleSheet("QLabel { font-size: 12pt; }")
        lay.addWidget(self.result)


class _Tool:
    def __init__(self, doc, view, panel_cls):
        self.doc = doc
        self.view = view or Gui.ActiveDocument.ActiveView
        self.z = _floor_z(doc)
        self.panel = panel_cls(self)
        self.cb = self.view.addEventCallback("SoEvent", self.on_event)
        try:
            Gui.Control.closeDialog()
            Gui.Control.showDialog(self.panel)
        except Exception:
            pass

    def point(self, pos):
        x, y, _ = plane_point(self.view, pos, self.z)
        try:
            sp = Gui.Snapper.snap(pos, active=True)
            if sp is not None and getattr(Gui.Snapper, "snapInfo", None):
                x, y = sp.x, sp.y
        except Exception:
            pass
        return (x, y, self.z)

    def on_event(self, info):
        t = info.get("Type")
        if t == "SoKeyboardEvent" and info.get("State") == "DOWN":
            k = str(info.get("Key", "")).upper()
            if k == "ESCAPE":
                self.finish()
            elif k == "BACKSPACE":
                self.back()
            return
        if t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN":
            self.click(self.point(info["Position"]))

    def back(self):
        pass

    def finish(self):
        try:
            self.view.removeEventCallback("SoEvent", self.cb)
        except Exception:
            pass
        try:
            Gui.Snapper.off()
        except Exception:
            pass
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        self.doc.recompute()


class TextTool(_Tool):
    def __init__(self, doc, view=None):
        self.placed = []
        super().__init__(doc, view, TextPanel)
        self.refresh()

    def text(self) -> str:
        return self.panel.text.toPlainText().strip()

    def refresh(self):
        show_step(self.panel.step, TEXT_STEPS["clic" if self.text() else "escribe"])

    def click(self, p):
        if not self.text():
            show_step(self.panel.step, "Falta el texto. " + TEXT_STEPS["escribe"])
            return None
        o = make_text(self.doc, p, self.text(), self.panel.size.currentText(), self.panel.angle.value())
        self.placed.append(o)
        self.panel.info.setText(f"{len(self.placed)} texto(s) puesto(s). Sale en el DXF y en la lámina con cajetín.")
        show_step(self.panel.step, "Texto puesto. " + TEXT_STEPS["clic"] + " Esc termina.")
        return o


class DimTool(_Tool):
    def __init__(self, doc, view=None):
        self.pts = []
        self.made = []
        super().__init__(doc, view, DimPanel)
        self.refresh()

    def refresh(self, done: str = ""):
        n = len(self.pts) + 1
        txt = DIM_STEPS[n]
        if n == 3 and self.panel.only.isChecked():
            txt = "Medido. Pincha otro primer punto para medir más, o Esc."
        show_step(self.panel.step, (done + " " if done else "") + txt)

    def back(self):
        if self.pts:
            self.pts.pop()
            self.refresh()

    def click(self, p):
        self.pts.append(p)
        if len(self.pts) == 2:
            d = annot.distance(self.pts[0][:2], self.pts[1][:2])
            dz = abs(self.pts[1][2] - self.pts[0][2])
            msg = f"Distancia: {annot.fmt(d, 'm')} m ({d:.0f} mm)" + (f", desnivel {dz:.0f} mm" if dz > 1 else "")
            self.panel.result.setText(msg)
            App.Console.PrintMessage("RedAire: " + msg + "\n")
            if self.panel.only.isChecked():
                self.pts = []
                self.refresh("Medido.")
                return None
            self.refresh()
            return None
        if len(self.pts) == 3:
            p1, p2, q = self.pts
            o = make_dim(self.doc, p1, p2, q, self.panel.unit.currentText())
            self.made.append(o)
            self.pts = []
            self.refresh(f"Cota puesta ({o.Label}).")
            return o
        self.refresh()
        return None


def start_text(doc=None, view=None):
    return TextTool(doc or App.ActiveDocument, view)


def start_dim(doc=None, view=None):
    return DimTool(doc or App.ActiveDocument, view)
