# SPDX-License-Identifier: GPL-3.0-or-later
"""Asistente de plantas: pregunta en orden cuántos sótanos (y plantas) hay, la cota del suelo y la altura libre
de cada una (con «no la sé»: se estima con las cotas) y el plano DXF de cada una, y lo crea todo de una vez
(un solo Ctrl+Z). Cada plano queda a la cota de su planta; los conductos se ponen a la altura libre de cada
planta."""
from __future__ import annotations

import os

from ..core import plantas as pc
from . import objects

ESTIMADA = "AlturaLibreEstimada"


def _ensure_estimada(f) -> None:
    if not hasattr(f, ESTIMADA):
        f.addProperty("App::PropertyBool", ESTIMADA, "RedAire",
                      "La altura libre no la dio el técnico: se estimó con las cotas (suelo de encima − forjado)")


def is_estimated(f) -> bool:
    return bool(getattr(f, ESTIMADA, False))


@objects.undoable("Asistente de plantas")
def apply_plan(doc, rows, units: str = "auto") -> list:
    """Crea o actualiza las plantas (por nombre), sus cotas, alturas libres y planos (DXF, DWG, PDF o IFC). Devuelve los avisos."""
    from . import floors as fl
    msgs = []
    have = {f.Label: f for f in fl.floors(doc)}
    for r in rows:
        f = have.get(r.nombre)
        if f is None:
            f = fl.make_floor(doc, r.nombre, r.cota)
        else:
            m = fl.set_cota(f, r.cota)
            if m:
                msgs.append(m)
        fl.ensure_libre(f)
        f.AlturaLibre = float(r.libre)
        _ensure_estimada(f)
        setattr(f, ESTIMADA, bool(r.estimada))
        m = fl.fit_heights(f)
        if m:
            msgs.append(m)
        if r.dxf:
            try:
                d = fl.load_plan(f, r.dxf, units, None, getattr(r, "opciones", None) or {})
                msgs.append(f"{f.Label}: plano {os.path.basename(r.dxf)} cargado a la cota {f.Cota:.0f} mm "
                            f"({d.count} líneas).")
                made = getattr(d, "creado", None) or {}
                bits = [f"{v} {k}" for k, v in made.items() if v]
                if bits:
                    msgs.append(f"{f.Label}: del IFC, " + ", ".join(bits) + ".")
                if getattr(d, "ifc", None) is not None:          # dónde ha caído y qué no cuadra
                    msgs += [f"{f.Label}: {t}" for t in [getattr(d, "coordenadas", "")] + list(d.warnings) if t]
            except (OSError, ValueError) as e:
                msgs.append(f"{f.Label}: no se pudo leer el plano ({e}).")
    doc.recompute()
    return msgs


class _RowFloor:
    """Planta aún sin crear (fila del asistente), con lo que piden los cuadros del PDF y del IFC."""

    def __init__(self, row, doc=None):
        self.Label, self.Cota, self.Document = row.nombre, float(row.cota), doc


class FloorWizard:
    """Cuadro de 3 pasos. ``rows`` (core.plantas.Planta) es lo que se creará."""

    def __init__(self, doc, parent=None):
        from .qt import QtWidgets
        from .whatsthis import add_help
        from . import floors as fl
        self.doc = doc
        self.rows = []
        self.page = 0
        garage = fl._is_garage(doc)
        n_sot = sum(1 for f in fl.floors(doc) if f.Cota < -1) or (1 if garage else 0)
        self.dlg = d = QtWidgets.QDialog(parent)
        d.setWindowTitle("RedAire · Asistente de plantas")
        lay = QtWidgets.QVBoxLayout(d)
        self.info = fl._info("")
        lay.addWidget(self.info)
        self.stack = QtWidgets.QStackedWidget()
        lay.addWidget(self.stack)
        # paso 1: cuántas plantas
        p1 = QtWidgets.QWidget()
        f1 = QtWidgets.QFormLayout(p1)
        self.n_sot = QtWidgets.QSpinBox()
        self.n_sot.setRange(0, 12)
        self.n_sot.setValue(n_sot)
        self.n_up = QtWidgets.QSpinBox()
        self.n_up.setRange(0, 60)
        self.baja = QtWidgets.QCheckBox("Incluir la planta baja")
        self.baja.setChecked(not garage)
        self.base = fl._mm_box(-100000, 500000, 0.0)
        self.forjado = fl._mm_box(0, 3000, pc.FORJADO)
        self.libre = fl._mm_box(1000, 20000, pc.LIBRE if garage else pc.LIBRE_ARRIBA)
        self.unknown = QtWidgets.QCheckBox("No sé las alturas libres: estímalas con las cotas")
        f1.addRow("Sótanos", self.n_sot)
        f1.addRow("Plantas sobre rasante (sin la baja)", self.n_up)
        f1.addRow("", self.baja)
        f1.addRow("Cota del suelo de planta baja / calle", self.base)
        f1.addRow("Canto de forjado", self.forjado)
        f1.addRow("Altura libre suelo-techo habitual", self.libre)
        f1.addRow("", self.unknown)
        self.stack.addWidget(p1)
        # paso 2: cota y altura libre de cada planta
        p2 = QtWidgets.QWidget()
        l2 = QtWidgets.QVBoxLayout(p2)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Planta", "Cota suelo (mm)", "Altura libre (mm)", "No la sé"])
        self.table.itemChanged.connect(lambda *_: self.update_warnings())
        l2.addWidget(self.table)
        b = QtWidgets.QPushButton("Proponer cotas con estas alturas libres")
        b.clicked.connect(self.propose)
        l2.addWidget(b)
        self.warn = QtWidgets.QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("QLabel { color: #a05000; }")
        l2.addWidget(self.warn)
        self.stack.addWidget(p2)
        # paso 3: plano DXF de cada planta
        p3 = QtWidgets.QWidget()
        l3 = QtWidgets.QVBoxLayout(p3)
        self.dxf_table = QtWidgets.QTableWidget(0, 3)
        self.dxf_table.setHorizontalHeaderLabels(["Planta (cota)", "Plano", ""])
        l3.addWidget(self.dxf_table)
        uf = QtWidgets.QFormLayout()
        self.units = QtWidgets.QComboBox()
        from ..core import dxf
        self.units.addItems(["auto"] + list(dxf.UNIT_NAMES))
        uf.addRow("Unidades de los DXF y DWG", self.units)
        l3.addLayout(uf)
        self.stack.addWidget(p3)
        # botones
        row = QtWidgets.QHBoxLayout()
        self.back = QtWidgets.QPushButton("< Atrás")
        self.next = QtWidgets.QPushButton("Siguiente >")
        cancel = QtWidgets.QPushButton("Cancelar")
        self.back.clicked.connect(self.go_back)
        self.next.clicked.connect(self.go_next)
        cancel.clicked.connect(d.reject)
        bb = QtWidgets.QDialogButtonBox()
        add_help(bb, "RedAire_Floors")
        row.addWidget(bb)
        row.addStretch(1)
        for w in (self.back, self.next, cancel):
            row.addWidget(w)
        lay.addLayout(row)
        d.resize(640, 420)
        self.show_page(0)

    # ------------------------------------------------------------ pasos
    TEXTS = (
        "Paso 1 de 3 · ¿Cuántas plantas tiene? Di cuántos sótanos (y plantas sobre rasante, si las lleva la "
        "instalación), el canto de forjado y la altura libre habitual. Si no la sabes, marca «No sé»: RedAire la "
        "estima con las cotas (suelo de la planta de encima − forjado) y la marca como estimada. Mínimos: 2,20 m "
        "(CTE DB-SUA 2); garajes de Madrid 2,30 m, puntualmente 2,10 bajo conductos (NN.UU. 7.5.14).",
        "Paso 2 de 3 · Revisa la cota del suelo y la altura libre de cada planta con la sección del proyecto. "
        "Las cotas son una propuesta (forjado + altura libre); cámbialas por las reales. «No la sé»: la altura "
        "libre sale de las cotas.",
        "Paso 3 de 3 · Elige el plano de cada planta: DXF, DWG, PDF o IFC (puedes dejar alguna sin plano y cargarlo "
        "luego). Del PDF te pregunto página y escala; del IFC, su planta y la altura de corte. Cada plano se coloca a "
        "la cota de su planta. Pulsa Terminar.",
    )

    def show_page(self, i):
        self.page = i
        self.stack.setCurrentIndex(i)
        self.info.setText(self.TEXTS[i])
        self.back.setEnabled(i > 0)
        self.next.setText("Terminar" if i == 2 else "Siguiente >")

    def go_back(self):
        if self.page == 1:
            self.rows = self.read_table()
        self.show_page(max(0, self.page - 1))

    def go_next(self):
        if self.page == 0:
            self.rows = pc.plan(self.n_sot.value(), self.n_up.value(), self.baja.isChecked(), self.libre.value(),
                                self.forjado.value(), self.base.value())
            if not self.rows:
                self.info.setText("Pon al menos un sótano o una planta.")
                return
            for r in self.rows:
                r.estimada = self.unknown.isChecked()
            self.fill_table()
            self.show_page(1)
        elif self.page == 1:
            self.rows = self.final_rows()
            self.fill_dxf()
            self.show_page(2)
        else:
            self.dlg.accept()

    # ------------------------------------------------------------ tabla de cotas
    def fill_table(self):
        from .qt import QtWidgets, QtCore
        t = self.table
        t.blockSignals(True)
        t.setRowCount(len(self.rows))
        for i, r in enumerate(reversed(self.rows)):           # de arriba abajo, como una sección
            t.setItem(i, 0, QtWidgets.QTableWidgetItem(r.nombre))
            t.setItem(i, 1, QtWidgets.QTableWidgetItem(f"{r.cota:.0f}"))
            t.setItem(i, 2, QtWidgets.QTableWidgetItem("" if r.estimada else f"{r.libre:.0f}"))
            it = QtWidgets.QTableWidgetItem("")
            it.setCheckState(QtCore.Qt.Checked if r.estimada else QtCore.Qt.Unchecked)
            t.setItem(i, 3, it)
        t.blockSignals(False)
        self.update_warnings()

    def read_table(self):
        from .qt import QtCore
        out = []
        t = self.table
        old = list(reversed(self.rows))
        for i in range(t.rowCount()):
            def num(c, cur):
                it = t.item(i, c)
                try:
                    return float((it.text() if it else "").replace(",", "."))
                except ValueError:
                    return cur
            r = old[i] if i < len(old) else pc.Planta("", 0, 0)
            name = (t.item(i, 0).text() if t.item(i, 0) else "").strip() or r.nombre
            est = t.item(i, 3) is not None and t.item(i, 3).checkState() == QtCore.Qt.Checked
            out.append(pc.Planta(name, num(1, r.cota), num(2, r.libre if not est else 0), r.dxf, est))
        return list(reversed(out))

    def _above(self, rows):
        top = max(rows, key=lambda r: r.cota) if rows else None
        return self.base.value() if top is not None and top.cota < self.base.value() - 1 else None

    def final_rows(self):
        rows = self.read_table()
        return pc.estimate(rows, self.forjado.value(), self._above(rows))

    def propose(self):
        rows = self.read_table()
        rows = pc.recompute(rows, self.n_sot.value(), self.forjado.value(), self.base.value())
        self.rows = rows
        self.fill_table()

    def update_warnings(self):
        w = pc.check(pc.estimate(self.read_table(), self.forjado.value(), self._above(self.rows)))
        self.warn.setText("\n".join(w))

    # ------------------------------------------------------------ planos
    def fill_dxf(self):
        from .qt import QtWidgets
        t = self.dxf_table
        t.setRowCount(len(self.rows))
        for i, r in enumerate(reversed(self.rows)):
            t.setItem(i, 0, QtWidgets.QTableWidgetItem(f"{r.nombre} ({r.cota:.0f} mm)"))
            t.setItem(i, 1, QtWidgets.QTableWidgetItem(os.path.basename(r.dxf) if r.dxf else "— sin plano —"))
            b = QtWidgets.QPushButton("Elegir plano…")
            b.clicked.connect(lambda _=False, row=r, k=i: self.choose(row, k))
            t.setCellWidget(i, 2, b)

    def choose(self, row, k, path=None):
        from .qt import QtWidgets
        from . import floors as fl
        if path is None:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self.dlg, f"Plano de {row.nombre} (suelo a {row.cota:.0f} "
                                                            "mm): DXF, DWG, PDF o IFC", "", fl.PLAN_FILTER)
            if path:
                opts = fl.ask_plan_options(path, _RowFloor(row, self.doc), self.dlg, getattr(row, "opciones", None))
                if opts is None:
                    return
                row.opciones = {k: v for k, v in opts.items() if k != "conversor"}
        if path:
            row.dxf = path
            self.dxf_table.setItem(k, 1, QtWidgets.QTableWidgetItem(os.path.basename(path)))

    def exec(self):
        d = self.dlg
        return d.exec() if hasattr(d, "exec") else d.exec_()


def _align(doc, parent=None) -> list:
    """Con dos planos o más: si no cuadran entre sí, propone alinearlos (el técnico lo ve y lo confirma)."""
    from . import alinear_tool
    try:
        no_cuadran = alinear_tool.hace_falta(doc)
    except (OSError, ValueError) as e:
        return [f"No he podido comparar los planos entre sí ({e})."]
    if not no_cuadran:
        return []
    msg = alinear_tool.run(doc, parent)
    return [msg or no_cuadran + " Cuando quieras: «Alinear solas las plantas…»."]


def run(doc, parent=None):
    """Abre el asistente y, al terminar, crea las plantas. Devuelve los avisos (None si se cancela)."""
    w = FloorWizard(doc, parent)
    if not w.exec():
        return None
    if w.page < 2:                            # (Terminar solo está en el paso 3)
        return None
    msgs = apply_plan(doc, w.rows, w.units.currentText())
    msgs += _align(doc, parent)
    try:
        from . import guide_panel
        guide_panel.refresh()
    except Exception:
        pass
    return msgs
