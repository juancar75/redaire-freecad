# SPDX-License-Identifier: GPL-3.0-or-later
"""«Simular con el ventilador real», guiado: dónde trabaja el ventilador elegido y qué caudal llega de verdad a
cada rejilla, con la red sin equilibrar (como queda montada) o equilibrada (con las compuertas de «Equilibrar
redes»). Es la comprobación de la puesta en marcha, antes de ir a obra (core/simulate.py).

El cuadro lista él solo las redes calculadas: no hay que seleccionar nada. Si una red no tiene curva de
ventilador, lo dice y explica cómo ponerla."""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

from ..core import simulate as sm
from . import objects
from .qt import QtWidgets

CMD = "RedAire_Simulate"


def fan_curve(n):
    """(curva [(Q, p)], de dónde sale) del ventilador de la red ``n`` calculada, o ([], motivo)."""
    if n.Name not in objects.RESULTS:
        return [], "la red no está calculada"
    net, res = objects.RESULTS[n.Name]
    fs = getattr(res, "fan_selection", None)
    if fs is not None and fs.model and fs.setting:
        from ..core import fan_chart
        cur = fan_chart.model_curves(fs.family, fs.model, fs.setting).get(fs.setting)
        if cur:
            return list(cur), f"{fs.family} {fs.model} {fs.setting} (curva del catálogo)"
    if net.source is not None and net.source.fan_curve:
        return [tuple(p) for p in net.source.fan_curve], "curva escrita en el ventilador"
    return [], ("sin curva: elige el ventilador de catálogo (doble clic en el ventilador → Catalogo y Modelo) "
                "o escribe su curva (CurvaCaudal y CurvaPresion)")


def networks(doc):
    """[(red, resultado)] de las redes calculadas con ventilador u origen."""
    return [(n, objects.RESULTS[n.Name][1]) for n in doc.Objects
            if objects.proxy_type(n) == "RedAire_Network" and n.Name in objects.RESULTS]


def run(n, balanced: bool):
    """Simulation de la red ``n`` (o None si no hay curva)."""
    cur, _src = fan_curve(n)
    net, res = objects.RESULTS[n.Name]
    return sm.simulate(net, res, cur, balanced)


class SimulateDialog(QtWidgets.QDialog):
    def __init__(self, doc, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        self.doc = doc
        self.setWindowTitle("RedAire · Simular con el ventilador real")
        self.resize(640, 560)
        lay = QtWidgets.QVBoxLayout(self)
        from .route_tool import step_label
        self.step = step_label()
        lay.addWidget(self.step)
        form = QtWidgets.QFormLayout()
        self.net = QtWidgets.QComboBox()
        self.nets = networks(doc)
        self.net.addItems([n.Label for n, _r in self.nets])
        form.addRow("Red", self.net)
        row = QtWidgets.QHBoxLayout()
        self.r_raw = QtWidgets.QRadioButton("Sin equilibrar (como se monta)")
        self.r_bal = QtWidgets.QRadioButton("Equilibrada (con compuertas)")
        self.r_raw.setChecked(True)
        row.addWidget(self.r_raw)
        row.addWidget(self.r_bal)
        form.addRow("Cómo", row)
        lay.addLayout(form)
        self.fan = QtWidgets.QLabel("")
        self.fan.setWordWrap(True)
        lay.addWidget(self.fan)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Rejilla", "Proyecto (m³/h)", "Real (m³/h)", "Desviación"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.table)
        self.notes = QtWidgets.QLabel("")
        self.notes.setWordWrap(True)
        lay.addWidget(self.notes)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        bb.accepted.connect(self.accept)
        self.balance = QtWidgets.QPushButton("Equilibrar redes…")
        self.balance.setToolTip("Abre «Equilibrar redes»: propone las compuertas que dejan cada rejilla en su caudal")
        self.balance.clicked.connect(self._balance)
        bb.addButton(self.balance, QtWidgets.QDialogButtonBox.ActionRole)
        from .whatsthis import add_help
        add_help(bb, CMD)
        lay.addWidget(bb)
        self.net.currentIndexChanged.connect(self.update)
        self.r_raw.toggled.connect(self.update)
        self.sim = None
        self.update()

    def _balance(self):
        try:
            Gui.runCommand("RedAire_Balance")
        except Exception:
            pass

    def update(self, *_):
        from .route_tool import show_step
        self.table.setRowCount(0)
        if not self.nets:
            show_step(self.step, "No hay ninguna red calculada: dibuja la red con su ventilador y pulsa «Calcular». "
                      "Luego vuelve aquí.")
            self.fan.setText("")
            self.notes.setText("")
            self.sim = None
            return
        n, res = self.nets[self.net.currentIndex()]
        cur, src = fan_curve(n)
        if not cur:
            show_step(self.step, f"{n.Label}: {src}.")
            self.fan.setText("")
            self.notes.setText("")
            self.sim = None
            return
        bal = self.r_bal.isChecked()
        self.sim = sim = run(n, bal)
        if sim.q_fan is None:
            show_step(self.step, f"{n.Label}: " + (sim.notes[0] if sim.notes else "no se puede simular"))
            self.fan.setText(f"Ventilador: {src}")
            self.notes.setText("<br>".join("• " + x for x in sim.notes[1:]))
            return
        dq = sim.q_fan / sim.q_design - 1 if sim.q_design else 0.0
        self.fan.setText(f"<b>Ventilador</b>: {src}<br>Trabaja a <b>{sim.q_fan:.0f} m³/h y {sim.p_fan:.0f} Pa</b> "
                         f"(proyecto {sim.q_design:.0f} m³/h y {sim.p_design:.0f} Pa: {dq:+.0%} de caudal)")
        bad = [t for t in sim.terminals if not t.ok]
        show_step(self.step, (f"{len(bad)} de {len(sim.terminals)} rejillas fuera del ±10 % "
                              + ("— «Equilibrar redes» lo corrige." if not bal else
                                 "— el ventilador está sobrado o corto: cambia su ajuste o el modelo.")) if bad
                  else f"Todas las rejillas dentro del ±10 % de su caudal. "
                       f"{'Prueba también «Equilibrada».' if not bal else 'Siguiente paso: informe y BC3.'}")
        from .qt import QtGui
        for t in sim.terminals:
            r = self.table.rowCount()
            self.table.insertRow(r)
            vals = [t.name, f"{t.q_design:.0f}", f"{t.q:.0f}", f"{t.deviation:+.0%}"]
            for c, v in enumerate(vals):
                it = QtWidgets.QTableWidgetItem(v)
                if c == 3 and not t.ok:
                    it.setForeground(QtGui.QBrush(QtGui.QColor(192, 24, 24)))
                self.table.setItem(r, c, it)
        self.notes.setText("<br>".join("• " + x for x in sim.notes))
        try:
            from . import guide_panel
            guide_panel.mark(self.doc, "simular")
        except Exception:
            pass


def start(doc=None):
    doc = doc or App.ActiveDocument
    from .commands import auto_calculate
    if not networks(doc):
        auto_calculate(doc, show=False)
    dlg = SimulateDialog(doc)
    dlg.show()
    return dlg
