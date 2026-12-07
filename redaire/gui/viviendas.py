# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente «Ventilación de viviendas» (VMC individual, CTE DB-HS 3): locales de cada vivienda dibujados sobre
las plantas y su DXF, con los caudales de la tabla 2.1, el equilibrio de la vivienda, las aberturas (tabla 4.1)
con su modelo Siber o S&P, el reparto en las bocas de extracción y la comprobación HS 3 (core/viviendas.py).

- **Local de vivienda**: pregunta la vivienda (y sus dormitorios si es nueva), contorno por clics o de una
  polilínea cerrada del DXF y, al cerrar, el tipo de local.
- **Datos de las viviendas**: dormitorios, marca de bocas, serie de aireadores y dónde va el conducto de extracción
  (4.2.2), con los caudales y aberturas de cada local al momento.
- **Repartir caudal de las viviendas**: el caudal de la boca elegida en cada boca de extracción de los húmedos.
- **Comprobar HS 3**: informe HTML por vivienda (CUMPLE / NO CUMPLE / PENDIENTE con su fuente).
"""
from __future__ import annotations

import html
import os

import FreeCAD as App
import Part

from ..core import garage as gar
from ..core import viviendas as V
from ..core.clash import point_in_poly
from . import objects

TYPE = "RedAire_DwellingRoom"
G = "Local de vivienda"
GV = "Vivienda"
CMD = "RedAire_DwRoom"
KIND_LABELS = {k: v[0] for k, v in V.KINDS.items()}
LABEL_KIND = {v: k for k, v in KIND_LABELS.items()}
BOCAS = V.families("boca_extraccion")
#: series de aireadores Siber: (texto, familia, prefijo de referencia)
AIREADORES = [("Siber EA M (estándar)", "Siber EA", "EA M"), ("Siber EA ISO (acústico 30 dB)", "Siber EA", "EA ISO "),
              ("Siber EA ISO C (acústico 35 dB)", "Siber EA", "EA ISO C")]
AIR_LABELS = [a[0] for a in AIREADORES]
WALL_MM = 400.0


def _wt_message(parent, title, text, command="", warning=False):
    from .whatsthis import message
    return message(parent, title, text, command or CMD, warning)


class DwellingRoom(objects._Proxy):
    """Local de una vivienda: contorno, vivienda y tipo. Los caudales los pone ``recompute_dwelling`` (dependen
    de toda la vivienda)."""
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
        w = Part.makePolygon(pts + [pts[0]])
        try:
            obj.Shape = Part.Face(w)
        except Exception:
            obj.Shape = w


PLACE_LABELS = list(V.DUCT_PLACE_LABELS.values())
LABEL_PLACE = {v: k for k, v in V.DUCT_PLACE_LABELS.items()}


def _duct_place_prop(obj) -> None:
    if hasattr(obj, "SituacionConducto"):
        return
    obj.addProperty("App::PropertyEnumeration", "SituacionConducto", GV,
                    "Dónde va el conducto de extracción (HS 3 4.2.2): junto a un local habitable S ≥ 2,5·q cm², en "
                    "cubierta S ≥ 1,5·q; en patinillo que cumple el DB-HR o cuarto de instalaciones no fija mínimo")
    obj.SituacionConducto = PLACE_LABELS
    obj.SituacionConducto = PLACE_LABELS[0]


def place_of(obj) -> str:
    return LABEL_PLACE.get(str(getattr(obj, "SituacionConducto", "") or ""), "habitable")


AUTO = "Autorregulable (tabla 2.1)"
SISTEMAS = [AUTO] + V.higro_systems()
ZONA_LABELS = ["sin elegir"] + V.ZONAS


def _system_props(obj) -> None:
    """Sistema (autorregulable o higrorregulable de un fabricante con DIT) y zona climática de la vivienda."""
    if hasattr(obj, "Sistema"):
        return
    obj.addProperty("App::PropertyEnumeration", "Sistema", GV,
                    "Autorregulable con caudales de la tabla 2.1, o higrorregulable de un fabricante con su DIT "
                    "(bocas y entradas según su tabla de configuraciones)")
    obj.Sistema = SISTEMAS
    obj.Sistema = AUTO
    obj.addProperty("App::PropertyEnumeration", "ZonaClimatica", GV,
                    "Zona climática de invierno (CTE DB-HE): la piden los DIT de la higrorregulable")
    obj.ZonaClimatica = ZONA_LABELS


GO = "Condiciones de obra (HS 3)"


def _works_props(obj) -> None:
    """Datos de obra de la guía de comprobación (3.1.1 y 4.4); -1 = sin indicar (PENDIENTE, no se supone)."""
    if hasattr(obj, "AlturaAireador"):
        return
    add = obj.addProperty
    add("App::PropertyFloat", "AlturaAireador", GO,
        "Altura del aireador sobre el suelo (mm); debe ser mayor que 1800 (HS 3 3.1.1-1 e). -1 = sin indicar")
    obj.AlturaAireador = -1.0
    add("App::PropertyFloat", "SuperficiePracticable", GO,
        "Superficie practicable de ventanas y puertas exteriores del local (m²): ≥ 1/20 de la útil (4.4); "
        "obligatoria en cocinas, comedores, dormitorios y salas (3.1.1-2). -1 = sin indicar")
    obj.SuperficiePracticable = -1.0
    add("App::PropertyEnumeration", "Compartimentado", GO,
        "Húmedo compartimentado: la boca va en el compartimento del inodoro o de la zona de cocción (3.1.1-1 f)")
    obj.Compartimentado = V.COMPART
    obj.Compartimentado = V.COMPART[0]
    add("App::PropertyEnumeration", "ConductoCampana", GV,
        "Conducto de la campana de la cocina: propio, o compartido con otras cocinas con válvula automática o "
        "antirrevoco en cada extractor (3.1.1-3)")
    obj.ConductoCampana = V.KITCHEN_DUCT
    obj.ConductoCampana = V.KITCHEN_DUCT[0]


def works_of(obj) -> dict:
    """Datos de obra del local: altura del aireador (mm), practicable (m²) y compartimentado."""
    return dict(h=float(getattr(obj, "AlturaAireador", -1.0)), win=float(getattr(obj, "SuperficiePracticable", -1.0)),
                comp=str(getattr(obj, "Compartimentado", V.COMPART[0]) or V.COMPART[0]))


def set_works(obj, h=None, win=None, comp=None) -> None:
    _works_props(obj)
    if h is not None:
        obj.AlturaAireador = float(h)
    if win is not None:
        obj.SuperficiePracticable = float(win)
    if comp is not None:
        obj.Compartimentado = comp


def ensure_props(obj) -> None:
    """Propiedades del local de vivienda (también en ficheros de versiones anteriores)."""
    if hasattr(obj, "TipoLocal"):
        _duct_place_prop(obj)
        _system_props(obj)
        _works_props(obj)
        return
    add = obj.addProperty
    add("App::PropertyVectorList", "Puntos", G, "Esquinas del contorno (cerrado)")
    add("App::PropertyString", "Planta", G, "Planta a la que pertenece")
    add("App::PropertyFloat", "Area", G, "Área del contorno (m²)")
    add("App::PropertyEnumeration", "TipoLocal", G, "Tipo de local (CTE DB-HS 3, tabla 2.1): seco, húmedo o paso")
    obj.TipoLocal = list(KIND_LABELS.values())
    obj.TipoLocal = KIND_LABELS["estar"]
    add("App::PropertyString", "Vivienda", GV, "Vivienda a la que pertenece (A, 1.º B…)")
    add("App::PropertyInteger", "Dormitorios", GV,
        "Dormitorios de la vivienda (fila de la tabla 2.1); -1 = los locales de dormitorio marcados")
    obj.Dormitorios = -1
    add("App::PropertyEnumeration", "MarcaBocas", GV, "Bocas de extracción autorregulables de la vivienda")
    obj.MarcaBocas = BOCAS
    add("App::PropertyEnumeration", "SerieAireadores", GV, "Aireadores autorregulables de la vivienda (a 20 Pa)")
    obj.SerieAireadores = AIR_LABELS
    _duct_place_prop(obj)
    _system_props(obj)
    _works_props(obj)
    r = "Resultado"
    for p, desc in (("CaudalAdmision", "Admisión de proyecto (l/s)"), ("CaudalExtraccion", "Extracción de proyecto (l/s)"),
                    ("AreaAdmision", "Área efectiva de admisión exigida (cm², 4·q)"),
                    ("AreaExtraccion", "Área efectiva de extracción exigida (cm², 4·q)"),
                    ("AreaPaso", "Área de la abertura de paso de la puerta (cm², máx(70, 8·q))")):
        add("App::PropertyFloat", p, r, desc)
        obj.setEditorMode(p, 1)
    add("App::PropertyString", "Abertura", r, "Modelo de boca o aireador elegido")
    add("App::PropertyString", "Criterio", r, "Cómo sale el caudal")
    for p in ("Area", "Abertura", "Criterio"):
        obj.setEditorMode(p, 1)
    add("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
    obj.RedAirePlantilla = True


def kind_of(obj) -> str:
    return LABEL_KIND.get(str(getattr(obj, "TipoLocal", "") or ""), "estar")


def rooms(doc, dwelling: str = None):
    out = [o for o in (doc.Objects if doc else []) if objects.proxy_type(o) == TYPE]
    return out if dwelling is None else [o for o in out if o.Vivienda == dwelling]


def dwellings(doc):
    """Nombres de las viviendas, en el orden en que se dibujaron."""
    out = []
    for o in rooms(doc):
        if o.Vivienda not in out:
            out.append(o.Vivienda)
    return out


def poly(obj):
    return [(p.x, p.y) for p in obj.Puntos]


def settings(doc, dwelling: str) -> dict:
    """Datos de la vivienda (los lleva cada uno de sus locales; manda el primero)."""
    rs = rooms(doc, dwelling)
    o = rs[0] if rs else None
    return dict(dorm=int(getattr(o, "Dormitorios", -1)) if o else -1,
                bocas=str(getattr(o, "MarcaBocas", BOCAS[0])) if o else BOCAS[0],
                aireadores=str(getattr(o, "SerieAireadores", AIR_LABELS[0])) if o else AIR_LABELS[0],
                place=place_of(o) if o else "habitable",
                sistema=str(getattr(o, "Sistema", AUTO)) if o else AUTO,
                zona=str(getattr(o, "ZonaClimatica", "sin elegir")) if o else "sin elegir",
                campana=str(getattr(o, "ConductoCampana", V.KITCHEN_DUCT[0])) if o else V.KITCHEN_DUCT[0])


def set_settings(doc, dwelling: str, dorm=None, bocas=None, aireadores=None, place=None, sistema=None,
                 zona=None, campana=None) -> None:
    for o in rooms(doc, dwelling):
        if campana is not None:
            _works_props(o)
            o.ConductoCampana = campana
        if sistema is not None:
            o.Sistema = sistema
        if zona is not None:
            o.ZonaClimatica = zona
        if dorm is not None:
            o.Dormitorios = int(dorm)
        if bocas is not None:
            o.MarcaBocas = bocas
        if aireadores is not None:
            o.SerieAireadores = aireadores
        if place is not None:
            o.SituacionConducto = V.DUCT_PLACE_LABELS[place]


def compute(doc, dwelling: str, kinds: dict = None, st: dict = None):
    """core.viviendas.Dwelling de la vivienda (``kinds``/``st``: valores del cuadro aún sin aplicar)."""
    rs = rooms(doc, dwelling)
    st = st or settings(doc, dwelling)
    locs = [V.Local(o.Label, (kinds or {}).get(o.Name, kind_of(o)), float(o.Area or 0)) for o in rs]
    return V.dwelling(dwelling, locs, None if st["dorm"] < 0 else st["dorm"])


def _air(st):
    return next(((f, p) for t, f, p in AIREADORES if t == st["aireadores"]), (AIREADORES[0][1], AIREADORES[0][2]))


def is_higro(st) -> bool:
    return st.get("sistema", AUTO) != AUTO


def _zona(st) -> str:
    z = st.get("zona", "sin elegir")
    return "" if z == "sin elegir" else z


def picks(d: V.Dwelling, st: dict):
    """Autorregulable: core.viviendas.select_dwelling → (sel, Σ adm, Σ ext, avisos), sel = {local: (boca, aireador)}.
    Higrorregulable: core.viviendas.select_higro → sel = {local: (boca, entrada)}, Σ con el caudal máximo."""
    if is_higro(st):
        hs, ext, warns = V.select_higro(d, st["sistema"], _zona(st))
        if not _zona(st):
            warns = ["Elige la zona climática de la vivienda (la pide el DIT): PENDIENTE"] + warns[1:]
        sel = {lr.name: ((hs.get(lr.name) if hs.get(lr.name) and hs[lr.name].kind == "boca" else None),
                         (hs.get(lr.name) if hs.get(lr.name) and hs[lr.name].kind == "entrada" else None))
               for lr in d.locales}
        adm = sum(p.q_max for p in hs.values() if p.kind == "entrada")
        return sel, adm, ext, warns
    fam, pre = _air(st)
    return V.select_dwelling(d, st["bocas"], fam, pre)


def _q(p) -> float:
    """Caudal de diseño del módulo (m³/h): el máximo en la higrorregulable."""
    return float(getattr(p, "q_max", None) or getattr(p, "q_m3h", 0.0) or 0.0)


def choose(d: V.Dwelling, st: dict):
    """{nombre del local: (texto del modelo, caudal de diseño del módulo l/s)} de la vivienda."""
    sel, _a, _e, _w = picks(d, st)
    out = {}
    higro = is_higro(st)
    for lr in d.locales:
        boca, air = sel.get(lr.name, (None, None))
        parts = []
        if lr.q_ext:
            parts.append(boca.text if boca and boca.ref else
                         ("PENDIENTE (DIT)" if higro else f"NO HAY boca de {lr.q_ext * 3.6:.0f} m³/h"))
        if lr.q_adm:
            parts.append(air.text if air and air.ref else
                         ("PENDIENTE (DIT)" if higro else f"NO HAY aireador de {lr.q_adm * 3.6:.0f} m³/h"))
        q = (_q(boca) if lr.q_ext and boca else (_q(air) if air else 0.0)) / 3.6
        out[lr.name] = (" + ".join(parts), q)
    return out


def module_totals(d: V.Dwelling, st: dict):
    """(m³/h de los aireadores elegidos, m³/h de las bocas elegidas) de la vivienda (máximos en higro)."""
    _s, adm, ext, _w = picks(d, st)
    return adm, ext


def recompute_dwelling(doc, dwelling: str) -> V.Dwelling:
    """Caudales, aberturas y modelos de todos los locales de la vivienda."""
    d = compute(doc, dwelling)
    st = settings(doc, dwelling)
    sel = choose(d, st)
    for o, lr in zip(rooms(doc, dwelling), d.locales):
        o.CaudalAdmision, o.CaudalExtraccion = lr.q_adm, lr.q_ext
        o.AreaAdmision, o.AreaExtraccion, o.AreaPaso = lr.adm_cm2, lr.ext_cm2, lr.paso_cm2
        o.Abertura = sel[lr.name][0]
        crit = (f"tabla 2.1 ({d.n_dorm} dorm.): {lr.q_table:g} l/s" if lr.q_table else
                "paso: sin caudal propio" if lr.kind == "paso" else "")
        o.Criterio = "; ".join([crit] + lr.notes)[:200]
    return d


def auto_label(doc, obj) -> None:
    """Nombre «Cocina A», «Dormitorio A (2)»… mientras el técnico no lo cambie a mano."""
    if not hasattr(obj, "EtiquetaPropuesta"):
        obj.addProperty("App::PropertyString", "EtiquetaPropuesta", GV, "Último nombre propuesto por RedAire")
        try:
            obj.setEditorMode("EtiquetaPropuesta", 2)
        except Exception:
            pass
    old = str(obj.EtiquetaPropuesta or "")
    if old and obj.Label != old:
        return
    short = KIND_LABELS.get(kind_of(obj), "Local").split(" /")[0].split(" (")[0]
    base = f"{short} {obj.Vivienda}".strip()
    taken = {o.Label for o in rooms(doc) if o is not obj}
    name, k = base, 2
    while name in taken:
        name, k = f"{base} ({k})", k + 1
    obj.Label = name
    obj.EtiquetaPropuesta = name


def make_room(points, floor=None, doc=None, dwelling: str = "A", kind: str = "estar", dorm: int = -1):
    """Local de vivienda con sus esquinas [(x, y)] a la cota del suelo de ``floor``."""
    doc = doc or App.ActiveDocument
    z = float(floor.Cota) + 5.0 if floor is not None else 0.0
    st = settings(doc, dwelling) if rooms(doc, dwelling) else None
    obj = doc.addObject("Part::FeaturePython", "LocalVivienda")
    DwellingRoom(obj)
    obj.Puntos = [App.Vector(x, y, z) for x, y in points]
    obj.Planta = floor.Label if floor is not None else ""
    obj.Vivienda = dwelling
    obj.TipoLocal = KIND_LABELS.get(kind, KIND_LABELS["estar"])
    if st:                                          # la vivienda ya existe: sus datos
        obj.Dormitorios, obj.MarcaBocas, obj.SerieAireadores = st["dorm"], st["bocas"], st["aireadores"]
        obj.SituacionConducto = V.DUCT_PLACE_LABELS[st["place"]]
        obj.Sistema, obj.ZonaClimatica = st["sistema"], st["zona"]
    else:
        obj.Dormitorios = dorm
    auto_label(doc, obj)
    try:
        obj.ViewObject.ShapeColor = (0.75, 0.9, 0.7) if V.is_dry(kind) else (0.6, 0.8, 0.95)
        obj.ViewObject.Transparency = 70
        obj.ViewObject.LineColor = (0.2, 0.5, 0.25)
        obj.ViewObject.LineWidth = 3.0
    except Exception:
        pass
    obj.Proxy.execute(obj)
    recompute_dwelling(doc, dwelling)
    doc.recompute()
    return obj


# ------------------------------------------------------------------ dibujo guiado
def room_hint(n_points: int, dwelling: str, area_m2: float = 0.0) -> str:
    """Frase del recuadro amarillo mientras se dibuja el local."""
    if n_points == 0:
        return (f"Vivienda {dwelling} · 1 · Pincha las esquinas del local sobre el DXF (dormitorio, salón, cocina, "
                "baño…). O cancela, selecciona su polilínea cerrada y vuelve a pulsar «Local de vivienda».")
    if n_points < 3:
        return f"Vivienda {dwelling} · 2 · Sigue por el contorno: {n_points} esquina(s). Hacen falta al menos 3."
    return (f"Vivienda {dwelling} · 3 · {n_points} esquinas, {area_m2:.1f} m². Pincha la primera esquina o Enter "
            "para cerrar: luego eliges el tipo de local.")


def ask_dwelling(doc, parent=None):
    """Cuadro: ¿de qué vivienda es el local? (una existente o una nueva con sus dormitorios). None = cancelar."""
    from .qt import QtWidgets
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("RedAire · ¿De qué vivienda es el local?")
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel("Cada vivienda se calcula entera (CTE DB-HS 3, tabla 2.1): el caudal de cada local depende "
                            "de cuántos dormitorios tiene. Elige la vivienda o crea una nueva.")
    info.setWordWrap(True)
    info.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    lay.addWidget(info)
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)
    cb = QtWidgets.QComboBox()
    have = dwellings(doc)
    cb.addItems(have + ["Nueva vivienda…"])
    form.addRow("Vivienda", cb)
    name = QtWidgets.QLineEdit(_next_name(have))
    form.addRow("Nombre de la nueva", name)
    dorm = QtWidgets.QSpinBox()
    dorm.setRange(0, 9)
    dorm.setValue(3)
    form.addRow("Dormitorios de la nueva", dorm)

    def upd(*_):
        new = cb.currentIndex() == len(have)
        name.setEnabled(new)
        dorm.setEnabled(new)
    cb.currentIndexChanged.connect(upd)
    if have:
        cb.setCurrentIndex(len(have) - 1)
    upd()
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, CMD)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    if not (dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()):
        return None
    if cb.currentIndex() < len(have):
        return have[cb.currentIndex()], None
    return (name.text().strip() or _next_name(have)), dorm.value()


def _next_name(have) -> str:
    for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if c not in have:
            return c
    return f"V{len(have) + 1}"


def ask_kind(parent=None, area: float = 0.0):
    """Cuadro: tipo del local recién cerrado. None = cancelar."""
    from .qt import QtWidgets
    items = list(KIND_LABELS.values())
    txt, ok = QtWidgets.QInputDialog.getItem(
        parent, "RedAire · Tipo de local",
        f"¿Qué local es? ({area:.1f} m²)\nSecos: admisión con aireador. Húmedos: boca de extracción. "
        "Cocina-comedor: las dos.", items, 2, False)
    return LABEL_KIND.get(txt) if ok else None


def _tool_class():
    from . import zone_tool

    class DwRoomTool(zone_tool.ZoneTool):
        """Contorno del local de vivienda por clics; al cerrar, su tipo."""
        TITLE = "RedAire · local de vivienda"
        MIN_MM2 = zone_tool.MIN_ROOM_MM2
        HELP = CMD
        FINISH = "✔ Cerrar el local"
        dwelling, dorm = "A", -1

        def hint(self):
            from .route_tool import show_step
            area = gar.polygon_area(self.pts) / 1e6 if len(self.pts) >= 3 else 0.0
            show_step(self.panel.step, room_hint(len(self.pts), self.dwelling, area))

        def finish(self):
            from .route_tool import show_step
            if len(self.pts) < 3:
                show_step(self.panel.step, "Faltan esquinas: pincha al menos 3 (o Esc para salir).")
                return None
            self._stop()
            self.result = finish_room(self.doc, self.pts, self.floor, self.dwelling, self.dorm)
            return self.result
    return DwRoomTool


def finish_room(doc, pts, floor, dwelling, dorm, kind=None):
    """Pregunta el tipo (con interfaz), crea el local y dice el siguiente paso."""
    import FreeCADGui as Gui
    mw = Gui.getMainWindow()
    if kind is None:
        kind = ask_kind(mw, gar.polygon_area(pts) / 1e6) if mw is not None else "estar"
        if kind is None:
            return None
    objects.begin(doc, "Local de vivienda")
    obj = make_room(pts, floor, doc, dwelling, kind, -1 if dorm is None else dorm)
    objects.end(doc)
    msg = after_draw(doc, obj)
    try:
        mw.statusBar().showMessage("RedAire: " + msg, 20000)
    except Exception:
        pass
    return obj


def after_draw(doc, obj) -> str:
    """Mensaje tras dibujar un local: su caudal y lo que falta en la vivienda."""
    d = compute(doc, obj.Vivienda)
    q = (f"admisión {obj.CaudalAdmision:g} l/s" if obj.CaudalAdmision else "") + \
        (f" extracción {obj.CaudalExtraccion:g} l/s" if obj.CaudalExtraccion else "")
    msg = f"{obj.Label}: {obj.Area:.1f} m², {q.strip() or 'sin caudal propio'}. {V.summary(d)}."
    if d.warnings:
        msg += " Falta: " + d.warnings[0] + "."
    msg += " Siguiente: otro local o, con la vivienda dibujada, «Datos de las viviendas»."
    App.Console.PrintMessage("RedAire: " + msg + "\n")
    try:
        from . import guide_panel
        guide_panel.refresh()
    except Exception:
        pass
    return msg


def start(doc=None, view=None):
    """Local de vivienda: pregunta la vivienda; de la polilínea cerrada seleccionada o por clics."""
    import FreeCADGui as Gui
    from . import floors as fl
    from . import zone_tool
    doc = doc or App.ActiveDocument
    fls = fl.floors(doc)
    if not fls:
        _wt_message(Gui.getMainWindow(), "RedAire · Local de vivienda",
                    "Crea antes las plantas (botón «Plantas») y carga su DXF: los locales se dibujan sobre él.",
                    warning=True)
        return None
    floor = next((x for x in fls if x.Label == fl._active_label()), fls[0])
    ans = ask_dwelling(doc, Gui.getMainWindow())
    if ans is None:
        return None
    dwelling, dorm = ans
    pts = zone_tool.selected_closed_wire(zone_tool.MIN_ROOM_MM2)
    if pts:
        return finish_room(doc, pts, floor, dwelling, dorm)
    cls = _tool_class()
    cls.dwelling, cls.dorm = dwelling, (-1 if dorm is None else dorm)
    return cls(doc, floor, view)


# ------------------------------------------------------------------ cuadro de datos
def setup_dialog(doc):
    """Datos de cada vivienda (dormitorios, bocas, aireadores, conducto) y de cada local (tipo), con caudales,
    aberturas y modelos al momento."""
    import FreeCADGui as Gui
    from .qt import QtCore, QtWidgets
    mw = Gui.getMainWindow()
    vs = dwellings(doc)
    if not vs:
        _wt_message(mw, "RedAire · Datos de las viviendas",
                    "Aún no hay locales de vivienda. Siguiente: «Local de vivienda»: eliges la vivienda y "
                    "pinchas las esquinas de cada local sobre el DXF.", "RedAire_DwSetup", warning=True)
        return None
    dlg = QtWidgets.QDialog(mw)
    dlg.setWindowTitle("RedAire · Datos de las viviendas")
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel("Arriba, cada vivienda: dormitorios (fila de la tabla 2.1 del HS 3; -1 = los dormitorios "
                            "dibujados), bocas autorregulables (Siber BE o S&P ALIZE BAR), aireadores Siber EA y dónde va "
                            "el conducto de extracción (4.2.2: junto a un local habitable, en cubierta u otro). Abajo, el tipo de cada "
                            "local y lo que sale: caudal, aberturas y modelo; a la derecha, las condiciones de obra: altura del aireador "
                            "(> 1800 mm), ventanas y puertas practicables (≥ 1/20) y si el húmedo está compartimentado. "
                            "Lo que dejes en -1 o «Sin indicar» sale PENDIENTE.")
    info.setWordWrap(True)
    info.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    lay.addWidget(info)
    tv = QtWidgets.QTableWidget(len(vs), 8)
    tv.setHorizontalHeaderLabels(["Dormitorios (-1 = contar)", "Bocas de extracción", "Aireadores",
                                  "Conducto de extracción (4.2.2)", "Sistema", "Zona climática",
                                  "Conducto de la campana (3.1.1-3)", "Resultado"])
    tv.setVerticalHeaderLabels(vs)
    rs = rooms(doc)
    tr = QtWidgets.QTableWidget(len(rs), 9)
    tr.setHorizontalHeaderLabels(["Vivienda", "Tipo de local", "Caudal (l/s)", "Aberturas (cm²)", "Modelo",
                                  "Criterio", "Altura del aireador (mm, -1 = sin indicar)",
                                  "Ventanas y puertas practicables (m², -1 = sin indicar)", "Compartimentado"])
    tr.setVerticalHeaderLabels([o.Label for o in rs])

    def read_v(i):
        try:
            dorm = int(float(tv.item(i, 0).text() or -1))
        except (ValueError, AttributeError):
            dorm = -1
        return dict(dorm=dorm, bocas=tv.cellWidget(i, 1).currentText(), aireadores=tv.cellWidget(i, 2).currentText(),
                    place=LABEL_PLACE.get(tv.cellWidget(i, 3).currentText(), "habitable"),
                    sistema=tv.cellWidget(i, 4).currentText(), zona=tv.cellWidget(i, 5).currentText(),
                    campana=tv.cellWidget(i, 6).currentText())

    def num(j, col):
        try:
            return float((tr.item(j, col).text() or "-1").replace(",", "."))
        except (ValueError, AttributeError):
            return -1.0

    def works():
        return {o.Name: dict(h=num(j, 6), win=num(j, 7), comp=tr.cellWidget(j, 8).currentText())
                for j, o in enumerate(rs)}

    def kinds():
        return {o.Name: LABEL_KIND.get(tr.cellWidget(j, 1).currentText(), "estar") for j, o in enumerate(rs)}

    def ro(txt):
        it = QtWidgets.QTableWidgetItem(txt)
        it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
        return it

    def refresh(*_):
        ks = kinds()
        for i, v in enumerate(vs):
            st = read_v(i)
            d = compute(doc, v, ks, st)
            sel = choose(d, st)
            _s, adm, ext, pw = picks(d, st)
            txt = V.summary(d) + (" · ⚠ " + d.warnings[0] if d.warnings else "")
            if is_higro(st):
                txt = (f"{v}: {st['sistema']}: entradas {adm:.0f} m³/h y bocas {ext:.0f} m³/h como máximo"
                       + (" · ⚠ " + pw[0] if pw else ""))
                bal = ""
            else:
                bal = V.balance_check(adm, ext)
            tv.setItem(i, 7, ro(txt + (" · ⚠ " + bal if bal else "")))
            byname = {lr.name: lr for lr in d.locales}
            for j, o in enumerate(rs):
                if o.Vivienda != v:
                    continue
                lr = byname.get(o.Label)
                if lr is None:
                    continue
                q = (f"adm {lr.q_adm:g}" if lr.q_adm else "") + (f" ext {lr.q_ext:g}" if lr.q_ext else "")
                a = (f"adm {lr.adm_cm2:.0f}" if lr.adm_cm2 else "") + (f" ext {lr.ext_cm2:.0f}" if lr.ext_cm2 else "") \
                    + (f" paso {lr.paso_cm2:.0f}" if lr.paso_cm2 else "")
                tr.setItem(j, 2, ro(q.strip() or "-"))
                tr.setItem(j, 3, ro(a.strip() or "-"))
                tr.setItem(j, 4, ro(sel[lr.name][0] or "-"))
                tr.setItem(j, 5, ro("; ".join(lr.notes) or (f"tabla 2.1: {lr.q_table:g} l/s" if lr.q_table else "")))

    for i, v in enumerate(vs):
        st = settings(doc, v)
        tv.setItem(i, 0, QtWidgets.QTableWidgetItem(str(st["dorm"])))
        for col, opts, cur in ((1, BOCAS, st["bocas"]), (2, AIR_LABELS, st["aireadores"]), (4, SISTEMAS, st["sistema"]),
                               (5, ZONA_LABELS, st["zona"]), (6, V.KITCHEN_DUCT, st["campana"])):
            cb = QtWidgets.QComboBox()
            cb.addItems(opts)
            cb.setCurrentText(cur)
            cb.currentIndexChanged.connect(refresh)
            tv.setCellWidget(i, col, cb)
        cb = QtWidgets.QComboBox()
        cb.addItems(PLACE_LABELS)
        cb.setCurrentText(V.DUCT_PLACE_LABELS[st["place"]])
        cb.currentIndexChanged.connect(refresh)
        tv.setCellWidget(i, 3, cb)
    for j, o in enumerate(rs):
        tr.setItem(j, 0, ro(o.Vivienda))
        cb = QtWidgets.QComboBox()
        cb.addItems(list(KIND_LABELS.values()))
        cb.setCurrentText(str(o.TipoLocal))
        cb.currentIndexChanged.connect(refresh)
        tr.setCellWidget(j, 1, cb)
        w = works_of(o)
        tr.setItem(j, 6, QtWidgets.QTableWidgetItem(f"{w['h']:g}"))
        tr.setItem(j, 7, QtWidgets.QTableWidgetItem(f"{w['win']:g}"))
        cb = QtWidgets.QComboBox()
        cb.addItems(V.COMPART)
        cb.setCurrentText(w["comp"])
        tr.setCellWidget(j, 8, cb)
    refresh()
    tv.cellChanged.connect(lambda i, j: refresh() if j < 4 else None)
    lay.addWidget(tv)
    lay.addWidget(tr)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, "RedAire_DwSetup")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    dlg.resize(1200, 260 + 28 * (len(rs) + len(vs)))
    if not (dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()):
        return None
    out = {"viviendas": {v: read_v(i) for i, v in enumerate(vs)}, "locales": kinds(), "obra": works()}
    apply_data(doc, out)
    try:
        from . import guide_panel
        guide_panel.mark(doc, "viviendas_datos")
    except Exception:
        pass
    nxt = ("Siguiente: en cada vivienda, el extractor individual («Extractor de la vivienda»), su conducto y una boca "
           "de extracción («Colocar y conectar») dentro de cada local húmedo; luego «Repartir caudal de las "
           "viviendas».")
    App.Console.PrintMessage("RedAire: " + nxt + "\n")
    try:
        mw.statusBar().showMessage("RedAire: " + nxt, 20000)
    except Exception:
        pass
    return out


@objects.undoable("Datos de las viviendas")
def apply_data(doc, data: dict) -> None:
    """Escribe los datos del cuadro: {'viviendas': {v: settings}, 'locales': {Name: tipo},
    'obra': {Name: dict(h, win, comp)}}."""
    for o in rooms(doc):
        k = data.get("locales", {}).get(o.Name)
        if k:
            o.TipoLocal = KIND_LABELS[k]
            auto_label(doc, o)
        w = data.get("obra", {}).get(o.Name)
        if w:
            set_works(o, w.get("h"), w.get("win"), w.get("comp"))
    for v, st in data.get("viviendas", {}).items():
        set_settings(doc, v, st["dorm"], st["bocas"], st["aireadores"], st["place"], st.get("sistema"),
                     st.get("zona"), st.get("campana"))
        recompute_dwelling(doc, v)
    doc.recompute()


# ------------------------------------------------------------------ lo dibujado dentro de cada local
def _in_room(room, xyz, height_mm: float = 3500.0) -> bool:
    z0 = float(room.Puntos[0].z) - 10.0
    return z0 <= xyz[2] <= z0 + height_mm and point_in_poly((xyz[0], xyz[1]), poly(room))


def room_at(doc, x: float, y: float, z: float = None):
    """Local de vivienda bajo el punto (en su planta si se da z)."""
    for r in rooms(doc):
        if len(r.Puntos) < 3:
            continue
        if z is not None and not _in_room(r, (x, y, z)):
            continue
        if point_in_poly((x, y), poly(r)):
            return r
    return None


def contents(doc):
    """{Name del local: dict(room, ext=[terminales de extracción dentro], nets)}."""
    from .zonas import _terminals
    terms = _terminals(doc)
    out = {}
    for r in rooms(doc):
        if len(r.Puntos) < 3:
            continue
        ext = [t for t in terms if t[2] in ("extraccion", "retorno") and _in_room(r, t[3])]
        out[r.Name] = dict(room=r, ext=ext, nets={t[6].Name for t in ext})
    return out


def distribute(doc) -> dict:
    """Pone en las bocas de extracción de cada local húmedo el caudal del módulo elegido (repartido si hay
    varias). Devuelve {local: (n bocas, m³/h cada una, m³/h del módulo)}."""
    from .commands import auto_calculate
    if not any(objects.proxy_type(n) == "RedAire_Network" and n.Name in objects.RESULTS for n in doc.Objects):
        auto_calculate(doc, show=False)
    out = {}
    cont = contents(doc)
    for v in dwellings(doc):
        d = recompute_dwelling(doc, v)
        st = settings(doc, v)
        for o, lr in zip(rooms(doc, v), d.locales):
            if not lr.q_ext:
                continue
            boca = picks(d, st)[0].get(lr.name, (None, None))[0]
            q_mod = _q(boca) if boca is not None and boca.ref else round(lr.q_ext * 3.6, 0)
            ext = [t[0] for t in cont.get(o.Name, {}).get("ext", []) if t[0] is not None]
            each = round(q_mod / len(ext), 1) if ext else 0.0
            for t in ext:
                t.Caudal = each
            out[o.Label] = (len(ext), each, q_mod)
    if out:
        doc.recompute()
        auto_calculate(doc, show=False)
        try:
            from . import guide_panel
            guide_panel.mark(doc, "repartido")
        except Exception:
            pass
    return out


@objects.undoable("Repartir caudal de las viviendas")
def run_distribute(doc):
    import FreeCADGui as Gui
    if not rooms(doc):
        _wt_message(Gui.getMainWindow(), "RedAire · Repartir caudal",
                    "No hay locales de vivienda. Siguiente: «Local de vivienda».", "RedAire_DwDistribute",
                    warning=True)
        return {}
    out = distribute(doc)
    lines = []
    for k, (n, each, q) in out.items():
        lines.append(f"{k}: sin boca de extracción dentro ({q:.0f} m³/h): ponla con «Colocar y conectar»" if n == 0
                     else f"{k}: {n} boca(s) × {each:.0f} m³/h (módulo {q:.0f} m³/h)")
    lines.append("\nSiguiente: «Calcular» y «Comprobar HS 3 de las viviendas».")
    _wt_message(Gui.getMainWindow(), "RedAire · Repartir caudal", "\n".join(lines), "RedAire_DwDistribute")
    return out


# ------------------------------------------------------------------ comprobación HS 3
def _duct_rows(doc, net_names, place: str):
    """[(tramo, q l/s, sección cm², exigida cm², ok)] de los tramos de las redes de la vivienda (4.2.2)."""
    out = []
    for n in doc.Objects:
        if n.Name not in net_names or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        for sid, sr in res.segments.items():
            q_ls = float(sr.q or 0) / 3.6                   # q del tramo en m³/h
            sec = sr.section_free or sr.section
            if sec is None or q_ls <= 0:
                continue
            area = sec.area_m2 * 1e4
            need = V.duct_section_cm2(q_ls, place)
            out.append((str(sid), q_ls, area, need, need is None or area + 1e-6 >= need))
    return out


def check_all(doc):
    """[(vivienda, Dwelling, settings, filas de locales, tramos, estado, avisos)]."""
    cont = contents(doc)
    out = []
    for v in dwellings(doc):
        d = recompute_dwelling(doc, v)
        st = settings(doc, v)
        sel = choose(d, st)
        rows, warns = [], list(d.warnings)
        nets = set()
        status = "CUMPLE"
        for o, lr in zip(rooms(doc, v), d.locales):
            c = cont.get(o.Name, {"ext": [], "nets": set()})
            nets |= c["nets"]
            q_real = sum(t[4] for t in c["ext"]) / 3.6
            st_r = "CUMPLE"
            if lr.q_ext:
                if not c["ext"]:
                    st_r = "PENDIENTE"
                    warns.append(f"{o.Label}: falta la boca de extracción")
                elif q_real + 1e-6 < (sel[lr.name][1] if is_higro(st) else lr.q_ext):
                    st_r = "NO CUMPLE"
            if "NO HAY" in sel[lr.name][0]:
                st_r = "NO CUMPLE"
            elif "PENDIENTE" in sel[lr.name][0]:
                st_r = _worse(st_r, "PENDIENTE")
            w = works_of(o)
            st_w, notes_w = V.room_works(lr.kind, float(o.Area or 0), w["h"], w["win"], w["comp"])
            st_r = _worse(st_r, st_w)
            warns.extend(f"{o.Label}: {n}" for n in notes_w if st_w != "CUMPLE" and "pon aberturas" not in n)
            rows.append((o, lr, sel[lr.name][0], q_real, st_r, w, notes_w))
            status = _worse(status, st_r)
        _sel, adm, ext, pw = picks(d, st)
        if is_higro(st):                    # caudales justificados por el DIT (no por la tabla 2.1)
            for w in pw:
                warns.append(w)
                status = _worse(status, "PENDIENTE")
        else:
            bal = V.balance_check(adm, ext)
            if bal:
                warns.append(bal)
                status = _worse(status, "NO CUMPLE")
        ducts = _duct_rows(doc, nets, st["place"])
        if any(not r[4] for r in ducts):
            status = _worse(status, "NO CUMPLE")
        if not nets:
            warns.append("Sin red de extracción calculada: extractor, conducto y bocas, y «Calcular»")
            status = _worse(status, "PENDIENTE")
        if d.warnings:
            status = _worse(status, "PENDIENTE")
        st_k, note_k = V.kitchen_duct_check(st["campana"], bool(d.q_cocina))
        if st_k != "CUMPLE":
            warns.append(note_k)
        status = _worse(status, st_k)
        out.append((v, d, st, rows, ducts, status, warns))
    return out


def _worse(a: str, b: str) -> str:
    order = ["CUMPLE", "PENDIENTE", "NO CUMPLE"]
    return a if order.index(a) >= order.index(b) else b


def report_html(doc, checks, path=None) -> str:
    """Informe HTML de la comprobación HS 3 por vivienda."""
    e = html.escape
    col = {"CUMPLE": "#2a9d4b", "NO CUMPLE": "#d62828", "PENDIENTE": "#b06000"}
    h = ["<html><head><meta charset='utf-8'><title>Ventilación de viviendas · CTE DB-HS 3</title><style>"
         "body{font-family:sans-serif;font-size:13px} table{border-collapse:collapse;margin-bottom:14px}"
         "td,th{border:1px solid #bbb;padding:3px 6px} th{background:#eef}</style></head><body>",
         "<h1>Ventilación de viviendas · CTE DB-HS 3</h1>"]
    for v, d, st, rows, ducts, status, warns in checks:
        h.append(f"<h2>Vivienda {e(v)} · <span style='color:{col[status]}'>{status}</span></h2>")
        if is_higro(st):
            c = V.vmc_catalogs()[st["sistema"]]
            h.append(f"<p>{e(v)}: {e(st['sistema'])}, zona climática {e(_zona(st) or 'sin elegir')}. Caudales "
                     "variables por humedad justificados por el DIT (HS 3, 2.1: concentración de CO₂), no por la "
                     f"tabla 2.1; la red se dimensiona con el caudal máximo de cada boca. Presión de trabajo de las "
                     f"bocas: {c['pressure_pa'][0]}-{c['pressure_pa'][1]} Pa.</p>")
        else:
            h.append(f"<p>{e(V.summary(d))}. Bocas: {e(st['bocas'])}; aireadores: {e(st['aireadores'])}.</p>")
        h.append("<table><tr><th>Local</th><th>Tipo</th><th>m²</th><th>Tabla 2.1 (l/s)</th><th>Admisión (l/s)</th>"
                 "<th>Extracción (l/s)</th><th>Admisión 4·q (cm²)</th><th>Extracción 4·q (cm²)</th>"
                 "<th>Paso (cm²)</th><th>Modelo</th><th>Extracción dibujada (l/s)</th><th>Estado</th></tr>")
        for o, lr, model, q_real, s, _w, _n in rows:
            h.append(f"<tr><td>{e(o.Label)}</td><td>{e(str(o.TipoLocal))}</td><td>{o.Area:.1f}</td>"
                     f"<td>{lr.q_table:g}</td><td>{lr.q_adm or '-'}</td><td>{lr.q_ext or '-'}</td>"
                     f"<td>{lr.adm_cm2 or '-':}</td><td>{lr.ext_cm2 or '-'}</td><td>{lr.paso_cm2 or '-'}</td>"
                     f"<td>{e(model or '-')}</td><td>{f'{q_real:.1f}' if lr.q_ext else '-'}</td>"
                     f"<td style='color:{col[s]}'>{s}</td></tr>")
        h.append("</table>")
        h.append("<h3>Condiciones de obra (3.1.1 y 4.4)</h3><table><tr><th>Local</th><th>Aireador sobre el suelo "
                 "(mm, &gt; 1800)</th><th>Practicable (m²)</th><th>Exigida 1/20 (m²)</th><th>Compartimentado</th>"
                 "<th>Notas</th></tr>")
        for o, lr, _model, _q, _s, w, notes in rows:
            dry = V.is_dry(lr.kind)
            hh = (f"{w['h']:.0f}" if w["h"] >= 0 else "sin indicar") if dry else "-"
            win = f"{w['win']:.2f}" if w["win"] >= 0 else "sin indicar"
            comp = w["comp"] if V.is_wet(lr.kind) else "-"
            h.append(f"<tr><td>{e(o.Label)}</td><td>{hh}</td><td>{win}</td>"
                     f"<td>{V.WINDOW_FRACTION * float(o.Area or 0):.2f}</td><td>{e(comp)}</td>"
                     f"<td>{e('; '.join(notes) or 'CUMPLE')}</td></tr>")
        h.append("</table>")
        if d.q_cocina:
            st_k, note_k = V.kitchen_duct_check(st["campana"], True)
            h.append(f"<p>Cocina: extracción de la zona de cocción de {d.q_cocina:g} l/s con conducto propio, "
                     f"independiente de la ventilación general ({e(V.SRC_COC)}). Conducto de la campana: "
                     f"{e(st['campana'])} · <span style='color:{col[st_k]}'>{st_k}</span>"
                     f"{(' (' + e(note_k) + ')') if note_k else ''}.</p>")
        if ducts:
            h.append(f"<h3>Conductos de extracción ({e(V.SRC_422)}: {e(V.DUCT_PLACE_LABELS[st['place']])})</h3><table><tr><th>Tramo</th><th>q (l/s)</th>"
                     "<th>Sección (cm²)</th><th>Exigida (cm²)</th><th>Estado</th></tr>")
            for name, q, a, need, ok in ducts:
                s = "CUMPLE" if ok else "NO CUMPLE"
                h.append(f"<tr><td>{e(name)}</td><td>{q:.1f}</td><td>{a:.0f}</td>"
                         f"<td>{'sin mínimo' if need is None else f'{need:.0f}'}</td>"
                         f"<td style='color:{col[s]}'>{s}</td></tr>")
            h.append("</table>")
        if warns:
            h.append("<ul>" + "".join(f"<li>{e(w)}</li>" for w in warns) + "</ul>")
        src = d.sources + ([V.vmc_catalogs()[st["sistema"]]["source"]] if is_higro(st) else [V.SRC_SEL]) \
            + [V.SRC_311E, V.SRC_311F, V.SRC_3112, V.SRC_3113, V.SRC_44]
        h.append("<p style='color:#555'>Fuentes: " + e("; ".join(src)) + ".</p>")
    h.append("</body></html>")
    txt = "\n".join(h)
    if path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(txt)
    return txt


def run_check(doc):
    """Reparte, calcula y abre el informe HS 3."""
    import FreeCADGui as Gui
    if not rooms(doc):
        _wt_message(Gui.getMainWindow(), "RedAire · Comprobar HS 3",
                    "No hay locales de vivienda. Siguiente: «Local de vivienda».", "RedAire_DwCheck",
                    warning=True)
        return None
    distribute(doc)
    checks = check_all(doc)
    import tempfile
    path = os.path.join(tempfile.gettempdir(), "redaire_hs3_viviendas.html")
    report_html(doc, checks, path)
    try:
        from . import guide_panel
        guide_panel.mark(doc, "comprobado")
    except Exception:
        pass
    try:
        import webbrowser
        webbrowser.open("file://" + path)
    except Exception:
        pass
    res = ", ".join(f"{v}: {s}" for v, _d, _s, _r, _t, s, _w in checks)
    App.Console.PrintMessage(f"RedAire: HS 3 de las viviendas: {res}. Informe en {path}\n")
    return checks
