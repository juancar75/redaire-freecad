# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente «Ventilación de zonas comunes» (edificios de viviendas): locales técnicos y de servicio dibujados
sobre las plantas y su DXF, con su caudal según el CTE (core/locales.py), el reparto en sus rejillas y la
comprobación por local.

- **Local** (R, 9): contorno por clics o de una polilínea cerrada del DXF; al cerrarlo se eligen tipo y datos.
- **Datos de los locales**: un cuadro con todos los locales (tipo, altura, trafo, calor…), con el caudal, la
  admisión y el riesgo especial (DB-SI) al momento.
- **Repartir caudal**: el caudal exigido de cada local en sus rejillas de extracción (una medida para todas) y en
  sus rejillas de admisión natural.
- **Comprobar CTE**: informe HTML por local (CUMPLE / NO CUMPLE / PENDIENTE con su fuente).

Los locales de riesgo especial son además muros de sector para «Compuertas cortafuegos» (gui/fire_tool.py).
"""
from __future__ import annotations

import html
import math
import os

import FreeCAD as App
import Part

from ..core import garage as gar
from ..core import locales as L
from ..core.clash import point_in_poly
from . import objects

TYPE = "RedAire_Room"
G = "Local"
KIND_LABELS = {k: v[0] for k, v in L.TYPES.items()}
LABEL_KIND = {v: k for k, v in KIND_LABELS.items()}
CMD = "RedAire_Room"
#: nombre corto del local en el plano, el informe y los equipos (EX-Basuras Sótano 1…)
SHORT = {"basuras": "Basuras", "trasteros": "Trasteros", "ct": "CT", "cgbt": "CGBT", "contadores": "Contadores",
         "riti": "RITI", "bombas": "Bombas PCI", "grupo": "Grupo electrógeno", "reuniones": "Sala de reuniones",
         "gimnasio": "Gimnasio", "presion_af": "Grupo de presión AF", "acs": "Sala de ACS", "generico": "Local"}
WALL_MM = 400.0          # una rejilla de admisión a esta distancia del contorno está en el muro del local


def _wt_message(parent, title, text, command="", warning=False):
    from .whatsthis import message
    return message(parent, title, text, command or CMD, warning)


class Room(objects._Proxy):
    """Local de zonas comunes: contorno, tipo y datos; calcula su caudal exigido, su admisión y su riesgo
    especial (solo lectura) con core/locales.py."""
    TYPE = TYPE

    def __init__(self, obj):
        super().__init__(obj)
        ensure_props(obj)

    def onDocumentRestored(self, obj):
        ensure_props(obj)

    def execute(self, obj):
        ensure_props(obj)
        pts = list(obj.Puntos)
        if len(pts) < 3:
            return
        obj.Area = round(gar.polygon_area([(p.x, p.y) for p in pts]) / 1e6, 2)
        w = Part.makePolygon(pts + [pts[0]])
        try:
            obj.Shape = Part.Face(w)
        except Exception:
            obj.Shape = w
        nd = L.requirement(room_data(obj))
        obj.CaudalExigido = round(nd.q_m3h or 0.0, 0)
        obj.AdmisionExigida = round(nd.adm_cm2 or 0.0, 0)
        obj.RejillaCTNatural = round(nd.grille_m2 or 0.0, 3)
        obj.Criterio = nd.how or "; ".join(nd.notes)[:200]
        f = nd.fire
        obj.RiesgoEspecial = (f"{f.level} ({f.walls})" if f.special else
                              ("PENDIENTE" if f.level == "PENDIENTE" else "no")) if f else ""


def ensure_props(obj) -> None:
    """Propiedades del local (también en ficheros de versiones anteriores)."""
    if hasattr(obj, "Tipo"):
        _upgrade(obj)
        return
    add = obj.addProperty
    add("App::PropertyVectorList", "Puntos", G, "Esquinas del contorno (cerrado)")
    add("App::PropertyString", "Planta", G, "Planta a la que pertenece")
    add("App::PropertyFloat", "Area", G, "Área del contorno dibujado (m²): cara interior de los muros")
    add("App::PropertyFloat", "SuperficieUtil", G,
        "Superficie útil que manda (m²): 0 = la del contorno; escríbela si la del proyecto es otra (descontando "
        "pilares, conductos…)")
    add("App::PropertyEnumeration", "Tipo", G, "Tipo de local: fija el criterio de caudal y su norma")
    obj.Tipo = list(KIND_LABELS.values())
    obj.Tipo = KIND_LABELS["generico"]
    add("App::PropertyFloat", "Altura", G, "Altura libre del local (m): volumen para las renovaciones/hora")
    add("App::PropertyBool", "VentilacionNatural", G,
        "Ventilación natural (sin extractor): aberturas mixtas 8·q (HS 3) o rejillas de CT por la fórmula natural")
    d = "Datos del local"
    add("App::PropertyFloat", "Renovaciones", d, "Renovaciones/hora (0 = las del tipo)")
    add("App::PropertyFloat", "CaudalM2", d, "l/s por m² (0 = el del tipo: HS 3 tabla 2.2)")
    add("App::PropertyFloat", "CalorW", d, "Calor a disipar (W): cuadros, motor de bombas…")
    add("App::PropertyFloat", "SaltoTermico", d, "Calentamiento admisible del aire (K; 0 = el del tipo)")
    add("App::PropertyFloat", "PotenciaTrafoKVA", d, "Centro de transformación: potencia de cada transformador (kVA)")
    add("App::PropertyInteger", "NumTrafos", d, "Centro de transformación: número de transformadores")
    obj.NumTrafos = 1
    add("App::PropertyEnumeration", "TipoTrafo", d,
        "aceite (punto de inflamación ≤ 300 °C) o seco: pérdidas (Reglamento 548/2014) y riesgo (DB-SI)")
    obj.TipoTrafo = ["aceite", "seco"]
    add("App::PropertyEnumeration", "FaseEcodiseno", d, "Reglamento (UE) 548/2014: fase 2 (desde 2021) o fase 1")
    obj.FaseEcodiseno = ["2", "1"]
    add("App::PropertyEnumeration", "Compania", d, "CT: compañía distribuidora (su proyecto tipo)")
    obj.Compania = [c or "-" for c in L.COMPANIES]
    add("App::PropertyFloat", "PerdidasKW", d,
        "CT: pérdidas totales de la norma de la compañía (kW, trafo + cuadro BT); 0 = Reglamento (UE) 548/2014")
    add("App::PropertyFloat", "AlturaRejillas", d, "CT con ventilación natural: distancia vertical entre rejillas (m)")
    obj.AlturaRejillas = L.CT_H
    add("App::PropertyFloat", "AireCombustion", d, "Grupo electrógeno: aire de combustión del motor (m³/h, ficha)")
    add("App::PropertyFloat", "AireFabricante", d,
        "Aire de refrigeración y combustión del fabricante (m³/h): grupo electrógeno (radiador) o bomba diésel")
    r = "Resultado"
    for p, desc in (("CaudalExigido", "Caudal de extracción exigido (m³/h)"),
                    ("AdmisionExigida", "Área efectiva de admisión exigida (cm²)"),
                    ("RejillaCTNatural", "CT natural: área libre de cada rejilla (m²)")):
        add("App::PropertyFloat", p, r, desc)
        obj.setEditorMode(p, 1)
    add("App::PropertyString", "Criterio", r, "Cómo sale el caudal")
    add("App::PropertyString", "RiesgoEspecial", r, "Riesgo especial (CTE DB-SI, SI 1 tabla 2.1)")
    for p in ("Area", "Criterio", "RiesgoEspecial"):
        obj.setEditorMode(p, 1)
    add("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
    obj.RedAirePlantilla = True
    _upgrade(obj)


def _upgrade(obj) -> None:
    """Propiedades que llegaron después (ficheros de la 0.141 a la 0.145)."""
    d = "Datos del local"
    try:
        have = list(obj.getEnumerationsOfProperty("Tipo"))
    except Exception:
        have = list(KIND_LABELS.values())
    if have != list(KIND_LABELS.values()):          # tipos nuevos (o quitados): conserva el elegido
        cur = str(obj.Tipo)
        obj.Tipo = list(KIND_LABELS.values())
        obj.Tipo = cur if cur in KIND_LABELS.values() else KIND_LABELS["generico"]
    if not hasattr(obj, "SuperficieUtil"):
        obj.addProperty("App::PropertyFloat", "SuperficieUtil", G, "Superficie útil que manda (m²): 0 = la del contorno")
    if not hasattr(obj, "AireCombustion"):
        obj.addProperty("App::PropertyFloat", "AireCombustion", d, "Grupo electrógeno: aire de combustión (m³/h)")
    if not hasattr(obj, "Compania"):
        obj.addProperty("App::PropertyEnumeration", "Compania", d, "CT: compañía distribuidora (su proyecto tipo)")
        obj.Compania = [c or "-" for c in L.COMPANIES]
        obj.addProperty("App::PropertyFloat", "PerdidasKW", d,
                        "CT: pérdidas totales de la norma de la compañía (kW); 0 = Reglamento (UE) 548/2014")
    if not hasattr(obj, "Personas"):
        obj.addProperty("App::PropertyInteger", "Personas", d,
                        "Sala de reuniones o gimnasio: ocupación (0 = la del DB-SI, SI 3 tabla 2.1)")
        obj.addProperty("App::PropertyFloat", "PotenciaKW", d,
                        "Grupo de presión: potencia eléctrica de las bombas (kW); ACS: potencia térmica nominal (kW)")
    if not hasattr(obj, "ProteccionHumo"):          # 0.162: guía de ventilación del Ayto. de Madrid (2026)
        from ..core import zonas_hs3 as zh
        obj.addProperty("App::PropertyEnumeration", "ProteccionHumo", d,
                        "Escalera protegida o vestíbulo: protección frente al humo (DB-SI anejo A) con ventanas, "
                        "conductos o presión diferencial")
        obj.ProteccionHumo = ["sin decir"] + list(zh.SMOKE_MODES)
        obj.ProteccionHumo = "sin decir"
        obj.addProperty("App::PropertyFloat", "VentanasM2", d,
                        "Escalera: superficie útil de ventanas o huecos al exterior en la planta (m²; ≥ 1)")
        obj.addProperty("App::PropertyFloat", "VolumenM3", d,
                        "Escalera: volumen de escalera + vestíbulo de una planta, la de más volumen (m³); 0 = área × "
                        "altura")
        obj.addProperty("App::PropertyFloat", "ConductoCm2", d,
                        "Escalera: sección útil de cada conducto de entrada y de salida (cm²; ≥ 50 por m³)")
        obj.addProperty("App::PropertyFloat", "ConductoRelacion", d,
                        "Escalera: lado mayor / lado menor del conducto rectangular (≤ 4); 0 = circular")
        obj.addProperty("App::PropertyEnumeration", "VentilacionTrasteros", d,
                        "Trasteros: ventilados a través de la zona común o independientes de ella (HS 3, 3.1.3)")
        obj.VentilacionTrasteros = list(zh.VENT_TRASTEROS)
        obj.addProperty("App::PropertyFloat", "SeparacionPaso", d,
                        "Trasteros: separación vertical entre las dos aberturas de paso de cada trastero (mm; ≥ 1500)")
    if not hasattr(obj, "ConRecuperador"):
        obj.addProperty("App::PropertyBool", "ConRecuperador", d,
                        "Sala de reuniones o gimnasio: impulsión y extracción por un recuperador de calor (marcado) o "
                        "por un impulsor y un extractor (sin marcar). Obligatorio si expulsa más de 0,28 m³/s "
                        "(RITE IT 1.2.4.5.2)")
        obj.ConRecuperador = kind_of(obj) in L.RECOVERY_KINDS   # ficheros anteriores: como estaban


def kind_of(obj) -> str:
    return LABEL_KIND.get(str(getattr(obj, "Tipo", "") or ""), "generico")


def room_data(obj) -> L.Room:
    """core.locales.Room del objeto local."""
    v = lambda p: float(getattr(getattr(obj, p, 0), "Value", getattr(obj, p, 0)) or 0)  # noqa: E731
    return L.Room(obj.Label, kind_of(obj), area=v("SuperficieUtil") or v("Area"), height=v("Altura"),
                  natural=bool(getattr(obj, "VentilacionNatural", False)), ach=v("Renovaciones"),
                  rate=v("CaudalM2"), heat_w=v("CalorW"), dt=v("SaltoTermico"), kva=v("PotenciaTrafoKVA"),
                  n_trafos=int(getattr(obj, "NumTrafos", 1) or 1), trafo_kind=str(getattr(obj, "TipoTrafo", "aceite")),
                  tier=int(str(getattr(obj, "FaseEcodiseno", "2") or "2")), h_grilles=v("AlturaRejillas") or L.CT_H,
                  air_m3h=v("AireFabricante"), comb_m3h=v("AireCombustion"),
                  company="" if str(getattr(obj, "Compania", "-")) == "-" else str(getattr(obj, "Compania", "")),
                  losses_kw=v("PerdidasKW"), people=int(getattr(obj, "Personas", 0) or 0),
                  power_kw=v("PotenciaKW"), recovery=uses_recovery(obj),
                  smoke_mode="" if str(getattr(obj, "ProteccionHumo", "")) in ("", "sin decir") else
                  str(obj.ProteccionHumo), window_m2=v("VentanasM2"), vol_m3=v("VolumenM3"), duct_cm2=v("ConductoCm2"),
                  duct_ratio=v("ConductoRelacion"), vent_trasteros=str(getattr(obj, "VentilacionTrasteros", "") or ""),
                  sep_paso_mm=v("SeparacionPaso"))


def uses_recovery(obj) -> bool:
    """¿El local va con recuperador? Solo salas de reuniones y gimnasios con «Recuperador» marcado."""
    return kind_of(obj) in L.RECOVERY_KINDS and bool(getattr(obj, "ConRecuperador", True))


def fan_pair(obj) -> bool:
    """¿El local va con impulsor y extractor? (sala de reuniones o gimnasio sin recuperador)."""
    return kind_of(obj) in L.RECOVERY_KINDS and not bool(getattr(obj, "ConRecuperador", True))


def rooms(doc):
    return [o for o in (doc.Objects if doc else []) if objects.proxy_type(o) == TYPE]


def poly(obj):
    return [(p.x, p.y) for p in obj.Puntos]


def _height_mm(doc, obj) -> float:
    from . import floors as fl
    h = float(getattr(obj, "Altura", 0) or 0) * 1000
    if h > 0:
        return h
    f = fl.floor_for_z(doc, float(obj.Puntos[0].z) + 1.0) if obj.Puntos else None
    return (fl.altura_libre(f) if f is not None else 0.0) or 3000.0


def auto_label(doc, obj) -> None:
    """Nombre del local según su tipo y planta («Basuras Sótano 1», «Trasteros Sótano 1 (2)»), único, mientras el
    técnico no lo haya cambiado a mano."""
    if not hasattr(obj, "EtiquetaPropuesta"):
        obj.addProperty("App::PropertyString", "EtiquetaPropuesta", "Zonas comunes",
                        "Último nombre propuesto por RedAire (si lo cambias a mano, RedAire ya no lo toca)")
        try:
            obj.setEditorMode("EtiquetaPropuesta", 2)
        except Exception:
            pass
        auto = ("Local",) + tuple(KIND_LABELS.values()) + tuple(SHORT.values())
        if obj.Label and not obj.Label.startswith(auto):      # local de una versión anterior renombrado a mano
            obj.EtiquetaPropuesta = "(a mano)"
            return
    old = str(obj.EtiquetaPropuesta or "")
    if old and obj.Label != old:
        return                                         # renombrado a mano
    base = f"{SHORT.get(kind_of(obj), 'Local')} {getattr(obj, 'Planta', '') or ''}".strip()
    taken = {o.Label for o in rooms(doc) if o is not obj}
    name, k = base, 2
    while name in taken:
        name, k = f"{base} ({k})", k + 1
    obj.Label = name
    obj.EtiquetaPropuesta = obj.Label


def make_room(points, floor=None, doc=None, kind: str = "generico"):
    """Local con sus esquinas [(x, y)] a la cota del suelo de ``floor``; altura = la libre de la planta."""
    from . import floors as fl
    doc = doc or App.ActiveDocument
    z = float(floor.Cota) + 5.0 if floor is not None else 0.0
    obj = doc.addObject("Part::FeaturePython", "Local")
    Room(obj)
    obj.Puntos = [App.Vector(x, y, z) for x, y in points]
    obj.Planta = floor.Label if floor is not None else ""
    obj.Tipo = KIND_LABELS.get(kind, KIND_LABELS["generico"])
    if floor is not None and fl.altura_libre(floor) > 0:
        obj.Altura = round(fl.altura_libre(floor) / 1000.0, 2)
    auto_label(doc, obj)
    objects._view(obj, "RedAire_Room.svg", (0.55, 0.75, 0.95))     # sin view provider no se ve (DisplayMode -1)
    try:
        obj.ViewObject.ShapeColor = (0.55, 0.75, 0.95)
        obj.ViewObject.Transparency = 70
        obj.ViewObject.LineColor = (0.1, 0.35, 0.75)
        obj.ViewObject.LineWidth = 3.0
    except Exception:
        pass
    obj.Proxy.execute(obj)
    doc.recompute()
    return obj


# ------------------------------------------------------------------ dibujo por clics (como la zona de garaje)
def room_hint(n_points: int, area_m2: float = 0.0) -> str:
    """Frase del recuadro amarillo de *Local* según las esquinas pinchadas."""
    if n_points == 0:
        return ("1 · Pincha las esquinas del local sobre el DXF (cuarto de basuras, trasteros, CT, CGBT…). "
                "O cancela, selecciona una polilínea cerrada del DXF y vuelve a pulsar «Local».")
    if n_points < 3:
        return f"2 · Sigue por el contorno: {n_points} esquina(s). Hacen falta al menos 3."
    return (f"3 · {n_points} esquinas: {area_m2:.1f} m² (cara interior de los muros). Con esta superficie: "
            f"{L.quick_flows(area_m2)}. Pincha la primera esquina o Enter para cerrar: luego eliges el tipo y sus "
            "datos.")


def _tool_class():
    from . import zone_tool

    class RoomTool(zone_tool.ZoneTool):
        """Contorno del local por clics en la planta activa; al cerrar, el cuadro de datos."""
        TITLE = "RedAire · local de zonas comunes"
        HELP = CMD
        FINISH = "✔ Cerrar el local"

        def hint(self):
            from .route_tool import show_step
            area = gar.polygon_area(self.pts) / 1e6 if len(self.pts) >= 3 else 0.0
            txt = room_hint(len(self.pts), area)
            if len(self.pts) >= 4:
                w = [x for x in L.contour_warnings(self.pts) if "cruza" in x]
                txt += ("\n⚠ " + w[0]) if w else ""
            show_step(self.panel.step, txt)

        def finish(self):
            from .route_tool import show_step
            if len(self.pts) < 3:
                show_step(self.panel.step, "Faltan esquinas: pincha al menos 3 (o Esc para salir).")
                return None
            w = [x for x in L.contour_warnings(self.pts) if "cruza" in x]
            if w:
                show_step(self.panel.step, "⚠ " + w[0] + " (Retroceso quita la última esquina).")
                return None
            self._stop()
            objects.begin(self.doc, "Local")
            self.result = make_room(self.pts, self.floor, self.doc)
            objects.end(self.doc)
            after_draw(self.doc, self.result)
            return self.result
    return RoomTool


def after_draw(doc, obj) -> None:
    """Tras dibujar un local: avisos del contorno, su cuadro de datos (con interfaz) y el siguiente paso."""
    App.Console.PrintMessage(f"RedAire: {obj.Label}: {obj.Area:.1f} m² del contorno ({L.quick_flows(obj.Area)}). "
                             "Elige su tipo y sus datos; siguiente: otro local (R, 9) o el extractor y sus rejillas.\n")
    for w in L.contour_warnings(poly(obj)):
        App.Console.PrintWarning(f"RedAire: {obj.Label}: {w}\n")
    try:
        import FreeCADGui as Gui
        if Gui.getMainWindow() is not None:
            setup_dialog(doc, focus=obj)
    except Exception:
        pass
    try:
        from . import guide_panel
        guide_panel.refresh()
    except Exception:
        pass


def start(doc=None, view=None):
    """Local de la planta activa: de la polilínea cerrada seleccionada o por clics."""
    from . import floors as fl
    from . import zone_tool
    doc = doc or App.ActiveDocument
    fls = fl.floors(doc)
    floor = fl.work_floor(doc, what="local")
    if fls and floor is None:
        return None
    pts = zone_tool.selected_closed_wire(zone_tool.MIN_ROOM_MM2)
    if pts:
        objects.begin(doc, "Local")
        r = make_room(pts, floor, doc)
        objects.end(doc)
        after_draw(doc, r)
        return r
    return _tool_class()(doc, floor, view)


# ------------------------------------------------------------------ cuadro de datos
#: columnas editables: (propiedad, título, tipo)
COLS = [("Tipo", "Tipo de local", "kind"), ("SuperficieUtil", "Sup. útil (m², 0 = contorno)", float),
        ("Altura", "Altura (m)", float),
        ("VentilacionNatural", "Natural", bool), ("PotenciaTrafoKVA", "kVA/trafo", float),
        ("NumTrafos", "Nº trafos", int), ("TipoTrafo", "Trafo", "trafo"), ("Compania", "Compañía (CT)", "comp"),
        ("PerdidasKW", "Pérdidas CT (kW, 0 = UE 548)", float), ("CalorW", "Calor (W)", float),
        ("AireFabricante", "Aire radiador/fab. (m³/h)", float),
        ("AireCombustion", "Aire combustión (m³/h)", float),
        ("Renovaciones", "ren/h", float), ("Personas", "Personas (0 = DB-SI)", int),
        ("ConRecuperador", "Recuperador (reuniones, gimnasio)", bool),
        ("PotenciaKW", "kW bombas / ACS", float),
        ("VentilacionTrasteros", "Trasteros: ventilación", "vtra"),
        ("SeparacionPaso", "Trasteros: paso, separación (mm)", float),
        ("ProteccionHumo", "Escalera: humo", "smoke"), ("VentanasM2", "Escalera: ventanas (m²)", float),
        ("VolumenM3", "Escalera: volumen (m³, 0 = área × alto)", float),
        ("ConductoCm2", "Escalera: conducto (cm²)", float), ("ConductoRelacion", "Escalera: lados (mayor/menor)", float)]
#: opciones de las columnas de lista
COL_CHOICES = {"trafo": ["aceite", "seco"], "comp": [c or "-" for c in L.COMPANIES],
               "smoke": ["sin decir", "ventanas", "conductos", "presión diferencial"],
               "vtra": ["a través de la zona común", "independiente de la zona común"]}
OUT_COLS = ["Área usada (m²)", "Caudal exigido", "Admisión", "Riesgo DB-SI", "Natural: rejillas V60",
            "Criterio CTE"]


def summary_row(r: L.Room):
    """Textos de las columnas de resultado de un local (para el cuadro)."""
    nd = L.requirement(r)
    if nd.grille_m2 is not None:
        q = f"natural: 2 rejillas de {nd.grille_m2:.2f} m²"
    elif nd.supply_m3h is not None:
        q = f"{nd.q_m3h:.0f} m³/h impulsión y extracción ({nd.people} pers.)"
        if r.people <= 0:
            q += " · ocupación ESTIMADA (DB-SI): escribe las personas"
    elif r.kind in ("escalera_protegida", "vestibulo"):
        q = ("humo: " + nd.how) if r.smoke_mode else "PENDIENTE: elige la protección frente al humo (Escalera: humo)"
    else:
        q = f"{nd.q_m3h:.0f} m³/h" if nd.q_m3h is not None else "PENDIENTE: " + ("; ".join(nd.notes)[:60])
    adm = f"{nd.adm_cm2:.0f} cm²" if nd.adm_cm2 else "-"
    if nd.supply_m3h is not None and nd.recovery:
        adm = "recuperador" + (" (obligatorio)" if nd.q_m3h > L.RECOVERY_Q else "")
    elif nd.supply_m3h is not None:
        adm = ("impulsor: NO CUMPLE, > 1008 m³/h obliga a recuperador (RITE)" if nd.q_m3h > L.RECOVERY_Q
               else "impulsor y extractor")
    f = nd.fire
    risk = (f"{f.level} · {f.walls}" if f.special else ("PENDIENTE" if f.level == "PENDIENTE" else "no")) if f else ""
    return [f"{r.area:.1f}", q, adm, risk, L.natural_grilles_text(r) or "-", nd.cte]


@objects.undoable("Datos de los locales")
def apply_rows(doc, rows: dict) -> int:
    """Escribe {nombre interno: {propiedad: valor}} en los locales."""
    n = 0
    for o in rooms(doc):
        if o.Name not in rows:
            continue
        for p, v in rows[o.Name].items():
            if p == "Tipo":
                v = KIND_LABELS.get(v, v)
            setattr(o, p, v)
        auto_label(doc, o)
        o.Proxy.execute(o)
        n += 1
    doc.recompute()
    return n


def setup_dialog(doc, focus=None):
    """Datos de todos los locales en un cuadro, con el caudal exigido, la admisión y el riesgo al momento."""
    import FreeCADGui as Gui
    from .qt import QtWidgets
    from . import floors as fl
    mw = Gui.getMainWindow()
    if not fl.floors(doc):
        from . import floor_wizard
        if floor_wizard.run(doc, mw) is None or not fl.floors(doc):
            return None
    rs = rooms(doc)
    if not rs:
        _wt_message(mw, "RedAire · Datos de los locales",
                    "Aún no hay locales. Siguiente: «Local» (R, 9): pincha las esquinas de cada cuarto sobre el DXF "
                    "(basuras, trasteros, CT, CGBT, bombas…) o selecciona su polilínea cerrada.", warning=True)
        return None
    dlg = QtWidgets.QDialog(mw)
    dlg.setWindowTitle("RedAire · Datos de los locales")
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel("Elige el tipo de cada local y rellena sus datos: el caudal sale del CTE DB-HS 3 "
                            "(basuras, trasteros) o del calor que hay que sacar (CT, cuadros, bombas); "
                            "a la derecha, el caudal, la admisión y el riesgo especial del DB-SI al momento. "
                            "Sala de reuniones y gimnasio: escribe las personas (sillas, aforo del proyecto; en blanco "
                            "se toma la ocupación del DB-SI, que suele salir muy alta) y marca «Recuperador» si va "
                            "con recuperador; sin marcar, impulsor y extractor. Trasteros: cómo se ventilan y la "
                            "separación de las aberturas de paso (1,5 m). Escalera protegida o vestíbulo: ventanas "
                            "(≥ 1 m²), conductos (50 cm²/m³) o presión diferencial.")
    info.setWordWrap(True)
    info.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    lay.addWidget(info)
    t = QtWidgets.QTableWidget(len(rs), len(COLS) + len(OUT_COLS))
    t.setHorizontalHeaderLabels([c[1] for c in COLS] + OUT_COLS)
    t.setVerticalHeaderLabels([o.Label for o in rs])
    from .ambientes import QtCore_checked
    from .qt import QtCore

    def read_row(i):
        o = rs[i]
        vals = {}
        for j, (p, _, typ) in enumerate(COLS):
            if typ in ("kind", "trafo", "comp", "smoke", "vtra"):
                txt = t.cellWidget(i, j).currentText()
                vals[p] = LABEL_KIND.get(txt, txt) if typ == "kind" else txt
            elif typ is bool:
                vals[p] = t.item(i, j).checkState() == QtCore_checked(True)
            else:
                try:
                    vals[p] = typ(float(t.item(i, j).text().replace(",", ".") or 0))
                except (ValueError, AttributeError):
                    vals[p] = getattr(o, p)
        return vals

    def refresh(i):
        v = read_row(i)
        r = room_data(rs[i])
        r.kind, r.height, r.natural = v["Tipo"], v["Altura"], v["VentilacionNatural"]
        r.area = v["SuperficieUtil"] or float(rs[i].Area or 0)
        r.kva, r.n_trafos, r.trafo_kind = v["PotenciaTrafoKVA"], max(v["NumTrafos"], 1), v["TipoTrafo"]
        r.heat_w, r.air_m3h, r.ach = v["CalorW"], v["AireFabricante"], v["Renovaciones"]
        r.comb_m3h = v["AireCombustion"]
        r.company = "" if v["Compania"] == "-" else v["Compania"]
        r.losses_kw = v["PerdidasKW"]
        r.people, r.power_kw = v["Personas"], v["PotenciaKW"]
        r.recovery = v["Tipo"] in L.RECOVERY_KINDS and v["ConRecuperador"]
        r.smoke_mode = "" if v["ProteccionHumo"] == "sin decir" else v["ProteccionHumo"]
        r.window_m2, r.vol_m3, r.duct_cm2 = v["VentanasM2"], v["VolumenM3"], v["ConductoCm2"]
        r.duct_ratio, r.vent_trasteros, r.sep_paso_mm = v["ConductoRelacion"], v["VentilacionTrasteros"], v["SeparacionPaso"]
        for k, txt in enumerate(summary_row(r)):
            it = QtWidgets.QTableWidgetItem(txt)
            it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
            if txt.startswith("PENDIENTE"):
                it.setForeground(QtGui_color("#b06000"))
            elif "NO CUMPLE" in txt or "ESTIMADA" in txt:
                it.setForeground(QtGui_color("#d62828"))
            t.setItem(i, len(COLS) + k, it)

    for i, o in enumerate(rs):
        for j, (p, _, typ) in enumerate(COLS):
            if typ in ("kind", "trafo", "comp", "smoke", "vtra"):
                cb = QtWidgets.QComboBox()
                cb.addItems(list(KIND_LABELS.values()) if typ == "kind" else COL_CHOICES[typ])
                cb.setCurrentText(str(getattr(o, p)))
                cb.currentIndexChanged.connect(lambda _x, i=i: refresh(i))
                t.setCellWidget(i, j, cb)
                continue
            val = getattr(o, p)
            it = QtWidgets.QTableWidgetItem("" if typ is bool else f"{float(val or 0):g}")
            if typ is bool:
                it.setCheckState(QtCore_checked(bool(val)))
            t.setItem(i, j, it)
        refresh(i)
    t.cellChanged.connect(lambda i, j: refresh(i) if j < len(COLS) else None)
    if focus is not None and focus in rs:
        t.selectRow(rs.index(focus))
    lay.addWidget(t)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, "RedAire_RoomSetup")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    dlg.resize(1200, 170 + 30 * len(rs))
    ok = dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()
    if not ok:
        return None
    out = {}
    for i, o in enumerate(rs):
        v = read_row(i)
        v["Tipo"] = KIND_LABELS.get(v["Tipo"], v["Tipo"])
        out[o.Name] = v
    apply_rows(doc, out)
    try:
        from . import guide_panel
        guide_panel.mark(doc, "locales_datos")
    except Exception:
        pass
    nxt = next_hint(doc)
    App.Console.PrintMessage("RedAire: " + nxt + "\n")
    try:
        mw.statusBar().showMessage("RedAire: " + nxt, 15000)
    except Exception:
        pass
    return out


def next_hint(doc) -> str:
    """Siguiente paso tras los datos, en una frase: natural → V60 en el muro; con extractor → extractor y rejillas."""
    rs = rooms(doc)
    rec = [r.Label for r in rs if uses_recovery(r)]
    pair = [r.Label for r in rs if fan_pair(r)]
    nat = [r.Label for r in rs if r.VentilacionNatural and kind_of(r) not in L.RECOVERY_KINDS]
    mec = [r.Label for r in rs if not r.VentilacionNatural and kind_of(r) not in L.RECOVERY_KINDS]
    parts = []
    if rec:
        parts.append(f"con recuperador ({', '.join(rec)}): «Recuperador de calor», sus redes de impulsión y "
                     "extracción hasta el local y las rejillas de cada una dentro")
    if pair:
        parts.append(f"con impulsor y extractor ({', '.join(pair)}): «Ventilador» dos veces (el cuadro pregunta "
                     "extractor o impulsor), el conducto de cada uno hasta el local, rejillas de impulsión y "
                     "rejillas de extracción dentro")
    if mec:
        parts.append(f"con extractor ({', '.join(mec)}): coloca el extractor, dibuja su conducto y pon una rejilla "
                     "dentro de cada local")
    if nat:
        parts.append(f"ventilación natural ({', '.join(nat)}): «Rejillas de ventilación del local», elige V60 (pared interior) o 210-TA / 25-H (fachada) y clic en su muro")
    return "Siguiente: " + "; ".join(parts) + ". Al final, «Informe y comprobación CTE»." if parts else \
        "Siguiente: «Local» (R, 9) para dibujar cada cuarto."


def QtGui_color(hexcol):
    from .qt import QtGui
    return QtGui.QBrush(QtGui.QColor(hexcol))


# ------------------------------------------------------------------ lo dibujado dentro de cada local
def _terminals(doc):
    """[(objeto terminal o None, nombre, sistema, (x, y, z), q, Ak cm², red)] de las redes calculadas."""
    from .ambientes import _ak
    by_label = {o.Label: o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"}
    out = []
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        sysk = getattr(n, "TipoRed", "") or net.settings.system
        for tm in res.terminals.values():
            nd = net.nodes.get(tm.node) if hasattr(net.nodes, "get") else None
            if nd is None:
                continue
            out.append((by_label.get(tm.name), tm.name, sysk, tuple(nd.xyz), float(tm.q or 0.0), _ak(tm), n))
    return out


def _edge_dist(pl, x, y) -> float:
    d = float("inf")
    for (ax, ay), (bx, by) in zip(pl, pl[1:] + pl[:1]):
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / ((dx * dx + dy * dy) or 1.0)))
        d = min(d, math.hypot(x - ax - t * dx, y - ay - t * dy))
    return d


def _in_room(doc, room, xyz, wall: float = 0.0) -> bool:
    """¿El punto está en el local? Con ``wall`` (mm), también en su muro (rejillas de paso en la pared)."""
    z0 = float(room.Puntos[0].z) - 10.0
    if not z0 <= xyz[2] <= z0 + _height_mm(doc, room) + 600.0:
        return False
    pl = poly(room)
    return point_in_poly((xyz[0], xyz[1]), pl) or (wall > 0 and _edge_dist(pl, xyz[0], xyz[1]) <= wall)


def _naturals(doc):
    return [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_NaturalOpening"]


def contents(doc):
    """{local: dict(ext=[...], sup=[...], nat=[objetos], nets=set)} de lo dibujado dentro de cada local."""
    terms = _terminals(doc)
    nats = _naturals(doc)
    out = {}
    for r in rooms(doc):
        if len(r.Puntos) < 3:
            continue
        ext = [t for t in terms if t[2] in ("extraccion", "retorno") and _in_room(doc, r, t[3])]
        imp = [t for t in terms if t[2] == "impulsion" and _in_room(doc, r, t[3])]
        sup = [t for t in terms if t[2] not in ("extraccion", "retorno", "impulsion") and _in_room(doc, r, t[3])]
        nat = [o for o in nats if _in_room(doc, r, tuple(o.Placement.Base), WALL_MM)]
        out[r.Name] = dict(room=r, ext=ext, sup=sup, imp=imp, nat=nat, nets={t[6].Name for t in ext})
    return out


def distribute(doc) -> dict:
    """Caudal exigido de cada local en sus rejillas de extracción (una medida para todas: tabla 4.1) y en sus
    rejillas de admisión natural. Devuelve {local: (n extracción, m³/h cada una, n admisión, exigido m³/h)}."""
    from .ambientes import _same_size, _size_naturals
    from .commands import auto_calculate
    if not any(objects.proxy_type(n) == "RedAire_Network" and n.Name in objects.RESULTS for n in doc.Objects):
        auto_calculate(doc, show=False)
    out = {}
    for name, c in contents(doc).items():
        r = c["room"]
        nd = L.requirement(room_data(r))
        if nd.q_m3h is None:
            size_v60(room_data(r), c["nat"])               # CT natural: rejillas por la fórmula, sin caudal
            out[r.Label] = (len(c["ext"]), 0.0, len(c["nat"]), None if nd.grille_m2 is None else 0.0)
            continue
        ext = [t[0] for t in c["ext"] if t[0] is not None]
        each = math.ceil(nd.q_m3h / len(ext) / 10.0) * 10.0 if ext else 0.0
        for o in ext:
            o.Caudal = each
        if ext:
            _same_size(ext, each)
        imp = [t[0] for t in c.get("imp", []) if t[0] is not None]
        if nd.supply_m3h is not None and imp:              # recuperador: impulsión = extracción
            e2 = math.ceil(nd.supply_m3h / len(imp) / 10.0) * 10.0
            for o in imp:
                o.Caudal = e2
            _same_size(imp, e2)
        size_v60(room_data(r), c["nat"])
        tas = [o for o in c["nat"] if getattr(o, "ModeloRejilla", "") == "KOOLAIR 210-TA"]
        if tas and not c["sup"]:
            _size_naturals(tas, math.ceil(nd.q_m3h / len(tas) / 10.0) * 10.0)
        out[r.Label] = (len(ext), each, len(c["nat"]), nd.q_m3h)
    if out:
        doc.recompute()
        auto_calculate(doc, show=False)
        from . import guide_panel
        guide_panel.mark(doc, "repartido")
    return out


def size_v60(rd: L.Room, nats) -> None:
    """Medida de las V60 sin medida del local: los cm² de cada hueco (inferior y superior) repartidos entre las que
    hay en esa posición."""
    needs = L.v60_need(rd)
    for pos, need in needs.items():
        group = [o for o in nats if getattr(o, "ModeloRejilla", "") in L.WALL_GRILLES
                 and getattr(o, "Posicion", "") == pos]
        free = [o for o in group if not (getattr(o, "Medida", "") or "").strip()]
        if not free:
            continue
        for model in {getattr(o, "ModeloRejilla", "") for o in free}:
            sel = L.grille_select(model, need / len(group))
            if sel is None:
                continue
            n, size, _ak = sel
            if n > 1:
                App.Console.PrintWarning(f"RedAire: {rd.name}: hace falta más de una {model} por hueco {pos} ({n} × "
                                         f"{size}): añade rejillas en esa posición.\n")
            for o in free:
                if getattr(o, "ModeloRejilla", "") == model:
                    o.Medida = size
                    o.touch() if hasattr(o, "touch") else None


@objects.undoable("Repartir caudal de los locales")
def run_distribute(doc):
    import FreeCADGui as Gui
    if not rooms(doc):
        _wt_message(Gui.getMainWindow(), "RedAire · Repartir caudal",
                    "No hay locales. Siguiente: «Local» (R, 9) para dibujar cada cuarto.", "RedAire_RoomDistribute",
                    warning=True)
        return {}
    out = distribute(doc)
    lines = []
    for k, (ne, q, nn, qt) in out.items():
        if qt is None:
            lines.append(f"{k}: PENDIENTE (faltan datos del local: «Datos de los locales»)")
        elif ne == 0:
            lines.append(f"{k}: sin rejillas de extracción dentro ({qt:.0f} m³/h exigidos): ponlas con «Rejilla»")
        else:
            lines.append(f"{k}: {ne} rejilla(s) × {q:.0f} m³/h (exigido {qt:.0f} m³/h)"
                         + (f"; {nn} rejilla(s) de admisión natural" if nn else ""))
    lines.append("\nSiguiente: «Comprobar CTE» de los locales.")
    _wt_message(Gui.getMainWindow(), "RedAire · Repartir caudal", "\n".join(lines), "RedAire_RoomDistribute")
    return out


# ------------------------------------------------------------------ comprobación
def _crossings(doc, room, fire_risk):
    """(cruces de conductos con las paredes del local, compuertas cortafuegos junto a ellos)."""
    from ..core import fire
    from .fire_tool import NEAR_MM, _ducts, _existing
    pl = poly(room) + [poly(room)[0]]
    z0 = float(room.Puntos[0].z) - 5.0
    cs = fire.crossings(_ducts(doc), [(f"local {room.Label}", pl, z0, z0 + _height_mm(doc, room),
                                       f"EI {fire_risk.ei_min}")], [])
    have = [o.Placement.Base for o in _existing(doc)]
    ok = sum(1 for c in cs if any((App.Vector(*c.point) - h).Length <= NEAR_MM for h in have))
    return len(cs), ok


def check_all(doc):
    """[core.locales.Check] de cada local con lo dibujado."""
    out = []
    for name, c in contents(doc).items():
        r = c["room"]
        rd = room_data(r)
        nd = L.requirement(rd)
        q_ext = sum(t[4] for t in c["ext"])
        adm = sum((t[5] or 0.0) for t in c["sup"])
        for o in c["nat"]:
            a = o.Proxy.area(o)
            adm += (a or 0.0) * 1e4
        nets = [n for n in doc.Objects if n.Name in c["nets"]]
        shared = False
        for n in nets:
            net, res = objects.RESULTS[n.Name]
            for tid_, tm in res.terminals.items():
                if getattr(net.terminals.get(tid_), "kind", "") == "salida exterior":
                    continue                     # la boca de expulsión en cubierta es la descarga, no otro local
                nd_ = net.nodes.get(tm.node) if hasattr(net.nodes, "get") else None
                if nd_ is not None and not _in_room(doc, r, nd_.xyz):
                    shared = True
        has_fan = any(getattr(getattr(n, "Proxy", None), "_source_obj", None) is not None for n in nets)
        crossings = dampers = None
        if nd.fire is not None and nd.fire.special:
            crossings, dampers = _crossings(doc, r, nd.fire)
        ck = L.check(r.Label, rd, q_ext, adm, shared, len(c["ext"]), len(c["sup"]) + len(c["nat"]),
                     crossings, dampers or 0, has_fan, q_sup=sum(t[4] for t in c.get("imp", [])),
                     n_sup=len(c.get("imp", [])))
        su, ar = float(getattr(r, "SuperficieUtil", 0) or 0), float(r.Area or 0)
        ck.items.insert(1, ("Superficie", "NOTA", (f"útil {su:.1f} m² escrita a mano; contorno {ar:.1f} m²"
                                                    + (" (difieren más de un 15 %: revísala)" if ar and abs(su / ar - 1) > 0.15 else ""))
                            if su > 0 else f"{ar:.1f} m² del contorno dibujado (cara interior de los muros)", "RedAire"))
        for w in L.contour_warnings(poly(r)):
            ck.items.append(("Contorno del local", "NOTA" if "estrecho" in w else "PENDIENTE", w, "RedAire"))
        nn = L.natural_openings_need(rd)
        if nn is not None and rd.kind not in ("escalera_protegida", "vestibulo"):   # esas: _guia_items
            need, how, src = nn
            have = {}
            for o in c["nat"]:
                have.setdefault(getattr(o, "Posicion", "inferior"), []).append((o.Proxy.area(o) or 0.0) * 1e4)
            for pos in ("inferior", "superior"):
                a = sum(have.get(pos, []))
                stt = "PENDIENTE" if not have.get(pos) else ("CUMPLE" if a >= need * 0.999 else "NO CUMPLE")
                ck.items.append((f"Ventilación natural {pos}", stt,
                                 f"{a:.0f} cm² frente a {need:.0f} cm² ({how})" if have.get(pos) else
                                 f"pon la rejilla {pos} ({L.natural_grilles_text(rd)})", src))
            ext_ = [o for o in c["nat"] if getattr(o, "ModeloRejilla", "") in (L.TA210, L.H25, L.H25MI)]
            if ext_ and nd.fire is not None and nd.fire.special:
                ck.items.append(("Rejillas de fachada", "NOTA",
                                 f"{len(ext_)} rejilla(s) 210-TA / 25-H: no son intumescentes; solo en el muro exterior "
                                 f"(fachada), nunca en la pared {nd.fire.walls} con la zona común (ahí, V60)",
                                 L.SRC_SI))
            v60 = [o for o in c["nat"] if getattr(o, "ModeloRejilla", "") == L.V60]
            if v60 and nd.fire is not None and nd.fire.special:
                ok = nd.fire.ei_min <= L.V60_EI
                ck.items.append(("Rejillas intumescentes", "CUMPLE" if ok else "NO CUMPLE",
                                 f"V60 EI {L.V60_EI} en pared EI {nd.fire.ei_min}", L.SRC_V60))
        _guia_items(doc, r, rd, c, ck)
        ck.extra = _memory_extra(doc, r, c, nets, adm)
        out.append(ck)
    return out


def _vents(r, c):
    """[core.zonas_hs3.Vent] de las rejillas en los muros del local, con su cota sobre el suelo del local."""
    from ..core import zonas_hs3 as zh
    z0 = float(r.Puntos[0].z)
    out = []
    for o in c["nat"]:
        b = o.Placement.Base
        a = o.Proxy.area(o)
        out.append(zh.Vent(o.Label, b.x, b.y, b.z - z0, float(getattr(o.Alto, "Value", o.Alto) or 0.0),
                           str(getattr(o, "Posicion", "inferior") or "inferior"), a * 1e4 if a is not None else None))
    return out


def _guia_items(doc, r, rd, c, ck) -> None:
    """Partidas de la guía de ventilación del Ayto. de Madrid (2026): 15 m y aberturas de paso en residuos y
    trasteros (HS 3 3.1.2 y 3.1.3) y protección frente al humo de escaleras protegidas y vestíbulos (DB-SI)."""
    from ..core import zonas_hs3 as zh
    if rd.kind in ("basuras", "trasteros"):
        ck.items += zh.residuos_trasteros(rd.kind, rd.natural, poly(r), _vents(r, c),
                                          [t[3][:2] for t in c["ext"]], [t[3][:2] for t in c["sup"]],
                                          rd.vent_trasteros or zh.VENT_TRASTEROS[0], rd.sep_paso_mm)
    elif rd.kind in zh.SMOKE_KINDS:
        ck.items += zh.smoke(rd.smoke_mode, rd.smoke_volume(), rd.window_m2, rd.duct_cm2, rd.duct_ratio,
                             _vents(r, c))


def _memory_extra(doc, r, c, nets, adm_cm2) -> dict:
    """Datos del local para la memoria: planta, superficie, extractor, rejillas y aberturas de aporte."""
    fans = []
    for n in nets:
        res = objects.RESULTS[n.Name][1]
        fs = getattr(res, "fan_selection", None)
        src = getattr(getattr(n, "Proxy", None), "_source_obj", None)
        model = (getattr(fs, "model", "") if fs is not None else "") or getattr(src, "ModeloVentilador", "") or ""
        fam = getattr(fs, "family", "") if fs is not None else ""
        st = getattr(fs, "setting", "") if fs is not None else ""
        fans.append(" ".join(x for x in (fam, model, st) if x).strip() or (src.Label if src is not None else n.Label))
    groups: dict = {}
    for t in c["ext"]:
        o = t[0]
        key = (getattr(o, "Modelo", "") or "rejilla", getattr(o, "Medida", "") or "") if o is not None else (t[1], "")
        groups[key] = groups.get(key, 0) + 1
    grilles = ", ".join(f"{n} × {m} {d}".strip() for (m, d), n in groups.items())
    nat = ", ".join(f"{getattr(o, 'ModeloRejilla', '')} {getattr(o, 'Medida', '')}".strip() for o in c["nat"])
    sup = ", ".join(t[1] for t in c["sup"])
    return dict(planta=getattr(r, "Planta", ""), fans="; ".join(dict.fromkeys(fans)) or "-", grilles=grilles or "-",
                admission=", ".join(x for x in (nat, sup) if x) or "-", adm_cm2=adm_cm2)


COLOR = {"CUMPLE": "#2a9d4b", "NO CUMPLE": "#d62828", "PENDIENTE": "#e9a01a", "NOTA": "#555"}


def report_html(doc, checks, path=None) -> str:
    import tempfile
    if path is None:
        folder = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else tempfile.gettempdir()
        path = os.path.join(folder, f"{doc.Label}_zonas_comunes_CTE.html")
    e = html.escape
    parts = [f"<!doctype html><meta charset='utf-8'><title>{e(doc.Label)} · zonas comunes</title>",
             "<style>body{font-family:sans-serif;margin:24px}table{border-collapse:collapse;width:100%}"
             "td,th{border:1px solid #ccc;padding:4px 6px;font-size:13px;vertical-align:top}th{background:#eef}"
             "</style>", f"<h1>{e(doc.Label)} · Ventilación de zonas comunes: informe y criterio aplicado</h1>",
             f"<p>Criterio principal: {e(L.SRC_T22)} y {e(L.SRC_HS31)}. Riesgo especial: {e(L.SRC_SI)}. "
             f"Ruido: {e(L.SRC_HR)}. Las filas «NOTA» informan y no cambian el resultado.</p>"]
    parts.append("<h2>Resumen (para la memoria)</h2><table><tr><th>Local</th><th>Planta</th><th>Tipo</th>"
                 "<th>Superficie</th><th>Criterio y norma</th><th>Caudal exigido</th><th>Caudal de proyecto</th>"
                 "<th>Extractor</th><th>Rejillas de extracción</th><th>Aporte (exigido / proyecto)</th>"
                 "<th>Riesgo especial (DB-SI)</th><th>Estado</th></tr>")
    for c in checks:
        nd, x = c.need, getattr(c, "extra", {}) or {}
        f = nd.fire
        risk = (f"{f.level}: {f.walls}, puertas {f.doors}" if f and f.special else
                ("PENDIENTE" if f and f.level == "PENDIENTE" else "no"))
        q = (f"{nd.q_m3h:.0f} m³/h" if nd.q_m3h is not None else
             (f"natural: 2 × {nd.grille_m2:.2f} m²" if nd.grille_m2 is not None else "PENDIENTE"))
        adm = (f"{nd.adm_cm2:.0f} / {x.get('adm_cm2', 0):.0f} cm²" if nd.adm_cm2 else "-")
        parts.append(f"<tr><td>{e(c.room)}</td><td>{e(x.get('planta', ''))}</td>"
                     f"<td>{e(L.TYPES.get(c.kind, L.TYPES['generico'])[0])}</td><td>{c.need_area:.1f} m²</td>"
                     f"<td>{e(nd.how)}<br><small>{e(nd.cte)}</small></td><td>{e(q)}</td>"
                     f"<td>{c.q_ext:.0f} m³/h</td><td>{e(x.get('fans', '-'))}</td><td>{e(x.get('grilles', '-'))}</td>"
                     f"<td>{e(adm)}<br><small>{e(x.get('admission', '-'))}</small></td><td>{e(risk)}</td>"
                     f"<td style='color:{COLOR[c.status]};font-weight:bold'>{c.status}</td></tr>")
    parts.append("</table><h2>Detalle por local</h2>")
    for c in checks:
        st = c.status
        nd = c.need
        q = (f"{nd.q_m3h:.0f} m³/h" if nd.q_m3h is not None else
             (f"2 rejillas de {nd.grille_m2:.2f} m²" if nd.grille_m2 is not None else "PENDIENTE"))
        parts.append(f"<h2>{e(c.room)} — <span style='color:{COLOR[st]}'>{st}</span></h2>"
                     f"<p>{e(L.TYPES.get(c.kind, L.TYPES['generico'])[0])} · exigido {e(q)}"
                     + (f" ({e(nd.how)})" if nd.how else "") + "</p>")
        parts.append("<table><tr><th>Comprobación</th><th>Estado</th><th>Detalle</th><th>Fuente</th></tr>")
        for what, s, det, src in c.items:
            parts.append(f"<tr><td>{e(what)}</td><td style='color:{COLOR.get(s, '#000')};font-weight:bold'>{s}</td>"
                         f"<td>{e(det)}</td><td>{e(src)}</td></tr>")
        parts.append("</table>")
        if nd.notes:
            parts.append("<ul>" + "".join(f"<li>{e(n)}</li>" for n in nd.notes) + "</ul>")
        parts.append("<p style='font-size:12px;color:#555'>Fuentes del caudal: " + e("; ".join(nd.sources)) + "</p>")
    from .riser_tool import roof_verticals
    from ..core import riser as rcore
    vs = roof_verticals(doc)
    if vs:
        parts.append("<h2>Verticales hasta cubierta</h2><table><tr><th>Vertical</th><th>Del pie a la boca</th>"
                     "<th>Forjados que cruza</th><th>Boca</th></tr>")
        for v in vs:
            z = sorted(p_.Point.z for p_ in (v.Shape.Vertexes if hasattr(v.Shape, "Vertexes") else []))
            tramo = f"{z[0]:.0f} → {z[-1]:.0f} mm" if z else "-"
            up = (z[-1] - float(v.CotaCubierta)) if z else 0.0
            org = str(getattr(v, "Origen", "") or "")
            est = " (cubierta SIN plano: cota estimada, VERIFICAR)" if getattr(v, "CubiertaEstimada", False) else ""
            parts.append(f"<tr><td>{e(v.Label)}{e(' desde ' + org if org else '')}</td><td>{e(tramo + est)}</td><td>{e(v.Forjados)}: patinillo EI, conducto "
                         f"EI t (i↔o) o compuerta en cada uno</td><td>{up:.0f} mm sobre la cubierta"
                         f"{' transitable' if v.CubiertaTransitable else ''}; ≥ 3 m de tomas, ventanas y puertas"
                         "</td></tr>")
        parts.append(f"</table><p style='font-size:12px;color:#555'>{e(rcore.SRC_ROOF)}; {e(rcore.SRC_SHAFT)}</p>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts))
    return path


def run_check(doc):
    """Botón Comprobar CTE de los locales: informe HTML y lo abre."""
    import FreeCADGui as Gui
    from .qt import QtCore, QtGui
    if not rooms(doc):
        _wt_message(Gui.getMainWindow(), "RedAire · Comprobar CTE",
                    "No hay locales que comprobar. Siguiente: «Local» (R, 9).", "RedAire_RoomCheck", warning=True)
        return []
    objects.begin(doc, "Repartir caudal de los locales")
    try:
        distribute(doc)                          # el informe reparte y calcula antes: un paso menos para el técnico
    finally:
        objects.end(doc)
    checks = check_all(doc)
    path = report_html(doc, checks)
    try:
        from . import guide_panel
        guide_panel.mark(doc, "informe_locales")
    except Exception:
        pass
    try:
        from . import guide_panel
        guide_panel.mark(doc, "comprobado")
    except Exception:
        pass
    QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))
    return checks


def sector_walls(doc):
    """Muros de sector de los locales de riesgo especial para «Compuertas cortafuegos»:
    [(capa, polilínea, z0, z1, resistencia)]."""
    out = []
    for r in rooms(doc):
        if len(r.Puntos) < 3:
            continue
        f = L.fire_risk(room_data(r))
        if f.special:
            z0 = float(r.Puntos[0].z) - 5.0
            out.append((f"local {r.Label}", poly(r) + [poly(r)[0]], z0, z0 + _height_mm(doc, r), f"EI {f.ei_min}"))
    return out


def room_at(doc, x: float, y: float, tol: float = 600.0, z: float = None):
    """Local que contiene el punto (o el más cercano a menos de ``tol`` mm de su contorno, al pinchar el muro).
    Con ``z`` (cota de la planta activa), solo los locales de esa planta: los trasteros de dos sótanos suelen
    estar uno encima del otro y, sin la cota, se cogería el primero del documento."""
    best, dmin = None, tol
    for r in rooms(doc):
        if len(r.Puntos) < 3:
            continue
        if z is not None:
            z0 = float(r.Puntos[0].z) - 10.0
            if not z0 <= z <= z0 + _height_mm(doc, r) + 600.0:
                continue
        pl = poly(r)
        if point_in_poly((x, y), pl):
            return r
        d = _edge_dist(pl, x, y)
        if d < dmin:
            best, dmin = r, d
    return best


def wall_point(room, x: float, y: float, segments=()):
    """El muro es el lado del contorno del local más cercano al clic. Devuelve (x, y, ángulo en planta, espesor):
    el punto centrado en el espesor del muro si el DXF tiene su cara exterior (línea paralela a menos de 40 cm);
    si no, en la cara interior y espesor None."""
    pl = poly(room)
    best = None
    for (ax, ay), (bx, by) in zip(pl, pl[1:] + pl[:1]):
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / ((dx * dx + dy * dy) or 1.0)))
        px, py = ax + t * dx, ay + t * dy
        d = math.hypot(x - px, y - py)
        if best is None or d < best[0]:
            best = (d, px, py, math.degrees(math.atan2(dy, dx)), (ax, ay), (bx, by))
    _, px, py, ang, a, b = best
    cx, cy = sum(p[0] for p in pl) / len(pl), sum(p[1] for p in pl) / len(pl)
    e = L.wall_thickness(a, b, (cx, cy), (px, py), segments) if segments else None
    if e:
        ux, uy = (b[0] - a[0]), (b[1] - a[1])
        n = math.hypot(ux, uy) or 1.0
        nx, ny = -uy / n, ux / n
        if (cx - a[0]) * nx + (cy - a[1]) * ny > 0:
            nx, ny = -nx, -ny
        px, py = px + nx * e / 2, py + ny * e / 2
    return px, py, ang, e


def dxf_segments(doc, room):
    """Segmentos [((x, y), (x, y))] del DXF de la planta del local (todas sus capas visibles)."""
    try:
        from .clash_tool import floor_layers
        fls, _ = floor_layers(doc)
    except Exception:
        return []
    z = float(room.Puntos[0].z)
    out = []
    for f, layers, cota, ceiling in fls:
        if not (cota - 10.0 <= z <= ceiling):
            continue
        for pls in layers.values():
            for pl in pls:
                out += [((p[0], p[1]), (q[0], q[1])) for p, q in zip(pl, pl[1:])]
    return out


def make_v60_pair(doc, x: float, y: float, segments=None, model: str = L.V60, z: float = None):
    """Ventilación natural del local en el punto pinchado (en su muro): rejilla intumescente V60 inferior (a 30 cm
    del suelo) y superior (a 30 cm del techo), con su medida por los cm² exigidos. Pone el local en ventilación
    natural. Con ``z`` (planta activa), solo los locales de esa planta. Devuelve (local, [rejillas], espesor del muro
    en mm o None) o (None, [], None)."""
    r = room_at(doc, x, y, z=z)
    if r is None:
        return None, [], None
    mech = bool(contents(doc).get(r.Name, {}).get("ext"))     # con rejillas de extracción: solo la admisión
    if not mech and not r.VentilacionNatural:
        r.VentilacionNatural = True
        r.Proxy.execute(r)
    x, y, ang, e = wall_point(r, x, y, dxf_segments(doc, r) if segments is None else segments)
    z0 = float(r.Puntos[0].z) - 5.0
    h = _height_mm(doc, r)
    made = []
    spots = (("inferior", z0 + 300.0),) if mech else (("inferior", z0 + 300.0), ("superior", z0 + h - 300.0))
    for pos, z in spots:
        o = objects.make_natural_opening(App.Vector(x, y, z), doc)
        o.Giro = ang
        o.ModeloRejilla = model
        o.Posicion = pos
        short = {L.V60: "V60", L.TA210: "TA", L.H25: "25H", L.H25MI: "25HMI"}.get(model, "R")
        o.Label = f"{short}-{'I' if pos == 'inferior' else 'S'}"
        made.append(o)
    size_v60(room_data(r), [o for o in _naturals(doc) if _in_room(doc, r, tuple(o.Placement.Base), WALL_MM)
                            and o not in made] + made)
    for o in made:
        o.Proxy.execute(o)
    doc.recompute()
    return r, made, e


def v60_message(r, made, e) -> str:
    """Lo que ha hecho «Ventilación natural (V60)» y el siguiente paso, para el técnico."""
    txt = f"{r.Label}: " + ", ".join(f"{o.Label} {o.Medida}" for o in made) + "."
    txt += (f" Centradas en el muro de {e:.0f} mm (cara exterior leída del DXF)." if e else
            " No encuentro la cara exterior del muro en el DXF a menos de 40 cm: quedan en la cara interior; "
            "muévelas si hace falta.")
    nn = L.natural_openings_need(room_data(r))
    if nn:
        txt += f" Ventilación natural: {nn[0]:.0f} cm² abajo y arriba ({nn[1]})."
    elif len(made) == 1:
        txt += (f" El local tiene extractor: solo la admisión abajo, {L.v60_need(room_data(r)).get('inferior', 0):.0f}"
                " cm² (4·q, HS 3 tabla 4.1).")
    return txt + " Siguiente: otro local, o «Informe y comprobación CTE de los locales»."


# ------------------------------------------------------------------ recuperador de un local (reuniones, gimnasio)
def recovery_rooms(doc):
    """[(local, planta)] de los locales que van con recuperador (sala de reuniones, gimnasio)."""
    from . import floors as fl
    out = []
    for r in rooms(doc):
        pts = list(getattr(r, "Puntos", []) or [])
        if uses_recovery(r) and pts:
            out.append((r, fl.floor_for_z(doc, float(pts[0].z))))
    return out


def recovery_hint(doc, room) -> str:
    """Recuadro antes del clic: caudal del local y lo que pide el RITE."""
    n = L.requirement(room_data(room))
    q = float(n.q_m3h or 0.0)
    must = q > L.RECOVERY_Q
    return (f"Recuperador de {room.Label}: {q:.0f} m³/h de impulsión y de extracción. "
            + ("Expulsa más de 0,28 m³/s (1008 m³/h): recuperación obligatoria (RITE IT 1.2.4.5.2.1)"
               if must else "Expulsa menos de 0,28 m³/s: la recuperación no es obligatoria, pero el local va con "
               "recuperador por criterio de proyecto")
            + "; la unidad cumple el diseño ecológico, Reglamento (UE) 1253/2014, eficiencia ≥ 73 % (IT 1.2.4.5.2.2). "
            "Clic donde va el equipo (falso techo del local o cuarto contiguo).")


# ------------------------------------------------------------------ extractor de un local (guiado)
def extractor_rooms(doc):
    """[(local, planta)] de los locales con extracción mecánica (ni naturales ni con recuperador)."""
    from . import floors as fl
    out = []
    for r in rooms(doc):
        pts = list(getattr(r, "Puntos", []) or [])
        if not r.VentilacionNatural and not uses_recovery(r) and pts:
            out.append((r, fl.floor_for_z(doc, float(pts[0].z))))
    return out


def extractor_hint(doc, room, family: str = "", role: str = "extractor") -> str:
    """Recuadro antes del clic: caudal exigido, serie propuesta y dónde se pone."""
    n = L.requirement(room_data(room))
    q = float(n.q_m3h or 0.0)
    fam, _m, why = L.suggest_fan(kind_of(room), q)
    if fan_pair(room):
        txt = (f"{'Impulsor' if role == 'impulsor' else 'Extractor'} de {room.Label}: {q:.0f} m³/h ({n.how}); "
               f"la impulsión y la extracción llevan el mismo caudal. Propuesto {why}.")
        if q > L.RECOVERY_Q:
            txt += " ⚠ Expulsa más de 1008 m³/h: sin recuperador NO CUMPLE el RITE (IT 1.2.4.5.2)."
        if family and family != fam:
            txt += f" Has elegido {family}."
        return txt + (" Clic donde va el impulsor (toma de aire exterior en fachada o patio): lo que dibujes desde "
                      "él es impulsión." if role == "impulsor" else
                      " Clic donde va el extractor: lo que dibujes desde él es extracción.")
    txt = f"Extractor de {room.Label}: {q:.0f} m³/h exigidos ({n.cte or n.how}). Propuesto {why}."
    if family and family != fam:
        txt += f" Has elegido {family}."
    if kind_of(room) == "basuras":
        txt += " Almacén de residuos: conducto y extractor exclusivos y expulsión en cubierta (HS 3, 3.1.2)."
    return txt + " Clic donde va el extractor (junto al local, en el patinillo o en cubierta)."


def make_extractor(doc, room, xyz, family: str = "", role: str = "extractor"):
    """Extractor del local: rol extractor (lo que se dibuje desde él es extracción), su serie y el local. Con
    ``role="impulsor"`` (sala de reuniones o gimnasio sin recuperador), el impulsor: lo que se dibuje desde él es
    impulsión."""
    from . import commands
    from .route_tool import save_circuit
    s = objects.make_source(App.Vector(*xyz), doc, role)
    s.Label = f"{'IM' if role == 'impulsor' else 'EX'}-{room.Label}"
    if role == "impulsor":
        save_circuit("impulsion")                      # en zonas comunes el impulsor da la impulsión del local
    s.addProperty("App::PropertyString", "Local", "Zonas comunes", "Local al que da servicio")
    s.Local = room.Label
    commands.apply_fan_setup(s, family or L.suggest_fan(kind_of(room), float(getattr(room, "CaudalExigido", 0)
                                                                              or 0))[0], "-", "")
    from . import riser_tool
    for v in (riser_tool.roof_verticals(doc) if role == "extractor" else []):   # su vertical: descarga
        top = v.Shape.Vertexes[-1].Point
        if getattr(v, "Origen", "") == room.Label and (abs(top.x - xyz[0]) > 1 or abs(top.y - xyz[1]) > 1
                                                      or abs(top.z - xyz[2]) > 1):
            riser_tool.ensure_outlet(doc, v)
    return s


def fans_of(doc, room, role: str = "extractor"):
    """Extractores (o impulsores) ya colocados para el local."""
    return [o for o in doc.Objects if getattr(o, "FuncionGaraje", "") == role
            and str(getattr(o, "Local", "")) == room.Label]


def start_extractor(doc):
    """Botón «Ventilador» en zonas comunes: pregunta el local y la serie, y pide el clic donde va."""
    import FreeCADGui as Gui
    from . import floors as fl
    from .floors import PickPoints
    from .qt import QtWidgets
    from .riser_tool import STATE, YELLOW
    from ..core import equipment as eq
    cand = extractor_rooms(doc)
    if not cand:
        _wt_message(Gui.getMainWindow(), "RedAire · Extractor",
                    "Ningún local va con extractor ni impulsor: los que hay son de ventilación natural o con "
                    "recuperador. "
                    + next_hint(doc), "RedAire_Source", warning=True)
        return None
    dlg = QtWidgets.QDialog(Gui.getMainWindow())
    dlg.setWindowTitle("RedAire · Extractor del local")
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel()
    info.setWordWrap(True)
    info.setStyleSheet(YELLOW)
    lay.addWidget(info)
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)
    cb = QtWidgets.QComboBox()
    def missing(r):
        """Lo que le falta al local: extractor, impulsor (solo sin recuperador) o nada."""
        if not fans_of(doc, r, "extractor"):
            return "extractor"
        return "impulsor" if fan_pair(r) and not fans_of(doc, r, "impulsor") else ""
    cand.sort(key=lambda t: not missing(t[0]))             # primero los que aún no tienen sus ventiladores
    cb.addItems([f"{r.Label} ({f.Label if f is not None else 'sin planta'})"
                 + ("" if missing(r) else " · ya tiene " + ("extractor e impulsor" if fan_pair(r) else "extractor"))
                 for r, f in cand])
    form.addRow("Local al que da servicio", cb)
    role = QtWidgets.QComboBox()
    role.addItems(["extractor", "impulsor"])
    role.setToolTip("Sala de reuniones o gimnasio sin recuperador: un extractor y un impulsor. El resto de locales, "
                    "solo extractor.")
    form.addRow("Qué colocas", role)
    fam = QtWidgets.QComboBox()
    fams = eq.fan_families("ventilador")
    fam.addItems(fams)
    form.addRow("Serie del extractor", fam)

    def pick_room(*_):
        r = cand[cb.currentIndex()][0]
        role.blockSignals(True)
        role.setCurrentText("impulsor" if missing(r) == "impulsor" else "extractor")
        role.setEnabled(fan_pair(r))
        role.blockSignals(False)
        f0 = L.suggest_fan(kind_of(r), float(L.requirement(room_data(r)).q_m3h or 0.0))[0]
        if f0 in fams:
            fam.blockSignals(True)
            fam.setCurrentIndex(fams.index(f0))
            fam.blockSignals(False)
        update()

    def update(*_):
        info.setText(extractor_hint(doc, cand[cb.currentIndex()][0], fam.currentText(), role.currentText()))

    cb.currentIndexChanged.connect(pick_room)
    fam.currentIndexChanged.connect(update)
    role.currentIndexChanged.connect(update)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, "RedAire_Source")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    pick_room()
    if not (dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()):
        return None
    room, f = cand[cb.currentIndex()]
    family = fam.currentText()
    what = role.currentText() if fan_pair(room) else "extractor"
    f = f or (fl.floors(doc)[0] if fl.floors(doc) else None)
    z = float(f.Cota) + float(getattr(f, "AlturaInstalacion", 2500.0) or 2500.0) if f is not None else 0.0
    if f is not None:
        fl.activate(f)
    bar = Gui.getMainWindow().statusBar()

    def done(pts):
        STATE["pick"] = None
        objects.begin(doc, what.capitalize())
        s = make_extractor(doc, room, (pts[0][0], pts[0][1], z), family, what)
        objects.end(doc)
        doc.recompute()
        try:
            from . import guide_panel
            guide_panel.refresh()
        except Exception:
            pass
        if what == "impulsor":
            msg = (f"{s.Label} ({family}) para {room.Label}. Siguiente: «Dibujar conducto» (R, T) desde su boca "
                   "(circuito impulsión) hasta el local y las rejillas dentro con «Colocar y conectar» (KOOLAIR 20-DH de partida).")
        else:
            msg = (f"{s.Label} ({family}) para {room.Label}. Siguiente: «Dibujar conducto» (R, T) desde su boca hasta "
                   f"el local y una rejilla dentro con «Colocar y conectar».")
            if fan_pair(room) and not fans_of(doc, room, "impulsor"):
                msg += " Luego, «Ventilador» otra vez para el impulsor."
        App.Console.PrintMessage("RedAire: " + msg + "\n")
        bar.showMessage("RedAire: " + msg, 20000)

    bar.showMessage(f"RedAire · {what.capitalize()} de {room.Label}: clic donde va (Esc cancela).")
    STATE["pick"] = PickPoints(Gui.ActiveDocument.ActiveView, 1, z, done,
                               lambda t: bar.showMessage(f"RedAire · {what.capitalize()}: " + t))
    return STATE["pick"]

