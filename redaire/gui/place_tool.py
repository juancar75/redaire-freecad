# SPDX-License-Identifier: GPL-3.0-or-later
"""Herramienta *Colocar y conectar terminales* (difusores y rejillas en el techo), como Revit.

Cada clic en la vista pone un terminal en el plano del falso techo (*Altura del terminal*, la
cara del difusor o de la rejilla) y lo conecta al conducto más cercano: te, ramal y bajada
(``core/connect.py``). Los difusores de catálogo (DF-RO/RA/RQ) se conectan a la **boca lateral
de su plenum** (medidas de la guía KOOLAIR, con la medida fija o la que elegirá el cálculo), así
la placa queda donde se pinchó. Retroceso deshace el último; Esc o Aceptar terminan y
calculan. Modo guiado: el recuadro de arriba dice qué hacer y, con el ratón en la planta, a qué
distancia está el conducto al que se conectará (línea naranja discontinua hasta él).

También: :func:`connect_selected` conecta terminales ya colocados (comando *Conectar terminales*).
"""
from __future__ import annotations

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part

from ..core import guide
from ..core.connect import _plan_dist_to_segment, connect, end_hit, free_ends, nearest_line
from ..core.termgeo import REPR_PLACA, REPR_PLENUM
from . import objects
from .qt import QtWidgets
from .route_tool import (PARAMS, adopt_lines, circuit_combo, existing_lines, keys_label, last_circuit,
                         plane_point, save_circuit, show_step, step_label)

KINDS = ("difusor", "rejilla", "boca")


def drop_for(kind: str, model: str) -> float:
    """mm entre la cara del terminal y el final de la bajada.

    Difusores de catálogo: cuello + placa, que es lo que dibuja ``termgeo`` debajo del final del
    conducto (la cara queda en el punto pinchado). Resto: 0 (la cara está en el final).
    """
    from ..core.terminals import catalogs
    ctype = catalogs().get(model, {}).get("type", "") if model and model != "manual" else ""
    return REPR_PLENUM + REPR_PLACA if ctype == "difusor rotacional" else 0.0


def lateral_for(model: str, q: float, size: str = "", lwa_max: float = 35.0):
    """Boca lateral del plenum de catálogo del difusor (medida fija o la que elegirá el cálculo)."""
    from ..core import terminals as tcat
    from ..core.termgeo import plenum_lateral
    cat = tcat.catalogs().get(model) if model and model != "manual" else None
    if not cat or cat.get("type") != "difusor rotacional":
        return None
    try:
        sel = tcat.select(model, q, size or None, lwa_max)
    except ValueError:
        sel = None
    if sel is None:
        return None
    for g in cat.get("groups", []):
        if sel.size.lower() in [x.lower() for x in g["sizes"]] and g.get("plenum"):
            return plenum_lateral(g["plenum"])
    return None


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


def _make_lines(doc, lines, label="Ramal"):
    out = []
    for a, b in lines:
        o = doc.addObject("Part::Feature", label)
        o.Shape = Part.LineSegment(App.Vector(*a), App.Vector(*b)).toShape()
        out.append(o)
    return out


def open_ends(doc, lines, skip=None):
    """Puntas libres de los conductos: extremos sin otra línea, sin terminal ni accesorio encima y fuera de
    los ventiladores y recuperadores (su boca también es un extremo de línea)."""
    pts, boxes = [], []
    for o in doc.Objects:
        pt = objects.proxy_type(o)
        if o is skip:
            continue
        if pt in objects.ITEM_TYPES:
            b = o.Placement.Base
            pts.append((b.x, b.y, b.z))
        if pt in ("RedAire_Source", "RedAire_Recovery"):
            try:
                bb = o.Shape.BoundBox
                if bb.isValid():
                    boxes.append(bb)
            except Exception:
                pass
    out = []
    for e in free_ends(lines, pts):
        if any(bb.XMin - 50 <= e[0] <= bb.XMax + 50 and bb.YMin - 50 <= e[1] <= bb.YMax + 50
               and bb.ZMin - 50 <= e[2] <= bb.ZMax + 50 for bb in boxes):
            continue
        out.append(e)
    return out


def floor_lines(doc, lines_objs, z: float):
    """Los conductos de la planta de la cota z (en planta, los del sótano de encima están en el mismo sitio:
    una rejilla no se conecta a ellos). Un montante que llega a la planta vale. Sin plantas, todos."""
    from ..core.plantas import same_level
    from .floors import floors
    cotas = [float(f.Cota) for f in floors(doc)]
    return [lo for lo in lines_objs if same_level(cotas, lo[0][0][2], z) or same_level(cotas, lo[0][1][2], z)]


def connect_terminal_obj(doc, term, lines_objs, drop: float = None):
    """Conecta un objeto Terminal ya colocado: crea el ramal y lo lleva al final. Junto a la punta libre de un
    conducto (o más allá) lo conecta en la punta, sin te. Devuelve (líneas, avisos)."""
    p = term.Placement.Base
    t = (p.x, p.y, p.z)
    lines_objs = floor_lines(doc, lines_objs, p.z)
    lines = [ln for ln, _ in lines_objs]
    model = getattr(term, "Modelo", "manual")
    lateral = lateral_for(model, term.Caudal, (getattr(term, "Medida", "") or "").strip(),
                          getattr(term, "LwAMax", 35.0) or 35.0)
    if drop is None:
        drop = drop_for(term.Tipo, model)
    br = connect(t, lines, drop_above=drop, lateral=lateral, ends=open_ends(doc, [ln for ln, _ in existing_lines(doc)], skip=term))
    if not br.lines:
        if br.at_end and br.end is not None:         # a la cota del conducto, en su punta
            term.Placement = App.Placement(App.Vector(*br.end), App.Rotation())
        return [], br.notes
    made = _make_lines(doc, br.lines)
    target = lines_objs[br.target][1]
    for o in made:                                   # el ramal es del circuito del conducto
        objects.tag_line(o, objects.system_of_line(doc, target))
    adopt_lines(doc, made, target)
    term.Placement = App.Placement(App.Vector(*br.end), App.Rotation())
    return made, br.notes


def connect_selected(doc=None):
    """Conecta los terminales seleccionados que no estén ya sobre la ruta. Devuelve nº conectados."""
    doc = doc or App.ActiveDocument
    terms = [s.Object for s in Gui.Selection.getSelectionEx() if objects.proxy_type(s.Object) == "RedAire_Terminal"]
    if not terms:                      # sin selección: todas las rejillas y difusores sueltos del documento
        terms = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]
    lines_objs = existing_lines(doc)
    n = 0
    objects.begin(doc, "Conectar terminales")
    for t in terms:
        p = t.Placement.Base
        on_route = any(min((p - App.Vector(*e)).Length for e in ln) < 1.0 for ln, _ in lines_objs)
        if on_route:
            continue
        made, notes = connect_terminal_obj(doc, t, lines_objs)
        for msg in notes:
            App.Console.PrintMessage(f"RedAire {t.Label}: {msg}\n")
        n += 1 if made else 0
    objects.end(doc)
    return n


class PlacePanel:
    """Panel: tipo, modelo, caudal, altura de la cara y conexión automática."""

    def __init__(self, tool):
        self.tool = tool
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · colocar y conectar terminales")
        lay = QtWidgets.QFormLayout(w)
        # modo guiado: qué hacer ahora y a qué conducto se conectará el terminal bajo el ratón
        self.step = step_label()
        lay.addRow(self.step)
        lay.addRow(keys_label(guide.PLACE_KEYS))
        self.circuit = circuit_combo(last_circuit())
        self.circuit.currentIndexChanged.connect(self._circuit)
        lay.addRow("Circuito", self.circuit)
        self.kind = QtWidgets.QComboBox()
        self.kind.addItems(list(KINDS))
        lay.addRow("Tipo", self.kind)
        self.model = QtWidgets.QComboBox()
        self.model.addItems(objects.models_for_system(self.circuit.currentData()))
        self._default_model()
        lay.addRow("Modelo", self.model)
        self.flow = QtWidgets.QDoubleSpinBox()
        self.flow.setRange(1, 100000)
        self.flow.setDecimals(0)
        self.flow.setSuffix(" m³/h")
        self.flow.setValue(_param("CaudalTerminal", 300.0))
        lay.addRow("Caudal", self.flow)
        self.height = QtWidgets.QDoubleSpinBox()
        self.height.setRange(-100000, 100000)
        self.height.setDecimals(0)
        self.height.setSuffix(" mm")
        self.height.setValue(_param("AlturaTerminal", 2600.0))
        lay.addRow("Altura de la cara", self.height)
        self.auto = QtWidgets.QCheckBox("Conectar al conducto más cercano")
        self.auto.setChecked(True)
        lay.addRow(self.auto)
        undo = QtWidgets.QPushButton("Deshacer el último (Retroceso)")
        undo.clicked.connect(tool.undo)
        lay.addRow(undo)
        end = QtWidgets.QPushButton("✔ Terminar y calcular la red")
        end.setMinimumHeight(30)
        end.setToolTip("Cierra la herramienta y recalcula la red con los terminales nuevos (igual que Enter o Esc).")
        end.clicked.connect(lambda: tool.finish(force_calc=True))
        lay.addRow(end)
        self.status = QtWidgets.QLabel("Pincha donde va cada difusor o rejilla.")
        self.status.setWordWrap(True)
        lay.addRow(self.status)

    #: modelo y tipo de partida por ambiente y circuito (se pueden cambiar en el panel)
    DEFAULTS = {("garaje", "extraccion"): "KOOLAIR 22-5", ("garaje", "retorno"): "KOOLAIR 22-5",
                ("zonas_comunes", "extraccion"): "KOOLAIR 22-5", ("zonas_comunes", "retorno"): "KOOLAIR 22-5",
                # salas de zonas comunes: rejilla de impulsión de doble deflexión (Juancar: «pongo rejillas»)
                ("zonas_comunes", "impulsion"): "KOOLAIR 20-DH"}

    def _default_model(self):
        """Modelo de partida del ambiente: en garaje y zonas comunes, la retícula KOOLAIR 22-5 en extracción y, en
        zonas comunes, la rejilla KOOLAIR 20-DH en impulsión; el tipo pasa a «rejilla». Fuera de esos casos, si
        el tipo lo había puesto esta función, vuelve a difusor."""
        try:
            from .ambientes import current
            amb = current(App.ActiveDocument)
        except Exception:
            amb = ""
        want = self.DEFAULTS.get((amb, self.circuit.currentData()))
        i = self.model.findText(want) if want else -1
        if i >= 0:
            self.model.setCurrentIndex(i)
            j = self.kind.findText("rejilla")
            if j >= 0:
                self.kind.setCurrentIndex(j)
                self._auto_kind = True
        elif getattr(self, "_auto_kind", False):
            self.kind.setCurrentIndex(max(self.kind.findText("difusor"), 0))
            self._auto_kind = False

    def _circuit(self, *_):
        """Cambia el circuito: solo modelos de ese tipo y solo se conecta a sus conductos."""
        system = self.circuit.currentData()
        save_circuit(system)
        cur = self.model.currentText()
        self.model.clear()
        self.model.addItems(objects.models_for_system(system))
        i = self.model.findText(cur)
        if i >= 0 and cur != "manual":
            self.model.setCurrentIndex(i)
        else:
            self._default_model()
        self.tool.lines_objs = objects.lines_for_system(self.tool.all_lines, system)
        self.tool.hint()

    def accept(self):
        self.tool.finish(close=False)
        return True

    def reject(self):
        self.tool.finish(close=False)
        return True

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        """Botón «?» (Ayuda) del panel: ficha de la herramienta sin salir de RedAire."""
        from .whatsthis import show
        show(getattr(self, "HELP_CMD", "RedAire_Place"))


class PlaceTool:
    """Clic = terminal + ramal. Guarda lo creado para poder deshacer."""

    def __init__(self, doc, view=None):
        self.doc = doc
        self.view = view or Gui.ActiveDocument.ActiveView
        self.all_lines = existing_lines(doc)       # solo los conductos de antes: no se encadenan ramales
        self.lines_objs = objects.lines_for_system(self.all_lines, last_circuit())
        self.placed = []                           # [(terminal, [líneas])]
        self.active = True
        self.temp = None                           # línea provisional: terminal → conducto al que irá
        self._ends = None                          # puntas libres de los conductos (se rehacen al colocar)
        self.panel = PlacePanel(self)
        self.cb = self.view.addEventCallback("SoEvent", self.on_event)
        try:
            Gui.Control.showDialog(self.panel)
        except Exception:
            pass
        self.hint()

    def hint(self, pt=None):
        """Modo guiado: frase del recuadro y, con el ratón en pt, línea provisional hasta el conducto."""
        lines = [ln for ln, _ in (floor_lines(self.doc, self.lines_objs, pt[2]) if pt is not None
                                  else self.lines_objs)]
        dist, seg = None, None
        if pt is not None and lines and self.panel.auto.isChecked():
            i = nearest_line(pt, lines)
            if i is not None:
                a, b = lines[i]
                dist, s, L = _plan_dist_to_segment(pt, a, b)
                u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L) if L > 1e-9 else (0.0, 0.0)
                sc = max(0.0, min(L, s))
                seg = (pt, (a[0] + u[0] * sc, a[1] + u[1] * sc, a[2]))
                if self._ends is None:
                    self._ends = open_ends(self.doc, [ln for ln, _ in existing_lines(self.doc)])
                hit = end_hit(pt, lines[i], self._ends)
                if hit is not None:
                    seg = (pt, hit[0])
                    dist = ("punta", math.dist(pt[:2], hit[0][:2]))
        txt = guide.place_hint(len(self.placed), dist, bool(lines))
        try:
            from . import ambientes
            extra = ambientes.spacing_hint(App.ActiveDocument, pt)
        except Exception:
            extra = ""
        show_step(self.panel.step, txt + ("\n" + extra if extra else ""))
        self._draw(seg)

    def _draw(self, seg):
        """Línea provisional (discontinua en naranja) del terminal al conducto."""
        try:
            if seg is None:
                if self.temp is not None:
                    self.temp.Shape = Part.Shape()
                return
            if self.temp is None:
                self.temp = self.doc.addObject("Part::Feature", "RedAire_Conectando")
                # marca de RedAire: no es eje de conducto aunque se recalcule con ella puesta
                self.temp.addProperty("App::PropertyString", "RedAireClave", "RedAire", "provisional")
                self.temp.RedAireClave = "provisional"
                vo = getattr(self.temp, "ViewObject", None)
                if vo is not None:
                    vo.LineColor = (1.0, 0.45, 0.0)
                    vo.LineWidth = 2.0
                    vo.DrawStyle = "Dashed"
            a, b = seg
            if any(abs(a[k] - b[k]) > 1e-6 for k in range(3)):
                self.temp.Shape = Part.LineSegment(App.Vector(*a), App.Vector(*b)).toShape()
        except Exception:
            pass

    def on_event(self, info):
        if not self.active:
            return
        t = info.get("Type")
        if t == "SoLocation2Event":
            self.hint(self._point(info["Position"]))
        elif t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN":
            self.place(self._point(info["Position"]))
        elif t == "SoKeyboardEvent" and info.get("State") == "DOWN":
            key = str(info.get("Key", "")).upper()
            if key in ("BACKSPACE", "DELETE"):
                self.undo()
            elif key in ("ESCAPE", "RETURN", "ENTER"):
                self.finish()

    def _point(self, pos):
        z = self.panel.height.value()
        x, y, _ = plane_point(self.view, pos, z)
        from .floors import draft_snap                 # enganches de Draft (rejilla del techo, muros...)
        x, y = draft_snap(pos, x, y, z)                # en su planta
        return (x, y, z)

    def place(self, pt):
        """Pone un terminal en pt (cara) y, si toca, lo conecta."""
        p = self.panel
        kind, model = p.kind.currentText(), p.model.currentText()
        from ..core.terminals import catalogs
        if catalogs().get(model, {}).get("type") == "rejilla para conducto circular":
            p.status.setText(f"{model} va sobre el propio conducto: usa *Colocar rejillas* en la ruta.")
            return None
        _set_param("CaudalTerminal", p.flow.value())
        _set_param("AlturaTerminal", p.height.value())
        objects.begin(self.doc, "Colocar terminal")
        term = objects.make_terminal(App.Vector(*pt), p.flow.value(), self.doc)
        term.Tipo = kind
        term.Modelo = model
        made, notes = [], []
        if p.auto.isChecked():
            made, notes = connect_terminal_obj(self.doc, term, self.lines_objs)
        objects.end(self.doc)
        self.placed.append((term, made))
        self._ends = None
        p.status.setText(f"{len(self.placed)} terminal(es) colocados" + ("\n" + "\n".join(notes) if notes else ""))
        self.hint()
        return term

    def undo(self):
        if not self.placed:
            return
        term, made = self.placed.pop()
        for o in made + [term]:
            try:
                self.doc.removeObject(o.Name)
            except Exception:
                pass
        self._ends = None
        self.panel.status.setText(f"Deshecho. {len(self.placed)} terminal(es) colocados")
        self.hint()

    def finish(self, close: bool = True, force_calc: bool = False):
        """Cierra la herramienta y recalcula si se puso algo (``force_calc``: botón «Terminar y calcular»)."""
        if not self.active:
            return
        self.active = False
        try:
            self.view.removeEventCallback("SoEvent", self.cb)
        except Exception:
            pass
        try:
            Gui.Snapper.off()
        except Exception:
            pass
        if self.temp is not None:
            try:
                self.doc.removeObject(self.temp.Name)
            except Exception:
                pass
            self.temp = None
        if close:
            try:
                Gui.Control.closeDialog()
            except Exception:
                pass
        try:
            self.panel.form.deleteLater()
        except Exception:
            pass
        if self.placed or force_calc:
            from .commands import auto_calculate
            auto_calculate(self.doc)


ACTIVE = []


def _finish_stale(tool, **kw) -> None:
    """Termina la herramienta anterior; si FreeCAD ya cerró su panel o su documento, solo se olvida."""
    try:
        tool.finish(**kw)
    except (RuntimeError, ReferenceError):
        pass


def start(doc=None, view=None) -> PlaceTool:
    for t in ACTIVE:
        _finish_stale(t)
    ACTIVE.clear()
    tool = PlaceTool(doc or App.ActiveDocument, view)
    ACTIVE.append(tool)
    return tool
