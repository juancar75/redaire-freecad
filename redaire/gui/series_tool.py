# SPDX-License-Identifier: GPL-3.0-or-later
"""Comando *Terminales en conducto*: N rejillas o difusores repartidos en el conducto seleccionado.

Como en EasyDuct: se dibuja el conducto, se selecciona y se ponen de golpe sus rejillas o
difusores, ya conectados. El reparto (posiciones, lado, cuello) es de ``core/series.py``.

* Rejillas: cuello lateral horizontal hasta la cara de la rejilla (el cálculo lo hace de la
  medida de la rejilla y comprueba su alto y la distancia a piezas).
* Difusores: en el falso techo, a un lado del conducto; cada uno se conecta **a ese conducto**
  con su te, ramal y la boca lateral del plenum (``place_tool.connect_terminal_obj``).

Al aceptar se calcula la red (se puede desmarcar). Los últimos valores se recuerdan.
"""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

from ..core import series
from . import objects
from .place_tool import _make_lines, _param, _set_param, connect_terminal_obj
from .qt import QtWidgets
from .route_tool import adopt_lines


def _wt_message(parent, title, text, command="", warning=False):
    """Aviso con «? Ayuda» (whatsthis.message); el botón en marcha da la ficha si no se indica."""
    from .whatsthis import message
    if not command:
        try:
            from .commands import _CURRENT
            command = _CURRENT[0]
        except Exception:
            pass
    return message(parent, title, text, command, warning)

MODE_LABELS = {"rejilla": "Rejillas en el lateral del conducto", "difusor": "Difusores en el falso techo"}


def selected_ducts():
    """Tramos rectos seleccionados: [((a, b), objeto)] (aristas seleccionadas o todas las del objeto)."""
    out = []
    for s in Gui.Selection.getSelectionEx():
        obj = s.Object
        if objects.proxy_type(obj) in ("RedAire_Terminal", "RedAire_Source", "RedAire_Network"):
            continue
        edges = [e for e in (s.SubObjects or []) if hasattr(e, "Vertexes") and len(e.Vertexes) >= 2] \
            or list(getattr(getattr(obj, "Shape", None), "Edges", []) or [])
        for e in edges:
            curve = type(getattr(e, "Curve", None)).__name__
            if curve not in ("Line", "LineSegment", "NoneType"):
                continue
            p, q = e.Vertexes[0].Point, e.Vertexes[-1].Point
            out.append((((p.x, p.y, p.z), (q.x, q.y, q.z)), obj))
    return out


def _models_for(mode, system=""):
    """Modelos de catálogo que valen para el modo y el circuito del conducto (y «manual»)."""
    want = ("rejilla", "rejilla para conducto circular") if mode == "rejilla" else ("difusor rotacional",)
    return objects.models_for_system(system, want)


def _next_label(doc, prefix):
    used = {o.Label for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"}
    k = 1
    while f"{prefix}-{k:02d}" in used:
        k += 1
    return f"{prefix}-{k:02d}"


def apply(doc, ducts, mode, model, n, flow, side, margin_start, margin_end, cuello, separacion,
          cota_cara, lwa_max=35.0):
    """Crea los terminales (y cuellos o ramales) en cada conducto. Devuelve (terminales, avisos)."""
    made, notes = [], []
    for (a, b), obj in ducts:
        lay = series.layout(a, b, n, mode, side, margin_start, margin_end, cuello, separacion,
                            cota_cara if mode == "difusor" else None)
        notes += [f"{obj.Label}: {w}" for w in lay.warnings]
        for it in lay.items:
            t = objects.make_terminal(App.Vector(*it.point), flow, doc)
            t.Tipo = "difusor" if mode == "difusor" else "rejilla"
            if model in (t.getEnumerationsOfProperty("Modelo") or []):
                t.Modelo = model
            t.LwAMax = float(lwa_max)
            t.Label = _next_label(doc, "D" if mode == "difusor" else "R")
            if mode == "rejilla":
                lines = _make_lines(doc, it.lines, "Cuello")
                for o in lines:                      # el cuello es del circuito del conducto
                    objects.tag_line(o, objects.system_of_line(doc, obj))
                adopt_lines(doc, lines, obj)
            else:
                lines, why = connect_terminal_obj(doc, t, [((a, b), obj)])
                notes += [f"{t.Label}: {w}" for w in why]
            made.append(t)
    return made, notes


class SeriesPanel:
    """Panel de tarea: modo, modelo, nº, caudal, lado, márgenes, cuello/separación y cota."""

    def __init__(self, ducts):
        from ..core.model import SYSTEM_LABELS
        from .route_tool import last_circuit
        self.ducts = ducts
        doc = App.ActiveDocument
        systems = {objects.system_of_line(doc, o) for _, o in ducts} - {""}
        self.system = systems.pop() if len(systems) == 1 else (last_circuit() if not systems else "")
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · terminales en conducto")
        lay = QtWidgets.QFormLayout(w)
        total = sum(sum((p - q) ** 2 for p, q in zip(a, b)) ** 0.5 for (a, b), _ in ducts) / 1000
        circ = SYSTEM_LABELS.get(self.system, "varios circuitos" if not self.system else self.system)
        info = QtWidgets.QLabel(f"{len(ducts)} conducto(s) seleccionado(s), {total:.2f} m · {circ}"
                                .replace(".", ",", 1))
        lay.addRow(info)
        self.mode = QtWidgets.QComboBox()
        self.mode.addItems([MODE_LABELS[m] for m in series.MODES])
        lay.addRow("Qué poner", self.mode)
        self.model = QtWidgets.QComboBox()
        lay.addRow("Modelo", self.model)
        self.n = QtWidgets.QSpinBox()
        self.n.setRange(1, 200)
        self.n.setValue(int(_param("SerieN", 4)))
        lay.addRow("Nº por conducto (por lado si «ambos»)", self.n)
        self.flow = self._num(_param("SerieCaudal", 300.0), " m³/h", 1, 100000)
        lay.addRow("Caudal por terminal", self.flow)
        self.side = QtWidgets.QComboBox()
        self.side.addItems(list(series.SIDES))
        lay.addRow("Lado (mirando en el sentido dibujado)", self.side)
        self.m0 = self._num(_param("SerieMargenIni", 1000.0), " mm", 0, 100000)
        lay.addRow("Margen al inicio", self.m0)
        self.m1 = self._num(_param("SerieMargenFin", 1000.0), " mm", 0, 100000)
        lay.addRow("Margen al final", self.m1)
        self.cuello = self._num(_param("SerieCuello", 500.0), " mm", 1, 10000)
        lay.addRow("Cuello (eje → cara de la rejilla)", self.cuello)
        self.sep = self._num(_param("SerieSeparacion", 1500.0), " mm", 0, 100000)
        lay.addRow("Separación difusor ↔ eje (planta)", self.sep)
        self.cota = self._num(_param("AlturaTerminal", 2600.0), " mm", -100000, 100000)
        lay.addRow("Cota de la cara del difusor", self.cota)
        self.lwa = self._num(_param("SerieLwA", 35.0), " dB(A)", 10, 80)
        lay.addRow("LwA máximo", self.lwa)
        self.calc = QtWidgets.QCheckBox("Calcular al aceptar")
        self.calc.setChecked(True)
        lay.addRow(self.calc)
        self.status = QtWidgets.QLabel("")
        self.status.setWordWrap(True)
        lay.addRow(self.status)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self._mode_changed()

    @staticmethod
    def _num(v, suffix, lo, hi):
        s = QtWidgets.QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setDecimals(0)
        s.setSuffix(suffix)
        s.setValue(v)
        return s

    def mode_key(self):
        return series.MODES[self.mode.currentIndex()]

    def _mode_changed(self, *_):
        m = self.mode_key()
        self.model.clear()
        self.model.addItems(_models_for(m, self.system))
        self.cuello.setEnabled(m == "rejilla")
        self.sep.setEnabled(m == "difusor")
        self.cota.setEnabled(m == "difusor")

    def accept(self):
        doc = App.ActiveDocument
        m = self.mode_key()
        for k, v in (("SerieN", self.n.value()), ("SerieCaudal", self.flow.value()),
                     ("SerieMargenIni", self.m0.value()), ("SerieMargenFin", self.m1.value()),
                     ("SerieCuello", self.cuello.value()), ("SerieSeparacion", self.sep.value()),
                     ("SerieLwA", self.lwa.value())):
            _set_param(k, v)
        if m == "difusor":
            _set_param("AlturaTerminal", self.cota.value())
        objects.begin(doc, "Terminales en conducto")
        try:
            made, notes = apply(doc, self.ducts, m, self.model.currentText(), self.n.value(),
                                self.flow.value(), self.side.currentText(), self.m0.value(),
                                self.m1.value(), self.cuello.value(), self.sep.value(),
                                self.cota.value(), self.lwa.value())
        except ValueError as e:
            objects.end(doc, ok=False)
            self.status.setText(f"No se puede: {e}")
            return False
        try:
            for msg in notes:
                App.Console.PrintWarning(f"RedAire: {msg}\n")
            App.Console.PrintMessage(f"RedAire: {len(made)} terminales colocados\n")
            Gui.Control.closeDialog()
            doc.recompute()
            if self.calc.isChecked() and made:
                from .commands import auto_calculate
                auto_calculate(doc)
        finally:
            objects.end(doc)
        return True

    def reject(self):
        Gui.Control.closeDialog()
        return True

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        """Botón «?» (Ayuda) del panel: ficha de la herramienta sin salir de RedAire."""
        from .whatsthis import show
        show(getattr(self, "HELP_CMD", "RedAire_Series"))


def start():
    """Abre el panel con los conductos seleccionados (avisa si no hay ninguno)."""
    ducts = selected_ducts()
    if not ducts:
        # nada de «selecciona antes»: se pide el clic en el conducto (route_pick) y se sigue con ese tramo
        from .route_tool import existing_lines
        if not existing_lines(App.ActiveDocument):
            _wt_message(Gui.getMainWindow(), "RedAire",
                        "Aún no hay conductos: dibuja primero el conducto (Pasos o R, T); luego pinchas en él y "
                        "pones sus rejillas o difusores.", "RedAire_Series", warning=True)
            return None
        Gui.Selection.clearSelection()
        from .route_pick import pick
        pick("pincha el conducto donde van las rejillas o difusores", _open_on_point)
        return None
    panel = SeriesPanel(ducts)
    Gui.Control.showDialog(panel)
    return panel


def duct_at(lines, p, tol: float = 1.0):
    """Tramo [((a, b), objeto)] de ``lines`` (``route_tool.existing_lines``) que pasa por el punto ``p`` (el que
    devuelve el clic de route_pick, ya enganchado al eje); [] si ninguno."""
    import math
    best = None
    for (a, b), obj in lines:
        dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        L2 = dx * dx + dy * dy + dz * dz
        if L2 < 1e-9:
            continue
        t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy + (p[2] - a[2]) * dz) / L2))
        d = math.dist(p, (a[0] + t * dx, a[1] + t * dy, a[2] + t * dz))
        if d <= tol and (best is None or d < best[0]):
            best = (d, ((a, b), obj))
    return [best[1]] if best else []


def _open_on_point(pt):
    """Tras el clic en el conducto: abre el panel con ese tramo."""
    from .route_tool import existing_lines
    ducts = duct_at(existing_lines(App.ActiveDocument), (pt.x, pt.y, pt.z))
    if not ducts:
        _wt_message(Gui.getMainWindow(), "RedAire", "Ahí no hay un tramo recto de conducto: pincha sobre el eje de "
                    "un tramo recto.", "RedAire_Series", warning=True)
        return None
    panel = SeriesPanel(ducts)
    Gui.Control.showDialog(panel)
    return panel
