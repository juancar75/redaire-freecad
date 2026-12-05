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

import FreeCAD as App

from ..core import load_config
from ..core.bim import fan_element, network_elements, recovery_element
from ..core.geom3d import plan
from ..core.model import POSITIVE_SYSTEMS
from ..core.ports import encode, key_id, plan_ports
from ..core.ifcguid import element_tokens, stable
from . import objects

MARK = "RedAireBIM"          # propiedad que marca los grupos generados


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


def _with_ports(el, enc):
    """Añade a un elemento las propiedades de puertos (IdRedAire, Puertos, Conexiones)."""
    for name, value in enc.get(el.key, {}).items():
        el.props[name] = ("IfcText", value or "-")
    return el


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


def make_bim(doc, nets=None) -> dict:
    """Crea (o regenera) el modelo BIM de las redes calculadas y de los recuperadores.

    Mientras se crea, FreeCAD admite etiquetas repetidas: si no, renombra «T1 Ø315» de la segunda red a
    «T1 Ø316» y el nombre del IFC mentiría sobre la medida. Luego se deja la preferencia como estaba."""
    try:
        prm = App.ParamGet("User parameter:BaseApp/Preferences/Document")
        old = prm.GetBool("DuplicateLabels", False)
        prm.SetBool("DuplicateLabels", True)
    except Exception:
        prm = None
    try:
        return _make_bim(doc, nets)
    finally:
        if prm is not None:
            prm.SetBool("DuplicateLabels", old)


def _make_bim(doc, nets=None) -> dict:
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
        summary["avisos"] += [f"{n.Label}: {x}" for x in pp.notes]
        if pp.root:
            roots[n.Name] = (key_id(n.Name, pp.root[0]), pp.root[1], pp.root[2], st.system)
        terms = {o.Label: o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"}
        tokens = element_tokens(net, res, pl, {k: o.Name for k, o in terms.items()})
        uid = doc_uid(doc)
        for el in network_elements(net, res, pl, st):
            if el.key[0] in ("seg", "fit", "ins", "reg"):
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
            el.props["GuidRedAire"] = ("IfcText", stable(uid, n.Name, tokens.get(el.key, repr(el.key))))
            _component(doc, shape, _with_ports(el, enc), g)
            summary["elementos"] += 1
        if src is not None:
            fel = _with_ports(fan_element(res, st, src.Label), enc)
            extra = dict(eports).get(src.Name) if eports else None
            if extra:                                   # agua, condensados y eléctrica del fancoil
                cur = fel.props.get("Puertos", ("IfcText", "-"))[1]
                fel.props["Puertos"] = ("IfcText", ";".join([x for x in [cur] if x and x != "-"] +
                                                            [p.ifc() for p in extra]))
            ftags = sorted(set(list(getattr(n, "RedAireEtiquetas", []) or []) +
                               list(getattr(src, "RedAireEtiquetas", []) or [])))
            if ftags:
                fel.props["Etiquetas"] = ("IfcText", " | ".join(ftags))
            acc = list(getattr(src, "AccesoriosMontaje", []) or [])
            if acc:                                     # accesorios de montaje (van en la forma del ventilador)
                fel.props["Accesorios"] = ("IfcText", " | ".join(acc))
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
    _garage_bim(doc, summary)
    doc.recompute()
    return summary


def _garage_bim(doc, summary) -> None:
    """Grupo «BIM · Garaje y accesorios»: detectores y central de CO, cuadros de mando y de bomberos, rejillas
    de admisión natural y silenciadores, cada uno con su IfcType y sus datos."""
    from ..core.bim import garage_element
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
            items.append((o, garage_element("natural", o.Label,
                                            {"Modelo": getattr(o, "ModeloRejilla", ""),
                                             "Medida": getattr(o, "Medida", ""),
                                             "Caudal_m3h": float(getattr(o, "Caudal", 0) or 0)})))
        elif t == "RedAire_ExtraLoss" and getattr(o, "Silenciador", "no") not in ("no", ""):
            items.append((o, garage_element("silenciador", o.Label,
                                            {"Serie": o.Silenciador, "Diametro": o.SilDiametro,
                                             "Longitud": o.SilLongitud})))
    if not items:
        return
    _clear(doc, "garaje")
    g = _group(doc, "garaje", "BIM · Garaje y accesorios")
    uid = doc_uid(doc)
    for o, el in items:
        el.props["GuidRedAire"] = ("IfcText", stable(uid, "garaje", o.Name))
        try:
            if getattr(o, "Shape", None) is None:
                o.Proxy.execute(o)
            _component(doc, o.Shape.copy(), el, g)
            summary["elementos"] += 1
        except Exception as e:                       # tipo IFC no disponible en esta versión de FreeCAD
            summary["avisos"].append(f"{o.Label}: no va al BIM ({e})")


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
    exp.export(objs, path)
    try:
        from ..ifc_post import postprocess
        from .openbim import export_context
        info = postprocess(path, context=export_context(doc))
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
