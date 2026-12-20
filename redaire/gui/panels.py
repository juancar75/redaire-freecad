# SPDX-License-Identifier: GPL-3.0-or-later
"""Panel de parámetros de la red y dock de resultados."""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

from ..core import report
from ..core.model import SYSTEM_VELOCITIES
from . import objects
from .objects import RESULTS
from .qt import QtCore, QtGui, QtWidgets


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

DOCK_NAME = "RedAireResultados"


# ------------------------------------------------------------------ panel
def _labels():
    """Textos de los valores de las listas (lo que ve el usuario; la propiedad guarda la clave)."""
    from ..core.climaver import ELBOW_TYPES, PRODUCTS
    from ..core.insulation import DUCT_TYPES, MATERIALS
    from ..core.model import SYSTEM_LABELS
    return {"TipoRed": SYSTEM_LABELS, "TipoConducto": DUCT_TYPES,
            "MaterialAislamiento": {k: v.get("label", k) for k, v in MATERIALS.items()},
            "ProductoClimaver": {k: v["label"] for k, v in PRODUCTS.items()},
            "CodoClimaver": {k: f"codo {k}" for k in ELBOW_TYPES},
            "EjeGuia": {"centro": "eje del conducto (centrado)", "arriba": "cara de arriba (enrasado al techo)",
                        "abajo": "cara de abajo"},
            "Metodo": {"friccion": "pérdida de carga constante", "velocidad": "velocidad máxima"},
            "LibreriaAccesorios": {"smacna": "SMACNA Duct Design 1990", "generico": "genérica (VERIFICAR)"},
            "MedicionAislamiento": {"une92315": "UNE 92315 (cara exterior, con piezas)", "ejes": "entre ejes"},
            "UnionTransversal": {"vaina": "vaina", "perfil20": "perfil integral 20", "perfil30": "perfil integral 30"},
            "UbicacionConducto": {"patinillo": "patinillo / falso techo de placa",
                                  "techo_registrable": "falso techo registrable", "visto": "visto"}}


def _is_cv(v):
    return v.get("TipoConducto") == "climaver"


def _insulated(v):
    return v.get("TipoConducto") not in ("sin_aislar", "climaver", None)


#: pestañas del panel: (título, [(propiedad, etiqueta, tipo, opciones, visible si)]); tipo: enum, bool, str,
#: float (sufijo, mín, máx, paso, decimales, texto del 0) o choice (valores fijos)
TABS = [
    ("Red", [
        ("TipoRed", "Tipo de red", "enum", None, None),
        ("Planta", "Planta / zona", "str", "p. ej. Sótano 1", None),
        ("Circuito", "Circuito", "str", "p. ej. UTA-01 (vacío = nombre de la red)", None),
        ("Generar3D", "Dibujar los conductos en 3D", "bool", None, None),
    ]),
    ("Conducto", [
        ("TipoConducto", "Tipo de conducto", "enum", None, None),
        ("Forma", "Forma", "enum", None, None),
        ("Material", "Material de chapa", "enum", None, lambda v: not _is_cv(v)),
        ("ProductoClimaver", "Panel CLIMAVER", "enum", None, _is_cv),
        ("CodoClimaver", "Codos CLIMAVER", "enum", None, _is_cv),
        ("EjeGuia", "Eje guía del trazado", "enum", None, None),
        ("AlturaFija", "Altura fija", "float", (" mm", 0, 2000, 50, 0, "libre"), lambda v: v.get("Forma") != "circular"),
        ("RelacionMax", "Relación máx. de lados", "float", ("", 1, 10, 0.5, 1, None), lambda v: v.get("Forma") != "circular"),
        ("ClasePresion", "Clase de presión", "choice", [125, 250, 500, 700, 1000, 1500, 2500], None),
        ("ClaseEstanquidad", "Clase de estanquidad", "enum", None, None),
        ("UnionTransversal", "Unión transversal", "enum", None, lambda v: not _is_cv(v)),
        ("FlexibleDifusores", "Flexible a difusores (RITE: máx. 1,5 m)", "bool", None, None),
        ("CompresionFlexible", "Compresión del flexible", "float", (" %", 0, 30, 1, 1, None),
         lambda v: bool(v.get("FlexibleDifusores"))),
        ("RegistrosLimpieza", "Registros de limpieza (UNE-EN 12097)", "bool", None, None),
    ]),
    ("Aislamiento", [
        ("AireTratado", "Aire tratado (comprobar RITE)", "bool", None, None),
        ("Ubicacion", "Conducto en", "enum", None, None),
        ("MaterialAislamiento", "Aislante", "enum", None, _insulated),
        ("EspesorAislamiento", "Espesor", "float", (" mm", 0, 200, 5, 0, "mínimo RITE"), _insulated),
        ("MedicionAislamiento", "Medición", "enum", None, lambda v: _insulated(v) or _is_cv(v)),
        ("MermaPanel", "Merma de panel", "float", (" %", 0, 50, 1, 0, None), _is_cv),
    ]),
    ("Cálculo", [
        ("Metodo", "Método", "enum", None, None),
        ("FriccionObjetivo", "Pérdida objetivo", "float", (" Pa/m", 0.1, 10, 0.1, 2, None),
         lambda v: v.get("Metodo") != "velocidad"),
        ("VmaxTronco", "V máx. tronco", "float", (" m/s", 1, 20, 0.5, 1, None), None),
        ("VmaxRamal", "V máx. ramal", "float", (" m/s", 1, 20, 0.5, 1, None), None),
        ("CriterioNC", "Criterio acústico NC", "float", ("", 0, 70, 5, 0, "sin criterio"), None),
        ("UbicacionConducto", "Conducto (acústica)", "enum", None, lambda v: (v.get("CriterioNC") or 0) > 0),
        ("LibreriaAccesorios", "Pérdidas de las piezas", "enum", None, None),
        ("SeparacionCuelgues", "Separación de cuelgues", "float", (" m", 0, 3.7, 0.5, 1, "SMACNA"),
         lambda v: not _is_cv(v)),
    ]),
]


class NetworkTaskPanel:
    """Panel de tareas de la red, por pestañas (Red, Conducto, Aislamiento, Cálculo y Estado), con solo los
    campos que aplican a lo elegido (p. ej. el panel CLIMAVER solo si el conducto es CLIMAVER). Cada campo
    lleva de ayuda la descripción de su propiedad. Aceptar = guardar y recalcular."""

    def __init__(self, obj):
        self.obj = obj
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Red de conductos")
        top = QtWidgets.QVBoxLayout(self.form)
        self.tabs = QtWidgets.QTabWidget()
        top.addWidget(self.tabs)
        self.w, self.rows, self._labels = {}, {}, _labels()
        for title, fields in TABS:
            page = QtWidgets.QWidget()
            lay = QtWidgets.QFormLayout(page)
            for prop, label, kind, opt, vis in fields:
                if not hasattr(obj, prop):
                    continue
                wdg = self._widget(prop, kind, opt)
                try:
                    tip = obj.getDocumentationOfProperty(prop)
                except Exception:
                    tip = ""
                if tip:
                    wdg.setToolTip(tip)
                lab = QtWidgets.QLabel(label) if kind != "bool" else None
                if lab is not None:
                    lay.addRow(lab, wdg)
                else:
                    lay.addRow(wdg)
                self.w[prop] = wdg
                self.rows[prop] = (lab, wdg, vis)
            self.tabs.addTab(page, title)
        self.tabs.addTab(self._status_page(), "Estado")
        # nombres de antes (pruebas y macros)
        self.system, self.shape, self.height = self.w["TipoRed"], self.w["Forma"], self.w["AlturaFija"]
        self.vmain, self.vbranch, self.r = self.w["VmaxTronco"], self.w["VmaxRamal"], self.w["FriccionObjetivo"]
        self.system.currentIndexChanged.connect(lambda _=None: self._system_defaults(self._value("TipoRed")))
        self._refresh()

    # -------------------------------------------------------------- widgets
    def _widget(self, prop, kind, opt):
        o = self.obj
        if kind == "enum":
            c = QtWidgets.QComboBox()
            names = self._labels.get(prop, {})
            for key in o.getEnumerationsOfProperty(prop):
                c.addItem(names.get(key, key), key)
            i = c.findData(getattr(o, prop))
            c.setCurrentIndex(max(i, 0))
            c.currentIndexChanged.connect(lambda _=None: self._refresh())
            return c
        if kind == "choice":
            c = QtWidgets.QComboBox()
            for v in opt:
                c.addItem(f"{v} Pa", float(v))
            cur = float(getattr(o, prop) or 0)
            i = c.findData(cur)
            if i < 0:
                c.addItem(f"{cur:g} Pa", cur)
                i = c.count() - 1
            c.setCurrentIndex(i)
            return c
        if kind == "bool":
            b = QtWidgets.QCheckBox(next(lab for f in TABS for p, lab, *_ in f[1] if p == prop))
            b.setChecked(bool(getattr(o, prop)))
            b.toggled.connect(lambda _=None: self._refresh())
            return b
        if kind == "str":
            e = QtWidgets.QLineEdit(getattr(o, prop, "") or "")
            e.setPlaceholderText(opt or "")
            return e
        suffix, lo, hi, step, dec, special = opt
        sp = QtWidgets.QDoubleSpinBox()
        sp.setRange(lo, hi)
        sp.setDecimals(dec)
        sp.setSingleStep(step)
        sp.setSuffix(suffix)
        if special:
            sp.setSpecialValueText(special)
        sp.setValue(float(getattr(o, prop) or 0.0))
        sp.valueChanged.connect(lambda _=None: self._refresh())
        return sp

    def _value(self, prop):
        w = self.w.get(prop)
        if w is None:
            return getattr(self.obj, prop, None)
        if isinstance(w, QtWidgets.QComboBox):
            return w.currentData()
        if isinstance(w, QtWidgets.QCheckBox):
            return w.isChecked()
        if isinstance(w, QtWidgets.QLineEdit):
            return w.text().strip()
        return w.value()

    def values(self) -> dict:
        """Valores del panel por propiedad."""
        return {p: self._value(p) for p in self.w}

    def _refresh(self):
        """Muestra u oculta los campos según lo elegido (y la pestaña Aislamiento si no aplica nada)."""
        v = self.values()
        for prop, (lab, wdg, vis) in self.rows.items():
            show = vis is None or bool(vis(v))
            wdg.setVisible(show)
            if lab is not None:
                lab.setVisible(show)

    def _status_page(self):
        """Estado del último cálculo y sus avisos."""
        page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(page)
        o = self.obj
        txt = [f"<b>{getattr(o, 'Estado', '') or 'Sin calcular'}</b>"]
        if getattr(o, "CaudalTotal", 0):
            txt.append(f"Caudal {o.CaudalTotal:.0f} m³/h · ΔP crítica {getattr(o, 'PresionCritica', 0):.1f} Pa")
        lab = QtWidgets.QLabel("<br>".join(txt))
        lab.setWordWrap(True)
        lay.addWidget(lab)
        warns = []
        if o.Name in RESULTS:
            warns = list(RESULTS[o.Name][1].warnings)
        self.warnings = QtWidgets.QListWidget()
        self.warnings.addItems(warns or ["Sin avisos"])
        self.warnings.setWordWrap(True)
        lay.addWidget(QtWidgets.QLabel(f"Avisos ({len(warns)})"))
        lay.addWidget(self.warnings)
        return page

    def _system_defaults(self, system):
        """Al cambiar tipo de red, propone sus velocidades (SYSTEM_VELOCITIES)."""
        vmain, vbranch = SYSTEM_VELOCITIES[system]
        self.vmain.setValue(vmain)
        self.vbranch.setValue(vbranch)

    @objects.undoable("Datos de la red")
    def accept(self):
        """Aceptar: copia el panel a las propiedades, recalcula y muestra resultados."""
        o = self.obj
        for prop, val in self.values().items():
            if val is None:
                continue
            if getattr(o, prop, None) != val:
                setattr(o, prop, val)
        o.touch()
        o.Document.recompute()
        _close_edit()
        show_results(o)
        return True

    def reject(self):
        """Cancelar: cierra sin cambiar nada."""
        _close_edit()
        return True

    def getStandardButtons(self):
        """Botones Aceptar y Cancelar del panel de tareas."""
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        """Botón «?» (Ayuda) del panel: ficha de la herramienta sin salir de RedAire."""
        from .whatsthis import show
        show(getattr(self, "HELP_CMD", "RedAire_Network"))


def _close_edit():
    """Sale del modo edición (si se abrió con doble clic) y cierra el panel."""
    try:
        Gui.ActiveDocument.resetEdit()
    except Exception:
        pass
    Gui.Control.closeDialog()


# ------------------------------------------------------------------ dock
class ResultsWidget(QtWidgets.QWidget):
    """Panel inferior de resultados: pestañas, Recalcular, Fijar medidas, Dimensionar y exportaciones."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.net_obj = None
        v = QtWidgets.QVBoxLayout(self)
        self.title = QtWidgets.QLabel("Sin cálculo")
        self.title.setWordWrap(True)
        v.addWidget(self.title)
        self.tabs = QtWidgets.QTabWidget()
        v.addWidget(self.tabs)
        self.tables = {}
        for key, label in (("summary", "Resumen"), ("seg", "Tramos"), ("fit", "Piezas"),
                           ("term", "Terminales"), ("bom", "Mediciones"), ("une", "Piezas UNE"),
                           ("equip", "Equipos")):
            t = QtWidgets.QTableWidget()
            t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
            t.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
            self.tables[key] = t
            self.tabs.addTab(t, label)
        self.tables["seg"].itemSelectionChanged.connect(self._select_segment)
        # la columna Sección de Tramos se edita (doble clic): fija la medida de ese tramo
        self.tables["seg"].setEditTriggers(QtWidgets.QAbstractItemView.DoubleClicked)
        self.tables["seg"].itemChanged.connect(self._size_edited)
        h = QtWidgets.QHBoxLayout()
        for text, slot in (("Recalcular", self.recalc),
                           ("Fijar medidas", self.lock_all),
                           ("Dimensionar todo", self.resize_all),
                           ("Exportar CSV…", self.export_csv),
                           ("Mediciones BC3…", self.export_bc3)):
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(slot)
            h.addWidget(b)
        v.addLayout(h)

    SIZE_COL = 6  # columna "Sección" de report.SEG_HEAD

    def _fill(self, table, head, rows):
        """Rellena una tabla; resalta PENDIENTE/NO/CRÍTICO y deja editable solo la columna Sección de Tramos."""
        table.blockSignals(True)
        table.clear()
        table.setColumnCount(len(head))
        table.setRowCount(len(rows))
        table.setHorizontalHeaderLabels(head)
        for i, r in enumerate(rows):
            for j, c in enumerate(r):
                item = QtWidgets.QTableWidgetItem(str(c))
                if str(c) in ("PENDIENTE", "NO") or str(c).startswith("← CRÍTICO"):
                    item.setForeground(QtGui.QBrush(QtGui.QColor(200, 0, 0)))
                editable = table is self.tables.get("seg") and j == self.SIZE_COL
                if not editable:
                    item.setFlags(item.flags() & ~QtCore.Qt.ItemIsEditable)
                else:
                    item.setToolTip("Doble clic: escribe la medida (Ø315, 400x200). Vacío = automática")
                table.setItem(i, j, item)
        table.resizeColumnsToContents()
        table.blockSignals(False)

    def show_for(self, net_obj):
        """Muestra los resultados de una red (o su estado de error)."""
        self.net_obj = net_obj
        data = RESULTS.get(net_obj.Name)
        if data is None:
            self.title.setText(f"{net_obj.Label}: {net_obj.Estado or 'sin calcular'}")
            for t in self.tables.values():
                t.clear()
                t.setRowCount(0)
            return
        _, res = data
        circ = getattr(getattr(res, "settings", None), "circuit_label", "")
        self.title.setText(f"<b>{net_obj.Label}</b> ({circ}) — {res.status}")
        self._fill(self.tables["summary"], ["Concepto", "Valor"], report.summary_rows(res))
        self._fill(self.tables["seg"], report.SEG_HEAD, report.segment_rows(res))
        self._fill(self.tables["fit"], report.FIT_HEAD, report.fitting_rows(res))
        self._fill(self.tables["term"], report.TERM_HEAD, report.terminal_rows(res))
        self._fill(self.tables["bom"], ["Capítulo", "Descripción", "Cantidad", "m2", "kg"],
                   report.bom_rows(res))
        self._fill(self.tables["une"], report.UNE_HEAD, report.une_rows(res))
        self._fill(self.tables["equip"], ["Concepto", "Valor"], equipment_rows(net_obj.Document))

    def recalc(self):
        """Fuerza el recálculo y refresca las tablas."""
        if self.net_obj is None:
            return
        self.net_obj.touch()
        self.net_obj.Document.recompute()
        self.show_for(self.net_obj)

    def lock_all(self):
        """Fija las medidas actuales de todos los tramos y recalcula."""
        if self.net_obj is not None:
            from .objects import lock_all
            lock_all(self.net_obj)
            self.recalc()

    def resize_all(self):
        """Libera las medidas fijadas y recalcula."""
        if self.net_obj is not None:
            from .objects import clear_locks
            clear_locks(self.net_obj)
            self.recalc()

    def export_bc3(self):
        """Guarda en BC3 las mediciones de TODAS las redes del documento, desglosadas por circuito."""
        if self.net_obj is not None:
            from .commands import _networks
            export_bc3_dialog(_networks(self.net_obj.Document), self)

    def _size_edited(self, item):
        """Edición de la celda Sección: fija esa medida (vacío = automática) y recalcula."""
        if item.column() != self.SIZE_COL or self.net_obj is None or self.net_obj.Name not in RESULTS:
            return
        net, res = RESULTS[self.net_obj.Name]
        sid = self.tables["seg"].item(item.row(), 0).text()
        s = res.segments.get(sid)
        if s is None:
            return
        from .objects import set_lock
        try:
            set_lock(self.net_obj, net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz, item.text())
        except ValueError as e:
            _wt_message(self, "RedAire", str(e), "RedAire_Results", warning=True)
            self.show_for(self.net_obj)
            return
        self.recalc()

    def export_csv(self):
        """Guarda todas las tablas en CSV."""
        if self.net_obj is None or self.net_obj.Name not in RESULTS:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar resultados",
                                                        f"{self.net_obj.Label}.csv", "CSV (*.csv)")
        if path:
            report.write_csv(RESULTS[self.net_obj.Name][1], path)
            App.Console.PrintMessage(f"RedAire: resultados guardados en {path}\n")

    def _select_segment(self):
        """Al elegir un tramo, resalta en 3D las líneas de las que sale (ayuda a localizarlo)."""
        rows = self.tables["seg"].selectionModel().selectedRows()
        if not rows or self.net_obj is None or self.net_obj.Name not in RESULTS:
            return
        net, res = RESULTS[self.net_obj.Name]
        sid = self.tables["seg"].item(rows[0].row(), 0).text()
        s = res.segments.get(sid)
        if s is None:
            return
        a, b = net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz
        mid = App.Vector(*[(a[i] + b[i]) / 2 for i in range(3)])
        Gui.Selection.clearSelection()
        for o in self.net_obj.Lineas:
            for i, e in enumerate(o.Shape.Edges):
                if e.distToShape(_vertex(mid))[0] < 1.0:
                    Gui.Selection.addSelection(o, f"Edge{i + 1}")


def equipment_rows(doc):
    """Filas de la pestaña Equipos: todos los recuperadores del documento."""
    from ..core.equipment import summary_rows
    from .objects import EQUIP_RESULTS, RESULTS, proxy_type
    rows = []
    for o in doc.Objects:
        if proxy_type(o) == "RedAire_Recovery" and o.Name in EQUIP_RESULTS:
            rows.append([f"── {o.Label}", ""])
            rows += summary_rows(EQUIP_RESULTS[o.Name])
    from ..core.equipment import fan_rows
    for o in doc.Objects:
        if proxy_type(o) == "RedAire_Network" and o.Name in RESULTS:
            fs = getattr(RESULTS[o.Name][1], "fan_selection", None)
            if fs is not None:
                rows.append([f"── {o.Label}", ""])
                rows += fan_rows(fs)
    return rows or [["Sin equipos", "Menú RedAire → Recuperador de calor, o un ventilador con Catalogo"]]


def bc3_equipment(done):
    """Equipos de las redes calculadas para el capítulo RA5 del BC3: recuperadores, ventiladores de
    catálogo y fancoils de catálogo (ud, sin precio). ``done``: redes con resultados."""
    if not done:
        return []
    doc = done[0].Document
    from .objects import EQUIP_RESULTS, proxy_type
    equip = [(EQUIP_RESULTS[o.Name], o.Label) for o in doc.Objects
             if proxy_type(o) == "RedAire_Recovery" and o.Name in EQUIP_RESULTS]
    equip += [(RESULTS[n.Name][1].fan_selection, RESULTS[n.Name][0].settings.circuit_label or n.Label)
              for n in done if getattr(RESULTS[n.Name][1], "fan_selection", None) is not None]
    from ..core.bc3 import accessory_item, fancoil_item
    for n in done:                                   # accesorios de montaje marcados en el ventilador
        res, src = RESULTS[n.Name][1], getattr(n.Proxy, "_source_obj", None)
        fs = getattr(res, "fan_selection", None)
        if src is None or fs is None or not fs.model:
            continue
        from ..core import equipment as eq
        from ..core import fan_accessories as fa
        from ..core.model import POSITIVE_SYSTEMS
        positive = RESULTS[n.Name][0].settings.system in POSITIVE_SYSTEMS
        from ..core import fan_geom as fg
        data = ((eq.families().get(src.Catalogo) or {}).get("models") or {}).get(fs.model)
        net_c = RESULTS[n.Name][0]
        sg0 = next((x for x in res.segments.values() if x.n_from == net_c.source.node), None)
        accs0 = fa.accessories(src.Catalogo, fs.model, data)
        flags = {k: bool(getattr(src, k, v)) for k, v in fa.initial_flags(accs0, positive).items()}
        flags["AccTransicion"] = bool(getattr(src, "AccTransicion", False))
        _, chosen = fa.fan_set(src.Catalogo, fs.model, data, positive, flags,
                               fg.fan_box(src.Catalogo, fs.model, data), sg0.section if sg0 is not None else None,
                               getattr(src, "BocaLibre", "libre"))
        from ..core.bc3 import fan_mount_item
        mit = fan_mount_item(f"{fs.family} {fs.model}", getattr(src, "Montaje", ""),
                             "ºC" in str(getattr(src, "TemperaturaHumos", "-")) or "CHGT" in fs.family)
        from .objects import parallel
        if mit is not None:
            mit.qty = float(parallel(src))
            equip.append((mit, src.Nombre or src.Label))
        side = fa.connected_side(positive)
        for a in chosen:
            if a.role in fa.FREE_ONLY and a.side == side:
                continue
            it_ = accessory_item(a, f"{fs.family} {fs.model}")
            it_.qty = float(parallel(src))
            equip.append((it_, src.Nombre or src.Label))
    for n in done:                                   # fancoils de catálogo: ud, sin precio
        res, src = RESULTS[n.Name][1], getattr(n.Proxy, "_source_obj", None)
        if src is None or getattr(src, "TipoEquipo", "") != "fancoil":
            continue
        if getattr(src, "CatalogoFancoil", "manual") == "manual":
            continue
        it = fancoil_item(getattr(src, "ModeloFancoil", "") or src.CatalogoFancoil, getattr(res, "fancoil", None))
        if it is not None:
            equip.append((it, src.Nombre or src.Label))
    from ..core.bc3 import silencer_item
    from ..core import silencers as sil_
    for n in done:                                   # silenciadores de catálogo (RA5, ud, sin precio)
        res = RESULTS[n.Name][1]
        for fit in getattr(res, "fittings", {}).values():
            if fit.kind == "adicional" and sil_.attenuation_text((fit.detail or "").split(": ")[-1]):
                lab = fit.detail.split(": ")[-1]
                equip.append((silencer_item(lab, sil_.attenuation_text(lab)), n.Label))
    equip += garage_equipment(doc)
    try:                                             # huecos de paso de las salas de ventiladores (RA5, ud)
        from .fan_room_tool import bc3_items
        equip += bc3_items(doc)
    except Exception as e:
        App.Console.PrintWarning(f"RedAire: huecos de paso de la sala de ventiladores: {e}\n")
    try:                                             # conductos EI y foseados (ml)
        from .fire_duct_tool import bc3_items as ei_items
        equip += ei_items(doc)
    except Exception as e:
        App.Console.PrintWarning(f"RedAire: conductos EI: {e}\n")
    return equip


def garage_equipment(doc):
    """Partidas de garaje del documento (no dependen de una red): cuadros, detección de gases con su
    cableado y rejillas de admisión natural (RA5/RA3, sin precio)."""
    from ..core.bc3 import co_cable_item, co_item, natural_grille_item
    from .objects import proxy_type
    equip = []
    from ..core.bc3 import fan_panel_item, fire_panel_item
    gfans = [o for o in doc.Objects if proxy_type(o) == "RedAire_Source" and getattr(o, "FuncionGaraje", "")]
    for o in doc.Objects:                            # garaje: cuadro de mando de ventiladores (RA5, ud, sin precio)
        if proxy_type(o) == "RedAire_FanPanel":
            from .objects import parallel
            n = int(getattr(o, "Ventiladores", 0) or 0) or sum(parallel(f) for f in gfans)
            if getattr(o, "TipoCuadro", "mando") == "bomberos":
                equip.append((fire_panel_item(n, getattr(o, "Modelo", "")), "Cuadro de bomberos"))
                continue
            equip.append((fan_panel_item(n, getattr(o, "Arranque", ""), bool(getattr(o, "ControlHumo", True)),
                                         getattr(o, "Modelo", "")), "Cuadro de mando"))
    from .objects import co_element
    for o in doc.Objects:                            # garaje: detección de CO / NO2 (RA5, ud, sin precio)
        if proxy_type(o) == "RedAire_CODetector":
            el = co_element(o)
            equip.append((co_item(el == "central", getattr(o, "Modelo", ""), element=el,
                                  gases=getattr(o, "Gases", "CO")), "Detección de CO"))
    from .ambientes import co_cable_m
    for floor, metres in co_cable_m(doc).items():    # cableado de bus de la detección, por planta (ml)
        if metres > 0:
            equip.append((co_cable_item(metres, floor), f"Cableado de detección {floor}".strip()))
    for o in doc.Objects:                            # garaje: rejillas de admisión natural (RA3, ud, sin precio)
        if proxy_type(o) == "RedAire_NaturalOpening":
            v = lambda p: float(getattr(getattr(o, p), "Value", getattr(o, p)) or 0)  # noqa: E731
            equip.append((natural_grille_item(v("Ancho"), v("Alto"), getattr(o, "ModeloRejilla", ""),
                                              float(getattr(o, "AreaLibrePct", 0) or 0),
                                              getattr(o, "Medida", "")), "Admisión natural"))
    return equip


def export_bc3_dialog(nets, parent=None, path=None):
    """Escribe en un BC3 las mediciones de una o varias redes, desglosadas por circuito.

    ``nets``: una red o una lista (p. ej. todas las del documento). ``path``: si no se da, se
    pregunta. Devuelve la ruta o None.
    """
    nets = nets if isinstance(nets, (list, tuple)) else [nets]
    mw = parent or Gui.getMainWindow()
    done = [n for n in nets if n.Name in RESULTS]
    if not done:
        _wt_message(mw, "RedAire", "Primero calcula la red.", "RedAire_ExportBC3", warning=True)
        return None
    doc = done[0].Document
    if path is None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(mw, "Mediciones BC3", f"{doc.Label}.bc3",
                                                        "BC3 FIEBDC-3 (*.bc3)")
    if not path:
        return None
    from ..core.bc3 import write_bc3
    items = [(RESULTS[n.Name][1], RESULTS[n.Name][0].settings) for n in done]
    equip = bc3_equipment(done)
    from ..core import load_config
    from ..core.tarifa import from_config
    from .objects import CONFIG_PATH
    try:
        tar = from_config(load_config(CONFIG_PATH))
    except (OSError, ValueError, KeyError) as e:      # tarifa mal configurada: BC3 sin precios
        App.Console.PrintWarning(f"RedAire: tarifa no cargada ({e}); BC3 sin precios\n")
        tar = None
    n = write_bc3(items, path, doc.Label, equipment=equip, tarifa=tar)
    if tar is not None:
        App.Console.PrintMessage(f"RedAire: valorado con {tar.nombre} a PVP, descuento "
                                 f"{tar.descuento_pct:g} % (factor {tar.factor:g} en la descomposición)\n")
    App.Console.PrintMessage(f"RedAire: {n} partidas de {len(done)} circuito(s) guardadas en {path}\n")
    skipped = [n.Label for n in nets if n.Name not in RESULTS]
    if skipped:
        _wt_message(mw, "RedAire", "Sin calcular, no van en el BC3: " + ", ".join(skipped), "RedAire_ExportBC3", warning=True)
    if any(not RESULTS[n.Name][1].complete for n in done) or "PENDIENTE" in open(path, encoding="cp1252").read():
        _wt_message(mw, "RedAire",
                                          "BC3 guardado. Ojo: hay partidas con datos PENDIENTES (espesor o "
                                          "modelo de terminal): revísalas antes de valorar.", "RedAire_ExportBC3")
    return path


def _vertex(p):
    """Vértice de Part (para medir distancias a aristas)."""
    import Part
    return Part.Vertex(p)


def show_results(net_obj):
    """Crea (una vez) y muestra el panel de resultados para una red."""
    mw = Gui.getMainWindow()
    dock = mw.findChild(QtWidgets.QDockWidget, DOCK_NAME)
    if dock is None:
        dock = QtWidgets.QDockWidget("RedAire — resultados", mw)
        dock.setObjectName(DOCK_NAME)
        dock.setWidget(ResultsWidget(dock))
        mw.addDockWidget(QtCore.Qt.BottomDockWidgetArea, dock)
    dock.widget().show_for(net_obj)
    dock.show()
    dock.raise_()
