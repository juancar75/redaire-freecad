# SPDX-License-Identifier: GPL-3.0-or-later
"""«Pérdidas térmicas del conducto», guiado: a qué temperatura llega el aire a cada boca, cuánto calor se pierde
por el camino frente al 4 % del RITE y qué tramos condensan (core/thermal.py).

Lista él solo las redes calculadas (no hay que seleccionar nada). Con «Verano» e «Invierno» se rellenan las
temperaturas típicas; el aislamiento es el de la red (doble clic en la red → TipoConducto y EspesorAislamiento)."""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

from ..core import thermal as th
from . import objects
from .qt import QtWidgets

CMD = "RedAire_Thermal"

#: (impulsión, ambiente del recorrido, local, humedad) — valores de partida, se cambian en el cuadro
PRESETS = {"Verano": (14.0, 28.0, 24.0, 55.0), "Invierno": (35.0, 16.0, 21.0, 50.0)}


def networks(doc):
    return [n for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network" and n.Name in objects.RESULTS]


def run(n, t_supply, t_amb, t_room, rh):
    net, res = objects.RESULTS[n.Name]
    return th.thermal(net, res, t_supply, t_amb, t_room, rh)


def _spin(lo, hi, val, suffix):
    s = QtWidgets.QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(1)
    s.setValue(val)
    s.setSuffix(suffix)
    return s


class ThermalDialog(QtWidgets.QDialog):
    def __init__(self, doc, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        self.doc = doc
        self.setWindowTitle("RedAire · Pérdidas térmicas del conducto")
        self.resize(640, 600)
        lay = QtWidgets.QVBoxLayout(self)
        from .route_tool import step_label
        self.step = step_label()
        lay.addWidget(self.step)
        form = QtWidgets.QFormLayout()
        self.nets = networks(doc)
        self.net = QtWidgets.QComboBox()
        self.net.addItems([n.Label for n in self.nets])
        form.addRow("Red", self.net)
        pre = QtWidgets.QHBoxLayout()
        for k in PRESETS:
            b = QtWidgets.QPushButton(k)
            b.setToolTip("Rellena las temperaturas típicas de " + k.lower() + " (cámbialas si tu caso es otro)")
            b.clicked.connect(lambda _=False, k=k: self.preset(k))
            pre.addWidget(b)
        form.addRow("Época", pre)
        t0 = PRESETS["Verano"]
        self.t_sup = _spin(-10, 60, t0[0], " °C")
        self.t_sup.setToolTip("Temperatura del aire a la salida del equipo (impulsión)")
        self.t_amb = _spin(-20, 60, t0[1], " °C")
        self.t_amb.setToolTip("Temperatura alrededor del conducto: falso techo, patinillo, cubierta…")
        self.t_room = _spin(5, 40, t0[2], " °C")
        self.rh = _spin(5, 100, t0[3], " %")
        self.rh.setToolTip("Humedad relativa del ambiente del recorrido: para ver si el conducto frío condensa")
        form.addRow("Aire tratado (salida del equipo)", self.t_sup)
        form.addRow("Ambiente del recorrido", self.t_amb)
        form.addRow("Local", self.t_room)
        form.addRow("Humedad del ambiente", self.rh)
        lay.addLayout(form)
        self.head = QtWidgets.QLabel("")
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Boca", "Caudal (m³/h)", "Llega a (°C)", "Potencia perdida"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.table)
        self.notes = QtWidgets.QLabel("")
        self.notes.setWordWrap(True)
        lay.addWidget(self.notes)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        from .whatsthis import add_help
        add_help(bb, CMD)
        lay.addWidget(bb)
        self.net.currentIndexChanged.connect(self.update)
        for s in (self.t_sup, self.t_amb, self.t_room, self.rh):
            s.valueChanged.connect(self.update)
        self.result = None
        self.update()

    def preset(self, k):
        vals = PRESETS[k]
        for s, v in zip((self.t_sup, self.t_amb, self.t_room, self.rh), vals):
            s.blockSignals(True)
            s.setValue(v)
            s.blockSignals(False)
        self.update()

    def update(self, *_):
        from .route_tool import show_step
        self.table.setRowCount(0)
        if not self.nets:
            show_step(self.step, "No hay ninguna red calculada: dibuja la red con su equipo y pulsa «Calcular». "
                      "Luego vuelve aquí.")
            self.head.setText("")
            self.notes.setText("")
            self.result = None
            return
        n = self.nets[self.net.currentIndex()]
        r = self.result = run(n, self.t_sup.value(), self.t_amb.value(), self.t_room.value(), self.rh.value())
        net, _res = objects.RESULTS[n.Name]
        from ..core.insulation import DUCT_TYPES
        dt = DUCT_TYPES.get(net.settings.duct_type, net.settings.duct_type)
        ratio = r.ratio
        rtxt = f"{ratio:.1%} de {r.power_w / 1000:.1f} kW" if ratio is not None else "sin potencia que comparar"
        rite = f" · con el mínimo RITE: {r.loss_rite_w:.0f} W" if r.loss_rite_w is not None else ""
        self.head.setText(f"<b>{dt}</b> ({net.settings.location})<br>Pérdida en la red: <b>{r.loss_w:.0f} W</b> "
                          f"({rtxt}; RITE ≤ 4 %){rite}<br>Estado: <b>{r.status}</b>")
        if r.status == "CUMPLE":
            show_step(self.step, "Cumple. Prueba también «Invierno»; siguiente paso: informe y BC3.")
        elif r.status == "PENDIENTE":
            show_step(self.step, "Pon una temperatura del aire tratado distinta de la del local para poder comparar.")
        else:
            show_step(self.step, "No cumple: doble clic en la red → TipoConducto (aislado) o más EspesorAislamiento, "
                      "recalcula y vuelve aquí.")
        from .qt import QtGui
        for t in r.terminals:
            row = self.table.rowCount()
            self.table.insertRow(row)
            for c, v in enumerate([t.name, f"{t.q:.0f}", f"{t.t:.1f}", f"{t.capacity_loss:.1%}"]):
                it = QtWidgets.QTableWidgetItem(v)
                if c == 3 and t.capacity_loss > th.RITE_LOSS:
                    it.setForeground(QtGui.QBrush(QtGui.QColor(192, 24, 24)))
                self.table.setItem(row, c, it)
        self.notes.setText("<br>".join("• " + x for x in r.notes))
        try:
            from . import guide_panel
            guide_panel.mark(self.doc, "termico")
        except Exception:
            pass


def start(doc=None):
    doc = doc or App.ActiveDocument
    from .commands import auto_calculate
    if not networks(doc):
        auto_calculate(doc, show=False)
    dlg = ThermalDialog(doc)
    dlg.show()
    return dlg
