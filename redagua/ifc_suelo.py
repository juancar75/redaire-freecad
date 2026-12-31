# SPDX-License-Identifier: GPL-3.0-or-later
"""IFC4 del suelo radiante con todos los datos del cálculo. Necesita IfcOpenShell; sin FreeCAD.

* Cada circuito es **un** IfcPipeSegment, porque es un solo tubo sin empalmes: ida en rojo y retorno en azul. Su geometría es el
  eje real barrido (IfcSweptDiskSolid), no una malla.
* El colector es un IfcPipeFitting (JUNCTION) con todos sus puertos, y cada circuito va conectado a los dos suyos.
* Un IfcDistributionSystem (HEATING) por circuito y otro por colector.

Los datos van en dos grupos, con los mismos nombres que en RedAire y la unidad detrás: «RedAgua_Calculo» en cada elemento y
«RedAgua_Circuito» con los totales, compartido por el sistema y sus elementos. Lo que falta, en texto: PENDIENTE.
"""
from __future__ import annotations

from typing import Dict, List

from redaire import __version__
from redaire.core.ifcguid import stable

from .core import suelo_calculo as calc

ROJO, AZUL = (0.86, 0.16, 0.12), (0.10, 0.40, 0.85)
CALCULO, CIRCUITO, PENDIENTE = "RedAgua_Calculo", "RedAgua_Circuito", "PENDIENTE"
AVISO = f"Cálculo según {calc.NORMA}. La pérdida no incluye las válvulas del colector"


def datos_circuito(r, c, salida: int, colector: str) -> Dict[str, object]:
    """Totales de un circuito (grupo RedAgua_Circuito)."""
    return {"Circuito": f"C{salida}", "Colector": colector, "Salida_colector": salida,
            "Caudal_total_l_h": round(calc.caudal_l_h(r, c), 1), "DP_critico_kPa": round(c.dp_mbar / 10, 2),
            "DP_equilibrado_kPa": round(c.ajuste_mbar / 10, 2), "Velocidad_mayor_ms": round(c.velocidad, 3),
            "Longitud_total_m": round(c.longitud_m, 2), "Potencia_W": round(c.q * c.area_m2, 1),
            "Temp_ida_C": round(r.impulsion, 1), "Temp_retorno_C": round(c.retorno, 1),
            "Estado_calculo": "; ".join(c.avisos) or "Correcto", "Fuente_coeficientes": calc.FUENTE_DP, "Aviso": AVISO}


def datos_tubo(c, sala: str, d_ext: float, espesor: float) -> Dict[str, object]:
    """Datos del tubo de un circuito (grupo RedAgua_Calculo)."""
    return {"Elemento": "Circuito de suelo radiante", "Sala": sala, "Seccion": f"Ø{d_ext:g}x{espesor:g}",
            "Longitud_m": round(c.longitud_m, 2), "Paso_mm": c.paso_mm,
            "Paso_ventanal_mm": c.paso_fachada_mm if c.area_fachada_m2 and c.paso_fachada_mm else "No tiene",
            "Area_m2": round(c.area_m2, 2), "Potencia_necesaria_W": round(c.carga_W, 1), "Potencia_que_falta_W": round(c.falta_W, 1),
            "Potencia_por_m2_W": round(c.q, 1), "Temp_interior_C": c.t_interior, "Temp_suelo_C": round(c.suelo, 1),
            "Temp_suelo_ventanal_C": round(c.suelo_fachada, 1) if c.suelo_fachada else "No tiene",
            "Resistencia_acabado_m2K_W": c.r_acabado, "Resistencia_aislante_m2K_W": c.r_aislante,
            "Potencia_limite_por_m2_W": round(c.q_limite, 1), "Regimen": "Laminar" if c.laminar else "Turbulento o de transición",
            "Velocidad_ms": round(c.velocidad, 3), "Reynolds": round(c.reynolds),
            "DP_friccion_kPa": round((c.dp_mbar - c.dp_curvas_mbar) / 10, 2), "DP_accesorios_kPa": round(c.dp_curvas_mbar / 10, 2),
            "DP_tramo_kPa": round(c.dp_mbar / 10, 2), "DP_valvulas_colector_kPa": PENDIENTE, "Num_curvas": len(c.curvas)}


def _curva(f, tramos):
    """Eje de un tubo como IfcIndexedPolyCurve de rectas y arcos."""
    pts, seg = [tramos[0].a], []
    for t in tramos:
        i = len(pts)
        if t.radio:
            pts += [t.medio, t.b]
            seg.append(f.create_entity("IfcArcIndex", (i, i + 1, i + 2)))
        else:
            pts.append(t.b)
            seg.append(f.create_entity("IfcLineIndex", (i, i + 1)))
    lista = f.create_entity("IfcCartesianPointList3D", [[float(v) for v in p] for p in pts])
    return f.create_entity("IfcIndexedPolyCurve", lista, seg, False)


def escribir(ruta: str, grupos: List[dict], contexto: dict) -> dict:
    """Escribe el IFC. ``grupos``: un diccionario por colector (lo prepara ``gui.suelo.exportar_ifc``). ``contexto``: el de
    ``redaire.gui.openbim.export_context``."""
    try:
        import ifcopenshell
        import ifcopenshell.api
    except ImportError as e:
        raise ImportError("Este FreeCAD no trae IfcOpenShell, y sin él no se puede escribir el IFC.") from e
    api = ifcopenshell.api.run
    f = ifcopenshell.file(schema="IFC4")
    doc = contexto.get("doc") or "RedAgua"

    def ent(cls, nombre, *clave):
        e = api("root.create_entity", f, ifc_class=cls, name=nombre)
        e.GlobalId = stable(doc, "suelo", *clave)
        return e

    def espacial(cls, clave, nombre):
        info = contexto.get(clave) or {}
        e = ent(cls, info.get("nombre") or nombre, clave)
        if info.get("guid"):
            e.GlobalId = info["guid"]
        return e
    proy = espacial("IfcProject", "proyecto", "Proyecto")
    api("unit.assign_unit", f, units=[api("unit.add_si_unit", f, unit_type="LENGTHUNIT", prefix="MILLI"),
                                      api("unit.add_si_unit", f, unit_type="AREAUNIT"),
                                      api("unit.add_si_unit", f, unit_type="VOLUMEUNIT")])
    ctx = api("context.add_context", f, context_type="Model")
    cuerpo = api("context.add_context", f, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx)
    sitio, edif = espacial("IfcSite", "emplazamiento", "Emplazamiento"), espacial("IfcBuilding", "edificio", "Edificio")
    api("aggregate.assign_object", f, products=[sitio], relating_object=proy)
    api("aggregate.assign_object", f, products=[edif], relating_object=sitio)
    for e in (sitio, edif):
        api("geometry.edit_object_placement", f, product=e)
    plantas, estilos = {}, {}

    def planta(nombre):
        if nombre not in plantas:
            info = (contexto.get("plantas") or {}).get(nombre) or {}
            s = ent("IfcBuildingStorey", nombre, "planta", nombre)
            if info.get("guid"):
                s.GlobalId = info["guid"]
            s.Elevation = float(info.get("cota") or 0.0)
            api("aggregate.assign_object", f, products=[s], relating_object=edif)
            m = [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, s.Elevation], [0, 0, 0, 1.0]]
            import numpy
            api("geometry.edit_object_placement", f, product=s, matrix=numpy.array(m), is_si=False)
            plantas[nombre] = s
        return plantas[nombre]

    def pinta(item, rgb):
        rgb = tuple(round(float(x), 3) for x in rgb)
        if rgb not in estilos:
            st = api("style.add_style", f, name="RedAgua " + "-".join(f"{x:g}" for x in rgb))
            api("style.add_surface_style", f, style=st, ifc_class="IfcSurfaceStyleShading",
                attributes={"SurfaceColour": {"Name": None, "Red": rgb[0], "Green": rgb[1], "Blue": rgb[2]}})
            estilos[rgb] = st
        f.create_entity("IfcStyledItem", item, [estilos[rgb]])

    def pset(prods, nombre, datos, *clave):
        """Un solo grupo de propiedades compartido por varios objetos."""
        props = [f.create_entity("IfcPropertySingleValue", k, None, f.create_entity(
            "IfcInteger" if isinstance(v, int) else "IfcReal" if isinstance(v, float) else "IfcLabel", v), None)
            for k, v in datos.items()]
        ps = f.create_entity("IfcPropertySet", stable(doc, "suelo", nombre, *clave), None, nombre, None, props)
        f.create_entity("IfcRelDefinesByProperties", ifcopenshell.guid.new(), None, None, None, list(prods), ps)

    def pone(e, items, tipo, st):
        api("geometry.edit_object_placement", f, product=e)          # en el origen: la geometría ya va en coordenadas del proyecto
        e.Representation = f.create_entity("IfcProductDefinitionShape", None, None,
                                           [f.create_entity("IfcShapeRepresentation", cuerpo, "Body", tipo, items)])
        por_planta.setdefault(st, []).append(e)

    def puerto(e, nombre, punto, sentido, sistema):
        p = ent("IfcDistributionPort", nombre, "puerto", e.GlobalId, nombre)
        p.FlowDirection, p.PredefinedType, p.SystemType = sentido, "PIPE", sistema
        p.ObjectPlacement = f.create_entity("IfcLocalPlacement", None, f.create_entity("IfcAxis2Placement3D", f.create_entity(
            "IfcCartesianPoint", [float(v) for v in punto])))
        return p

    def sistema(nombre, prods, *clave):
        s = ent("IfcDistributionSystem", nombre, "sistema", *clave)
        s.PredefinedType = "HEATING"
        api("system.assign_system", f, products=prods, system=s)
        f.create_entity("IfcRelServicesBuildings", ifcopenshell.guid.new(), None, None, None, s, [edif])
        return s
    por_planta: Dict[str, list] = {}
    n, pex = 0, api("material.add_material", f, name="PEX", category="plastic")
    for g in grupos:
        r, cat = g["resultado"], g["catalogo"] or {}
        st, comun = planta(g["planta"]).Name, {"TipoRed": "Calefacción", "SistemaIfc": "HEATING", "Planta": g["planta"],
                                              "Programa": f"RedAgua {__version__}"}
        col = ent("IfcPipeFitting", g["nombre"], "colector", g["id"])
        col.PredefinedType, col.ObjectType, col.Tag = "JUNCTION", "Colector de suelo radiante", g["nombre"]
        items = []
        for v, tri, rgb in g["mallas"]:
            it = f.create_entity("IfcTriangulatedFaceSet", f.create_entity("IfcCartesianPointList3D", [
                [float(x) for x in p] for p in v]), None, True, [[i + 1 for i in t] for t in tri])
            pinta(it, rgb)
            items.append(it)
        pone(col, items, "Tessellation", st)
        pc = {}
        for clave, (nombre, punto) in g["puertos"].items():
            sale = clave.endswith("-ida") and clave.startswith("C") or clave.startswith("general") and clave.endswith("retorno")
            pc[clave] = puerto(col, nombre, punto, "SOURCE" if sale else "SINK" if clave[0] in "Cg" else "SOURCEANDSINK", "HEATING")
        f.create_entity("IfcRelNests", ifcopenshell.guid.new(), None, "Puertos", None, col, list(pc.values()))
        peor = max(r.circuitos, key=lambda c: c.dp_mbar)
        total = {"Circuito": g["nombre"], "Num_circuitos": len(r.circuitos), "Num_salidas": g["salidas"],
                 "Caudal_total_l_h": round(sum(calc.caudal_l_h(r, c) for c in r.circuitos), 1),
                 "DP_critico_kPa": round(r.dp_mbar / 10, 2), "Terminal_critico": peor.nombre,
                 "Longitud_total_m": round(sum(c.longitud_m for c in r.circuitos), 1),
                 "Potencia_W": round(sum(c.q * c.area_m2 for c in r.circuitos), 1), "Temp_ida_C": round(r.impulsion, 1),
                 "Temp_retorno_C": round(sum(c.retorno * c.caudal_kg_h for c in r.circuitos) / r.caudal_kg_h, 1),
                 "Impulsion_fijada_por": r.manda, "Fuente_coeficientes": calc.FUENTE_DP, "Aviso": AVISO}
        cc = cat.get("colector")
        ref = cc["salidas"].get(str(g["salidas"]), PENDIENTE) if cc else PENDIENTE
        pset([col], CALCULO, {"Elemento": "Colector de suelo radiante", **comun, "Fabricante": cat.get("fabricante", PENDIENTE),
                              "Referencia": ref, "Medidas": "Genéricas, no las del fabricante"}, g["id"])
        todos = [col]
        for c in g["circuitos"]:
            k, i, partes = c["calculo"], c["salida"], c["partes"]
            e = ent("IfcPipeSegment", f"C{i} · {c['sala']}", "circuito", c["id"])
            e.PredefinedType, e.Tag = "FLEXIBLESEGMENT", f"C{i}"
            items = []
            for tr, rgb in zip(partes, (ROJO, ROJO, AZUL, AZUL)):
                if tr:
                    it = f.create_entity("IfcSweptDiskSolid", _curva(f, tr), c["diametro"] / 2)
                    pinta(it, rgb)
                    items.append(it)
            pone(e, items, "AdvancedSweptSolid", st)
            t = cat.get("tubo") or {"nombre": PENDIENTE, "espesor": calc.DEFAULTS["espesor"]}
            pset([e], CALCULO, {**datos_tubo(k, c["sala"], c["diametro"], t["espesor"]), **comun, "Material": "PEX",
                                "Fabricante": cat.get("fabricante", PENDIENTE), "Modelo": t["nombre"], "Trazado": c["estado"]}, c["id"])
            q = f.create_entity("IfcElementQuantity", stable(doc, "suelo", "qto", c["id"]), None, "Qto_PipeSegmentBaseQuantities",
                                None, None, [f.create_entity("IfcQuantityLength", "Length", None, None, k.longitud_m * 1000)])
            f.create_entity("IfcRelDefinesByProperties", ifcopenshell.guid.new(), None, None, None, [e], q)
            api("material.assign_material", f, products=[e], material=pex)
            suyos = [puerto(e, "Ida", pc[f"C{i}-ida"].ObjectPlacement.RelativePlacement.Location.Coordinates, "SINK", "HEATING"),
                     puerto(e, "Retorno", pc[f"C{i}-retorno"].ObjectPlacement.RelativePlacement.Location.Coordinates, "SOURCE",
                            "HEATING")]
            f.create_entity("IfcRelNests", ifcopenshell.guid.new(), None, "Puertos", None, e, suyos)
            for a, b in ((pc[f"C{i}-ida"], suyos[0]), (suyos[1], pc[f"C{i}-retorno"])):
                f.create_entity("IfcRelConnectsPorts", ifcopenshell.guid.new(), None, None, None, a, b)
            s = sistema(f"{g['nombre']} · C{i} · {c['sala']}", [e], g["id"], c["id"])
            pset([e, s], CIRCUITO, datos_circuito(r, k, i, g["nombre"]), c["id"])
            todos.append(e)
            n += 1
        s = sistema(g["nombre"], todos, g["id"])
        pset([col, s], CIRCUITO, total, g["id"])
    for nombre, prods in por_planta.items():
        api("spatial.assign_container", f, products=prods, relating_structure=plantas[nombre])
    f.write(ruta)
    return {"circuitos": n, "colectores": len(grupos)}
