# SPDX-License-Identifier: GPL-3.0-or-later
"""Biblioteca propia de rejillas y ventiladores (como las bibliotecas de EasyDuct), guiada.

Cuadro con dos pestañas, Rejillas y Ventiladores: crear un modelo desde su ficha (o partiendo de uno de serie),
editarlo, borrarlo, y exportarlo o importarlo para pasarlo a otro ordenador. Los editores dicen en cada momento qué
falta, admiten pegar la tabla desde Excel o desde el PDF y comprueban los datos antes de guardar (área efectiva que
no cabe, caudales al revés, curvas que suben…). Lo guardado aparece en el desplegable Modelo de las rejillas y en
el Catálogo de los ventiladores de todos los documentos abiertos. Datos en ``core/userlib.py``.
"""
from __future__ import annotations

import os

import FreeCAD as App

from ..core import userlib
from .qt import QtCore, QtGui, QtWidgets

HELP = "RedAire_Library"
Q_UNITS = {"m³/h": 1.0, "m³/s": 3600.0, "l/s": 3.6}
P_UNITS = {"Pa": 1.0, "mmca": 9.80665}


# ------------------------------------------------------------------ utilidades
def _yellow(text: str = ""):
    lab = QtWidgets.QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 8px;"
                      " font-weight: bold; color: #3a2a00; }")
    return lab


def _checks_label():
    lab = QtWidgets.QLabel("")
    lab.setWordWrap(True)
    lab.setTextFormat(QtCore.Qt.RichText)
    return lab


def _show_checks(lab, err, warn) -> None:
    rows = [f"<span style='color:#b00020'>✖ {e}</span>" for e in err]
    rows += [f"<span style='color:#9a6400'>⚠ {w}</span>" for w in warn]
    lab.setText("<br>".join(rows) if rows else "<span style='color:#1b7f2a'>✔ Datos completos y coherentes.</span>")


def _buttons(dlg, ok_text: str):
    from .whatsthis import add_help
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    bb.button(QtWidgets.QDialogButtonBox.Ok).setText(ok_text)
    add_help(bb, HELP)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    return bb


def _exec(dlg) -> bool:
    return bool(dlg.exec() if hasattr(dlg, "exec") else dlg.exec_())


def _paste_into(table, text: str, first_col: int = 0) -> int:
    """Pega filas de texto (Excel / PDF) en la tabla desde la fila elegida (o al final). Devuelve filas pegadas."""
    rows = userlib.parse_table(text)
    rows = [r for r in rows if any(userlib.number(c) is not None for c in r[1:] or r)]   # sin cabeceras
    if not rows:
        return 0
    start = table.currentRow() if table.currentRow() >= 0 and _row_empty(table, table.currentRow()) else None
    if start is None:
        start = table.rowCount()
        while start > 0 and _row_empty(table, start - 1):
            start -= 1
    need = start + len(rows)
    if table.rowCount() < need:
        table.setRowCount(need)
    for i, r in enumerate(rows):
        for j, cell in enumerate(r[: table.columnCount() - first_col]):
            table.setItem(start + i, first_col + j, QtWidgets.QTableWidgetItem(cell))
    return len(rows)


def _row_empty(table, r) -> bool:
    return all(not (table.item(r, c) and table.item(r, c).text().strip()) for c in range(table.columnCount()))


def _clipboard() -> str:
    try:
        return QtWidgets.QApplication.clipboard().text() or ""
    except Exception:
        return ""


def refresh_documents(docs=None) -> int:
    """Pone al día los desplegables (Modelo de rejillas, Catálogo de ventiladores) de los documentos abiertos."""
    from ..core import terminals as tcat
    from . import objects
    n = 0
    models = tcat.models()
    if docs is None:
        docs = list(getattr(App, "listDocuments", lambda: {})().values())
    for doc in docs:
        for o in doc.Objects:
            t = objects.proxy_type(o)
            try:
                if t == "RedAire_Source" and hasattr(o, "Catalogo"):
                    objects.Source.update_enums(o)
                    n += 1
                elif t == "RedAire_Terminal" and hasattr(o, "Modelo"):
                    cur = o.Modelo
                    if list(o.getEnumerationsOfProperty("Modelo") or []) != models:
                        o.Modelo = models
                        o.Modelo = cur if cur in models else "manual"
                        n += 1
            except Exception:
                continue
    return n


# ------------------------------------------------------------------ rejillas
class GrilleEditor:
    """Editor de una rejilla: datos de la ficha y tabla por medida."""

    COLS = userlib.GRILLE_COLS

    def __init__(self, parent=None, cat: dict = None, copy_of: str = ""):
        from ..core import terminals as tcat
        self.builtin = [m for m, c in tcat.catalogs().items() if not c.get("user")]
        self.editing = (cat or {}).get("model") if cat and cat.get("user") and not copy_of else ""
        self.dlg = d = QtWidgets.QDialog(parent)
        d.setWindowTitle("RedAire · Rejilla de la biblioteca propia")
        lay = QtWidgets.QVBoxLayout(d)
        self.step = _yellow()
        lay.addWidget(self.step)
        f = QtWidgets.QFormLayout()
        self.name = QtWidgets.QLineEdit()
        self.name.setPlaceholderText("Fabricante y serie, p. ej. «S&P GRILLE-AL 200»")
        self.tipo = QtWidgets.QComboBox()
        self.tipo.addItems(userlib.GRILLE_TYPES)
        self.system = QtWidgets.QComboBox()
        for k, v in userlib.SYSTEMS.items():
            self.system.addItem(v, k)
        self.source = QtWidgets.QLineEdit()
        self.source.setPlaceholderText("Ficha o catálogo de donde salen los datos (edición, página)")
        self.notes = QtWidgets.QLineEdit()
        f.addRow("1 · Modelo", self.name)
        f.addRow("Tipo", self.tipo)
        f.addRow("Circuito", self.system)
        f.addRow("Fuente", self.source)
        f.addRow("Notas", self.notes)
        lay.addLayout(f)
        lay.addWidget(QtWidgets.QLabel("2 · Tabla de la ficha, una fila por medida (* = opcional). Copia la tabla de "
                                       "Excel o del PDF y pulsa «Pegar»."))
        self.table = QtWidgets.QTableWidget(6, len(self.COLS))
        self.table.setHorizontalHeaderLabels([c[1] for c in self.COLS])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        lay.addWidget(self.table)
        row = QtWidgets.QHBoxLayout()
        for text, fn in (("Pegar desde Excel / PDF", self.paste), ("Añadir fila", self.add_row),
                         ("Quitar fila", self.remove_row)):
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.checks = _checks_label()
        lay.addWidget(self.checks)
        self.bb = _buttons(d, "3 · Guardar en mi biblioteca")
        lay.addWidget(self.bb)
        d.resize(980, 560)
        if cat:
            self.load(cat, copy_of)
        for w in (self.name, self.source):
            w.textChanged.connect(self.update)
        self.table.itemChanged.connect(lambda *_: self.update())
        self.update()

    def load(self, cat: dict, copy_of: str = "") -> None:
        self.name.setText(f"{cat['model']} (propia)" if copy_of else cat["model"])
        t = cat.get("type", "rejilla")
        if self.tipo.findText(t) < 0:
            self.tipo.addItem(t)
        self.tipo.setCurrentText(t)
        i = self.system.findData(cat.get("system", ""))
        self.system.setCurrentIndex(max(i, 0))
        src = cat.get("source", "")
        self.source.setText(src.replace(userlib.SOURCE_TAG + ": ", "") if not copy_of else f"a partir de {src}")
        self.notes.setText("" if copy_of else cat.get("notes", "").split(" Dos puntos por medida")[0])
        rows = userlib.grille_rows(cat)
        self.table.setRowCount(max(len(rows), 6))
        for i, r in enumerate(rows):
            for j, (k, _l) in enumerate(self.COLS):
                v = r.get(k)
                self.table.setItem(i, j, QtWidgets.QTableWidgetItem("" if v in (None, "") else f"{v:g}"
                                                                    if isinstance(v, (int, float)) else str(v)))

    def rows(self):
        out = []
        for i in range(self.table.rowCount()):
            if _row_empty(self.table, i):
                continue
            r = {}
            for j, (k, _l) in enumerate(self.COLS):
                it = self.table.item(i, j)
                txt = it.text().strip() if it else ""
                r[k] = txt if k == "medida" else userlib.number(txt)
            out.append(r)
        return out

    def errors(self):
        builtin = [m for m in self.builtin]
        err, warn = userlib.check_grille(self.name.text(), self.rows(), builtin)
        name = self.name.text().strip()
        if name and userlib.slug(name) != userlib.slug(self.editing or ""):
            mine = {os.path.basename(f)[:-5].lower() for f in userlib.files("rejillas")}
            if userlib.slug(name).lower() in mine:
                warn.append(f"Ya tienes una rejilla «{name}» en tu biblioteca: al guardar la SUSTITUIRÁ. "
                            "Cambia el nombre si quieres conservar las dos.")
        return err, warn

    def update(self):
        err, warn = self.errors()
        _show_checks(self.checks, err, warn)
        if not self.name.text().strip():
            txt = "Paso 1 de 3 · Escribe el modelo (fabricante y serie), su tipo y para qué circuito vale."
        elif not self.rows():
            txt = ("Paso 2 de 3 · Rellena la tabla con los datos de la ficha: por cada medida, el área efectiva, el "
                   "caudal mínimo y máximo y la ΔP a caudal máximo (LwA y alcance si los da). Puedes pegarla.")
        elif err:
            txt = "Paso 2 de 3 · Corrige lo marcado en rojo debajo de la tabla."
        else:
            txt = "Paso 3 de 3 · Todo correcto: pulsa «Guardar en mi biblioteca»."
        self.step.setText(txt)
        self.bb.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(not err)

    def paste(self, text=None):
        n = _paste_into(self.table, _clipboard() if text is None else text)
        self.update()
        if not n:
            self.step.setText("No hay ninguna tabla en el portapapeles: cópiala en Excel o en el PDF (medida, Ak, "
                              "q mín, q máx, ΔP…) y vuelve a pulsar «Pegar».")
        return n

    def add_row(self):
        self.table.setRowCount(self.table.rowCount() + 1)

    def remove_row(self):
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)
            self.update()

    def catalog(self) -> dict:
        return userlib.grille_catalog(self.name.text(), self.tipo.currentText(), self.system.currentData(),
                                      self.source.text(), self.rows(), self.notes.text())

    def save(self) -> str:
        """Guarda (y, si se ha renombrado al editar, quita la versión anterior). Devuelve el modelo."""
        err, _ = self.errors()
        if err:
            raise ValueError(err[0])
        cat = self.catalog()
        if self.editing and self.editing != cat["model"]:
            userlib.delete("rejillas", self.editing)
        userlib.save_grille(cat)
        return cat["model"]

    def exec(self):
        while _exec(self.dlg):
            try:
                return self.save()
            except (OSError, ValueError) as e:
                self.step.setText(f"No se ha podido guardar: {e}")
        return None


# ------------------------------------------------------------------ ventiladores
class CurvePreview(QtWidgets.QWidget):
    """Dibujo de las curvas caudal-presión mientras se escriben."""

    COLORS = ["#1667b8", "#d96a00", "#1b7f2a", "#8a2be2", "#b00020", "#555555"]

    def __init__(self):
        super().__init__()
        self.curves = {}
        self.setMinimumSize(320, 220)

    def set_curves(self, curves: dict):
        self.curves = {k: sorted(v) for k, v in curves.items() if len(v) >= 2}
        self.update()

    def paintEvent(self, _ev):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.fillRect(self.rect(), QtGui.QColor("white"))
        W, H, m = self.width(), self.height(), 36
        p.setPen(QtGui.QPen(QtGui.QColor("#888")))
        p.drawRect(m, 8, W - m - 8, H - m - 8)
        pts = [q for c in self.curves.values() for q in c]
        if not pts:
            p.drawText(m + 10, H // 2, "Aquí se verán las curvas")
            return
        qx = max(q for q, _ in pts) or 1.0
        py = max(v for _, v in pts) or 1.0
        X = lambda q: m + (W - m - 8) * q / qx            # noqa: E731
        Y = lambda v: H - m - (H - m - 16) * v / py      # noqa: E731
        p.drawText(m, H - 18, "0")
        p.drawText(W - 90, H - 18, f"{qx:,.0f} m³/h".replace(",", "."))
        p.drawText(2, 20, f"{py:.0f} Pa")
        for k, (name, c) in enumerate(self.curves.items()):
            col = QtGui.QColor(self.COLORS[k % len(self.COLORS)])
            p.setPen(QtGui.QPen(col, 2))
            for (a, pa), (b, pb) in zip(c, c[1:]):
                p.drawLine(QtCore.QPointF(X(a), Y(pa)), QtCore.QPointF(X(b), Y(pb)))
            p.drawText(m + 8, 22 + 14 * k, name)
        p.end()


class FanEditor:
    """Editor de un ventilador: familia, modelo, datos del motor y una o varias curvas (pegadas o escritas)."""

    def __init__(self, parent=None, family: str = "", model: str = "", md: dict = None, copy_of: bool = False):
        from ..core import equipment as eq
        self.families = {k: v for k, v in eq.families().items() if v.get("kind") == "ventilador"}
        self.editing = (family, model) if md and md.get("user") and not copy_of else None
        self.curves = {}                               # nombre → texto de la tabla (filas)
        self.dlg = d = QtWidgets.QDialog(parent)
        d.setWindowTitle("RedAire · Ventilador de la biblioteca propia")
        lay = QtWidgets.QVBoxLayout(d)
        self.step = _yellow()
        lay.addWidget(self.step)
        top = QtWidgets.QHBoxLayout()
        lay.addLayout(top)
        f = QtWidgets.QFormLayout()
        top.addLayout(f, 1)
        self.family = QtWidgets.QComboBox()
        self.family.setEditable(True)
        self.family.addItems([""] + sorted(k for k, v in self.families.items() if v.get("adjust") != "rpm"))
        self.family.lineEdit().setPlaceholderText("Fabricante y serie, p. ej. «Sodeca CJBD» o «S&P CHAT»")
        self.model = QtWidgets.QLineEdit()
        self.model.setPlaceholderText("Modelo tal como sale en la ficha")
        self.temp = QtWidgets.QComboBox()
        self.temp.addItems(userlib.TEMPERATURES)
        self.dia = QtWidgets.QSpinBox()
        self.dia.setRange(0, 3000)
        self.dia.setSuffix(" mm")
        self.dia.setSpecialValueText("—")
        self.kw = QtWidgets.QDoubleSpinBox()
        self.kw.setRange(0, 500)
        self.kw.setDecimals(2)
        self.kw.setSuffix(" kW")
        self.kw.setSpecialValueText("—")
        self.rpm = QtWidgets.QSpinBox()
        self.rpm.setRange(0, 10000)
        self.rpm.setSpecialValueText("—")
        self.source = QtWidgets.QLineEdit()
        self.source.setPlaceholderText("Ficha del selector, catálogo, edición…")
        self.notes = QtWidgets.QLineEdit()
        f.addRow("1 · Familia", self.family)
        f.addRow("Modelo", self.model)
        f.addRow("Clase de humos", self.temp)
        f.addRow("Diámetro de rodete", self.dia)
        f.addRow("Potencia del motor", self.kw)
        f.addRow("rpm a 50 Hz", self.rpm)
        f.addRow("Fuente", self.source)
        f.addRow("Notas", self.notes)
        self.preview = CurvePreview()
        top.addWidget(self.preview, 1)
        lay.addWidget(QtWidgets.QLabel("2 · Curvas de presión ESTÁTICA (una por velocidad, frecuencia o ángulo). "
                                       "Copia los puntos de Excel o del PDF y pulsa «Pegar»."))
        mid = QtWidgets.QHBoxLayout()
        lay.addLayout(mid)
        left = QtWidgets.QVBoxLayout()
        mid.addLayout(left)
        self.list = QtWidgets.QListWidget()
        self.list.setMaximumWidth(200)
        left.addWidget(self.list)
        for text, fn in (("Nueva curva…", self.add_curve), ("Renombrar…", self.rename_curve),
                         ("Quitar curva", self.remove_curve)):
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(fn)
            left.addWidget(b)
        right = QtWidgets.QVBoxLayout()
        mid.addLayout(right, 1)
        units = QtWidgets.QHBoxLayout()
        self.qu = QtWidgets.QComboBox()
        self.qu.addItems(list(Q_UNITS))
        self.pu = QtWidgets.QComboBox()
        self.pu.addItems(list(P_UNITS))
        units.addWidget(QtWidgets.QLabel("Unidades de la tabla: caudal"))
        units.addWidget(self.qu)
        units.addWidget(QtWidgets.QLabel("presión"))
        units.addWidget(self.pu)
        units.addStretch(1)
        right.addLayout(units)
        self.table = QtWidgets.QTableWidget(8, 2)
        self.table.setHorizontalHeaderLabels(["Caudal", "Presión estática"])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        right.addWidget(self.table)
        rb = QtWidgets.QHBoxLayout()
        for text, fn in (("Pegar desde Excel / PDF", self.paste), ("Añadir fila", self.add_row),
                         ("Quitar fila", self.remove_row)):
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(fn)
            rb.addWidget(b)
        rb.addStretch(1)
        right.addLayout(rb)
        self.checks = _checks_label()
        lay.addWidget(self.checks)
        self.bb = _buttons(d, "3 · Guardar en mi biblioteca")
        lay.addWidget(self.bb)
        d.resize(1000, 720)
        self._cur = None
        if md:
            self.load(family, model, md, copy_of)
        if not self.curves:
            self.curves["50 Hz"] = []
        self.list.addItems(list(self.curves))
        self.list.currentRowChanged.connect(self.select_curve)
        self.list.setCurrentRow(0)
        self.family.currentTextChanged.connect(lambda *_: self.update())
        self.model.textChanged.connect(lambda *_: self.update())
        for c in (self.qu, self.pu):               # las cifras escritas pasan a leerse en la nueva unidad
            c.currentIndexChanged.connect(lambda *_: self._store())
        self.table.itemChanged.connect(lambda *_: self._store())
        self.update()

    # -------------------------------------------------- curvas
    def load(self, family, model, md, copy_of):
        self.family.setCurrentText(family)
        self.model.setText(model)                     # mismo nombre: la curva propia sustituye a la de serie
        t = md.get("temperature", "-")
        if self.temp.findText(t) < 0:
            self.temp.addItem(t)
        self.temp.setCurrentText(t)
        self.dia.setValue(int(md.get("diameter_mm") or 0))
        kw = md.get("motor_kw")
        self.kw.setValue(float(next(iter(kw.values())) if isinstance(kw, dict) and kw else (kw or 0)))
        self.rpm.setValue(int(md.get("rpm_50hz") or md.get("rpm") or 0))
        note = str(md.get("note", ""))
        if not copy_of and note.startswith("Curva de la biblioteca propia"):
            src = note[len("Curva de la biblioteca propia"):]
            if src.startswith(" ("):
                self.source.setText(src[2:src.find(")")])
            rest = src[src.find(")") + 3:] if ")" in src else ""
            self.notes.setText(rest.rstrip("."))
        elif copy_of:
            self.source.setText("a partir de la curva de serie de RedAire")
        for k, pts in md.get("settings", {}).items():
            self.curves[k] = [[float(q), float(p)] for q, p in pts]

    def _store(self):
        """Lo escrito en la tabla pasa a la curva elegida (en m³/h y Pa)."""
        if self._cur is None:
            return
        kq, kp = Q_UNITS[self.qu.currentText()], P_UNITS[self.pu.currentText()]
        pts = []
        for i in range(self.table.rowCount()):
            a, b = self.table.item(i, 0), self.table.item(i, 1)
            q, p = userlib.number(a.text() if a else ""), userlib.number(b.text() if b else "")
            if q is not None and p is not None:
                pts.append([q * kq, p * kp])
        self.curves[self._cur] = pts
        self.update()

    def select_curve(self, row):
        if row < 0:
            return
        self._cur = None
        name = self.list.item(row).text()
        kq, kp = Q_UNITS[self.qu.currentText()], P_UNITS[self.pu.currentText()]
        pts = self.curves.get(name, [])
        self.table.blockSignals(True)
        self.table.clearContents()
        self.table.setRowCount(max(8, len(pts) + 2))
        for i, (q, p) in enumerate(pts):
            self.table.setItem(i, 0, QtWidgets.QTableWidgetItem(f"{q / kq:g}"))
            self.table.setItem(i, 1, QtWidgets.QTableWidgetItem(f"{p / kp:g}"))
        self.table.blockSignals(False)
        self._cur = name
        self.update()

    def _ask(self, title, text, value=""):
        txt, ok = QtWidgets.QInputDialog.getText(self.dlg, title, text, text=value)
        return txt.strip() if ok else ""

    def add_curve(self, name=None):
        name = name or self._ask("Nueva curva", "Nombre de la curva (p. ej. 40 Hz, Baja, 1.200 rpm, 25°):")
        if not name or name in self.curves:
            return None
        self.curves[name] = []
        self.list.addItem(name)
        self.list.setCurrentRow(self.list.count() - 1)
        return name

    def rename_curve(self, name=None):
        row = self.list.currentRow()
        if row < 0:
            return None
        old = self.list.item(row).text()
        name = name or self._ask("Renombrar curva", "Nuevo nombre:", old)
        if not name or name in self.curves:
            return None
        self.curves = {(name if k == old else k): v for k, v in self.curves.items()}
        self.list.item(row).setText(name)
        self._cur = name
        self.update()
        return name

    def remove_curve(self):
        row = self.list.currentRow()
        if row < 0 or self.list.count() <= 1:
            return
        name = self.list.item(row).text()
        self.curves.pop(name, None)
        self._cur = None
        self.list.takeItem(row)
        self.list.setCurrentRow(0)

    def paste(self, text=None):
        n = _paste_into(self.table, _clipboard() if text is None else text)
        self._store()
        if not n:
            self.step.setText("No hay puntos en el portapapeles: copia las dos columnas (caudal, presión) en Excel o "
                              "en el PDF y vuelve a pulsar «Pegar».")
        return n

    def add_row(self):
        self.table.setRowCount(self.table.rowCount() + 1)

    def remove_row(self):
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)
            self._store()

    # -------------------------------------------------- comprobar y guardar
    def good_curves(self):
        return {k: v for k, v in self.curves.items() if v}

    def errors(self):
        err, warn = userlib.check_fan(self.family.currentText(), self.model.text(), self.families)
        curves = self.good_curves()
        if not curves:
            err.append("Falta al menos una curva con sus puntos.")
        for k, pts in curves.items():
            e, w = userlib.check_curve(k, sorted(pts))      # el orden de las filas da igual; repetidos, no
            err += e
            warn += w
        if not self.kw.value():
            warn.append("Sin potencia de motor: no saldrá en el informe ni en la partida del BC3.")
        if self.temp.currentText() == "-":
            warn.append("Sin clase de humos: no se elegirá cuando la red pida desenfumado (F300 / F400).")
        return err, warn

    def update(self):
        err, warn = self.errors()
        _show_checks(self.checks, err, warn)
        self.preview.set_curves(self.good_curves())
        if not self.family.currentText().strip() or not self.model.text().strip():
            txt = ("Paso 1 de 3 · Escribe la familia (fabricante y serie) y el modelo. Si eliges una serie de RedAire "
                   "(p. ej. S&P CHAT), tu modelo se suma a ella; con el mismo nombre, tu curva sustituye a la de serie.")
        elif not self.good_curves():
            txt = ("Paso 2 de 3 · Mete la curva de presión estática: copia de la ficha los puntos (caudal, presión) y "
                   "pulsa «Pegar». Con varias velocidades o frecuencias, «Nueva curva…» para cada una.")
        elif err:
            txt = "Paso 2 de 3 · Corrige lo marcado en rojo."
        else:
            txt = "Paso 3 de 3 · Comprueba el dibujo de la curva y pulsa «Guardar en mi biblioteca»."
        self.step.setText(txt)
        self.bb.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(not err)

    def model_data(self) -> dict:
        return userlib.fan_model({k: sorted(v) for k, v in self.good_curves().items()}, self.kw.value() or None,
                                 self.temp.currentText(), self.dia.value() or None, self.rpm.value() or None,
                                 self.notes.text(), self.source.text())

    def save(self):
        err, _ = self.errors()
        if err:
            raise ValueError(err[0])
        fam, mod = self.family.currentText().strip(), self.model.text().strip()
        if self.editing and self.editing != (fam, mod):
            userlib.delete("ventiladores", *self.editing)
        userlib.save_fan(fam, mod, self.model_data(), self.source.text())
        return fam, mod

    def exec(self):
        while _exec(self.dlg):
            try:
                return self.save()
            except (OSError, ValueError) as e:
                self.step.setText(f"No se ha podido guardar: {e}")
        return None


# ------------------------------------------------------------------ cuadro principal
def user_grilles():
    out = []
    for p in userlib.files("rejillas"):
        try:
            out.append(userlib.read(p))
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda c: c.get("model", ""))


def user_fans():
    """[(familia, modelo, datos)] de la biblioteca propia."""
    out = []
    for p in userlib.files("ventiladores"):
        try:
            data = userlib.read(p)
        except (OSError, ValueError):
            continue
        for m, md in data.get("models", {}).items():
            out.append((data.get("family", ""), m, md))
    return sorted(out, key=lambda t: (t[0], t[1]))


class LibraryDialog:
    def __init__(self, parent=None):
        self.dlg = d = QtWidgets.QDialog(parent)
        d.setWindowTitle("RedAire · Biblioteca propia de rejillas y ventiladores")
        lay = QtWidgets.QVBoxLayout(d)
        self.step = _yellow()
        lay.addWidget(self.step)
        where = QtWidgets.QHBoxLayout()
        self.where = QtWidgets.QLabel(f"Carpeta: {userlib.base_dir() or '—'} (no se borra al actualizar RedAire)")
        self.where.setWordWrap(True)
        where.addWidget(self.where, 1)
        b = QtWidgets.QPushButton("Abrir carpeta")
        b.clicked.connect(self.open_folder)
        where.addWidget(b)
        lay.addLayout(where)
        self.tabs = QtWidgets.QTabWidget()
        lay.addWidget(self.tabs)
        self.glist, gbox = self._tab("Rejillas", [
            ("Nueva rejilla…", self.new_grille), ("Partir de una de serie…", self.copy_grille),
            ("Editar…", self.edit_grille), ("Exportar…", lambda: self.export("rejillas")),
            ("Borrar", lambda: self.remove("rejillas"))])
        self.flist, fbox = self._tab("Ventiladores", [
            ("Nuevo ventilador…", self.new_fan), ("Partir de uno de serie…", self.copy_fan),
            ("Editar…", self.edit_fan), ("Exportar…", lambda: self.export("ventiladores")),
            ("Borrar", lambda: self.remove("ventiladores"))])
        self.glist.itemDoubleClicked.connect(lambda *_: self.edit_grille())
        self.flist.itemDoubleClicked.connect(lambda *_: self.edit_fan())
        bottom = QtWidgets.QHBoxLayout()
        imp = QtWidgets.QPushButton("Importar archivo de otra biblioteca…")
        imp.clicked.connect(self.import_files)
        bottom.addWidget(imp)
        bottom.addStretch(1)
        from .whatsthis import add_help
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
        add_help(bb, HELP)
        bb.rejected.connect(d.reject)
        bottom.addWidget(bb)
        lay.addLayout(bottom)
        self.tabs.currentChanged.connect(lambda *_: self.refresh())
        d.resize(760, 520)
        self.refresh()

    def _tab(self, title, buttons):
        w = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(w)
        lst = QtWidgets.QListWidget()
        h.addWidget(lst, 1)
        col = QtWidgets.QVBoxLayout()
        for text, fn in buttons:
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(fn)
            col.addWidget(b)
        col.addStretch(1)
        h.addLayout(col)
        self.tabs.addTab(w, title)
        return lst, col

    def refresh(self, done: str = ""):
        self.glist.clear()
        for c in user_grilles():
            it = QtWidgets.QListWidgetItem(f"{c['model']}  ·  {c.get('type', '')}, {len(c.get('groups', []))} medidas")
            it.setData(QtCore.Qt.UserRole, c["model"])
            self.glist.addItem(it)
        self.flist.clear()
        for fam, m, md in user_fans():
            it = QtWidgets.QListWidgetItem(f"{fam}  ·  {m}  ({', '.join(md.get('settings', {}))})")
            it.setData(QtCore.Qt.UserRole, (fam, m))
            self.flist.addItem(it)
        grilles = self.tabs.currentIndex() == 0
        n = self.glist.count() if grilles else self.flist.count()
        what = "rejilla" if grilles else "ventilador"
        if n == 0:
            txt = (f"Aún no tienes ningún {what} propio. Pulsa «Nueva…» y copia los datos de la ficha, o «Partir de "
                   f"una de serie…» para ajustar uno que ya tiene RedAire.")
        else:
            txt = (f"Tienes {n} {what}{'es' if not grilles and n > 1 else ('s' if n > 1 else '')} propio{'s' if n > 1 else ''}. "
                   "Doble clic para editar. Lo guardado ya sale en los desplegables (Modelo de las rejillas, Catálogo "
                   "de los ventiladores).")
        self.step.setText((done + " " if done else "") + txt)

    def _after_save(self, what: str):
        n = refresh_documents()
        self.refresh(f"Guardado: {what}." + (f" {n} elementos del dibujo actualizados." if n else ""))

    # rejillas
    def new_grille(self):
        m = GrilleEditor(self.dlg).exec()
        if m:
            self._after_save(m)

    def copy_grille(self):
        from ..core import terminals as tcat
        names = sorted(m for m, c in tcat.catalogs().items() if not c.get("user") and c.get("groups"))
        name, ok = QtWidgets.QInputDialog.getItem(self.dlg, "Partir de una rejilla de serie",
                                                  "Rejilla de RedAire que quieres copiar y ajustar:", names, 0, False)
        if ok and name:
            m = GrilleEditor(self.dlg, tcat.catalogs()[name], copy_of=name).exec()
            if m:
                self._after_save(m)

    def _sel(self, lst):
        it = lst.currentItem()
        if it is None:
            self.refresh("Pincha antes uno de la lista.")
            return None
        return it.data(QtCore.Qt.UserRole)

    def edit_grille(self):
        name = self._sel(self.glist)
        if name is None:
            return
        cat = next(c for c in user_grilles() if c["model"] == name)
        m = GrilleEditor(self.dlg, cat).exec()
        if m:
            self._after_save(m)

    # ventiladores
    def new_fan(self):
        r = FanEditor(self.dlg).exec()
        if r:
            self._after_save(" · ".join(r))

    def copy_fan(self):
        from ..core import equipment as eq
        opts = [(f, m) for f, c in sorted(eq.families().items()) if c.get("kind") == "ventilador"
                and c.get("adjust") != "rpm" for m, md in c["models"].items() if "settings" in md and not md.get("user")]
        labels = [f"{f} · {m}" for f, m in opts]
        lab, ok = QtWidgets.QInputDialog.getItem(self.dlg, "Partir de un ventilador de serie",
                                                 "Ventilador de RedAire que quieres copiar y ajustar (con el mismo nombre, "
                                                 "tu curva sustituirá a la de serie):", labels, 0, False)
        if ok and lab:
            f, m = opts[labels.index(lab)]
            r = FanEditor(self.dlg, f, m, eq.families()[f]["models"][m], copy_of=True).exec()
            if r:
                self._after_save(" · ".join(r))

    def edit_fan(self):
        key = self._sel(self.flist)
        if key is None:
            return
        fam, m = key
        md = next(md for f, mm, md in user_fans() if (f, mm) == (fam, m))
        r = FanEditor(self.dlg, fam, m, md).exec()
        if r:
            self._after_save(" · ".join(r))

    # comunes
    def remove(self, kind):
        lst = self.glist if kind == "rejillas" else self.flist
        key = self._sel(lst)
        if key is None:
            return False
        what = key if kind == "rejillas" else " · ".join(key)
        r = QtWidgets.QMessageBox.question(self.dlg, "Borrar de la biblioteca",
                                           f"¿Borrar «{what}» de tu biblioteca? Los elementos del dibujo que lo usen "
                                           "pasarán a «manual» / «auto».")
        if r != QtWidgets.QMessageBox.Yes:
            return False
        ok = userlib.delete(kind, key) if kind == "rejillas" else userlib.delete(kind, *key)
        refresh_documents()
        self.refresh(f"Borrado: {what}." if ok else "No se ha encontrado.")
        return ok

    def export(self, kind, path=None):
        lst = self.glist if kind == "rejillas" else self.flist
        key = self._sel(lst)
        if key is None:
            return None
        name = key if kind == "rejillas" else key[1]
        if path is None:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self.dlg, "Exportar de mi biblioteca",
                                                            userlib.slug(name) + ".json", "RedAire (*.json)")
        if not path:
            return None
        out = userlib.export(kind, key, path) if kind == "rejillas" else userlib.export(kind, key[0], path, key[1])
        self.refresh(f"Exportado a {out}: pásalo a otro ordenador y allí «Importar archivo…».")
        return out

    def import_files(self, paths=None):
        from ..core import terminals as tcat
        if paths is None:
            paths, _ = QtWidgets.QFileDialog.getOpenFileNames(self.dlg, "Importar a mi biblioteca", "",
                                                              "RedAire (*.json)")
        builtin = [m for m, c in tcat.catalogs().items() if not c.get("user")]
        done, bad = [], []
        for p in paths or []:
            try:
                kind, names = userlib.import_file(p, builtin)
                done += names
            except (OSError, ValueError, KeyError) as e:
                bad.append(f"{os.path.basename(p)}: {e}")
        refresh_documents()
        msg = (f"Importado: {', '.join(done)}." if done else "") + (f" No se pudo: {'; '.join(bad)}." if bad else "")
        self.refresh(msg.strip())
        return done, bad

    def open_folder(self):
        d = userlib.base_dir()
        if d:
            os.makedirs(d, exist_ok=True)
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(d))

    def exec(self):
        return _exec(self.dlg)


def start(parent=None):
    import FreeCADGui as Gui
    return LibraryDialog(parent or Gui.getMainWindow()).exec()
