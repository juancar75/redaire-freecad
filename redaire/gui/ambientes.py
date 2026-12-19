# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambientes de proyecto: plantillas por tipo de instalación que dejan el proyecto preparado (circuito por
defecto, sección, datos que pide la normativa en cada planta) y añaden sus comprobaciones.

Ambientes: ventilación de garajes, de zonas comunes y de viviendas (VMC individual, gui/viviendas.py), y
climatización de oficinas, gimnasios, colegios, residencias y viviendas. Al entrar se elige primero el uso del
edificio y luego el ambiente (core/usos.py, gui/start.py); cada climatización carga sus reglas de aire exterior
(IDA del RITE y ocupación del DB-SI, core/usos.py).

Climatización (RITE): circuito de trazado «impulsión» y la barra «RedAire · Climatización» con difusores,
fancoils, recuperadores, «Simular con el ventilador real» y «Pérdidas térmicas del conducto».

Garaje (core/garage.py, CTE DB-HS HS 3 3.1.4.2 y DB-SI SI 3-8):
  - Al aplicarlo: circuito de trazado «extracción», sección rectangular, y en cada planta el grupo «Garaje»
    (plazas, superficie útil, trasteros, altura libre, trabajadores, control de humo).
  - *Repartir caudal*: pone en cada abertura de extracción de la planta el caudal exigido / n.º de aberturas.
  - *Comprobar*: tabla por planta (CUMPLE / NO CUMPLE / PENDIENTE con su fuente) en HTML.
"""
from __future__ import annotations

import html
import math
import os

import FreeCAD as App

from ..core import garage as gar
from . import objects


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

PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"
AMBIENTES = {
    "garaje": ("Ventilación de garajes", "CTE DB-HS HS 3 (3.1.4.2) y DB-SI SI 3 apdo. 8", True),
    "ventilacion_viviendas": ("Ventilación de viviendas (VMC)", "CTE DB-HS 3", True),
    "zonas_comunes": ("Ventilación de zonas comunes", "CTE DB-HS 3, DB-SI, DB-HR y RITE", True),
    "clima_oficinas": ("Climatización de oficinas", "RITE (IDA 2)", True),
    "clima_residencias": ("Climatización de residencias", "RITE (IDA 2)", True),
    "clima_viviendas": ("Climatización de viviendas", "RITE", True),
    "clima_gimnasio": ("Climatización de gimnasios", "RITE (IDA 3)", True),
    "clima_colegio": ("Climatización de colegios", "RITE (IDA 2)", True),
    "asbuilt_garaje": ("As-built de garaje (desde el DWG)", "medición UNE 100716/100717, CTE DB-HS 3 y DB-SI", True),
}
#: ambientes que son un garaje (sus plantas llevan los datos del garaje y valen sus botones)
GARAJES = ("garaje", "asbuilt_garaje")


def is_garage(doc) -> bool:
    """¿El proyecto es un garaje (nuevo o as-built)?"""
    return doc is not None and current(doc) in GARAJES
G = "Garaje"
ABIERTO = ("sin decir", "sí", "no")


def current(doc) -> str:
    from .openbim import project_info
    return (project_info(doc) or {}).get("ambiente", "")


def set_current(doc, key: str) -> None:
    from .openbim import project_info, set_project_info
    info = project_info(doc)
    info["ambiente"] = key
    set_project_info(doc, info)


REPARTO = ("automático (superficie)", "manual")


def ensure_garage_props(f) -> None:
    """Datos de garaje de la planta (0 = sin dato: la comprobación queda PENDIENTE)."""
    if not hasattr(f, "CriterioCaudal"):           # también en ficheros de la 0.88
        f.addProperty("App::PropertyEnumeration", "CriterioCaudal", G,
                      "Criterio de caudal de extracción: auto = CTE DB-SI con control de humo (si no, DB-HS); "
                      "máximo = el mayor de CTE, OCAS (7 ren/h) y REBT (15 m³/h·m²)")
        f.CriterioCaudal = list(gar.CRITERIOS)
        f.CriterioCaudal = "auto"
        f.addProperty("App::PropertyFloat", "HuecosAdmisionM2", G,
                      "Superficie útil total de los huecos de admisión natural (m²); 0 = sin dato")
    if list(f.getEnumerationsOfProperty("CriterioCaudal") or []) != list(gar.CRITERIOS):   # nuevos criterios
        cur = f.CriterioCaudal
        f.CriterioCaudal = list(gar.CRITERIOS)
        f.CriterioCaudal = cur if cur in gar.CRITERIOS else "auto"
    if not hasattr(f, "ComprobarUNE100166"):
        f.addProperty("App::PropertyBool", "ComprobarUNE100166", G,
                      "Añadir al informe las comprobaciones de la UNE 100166:2025 (voluntaria; no cambia el CTE)")
    if not hasattr(f, "Rociadores"):                # UNE 100166:2025 (también en ficheros anteriores)
        f.addProperty("App::PropertyBool", "Rociadores", G,
                      "Hay rociadores: la UNE 100166 (6.8) admite extractores F300 en vez de F400 90")
        f.addProperty("App::PropertyBool", "AislamientoAcustico", G,
                      "Aislamiento acústico con los locales colindantes garantizado: la UNE 100166 (6.2, 6.5) "
                      "admite 10 m/s en extracción y 8 m/s en aportación (si no, 4 m/s)")
    if not hasattr(f, "OrdenanzaMadrid"):          # también en ficheros anteriores a la 0.95
        f.addProperty("App::PropertyBool", "OrdenanzaMadrid", G,
                      "Aplicar la OCAS de Madrid (2021): CO < 50 ppm siempre (art. 18.2), detectores a 1,5-2 m "
                      "(art. 19.4)")
    if not hasattr(f, "Municipio"):                # 0.110: detección de gases por municipio
        from ..core.gas_detection import MUNICIPIOS
        f.addProperty("App::PropertyEnumeration", "Municipio", G,
                      "Ordenanza de la detección de gases: Madrid (OCAS art. 18-19) y Alcobendas piden CO y NO₂ "
                      "(NO₂ y cobertura de 10 m por la UNE 100166 4.23); otro = CTE DB-HS 3 (solo CO)")
        f.Municipio = list(MUNICIPIOS)
        f.Municipio = "Madrid" if getattr(f, "OrdenanzaMadrid", False) else "otro"
        f.addProperty("App::PropertyEnumeration", "DeteccionNO2", G,
                      "Detectores de NO₂ además de CO: según el municipio (sí en Madrid y Alcobendas), sí o no")
        f.DeteccionNO2 = ["según municipio", "sí", "no"]
    if not hasattr(f, "AdmisionNatural"):          # también en ficheros anteriores a la 0.93.2
        f.addProperty("App::PropertyEnumeration", "AdmisionNatural", G,
                      "Caudales de la tabla 4.1 del HS 3 (áreas 4·q cm² de admisión natural y de rejillas de "
                      "extracción): aportación = funcionamiento HS 3, 120 l/s·plaza (por defecto); extracción = "
                      "caudales reales (150 l/s·plaza con control de humo)")
        f.AdmisionNatural = list(gar.ADM_NATURAL)
        f.AdmisionNatural = "aportación"
    if not hasattr(f, "RepartoRedes"):             # 0.160: reparto del caudal entre redes de la planta
        f.addProperty("App::PropertyEnumeration", "RepartoRedes", G,
                      "Con varias redes de extracción en la planta: automático = por la superficie de la zona de "
                      "garaje que sirve cada red (sin zona dibujada, por su número de rejillas); manual = el "
                      "caudal que pongas en CaudalRed de cada red")
        f.RepartoRedes = list(REPARTO)
        f.RepartoRedes = REPARTO[0]
    if not hasattr(f, "Ventilacion"):              # guía de ventilación del Ayto. de Madrid (2026)
        from ..core import garage_natural as gn
        f.addProperty("App::PropertyEnumeration", "Ventilacion", G,
                      "Ventilación de la planta: mecánica (HS 3 3.1.4.2) o natural con aberturas mixtas en "
                      "fachadas opuestas (HS 3 3.1.4.1)")
        f.Ventilacion = list(gn.VENTILACION)
        f.Ventilacion = "mecánica"
        f.addProperty("App::PropertyEnumeration", "AparcamientoAbierto", G,
                      "Ventilación natural: ¿es aparcamiento abierto (DB-SI, anejo SI A)? Si no, necesita control "
                      "de humo mecánico (SI 3-8)")
        f.AparcamientoAbierto = list(ABIERTO)
        f.AparcamientoAbierto = "sin decir"
        f.addProperty("App::PropertyBool", "Robotizado", G,
                      "Aparcamiento robotizado: extracción de humo de 3 ren/h (DB-SI SI 5-2.2) y ordenanza de "
                      "robotizados de Madrid (1 ren/h permanente, cuadro de mandos fuera)")
    if hasattr(f, "Plazas"):
        return
    f.addProperty("App::PropertyInteger", "Plazas", G, "Plazas de aparcamiento de la planta (coches y motos)")
    f.addProperty("App::PropertyFloat", "SuperficieUtil", G, "Superficie útil de la planta (m²)")
    f.addProperty("App::PropertyFloat", "TrasterosM2", G, "m² útiles de trasteros ventilados por el garaje")
    if not hasattr(f, "AlturaLibre"):
        f.addProperty("App::PropertyLength", "AlturaLibre", G, "Altura libre suelo-techo (mm) de la planta")
    f.addProperty("App::PropertyBool", "Trabajadores", G, "Hay trabajadores (CO a 50 ppm; si no, 100 ppm)")
    f.addProperty("App::PropertyBool", "ControlHumo", G,
                  "La ventilación hace también de control de humo (SI 3-8: 150 l/s·plaza, F300 60)")
    f.ControlHumo = True


@objects.undoable("Tipo de proyecto")
def apply(doc, key: str) -> str:
    """Aplica el ambiente al documento. Devuelve su nombre."""
    if key not in AMBIENTES or not AMBIENTES[key][2]:
        raise ValueError(f"Ambiente «{key}» aún no disponible")
    set_current(doc, key)
    if key in GARAJES:
        from . import floors as fl
        for f in fl.floors(doc):
            ensure_garage_props(f)
        p = App.ParamGet(PARAMS)
        p.SetString("Circuito", "extraccion")
        p.SetString("Seccion", "rectangular")
    elif key.startswith("clima_"):                   # conducto de fibra (CLIMAVER), rectangular, por defecto
        p = App.ParamGet(PARAMS)
        p.SetString("Circuito", "impulsion")
        p.SetString("Seccion", "rectangular")
    elif key == "ventilacion_viviendas":             # VMC individual: bocas Ø125 y conducto circular
        p = App.ParamGet(PARAMS)
        p.SetString("Circuito", "extraccion")
        p.SetString("Seccion", "circular")
    elif key == "zonas_comunes":                     # TD, CAB y CVAB tienen bocas circulares: helicoidal
        p = App.ParamGet(PARAMS)
        p.SetString("Circuito", "extraccion")
        p.SetString("Seccion", "circular")
    try:                                           # barras del ambiente
        from . import profiles
        profiles.apply(ambiente=key)
    except Exception:
        pass
    return AMBIENTES[key][0]


def _floor_data(f) -> gar.FloorData:
    def pos(v):
        try:
            v = float(getattr(v, "Value", v) or 0)
        except (TypeError, ValueError):
            return None
        return v if v > 0 else None
    pl = pos(getattr(f, "Plazas", 0))
    return gar.FloorData(f.Label, int(pl) if pl else None, pos(getattr(f, "SuperficieUtil", 0)),
                         float(getattr(f, "TrasterosM2", 0) or 0), pos(getattr(f, "AlturaLibre", 0)),
                         bool(getattr(f, "Trabajadores", False)), bool(getattr(f, "ControlHumo", True)),
                         criterio=str(getattr(f, "CriterioCaudal", "auto") or "auto"),
                         huecos_adm_m2=pos(getattr(f, "HuecosAdmisionM2", 0)),
                         adm_natural=str(getattr(f, "AdmisionNatural", "aportación") or "aportación"),
                         detectores_co=_detectors(f), madrid=bool(getattr(f, "OrdenanzaMadrid", False)),
                         municipio=str(getattr(f, "Municipio", "") or ""), no2=_no2(f),
                         detectores_gas=_gas_points(f), zonas=_zone_polys(f),
                         paneles_alarma=_count_co(f, "panel de alarma"), centrales=_count_co(None, "central", f.Document),
                         acustico=bool(getattr(f, "AislamientoAcustico", False)),
                         rociadores=bool(getattr(f, "Rociadores", False)),
                         ventilacion=str(getattr(f, "Ventilacion", "mecánica") or "mecánica"),
                         abierto={"sí": True, "no": False}.get(str(getattr(f, "AparcamientoAbierto", ""))),
                         robotizado=bool(getattr(f, "Robotizado", False)),
                         cuadros_bomberos=sum(1 for o in f.Document.Objects
                                              if objects.proxy_type(o) == "RedAire_FanPanel"
                                              and getattr(o, "TipoCuadro", "") == "bomberos"))


def _no2(f):
    """DeteccionNO2 de la planta: None = según el municipio."""
    v = str(getattr(f, "DeteccionNO2", "según municipio") or "según municipio")
    return None if v == "según municipio" else v == "sí"


def floor_rule(f):
    """Regla de detección de gases de la planta ``f`` (core/gas_detection.Rule)."""
    from ..core import gas_detection as gd
    mun = str(getattr(f, "Municipio", "") or "")
    if mun in ("", "otro") and getattr(f, "OrdenanzaMadrid", False):
        mun = "Madrid"
    return gd.rule(mun, bool(getattr(f, "Trabajadores", False)), _no2(f))


def _co_objs(f, element, doc=None):
    """Objetos de detección de la planta ``f`` (o de todo el documento si f es None) de ese elemento."""
    from . import floors as fl
    doc = doc or f.Document
    out = []
    for o in doc.Objects:
        if objects.proxy_type(o) != "RedAire_CODetector" or objects.co_element(o) != element:
            continue
        if f is not None:
            ff = fl.floor_for_z(doc, o.Placement.Base.z)
            if ff is None or ff.Label != f.Label:
                continue
        out.append(o)
    return out


def _count_co(f, element, doc=None) -> int:
    return len(_co_objs(f, element, doc))


def _gas_points(f):
    """[(x m, y m, gases)] de los detectores de la planta."""
    return [(o.Placement.Base.x / 1000, o.Placement.Base.y / 1000, str(getattr(o, "Gases", "CO")))
            for o in _co_objs(f, "detector")]


def _zone_polys(f, doc=None):
    """Contornos (m) de las zonas de garaje de la planta ``f``."""
    doc = doc or f.Document
    out = []
    for o in doc.Objects:
        if objects.proxy_type(o) == "RedAire_GarageZone" and getattr(o, "Planta", "") in ("", f.Label):
            pts = [(p.x / 1000, p.y / 1000) for p in (getattr(o, "Puntos", []) or [])]
            if len(pts) >= 3 and (getattr(o, "Planta", "") or _zone_floor(o) == f.Label):
                out.append(pts)
    return out


def _zone_floor(o):
    from . import floors as fl
    pts = getattr(o, "Puntos", []) or []
    ff = fl.floor_for_z(o.Document, pts[0].z) if pts else None
    return ff.Label if ff is not None else ""


def co_cable_m(doc) -> dict:
    """{planta: ml de cable de bus} de la detección de gases: árbol mínimo de la central (o del aparato más
    cercano a ella si la central está en otra planta, con la subida entre plantas) a detectores y paneles."""
    from . import floors as fl
    from ..core import gas_detection as gd
    centrals = _co_objs(None, "central", doc)
    out = {}
    for f in fl.floors(doc):
        devs = _co_objs(f, "detector") + _co_objs(f, "panel de alarma")
        if not devs:
            continue
        pts = [(o.Placement.Base.x / 1000, o.Placement.Base.y / 1000) for o in devs]
        here = [c for c in centrals if (fl.floor_for_z(doc, c.Placement.Base.z) or f).Label == f.Label]
        if here:
            c = here[0].Placement.Base
            out[f.Label] = gd.cable_length((c.x / 1000, c.y / 1000), pts)
        elif centrals:                                  # subida desde la planta de la central
            c = centrals[0].Placement.Base
            near = min(pts, key=lambda p: abs(p[0] - c.x / 1000) + abs(p[1] - c.y / 1000))
            rise = abs(float(f.Cota) - c.z) / 1000
            out[f.Label] = gd.cable_length(near, [p for p in pts if p is not near]) + rise * (1 + gd.CABLE_RESERVE)
        else:
            out[f.Label] = gd.cable_length(pts[0], pts[1:])
    return out


def co_hint(doc, z) -> str:
    """Frase del recuadro amarillo al poner detectores en la planta de la cota z."""
    from . import floors as fl
    from ..core import gas_detection as gd
    f = fl.floor_for_z(doc, z)
    if f is None:
        return ""
    ensure_garage_props(f)
    r = floor_rule(f)
    area = float(getattr(getattr(f, "SuperficieUtil", 0), "Value", getattr(f, "SuperficieUtil", 0)) or 0)
    pts = [p[:2] for p in _gas_points(f)]
    gap = any(gd.uncovered_point(z_, pts, gd.COVER_M * gd.COVER_TOL, 2.0) for z_ in _zone_polys(f)) if pts else True
    return gd.hint(len(pts), gd.detectors_needed(area or None), r, gap)


def _detectors(f):
    """Alturas sobre el suelo (mm) de los detectores de CO de la planta ``f`` (por la cota)."""
    from . import floors as fl
    doc = f.Document
    out = []
    for o in doc.Objects:
        if objects.proxy_type(o) == "RedAire_CODetector" and objects.co_element(o) == "detector":
            ff = fl.floor_for_z(doc, o.Placement.Base.z)
            if ff is not None and ff.Label == f.Label:
                out.append(o.Placement.Base.z - float(f.Cota))
    return out


def _ak(t):
    """Área efectiva (cm²) de un terminal calculado (``solver.TerminalResult``): su modelo y medida de
    catálogo. None si es manual o el catálogo no da vk."""
    from ..core import terminals as tcat
    return tcat.effective_area_cm2(t.model, t.size) if t.model and t.size else None


def _per_floor(doc):
    """{planta: (objeto planta, [Opening], [Fan], redes de extracción, [terminales])}."""
    from . import floors as fl
    out = {f.Label: (f, [], [], 0, []) for f in fl.floors(doc)}
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        sysk = getattr(n, "TipoRed", "") or net.settings.system
        floor = getattr(n, "Planta", "")
        if floor not in out:                   # sin planta escrita: la de la cota de sus terminales
            zs = [net.nodes[t.node].xyz[2] for t in res.terminals.values() if t.node in net.nodes]
            ff = fl.floor_for_z(doc, min(zs)) if zs else None
            floor = ff.Label if ff is not None else ""
        if floor not in out:
            continue
        f, ops, fans, nets, terms = out[floor]
        if sysk == "extraccion":
            nets += 1
        src = getattr(getattr(n, "Proxy", None), "_source_obj", None)
        if src is not None:
            if not hasattr(src, "ClasificacionHumos"):
                src.addProperty("App::PropertyString", "ClasificacionHumos", G,
                                "Clasificación de temperatura/tiempo de la ficha (p. ej. F300 60, F400 120); vacío = "
                                "la que diga el modelo de catálogo")
            fs = getattr(res, "fan_selection", None)
            model = (getattr(fs, "model", "") if fs is not None else "") or getattr(src, "ModeloVentilador", "")
            ub = str(getattr(src, "Ubicacion", "") or "")
            from . import garage_outlet as gout
            k = objects.parallel(src)                 # n ventiladores iguales en paralelo: n extractores de Q/n
            for i in range(k):
                fans.append(gar.Fan(src.Label if k == 1 else f"{src.Label} ({i + 1}/{k})", n.Label, sysk,
                                    (res.q_total or 0.0) / k, model, src.ClasificacionHumos,
                                    inmerso=None if not ub else ub.startswith("inmerso"),
                                    outlet=gout.outlet(src, res.q_total or 0.0) if i == 0 else None, twin=i > 0))
        for t in res.terminals.values():
            nt = net.terminals.get(t.id) if hasattr(net, "terminals") and hasattr(t, "id") else None
            if getattr(nt, "kind", "") == "salida exterior":
                continue                       # boca de expulsión en cubierta: no es abertura del garaje
            nd = net.nodes.get(t.node) if hasattr(net.nodes, "get") else None
            if nd is None:
                continue
            x, y, z = nd.xyz
            ops.append(gar.Opening(t.name, x, y, z, sysk, t.q, n.Label, _ak(t)))
        terms += [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"
                  and o.Label in {t.name for t in res.terminals.values()}]
        out[floor] = (f, ops, fans, nets, terms)
    return out


def check_garage(doc):
    """[core.garage.FloorReport] de las plantas con plazas o superficie (o todas si ninguna tiene datos)."""
    reps = []
    naturals = natural_openings(doc)
    ducts = _ducts_by_floor(doc)
    for name, (f, ops, fans, nets, _) in _per_floor(doc).items():
        ensure_garage_props(f)
        fd = _floor_data(f)
        ceiling = float(f.Cota) + fd.altura_libre if fd.altura_libre else None
        nat = naturals.get(name, [])
        if not ops and not nat and fd.plazas is None and fd.area_m2 is None:
            continue
        rep = gar.check_floor(fd, ops, fans, nets, ceiling, nat)
        rep.checks.append(_floor_height_check(f, fd.altura_libre))
        clear = _clear_by_floor(doc).get(name)
        if clear is not None:                         # altura libre bajo conductos (DB-SUA 2, 1.1)
            from ..core import structure as stc
            fmin = float(getattr(f, "AlturaLibrePaso", 2200.0) or 2200.0)
            rep.checks.append(gar.Check("Altura libre bajo conductos", f"≥ {fmin / 1000:.2f} m",
                                        f"mín. {clear[0] / 1000:.2f} m ({clear[1]})", clear[0] + 1e-6 >= fmin,
                                        stc.SRC_SUA))
        if getattr(f, "ComprobarUNE100166", False):    # opcional: el CTE manda
            rep.une = gar.check_une100166(fd, ops, fans, ducts.get(name, []), nat, ceiling, fd.acustico,
                                          fd.rociadores)
        reps.append(rep)
    return reps


def _floor_height_check(f, libre):
    """Altura libre suelo-techo de la planta frente a la mínima (CTE DB-SUA 2, 1.1: 2,20 m; la ordenanza puede
    pedir más: Madrid NN.UU. 7.5.14, 2,30 m). Si se estimó con las cotas («no la sé»), queda PENDIENTE."""
    from ..core import structure as stc
    from .floor_wizard import is_estimated
    fmin = float(getattr(f, "AlturaLibrePaso", 2200.0) or 2200.0)
    req = f"≥ {fmin / 1000:.2f} m (Madrid: 2,30 m)"
    if not libre:
        return gar.Check("Altura libre de la planta", req, "sin dato", None, stc.SRC_SUA,
                         "Ponla en «Datos del garaje» o en el asistente de plantas.")
    if is_estimated(f):
        return gar.Check("Altura libre de la planta", req, f"{libre / 1000:.2f} m (estimada)", None, stc.SRC_SUA,
                         "Estimada con las cotas (suelo de encima − forjado): compruébala en la sección.")
    return gar.Check("Altura libre de la planta", req, f"{libre / 1000:.2f} m", libre + 1e-6 >= fmin, stc.SRC_SUA)


def _clear_by_floor(doc) -> dict:
    """{planta: (mm libres mínimos bajo los conductos, «red · tramo»)} de los tramos horizontales calculados."""
    from . import floors as fl
    out: dict = {}
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        for sg in getattr(res, "segments", {}).values():
            ch = getattr(sg, "clear_height", None)
            if ch is None:
                continue
            ff = fl.floor_for_z(doc, net.nodes[sg.n_from].xyz[2])
            if ff is None:
                continue
            if ff.Label not in out or ch < out[ff.Label][0]:
                out[ff.Label] = (ch, f"{n.Label} · {sg.id}")
    return out


def _ducts_by_floor(doc) -> dict:
    """{planta: [core.garage.DuctInfo]}: velocidad y proporción máximas de los tramos de cada red calculada."""
    from . import floors as fl
    out: dict = {}
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        sysk = getattr(n, "TipoRed", "") or net.settings.system
        floor = getattr(n, "Planta", "")
        if floor not in [f.Label for f in fl.floors(doc)]:
            zs = [net.nodes[t.node].xyz[2] for t in res.terminals.values() if t.node in net.nodes]
            ff = fl.floor_for_z(doc, min(zs)) if zs else None
            floor = ff.Label if ff is not None else ""
        segs = list(getattr(res, "segments", {}).values())
        if not segs:
            continue
        vmax = max((s.v for s in segs), default=0.0)
        asp = 0.0
        for s in segs:
            sec = getattr(s, "section", None)
            w, h = getattr(sec, "a", None), getattr(sec, "b", None)
            if getattr(sec, "shape", "") == "rectangular" and w and h:
                asp = max(asp, max(w, h) / min(w, h))
        out.setdefault(floor, []).append(gar.DuctInfo(n.Label, sysk, vmax, asp))
    return out


def _natural_objects(doc) -> dict:
    """{planta: [objetos RejillaNatural]} por la cota de cada rejilla."""
    from . import floors as fl
    out: dict = {}
    for o in doc.Objects:
        if objects.proxy_type(o) == "RedAire_NaturalOpening":
            f = fl.floor_for_z(doc, o.Placement.Base.z)
            if f is not None:
                out.setdefault(f.Label, []).append(o)
    return out


def _size_naturals(nat, q_each: float, k: float = 1.0) -> None:
    """Caudal en cada rejilla natural y, en las 210-TA sin medida, una sola medida para todas: la menor
    del catálogo con v frontal ≤ 2,5 m/s (``terminals.select``), como en los planos. ``k`` = 2 en aberturas
    mixtas (8·q cm² de la tabla 4.1 del HS 3, el doble que la admisión: se elige la medida con 2·q)."""
    from ..core import terminals as tcat
    sel = None
    for o in nat:
        o.Caudal = q_each
        if getattr(o, "ModeloRejilla", "") == "KOOLAIR 210-TA" and not (o.Medida or "").strip():
            if sel is None:
                sel = tcat.select("KOOLAIR 210-TA", q_each * k)
            if sel is not None:
                o.Medida = sel.size
        if hasattr(o, "touch"):
            o.touch()


def natural_openings(doc) -> dict:
    """{planta: [core.garage.NaturalOpening]}: rejillas de admisión natural dibujadas, por la cota."""
    from . import floors as fl
    out: dict = {}
    for o in doc.Objects:
        if objects.proxy_type(o) != "RedAire_NaturalOpening":
            continue
        b = o.Placement.Base
        f = fl.floor_for_z(doc, b.z)
        if f is None:
            continue
        out.setdefault(f.Label, []).append(gar.NaturalOpening(
            o.Label, b.x, b.y, o.Proxy.area(o), b.z, float(getattr(o.Alto, "Value", o.Alto) or 0.0),
            str(getattr(o, "Funcion", "admisión") or "admisión"),
            "" if str(getattr(o, "Fachada", "")) == "sin decir" else str(getattr(o, "Fachada", "") or "")))
    return out


def natural_hint(doc, z: float) -> str:
    """Frase al colocar las rejillas de admisión natural de la planta de la cota z: cuántas lleva, cuántas pide
    el HS 3 (1 por cada 100 m², 3.1.4.2-3a) y la superficie útil mínima (4·q, tabla 4.1)."""
    import math
    from . import floors as fl
    f = fl.floor_for_z(doc, z)
    if f is None or not hasattr(f, "Plazas"):
        return ""
    fd = _floor_data(f)
    have = natural_openings(doc).get(f.Label, [])
    if fd.ventilacion == "natural":
        return natural_floor_hint(f.Label, fd, have)
    parts = [f"{f.Label}: {len(have)} rejilla(s) de admisión natural"]
    if fd.area_m2:
        need = math.ceil(fd.area_m2 / gar.AREA_POR_ABERTURA)
        parts.append(f"hacen falta {need} (1 por cada 100 m² de {fd.area_m2:g} m², HS 3 3.1.4.2-3a)"
                     + (f": faltan {need - len(have)}" if len(have) < need else ": cumple el número"))
    else:
        parts.append("pon la superficie útil de la planta (Datos del garaje) para saber cuántas")
    smin = gar.min_natural_area(fd)
    if smin is not None:
        parts.append(f"superficie útil total ≥ {smin:.2f} m² (4·q, tabla 4.1); «Repartir caudal» les da la medida")
    return "; ".join(parts) + "."


def _side_heights(terms) -> dict:
    """{etiqueta de rejilla: alto (mm) del conducto rectangular en cuya cara va}, de las redes ya calculadas
    (en línea: el conducto que llega; en un cuello corto: el conducto del que sale). Sin cálculo, vacío."""
    labels = {getattr(t, "Label", "") for t in terms}
    out = {}
    for net, res in list(objects.RESULTS.values()):
        try:
            by_end = {sg.n_to: sg for sg in res.segments.values()}
            for tr in res.terminals.values():
                if tr.name not in labels or not tr.route:
                    continue
                sg = res.segments.get(tr.route[-1])
                if sg is not None and "cuello de rejilla" in (sg.size_src or ""):
                    sg = by_end.get(sg.n_from)
                if sg is not None and sg.section is not None and sg.section.shape == "rectangular":
                    out[tr.name] = min(out.get(tr.name, 1e9), float(sg.section.b))
        except Exception:
            continue
    return out


def natural_choice_dialog(doc, f, z: float):
    """Planta con ventilación natural: antes del clic, pregunta la función de la abertura (mixta, o admisión /
    extracción en garajes de ≤ 5 plazas y ≤ 100 m²), su fachada y la altura de su centro. (función, fachada,
    altura mm) o None si se cancela."""
    import FreeCADGui as Gui
    from .qt import QtWidgets
    from ..core import garage_natural as gn
    fd = _floor_data(f)
    small = gn.small_garage(fd.plazas, fd.area_m2)
    dlg = QtWidgets.QDialog(Gui.getMainWindow())
    dlg.setWindowTitle("RedAire · Abertura de ventilación natural")
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel()
    info.setWordWrap(True)
    info.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    lay.addWidget(info)
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)
    fn = QtWidgets.QComboBox()
    fn.addItems(["mixta"] + (["admisión", "extracción"] if small else []))
    form.addRow("Función", fn)
    fa = QtWidgets.QComboBox()
    fa.addItems(list(gn.FACHADAS))
    form.addRow("Fachada", fa)
    h = QtWidgets.QDoubleSpinBox()
    h.setRange(0.0, 20000.0)
    h.setDecimals(0)
    h.setSuffix(" mm")
    h.setValue(max(0.0, z - float(f.Cota)))
    form.addRow("Altura del centro sobre el suelo", h)

    def update(*_):
        txt = natural_floor_hint(f.Label, fd, natural_openings(doc).get(f.Label, []))
        if fn.currentText() == "mixta":
            txt += (" Mixta: entra y sale el aire por ella. Pon la mitad en la fachada A y la otra en la opuesta B; "
                    "si A y B distan más de 30 m, otra «equidistante» de las dos (± 5 %).")
        else:
            txt += (" Admisión abajo y extracción arriba del mismo cerramiento (misma fachada), separadas 1,5 m "
                    "entre bordes.")
        info.setText(txt)
    fn.currentIndexChanged.connect(update)
    update()
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, "RedAire_GarageNatural")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    if not (dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()):
        return None
    return fn.currentText(), fa.currentText(), float(h.value())


def natural_floor_hint(label: str, fd, have) -> str:
    """Frase en vivo de una planta con ventilación natural (HS 3 3.1.4.1): aberturas por función y fachada, área
    que pide cada fachada (8·qv, tabla 4.1) y la distancia máxima a la abertura mixta más próxima (25 m)."""
    from ..core import garage_natural as gn
    from ..core import cobertura
    mix = [n for n in have if n.funcion == "mixta"]
    by = {}
    for n in mix:
        by[n.fachada or "sin fachada"] = by.get(n.fachada or "sin fachada", 0) + 1
    parts = [f"{label} (ventilación natural): " + (", ".join(f"{k}: {v}" for k, v in by.items()) or "sin mixtas")]
    qv = gar.admission_flow(fd)
    small = gn.small_garage(fd.plazas, fd.area_m2)
    if qv is not None:
        parts.append(f"mixtas en las fachadas A y B (opuestas), ≥ {8 * qv / 1e4:.2f} m² útiles en cada una (8·qv)")
    if small:
        parts.append("por ser de ≤ 5 plazas y ≤ 100 m² vale también admisión abajo y extracción arriba del mismo "
                     "cerramiento, separadas 1,5 m")
    if mix and fd.zonas:
        d, _p = cobertura.farthest_many(fd.zonas, [(n.x / 1000.0, n.y / 1000.0) for n in mix])
        parts.append(f"punto más lejano a {d:.1f} m de una mixta " + ("✓ (≤ 25 m)" if d <= gn.DIST_MAX_M else
                                                                       "✗ ¡más de 25 m!"))
    elif not fd.zonas:
        parts.append("marca la zona de garaje para medir los 25 m")
    return "; ".join(parts) + "."


def _same_size(terms, q, k41: float = 1.0) -> None:
    """Una sola medida de rejilla para el mismo modelo y caudal (como en los planos: «18 rejillas 1200x200»):
    la fila más pequeña del catálogo que cumple su LwA máx. y el área efectiva de la tabla 4.1 del HS 3
    (Ak ≥ 4·qve cm², qve = q/3,6 × ``k41``, que equivale a vk ≤ 2,5 / k41 m/s) y, de esa fila, **la medida
    más baja y alargada** (pedido de Juancar, 2026-12-08). Si las redes ya están calculadas, además cabe con
    su marco en el conducto: alto exterior ≤ alto del conducto − holgura (criterio RedAire); si en esa fila
    no cabe ninguna, se ALARGA con la misma área efectiva (Juancar, 2026-12-19: «no cumpliría el barrido,
    aumenta el largo»; ``terminals.longer``). Solo en las que no tienen medida puesta por el usuario."""
    from ..core import terminals as tcat
    from ..core.solver import GRILLE_SIDE_MARGIN_MM
    need = 4.0 * q / 3.6 * k41                       # cm²
    heights = _side_heights(terms)
    for model in {getattr(t, "Modelo", "") for t in terms}:
        if not model or model not in tcat.catalogs():
            continue
        group = [t for t in terms if getattr(t, "Modelo", "") == model and not (getattr(t, "Medida", "") or "").strip()]
        if not group:
            continue
        lwa = min(float(getattr(t, "LwAMax", 35.0) or 35.0) for t in group)
        hs = [heights[t.Label] for t in group if t.Label in heights]
        max_h = min(hs) - GRILLE_SIDE_MARGIN_MM if hs else None
        size, vmax = None, 2.5 / max(k41, 1e-6)
        for _ in range(40):                          # Ak es la media de la ficha: afina vk máx. si hace falta
            try:
                sel = tcat.select(model, q, None, lwa, vk_max=vmax)
            except Exception:
                sel = None
            if sel is None or not sel.size:
                break
            ak = tcat.effective_area_cm2(model, sel.size)
            if ak is not None and ak < need - 1e-6:
                vmax *= 0.97
                continue
            low = tcat.lowest(model, sel.size, max_h)
            if low is None and max_h is not None:
                # Juancar (2026-12-19): no cabe en el alto → se ALARGA, con la misma área efectiva (barrido); nunca
                # una más pequeña. Medida especial marcada para verificar con el fabricante.
                lg = tcat.longer(model, q, lwa, max_h, min_ak=max(need, ak or 0.0))
                if lg is not None:
                    size = lg.size
                    break
                vmax = (sel.vk or vmax) * 0.97 if sel.vk else vmax * 0.97   # fila más grande
                continue
            size = low or sel.size
            break
        if size is None:
            try:
                sel = tcat.select(model, q, None, lwa, vk_max=2.5 / max(k41, 1e-6))
                size = tcat.lowest(model, sel.size) if sel and sel.size else None   # no cabe: avisa el cálculo
            except Exception:
                size = None
        if size:
            for t in group:
                t.Medida = size


def _net_objects(doc):
    return {n.Label: n for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"}


def _net_q(n) -> float:
    """CaudalRed (m³/h) que puso el técnico en la red; 0 = sin dato."""
    return float(getattr(n, "CaudalRed", 0.0) or 0.0)


def ensure_net_flow_prop(n) -> None:
    if not hasattr(n, "CaudalRed"):
        n.addProperty("App::PropertyFloat", "CaudalRed", "Garaje",
                      "Caudal (m³/h) que lleva esta red de extracción con el reparto manual de su planta "
                      "(RepartoRedes); 0 = sin dato")


def network_shares(doc, f, net_labels) -> dict:
    """{red: fracción del caudal de la planta} en automático: por la superficie de la zona de garaje que sirve
    cada red (Voronoi de sus conductos, ``grille_layout.network_areas``); sin zona dibujada, {} (por rejilla)."""
    from ..core import grille_layout as gl
    from ..core.plantas import same_level
    from . import floors as fl
    zones = [[(x * 1000.0, y * 1000.0) for x, y in z] for z in _zone_polys(f)]
    if not zones or len(net_labels) < 2:
        return {}
    cotas = [float(g.Cota) for g in fl.floors(doc)]
    z0 = float(f.Cota) + 1000.0
    nets = _net_objects(doc)
    runs = {}
    for lab in net_labels:
        n = nets.get(lab)
        if n is None or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        lines = []
        for sg in res.segments.values():
            a, b = net.nodes[sg.n_from].xyz, net.nodes[sg.n_to].xyz
            if abs(a[2] - b[2]) < 1.0 and same_level(cotas, a[2], z0) and sg.length > 1.0:
                lines.append([a, b])
        runs[lab] = lines
    xs = [v[0] for z in zones for v in z]
    ys = [v[1] for z in zones for v in z]
    box = (min(xs) - 1000, min(ys) - 1000, max(xs) + 1000, max(ys) + 1000)
    areas = gl.network_areas(runs, box, zones)
    tot = sum(areas.values())
    return {k: v / tot for k, v in areas.items()} if tot > 0 else {}


def distribute_garage(doc, manual=None) -> dict:
    """Pone en cada terminal de extracción de cada planta el caudal exigido y en las rejillas de admisión
    natural su caudal (``natural_admission_flow``) con su medida 210-TA.

    Con una red de extracción en la planta, por igual en sus rejillas. Con varias, según *RepartoRedes* de la
    planta: automático = por la superficie de la zona que sirve cada red (sin zona dibujada, por igual en todas
    las rejillas, como siempre); manual = el *CaudalRed* de cada red (``manual`` = {red: m³/h} lo cambia antes).
    Dentro de cada red, por igual en sus rejillas."""
    out = {}
    nat_objs = _natural_objects(doc)
    nets_by_label = _net_objects(doc)
    for lab, q in (manual or {}).items():
        n = nets_by_label.get(lab)
        if n is not None:
            ensure_net_flow_prop(n)
            n.CaudalRed = float(q)
    for name, (f, ops, fans, nets, terms) in _per_floor(doc).items():
        ensure_garage_props(f)
        fd = _floor_data(f)
        q, _, _ = gar.required_flow(fd)
        net_of = {o.name: o.network for o in ops if o.system == "extraccion"}
        ext = [t for t in terms if getattr(t, "Tipo", "") in ("rejilla", "boca", "difusor", "difusor lineal")
               and t.Label in net_of]
        nat = nat_objs.get(name, [])
        qa = gar.natural_admission_flow(fd)
        if fd.ventilacion == "natural":            # HS 3 3.1.4.1: qv por cada fachada (mixtas) o por función
            qv = gar.admission_flow(fd)
            if qv is not None and nat:
                groups = {}
                for o in nat:
                    fn = str(getattr(o, "Funcion", "admisión") or "admisión")
                    key = (fn, str(getattr(o, "Fachada", "") or "")) if fn == "mixta" else (fn, "")
                    key = (key[0], "" if key[1] == "sin decir" else key[1])
                    groups.setdefault(key, []).append(o)
                for (fn, fa), objs in groups.items():
                    each_n = math.ceil(gar.distribute(qv, len(objs)) / 10.0) * 10.0
                    _size_naturals(objs, each_n, 2.0 if fn == "mixta" else 1.0)
                    out[f"{name} · {fn}{' ' + fa if fa else ''}"] = (len(objs), each_n, qv)
            continue
        if qa is not None and nat:                 # admisión natural: caudal y medida 210-TA de cada rejilla
            each_n = math.ceil(gar.distribute(qa, len(nat)) / 10.0) * 10.0
            _size_naturals(nat, each_n)
            out[f"{name} · admisión natural"] = (len(nat), each_n, qa)
        if q is None or not ext:
            continue
        labels = sorted({net_of[t.Label] for t in ext})
        mode = str(getattr(f, "RepartoRedes", REPARTO[0]) or REPARTO[0])
        q_net = None                               # {red: m³/h}; None = por igual en todas las rejillas
        if len(labels) > 1 and mode == "manual":
            q_net = {lab: _net_q(nets_by_label[lab]) if lab in nets_by_label else 0.0 for lab in labels}
            if not all(v > 0 for v in q_net.values()):
                q_net = None                       # falta algún caudal: como en automático (lo avisa el cuadro)
        if q_net is None and len(labels) > 1:
            sh = network_shares(doc, f, labels)
            if sh:
                q_net = {lab: gar.ls_to_m3h(q) * sh.get(lab, 0.0) for lab in labels}
        k41 = gar.table41_factor(fd, (sum(q_net.values()) / 3.6) if q_net else q)
        if q_net is None:
            each = math.ceil(gar.distribute(q, len(ext)) / 10.0) * 10.0      # m³/h, redondeado a 10 por arriba
            for t in ext:
                t.Caudal = each
            _same_size(ext, each, gar.table41_factor(fd, each * len(ext) / 3.6))
            out[name] = (len(ext), each, q)
            continue
        top = 0.0
        for lab in labels:
            grp = [t for t in ext if net_of[t.Label] == lab]
            e = math.ceil(q_net[lab] / len(grp) / 10.0) * 10.0 if grp else 0.0
            for t in grp:
                t.Caudal = e
            _same_size(grp, e, k41)
            out[f"{name} · {lab}"] = (len(grp), e, q_net[lab] / 3.6)
            top = max(top, e)
        out[name] = (len(ext), top, q)
    if out:
        doc.recompute()
        from .commands import auto_calculate
        auto_calculate(doc, show=False)
        from . import guide_panel
        guide_panel.mark(doc, "repartido")           # Pasos: «Reparte el caudal y calcula» hecho
    return out


def report_html(doc, reps, path=None) -> str:
    import tempfile
    if path is None:
        folder = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else tempfile.gettempdir()
        path = os.path.join(folder, f"{doc.Label}_garaje_CTE.html")
    e = html.escape
    color = {"CUMPLE": "#2a9d4b", "NO CUMPLE": "#d62828", "PENDIENTE": "#e9a01a"}
    parts = [f"<!doctype html><meta charset='utf-8'><title>{e(doc.Label)} · garaje</title>",
             "<style>body{font-family:sans-serif;margin:24px}table{border-collapse:collapse;width:100%}"
             "td,th{border:1px solid #ccc;padding:4px 6px;font-size:13px;vertical-align:top}th{background:#eef}"
             "</style>", f"<h1>{e(doc.Label)} · Ventilación de garaje (CTE)</h1>",
             f"<p>Fuentes: {e(gar.SRC_T22)}; {e(gar.SRC_3142)}; {e(gar.SRC_SI3)}.</p>"]
    for r in reps:
        st = {True: "CUMPLE", False: "NO CUMPLE", None: "PENDIENTE"}[r.ok]
        q = f"{r.q_ext_req_ls:.0f} l/s ({r.q_ext_req_ls * 3.6:.0f} m³/h)" if r.q_ext_req_ls else "PENDIENTE"
        parts.append(f"<h2>{e(r.floor.name)} — <span style='color:{color[st]}'>{st}</span></h2>"
                     f"<p>Plazas {r.floor.plazas or 'PENDIENTE'} · superficie útil "
                     f"{r.floor.area_m2 or 'PENDIENTE'} m² · extracción exigida {q}</p>")
        parts.append("<h3>Caudales de extracción por criterio</h3><table><tr><th>Criterio</th><th>Cálculo</th>"
                     "<th>Caudal</th><th>Fuente</th></tr>")
        for c in gar.criteria(r.floor):
            qq = f"{c.q_ls * 3.6:,.0f} m³/h".replace(",", ".") if c.q_ls is not None else "PENDIENTE"
            mark = " <b>(criterio elegido)</b>" if c.chosen else ""
            parts.append(f"<tr><td>{e(c.key)}{mark}</td><td>{e(c.formula)}</td><td>{qq}</td><td>{e(c.source)}</td></tr>")
        qa = gar.admission_flow(r.floor)
        if qa is not None:
            parts.append(f"<tr><td>Admisión mecánica, máximo (CTE DB-HS / SI)</td><td>120 l/s·plaza</td><td>"
                         f"{qa * 3.6:,.0f} m³/h".replace(",", ".") + f"</td><td>{e(gar.SRC_T22)}</td></tr>")
        qn = gar.natural_admission_flow(r.floor)
        if qn is not None:
            parts.append(f"<tr><td>Admisión natural (q: {e(r.floor.adm_natural)})</td><td>4·q cm²</td><td>"
                         f"{qn * 3.6:,.0f} m³/h".replace(",", ".") + f"</td><td>{e(gar.SRC_ADM_NAT)}</td></tr>")
        parts.append("</table><h3>Comprobaciones</h3>")
        parts.append("<table><tr><th>Comprobación</th><th>Exigido</th><th>Proyecto</th><th>Estado</th>"
                     "<th>Fuente</th><th>Nota</th></tr>")
        for c in r.checks:
            parts.append(f"<tr><td>{e(c.item)}</td><td>{e(c.required)}</td><td>{e(c.actual)}</td>"
                         f"<td style='color:{color[c.state]};font-weight:bold'>{c.state}</td>"
                         f"<td>{e(c.source)}</td><td>{e(c.note)}</td></tr>")
        parts.append("</table>")
        if r.une:
            parts.append("<h3>UNE 100166:2025 (norma voluntaria: no cambia el cumplimiento del CTE)</h3>")
            parts.append("<table><tr><th>Comprobación</th><th>Exigido</th><th>Proyecto</th><th>Estado</th>"
                         "<th>Apartado</th><th>Nota</th></tr>")
            for c in r.une:
                parts.append(f"<tr><td>{e(c.item)}</td><td>{e(c.required)}</td><td>{e(c.actual)}</td>"
                             f"<td style='color:{color[c.state]};font-weight:bold'>{c.state}</td>"
                             f"<td>{e(c.source)}</td><td>{e(c.note)}</td></tr>")
            parts.append("</table>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts))
    return path


def sheet_table(doc, floor_name: str):
    """Cuadro «Caudales garaje» de la lámina de una planta, como en los planos: criterios con el elegido,
    admisión y huecos de admisión natural. None si la planta no tiene datos de garaje."""
    from . import floors as fl
    f = next((x for x in fl.floors(doc) if x.Label == floor_name), None)
    if f is None or current(doc) != "garaje" or not getattr(f, "Plazas", 0):
        return None
    fd = _floor_data(f)
    m3 = lambda q: f"{q * 3.6:,.0f}".replace(",", ".") if q is not None else "PENDIENTE"
    rows = [[f"{fd.plazas} plazas · Su {fd.area_m2 or '?'} m² · H {(fd.altura_libre or 0) / 1000:.2f} m", "", ""]]
    for c in gar.criteria(fd):
        rows.append([f"Qext {c.key}" + (" (criterio elegido)" if c.chosen else ""), m3(c.q_ls), c.formula])
    rows.append(["Qadm (CTE DB-HS)", m3(gar.admission_flow(fd)), "120 l/s·plaza"])
    smin = gar.min_natural_area(fd)
    if smin is not None:
        rows.append(["Huecos admisión natural", f"{fd.huecos_adm_m2:.2f} m²" if fd.huecos_adm_m2 else "sin dato",
                     f"mínimo 4·q = {smin * 1e4:.0f} cm² (q {gar.natural_admission_flow(fd) * 3.6:.0f} m³/h)"])
    return (f"Caudales garaje · {floor_name}", ["Concepto", "m³/h", "Cálculo"], rows)


def dialog(doc):
    """Elegir ambiente; con garaje: repartir caudal y comprobar."""
    import FreeCADGui as Gui
    from .qt import QtWidgets
    mw = Gui.getMainWindow()
    cur = current(doc)
    opts = [f"{v[0]}" + ("" if v[2] else " (próximamente)") for v in AMBIENTES.values()]
    keys = list(AMBIENTES)
    if cur in GARAJES:
        opts = ["Garaje: repartir caudal exigido en las aberturas", "Garaje: comprobar CTE (HS 3 / SI 3)"] + opts
        keys = ["_repartir", "_comprobar"] + keys
    item, ok = QtWidgets.QInputDialog.getItem(mw, "RedAire · Ambiente del proyecto",
                                              f"Ambiente actual: {AMBIENTES.get(cur, ('ninguno',))[0]}", opts, 0, False)
    if not ok:
        return None
    k = keys[opts.index(item)]
    if k == "_repartir":
        return run_distribute(doc)
    if k == "_comprobar":
        return run_check(doc)
    if not AMBIENTES[k][2]:
        _wt_message(mw, "RedAire", f"«{AMBIENTES[k][0]}» está en preparación.", "")
        return None
    name = apply(doc, k)
    _wt_message(mw, "RedAire · Ambiente", applied_message(doc, k), "")
    if k in GARAJES:                                 # modo guiado: panel de pasos (y datos del garaje nuevo)
        try:
            from . import guide_panel
            guide_panel.start()
        except Exception:
            pass
        if k == "garaje":
            setup_dialog(doc)
    return name


SETUP_COLS = [("Plazas", "Plazas", int), ("SuperficieUtil", "Superficie útil (m²)", float),
              ("AlturaLibre", "Altura libre (mm)", float), ("TrasterosM2", "Trasteros (m²)", float),
              ("ControlHumo", "Control de humo", bool),
              ("Trabajadores", "Trabajadores (CO a 50 ppm)", bool), ("Municipio", "Municipio (detección CO/NO₂)", str),
              ("Ventilacion", "Ventilación (mecánica o natural)", str),
              ("AparcamientoAbierto", "Natural: aparcamiento abierto (DB-SI)", str),
              ("Robotizado", "Robotizado", bool)]


def setup_choices(prop: str) -> list:
    """Opciones de las columnas de lista del cuadro «Datos del garaje»."""
    from ..core.gas_detection import MUNICIPIOS
    from ..core.garage_natural import VENTILACION
    return list({"Municipio": MUNICIPIOS, "Ventilacion": VENTILACION, "AparcamientoAbierto": ABIERTO}[prop])


def garage_rows(doc) -> dict:
    """{planta: {propiedad: valor}} con los datos de garaje de cada planta (para el cuadro de datos)."""
    from . import floors as fl
    out = {}
    for f in fl.floors(doc):
        ensure_garage_props(f)
        row = {}
        for prop, _, typ in SETUP_COLS:
            v = getattr(f, prop)
            row[prop] = str(v or "") if typ is str else typ(getattr(v, "Value", v) or 0)
        out[f.Label] = row
    return out


@objects.undoable("Datos del garaje")
def apply_garage_rows(doc, rows: dict) -> int:
    """Escribe los datos del cuadro en cada planta. Devuelve cuántas plantas ha tocado."""
    from . import floors as fl
    n = 0
    for f in fl.floors(doc):
        if f.Label not in rows:
            continue
        ensure_garage_props(f)
        before = fl.altura_libre(f)
        for prop, val in rows[f.Label].items():
            setattr(f, prop, val)
        if abs(fl.altura_libre(f) - before) > 0.5:      # la ha dado el técnico: deja de ser estimada
            if hasattr(f, "AlturaLibreEstimada"):
                f.AlturaLibreEstimada = False
            fl.fit_heights(f)
        n += 1
    return n


def setup_dialog(doc):
    """Datos del garaje en un cuadro: si no hay plantas, primero se crean (Plantas y plantillas DXF)."""
    import FreeCADGui as Gui
    from .qt import QtWidgets
    from . import floors as fl
    mw = Gui.getMainWindow()
    if not fl.floors(doc):                          # sin plantas: primero el asistente (sótanos, cotas, DXF)
        from . import floor_wizard
        if floor_wizard.run(doc, mw) is None or not fl.floors(doc):
            return None
    rows = garage_rows(doc)
    dlg = QtWidgets.QDialog(mw)
    dlg.setWindowTitle("RedAire · Datos del garaje")
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel("Rellena cada planta. Con esto se calcula el caudal exigido (HS 3 / SI 3-8), el "
                            "reparto en las rejillas y la comprobación del CTE. El municipio fija la detección de "
                            "gases: Madrid y Alcobendas, detectores de CO + NO₂. Ventilación natural (HS 3 3.1.4.1): "
                            "aberturas mixtas en dos fachadas opuestas, ningún punto a más de 25 m; sin extractores. "
                            "Robotizado: 3 ren/h de extracción de humo y cuadro de mandos fuera.")
    info.setWordWrap(True)
    info.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    lay.addWidget(info)
    t = QtWidgets.QTableWidget(len(rows), len(SETUP_COLS))
    t.setHorizontalHeaderLabels([c[1] for c in SETUP_COLS])
    t.setVerticalHeaderLabels(list(rows))
    for i, row in enumerate(rows.values()):
        for j, (prop, _, typ) in enumerate(SETUP_COLS):
            if typ is str:                          # lista: municipio, ventilación, aparcamiento abierto
                cb = QtWidgets.QComboBox()
                cb.addItems(setup_choices(prop))
                cb.setCurrentText(row[prop] or setup_choices(prop)[0])
                t.setCellWidget(i, j, cb)
                continue
            it = QtWidgets.QTableWidgetItem("" if typ is bool else f"{row[prop]:g}")
            if typ is bool:
                it.setCheckState(QtCore_checked(row[prop]))
            t.setItem(i, j, it)
    lay.addWidget(t)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, "RedAire_GarageSetup")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    dlg.resize(720, 140 + 30 * len(rows))
    ok = dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()
    if not ok:
        return None
    out = {}
    for i, name in enumerate(rows):
        out[name] = {}
        for j, (prop, _, typ) in enumerate(SETUP_COLS):
            if typ is str:
                out[name][prop] = t.cellWidget(i, j).currentText()
                continue
            it = t.item(i, j)
            if typ is bool:
                out[name][prop] = it.checkState() == QtCore_checked(True)
            else:
                try:
                    out[name][prop] = typ(float(it.text().replace(",", ".")))
                except ValueError:
                    out[name][prop] = rows[name][prop]
    apply_garage_rows(doc, out)
    doc.recompute()
    return out


def QtCore_checked(v: bool):
    """Qt.Checked / Qt.Unchecked."""
    from .qt import QtCore
    return QtCore.Qt.Checked if v else QtCore.Qt.Unchecked


def extraction_points(doc, z: float, exclude=()) -> list:
    """[(nombre, (x, y, z))] de las rejillas de extracción ya puestas en la planta de la cota z (garaje)."""
    from . import floors as fl
    from ..core import terminals as tcat
    f = fl.floor_for_z(doc, z)
    out = []
    for o in doc.Objects:
        if objects.proxy_type(o) != "RedAire_Terminal" or o in exclude or \
                getattr(o, "Tipo", "") == "salida exterior":
            continue
        if (tcat.catalogs().get(getattr(o, "Modelo", "")) or {}).get("system") == "impulsion":
            continue
        b = o.Placement.Base
        if fl.floor_for_z(doc, b.z) is f:
            out.append((o.Label, (b.x, b.y, b.z)))
    return out


def spacing_hint(doc, p) -> str:
    """Frase del recuadro amarillo al colocar una rejilla: en un garaje, la separación entre rejillas; en zonas
    comunes, el local bajo el ratón y su caudal exigido (el caudal de partida de la rejilla no es el del local:
    lo reparte «Informe y comprobación CTE», y se dice). "" en otro ambiente."""
    if doc is None or p is None:
        return ""
    amb = current(doc)
    if amb in GARAJES:
        return gar.spacing_hint(p, extraction_points(doc, p[2]))
    if amb == "zonas_comunes":
        from . import zonas
        r = zonas.room_at(doc, p[0], p[1], tol=0.0, z=p[2])
        if r is None:
            return "Fuera de los locales: la rejilla no contará para ningún local."
        q = float(getattr(r, "CaudalExigido", 0) or 0)
        return (f"Dentro de {r.Label}: exige {q:.0f} m³/h. El caudal de cada rejilla lo reparte «Informe y "
                "comprobación CTE» entre las rejillas del local." if q > 0 else
                f"Dentro de {r.Label}: aún sin caudal exigido (rellena sus datos con «Datos de los locales»).")
    if amb == "ventilacion_viviendas":
        from . import viviendas
        r = viviendas.room_at(doc, p[0], p[1], p[2])
        if r is None:
            return "Fuera de los locales de vivienda: la boca no contará para ningún local."
        if not r.CaudalExtraccion:
            return (f"Dentro de {r.Label}: es un local seco, su aire entra por aireador ({r.Abertura}); la boca "
                    "de extracción va en la cocina, el baño o el aseo.")
        return (f"Dentro de {r.Label}: extrae {r.CaudalExtraccion:g} l/s con {r.Abertura}. Ponla a menos de 200 mm "
                "del techo y a más de 100 mm de un rincón (HS 3, 3.1.1); el caudal lo pone «Repartir caudal».")
    return ""


@objects.undoable("Zonas de extracción")
def zones(doc, draw: bool = True) -> dict:
    """Zonas de influencia (Voronoi) de las rejillas de extracción de cada planta: {planta: [(nombre, m², m)]}.
    El contorno es el de la zona de garaje de la planta (botón Zona de garaje); sin ella, el rectángulo de la
    plantilla DXF o, sin plantilla, el de las rejillas más 5 m. Con ``draw``, dibuja las celdas en la planta (verde ≤ 100 m², rojo más)."""
    import Part
    from . import floors as fl
    out = {}
    for f in fl.floors(doc):
        pts = extraction_points(doc, float(f.Cota) + 1.0)
        old = doc.getObject("Voronoi_" + f.Name)
        if old is not None:
            doc.removeObject(old.Name)
        if len(pts) < 1:
            continue
        xy = [(p[0], p[1]) for _, p in pts]
        from . import zone_tool
        zpolys = [[(v.x, v.y) for v in z.Puntos] for z in zone_tool.zones_of(doc, f) if len(z.Puntos) >= 3]
        tpl = fl.template_of(f)
        bb = getattr(getattr(tpl, "Shape", None), "BoundBox", None) if tpl is not None else None
        if zpolys:
            allp = [v for zp in zpolys for v in zp] + xy
            box = (min(x for x, _ in allp) - 1000, min(y for _, y in allp) - 1000,
                   max(x for x, _ in allp) + 1000, max(y for _, y in allp) + 1000)
        elif bb is not None and getattr(bb, "XLength", 0) > 0:
            box = (bb.XMin, bb.YMin, bb.XMax, bb.YMax)
        else:
            box = (min(x for x, _ in xy) - 5000, min(y for _, y in xy) - 5000,
                   max(x for x, _ in xy) + 5000, max(y for _, y in xy) + 5000)
        rep = gar.zone_report(xy, [n for n, _ in pts], box, zpolys)
        out[f.Label] = rep
        if not draw:
            continue
        z = float(f.Cota) + 20.0
        wires = []
        for polys in gar.zone_cells(xy, box, zpolys):
            for cell in polys:
                if len(cell) >= 3:
                    wires.append(Part.makePolygon([App.Vector(x, y, z) for x, y in cell + [cell[0]]]))
        if not wires:
            continue
        o = doc.addObject("Part::Feature", "Voronoi_" + f.Name)
        o.Label = f"Zonas de extracción {f.Label}"
        o.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
        o.RedAirePlantilla = True
        o.Shape = Part.makeCompound(wires)
        try:
            bad = any(a > gar.CELL_MAX_M2 for _, a, d in rep)      # solo la norma (100 m²)
            o.ViewObject.LineColor = (0.85, 0.15, 0.1) if bad else (0.15, 0.65, 0.3)
            o.ViewObject.LineWidth = 2.0
        except Exception:
            pass
    doc.recompute()
    return out


def zones_text(out: dict) -> str:
    """Resumen de las zonas por planta para el aviso."""
    lines = ["Zona de cada rejilla de extracción = la parte de la planta más cercana a ella (Voronoi).",
             "Comprueba: ≤ 100 m² por rejilla (1 cada 100 m², HS 3 3.1.4.2-3 a). El punto más lejano de cada zona "
             "es solo un dato (ninguna norma lo limita; la separación < 10 m entre rejillas, 3.1.4.2-3 b, la mira "
             "«Comprobar CTE»).",
             "Contorno: la zona de garaje de cada planta (o, sin ella, el rectángulo de la plantilla DXF).", ""]
    for fl_name, rep in out.items():
        bad = [(n, a, d) for n, a, d in rep if a > gar.CELL_MAX_M2]
        lines.append(f"{fl_name}: {len(rep)} rejillas, zona máx. {max(a for _, a, _ in rep):.0f} m², "
                     f"punto más lejano {max(d for _, _, d in rep):.1f} m")
        for n, a, d in bad[:8]:
            lines.append(f"   ✗ {n}: {a:.0f} m², {d:.1f} m")
    return "\n".join(lines)


def applied_message(doc, key: str) -> str:
    """Aviso al aplicar el ambiente: qué ha cambiado y el siguiente paso."""
    from . import floors as fl
    name, norma, _ = AMBIENTES[key]
    msg = f"Proyecto de {name.lower()} ({norma})."
    if key == "garaje":
        msg += ("\n\n· Circuito de trazado: extracción, sección rectangular."
                "\n· Barra «Trazado garaje»: extractor, impulsor, conductos, rejillas y rejillas de "
                "admisión natural (sin UTA, fancoil ni recuperador)."
                "\n· Barra «RedAire · Garaje»: Repartir caudal y Comprobar CTE.")
        msg += "\n\nTe acompaña el panel «Pasos» de la derecha: pulsa el paso resaltado."
        if fl.floors(doc):
            msg += "\nSiguiente: datos del garaje (plazas, superficie útil, altura libre…) en un solo cuadro."
        else:
            msg += ("\nSiguiente: crea las plantas (R, P) con su DXF; luego, los datos del garaje (plazas, "
                    "superficie útil, altura libre…) en un solo cuadro.")
    elif key == "asbuilt_garaje":
        msg += ("\n\n· Para un proyecto de garaje ya hecho: sacas de su DWG los conductos (con su medida) y las "
                "rejillas (con su caudal) como red de RedAire, y con ella mides chapa y rejillas, la calculas tal cual "
                "está, compruebas la normativa y el barrido del aire (CFD), y haces modificados."
                "\n· Barra «RedAire · As-built»: Capas de la instalación, Reconstruir conductos y rejillas y Medición."
                "\n\nTe acompaña el panel «Pasos» de la derecha: pulsa el paso resaltado.")
        msg += ("\nSiguiente: «Capas de la instalación» en la planta que tiene la instalación." if fl.floors(doc) else
                "\nSiguiente: crea las plantas (R, P) con el DWG de cada una.")
    elif key == "zonas_comunes":
        msg += ("\n\n· Las plantas y sus DXF se aprovechan tal cual (no se borra nada)."
                "\n· Circuito de trazado: extracción, conducto circular (helicoidal: bocas de TD, CAB y CVAB); "
                "el del trafo con IRB, rectangular (cámbialo en la red: Sección)."
                "\n· Barra «Trazado zonas comunes»: extractor (S&P TD, CAB, CVAB; IRB para el trafo), conductos, "
                "rejillas y rejillas de admisión natural."
                "\n· Barra «RedAire · Zonas comunes»: Local (R, 9), Datos de los locales, Repartir caudal e Informe y "
                "comprobación CTE."
                "\n\nTe acompaña el panel «Pasos» de la derecha: pulsa el paso resaltado.")
        msg += ("\nSiguiente: dibuja cada local (R, 9) sobre el DXF." if fl.floors(doc) else
                "\nSiguiente: crea las plantas (R, P) con su DXF; luego dibuja cada local (R, 9).")
    elif key == "ventilacion_viviendas":
        msg += ("\n\n· VMC individual por vivienda (HS 3): el aire entra por aireadores en los secos y sale por "
                "bocas autorregulables en los húmedos."
                "\n· Circuito de trazado: extracción, conducto circular (bocas Ø125)."
                "\n· Barra «RedAire · Viviendas»: Local de vivienda, Datos de las viviendas, Repartir caudal y "
                "Comprobar HS 3."
                "\n\nTe acompaña el panel «Pasos» de la derecha: pulsa el paso resaltado.")
        msg += ("\nSiguiente: «Local de vivienda»: eliges la vivienda y dibujas cada local sobre el DXF."
                if fl.floors(doc) else "\nSiguiente: crea las plantas (R, P) con su DXF; luego cada local de "
                "vivienda.")
    elif key.startswith("clima_"):
        msg += ("\n\n· Circuito de trazado: impulsión."
                "\n· Barra «RedAire · Climatización»: difusores, flexibles, fancoils, recuperadores, «Simular con el "
                "ventilador real» (R, 7) y «Pérdidas térmicas del conducto» (R, 8).")
        from ..core import usos
        reglas = usos.reglas_texto(key)
        if reglas:
            msg += "\n\nReglas de este uso:" + "".join("\n· " + r for r in reglas)
        msg += "\n\nSiguiente: dibuja la red con su ventilador o UTA (panel «Pasos») y pulsa «Calcular»."
    return msg


def split_rows(doc):
    """[(planta, objeto planta, exigido l/s, [(red, propuesta automática m³/h, CaudalRed m³/h)])] de las plantas
    con varias redes de extracción (las que pregunta Repartir caudal)."""
    out = []
    nets_by_label = _net_objects(doc)
    for name, (f, ops, _fans, _nets, _terms) in _per_floor(doc).items():
        labels = sorted({o.network for o in ops if o.system == "extraccion"})
        if len(labels) < 2:
            continue
        ensure_garage_props(f)
        q, _, _ = gar.required_flow(_floor_data(f))
        if q is None:
            continue
        sh = network_shares(doc, f, labels)
        cnt = {lab: sum(1 for o in ops if o.system == "extraccion" and o.network == lab) for lab in labels}
        tot = sum(cnt.values()) or 1
        rows = []
        for lab in labels:
            auto = gar.ls_to_m3h(q) * (sh[lab] if sh else cnt[lab] / tot)
            rows.append((lab, auto, _net_q(nets_by_label[lab]) if lab in nets_by_label else 0.0))
        out.append((name, f, q, rows))
    return out


def ask_network_split(doc, parent):
    """Cuadro de Repartir caudal con varias redes en una planta: automático (por superficie) o manual (caudal
    de cada red). Devuelve {red: m³/h} del manual, None si no hay nada que preguntar y False si se cancela."""
    rows = split_rows(doc)
    if not rows:
        return None
    from .qt import QtWidgets
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("RedAire · Reparto del caudal entre redes")
    lay = QtWidgets.QVBoxLayout(dlg)
    lay.addWidget(QtWidgets.QLabel(
        "Hay plantas con varias redes de extracción. Automático: cada red lleva el caudal de la superficie de "
        "la zona de garaje que sirve (sin zona dibujada, por su número de rejillas). Manual: pon tú el caudal de "
        "cada red. Dentro de cada red, por igual en sus rejillas."))
    widgets = []
    for name, f, q, rr in rows:
        box = QtWidgets.QGroupBox(f"{name}: exigido {q:.0f} l/s ({gar.ls_to_m3h(q):.0f} m³/h)")
        form = QtWidgets.QFormLayout(box)
        mode = QtWidgets.QComboBox()
        mode.addItems(list(REPARTO))
        mode.setCurrentText(str(getattr(f, "RepartoRedes", REPARTO[0])))
        form.addRow("Reparto", mode)
        spins = []
        for lab, auto, cur in rr:
            sp = QtWidgets.QDoubleSpinBox()
            sp.setRange(0, 1e6)
            sp.setDecimals(0)
            sp.setSuffix(" m³/h")
            sp.setValue(cur if cur > 0 else round(auto, -1))
            sp.setProperty("auto", round(auto, -1))
            form.addRow(f"{lab} (auto {auto:.0f} m³/h)", sp)
            spins.append((lab, sp))
        total = QtWidgets.QLabel("")
        form.addRow(total)

        def upd(*_a, mode=mode, spins=spins, total=total, q=q):
            man = mode.currentText() == "manual"
            for _lab, sp in spins:
                sp.setEnabled(man)
                if not man:
                    sp.blockSignals(True)
                    sp.setValue(sp.property("auto"))
                    sp.blockSignals(False)
            s_ = sum(sp.value() for _l, sp in spins)
            need = gar.ls_to_m3h(q)
            total.setText(f"Suma {s_:.0f} m³/h de {need:.0f} exigidos"
                          + ("" if s_ >= need - 10 else " — ¡no llega! Comprobar CTE dirá NO CUMPLE"))
        mode.currentIndexChanged.connect(upd)
        for _lab, sp in spins:
            sp.valueChanged.connect(upd)
        upd()
        lay.addWidget(box)
        widgets.append((f, mode, spins))
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, "RedAire_GarageDistribute")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    if not (dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()):
        return False
    manual = {}
    for f, mode, spins in widgets:
        f.RepartoRedes = mode.currentText()
        if mode.currentText() == "manual":
            manual.update({lab: sp.value() for lab, sp in spins})
    return manual


@objects.undoable("Repartir caudal")
def run_distribute(doc):
    """Botón Repartir caudal: reparte y enseña el resumen por planta."""
    import FreeCADGui as Gui
    manual = ask_network_split(doc, Gui.getMainWindow())
    if manual is False:
        return {}
    out = distribute_garage(doc, manual)
    msg = "\n".join(f"{p}: {n} aberturas × {q:.0f} m³/h (exigido {t:.0f} l/s)" if " · " not in p or
                    "admisión" in p else f"  {p}: {n} × {q:.0f} m³/h ({t:.0f} l/s)" for p, (n, q, t) in out.items())
    _wt_message(Gui.getMainWindow(), "RedAire · Garaje", msg or "Pon plazas en las plantas y "
                                      "dibuja las rejillas de extracción.", "")
    return out


def run_check(doc):
    """Botón Comprobar CTE: informe HTML por planta (CUMPLE / NO CUMPLE / PENDIENTE) y lo abre."""
    from .qt import QtCore, QtGui
    reps = check_garage(doc)
    path = report_html(doc, reps)
    try:
        from . import guide_panel
        guide_panel.mark(doc, "comprobado")
    except Exception:
        pass
    QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))
    return reps


# ------------------------------------------------------------------ detección de CO / NO₂ (guiada)
def co_status(doc, f) -> str:
    """Texto del recuadro amarillo del cuadro de detección: qué pide la planta y cuánto llevas."""
    from ..core import gas_detection as gd
    ensure_garage_props(f)
    r = floor_rule(f)
    area = float(getattr(getattr(f, "SuperficieUtil", 0), "Value", getattr(f, "SuperficieUtil", 0)) or 0)
    need = gd.detectors_needed(area or None)
    gas = gd.gases_label(r.no2)
    txt = [f"Planta {f.Label} · {r.municipio}: detectores de {gas}, ≥ {need} (1 cada 200 m² o fracción"
           + ("" if area else ", pon la superficie útil en Datos del garaje") + "), a 1,5-2 m del suelo."]
    if r.coverage:
        txt.append("Ningún punto a más de 10 m de un detector (+10 % por arquitectura).")
    txt.append("Central de detección: una en el garaje" + (", en sitio vigilado, con baterías 3 h + 30 min."
                                                             if r.panels else " (activa los extractores)."))
    if r.panels:
        txt.append("Paneles de alarma «Atmósfera peligrosa — No acceder»: en cada entrada de vehículos y personas, "
                   "1 cada 50 m de circulación y al menos 1 por planta.")
    txt.append(f"Llevas: {_count_co(f, 'detector')} detectores, {_count_co(f, 'panel de alarma')} paneles, "
               f"{_count_co(None, 'central', doc)} centrales. Norma: {r.source}.")
    return " ".join(txt)


def auto_detectors(doc, f) -> int:
    """Reparte detectores en las zonas de garaje de la planta (malla de 14,1 m: cumple a la vez la cobertura de
    10 m y 1 cada 200 m²), sin repetir donde ya hay uno a menos de 5 m. Devuelve cuántos ha puesto."""
    from ..core import gas_detection as gd
    ensure_garage_props(f)
    r = floor_rule(f)
    have = [p[:2] for p in _gas_points(f)]
    z = float(f.Cota) + gd.H_DEFAULT
    n = 0
    for poly in _zone_polys(f):
        for x, y in gd.grid(poly):
            if any(abs(x - a) + abs(y - b) < 5.0 for a, b in have):
                continue
            objects.make_co_detector(App.Vector(x * 1000, y * 1000, z), doc,
                                     gases="CO + NO2" if r.no2 else "CO")
            have.append((x, y))
            n += 1
    return n


CO_CHOICES = ("Repartir detectores en la zona de garaje", "Poner detectores (clic a clic)",
              "Central de detección (clic)", "Paneles de alarma (clic a clic)",
              "Ver la cobertura de los detectores (Voronoi)")


def co_dialog(doc, f):
    """Cuadro guiado de la detección de gases de la planta: qué pide su municipio y qué poner. Devuelve la opción
    elegida (CO_CHOICES) o None."""
    import FreeCADGui as Gui
    from .qt import QtWidgets
    dlg = QtWidgets.QDialog(Gui.getMainWindow())
    dlg.setWindowTitle("RedAire · Detección de CO / NO₂")
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel(co_status(doc, f))
    info.setWordWrap(True)
    info.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    lay.addWidget(info)
    chosen = []
    zones = bool(_zone_polys(f))
    for i, txt in enumerate(CO_CHOICES):
        b = QtWidgets.QPushButton(txt + ("" if i or zones else " (dibuja antes la zona de garaje)"))
        b.setEnabled(bool(i) or zones)
        b.clicked.connect(lambda _=False, t=txt: (chosen.append(t), dlg.accept()))
        lay.addWidget(b)
    from .qt import QtCore as _QtCore
    from .whatsthis import help_button
    lay.addWidget(help_button("RedAire_GarageCO"), 0, _QtCore.Qt.AlignRight)
    dlg.resize(560, 260)
    ok = dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()
    return chosen[0] if ok and chosen else None


@objects.undoable("Cobertura de detectores")
def detection_zones(doc, draw: bool = True) -> dict:
    """Cobertura de los detectores por planta con Voronoi (como las zonas de extracción): la zona de cada detector
    es la parte de la zona de garaje más cercana a él; un hueco es una zona con algún punto a más de 10 m + 10 %
    (UNE 100166 4.23). {planta: [(detector, m², distancia máx. m)]}. Con ``draw`` dibuja en la planta las zonas
    que cumplen en verde y las que no en rojo (relleno), y la marca de cada detector."""
    import Part
    from . import floors as fl
    from . import zone_tool
    from ..core import gas_detection as gd
    lim = gd.COVER_M * gd.COVER_TOL
    out = {}
    for f in fl.floors(doc):
        for pre in ("DeteccionBien_", "DeteccionHuecos_"):
            old = doc.getObject(pre + f.Name)
            if old is not None:
                doc.removeObject(old.Name)
        dets = _co_objs(f, "detector")
        zpolys = [[(v.x, v.y) for v in z.Puntos] for z in zone_tool.zones_of(doc, f) if len(z.Puntos) >= 3]
        if not dets or not zpolys:
            continue
        xy = [(o.Placement.Base.x, o.Placement.Base.y) for o in dets]
        allp = [v for zp in zpolys for v in zp] + xy
        box = (min(x for x, _ in allp) - 1000, min(y for _, y in allp) - 1000,
               max(x for x, _ in allp) + 1000, max(y for _, y in allp) + 1000)
        rep = gar.zone_report(xy, [o.Label for o in dets], box, zpolys)
        out[f.Label] = rep
        if not draw:
            continue
        z = float(f.Cota) + 25.0
        good, bad = [], []
        for (_, _, far), polys in zip(rep, gar.zone_cells(xy, box, zpolys)):
            for cell in polys:
                if len(cell) < 3:
                    continue
                w = Part.makePolygon([App.Vector(x, y, z) for x, y in cell + [cell[0]]])
                (bad if far > lim + 1e-9 else good).append(Part.Face(w) if far > lim + 1e-9 else w)
        for pre, shapes, col, label in (("DeteccionBien_", good, (0.15, 0.65, 0.3), "cubiertas"),
                                         ("DeteccionHuecos_", bad, (0.85, 0.15, 0.1), "con huecos (> 11 m)")):
            if not shapes:
                continue
            o = doc.addObject("Part::Feature", pre + f.Name)
            o.Label = f"Cobertura detectores {f.Label}: {label}"
            o.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
            o.RedAirePlantilla = True
            o.Shape = Part.makeCompound(shapes)
            try:
                o.ViewObject.LineColor = col
                o.ViewObject.ShapeColor = col
                o.ViewObject.Transparency = 60
                o.ViewObject.LineWidth = 2.0
            except Exception:
                pass
    doc.recompute()
    return out


def detection_zones_text(out: dict) -> str:
    """Resumen de la cobertura de los detectores por planta."""
    from ..core import gas_detection as gd
    lim = gd.COVER_M * gd.COVER_TOL
    lines = ["Zona de cada detector = la parte de la zona de garaje más cercana a él (Voronoi).",
             "Criterio: ningún punto a más de 10 m de un detector, +10 % por arquitectura = 11 m (UNE 100166 4.23). "
             "En rojo, las zonas con huecos: pon un detector dentro o acércalo.", ""]
    if not out:
        lines.append("No hay detectores o falta la zona de garaje en las plantas.")
    for fl_name, rep in out.items():
        bad = [(n, a, d) for n, a, d in rep if d > lim + 1e-9]
        lines.append(f"{fl_name}: {len(rep)} detectores, punto más lejano {max(d for _, _, d in rep):.1f} m"
                     + (f", {len(bad)} con huecos" if bad else ", todo cubierto"))
        for n, a, d in bad[:8]:
            lines.append(f"   ✗ {n}: zona de {a:.0f} m², punto a {d:.1f} m")
    return "\n".join(lines)
