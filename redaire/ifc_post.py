# SPDX-License-Identifier: GPL-3.0-or-later
"""Retoque del IFC que exporta FreeCAD: sistemas por circuito y tipos predefinidos.

El exportador de FreeCAD escribe cada componente con su clase (IfcDuctSegment...) y el Pset
``RedAire_Calculo``, pero no los sistemas ni el PredefinedType. Aquí, con IfcOpenShell (lo
lleva FreeCAD 1.x para su IFC), se:

- crea un **IfcDistributionSystem** por circuito (propiedad ``Circuito`` del Pset; un
  recuperador puede estar en varios, separados por " | "), con su tipo IFC4 (VENTILATION o
  EXHAUST, propiedad ``SistemaIfc``) y su IfcRelAssignsToGroup, y se enlaza al edificio con
  IfcRelServicesBuildings si lo hay;
- pone en cada elemento el **PredefinedType** guardado en ``TipoPredefinido`` (BEND,
  TRANSITION, GRILLE, RIGIDSEGMENT...), si es válido para su clase;
- crea los **IfcDistributionPort** de cada elemento (propiedad ``Puertos``: nombre, sentido y
  posición en mm), anidados con IfcRelNests, y los une con **IfcRelConnectsPorts** según
  ``Conexiones`` (``puerto>IdRedAire#puerto``; ver core/ports.py). Los puertos de agua, condensados,
  refrigerante y eléctrica de los equipos (core/equip_ports.py) llevan su tipo (PIPE, CABLE) y su
  sistema (CHILLEDWATER, HEATING, DRAINAGE, REFRIGERATION, ELECTRICAL); después se borran esas dos
  propiedades auxiliares del Pset (queda ``IdRedAire`` para la trazabilidad);
- mete cada elemento en su **IfcBuildingStorey** según ``Planta`` (la crea si no existe);
- añade datos **estándar IFC4** que leen otros programas: Qto_DuctSegmentBaseQuantities
  (Length, GrossCrossSectionArea), Pset_AirTerminalOccurrence (AirFlowRate, AirflowType) y
  Pset_ManufacturerTypeInformation (Manufacturer, ModelLabel) de terminales y equipos de catálogo.

Lo que se exige al IFC está escrito en ``docs/ids/redaire.ids`` (IDS 1.0) y se comprueba en CI.

No depende de FreeCAD: se prueba con ficheros IFC hechos con IfcOpenShell.
"""
from __future__ import annotations

from collections import OrderedDict
from typing import Dict

from .core.equip_ports import parse_ifc

PSET = "RedAire_Calculo"
CALC_PSETS = (PSET, "RedAgua_Calculo")          # el de cálculo de cada banco: se leen igual


def _pset(product) -> Dict[str, object]:
    """Propiedades del Pset de cálculo de un producto (CALC_PSETS; {} si no lo tiene)."""
    out = {}
    for rel in getattr(product, "IsDefinedBy", []) or []:
        if rel.is_a("IfcRelDefinesByProperties"):
            ps = rel.RelatingPropertyDefinition
            if ps.is_a("IfcPropertySet") and ps.Name in CALC_PSETS:
                for p in ps.HasProperties:
                    if p.is_a("IfcPropertySingleValue") and p.NominalValue is not None:
                        out[p.Name] = p.NominalValue.wrappedValue
    return out


def _neg_reals(f) -> int:
    """IfcReal negativos (p. ej. la corrección UNE 92315 de una derivación): el exportador de FreeCAD los deja en 0,
    así que core/bim los escribe como texto «IfcReal:-0.455»; aquí vuelven a ser IfcReal."""
    from .core.bim import NEG_REAL
    n = 0
    for p in f.by_type("IfcPropertySingleValue"):
        v = p.NominalValue
        if v is not None and v.is_a("IfcLabel") and str(v.wrappedValue).startswith(NEG_REAL):
            try:
                p.NominalValue = f.create_entity("IfcReal", float(str(v.wrappedValue)[len(NEG_REAL):]))
                n += 1
            except ValueError:
                pass
    return n


def _enum_items(f, entity: str):
    """Valores posibles del PredefinedType de una clase en el esquema del fichero."""
    import ifcopenshell
    schema = ifcopenshell.ifcopenshell_wrapper.schema_by_name(f.schema)
    decl = schema.declaration_by_name(entity)
    for a in decl.all_attributes():
        if a.name() == "PredefinedType":
            t = a.type_of_attribute()
            while hasattr(t, "declared_type") and not hasattr(t, "enumeration_items"):
                t = t.declared_type()
            return set(t.enumeration_items()) if hasattr(t, "enumeration_items") else set()
    return set()


def postprocess(path: str, out_path: str = None, context: dict = None) -> dict:
    """Añade sistemas y tipos predefinidos al IFC. Devuelve un resumen {'sistemas', 'tipos'...}.

    ``context`` (openBIM, opcional): {"doc": identificador del documento, "plantas": {nombre: {"cota": mm,
    "guid": GlobalId de la planta de arquitectura o None}}, "proyecto" / "emplazamiento" / "edificio":
    {"nombre", "guid"}}: GlobalId estables, plantas con su cota y los mismos nombres y GlobalId que el modelo
    de arquitectura, para que se federen. "coordenadas": dónde va el modelo (core/georef.escribe). "circuitos": totales de cálculo de cada red (ver _circuits)."""
    import ifcopenshell
    import ifcopenshell.guid
    context = context or {}
    f = ifcopenshell.open(path)
    owner = (f.by_type("IfcOwnerHistory") or [None])[0]
    _dbg("globalids")
    n_guid = _globalids(f)
    _dbg("spatial")
    _spatial(f, context)
    _neg_reals(f)
    _dbg("sistemas")
    systems: "OrderedDict[str, list]" = OrderedDict()
    sys_enum: Dict[str, str] = {}
    typed = 0
    for prod in f.by_type("IfcProduct"):
        props = _pset(prod)
        if not props:
            continue
        pre = props.get("TipoPredefinido")
        if pre and pre in _enum_items(f, prod.is_a()):
            prod.PredefinedType = pre
            typed += 1
            if pre == "USERDEFINED" and props.get("TipoUsuario") and hasattr(prod, "ObjectType"):
                prod.ObjectType = str(props["TipoUsuario"])     # p. ej. registros (UNE-EN 12097)
        for circ in str(props.get("Circuito", "")).split(" | "):
            circ = circ.strip()
            if not circ or circ == "-":
                continue
            systems.setdefault(circ, []).append(prod)
            if "SistemaIfc" in props:
                sys_enum.setdefault(circ, str(props["SistemaIfc"]))
    valid = _enum_items(f, "IfcDistributionSystem")
    buildings = f.by_type("IfcBuilding")
    for circ, prods in systems.items():
        enum = sys_enum.get(circ, "VENTILATION")
        s = f.createIfcDistributionSystem(_sguid(context, "sistema", circ), owner, circ, "Generado por RedAire",
                                          None, f"RedAire: {circ}", enum if enum in valid else "NOTDEFINED")
        f.createIfcRelAssignsToGroup(ifcopenshell.guid.new(), owner, f"Elementos de {circ}", None, prods, None, s)
        if buildings:
            f.createIfcRelServicesBuildings(ifcopenshell.guid.new(), owner, None, None, s, buildings[:1])
    _dbg("circuitos")
    n_circ = _circuits(f, owner, context)
    _units(f)
    _dbg("puertos")
    n_ports, n_links = _ports(f, owner, sys_enum)
    _dbg("aux")
    _drop_aux(f)
    _dbg("plantas")
    storeys = _storeys(f, owner, context)
    _dbg("sectores")
    n_sec = _sectores(f, owner, context)
    _dbg("estandar")
    std = _standard(f, owner)
    _dbg("materiales")
    n_mat = _materials(f, owner)
    _dbg("aislamientos")
    n_cov = _coverings(f, owner)
    _dbg("clasificacion")
    n_cls = _classify(f, owner)
    _dbg("colores")
    painted = _colors(f)
    if context.get("coordenadas"):
        _dbg("coordenadas")
        from .core import georef
        georef.escribe(f, context["coordenadas"])
    _dbg("escribir")
    f.write(out_path or path)
    _dbg("fin")
    return {"sistemas": list(systems), "tipos": typed, "puertos": n_ports, "conexiones": n_links,
            "plantas": storeys, "estandar": std, "colores": painted,
            "aislamientos": n_cov, "materiales": n_mat, "clasificados": n_cls, "globalid_estables": n_guid,
            "circuitos": n_circ, "sectores_incendio": n_sec,
            "coordenadas": context.get("frase_coordenadas", "")}


def _sectores(f, owner, context) -> int:
    """Zonas de incendio (IfcSpatialZone FIRESAFETY): cada una referida a su planta, translúcida para que no tape la red, y las
    de un mismo sector, juntas en un IfcZone (un garaje de varias plantas es uno solo)."""
    import ifcopenshell.api
    import ifcopenshell.guid
    zonas = [(z, _pset(z)) for z in f.by_type("IfcSpatialZone")]
    zonas = [(z, p) for z, p in zonas if p.get("ClaseIncendio")]
    if not zonas:
        return 0
    ids = {z.id() for z, _p in zonas}
    for rel in list(f.by_type("IfcRelContainedInSpatialStructure")):       # no es un elemento contenido: se refiere
        resto = [e for e in rel.RelatedElements if e.id() not in ids]
        if not resto:
            f.remove(rel)
        elif len(resto) != len(rel.RelatedElements):
            rel.RelatedElements = resto
    plantas = {s.Name: s for s in f.by_type("IfcBuildingStorey")}
    sectores: "OrderedDict[str, list]" = OrderedDict()
    estilos: Dict[str, object] = {}
    for z, p in zonas:
        z.LongName = str(p.get("Uso", "")) or None
        z.ObjectType = str(p["ClaseIncendio"])
        if p.get("SectorIncendio"):
            sectores.setdefault(str(p["SectorIncendio"]), []).append((z, p))
        clase = str(p["ClaseIncendio"])
        if clase not in estilos:
            r, g, b = ZONA_RGB.get(clase, ZONA_RGB["duda"])
            st = ifcopenshell.api.run("style.add_style", f, name=f"RedAire · zona de incendio, {clase}")
            ifcopenshell.api.run("style.add_surface_style", f, style=st, ifc_class="IfcSurfaceStyleShading", attributes={
                "SurfaceColour": {"Name": None, "Red": r, "Green": g, "Blue": b}, "Transparency": 0.8})
            estilos[clase] = st
        for rep in (z.Representation.Representations if z.Representation is not None else ()):
            for item in _items(rep):
                for si in list(getattr(item, "StyledByItem", []) or []):
                    f.remove(si)
            ifcopenshell.api.run("style.assign_representation_styles", f, shape_representation=rep, styles=[estilos[clase]])
    for nombre in OrderedDict.fromkeys(str(p.get("Planta", "")) for _z, p in zonas):
        if nombre in plantas:
            f.createIfcRelReferencedInSpatialStructure(ifcopenshell.guid.new(), owner, None, None,
                                                       [z for z, p in zonas if str(p.get("Planta", "")) == nombre], plantas[nombre])
    for nombre, zs in sectores.items():
        g = f.createIfcZone(_sguid(context, "sector", nombre), owner, f"Sector {nombre}", "Propuesto con RedAire", "Sector de incendio",
                            nombre)
        f.createIfcRelAssignsToGroup(ifcopenshell.guid.new(), owner, None, None, [z for z, _p in zs], None, g)
        eis = {str(p.get("FireRating", "")) for _z, p in zs}
        _add_pset(f, owner, [g], "RedAire_Sector", [
            f.createIfcPropertySingleValue(n, None, _value(f, n, t, v), None) for n, t, v in (
                ("FireRating", "IfcLabel", eis.pop() if len(eis) == 1 else None),
                ("AreaConstruida_m2", "IfcReal", sum(float(p.get("AreaConstruida_m2", 0.0)) for _z, p in zs)),
                ("Plantas", "IfcLabel", ", ".join(OrderedDict.fromkeys(str(p.get("Planta", "")) for _z, p in zs))))])
    return len(zonas)


#: color de las zonas de incendio, como en la vista de FreeCAD
ZONA_RGB = {"sector": (0.95, 0.55, 0.35), "riesgo": (0.85, 0.15, 0.15), "aparte": (0.75, 0.25, 0.55),
            "escalera": (0.20, 0.65, 0.35), "vestibulo": (0.25, 0.50, 0.90), "hueco": (0.55, 0.55, 0.60),
            "nada": (0.80, 0.80, 0.80), "duda": (1.00, 0.85, 0.20)}


def _add_pset(f, owner, objs, name, properties):
    """Un IfcPropertySet compartido por varios objetos (un solo IfcRelDefinesByProperties)."""
    import ifcopenshell.guid
    ps = f.createIfcPropertySet(ifcopenshell.guid.new(), owner, name, None, properties)
    f.createIfcRelDefinesByProperties(ifcopenshell.guid.new(), owner, None, None, objs, ps)
    return ps


def _value(f, name, tipo, v):
    """Valor IFC de una propiedad de circuito (None → «PENDIENTE», nunca un 0), con los decimales de su magnitud."""
    from .core.bim import number_text
    if v is None:
        return f.create_entity("IfcLabel", "PENDIENTE")
    if tipo == "IfcReal":
        return f.create_entity("IfcReal", float(number_text(name, v)))
    if tipo == "IfcInteger":
        return f.create_entity("IfcInteger", int(v))
    return f.create_entity(tipo, str(v)[:255] if tipo == "IfcLabel" else str(v))


def _circuits(f, owner, context) -> int:
    """Totales de cálculo de cada circuito (``context["circuitos"]``: lista de {"circuito", "red", "nombre", "pset",
    "props": {nombre: (tipo IFC, valor)}}).

    El conjunto (RedAire_Circuito) se cuelga una sola vez del IfcDistributionSystem **y de todos sus elementos**: muchos
    visores no enseñan los datos del sistema, y así se ven al pinchar cualquier tramo. Los equipos que están en varios
    circuitos (recuperador) no lo llevan: serían varios conjuntos con el mismo nombre. Si dos redes comparten el nombre
    del circuito, cada una lleva el suyo con el nombre de la red detrás y va a los elementos de esa red (IdRedAire)."""
    entries: "OrderedDict[str, list]" = OrderedDict()
    for c in context.get("circuitos") or []:
        entries.setdefault(str(c.get("circuito") or ""), []).append(c)
    systems = {s.Name: s for s in f.by_type("IfcDistributionSystem")}
    members: Dict[str, list] = {}
    for prod in f.by_type("IfcElement"):
        props = _pset(prod)
        if props.get("Circuito"):
            members.setdefault(str(props["Circuito"]).strip(), []).append((prod, str(props.get("IdRedAire", ""))))
    n = 0
    for circ, cs in entries.items():
        system = systems.get(circ)
        if system is None:
            continue
        for c in cs:
            name = c.get("pset") or "RedAire_Circuito"
            objs = [p for p, rid in members.get(circ, []) if len(cs) == 1 or rid.startswith(f"{c.get('red')}:")]
            if len(cs) > 1:
                name = f"{name} · {c.get('nombre') or c.get('red')}"
            _add_pset(f, owner, [system] + objs, name, [
                f.createIfcPropertySingleValue(k, None, _value(f, k, t, v), None) for k, (t, v) in c["props"].items()])
            n += 1
        if system.PredefinedType == "VENTILATION" and len(cs) == 1:     # estándar IFC4
            pc = c["props"].get("ClasePresion_Pa", (None, None))[1]
            std = [f.createIfcPropertySingleValue("DesignName", None, f.createIfcLabel(circ[:255]), None)]
            if pc is not None:
                std.append(f.createIfcPropertySingleValue("PressureClass", None, f.createIfcPressureMeasure(float(pc)),
                                                          None))
            _add_pset(f, owner, [system], "Pset_DistributionSystemTypeVentilation", std)
    return n


def _units(f) -> None:
    """Unidades del proyecto para los datos estándar (caudal m³/s, presión Pa, velocidad m/s), si no las trae: FreeCAD
    solo escribe longitud, área, volumen y ángulo, y un visor no sabría en qué están."""
    ua = (f.by_type("IfcUnitAssignment") or [None])[0]
    if ua is None:
        return
    have = {getattr(u, "UnitType", None) for u in ua.Units}
    new = []
    metre = second = None

    def si(kind, name):
        return f.createIfcSIUnit(None, kind, None, name)

    def derived(kind, parts):
        new.append(f.createIfcDerivedUnit([f.createIfcDerivedUnitElement(u, e) for u, e in parts], kind, None))

    if "PRESSUREUNIT" not in have:
        new.append(si("PRESSUREUNIT", "PASCAL"))
    if not {"VOLUMETRICFLOWRATEUNIT", "LINEARVELOCITYUNIT"} <= have:
        metre, second = si("LENGTHUNIT", "METRE"), si("TIMEUNIT", "SECOND")
    if "VOLUMETRICFLOWRATEUNIT" not in have:
        derived("VOLUMETRICFLOWRATEUNIT", [(metre, 3), (second, -1)])
    if "LINEARVELOCITYUNIT" not in have:
        derived("LINEARVELOCITYUNIT", [(metre, 1), (second, -1)])
    if new:
        ua.Units = list(ua.Units) + new


def _classify(f, owner) -> int:
    """Clasificación GuBIMClass v1.2 (core/gubimclass.py): IfcClassification + una IfcClassificationReference por
    código, asociada a sus elementos. Devuelve cuántos elementos quedan clasificados."""
    from .core import gubimclass as gbc
    items = []
    smoke = set()
    for prod in f.by_type("IfcElement"):
        props = _pset(prod)
        items.append((prod, props))
        if prod.is_a("IfcFan") and gbc.is_smoke_fan(props):
            smoke.update(c.strip() for c in str(props.get("Circuito", "")).split(" | ") if c.strip())
    groups: "OrderedDict[str, list]" = OrderedDict()
    for prod, props in items:
        circs = {c.strip() for c in str(props.get("Circuito", "")).split(" | ")}
        c = gbc.code(prod.is_a(), getattr(prod, "PredefinedType", None), props, bool(circs & smoke))
        if c:
            groups.setdefault(c, []).append(prod)
    return clasifica(f, owner, groups)


def clasifica(f, owner, groups) -> int:
    """Escribe la clasificación de ``groups`` (código → elementos); también la usa el IFC de RedAgua."""
    import ifcopenshell.guid
    from .core import gubimclass as gbc
    if not groups:
        return 0
    cls = f.createIfcClassification(gbc.SOURCE, gbc.EDITION, None, gbc.NAME,
                                    "Clasificación de elementos constructivos por su función (GuBIMCat)",
                                    gbc.LOCATION, None)
    for c, prods in sorted(groups.items()):
        ref = f.createIfcClassificationReference(None, c, gbc.TITLES.get(c), cls, None, None)
        f.createIfcRelAssociatesClassification(ifcopenshell.guid.new(), owner, f"{gbc.NAME} {c}", None, prods, ref)
    return sum(len(p) for p in groups.values())


def _dbg(step):
    import os
    import sys
    if os.environ.get("REDAIRE_DEBUG_IFC"):
        sys.stderr.write(f"ifc_post: {step}\n")
        sys.stderr.flush()


def _sguid(context, *parts):
    """GlobalId estable con el identificador del documento (nuevo y aleatorio si no hay contexto)."""
    import ifcopenshell.guid
    from redaire.core.ifcguid import stable
    return stable(context["doc"], *parts) if context.get("doc") else ifcopenshell.guid.new()


def _globalids(f) -> int:
    """Pone a cada elemento el GlobalId estable de su propiedad GuidRedAire (que se queda en el Pset, para la
    trazabilidad) y su rótulo en Tag. Si dos coinciden (no debería), el segundo se queda con el que traía."""
    used = {p.GlobalId for p in f.by_type("IfcRoot")}
    n = 0
    for prod in f.by_type("IfcElement") + f.by_type("IfcSpatialZone"):
        props = _pset(prod)
        g = str(props.get("GuidRedAire", "") or "")
        if g and g != prod.GlobalId and g not in used:
            used.discard(prod.GlobalId)
            prod.GlobalId = g
            used.add(g)
            n += 1
        if props and hasattr(prod, "Tag") and not prod.Tag and prod.Name:
            prod.Tag = prod.Name
    return n


def _spatial(f, context) -> None:
    """Nombres y GlobalId de proyecto, emplazamiento y edificio (los del modelo de arquitectura si se dan)."""
    used = {p.GlobalId for p in f.by_type("IfcRoot")}
    for cls, key in (("IfcProject", "proyecto"), ("IfcSite", "emplazamiento"), ("IfcBuilding", "edificio")):
        info = context.get(key) or {}
        ents = f.by_type(cls)
        if not ents or not info:
            continue
        e = ents[0]
        if info.get("nombre"):
            e.Name = info["nombre"]
        g = info.get("guid")
        if g and g != e.GlobalId and g not in used:
            e.GlobalId = g
            used.add(g)


def _colors(f) -> dict:
    """Un IfcSurfaceStyle por tipo (conducto, difusor, rejilla...) asignado a la geometría.

    Sustituye los estilos que pusiera FreeCAD para que todos los visores vean los mismos colores.
    """
    import ifcopenshell.api
    from redaire.core.colors import NAMES, ifc_category, palette
    pal = palette()
    ctx_styles = {}
    count = {}
    for prod in f.by_type("IfcElement"):
        props = _pset(prod)
        if not props or prod.Representation is None:
            continue
        cat = ifc_category(prod.is_a(), getattr(prod, "PredefinedType", "") or "",
                           str(props.get("Tipo", "")) if prod.is_a("IfcAirTerminal") else "",
                           str(props.get("Modelo", "")) if prod.is_a("IfcAirTerminal") else "")
        if cat not in ctx_styles:
            st = ifcopenshell.api.run("style.add_style", f, name=f"RedAire · {NAMES[cat]}")
            r, g, b = pal[cat]
            ifcopenshell.api.run("style.add_surface_style", f, style=st, ifc_class="IfcSurfaceStyleShading",
                                 attributes={"SurfaceColour": {"Name": None, "Red": r, "Green": g, "Blue": b}})
            ctx_styles[cat] = st
        for rep in prod.Representation.Representations:
            for item in _items(rep):
                for si in list(getattr(item, "StyledByItem", []) or []):
                    f.remove(si)
            ifcopenshell.api.run("style.assign_representation_styles", f, shape_representation=rep,
                                 styles=[ctx_styles[cat]])
        count[cat] = count.get(cat, 0) + 1
    return count


def _items(rep):
    """Elementos geométricos de una representación (entrando en los mapeos)."""
    out = []
    for it in rep.Items:
        if it.is_a("IfcMappedItem"):
            out += _items(it.MappingSource.MappedRepresentation)
        else:
            out.append(it)
    return out


AUX = ("Puertos", "Conexiones", "PuertosCalculo")


def _drop_aux(f) -> None:
    """Quita del Pset las propiedades auxiliares ya convertidas en puertos reales."""
    for ps in f.by_type("IfcPropertySet"):
        if ps.Name not in CALC_PSETS:
            continue
        keep = [p for p in ps.HasProperties if p.Name not in AUX]
        gone = [p for p in ps.HasProperties if p.Name in AUX]
        if gone:
            ps.HasProperties = keep
            for p in gone:
                f.remove(p)


def _storeys(f, owner, context=None) -> list:
    """Cuelga cada elemento de la planta (IfcBuildingStorey) de su propiedad Planta. Con ``context``, cada planta
    lleva su cota (Elevation y colocación) y el GlobalId de la planta de arquitectura o uno estable."""
    import ifcopenshell.guid
    context = context or {}
    info = context.get("plantas") or {}
    k = _length_factor(f)
    buildings = f.by_type("IfcBuilding")
    if not buildings:
        return []
    bld = buildings[0]
    existing = {s.Name: s for s in f.by_type("IfcBuildingStorey")}
    by_floor: "OrderedDict[str, list]" = OrderedDict()
    for prod in f.by_type("IfcElement") + f.by_type("IfcSpatialZone"):
        floor = str(_pset(prod).get("Planta", "")).strip()
        if floor and floor != "-":
            by_floor.setdefault(floor, []).append(prod)
    new = []
    for floor, prods in by_floor.items():
        st = existing.get(floor)
        fi = info.get(floor) or {}
        cota = fi.get("cota")
        if st is None:
            z = float(cota) * k if cota is not None else 0.0
            plc = f.createIfcLocalPlacement(bld.ObjectPlacement, f.createIfcAxis2Placement3D(
                f.createIfcCartesianPoint((0.0, 0.0, z)), None, None))
            gid = fi.get("guid") or _sguid(context, "planta", floor)
            if gid in {p.GlobalId for p in f.by_type("IfcRoot")}:
                gid = ifcopenshell.guid.new()
            st = f.createIfcBuildingStorey(gid, owner, floor, "Planta de RedAire",
                                           None, plc, None, None, "ELEMENT", z if cota is not None else None)
            f.createIfcRelAggregates(ifcopenshell.guid.new(), owner, None, None, bld, [st])
            existing[floor] = st
            new.append(floor)
        elif cota is not None and st.Elevation is None:
            st.Elevation = float(cota) * k
        ids = {p.id() for p in prods}
        already = set()                               # ya colgados de esta planta: no se cuelgan dos veces
        for rel in list(f.by_type("IfcRelContainedInSpatialStructure")):
            if rel.RelatingStructure == st:
                already |= {e.id() for e in rel.RelatedElements if e.id() in ids}
                continue
            rest = [e for e in rel.RelatedElements if e.id() not in ids]
            if len(rest) != len(rel.RelatedElements):
                if rest:
                    rel.RelatedElements = rest
                else:
                    f.remove(rel)
        rest = [p for p in prods if p.id() not in already]
        if rest:
            f.createIfcRelContainedInSpatialStructure(ifcopenshell.guid.new(), owner, None, None, rest, st)
    return list(by_floor)


AIRFLOW = {"Impulsión": "SUPPLYAIR", "Retorno": "RETURNAIR", "Extracción": "EXHAUSTAIR",
           "Expulsión": "EXHAUSTAIR", "Admisión": "OTHER"}


def _maker(label: str):
    """'KOOLAIR 21-SVC' -> ('KOOLAIR', '21-SVC'); 'S&P CVHT' -> ('S&P', 'CVHT')."""
    parts = str(label or "").split(" ", 1)
    return (parts[0], parts[1] if len(parts) > 1 else "") if parts[0] and label != "manual" else (None, None)


def _airflow_enum(f):
    """IfcPropertyEnumeration PEnum_AirTerminalAirflowType (una por fichero)."""
    for e in f.by_type("IfcPropertyEnumeration"):
        if e.Name == "PEnum_AirTerminalAirflowType":
            return e
    vals = ["SUPPLYAIR", "RETURNAIR", "EXHAUSTAIR", "OTHER", "NOTKNOWN", "UNSET"]
    return f.createIfcPropertyEnumeration("PEnum_AirTerminalAirflowType", [f.createIfcLabel(v) for v in vals], None)


def _standard(f, owner=None) -> dict:
    """Propiedades y cantidades estándar IFC4 a partir del Pset RedAire_Calculo."""
    import ifcopenshell.api
    import ifcopenshell.util.unit
    from redaire.core.section import Section, parse_label
    lscale = ifcopenshell.util.unit.calculate_unit_scale(f)      # unidad del fichero -> m
    n = {"qto": 0, "terminales": 0, "fabricante": 0}
    for prod in f.by_type("IfcElement"):
        props = _pset(prod)
        if not props:
            continue
        if prod.is_a("IfcDuctSegment") and props.get("Longitud_m") is not None:
            q = {"Length": float(props["Longitud_m"]) / lscale}
            try:
                q["GrossCrossSectionArea"] = Section(*parse_label(str(props.get("Seccion", "")))).area_m2 / lscale ** 2
            except (ValueError, AttributeError):
                pass
            qto = ifcopenshell.api.run("pset.add_qto", f, product=prod, name="Qto_DuctSegmentBaseQuantities")
            ifcopenshell.api.run("pset.edit_qto", f, qto=qto, properties=q)
            n["qto"] += 1
            _duct_common(f, owner, prod, props, lscale)
        num = {k: float(props[k]) for k in ("Caudal_m3h", "DP_Pa", "DP_requerida_Pa", "ClasePresion_Pa", "Alcance_m")
               if isinstance(props.get(k), (int, float))}         # PENDIENTE es texto: no va como dato estándar
        std = {}
        if prod.is_a("IfcDamper"):
            std = {"NominalAirFlowRate": ("IfcVolumetricFlowRateMeasure", "Caudal_m3h", 1 / 3600.0),
                   "OpenPressureDrop": ("IfcPressureMeasure", "DP_Pa", 1.0)}
        elif prod.is_a("IfcFan"):
            std = {"NominalAirFlowRate": ("IfcVolumetricFlowRateMeasure", "Caudal_m3h", 1 / 3600.0),
                   "NominalTotalPressure": ("IfcPressureMeasure", "DP_requerida_Pa", 1.0)}
        elif prod.is_a("IfcAirTerminal"):
            std = {"ThrowLength": ("IfcLengthMeasure", "Alcance_m", 1 / lscale)}
        vals = [f.createIfcPropertySingleValue(k, None, f.create_entity(t, num[src] * fac), None)
                for k, (t, src, fac) in std.items() if src in num]
        if vals:
            _add_pset(f, owner, [prod], f"Pset_{prod.is_a()[3:]}TypeCommon", vals)
        if prod.is_a("IfcAirTerminal") and props.get("Caudal_m3h") is not None:
            ps = ifcopenshell.api.run("pset.add_pset", f, product=prod, name="Pset_AirTerminalOccurrence")
            ifcopenshell.api.run("pset.edit_pset", f, pset=ps, properties={
                "AirFlowRate": float(props["Caudal_m3h"]) / 3600.0})          # m³/s
            # AirflowType es enumerado: IfcPropertyEnumeratedValue con su PEnum (la API no lo crea)
            enum = _airflow_enum(f)
            ps.HasProperties = list(ps.HasProperties) + [f.createIfcPropertyEnumeratedValue(
                "AirflowType", None, [f.createIfcLabel(AIRFLOW.get(str(props.get("TipoRed", "")), "OTHER"))], enum)]
            n["terminales"] += 1
        label = props.get("Modelo") if prod.is_a("IfcAirTerminal") else props.get("Fabricante_serie")
        maker, model = _maker(label)
        if maker:
            if not prod.is_a("IfcAirTerminal") and props.get("Modelo") not in (None, "-"):
                model = f"{model} {props['Modelo']}".strip()
            elif props.get("Medida") not in (None, "-"):
                model = f"{model} {props['Medida']}".strip()
            ps = ifcopenshell.api.run("pset.add_pset", f, product=prod, name="Pset_ManufacturerTypeInformation")
            ifcopenshell.api.run("pset.edit_pset", f, pset=ps, properties={"Manufacturer": maker, "ModelLabel": model})
            n["fabricante"] += 1
    return n


def _duct_common(f, owner, prod, props, lscale) -> None:
    """Pset_DuctSegmentTypeCommon: forma, medidas nominales y clase de presión del tramo."""
    from redaire.core.section import Section, parse_label
    try:
        sec = Section(*parse_label(str(props.get("Seccion", "")))).single()
    except (ValueError, AttributeError):
        return
    shape = {"rectangular": "RECTANGULAR", "circular": "ROUND", "oval": "FLATOVAL"}.get(sec.shape, "OTHER")
    enum = next((e for e in f.by_type("IfcPropertyEnumeration") if e.Name == "PEnum_DuctSegmentShape"), None)
    if enum is None:
        enum = f.createIfcPropertyEnumeration("PEnum_DuctSegmentShape", [f.createIfcLabel(v) for v in (
            "FLATOVAL", "RECTANGULAR", "ROUND", "OTHER", "NOTKNOWN", "UNSET")], None)
    mm = 0.001 / lscale
    vals = [f.createIfcPropertyEnumeratedValue("Shape", None, [f.createIfcLabel(shape)], enum),
            f.createIfcPropertySingleValue("NominalDiameterOrWidth", None,
                                           f.createIfcPositiveLengthMeasure(sec.a * mm), None)]
    if sec.shape != "circular":
        vals.append(f.createIfcPropertySingleValue("NominalHeight", None,
                                                   f.createIfcPositiveLengthMeasure(sec.b * mm), None))
    if isinstance(props.get("ClasePresion_Pa"), (int, float)):
        vals.append(f.createIfcPropertySingleValue("WorkingPressure", None,
                                                   f.createIfcPressureMeasure(float(props["ClasePresion_Pa"])), None))
    _add_pset(f, owner, [prod], "Pset_DuctSegmentTypeCommon", vals)


#: material de RedAire → nombre y categoría del IfcMaterial
MATERIAL_NAMES = {"galvanizado": ("Acero galvanizado", "steel"), "acero": ("Acero", "steel"),
                  "inoxidable": ("Acero inoxidable", "steel"), "aluminio": ("Aluminio", "aluminium"),
                  "flexible": ("Conducto flexible", "flexible"), "panel_lana_vidrio": ("Panel de lana de vidrio",
                                                                                   "mineral wool")}


def _materials(f, owner) -> int:
    """IfcMaterial de cada tramo y pieza (IfcRelAssociatesMaterial), a partir de su propiedad «Material» o, en
    CLIMAVER, de su «Producto». Un IfcMaterial por material, compartido."""
    import ifcopenshell.guid
    mats: Dict[str, object] = {}
    by_mat: "OrderedDict[str, list]" = OrderedDict()
    for prod in f.by_type("IfcElement"):
        if not prod.is_a("IfcFlowSegment") and not prod.is_a("IfcFlowFitting"):
            continue
        props = _pset(prod)
        if not props:
            continue
        name = None
        if props.get("Producto") and str(props.get("TipoConducto", "")) == "CLIMAVER":
            name = (f"Panel de lana de vidrio {props['Producto']}", "mineral wool")
        elif props.get("Material") not in (None, "", "-"):
            m = str(props["Material"])
            name = MATERIAL_NAMES.get(m, (m, None))
        if name is None:
            continue
        if name[0] not in mats:
            mats[name[0]] = f.createIfcMaterial(name[0], None, name[1])
        by_mat.setdefault(name[0], []).append(prod)
    for nm, prods in by_mat.items():
        f.createIfcRelAssociatesMaterial(ifcopenshell.guid.new(), owner, f"Material {nm}", None, prods, mats[nm])
    return sum(len(v) for v in by_mat.values())


def _coverings(f, owner) -> int:
    """Une cada aislamiento (IfcCovering con «Cubre») a su conducto: IfcRelCoversBldgElements.

    Así el aislamiento es del conducto, como en Revit; y lleva Qto_CoveringBaseQuantities
    (superficie y espesor).
    """
    import ifcopenshell.api
    import ifcopenshell.guid
    import ifcopenshell.util.unit
    lscale = ifcopenshell.util.unit.calculate_unit_scale(f)
    ducts = {}
    for d in f.by_type("IfcDuctSegment"):
        p = _pset(d)
        if p.get("Tramo"):
            ducts[(str(p.get("Circuito", "")), str(p["Tramo"]))] = d
    for d in f.by_type("IfcDuctFitting"):          # aislamiento de codos, reducciones y tes
        p = _pset(d)
        if p.get("Pieza"):
            ducts[(str(p.get("Circuito", "")), str(p["Pieza"]))] = d
    n = 0
    for c in f.by_type("IfcCovering"):
        p = _pset(c)
        d = ducts.get((str(p.get("Circuito", "")), str(p.get("Cubre", ""))))
        if d is None:
            continue
        f.createIfcRelCoversBldgElements(ifcopenshell.guid.new(), owner, f"Aislamiento de {d.Name}", None, d, [c])
        q = {}
        if p.get("Superficie_m2") is not None:
            q["NetArea"] = float(p["Superficie_m2"]) / lscale ** 2
        if p.get("Espesor_aislamiento_mm") is not None:
            q["Width"] = float(p["Espesor_aislamiento_mm"]) / 1000 / lscale
        if q:
            qto = ifcopenshell.api.run("pset.add_qto", f, product=c, name="Qto_CoveringBaseQuantities")
            ifcopenshell.api.run("pset.edit_qto", f, qto=qto, properties=q)
        n += 1
    return n


def _length_factor(f) -> float:
    """Factor de mm a la unidad de longitud del fichero (1 si mm, 0,001 si m)."""
    for u in f.by_type("IfcSIUnit"):
        if u.UnitType == "LENGTHUNIT":
            return {"MILLI": 1.0, "CENTI": 0.1, "DECI": 0.01, None: 0.001}.get(u.Prefix, 1.0)
    return 1.0


def _port_guid(f, prod, name):
    """GlobalId del puerto: estable a partir del de su elemento (si es estable, el puerto también)."""
    from redaire.core.ifcguid import stable
    return stable(prod.GlobalId, "puerto", name)


def _port_flows(props) -> dict:
    """{boca: (caudal m³/h, velocidad m/s o None)} de la propiedad auxiliar PuertosCalculo (core.bim.port_values)."""
    out = {}
    for item in str(props.get("PuertosCalculo") or "").split(";"):
        parts = item.split(",")
        if len(parts) == 3:
            out[parts[0]] = (float(parts[1]), float(parts[2]) if parts[2] else None)
    return out


def _ports(f, owner, sys_enum) -> tuple:
    """Crea puertos y conexiones a partir de las propiedades Puertos/Conexiones."""
    import ifcopenshell.guid
    k = _length_factor(f)
    by_id, ports = {}, {}
    pending = []
    sys_valid = _enum_items(f, "IfcDistributionPort")
    sys_kinds = _enum_items(f, "IfcDistributionSystem")
    for prod in f.by_type("IfcProduct"):
        props = _pset(prod)
        pid = props.get("IdRedAire")
        if not pid or not props.get("Puertos"):
            continue
        by_id[pid] = prod
        circ = str(props.get("Circuito", "")).split(" | ")[0].strip()
        stype = sys_enum.get(circ, "VENTILATION")
        made = []
        flows = _port_flows(props)
        for item in str(props["Puertos"]).split(";"):
            name, direction, (x, y, z), ptype, psys = parse_ifc(item)
            pt = f.createIfcCartesianPoint((x * k, y * k, z * k))
            plc = f.createIfcLocalPlacement(None, f.createIfcAxis2Placement3D(pt, None, None))
            ptype = ptype or "DUCT"                   # agua, condensados, refrigerante: PIPE; eléctrica: CABLE
            port = f.createIfcDistributionPort(_port_guid(f, prod, name), owner, name, None, None, plc, None,
                                               direction, ptype if ptype in sys_valid else None,
                                               psys if psys in sys_kinds else stype)
            if name in flows and ptype == "DUCT":      # caudal y velocidad del cálculo en la boca (estándar IFC4)
                q, v = flows[name]
                vals = [f.createIfcPropertyBoundedValue("VolumetricFlowRate", None, None, None, None,
                                                        f.createIfcVolumetricFlowRateMeasure(q / 3600.0))]
                if v is not None:
                    vals.append(f.createIfcPropertyBoundedValue("Velocity", None, None, None, None,
                                                                f.createIfcLinearVelocityMeasure(v)))
                _add_pset(f, owner, [port], "Pset_DistributionPortTypeDuct", vals)
            ports[(pid, name)] = port
            made.append(port)
        f.createIfcRelNests(ifcopenshell.guid.new(), owner, "Puertos", None, prod, made)
        for c in str(props.get("Conexiones", "")).split(";"):
            if ">" not in c or "#" not in c:            # «-»: sin conexiones
                continue
            mine, other = c.split(">")
            oid, oport = other.split("#")
            pending.append(((pid, mine), (oid, oport)))
    done = set()
    for a, b in pending:
        pair = tuple(sorted((a, b)))
        if pair in done or a not in ports or b not in ports:
            continue
        done.add(pair)
        f.createIfcRelConnectsPorts(ifcopenshell.guid.new(), owner, None, None, ports[a], ports[b], None)
    return len(ports), len(done)
