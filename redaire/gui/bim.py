# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelo BIM en FreeCAD (componentes con tipo IFC) y exportación IFC con sistemas.

Por cada red calculada se crea un grupo «BIM · <circuito>» con un componente BIM de FreeCAD
(Arch.makeComponent) por tramo, pieza, terminal y ventilador, con su IfcType y sus propiedades
(core/bim.py). Los recuperadores van en «BIM · Equipos». El grupo se **regenera** entero cada
vez (es un resultado, no se edita a mano).

Exportar IFC usa el exportador de FreeCAD y después redaire/ifc_post.py añade los
IfcDistributionSystem por circuito y los tipos predefinidos.
"""
from __future__ import annotations

import json

import FreeCAD as App

from ..core import load_config
from ..core.bim import (CIRCUIT_PSET, circuit_props, fan_element, network_elements, port_values,
                        recovery_element)
from ..core.geom3d import plan
from ..core.model import POSITIVE_SYSTEMS
from ..core.ports import encode, key_id, plan_ports
from ..core.ifcguid import element_tokens, stable
from . import objects

MARK = "RedAireBIM"          # propiedad que marca los grupos generados
CIRCUITS = "DatosCircuito"   # propiedad del grupo con los totales de sus circuitos (JSON), para exportar


def _clear(doc, key):
    """Borra el grupo BIM generado para key (red o 'equipos') con todo su contenido."""
    groups = []
    for g in list(doc.Objects):
        try:
            if getattr(g, MARK, None) == key:
                groups.append(g.Name)
        except ReferenceError:
            continue
    for gname in groups:
        g = doc.getObject(gname)
        if g is None:
            continue
        names = []
        for o in list(g.Group):
            names += [b.Name for b in list(getattr(o, "OutList", []) or [])
                      if b.TypeId == "Part::Feature" and b.Label.startswith("Base ")]
            names.append(o.Name)
        for nm in dict.fromkeys(names):
            if doc.getObject(nm) is not None:
                doc.removeObject(nm)
        if doc.getObject(gname) is not None:
            doc.removeObject(gname)


def _group(doc, key, label):
    """Grupo nuevo marcado como generado por RedAire."""
    g = doc.addObject("App::DocumentObjectGroup", "BIM")
    g.Label = label
    g.addProperty("App::PropertyString", MARK, "RedAire", "Grupo generado: se regenera entero")
    setattr(g, MARK, key)
    return g


def _with_ports(el, enc, net_name, flows):
    """Añade a un elemento su IdRedAire y las propiedades de puertos (Puertos, Conexiones y el caudal y la velocidad
    en cada boca). El IdRedAire lo llevan todos: por él se sabe de qué red es cada elemento."""
    el.props["IdRedAire"] = ("IfcText", key_id(net_name, el.key))
    for name, value in enc.get(el.key, {}).items():
        el.props[name] = ("IfcText", value or "-")
    if el.key in enc and flows.get(el.key):
        el.props["PuertosCalculo"] = ("IfcText", flows[el.key])
    return el


def _store_circuits(group, circuits):
    """Guarda en el grupo BIM los totales de sus circuitos. Se guardan al generar el modelo, no al exportar: así son
    los del mismo cálculo que los elementos, y siguen ahí al reabrir el documento."""
    group.addProperty("App::PropertyString", CIRCUITS, "RedAire", "Totales de cálculo de cada circuito (JSON)")
    setattr(group, CIRCUITS, json.dumps(circuits, ensure_ascii=False))


def circuit_context(doc) -> list:
    """Totales de los circuitos guardados en los grupos BIM, para ifc_post (context["circuitos"])."""
    out = []
    for g in doc.Objects:
        if getattr(g, MARK, None) and getattr(g, CIRCUITS, ""):
            try:
                out += json.loads(getattr(g, CIRCUITS))
            except ValueError:
                continue
    return out


def _component(doc, shape, el, group):
    """Componente BIM con forma, IfcType y propiedades, dentro del grupo."""
    import Arch
    base = doc.addObject("Part::Feature", "Base")
    base.Label = f"Base {el.name}"
    base.Shape = shape
    comp = Arch.makeComponent(base)
    comp.IfcType = el.ifc_type
    comp.Label = el.name
    comp.IfcProperties = el.ifc_properties()
    group.addObject(comp)
    if App.GuiUp:
        base.ViewObject.Visibility = False
        try:                                   # color por tipo (core/colors.py)
            from ..core.colors import palette
            comp.ViewObject.ShapeColor = palette(load_config(objects.CONFIG_PATH))[el.category]
        except Exception:
            pass
    return comp


def make_bim(doc, nets=None, spaces: bool = True, structure: bool = True) -> dict:
    """Crea (o regenera) el modelo BIM de las redes calculadas y de los recuperadores.

    Mientras se crea, FreeCAD admite etiquetas repetidas: si no, renombra «T1 Ø315» de la segunda red a
    «T1 Ø316» y el nombre del IFC mentiría sobre la medida. Luego se deja la preferencia como estaba.

    Tampoco deja que BIM calcule el área horizontal y vertical de cada componente (MaxComputeAreas = 0): proyecta
    cada cara curva con TechDraw y, en un garaje de dos plantas (unos 250 conductos, piezas y rejillas), la
    exportación pasaba de 10 minutos. Esas áreas no van al IFC de una red de conductos."""
    try:
        prm = App.ParamGet("User parameter:BaseApp/Preferences/Document")
        old = prm.GetBool("DuplicateLabels", False)
        prm.SetBool("DuplicateLabels", True)
    except Exception:
        prm = None
    try:
        with _sin_areas():
            return _make_bim(doc, nets, (spaces, structure))
    finally:
        if prm is not None:
            prm.SetBool("DuplicateLabels", old)


class _sin_areas:
    """Mientras dura, BIM no calcula las áreas de los componentes (MaxComputeAreas = 0); luego la deja como
    estaba (ver make_bim)."""

    def __enter__(self):
        try:
            self.arch = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Arch")
            self.had = "MaxComputeAreas" in (self.arch.GetInts() or [])
            self.old = self.arch.GetInt("MaxComputeAreas", 20)
            self.arch.SetInt("MaxComputeAreas", 0)
        except Exception:
            self.arch = None
        return self

    def __exit__(self, *exc):
        if self.arch is not None:
            if self.had:
                self.arch.SetInt("MaxComputeAreas", self.old)
            else:
                self.arch.RemInt("MaxComputeAreas")
        return False


def _make_bim(doc, nets=None, opts=(True, True)) -> dict:
    nets = nets or [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Network"]
    cfg = load_config(objects.CONFIG_PATH)
    summary = {"redes": 0, "elementos": 0, "avisos": []}
    circuits_of = {}
    try:                                 # conexiones de agua, condensados y eléctrica de los equipos
        from .commands import equipment_ports
        eports = [(o.Name, ps) for o, ps in equipment_ports(doc, store=False)]
    except Exception:
        eports = []
    roots = {}                       # red -> (id del elemento raíz, puerto, punto, tipo de red)
    for n in nets:
        if n.Name not in objects.RESULTS:
            summary["avisos"].append(f"{n.Label}: sin calcular, no va al BIM")
            continue
        net, res = objects.RESULTS[n.Name]
        st = net.settings
        circuits_of[n.Name] = st.circuit_label
        _clear(doc, n.Name)
        g = _group(doc, n.Name, f"BIM · {st.circuit_label or n.Label}")
        pl = plan(net, res, cfg)
        solids = dict(objects.element_solids(net, res, cfg, pl))
        src = getattr(n.Proxy, "_source_obj", None)
        pp = plan_ports(net, res, pl, st, has_fan=src is not None)
        enc = encode(pp, n.Name)
        flows = port_values(net, res, pl)
        _store_circuits(g, [{"circuito": st.circuit_label, "red": n.Name, "nombre": n.Label, "pset": CIRCUIT_PSET,
                             "props": circuit_props(net, res, st)}])
        summary["avisos"] += [f"{n.Label}: {x}" for x in pp.notes]
        if pp.root:
            roots[n.Name] = (key_id(n.Name, pp.root[0]), pp.root[1], pp.root[2], st.system)
        terms = {o.Label: o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"}
        tokens = element_tokens(net, res, pl, {k: o.Name for k, o in terms.items()})
        uid = doc_uid(doc)
        for el in network_elements(net, res, pl, st):
            if el.key[0] in ("seg", "fit", "ins", "reg", "tapa"):
                shape = solids.get(el.key)
                if shape is not None and el.key[0] == "seg" and len(getattr(shape, "Solids", [])) > 1:
                    shape = shape.Solids[0]          # flexible: al IFC va el tubo, sin los anillos del dibujo
            else:
                # rejilla/difusor dibujado por la red; si no hay, el marcador del objeto
                shape = solids.get(("term", el.key[1]))
                if shape is None:
                    t = terms.get(res.terminals[el.key[1]].name)
                    shape = t.Shape if t is not None else None
            if shape is None:
                summary["avisos"].append(f"{el.name}: sin geometría")
                continue
            tags = list(getattr(n, "RedAireEtiquetas", []) or [])     # etiquetas libres de la red y del terminal
            if el.key[0] == "term":
                t = terms.get(res.terminals[el.key[1]].name)
                tags += list(getattr(t, "RedAireEtiquetas", []) or []) if t is not None else []
            if tags:
                el.props["Etiquetas"] = ("IfcText", " | ".join(sorted(set(tags))))
            if el.key[0] == "seg":                  # conducto EI o foseado (FireRating y cómo)
                try:
                    from .fire_duct_tool import ifc_props
                    for k, v in ifc_props(doc, n.Name, el.key[1]).items():
                        if v:
                            el.props[k if k == "FireRating" else f"ProteccionFuego_{k}"] = ("IfcLabel", v)
                except Exception:
                    pass
            el.props["GuidRedAire"] = ("IfcText", stable(uid, n.Name, tokens.get(el.key, repr(el.key))))
            _component(doc, shape, _with_ports(el, enc, n.Name, flows), g)
            summary["elementos"] += 1
        if src is not None:
            fel = _with_ports(fan_element(res, st, src.Label), enc, n.Name, flows)
            extra = dict(eports).get(src.Name) if eports else None
            if extra:                                   # agua, condensados y eléctrica del fancoil
                cur = fel.props.get("Puertos", ("IfcText", "-"))[1]
                fel.props["Puertos"] = ("IfcText", ";".join([x for x in [cur] if x and x != "-"] +
                                                            [p.ifc() for p in extra]))
            ftags = sorted(set(list(getattr(n, "RedAireEtiquetas", []) or []) +
                               list(getattr(src, "RedAireEtiquetas", []) or [])))
            if ftags:
                fel.props["Etiquetas"] = ("IfcText", " | ".join(ftags))
            for prop, key in (("TemperaturaHumos", "ClaseHumos"), ("Montaje", "Montaje"),
                              ("Ubicacion", "Ubicacion"), ("Catalogo", "Catalogo")):
                v = getattr(src, prop, "")
                if v:                                   # garaje: F300 60, colgado/suelo, inmerso o no en humos
                    fel.props[key] = ("IfcLabel", str(v))
            from .objects import parallel
            if parallel(src) > 1:                       # n cajas iguales en paralelo (un solo IfcFan dibujado)
                fel.props["EnParalelo"] = ("IfcLabel", f"{parallel(src)} ventiladores iguales en paralelo")
            acc = list(getattr(src, "AccesoriosMontaje", []) or [])
            if acc:                                     # accesorios de montaje (van en la forma del ventilador)
                fel.props["Accesorios"] = ("IfcText", " | ".join(acc))
            k = parallel(src)
            units = list(src.Shape.childShapes()) if k > 1 and not src.Shape.isNull() else []
            if k > 1 and len(units) == k + 1:          # + colector de descarga hacia la vertical
                from ..core.bim import BimElement
                col = BimElement(("fancol",), "Duct Fitting", f"Colector de descarga {src.Label}", "JUNCTION",
                                 list(fel.circuits), {"Descripcion": ("IfcLabel", f"Colector que junta las bocas de "
                                                                      f"descarga de las {k} cajas hacia la vertical"),
                                                      "GuidRedAire": ("IfcText", stable(uid, "equipo", f"{src.Name}#col"))})
                _component(doc, units.pop(), col, g)
                summary["elementos"] += 1
            if k > 1 and len(units) == k:              # n cajas en paralelo: un IfcFan por caja, cada uno con Q/n
                import copy
                for i, sh in enumerate(units):
                    el_ = copy.deepcopy(fel)
                    el_.name = f"{fel.name} ({i + 1}/{k})"
                    el_.props = dict(fel.props)
                    if res.q_total:
                        el_.props["Caudal_m3h"] = ("IfcReal", res.q_total / k)
                    if i:                                # las conexiones a la red, solo en la primera
                        for key_ in ("Puertos", "Conexiones", "PuertosCalculo"):
                            el_.props.pop(key_, None)
                        el_.props["IdRedAire"] = ("IfcText", f"{key_id(n.Name, fel.key)}:{i + 1}")
                    el_.props["GuidRedAire"] = ("IfcText", stable(uid, "equipo", src.Name) if i == 0 else
                                                stable(uid, "equipo", f"{src.Name}#{i + 1}"))
                    _component(doc, sh, el_, g)
                    summary["elementos"] += 1
            else:
                fel.props["GuidRedAire"] = ("IfcText", stable(uid, "equipo", src.Name))
                _component(doc, src.Shape, fel, g)
                summary["elementos"] += 1
        summary["redes"] += 1
    recs = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Recovery" and o.Name in objects.EQUIP_RESULTS]
    if recs:
        _clear(doc, "equipos")
        g = _group(doc, "equipos", "BIM · Equipos")
        for r in recs:
            linked = [getattr(r, p) for p, _ in objects.NET_LINKS if getattr(r, p, None) is not None]
            circ = [circuits_of.get(n.Name, "") for n in linked]
            el = recovery_element(objects.EQUIP_RESULTS[r.Name], r.Label, [c for c in circ if c])
            ports, conns = [], []
            for n in linked:                          # una boca por red, unida al primer elemento
                if n.Name not in roots:
                    continue
                rid, rport, pt, system = roots[n.Name]
                direction = "SOURCE" if system in POSITIVE_SYSTEMS else "SINK"
                ports.append(f"{system},{direction},{pt[0]:.1f},{pt[1]:.1f},{pt[2]:.1f}")
                conns.append(f"{system}>{rid}#{rport}")
            ports += [p.ifc() for p in dict(eports).get(r.Name, [])]
            el.props.update({"GuidRedAire": ("IfcText", stable(doc_uid(doc), "equipo", r.Name)),
                             "IdRedAire": ("IfcText", f"equipos:rec:{r.Name}"),
                             "Puertos": ("IfcText", ";".join(ports) or "-"),
                             "Conexiones": ("IfcText", ";".join(conns) or "-")})
            _component(doc, r.Shape, el, g)
            summary["elementos"] += 1
    _garage_bim(doc, summary, *opts)
    doc.recompute()
    return summary


def _space_shape(doc, o):
    """IfcSpace de la zona de garaje: su contorno extruido la altura libre de su planta (sin ella, hasta la planta
    de encima; 3 m si no hay)."""
    import FreeCAD as App
    import Part
    from . import floors as fl
    pts = list(o.Puntos)
    z0 = float(pts[0].z)
    f = fl.floor_for_z(doc, z0 + 1.0)
    h = fl.altura_libre(f) if f is not None else 0.0      # la altura libre de su planta, si se ha dado
    if h <= 0:
        above = sorted(float(g.Cota) for g in fl.floors(doc) if float(g.Cota) > z0 + 1.0)
        h = (above[0] - z0) if above else 3000.0
    face = Part.Face(Part.makePolygon(pts + [pts[0]]))
    return face.extrude(App.Vector(0, 0, h))


def _floor_label(doc, o) -> str:
    """Nombre de la planta de un objeto por su cota (vacío si no hay plantas)."""
    from . import floors as fl
    try:
        f = fl.floor_for_z(doc, float(o.Placement.Base.z))
    except Exception:
        f = None
    return f.Label if f is not None else ""


def _garage_bim(doc, summary, want_spaces: bool = True, want_structure: bool = True) -> None:
    """Grupo «BIM · Garaje y accesorios»: detectores y central de CO, cuadros de mando y de bomberos, rejillas
    de admisión natural, silenciadores, zonas de garaje (IfcSpace) y vigas y pilares dibujados en RedAire (los
    tomados del modelo BIM ya están en él: no se duplican), cada uno con su IfcType y sus datos."""
    from ..core.bim import garage_element, natural_circuits
    items = []
    for o in doc.Objects:
        t = objects.proxy_type(o)
        if t == "RedAire_CODetector":
            el = objects.co_element(o)
            kind = {"central": "central_co", "panel de alarma": "panel_alarma"}.get(el) or \
                ("co_no2" if "NO2" in str(getattr(o, "Gases", "")) else "co")
            items.append((o, garage_element(kind, o.Label,
                                            {"Modelo": getattr(o, "Modelo", ""),
                                             "AlturaSobreSuelo": float(getattr(o.AlturaSobreSuelo, "Value",
                                                                               o.AlturaSobreSuelo))})))
        elif t == "RedAire_FanPanel":
            bomb = getattr(o, "TipoCuadro", "mando") == "bomberos"
            items.append((o, garage_element("bomberos" if bomb else "cuadro", o.Label,
                                            {"Modelo": getattr(o, "Modelo", ""),
                                             "Arranque": "" if bomb else getattr(o, "Arranque", ""),
                                             "ControlHumo": "sí" if getattr(o, "ControlHumo", False) else "no"})))
        elif t == "RedAire_NaturalOpening":
            q = float(getattr(o, "Caudal", 0) or 0)
            data = {"Modelo": getattr(o, "ModeloRejilla", ""), "Medida": getattr(o, "Medida", ""),
                    "Caudal_m3h": q}
            fl_ = _floor_label(doc, o)
            # sistema «Admisión natural» de su planta (IfcDistributionSystem) y su ΔP de catálogo, como las
            # rejillas de las redes (IDS «Rejillas y difusores»); sin caudal repartido no hay ΔP: no se escribe 0
            data.update({"Circuito": f"Admisión natural · {fl_ or 'sin planta'}", "SistemaIfc": "VENTILATION",
                         "TipoRed": "Admisión"})
            if q > 0 and float(getattr(o, "PerdidaCarga", 0) or 0) > 0:
                data["DP_terminal_Pa"] = float(o.PerdidaCarga)
            items.append((o, garage_element("natural", o.Label, data)))
        elif t == "RedAire_GarageZone" and len(getattr(o, "Puntos", []) or []) >= 3 and want_spaces:
            items.append((o, garage_element("zona", o.Label, {"Area_m2": float(getattr(o, "Area", 0) or 0),
                                                              "Planta": getattr(o, "Planta", "")})))
        elif t == "RedAire_Room" and len(getattr(o, "Puntos", []) or []) >= 3 and want_spaces:
            items.append((o, garage_element("local", o.Label, {
                "Tipo": getattr(o, "Tipo", ""), "Area_m2": float(getattr(o, "Area", 0) or 0),
                "Planta": getattr(o, "Planta", ""), "CaudalExigido_m3h": float(getattr(o, "CaudalExigido", 0) or 0),
                "RiesgoEspecial": getattr(o, "RiesgoEspecial", "")})))
        elif t == "RedAire_FanRoom" and len(getattr(o, "Puntos", []) or []) >= 3 and want_spaces:
            items.append((o, garage_element("local", o.Label, {
                "Tipo": "Sala de ventiladores", "Area_m2": float(getattr(o, "Area", 0) or 0),
                "Planta": getattr(o, "Planta", ""), "AlturaLibre_mm": float(getattr(o, "AlturaLibre", 0) or 0),
                "SalaPlenum": "Sí (el ventilador aspira de la sala)" if getattr(o, "Plenum", False) else None,
                "FireRating": _plenum_rating(o)})))
        elif t == "RedAire_DwellingRoom" and len(getattr(o, "Puntos", []) or []) >= 3 and want_spaces:
            items.append((o, garage_element("local_vivienda", o.Label, {
                "Tipo": getattr(o, "TipoLocal", ""), "Vivienda": getattr(o, "Vivienda", ""),
                "Area_m2": float(getattr(o, "Area", 0) or 0), "Planta": getattr(o, "Planta", ""),
                "CaudalAdmision_ls": float(getattr(o, "CaudalAdmision", 0) or 0),
                "CaudalExtraccion_ls": float(getattr(o, "CaudalExtraccion", 0) or 0),
                "Abertura": getattr(o, "Abertura", "")})))
        elif t == "RedAire_FireZone" and want_spaces:
            from .sectores_tool import datos_ifc
            items.append((o, garage_element("sector", o.Label, datos_ifc(o))))
        elif t == "RedAire_Structure" and not getattr(o, "OrigenBIM", "") and want_structure:
            kind = "pilar" if getattr(o, "Tipo", "viga") == "pilar" else "viga"
            items.append((o, garage_element(kind, o.Label, {"Planta": getattr(o, "Planta", ""),
                                                            "Descuelgue_mm": float(getattr(o, "Descuelgue", 0) or 0)
                                                            if kind == "viga" else None})))
        elif t == "RedAire_ExtraLoss" and getattr(o, "Silenciador", "no") not in ("no", ""):
            items.append((o, garage_element("silenciador", o.Label,
                                            {"Serie": o.Silenciador, "Diametro": o.SilDiametro,
                                             "Longitud": o.SilLongitud})))
    if not items:
        return
    for o, el in items:                              # cada elemento cuelga de su planta (IfcBuildingStorey)
        if "Planta" not in el.props:
            fl_ = _floor_label(doc, o)
            if fl_:
                el.props["Planta"] = ("IfcLabel", fl_)
    _clear(doc, "garaje")
    g = _group(doc, "garaje", "BIM · Garaje y accesorios")
    _store_circuits(g, natural_circuits([el for _, el in items]))
    uid = doc_uid(doc)
    for o, el in items:
        el.props["GuidRedAire"] = ("IfcText", stable(uid, "garaje", o.Name))
        try:
            if objects.proxy_type(o) == "RedAire_FanRoom":
                from .fan_room_tool import room_solid
                shape = room_solid(o)                  # IfcSpace con su altura libre
            elif objects.proxy_type(o) == "RedAire_FireZone":
                from .sectores_tool import solido
                shape = solido(doc, o)
            elif objects.proxy_type(o) in ("RedAire_GarageZone", "RedAire_Room", "RedAire_DwellingRoom"):
                shape = _space_shape(doc, o)
            else:
                if getattr(o, "Shape", None) is None:
                    o.Proxy.execute(o)
                shape = o.Shape.copy()
            _component(doc, shape, el, g)
            summary["elementos"] += 1
        except Exception as e:                       # tipo IFC no disponible en esta versión de FreeCAD
            summary["avisos"].append(f"{o.Label}: no va al BIM ({e})")


def _plenum_rating(room):
    """Sala-plenum: EI t si es sector, si no E300 60 (DB-SI SI 3-8 c). Sala normal: su sector o nada."""
    sec = str(getattr(room, "Sector", "") or "")
    if sec[:2].upper() == "EI":
        return sec
    return "E300 60" if getattr(room, "Plenum", False) else None


def doc_uid(doc) -> str:
    """Identificador del documento para los GlobalId estables (Uid de FreeCAD; si no, su nombre)."""
    return str(getattr(doc, "Uid", "") or doc.Name)


def bim_components(doc):
    """Componentes de los grupos BIM generados (lo que se exporta a IFC)."""
    out = []
    for g in doc.Objects:
        if getattr(g, MARK, None):
            out += [o for o in g.Group if hasattr(o, "IfcType")]
    return out


def export_ifc(doc, path) -> dict:
    """Exporta los componentes BIM a IFC y añade sistemas y tipos predefinidos."""
    objs = bim_components(doc)
    if not objs:
        raise ValueError("No hay modelo BIM: usa antes 'Generar modelo BIM'")
    try:
        from importers import exportIFC as exp      # FreeCAD 1.x
    except ImportError:
        import importIFC as exp                     # FreeCAD 0.21
    with _sin_areas():                              # el exportador vuelve a ejecutar cada componente
        exp.export(objs, path)
    try:
        from ..ifc_post import postprocess
        from .openbim import export_context
        ctx = export_context(doc)
        ctx["circuitos"] = circuit_context(doc)
        info = postprocess(path, context=ctx)
    except ImportError:
        info = {"sistemas": [], "tipos": 0,
                "aviso": "Sin IfcOpenShell: el IFC no lleva sistemas ni tipos predefinidos"}
    info["elementos"] = len(objs)
    info["ids"] = check_ids(path)
    return info


def check_ids(path: str) -> dict:
    """Comprueba el IFC con el IDS de RedAire (docs/ids/redaire.ids) si está ifctester; informe HTML al lado."""
    import os
    from .. import updater
    ids_path = os.path.join(updater.install_root(), "docs", "ids", "redaire.ids")
    try:
        import ifcopenshell
        import ifctester.ids
    except ImportError:
        return {"ok": None, "nota": "sin ifctester: no se comprueba el IDS (pip install ifctester en el Python de FreeCAD)"}
    if not os.path.exists(ids_path):
        return {"ok": None, "nota": f"no está {ids_path}"}
    spec = ifctester.ids.open(ids_path)
    spec.validate(ifcopenshell.open(path))
    bad = [s.name for s in spec.specifications if s.status is False]
    out = {"ok": not bad, "fallan": bad, "especificaciones": len(spec.specifications)}
    try:                                            # informe de texto (el HTML de ifctester puede tumbar FreeCAD)
        lines = [f"IDS {os.path.basename(ids_path)} sobre {os.path.basename(path)}"]
        for sp in spec.specifications:
            lines.append(f"{'CUMPLE' if sp.status else 'NO CUMPLE'} · {sp.name}")
        txt = os.path.splitext(path)[0] + "_IDS.txt"
        with open(txt, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        out["informe"] = txt
    except Exception:
        pass
    return out
