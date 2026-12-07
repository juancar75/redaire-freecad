# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco «RedAire VMC» (doble flujo con recuperación de calor, una vivienda): vivienda y recintos.

Primera funcionalidad del banco (``core/vmc.py``): el técnico crea la vivienda y dibuja sus recintos sobre el plano
de la planta. Todo guiado («Acompaña siempre al técnico»):

- **Plantas**: el asistente de plantas de RedAire (cota, altura libre y plano DXF, DWG, PDF o IFC).
- **Vivienda**: pregunta nombre, planta y dormitorios (los dibujados, o un número fijo que dice el técnico).
- **Recinto**: pregunta de qué vivienda es si hay varias, pide las esquinas sobre el plano (o toma la polilínea
  cerrada seleccionada) y al cerrar pregunta qué recinto es y su nombre. Dice su función (impulsión, extracción
  o paso) y lo que falta de la vivienda.
- **Datos de la vivienda**: tabla de recintos (nombre, tipo, altura) y dormitorios, con los avisos al momento.
- Panel **«RedAire VMC · Pasos»**.

Objetos: la vivienda es un grupo (``RedAireVMCVivienda``) con sus recintos dentro; cada recinto es un
``Part::FeaturePython`` de tipo ``RedAireVMC_Recinto`` (contorno a la cota del suelo de su planta). Los recintos
salen en el DXF de la planta y como IfcSpace en el IFC (como los locales de vivienda de RedAire).
"""
from __future__ import annotations

import FreeCAD as App
import Part

from ..core import garage as gar
from ..core import vmc as M
from . import objects

TYPE = "RedAireVMC_Recinto"
G = "Recinto"
GV = "Vivienda"
CMD_VIV = "RedAireVMC_Vivienda"
CMD_REC = "RedAireVMC_Recinto"
CMD_DAT = "RedAireVMC_Datos"
AUTO_DORM = "Los que dibuje (recomendado)"
INFO_CSS = "QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }"


def _msg(title, text, command="", warning=False):
    """Aviso con su «? Ayuda»."""
    import FreeCADGui as Gui
    from .whatsthis import message
    return message(Gui.getMainWindow(), title, text, command, warning)


def _status(msg: str) -> None:
    import FreeCADGui as Gui
    App.Console.PrintMessage("RedAire VMC: " + msg + "\n")
    try:
        Gui.getMainWindow().statusBar().showMessage("RedAire VMC: " + msg, 20000)
    except Exception:
        pass
    try:
        from . import vmc_pasos
        vmc_pasos.refresh()
    except Exception:
        pass


def _exec(dlg) -> bool:
    return bool(dlg.exec() if hasattr(dlg, "exec") else dlg.exec_())


# ------------------------------------------------------------------ vivienda
def is_vivienda(o) -> bool:
    return bool(getattr(o, "RedAireVMCVivienda", False))


def viviendas(doc):
    """Viviendas del documento, en el orden en que se crearon."""
    return [o for o in (doc.Objects if doc else []) if is_vivienda(o)]


def vivienda_by_name(doc, name: str):
    return next((v for v in viviendas(doc) if v.Label == name), None)


def make_vivienda(doc, name: str, floor=None, dorm: int = -1):
    """Grupo de la vivienda con sus datos (los recintos se meten dentro)."""
    g = doc.addObject("App::DocumentObjectGroup", "ViviendaVMC")
    g.Label = name
    add = g.addProperty
    add("App::PropertyBool", "RedAireVMCVivienda", GV, "Vivienda del banco RedAire VMC")
    g.RedAireVMCVivienda = True
    add("App::PropertyString", "Sistema", GV, "Sistema de ventilación de la vivienda")
    g.Sistema = M.SISTEMA
    add("App::PropertyString", "Planta", GV, "Planta de la vivienda")
    g.Planta = floor.Label if floor is not None else ""
    add("App::PropertyInteger", "Dormitorios", GV,
        "Dormitorios de la vivienda (fila de la tabla 2.1 del HS 3); -1 = los recintos de dormitorio dibujados")
    g.Dormitorios = int(dorm)
    r = "Resumen"
    for p, typ, desc in (("Superficie", "App::PropertyFloat", "Suma de las áreas de los recintos (m²)"),
                         ("NumRecintos", "App::PropertyInteger", "Recintos dibujados"),
                         ("DormitoriosDibujados", "App::PropertyInteger", "Recintos de dormitorio dibujados"),
                         ("Avisos", "App::PropertyStringList", "Lo que falta para poder calcular los caudales")):
        add(typ, p, r, desc)
        try:
            g.setEditorMode(p, 1)
        except Exception:
            pass
    for p in ("Sistema", "Planta"):
        try:
            g.setEditorMode(p, 1)
        except Exception:
            pass
    update_vivienda(g)
    return g


def floor_of(viv):
    """Planta (objeto) de la vivienda, o None."""
    from . import floors as fl
    return next((f for f in fl.floors(viv.Document) if f.Label == viv.Planta), None)


def definicion(viv) -> M.Definicion:
    rs = recintos(viv.Document, viv)
    dorm = int(getattr(viv, "Dormitorios", -1))
    return M.definicion(viv.Label, [M.Recinto(o.Label, kind_of(o), float(o.Area or 0), float(o.AlturaLibre or 0))
                                    for o in rs], None if dorm < 0 else dorm)


def update_vivienda(viv) -> M.Definicion:
    """Resumen y avisos de la vivienda."""
    d = definicion(viv)
    viv.Superficie, viv.NumRecintos, viv.DormitoriosDibujados = d.superficie, len(d.recintos), d.dorm_dibujados
    viv.Avisos = list(d.avisos)
    return d


# ------------------------------------------------------------------ recinto
class Recinto(objects._Proxy):
    """Recinto de la vivienda: contorno cerrado, tipo, función y altura libre."""
    TYPE = TYPE

    def __init__(self, obj):
        super().__init__(obj)
        ensure_props(obj)

    def onDocumentRestored(self, obj):
        ensure_props(obj)

    def execute(self, obj):
        pts = list(obj.Puntos)
        if len(pts) < 3:
            return
        obj.Area = round(gar.polygon_area([(p.x, p.y) for p in pts]) / 1e6, 2)
        h = float(obj.AlturaLibre or 0)
        obj.Volumen = round(obj.Area * h / 1000.0, 2) if h > 0 else 0.0
        obj.Funcion = M.funcion(kind_of(obj))
        w = Part.makePolygon(pts + [pts[0]])
        try:
            obj.Shape = Part.Face(w)
        except Exception:
            obj.Shape = w


def ensure_props(obj) -> None:
    """Propiedades del recinto (también en ficheros de versiones anteriores)."""
    if hasattr(obj, "TipoRecinto"):
        return
    add = obj.addProperty
    add("App::PropertyVectorList", "Puntos", G, "Esquinas del contorno (cerrado), a la cota del suelo")
    add("App::PropertyString", "Vivienda", G, "Vivienda a la que pertenece")
    add("App::PropertyString", "Planta", G, "Planta a la que pertenece")
    add("App::PropertyEnumeration", "TipoRecinto", G, "Tipo de recinto (" + M.SRC_TIPOS + ")")
    obj.TipoRecinto = list(M.KINDS.values())
    obj.TipoRecinto = M.KINDS["estar"]
    add("App::PropertyString", "Funcion", G, "Función en el doble flujo (" + M.SRC_FUNCION + ")")
    add("App::PropertyFloat", "Area", G, "Área del contorno (m²)")
    add("App::PropertyFloat", "AlturaLibre", G, "Altura libre suelo-techo (mm); 0 = PENDIENTE")
    add("App::PropertyFloat", "Volumen", G, "Volumen (m³), informativo")
    for p in ("Funcion", "Area", "Volumen", "Vivienda", "Planta"):
        try:
            obj.setEditorMode(p, 1)
        except Exception:
            pass
    add("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
    obj.RedAirePlantilla = True


def kind_of(obj) -> str:
    return M.LABEL_KIND.get(str(getattr(obj, "TipoRecinto", "") or ""), "estar")


def recintos(doc, viv=None):
    """Recintos del documento (o de la vivienda ``viv``), en orden de dibujo."""
    out = [o for o in (doc.Objects if doc else []) if objects.proxy_type(o) == TYPE]
    return out if viv is None else [o for o in out if o.Vivienda == viv.Label]


COLORS = {"seco": (0.75, 0.9, 0.7), "humedo": (0.6, 0.8, 0.95), "mixto": (0.85, 0.85, 0.6),
          "paso": (0.88, 0.88, 0.88)}


def _paint(obj) -> None:
    try:
        obj.ViewObject.ShapeColor = COLORS.get(M.clase(kind_of(obj)), COLORS["seco"])
        obj.ViewObject.Transparency = 70
        obj.ViewObject.LineColor = (0.2, 0.4, 0.6)
        obj.ViewObject.LineWidth = 3.0
    except Exception:
        pass


def set_kind(obj, kind: str) -> None:
    obj.TipoRecinto = M.KINDS.get(kind, M.KINDS["estar"])
    obj.Proxy.execute(obj)
    _paint(obj)


def make_recinto(points, viv, kind: str = "estar", name: str = "", doc=None):
    """Recinto de la vivienda con sus esquinas [(x, y)] a la cota del suelo de la planta de la vivienda."""
    from . import floors as fl
    doc = doc or viv.Document
    floor = floor_of(viv)
    z = float(floor.Cota) + 5.0 if floor is not None else 0.0
    obj = doc.addObject("Part::FeaturePython", "RecintoVMC")
    Recinto(obj)
    obj.Puntos = [App.Vector(x, y, z) for x, y in points]
    obj.Vivienda = viv.Label
    obj.Planta = viv.Planta
    obj.AlturaLibre = fl.altura_libre(floor) if floor is not None else 0.0
    obj.Label = name or M.recinto_label(kind, viv.Label, [o.Label for o in recintos(doc)])
    set_kind(obj, kind)
    try:
        viv.addObject(obj)
    except Exception:
        pass
    update_vivienda(viv)
    doc.recompute()
    return obj


# ------------------------------------------------------------------ cuadros
def _info(text):
    from .qt import QtWidgets
    lb = QtWidgets.QLabel(text)
    lb.setWordWrap(True)
    lb.setStyleSheet(INFO_CSS)
    return lb


def _buttons(dlg, lay, command):
    from .qt import QtWidgets
    from .whatsthis import add_help
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    add_help(bb, command)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    return bb


def ask_new_vivienda(doc, parent=None):
    """Cuadro «Nueva vivienda»: nombre, planta y dormitorios. Devuelve (nombre, planta, dorm) o None."""
    from . import floors as fl
    from .qt import QtWidgets
    fls = fl.floors(doc)
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("RedAire VMC · Nueva vivienda")
    lay = QtWidgets.QVBoxLayout(dlg)
    lay.addWidget(_info("Sistema: <b>doble flujo con recuperación de calor</b>, una vivienda (individual).<br>"
                        "Los dormitorios fijan la fila de la tabla 2.1 del CTE DB-HS 3, que dará los caudales en el "
                        "paso siguiente. Si no sabes cuántos son, deja «Los que dibuje»: se cuentan los recintos de "
                        "dormitorio."))
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)
    name = QtWidgets.QLineEdit(M.next_name([v.Label for v in viviendas(doc)]))
    form.addRow("Nombre", name)
    planta = QtWidgets.QComboBox()
    planta.addItems([f"{f.Label} (cota {float(f.Cota):.0f} mm)" for f in fls])
    act = next((i for i, f in enumerate(fls) if f.Label == fl._active_label()), 0)
    planta.setCurrentIndex(act)
    form.addRow("Planta", planta)
    modo = QtWidgets.QComboBox()
    modo.addItems([AUTO_DORM, "Un número fijo"])
    form.addRow("Dormitorios", modo)
    n = QtWidgets.QSpinBox()
    n.setRange(0, 9)
    n.setValue(3)
    n.setEnabled(False)
    form.addRow("Número de dormitorios", n)
    modo.currentIndexChanged.connect(lambda i: n.setEnabled(i == 1))
    _buttons(dlg, lay, CMD_VIV)
    if not _exec(dlg):
        return None
    nm = name.text().strip() or M.next_name([v.Label for v in viviendas(doc)])
    return nm, (fls[planta.currentIndex()] if fls else None), (n.value() if modo.currentIndex() == 1 else -1)


def new_vivienda(doc=None):
    """Botón «Nueva vivienda»: crea la vivienda (con la planta antes, si no hay ninguna)."""
    from . import floors as fl
    doc = doc or App.ActiveDocument or App.newDocument("Vivienda")
    if not fl.floors(doc):
        _msg("RedAire VMC · Vivienda",
             "Primero la planta de la vivienda: su cota, su altura libre y su plano. Te abro el asistente de "
             "plantas; al terminar, vuelve a pulsar «Nueva vivienda».", CMD_VIV)
        start_plantas(doc)
        return None
    import FreeCADGui as Gui
    ans = ask_new_vivienda(doc, Gui.getMainWindow())
    if ans is None:
        return None
    name, floor, dorm = ans
    if vivienda_by_name(doc, name) is not None:
        _msg("RedAire VMC · Vivienda", f"Ya hay una vivienda «{name}». Elige otro nombre.", CMD_VIV, warning=True)
        return None
    objects.begin(doc, "Vivienda")
    viv = make_vivienda(doc, name, floor, dorm)
    objects.end(doc)
    if floor is not None:
        fl.activate(floor)
    h = fl.altura_libre(floor) if floor is not None else 0.0
    extra = "" if h > 0 else (" Ojo: la planta no tiene altura libre: los recintos saldrán con altura PENDIENTE "
                              "(ponla en el panel de plantas).")
    dtxt = "los que dibujes" if dorm < 0 else str(dorm)
    _status(f"vivienda {name} en {viv.Planta}, dormitorios: {dtxt}.{extra} Siguiente: «Recinto de la vivienda», "
            "uno por cada dormitorio, salón, cocina, baño, pasillo…")
    return viv


def start_plantas(doc=None):
    """Botón «Plantas»: el panel de plantas de RedAire con su asistente si aún no hay ninguna."""
    from . import floors as fl
    doc = doc or App.ActiveDocument or App.newDocument("Vivienda")
    panel = fl.start(doc)
    if not fl.floors(doc):
        panel.wizard()
    return panel


def ask_vivienda(doc, parent=None):
    """Cuadro: ¿de qué vivienda es el recinto? (solo si hay varias). None = cancelar."""
    from .qt import QtWidgets
    vs = viviendas(doc)
    if len(vs) == 1:
        return vs[0]
    items = [f"{v.Label} ({v.Planta})" for v in vs]
    txt, ok = QtWidgets.QInputDialog.getItem(parent, "RedAire VMC · ¿De qué vivienda es el recinto?",
                                             "Vivienda", items, len(items) - 1, False)
    return vs[items.index(txt)] if ok and txt in items else None


def ask_recinto(doc, viv, area: float = 0.0, parent=None):
    """Cuadro al cerrar el contorno: tipo y nombre del recinto, con su función. (tipo, nombre) o None."""
    from .qt import QtWidgets
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("RedAire VMC · ¿Qué recinto es?")
    lay = QtWidgets.QVBoxLayout(dlg)
    sup = f"{area:.1f}".replace(".", ",")
    lay.addWidget(_info(f"Vivienda {viv.Label} · recinto de {sup} m².<br>Secos (dormitorios, salón): "
                        "<b>impulsión</b>. Húmedos (cocina, baño, aseo, lavadero): <b>extracción</b>. Cocina-comedor: "
                        "las dos. Pasillo y distribuidor: <b>paso</b>, sin boca."))
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)
    tipo = QtWidgets.QComboBox()
    keys = list(M.KINDS)
    tipo.addItems([M.KINDS[k] for k in keys])
    form.addRow("Tipo", tipo)
    fun = QtWidgets.QLabel()
    form.addRow("Función", fun)
    name = QtWidgets.QLineEdit()
    form.addRow("Nombre", name)
    taken = [o.Label for o in recintos(doc)]
    touched = [False]

    def upd(*_):
        k = keys[tipo.currentIndex()]
        fun.setText(M.funcion(k))
        if not touched[0]:
            name.blockSignals(True)
            name.setText(M.recinto_label(k, viv.Label, taken))
            name.blockSignals(False)
    tipo.currentIndexChanged.connect(upd)
    name.textEdited.connect(lambda *_: touched.__setitem__(0, True))
    tipo.setCurrentIndex(keys.index("dormitorio_principal") if not any(
        kind_of(o) == "dormitorio_principal" for o in recintos(doc, viv)) else keys.index("dormitorio"))
    upd()
    _buttons(dlg, lay, CMD_REC)
    if not _exec(dlg):
        return None
    k = keys[tipo.currentIndex()]
    return k, (name.text().strip() or M.recinto_label(k, viv.Label, taken))


def finish_recinto(doc, viv, pts, kind=None, name=None):
    """Pregunta tipo y nombre (con interfaz), crea el recinto y dice el siguiente paso."""
    import FreeCADGui as Gui
    if kind is None:
        ans = ask_recinto(doc, viv, gar.polygon_area(pts) / 1e6, Gui.getMainWindow())
        if ans is None:
            return None
        kind, name = ans
    objects.begin(doc, "Recinto")
    obj = make_recinto(pts, viv, kind, name or "", doc)
    objects.end(doc)
    _status(after_draw(obj, viv))
    return obj


def after_draw(obj, viv) -> str:
    """Mensaje tras dibujar un recinto: su función, la vivienda y lo que falta."""
    d = update_vivienda(viv)
    alt = (f", altura {float(obj.AlturaLibre):.0f} mm" if obj.AlturaLibre > 0 else ", altura libre PENDIENTE")
    sup = f"{obj.Area:.1f}".replace(".", ",")
    msg = f"{obj.Label}: {sup} m²{alt}, {obj.Funcion.lower()}. {M.resumen(d)}."
    if d.avisos:
        msg += " Falta: " + d.avisos[0] + "."
    return msg + " Siguiente: otro recinto o, con todos dibujados, «Datos de la vivienda»."


def _tool_class():
    from . import zone_tool

    class RecintoTool(zone_tool.ZoneTool):
        """Contorno del recinto por clics; al cerrar, qué recinto es."""
        TITLE = "RedAire VMC · recinto"
        HELP = CMD_REC
        FINISH = "✔ Cerrar el recinto"
        viv = None

        def hint(self):
            from .route_tool import show_step
            area = gar.polygon_area(self.pts) / 1e6 if len(self.pts) >= 3 else 0.0
            show_step(self.panel.step, M.recinto_hint(len(self.pts), self.viv.Label if self.viv else "?", area))

        def finish(self):
            from .route_tool import show_step
            if len(self.pts) < 3:
                show_step(self.panel.step, "Faltan esquinas: pincha al menos 3 (o Esc para salir).")
                return None
            self._stop()
            self.result = finish_recinto(self.doc, self.viv, self.pts)
            return self.result
    return RecintoTool


def start_recinto(doc=None, view=None):
    """Botón «Recinto de la vivienda»: pregunta la vivienda (si hay varias) y dibuja su contorno (o toma la
    polilínea elegida)."""
    import FreeCADGui as Gui
    from . import floors as fl
    from . import zone_tool
    doc = doc or App.ActiveDocument
    if doc is None or not viviendas(doc):
        _msg("RedAire VMC · Recinto", "Antes crea la vivienda (botón «Nueva vivienda»): nombre, planta y "
             "dormitorios.", CMD_REC, warning=True)
        return None
    viv = ask_vivienda(doc, Gui.getMainWindow())
    if viv is None:
        return None
    floor = floor_of(viv)
    if floor is None:
        _msg("RedAire VMC · Recinto", f"La planta «{viv.Planta}» de la vivienda {viv.Label} ya no existe. Crea la "
             "planta (botón «Plantas») y vuelve a crear la vivienda.", CMD_REC, warning=True)
        return None
    fl.activate(floor)
    pts = zone_tool.selected_closed_wire(M.MIN_RECINTO_M2 * 1e6)
    if pts:
        return finish_recinto(doc, viv, pts)
    try:
        Gui.Selection.clearSelection()
    except Exception:
        pass
    cls = _tool_class()
    cls.viv = viv
    return cls(doc, floor, view)


# ------------------------------------------------------------------ datos de la vivienda
def apply_data(doc, viv, dorm: int, rows) -> None:
    """Aplica el cuadro: dormitorios de la vivienda y, por recinto, (objeto, nombre, tipo, altura mm)."""
    viv.Dormitorios = int(dorm)
    for o, name, kind, h in rows:
        if name and name != o.Label:
            o.Label = name
        if kind != kind_of(o):
            set_kind(o, kind)
        o.AlturaLibre = max(0.0, float(h))
        o.Proxy.execute(o)
    update_vivienda(viv)
    doc.recompute()


def data_dialog(doc=None):
    """Botón «Datos de la vivienda»: dormitorios y tabla de recintos, con avisos al momento."""
    import FreeCADGui as Gui
    from .qt import QtWidgets
    doc = doc or App.ActiveDocument
    vs = viviendas(doc)
    if not vs:
        _msg("RedAire VMC · Datos de la vivienda", "Aún no hay ninguna vivienda: pulsa «Nueva vivienda».", CMD_DAT,
             warning=True)
        return None
    viv = ask_vivienda(doc, Gui.getMainWindow())
    if viv is None:
        return None
    rs = recintos(doc, viv)
    keys = list(M.KINDS)
    dlg = QtWidgets.QDialog(Gui.getMainWindow())
    dlg.setWindowTitle(f"RedAire VMC · Datos de la vivienda {viv.Label}")
    dlg.resize(760, 420)
    lay = QtWidgets.QVBoxLayout(dlg)
    lay.addWidget(_info(f"<b>{viv.Label}</b> · planta {viv.Planta} · {M.SISTEMA}. Cambia nombre, tipo o altura "
                        "libre de cada recinto; la función y los avisos se ven al momento."))
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)
    modo = QtWidgets.QComboBox()
    modo.addItems([AUTO_DORM, "Un número fijo"])
    n = QtWidgets.QSpinBox()
    n.setRange(0, 9)
    d0 = int(viv.Dormitorios)
    modo.setCurrentIndex(0 if d0 < 0 else 1)
    n.setValue(max(d0, 0) if d0 >= 0 else int(viv.DormitoriosDibujados or 0))
    n.setEnabled(d0 >= 0)
    form.addRow("Dormitorios", modo)
    form.addRow("Número de dormitorios", n)
    tab = QtWidgets.QTableWidget(len(rs), 5)
    tab.setHorizontalHeaderLabels(["Nombre", "Tipo", "Función", "Área (m²)", "Altura libre (mm)"])
    combos, heights = [], []
    for i, o in enumerate(rs):
        tab.setItem(i, 0, QtWidgets.QTableWidgetItem(o.Label))
        cb = QtWidgets.QComboBox()
        cb.addItems([M.KINDS[k] for k in keys])
        cb.setCurrentIndex(keys.index(kind_of(o)))
        tab.setCellWidget(i, 1, cb)
        combos.append(cb)
        it = QtWidgets.QTableWidgetItem(o.Funcion)
        tab.setItem(i, 2, it)
        tab.setItem(i, 3, QtWidgets.QTableWidgetItem(f"{float(o.Area):.2f}"))
        hs = QtWidgets.QSpinBox()
        hs.setRange(0, 20000)
        hs.setSingleStep(50)
        hs.setValue(int(round(float(o.AlturaLibre or 0))))
        hs.setSpecialValueText("PENDIENTE")
        tab.setCellWidget(i, 4, hs)
        heights.append(hs)
    tab.resizeColumnsToContents()
    lay.addWidget(tab)
    avisos = QtWidgets.QLabel()
    avisos.setWordWrap(True)
    lay.addWidget(avisos)

    def read_rows():
        out = []
        for i, o in enumerate(rs):
            it = tab.item(i, 0)
            out.append((o, (it.text().strip() if it else o.Label) or o.Label, keys[combos[i].currentIndex()],
                        float(heights[i].value())))
        return out

    def dorm():
        return n.value() if modo.currentIndex() == 1 else -1

    def refresh(*_):
        n.setEnabled(modo.currentIndex() == 1)
        rows = read_rows()
        for i, (_o, _nm, k, _h) in enumerate(rows):
            it = tab.item(i, 2)
            if it is not None:
                it.setText(M.funcion(k))
        d = M.definicion(viv.Label, [M.Recinto(nm, k, float(o.Area or 0), h) for o, nm, k, h in rows],
                         None if dorm() < 0 else dorm())
        if d.avisos:
            avisos.setStyleSheet("QLabel { color: #a05000; }")
            avisos.setText("<b>Falta:</b><br>• " + "<br>• ".join(d.avisos))
        else:
            avisos.setStyleSheet("QLabel { color: #2e7d32; }")
            avisos.setText("✓ " + M.resumen(d) + ". Lista para calcular los caudales (siguiente funcionalidad).")
    modo.currentIndexChanged.connect(refresh)
    n.valueChanged.connect(refresh)
    tab.itemChanged.connect(refresh)
    for w in combos:
        w.currentIndexChanged.connect(refresh)
    for w in heights:
        w.valueChanged.connect(refresh)
    refresh()
    _buttons(dlg, lay, CMD_DAT)
    if not _exec(dlg):
        return None
    objects.begin(doc, "Datos de la vivienda")
    apply_data(doc, viv, dorm(), read_rows())
    objects.end(doc)
    d = definicion(viv)
    _status(M.resumen(d) + (". Falta: " + d.avisos[0] if d.avisos else ". Sin avisos: vivienda definida") + ".")
    return d
