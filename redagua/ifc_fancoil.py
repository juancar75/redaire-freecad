# SPDX-License-Identifier: GPL-3.0-or-later
"""Los fancoils en el IFC de ``ifc_suelo.py``: cada pieza con su código, su sala, sus puertos, su medición y sus cálculos, y tres sistemas: agua fría
(con el circuito CF1), condensados y mandos. IFC4 no tiene un sistema de condensados: van como DRAINAGE, con ese nombre."""
from __future__ import annotations

from typing import Dict

from redaire import __version__

from .core import fancoil as fn

CLASE = {"fancoil": ("IfcUnitaryEquipment", "USERDEFINED", "Fancoil"), "valvula_fancoil": ("IfcValve", "DIVERTING", "Válvula de tres vías de un fancoil"),
         "valvula_cambio": ("IfcValve", "DIVERTING", "Válvula de cambio de suelo a fancoils"), "actuador": ("IfcActuator", "ELECTRICACTUATOR", "Actuador"),
         "mando": ("IfcUnitaryControlElement", "THERMOSTAT", "Mando de fancoil"), "desague": ("IfcPipeSegment", "RIGIDSEGMENT", "Desagüe de condensados")}
SISTEMA = {fn.AGUA: "CHILLEDWATER", fn.CONDENSA: "DRAINAGE"}
EN_SALA = ("fancoil", "mando", "valvula_fancoil")


def escribe(a, x, pieza, red) -> None:
    """Añade los fancoils ``x`` al archivo ``a``. ``pieza`` y ``red``: las funciones de ``ifc_suelo`` que escriben una pieza y las relaciones de una red de tubos."""
    st, c = a.planta(x.planta), x.calculo
    comun = {"TipoRed": "Climatización", "SistemaIfc": "CHILLEDWATER", "Planta": x.planta, "Programa": f"RedAgua {__version__}"}
    e_ = {p.codigo: pieza(a, x, p, comun) for p in x.piezas}
    salas = {s.Name.split(" · ")[0]: s for s in a.f.by_type("IfcSpace")}
    dentro: Dict[str, list] = {}
    for p in x.piezas:
        if not p.incluida_en:
            dentro.setdefault(p.zona if p.clase in EN_SALA and p.zona in salas else "", []).append(e_[p.codigo])
    for k, prods in dentro.items():
        a.api("spatial.assign_container", products=prods, relating_structure=salas[k] if k else st)
    for k, s in salas.items():                           # lo que sirve a la sala o la cruza, sin estar dentro
        ref = [e_[p.codigo] for p in x.piezas if p.zona == k and not p.incluida_en and p.clase not in EN_SALA]
        if ref:
            a.rel("IfcRelReferencedInSpatialStructure", ref, s)
    red(a, x, e_)
    for t in ("VF1", *[u["c"] for u in c["us"]]):        # quién manda en qué
        quien = "ACF1" if t == "VF1" else "TF" + t[2:]
        a.rel("IfcRelFlowControlElements", [e_[quien]], e_[t])

    def sistema(cls, nombre, tipo, clases, clave):
        s = a.ent(cls, nombre, "sistema", x.id, clave)
        s.PredefinedType = tipo
        prods = [e_[p.codigo] for p in x.piezas if p.clase in clases and e_[p.codigo].is_a("IfcDistributionElement")]
        if prods:
            a.api("system.assign_system", products=prods, system=s)
        return s
    de_agua = ("fancoil", "valvula_fancoil", "valvula_cambio", "tuberia", "codo", "te", "adaptador", "llave", "purgador")
    s1 = sistema("IfcDistributionSystem", "BC1 · Agua fría para fancoils", "CHILLEDWATER", (), "frio")
    cf = sistema("IfcDistributionCircuit", f"{x.codigo} · Circuito de fancoils", "CHILLEDWATER", de_agua, "circuito")
    a.api("aggregate.assign_object", products=[cf], relating_object=s1)
    s2 = sistema("IfcDistributionSystem", "Condensados", "DRAINAGE", ("desague",), "condensados")
    s3 = sistema("IfcDistributionSystem", f"{x.codigo} · Mandos de los fancoils", "CONTROL", ("mando", "cable", "actuador"), "mandos")
    for s in (s1, s2, s3):
        a.rel("IfcRelServicesBuildings", s, [a.edif])
    fr = c["frio"]
    a.pset([cf, s1], "RedAgua_Circuito", {
        "Circuito": x.codigo, "Caudal_total_l_h": round(c["caudal_l_h"], 1), "Terminal_critico": c["critico"], "DP_critico_kPa": round(c["dp_kPa"], 2),
        "Presion_disponible_kPa": round(c["disponible_kPa"], 1) if c["disponible_kPa"] else fn.PENDIENTE, "DP_valvulas_kPa": fn.PENDIENTE, "Longitud_total_m": round(sum(t.metros for t in x.tramos), 2),
        "Potencia_W": round(c["simultanea_W"], 1), "Maquina_en_frio_kW": fr["kW"] if fr else fn.PENDIENTE, "Modo_en_frio": fr["modo"] or "No llega" if fr else fn.PENDIENTE,
        "Temp_ida_C": round(c["t_ida"], 1), "Temp_retorno_C": round(c["t_retorno"], 1), "Agua_total_l": round(c["agua_l"], 1), "Volumen_minimo_maquina_l": fn.PENDIENTE,
        "Fuente_coeficientes": x.catalogo["fuente"], "Aviso": "Situación y recorrido, propuesta. Solo para refrescar."}, x.id)
    for u in c["us"]:
        q = u["q"]
        if u["z"].codigo in salas:
            a.pset([salas[u["z"].codigo]], "RedAgua_Refrigeracion", {"Carga_total_W": round(q.total_W, 1), "Carga_sensible_W": round(q.sensible_W, 1) if q.sensible_W else fn.PENDIENTE, "Hora_de_la_carga": q.hora or fn.PENDIENTE,
                                                                    "Temp_interior_C": c["ajustes"]["t_sala"], "Fancoil": u["c"], "Mando": f"TF{u['n']}", "Fuente": c["fuente_cargas"]}, "frio", u["z"].id)
