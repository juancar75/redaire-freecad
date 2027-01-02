# SPDX-License-Identifier: GPL-3.0-or-later
"""IFC4 del suelo radiante: todo lo del inventario, con su código, sus relaciones, sus puertos y su medición. Necesita IfcOpenShell; sin FreeCAD.

Regla de Juancar (2026-12-31): «todo tiene que tener un reflejo de IFC para poder identificar absolutamente todo». Cada pieza es un objeto con su
código en ``Tag`` y al principio del nombre:

* **Salas**: un IfcSpace por zona, con sus circuitos, termostato, panel, banda y mortero dentro; las de un colector, en un IfcZone.
* **Agua**: cada circuito, un IfcPipeSegment (un solo tubo, con su eje real) y un IfcDistributionCircuit dentro del sistema de su colector. El colector lleva
  dentro sus válvulas y caudalímetros.
* **Regulación**: termostato, caja, cable y cabezales en el sistema de control de la caja, con un circuito por canal. Cada cabezal gobierna su válvula.
* **Puertos**: todos (IfcDistributionPort), con código y sentido; los unidos, con IfcRelConnectsPorts, y el racor como pieza que hace la unión.

Datos: «RedAgua_Identificacion» en todo, «RedAgua_Calculo» y «RedAgua_Circuito» con los nombres de RedAire. Cantidades: el Qto_* normalizado si lo
hay y, siempre, «RedAgua_Medicion» con la cifra de la medición y el BC3. Longitudes en metros.
Cálculos: cada pieza lleva un grupo «RedAgua_MCnn» por cada cálculo de la memoria (``core/memoria.py``) en el que sale: norma, apartado, cómo se hace,
lo que se supone, sus datos, su resultado, lo que se le exige y si cumple.
Clasificación: GuBIMClass v1.2, como los conductos (``core/clasificacion.py``); «GuBIMClass_criterio» dice si la entrada es exacta. :func:`comprobar` relee el archivo y lo coteja.
"""
from __future__ import annotations

from typing import Dict, List, Sequence

from redaire import __version__
from redaire.core import georef
from redaire.core import gubimclass as gbc
from redaire.core.ifcguid import stable
from redaire.ifc_post import clasifica

from . import ifc_fancoil
from .core import clasificacion as gub
from .core import generador_calculo as gcalc
from .core import memoria as mem
from .core import suelo_calculo as calc
from .core import suelo_codigo as cod
from .core import suelo_inventario as iv
from .core import suelo_medicion as med
from .core import suelo_trazado as tz

ROJO, AZUL, LATON, GRIS = (0.86, 0.16, 0.12), (0.10, 0.40, 0.85), (0.80, 0.68, 0.38), (0.55, 0.60, 0.65)
VERDE, CREMA, MORTERO, BLANCO = (0.10, 0.50, 0.25), (0.96, 0.90, 0.70), (0.72, 0.72, 0.70), (0.95, 0.95, 0.95)
COLOR = {"gris": GRIS, "laton": LATON, "ida": ROJO, "retorno": AZUL}
IDENTIDAD, CALCULO, CIRCUITO, MEDICION, PENDIENTE = ("RedAgua_Identificacion", "RedAgua_Calculo", "RedAgua_Circuito", "RedAgua_Medicion", "PENDIENTE")
AVISO = f"Cálculo según {calc.NORMA}. "
#: tipo de pieza → clase, tipo predefinido y qué es
CLASE = {iv.TUBO: ("IfcPipeSegment", "FLEXIBLESEGMENT", "Circuito de suelo radiante"), iv.COLECTOR: ("IfcPipeFitting", "JUNCTION", "Colector de suelo radiante"),
         iv.RACOR: ("IfcPipeFitting", "CONNECTOR", "Racor"), iv.CABEZAL: ("IfcActuator", "ELECTRICACTUATOR", "Cabezal electrotérmico"),
         iv.TERMOSTATO: ("IfcUnitaryControlElement", "THERMOSTAT", "Termostato"), iv.CAJA: ("IfcController", "USERDEFINED", "Caja de conexiones"),
         iv.MODULO: ("IfcController", "USERDEFINED", "Módulo que amplía la caja de conexiones"),
         iv.CABLE: ("IfcCableSegment", "CABLESEGMENT", "Cable de termostato"), iv.PANEL: ("IfcCovering", "INSULATION", "Panel aislante"),
         iv.BANDA: ("IfcCovering", "USERDEFINED", "Banda perimetral"), iv.MORTERO: ("IfcCovering", "USERDEFINED", "Mortero de suelo radiante"),
         iv.ARMARIO: ("IfcDistributionChamberElement", "USERDEFINED", "Armario del colector"),
         iv.MARCO: ("IfcDiscreteAccessory", "USERDEFINED", "Marco y puerta del armario"), iv.LLAVES: ("IfcValve", "ISOLATING", "Llaves de corte"),
         iv.CURVA: ("IfcDiscreteAccessory", "USERDEFINED", "Curva guía del tubo"), iv.FUNDA: ("IfcCovering", "SLEEVING", "Funda del tubo"),
         iv.JUNTA: ("IfcDiscreteAccessory", "USERDEFINED", "Junta de movimiento"),
         "valvula": ("IfcValve", "REGULATING", "Válvula termostática"), "caudalimetro": ("IfcFlowMeter", "USERDEFINED", "Caudalímetro"),
         # bomba de calor y red general (core/generador.py)
         "bomba": ("IfcUnitaryEquipment", "USERDEFINED", "Bomba de calor aire-agua, unidad exterior"),
         "interior": ("IfcUnitaryEquipment", "USERDEFINED", "Unidad interior de bomba de calor con depósito de ACS"), "circulador": ("IfcPump", "CIRCULATOR", "Bomba de circulación"),
         "filtro": ("IfcFilter", "STRAINER", "Filtro magnético"), "seguridad": ("IfcValve", "PRESSURERELIEF", "Válvula de seguridad"), "deposito": ("IfcTank", "STORAGE", "Depósito de ACS"),
         "tres_vias": ("IfcValve", "DIVERTING", "Válvula de tres vías"), "resistencia": ("IfcElectricAppliance", "USERDEFINED", "Resistencia de apoyo"),
         "vaso": ("IfcTank", "EXPANSION", "Vaso de expansión"), "tuberia": ("IfcPipeSegment", "RIGIDSEGMENT", "Tubería"), "codo": ("IfcPipeFitting", "BEND", "Codo"),
         "te": ("IfcPipeFitting", "JUNCTION", "Te"), "adaptador": ("IfcPipeFitting", "CONNECTOR", "Adaptador"), "aislante": ("IfcCovering", "INSULATION", "Aislamiento de tubería"),
         "llave": ("IfcValve", "ISOLATING", "Llave de corte"), "anticongelante": ("IfcValve", "USERDEFINED", "Válvula anticongelante"),
         "diferencial": ("IfcValve", "USERDEFINED", "Válvula de presión diferencial"), "llenado": ("IfcValve", "USERDEFINED", "Grupo de llenado con desconector"),
         "retencion": ("IfcValve", "CHECK", "Válvula de retención"), "reductora": ("IfcValve", "PRESSUREREDUCING", "Válvula reductora de presión"),
         "purgador": ("IfcValve", "AIRRELEASE", "Purgador manual"), "pasamuros": ("IfcDiscreteAccessory", "USERDEFINED", "Pasamuros sellado"),
         "soporte": ("IfcDiscreteAccessory", "USERDEFINED", "Base de suelo"), "bandeja": ("IfcElectricAppliance", "USERDEFINED", "Resistencia de la bandeja"), **ifc_fancoil.CLASE}
SISTEMA_RED = {"Agua": "HEATING", "Agua fría": "DOMESTICCOLDWATER", "ACS": "DOMESTICHOTWATER", "Desagüe": "DRAINAGE", "Señal": "CONTROL", **ifc_fancoil.SISTEMA}
EN_SALA = (iv.TUBO, iv.TERMOSTATO, iv.PANEL, iv.BANDA, iv.MORTERO, iv.JUNTA)
#: HIPÓTESIS de representación (mm): altura de la sala si la planta no la da y radio del cable
ALTO_SALA, R_CABLE = 2500.0, 4.0
SENTIDO = {iv.ENTRADA: "SINK", iv.SALIDA: "SOURCE", iv.AMBOS: "SOURCEANDSINK"}


def datos_circuito(r, c, salida: int, colector: str, codigo: str = "") -> Dict[str, object]:
    """Totales de un circuito (grupo RedAgua_Circuito)."""
    return {"Circuito": codigo or f"C{salida}", "Colector": colector, "Salida_colector": salida,
            "Caudal_total_l_h": round(calc.caudal_l_h(r, c), 1), "DP_critico_kPa": round(c.dp_total_mbar / 10, 2),
            "DP_equilibrado_kPa": round(c.ajuste_mbar / 10, 2), "Velocidad_mayor_ms": round(c.velocidad, 3),
            "Longitud_total_m": round(c.longitud_m, 2), "Potencia_W": round(c.q * c.area_m2, 1),
            "Temp_ida_C": round(r.impulsion, 1), "Temp_retorno_C": round(c.retorno, 1),
            "Estado_calculo": "; ".join(c.avisos) or "Correcto", "Fuente_coeficientes": r.fuente_dp, "Aviso": AVISO + r.aviso_dp}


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
            "DP_tramo_kPa": round(c.dp_mbar / 10, 2), "DP_valvulas_colector_kPa": round(c.dp_colector_mbar / 10, 2) or PENDIENTE, "Num_curvas": len(c.curvas)}


def _curva(f, tramos):
    """Eje de un tubo como IfcIndexedPolyCurve de rectas y arcos (m)."""
    pts, seg = [tramos[0].a], []
    for t in tramos:
        i = len(pts)
        if t.radio:
            pts += [t.medio, t.b]
            seg.append(f.create_entity("IfcArcIndex", (i, i + 1, i + 2)))
        else:
            pts.append(t.b)
            seg.append(f.create_entity("IfcLineIndex", (i, i + 1)))
    lista = f.create_entity("IfcCartesianPointList3D", [[v / 1000 for v in p] for p in pts])
    return f.create_entity("IfcIndexedPolyCurve", lista, seg, False)


class _Archivo:
    """Archivo IFC en construcción."""

    def __init__(self, contexto: dict):
        import ifcopenshell
        import ifcopenshell.api
        self.contexto, self.doc = contexto, contexto.get("doc") or "RedAgua"
        self.f = f = ifcopenshell.file(schema="IFC4")
        self.api = lambda que, **k: ifcopenshell.api.run(que, f, **k)
        self.nuevo_guid = ifcopenshell.guid.new
        self.plantas, self.estilos, self.puertos, self.piezas, self.clases = {}, {}, {}, {}, {}
        proy = self.espacial("IfcProject", "proyecto", "Proyecto")
        self.api("unit.assign_unit", units=[self.api("unit.add_si_unit", unit_type=u) for u in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT")])
        ctx = self.api("context.add_context", context_type="Model")
        self.cuerpo = self.api("context.add_context", context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx)
        sitio, self.edif = self.espacial("IfcSite", "emplazamiento", "Emplazamiento"), self.espacial("IfcBuilding", "edificio", "Edificio")
        self.api("aggregate.assign_object", products=[sitio], relating_object=proy)
        self.api("aggregate.assign_object", products=[self.edif], relating_object=sitio)
        for e in (sitio, self.edif):
            self.api("geometry.edit_object_placement", product=e)

    def ent(self, cls, nombre, *clave):
        """Objeto con identidad estable: la misma en cada exportación, aunque cambie su código."""
        e = self.api("root.create_entity", ifc_class=cls, name=nombre)
        e.GlobalId = stable(self.doc, "suelo", *clave)
        return e

    def espacial(self, cls, clave, nombre):
        """Proyecto, emplazamiento o edificio, con los datos del proyecto de FreeCAD."""
        info = self.contexto.get(clave) or {}
        e = self.ent(cls, info.get("nombre") or nombre, clave)
        if info.get("guid"):
            e.GlobalId = info["guid"]
        return e

    def planta(self, nombre):
        """Planta por su nombre."""
        if nombre not in self.plantas:
            info = (self.contexto.get("plantas") or {}).get(nombre) or {}
            s = self.ent("IfcBuildingStorey", nombre, "planta", nombre)
            if info.get("guid"):
                s.GlobalId = info["guid"]
            s.Elevation = float(info.get("cota") or 0.0) / 1000
            self.api("aggregate.assign_object", products=[s], relating_object=self.edif)
            import numpy
            m = numpy.eye(4)
            m[2][3] = s.Elevation
            self.api("geometry.edit_object_placement", product=s, matrix=m)
            self.plantas[nombre] = s
        return self.plantas[nombre]

    def pinta(self, item, rgb):
        """Color de un sólido."""
        rgb = tuple(round(float(x), 3) for x in rgb)
        if rgb not in self.estilos:
            st = self.api("style.add_style", name="RedAgua " + "-".join(f"{x:g}" for x in rgb))
            self.api("style.add_surface_style", style=st, ifc_class="IfcSurfaceStyleShading",
                     attributes={"SurfaceColour": {"Name": None, "Red": rgb[0], "Green": rgb[1], "Blue": rgb[2]}, **({"Transparency": rgb[3]} if len(rgb) > 3 else {})})
            self.estilos[rgb] = st
        self.f.create_entity("IfcStyledItem", item, [self.estilos[rgb]])
        return item

    def rel(self, cls, *a):
        """Relación."""
        return self.f.create_entity(cls, self.nuevo_guid(), None, None, None, *a)

    def pset(self, prods, nombre, datos, *clave):
        """Un solo grupo de propiedades compartido por varios objetos."""
        f = self.f
        props = [f.create_entity("IfcPropertySingleValue", k, None, f.create_entity(
            "IfcBoolean" if isinstance(v, bool) else "IfcInteger" if isinstance(v, int) else "IfcReal" if isinstance(v, float) else "IfcLabel" if len(v) < 256 else "IfcText", v), None)
            for k, v in datos.items()]
        self.rel("IfcRelDefinesByProperties", list(prods), f.create_entity("IfcPropertySet", stable(self.doc, "suelo", nombre, *clave), None, nombre, None, props))

    def cantidades(self, e, nombre, qs, *clave, metodo=None):
        """Grupo de cantidades: [(nombre, unidad, valor)]. ``metodo``: cómo se ha medido (MethodOfMeasurement)."""
        f, cl = self.f, {"m": "IfcQuantityLength", "m²": "IfcQuantityArea", "m³": "IfcQuantityVolume", "ud": "IfcQuantityCount"}
        self.rel("IfcRelDefinesByProperties", [e], f.create_entity("IfcElementQuantity", stable(self.doc, "suelo", nombre, *clave), None, nombre, None, metodo,
                                                                   [f.create_entity(cl[u], n, None, None, v) for n, u, v in qs]))

    def pone(self, e, items):
        """Geometría, ya en coordenadas del proyecto."""
        self.api("geometry.edit_object_placement", product=e)
        tipo = "AdvancedSweptSolid" if items[0].is_a("IfcSweptDiskSolid") else "SweptSolid"
        e.Representation = self.f.create_entity("IfcProductDefinitionShape", None, None,
                                                [self.f.create_entity("IfcShapeRepresentation", self.cuerpo, "Body", tipo, items)])

    def disco(self, puntos, r, rgb):
        """Tubo recto o quebrado por unos puntos (mm)."""
        c = self.f.create_entity("IfcPolyline", [self.f.create_entity("IfcCartesianPoint", [v / 1000 for v in p]) for p in puntos])
        return self.pinta(self.f.create_entity("IfcSweptDiskSolid", c, r / 1000), rgb)

    def prisma(self, contorno, z, alto, rgb):
        """Contorno en planta (mm) levantado ``alto`` desde ``z``."""
        f = self.f
        pt = [f.create_entity("IfcCartesianPoint", (x / 1000, y / 1000)) for x, y in contorno]
        perfil = f.create_entity("IfcArbitraryClosedProfileDef", "AREA", None, f.create_entity("IfcPolyline", pt + pt[:1]))
        eje = f.create_entity("IfcAxis2Placement3D", f.create_entity("IfcCartesianPoint", (0.0, 0.0, z / 1000)))
        s = f.create_entity("IfcExtrudedAreaSolid", perfil, eje, f.create_entity("IfcDirection", (0.0, 0.0, 1.0)), alto / 1000)
        return self.pinta(s, rgb) if rgb else s


def _caja(p, s, ancho, fondo):
    """Rectángulo en planta pegado a la pared en ``p``, con el sentido ``s`` hacia dentro."""
    u = (s[1], -s[0])
    return [(p[0] + u[0] * i + s[0] * j, p[1] + u[1] * i + s[1] * j) for i, j in ((-ancho / 2, 0), (ancho / 2, 0), (ancho / 2, fondo), (-ancho / 2, fondo))]


def _geometria(a: _Archivo, p: iv.Pieza) -> list:
    """Sólidos de una pieza."""
    g = p.geo
    if p.tipo == iv.TUBO:
        return [a.pinta(a.f.create_entity("IfcSweptDiskSolid", _curva(a.f, tr), g["radio"] / 1000), rgb)
                for tr, rgb in zip(g["partes"], (ROJO, ROJO, AZUL, AZUL)) if tr]
    if "solidos" in g:
        return [a.prisma(s[1], s[2], s[3], iv.COLORES[s[4]]) if s[0] == "prisma" else
                a.pinta(a.f.create_entity("IfcSweptDiskSolid", _curva(a.f, s[1]), s[2] / 1000), iv.COLORES[s[3]]) for s in g["solidos"]]
    if "cilindros" in g:
        return [a.disco([x, y], r, COLOR[c]) for _, c, x, y, r in g["cilindros"]]
    if p.tipo == iv.CABLE:
        return [a.disco(g["ruta"], R_CABLE, VERDE)]
    if p.tipo == iv.TERMOSTATO:
        return [a.prisma(_caja(g["pos"], g["sentido"], 85.0, 25.0), g["pos"][2] - 42.5, 85.0, BLANCO)]
    if p.tipo in (iv.CAJA, iv.MODULO):
        s = g["sentido"]
        return [a.prisma(_caja((g["pos"][0] - s[0] * 30, g["pos"][1] - s[1] * 30), s, iv.ANCHO_CAJA[p.tipo], 60.0), g["pos"][2], 90.0, VERDE)]
    c, bajo = g["contorno"], g["z"] - 63.0               # bajo el tubo (eje a 55 mm)
    if p.tipo == iv.PANEL:
        return [a.prisma(c, bajo - g["base"], g["base"], CREMA)]
    return [a.prisma(c, bajo, g["espesor"], MORTERO)]


def _normalizadas(p: iv.Pieza) -> tuple:
    """(nombre del Qto_* normalizado, cantidades) de una pieza, o ``None``."""
    m = p.medicion
    return {iv.TUBO: ("Qto_PipeSegmentBaseQuantities", [("Length", "m", m)]), iv.CABLE: ("Qto_CableSegmentBaseQuantities", [("Length", "m", m)]), "tuberia": ("Qto_PipeSegmentBaseQuantities", [("Length", "m", m)]), "desague": ("Qto_PipeSegmentBaseQuantities", [("Length", "m", m)]),
            iv.PANEL: ("Qto_CoveringBaseQuantities", [("Width", "m", p.geo.get("base", 0) / 1000), ("GrossArea", "m²", m), ("NetArea", "m²", m)]),
            iv.MORTERO: ("Qto_CoveringBaseQuantities", [("Width", "m", p.geo.get("espesor", 0) / 1000), ("GrossArea", "m²", round(
                tz.area(p.geo["contorno"]) / 1e6, 2) if "contorno" in p.geo else 0.0)])}.get(p.clase)


def escribir(ruta: str, vs: Sequence[iv.Inventario], contexto: dict, gs: Sequence = ()) -> dict:
    """Escribe el IFC de los inventarios y de sus bombas de calor (``gs``). ``contexto``: el de ``redaire.gui.openbim.export_context``."""
    try:
        a = _Archivo(contexto)
    except ImportError as e:
        raise ImportError("Este FreeCAD no trae IfcOpenShell, y sin él no se puede escribir el IFC.") from e
    for v in vs:
        _colector(a, v)
    for g in gs:
        if "acs" in g.calculo:
            _generador(a, g)
        else:
            ifc_fancoil.escribe(a, g, _pieza, _red)
    _memoria(a, mem.calculos(vs, gs))
    clasifica(a.f, None, a.clases)
    if contexto.get("coordenadas"):                      # el plano es un IFC de arquitectura: en su mismo sitio
        georef.escribe(a.f, contexto["coordenadas"])
    a.f.write(ruta)
    return {"coordenadas": contexto.get("frase_coordenadas", ""), "colectores": len(vs), "circuitos": sum(len(v.de(iv.TUBO)) for v in vs), "piezas": sum(len(v.piezas) for v in [*vs, *gs])}


def _colector(a: _Archivo, v: iv.Inventario) -> None:
    """Todo lo de un colector."""
    f = a.f
    st = a.planta(v.planta)
    comun = {"TipoRed": "Calefacción", "SistemaIfc": "HEATING", "Planta": v.planta, "Programa": f"RedAgua {__version__}"}
    # salas
    esp = {}
    for z in v.zonas:
        s = esp[z.codigo] = a.ent("IfcSpace", f"{z.codigo} · {z.sala}", "sala", z.id)
        s.LongName, s.CompositionType, s.PredefinedType = z.sala, "ELEMENT", "INTERNAL"
        a.pone(s, [a.prisma(z.contorno, z.z, ALTO_SALA, None)])
        a.pset([s], IDENTIDAD, {"Codigo": z.codigo, "Tipo": "Zona", "Sala": z.sala, "Colector": v.codigo, "Planta": v.planta, "Circuitos": ", ".join(z.circuitos) or "Ninguno: de paso",
                                "Termostato": z.termostato or "No tiene", "Canal": z.canal or "No tiene", "Carga_W": round(z.carga_W, 1),
                                "Altura_dibujada": f"HIPÓTESIS: {ALTO_SALA / 1000:.2f} m"}, "sala", z.id)
        a.cantidades(s, "Qto_SpaceBaseQuantities", [("NetFloorArea", "m²", z.area_m2), ("GrossPerimeter", "m", round(tz.largo(z.contorno + z.contorno[:1]) / 1000, 2))],
                     "sala", z.id)
    a.api("aggregate.assign_object", products=list(esp.values()), relating_object=st)
    grupo = a.ent("IfcZone", f"Zonas de {v.codigo}", "zonas", v.id)
    grupo.LongName = f"Salas que alimenta el colector {v.codigo}"
    a.api("group.assign_group", products=list(esp.values()), group=grupo)
    # piezas
    e_: Dict[str, object] = {}
    for p in v.piezas:
        e_[p.codigo] = _pieza(a, v, p, comun)
    pex = next((m for m in f.by_type("IfcMaterial") if m.Name == "PEX"), None) or a.api("material.add_material", name="PEX", category="plastic")
    a.api("material.assign_material", products=[e_[p.codigo] for p in v.de(iv.TUBO)], material=pex)
    # dónde está cada cosa
    dentro = {}
    for p in v.piezas:
        if p.incluida_en:
            continue
        dentro.setdefault(p.zona if p.tipo in EN_SALA else "", []).append(e_[p.codigo])
    for k, prods in dentro.items():
        a.api("spatial.assign_container", products=prods, relating_structure=esp[k] if k else st)
    for z in v.zonas:                                    # lo de la sala que no está en ella
        ref = [e_[p.codigo] for p in v.piezas if p.zona == z.codigo and p.tipo in (iv.CABLE, iv.CABEZAL, iv.RACOR, iv.CURVA, iv.FUNDA)]
        if ref:
            a.rel("IfcRelReferencedInSpatialStructure", ref, esp[z.codigo])
    for p in v.de(iv.TUBO):                              # cada funda cubre su tubo
        fs = [e_[q.codigo] for q in v.de(iv.FUNDA) if q.rel["circuito"] == p.codigo]
        if fs:
            a.rel("IfcRelCoversBldgElements", e_[p.codigo], fs)
    a.api("aggregate.assign_object", products=[e_[p.codigo] for p in v.piezas if p.incluida_en], relating_object=e_[v.codigo])
    # uniones
    racor = {p.rel["puerto"]: e_[p.codigo] for p in v.de(iv.RACOR)}
    for p in v.piezas:
        for x in p.puertos:
            if x.conecta in a.puertos and x.sentido == iv.SALIDA:         # los de la red general, al escribir la bomba de calor
                a.rel("IfcRelConnectsPorts", a.puertos[x.codigo][0], None, racor.get(x.codigo) or racor.get(x.conecta))
                f.by_type("IfcRelConnectsPorts")[-1].RelatedPort = a.puertos[x.conecta][0]
    for p in v.de(iv.CABEZAL):
        a.rel("IfcRelFlowControlElements", [e_[p.codigo]], e_[p.rel["valvula"]])
    _sistemas(a, v, e_)


def _pieza(a: _Archivo, v, p: iv.Pieza, comun: dict):
    """Una pieza con su forma, sus datos, su medición y sus puertos."""
    f = a.f
    cls, pre, que = CLASE[p.clase]
    e = a.ent(cls, p.nombre if p.nombre.startswith(p.codigo) else f"{p.codigo} · {p.nombre}", p.tipo, p.id)
    e.PredefinedType, e.Tag = pre, p.codigo
    a.piezas[p.codigo] = e
    if pre == "USERDEFINED" or p.tipo == iv.COLECTOR:
        e.ObjectType = que
    a.pone(e, _geometria(a, p))
    ide = {"Codigo": p.codigo, "Tipo": que, "Colector": p.colector, "Zona": p.zona or "Todas", "Sala": p.sala or "Todas", "Planta": v.planta}
    for k, x in p.rel.items():
        if k in ("canal", "circuitos", "cabezales", "circuito", "valvula", "puerto") and x:
            ide[k.capitalize()] = ", ".join(x) if isinstance(x, (list, tuple)) else x
    z = next((z for z in v.zonas if z.codigo == p.zona), None)
    if z and p.tipo in (iv.TUBO, iv.CABEZAL):
        ide.update({"Termostato": z.termostato or "No tiene", "Canal": z.canal or "No tiene"})
    if p.medicion:
        ide["Criterio_medicion"] = med.criterio(p.tipo)
    c, criterio = gub.codigo(p, v.piezas)
    if c:
        a.clases.setdefault(c, []).append(e)
        ide.update({"GuBIMClass": f"{c} {gbc.TITLES[c]}", "GuBIMClass_criterio": criterio or gub.EXACTA})
    a.pset([e], IDENTIDAD, ide, p.tipo, p.id)
    # tubo y colector llevan el mismo grupo RedAgua_Calculo que las redes de RedAire
    datos = {k: (x if isinstance(x, (int, float)) else str(x)) for k, x in p.datos.items()}
    if p.tipo == iv.TUBO:
        t = v.catalogo.get("tubo") or {}
        k = p.rel["calculo"]
        datos = {**datos_tubo(k, p.sala, 2 * p.geo["radio"], t.get("espesor", calc.DEFAULTS["espesor"])), **comun, "Material": "PEX", **datos}
    elif p.tipo == iv.COLECTOR:
        datos = {"Elemento": que, **comun, **datos}
    if datos:
        a.pset([e], CALCULO, datos, p.tipo, p.id)
    if p.medicion:
        a.cantidades(e, MEDICION, [("Medicion", p.unidad, float(p.medicion) if p.unidad != "ud" else int(p.medicion))], p.tipo, p.id,
                     metodo=med.criterio(p.tipo))
    elif p.incluida_en:
        a.pset([e], MEDICION, {"Incluido_en": p.incluida_en}, p.tipo, p.id)
    q = _normalizadas(p)
    if q:
        a.cantidades(e, *q, p.tipo, p.id)
    ps = []
    for x in p.puertos:
        o = a.ent("IfcDistributionPort", x.codigo, "puerto", p.tipo, p.id, x.codigo.split("/")[-1].split(".")[-1])
        o.Description = x.nombre
        o.FlowDirection, o.PredefinedType = SENTIDO[x.sentido], "CABLE" if x.red in ("Señal", "Eléctrica") else "PIPE"
        o.SystemType = SISTEMA_RED.get(x.red, "ELECTRICAL")
        o.ObjectPlacement = f.create_entity("IfcLocalPlacement", None, f.create_entity("IfcAxis2Placement3D", f.create_entity(
            "IfcCartesianPoint", [c / 1000 for c in x.pos])))
        a.pset([o], IDENTIDAD, {"Codigo": x.codigo, "Que_es": x.nombre, "Sentido": x.sentido, "Red": x.red, "Medida": x.medida or "No aplica",
                                "Estado": x.estado}, "puerto", p.tipo, p.id, x.codigo)
        a.puertos[x.codigo] = (o, x)
        ps.append(o)
    if ps:
        f.create_entity("IfcRelNests", a.nuevo_guid(), None, "Puertos", None, e, ps)
    return e


def _red(a: _Archivo, g, e_) -> None:
    """Lo que tienen en común la red de la bomba de calor y la de los fancoils: qué va dentro de qué, qué aislamiento cubre cada tramo y los puertos unidos."""
    for u in dict.fromkeys(p.incluida_en for p in g.piezas if p.incluida_en):
        a.api("aggregate.assign_object", products=[e_[p.codigo] for p in g.piezas if p.incluida_en == u], relating_object=e_[u])
    for t in g.de("tuberia"):                            # cada aislamiento cubre su tramo
        cs = [e_[p.codigo] for p in g.de("aislante") if p.datos["Tramo"] == t.codigo]
        if cs:
            a.rel("IfcRelCoversBldgElements", e_[t.codigo], cs)
    hechas = set()
    for p in g.piezas:
        for x in p.puertos:
            par = frozenset((x.codigo, x.conecta))
            if x.conecta in a.puertos and par not in hechas:
                hechas.add(par)
                y = a.puertos[x.conecta][1]
                de, al = (x, y) if x.sentido == iv.SALIDA or y.sentido == iv.ENTRADA else (y, x)
                a.rel("IfcRelConnectsPorts", a.puertos[de.codigo][0], a.puertos[al.codigo][0], None)


def _generador(a: _Archivo, g) -> None:
    """La bomba de calor, el ACS y la red general hasta los colectores (``core/generador.py``)."""
    st, c = a.planta(g.planta), g.calculo
    comun = {"TipoRed": "Calefacción y ACS", "SistemaIfc": "HEATING", "Planta": g.planta, "Programa": f"RedAgua {__version__}"}
    e_ = {p.codigo: _pieza(a, g, p, comun) for p in g.piezas}
    a.api("spatial.assign_container", products=[e_[p.codigo] for p in g.piezas if not p.incluida_en], relating_structure=st)
    _red(a, g, e_)

    def de_red(*redes):
        return [e_[p.codigo] for p in g.piezas if p.codigo != "BC1" and any(x.red in redes for x in p.puertos)
                or p.datos.get("Tramo") and any(x.red in redes for q in g.piezas if q.codigo == p.datos["Tramo"] for x in q.puertos)]
    ve, vo = c["vaso"], c["volumen"]
    datos = {"Circuito": "BC1", "Caudal_total_l_h": round(c["caudal_l_h"], 1), "Terminal_critico": c["critico"], "DP_red_kPa": round(c["por_colector"][c["critico"]][0] / 10, 2),
             "DP_critico_kPa": round(c["dp_kPa"], 2), "Presion_disponible_kPa": round(c["disponible_kPa"], 1) if c["disponible_kPa"] else PENDIENTE,
             "Longitud_total_m": round(sum(t.metros for t in g.tramos if t.red == "Agua"), 2), "Potencia_W": round(c["q_agua_W"], 1), "Temp_ida_C": round(c["t_ida"], 1),
             "Temp_retorno_C": round(c["t_retorno"], 1), "Agua_total_l": round(vo["total"], 1), "Vaso_UNE_100155_l": round(ve["une_l"], 2), "Vaso_UNE_EN_12828_l": round(ve["en_12828_l"], 2), "Vaso_fabricante_l": round(ve["fabricante_l"], 2),
             "Volumen_minimo_maquina_l": PENDIENTE, "Fuente_coeficientes": "Tablas de Uponor", "Aviso": f"Cálculo según {gcalc.NORMAS}. Situación y recorrido, propuesta."}
    s1 = a.ent("IfcDistributionSystem", "BC1 · Red general de calefacción", "sistema", g.id, "red")
    s2 = a.ent("IfcDistributionSystem", "BC1 · Agua caliente sanitaria", "sistema", g.id, "acs")
    s3 = a.ent("IfcDistributionSystem", "BC1 · Señal y órdenes de marcha", "sistema", g.id, "senal")
    for s, tipo, prods in ((s1, "HEATING", [e_["BC1"], *de_red("Agua")]), (s2, "DOMESTICHOTWATER", de_red("ACS", "Agua fría")), (s3, "CONTROL", [e_["BC1"], *de_red("Señal", "Eléctrica")])):
        s.PredefinedType = tipo
        a.api("system.assign_system", products=[x for x in dict.fromkeys(prods) if x.is_a("IfcDistributionElement")], system=s)
        a.rel("IfcRelServicesBuildings", s, [a.edif])
    a.pset([e_["BC1"], s1], CIRCUITO, datos, g.id)
    acs, ra = c["acs"], c["retorno_acs"]
    a.pset([e_["UI1"], s2], "RedAgua_ACS", {"Dormitorios": acs["dormitorios"], "Personas": float(acs["personas"]), "Demanda_l_dia_a_60C": float(acs["l_dia"]), "Calor_kWh_dia": round(acs["kWh_dia"], 2),
                                            "Horas_de_maquina_al_dia": round(c["horas_acs"], 2), "Deposito_margen_kWh": round(c["deposito"]["margen_kWh"], 3),
                                            "Deposito_cumple": c["deposito"]["cumple"], "Sonda_altura_relativa_HIPOTESIS": c["deposito"]["sonda"],
                                            "Caudal_instalado_l_s": round(c["tubo_acs"]["l_s_instalado"], 3), "Caudal_calculo_l_s": round(c["tubo_acs"]["l_s"], 3),
                                            **({"Retorno_l_h": round(ra["l_h"], 1), "Retorno_DP_kPa": round(ra["dp_kPa"], 2), "Retorno_kWh_dia": round(ra["kWh_dia"], 2)} if ra else {}), "Norma": "CTE DB-HE, HE 4 y anejo F; UNE-EN 12831-3; UNE 149201"}, g.id)


def _memoria(a: _Archivo, ms: Sequence[mem.Calculo]) -> None:
    """Cada cálculo, en las piezas a las que afecta, y la memoria como documento del proyecto si se entrega con el IFC (``contexto["memoria"]``: su archivo)."""
    filas = mem.por_pieza(ms)
    for cod_, m, x in filas:
        a.pset([a.piezas[cod_]], "RedAgua_" + m.codigo, mem.propiedades(m, x), cod_)
    archivo = a.contexto.get("memoria")
    if archivo and filas:
        d = a.f.create_entity("IfcDocumentInformation", "MC", "Memoria de cálculo", "Todos los cálculos, con los códigos de este IFC", archivo)
        a.rel("IfcRelAssociatesDocument", [a.f.by_type("IfcProject")[0], *dict.fromkeys(a.piezas[c] for c, _, _ in filas)], d)


def _sistemas(a: _Archivo, v: iv.Inventario, e_) -> None:
    """Sistema del colector con un circuito por tubo, y sistema de control de la caja con uno por canal."""
    r = v.resultado

    def sistema(cls, nombre, tipo, prods, *clave):
        s = a.ent(cls, nombre, "sistema", *clave)
        s.PredefinedType = tipo
        a.api("system.assign_system", products=prods, system=s)
        return s
    subs = []
    for p in v.de(iv.TUBO):
        i = p.rel["salida"]
        suyo = [e_[p.codigo]] + [e_[q.codigo] for q in v.piezas if q is not p and q.rel.get("circuito") == p.codigo and q.tipo not in (iv.CURVA, iv.FUNDA)]
        s = sistema("IfcDistributionCircuit", p.nombre, "HEATING", suyo, v.id, p.id)
        a.pset([e_[p.codigo], s], CIRCUITO, {**datos_circuito(r, p.rel["calculo"], i, v.codigo, p.codigo), "Zona": p.zona, "Sala": p.sala, "Parte": p.datos["Parte"],
                                            "Puerto_impulsion": cod.puerto(v.codigo, f"C{i}-ida"), "Puerto_retorno": cod.puerto(v.codigo, f"C{i}-retorno")}, p.id)
        subs.append(s)
    s = sistema("IfcDistributionSystem", f"{v.codigo} · Suelo radiante", "HEATING", [e_[p.codigo] for p in v.piezas if p.tipo in (iv.COLECTOR, iv.TUBO, iv.LLAVES, iv.ARMARIO)], v.id)
    a.api("aggregate.assign_object", products=subs, relating_object=s)
    a.rel("IfcRelServicesBuildings", s, [a.edif])
    peor = max(r.circuitos, key=lambda c: c.dp_total_mbar)
    a.pset([e_[v.codigo], s], CIRCUITO, {
        "Circuito": v.codigo, "Num_circuitos": len(r.circuitos), "Num_salidas": v.pieza(v.codigo).datos["Salidas"],
        "Caudal_total_l_h": round(sum(calc.caudal_l_h(r, c) for c in r.circuitos), 1), "DP_critico_kPa": round(r.dp_mbar / 10, 2),
        "Terminal_critico": peor.nombre, "Longitud_total_m": round(sum(p.medicion for p in v.de(iv.TUBO)), 2),
        "Potencia_W": round(sum(c.q * c.area_m2 for c in r.circuitos), 1), "Temp_ida_C": round(r.impulsion, 1),
        "Temp_retorno_C": round(sum(c.retorno * c.caudal_kg_h for c in r.circuitos) / r.caudal_kg_h, 1), "Impulsion_fijada_por": r.manda,
        "Fuente_coeficientes": r.fuente_dp, "Aviso": AVISO + r.aviso_dp}, v.id)
    canales = []
    for z in v.zonas:
        if z.termostato:
            suyo = [z.termostato, *z.cabezales, *([z.cable] if z.cable else [])]
            c = sistema("IfcDistributionCircuit", f"{z.canal} · {z.sala}", "CONTROL", [e_[x] for x in suyo], v.id, "canal", z.id)
            a.pset([c], IDENTIDAD, {"Codigo": z.canal, "Tipo": "Canal de regulación", "Colector": v.codigo, "Zona": z.codigo, "Sala": z.sala,
                                    "Termostato": z.termostato, "Circuitos": ", ".join(z.circuitos), "Cabezales": ", ".join(z.cabezales),
                                    "Bornes": ", ".join(z.bornes)}, "canal", z.id)
            canales.append(c)
    if canales:
        cx = v.de(iv.CAJA)[0]
        s = sistema("IfcDistributionSystem", f"{cx.codigo} · Regulación de {v.codigo}", "CONTROL", [e_[x.codigo] for x in (cx, *v.de(iv.MODULO))], v.id, "regulacion")
        a.api("aggregate.assign_object", products=canales, relating_object=s)


# ------------------------------------------------------------------ comprobación
def comprobar(ruta: str, vs: Sequence[iv.Inventario]) -> List[str]:
    """Relee el IFC y lo coteja con el inventario, la medición y la memoria: lo que falta, lo que no tiene código, y las cantidades, puertos, uniones o
    cálculos que no cuadran. Lista vacía si todo está bien."""
    import ifcopenshell
    import ifcopenshell.util.element as ue
    f, out = ifcopenshell.open(ruta), []
    por = {}
    for e in f.by_type("IfcElement"):
        if not e.Tag:
            out.append(f"En el IFC hay un objeto sin código: {e.is_a()} «{e.Name}».")
        elif e.Tag in por:
            out.append(f"En el IFC está repetido el código {e.Tag}.")
        por[e.Tag] = e
    puertos = {p.Name: p for p in f.by_type("IfcDistributionPort")}
    unidos = {frozenset((x.RelatingPort.Name, x.RelatedPort.Name)) for x in f.by_type("IfcRelConnectsPorts")}
    salas = {ue.get_psets(s).get(IDENTIDAD, {}).get("Codigo") for s in f.by_type("IfcSpace")}
    clase = {e.Tag: x.RelatingClassification.Identification for x in f.by_type("IfcRelAssociatesClassification") for e in x.RelatedObjects}
    suma: Dict[tuple, float] = {}
    for v in vs:
        out += [f"Falta en el IFC la sala {z.codigo} ({z.sala})." for z in v.zonas if z.codigo not in salas]
        for p in v.piezas:
            e = por.get(p.codigo)
            if e is None:
                out.append(f"Falta en el IFC {p.codigo} ({CLASE[p.clase][2].lower()}{' de ' + p.sala if p.sala else ''}).")
                continue
            ps = ue.get_psets(e)
            ide = ps.get(IDENTIDAD, {})
            if (ide.get("Codigo"), ide.get("Colector"), ide.get("Zona")) != (p.codigo, p.colector, p.zona or "Todas"):
                out.append(f"{p.codigo}: en el IFC no lleva bien su código, su colector o su zona.")
            if not clase.get(p.codigo) or clase[p.codigo] != gub.codigo(p, v.piezas)[0]:
                out.append(f"{p.codigo}: en el IFC no lleva bien su clasificación GuBIMClass.")
            if not e.Representation:
                out.append(f"{p.codigo}: en el IFC no tiene geometría.")
            q = ps.get(MEDICION, {}).get("Medicion", 0.0)
            if p.tipo == iv.MORTERO:
                suma[(v.codigo, "aditivo")] = suma.get((v.codigo, "aditivo"), 0.0) + ps.get(CALCULO, {}).get("Aditivo_kg", 0.0)
            suma[(v.codigo, p.tipo)] = suma.get((v.codigo, p.tipo), 0.0) + q
            if abs(q - p.medicion) > 5e-4:
                out.append(f"{p.codigo}: el IFC dice {q:g} {p.unidad} y la medición, {p.medicion:g}.")
            for x in p.puertos:
                if x.codigo not in puertos:
                    out.append(f"Falta en el IFC el puerto {x.codigo}.")
                elif x.conecta and frozenset((x.codigo, x.conecta)) not in unidos:
                    out.append(f"En el IFC el puerto {x.codigo} no está unido a {x.conecta}.")
        for m in v.materiales:
            if not m.medicion:
                continue
            q = suma.get((v.codigo, m.tipo), 0.0)
            if abs(q - m.medicion) > 5e-3:
                out.append(f"{v.codigo}, {m.concepto}: la medición dice {m.medicion:g} {m.unidad} y el IFC suma {q:g}.")
    for c, m, x in mem.por_pieza(mem.calculos([v for v in vs if hasattr(v, "resultado")], [v for v in vs if not hasattr(v, "resultado")])):
        ps = ue.get_psets(por[c]).get("RedAgua_" + m.codigo, {}) if c in por else {}
        mal = [k for k, y in mem.propiedades(m, x).items() if ps.get(k) != y]
        if mal:
            out.append(f"{c}: en el IFC no está bien el cálculo {m.codigo} ({', '.join(mal[:3])}).")
    sobran = set(por) - {p.codigo for v in vs for p in v.piezas} - {None}
    out += [f"En el IFC sobra {c}: no está en la medición." for c in sorted(sobran)]
    return out
