# SPDX-License-Identifier: GPL-3.0-or-later
"""Memoria de cálculo del suelo radiante y de su bomba de calor. Sin FreeCAD ni Qt.

Regla de Juancar (2027-01-01): «Todo tiene que estar documentado y todos los cálculos también». Cada cálculo (MC01, MC02…) dice su norma y apartado, cómo se
hace, lo que supone y, por cada pieza del plano, con qué datos, qué sale, qué se le exige y si cumple. De aquí salen el PDF, el CSV y el IFC, donde cada pieza
lleva un grupo «RedAgua_MCnn» con su fila: los tres dicen lo mismo.

Nada se vuelve a calcular aquí: se lee de los inventarios. De las normas solo están el apartado y el valor exigido, no su texto. Veredictos:

* ``CUMPLE`` y ``NO CUMPLE``: frente a lo que pide una norma, o el fabricante si es él quien pone el límite (lo dice la columna de exigencia).
* ``REVISAR``: no incumple una norma, pero no llega a lo que se busca (una recomendación o un criterio propio).
* ``PENDIENTE``: falta un dato para decidir. ``DATO``: un resultado sin límite con el que compararlo.
"""
from __future__ import annotations

import csv
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from redaire.core import sheet

from . import generador_calculo as gc
from . import suelo_calculo as calc
from . import suelo_inventario as iv
from . import suelo_juntas as jun

CUMPLE, NO, REVISAR, PENDIENTE, DATO = "CUMPLE", "NO CUMPLE", "REVISAR", "PENDIENTE", "DATO"
#: nombre, unidad, valor y decimales
Dato = Tuple[str, str, object, int]


@dataclass
class Fila:
    """El cálculo de una pieza. ``codigo``: el del plano y el IFC; ``tambien``: otras piezas a las que vale."""
    codigo: str
    datos: List[Dato]
    resultado: List[Dato]
    exige: str
    veredicto: str
    nota: str = ""
    tambien: Tuple[str, ...] = ()


@dataclass
class Calculo:
    """Un cálculo, con una fila por pieza."""
    codigo: str
    titulo: str
    norma: str
    apartado: str
    metodo: str
    supuestos: List[str] = field(default_factory=list)
    filas: List[Fila] = field(default_factory=list)

    def cuenta(self) -> Dict[str, int]:
        """Cuántas filas hay de cada veredicto."""
        return {v: n for v in (NO, REVISAR, PENDIENTE, CUMPLE, DATO) if (n := sum(f.veredicto == v for f in self.filas))}


def valor(d: Dato) -> str:
    """El valor de un dato, para leerlo."""
    return iv.fijo(d[2], d[3]) if isinstance(d[2], (int, float)) else str(d[2])


def rotulo(d: Dato) -> str:
    """Nombre y unidad."""
    return f"{d[0]} {d[1]}".strip()


def clave(d: Dato) -> str:
    """Nombre de la propiedad en el IFC, como en los otros grupos: «Caudal l/h» es Caudal_l_h."""
    s = unicodedata.normalize("NFD", rotulo(d).replace("²", "2").replace("°", ""))
    return "_".join("".join(ch if ch.isascii() and ch.isalnum() else " " for ch in s if not unicodedata.combining(ch)).split())


def _num(x, dec=1, nada="PENDIENTE"):
    """Redondeado, o lo que se dice cuando no hay dato."""
    return nada if x is None else round(float(x), dec)


def _mejor(ok: bool, si_no: str = NO) -> str:
    return CUMPLE if ok else si_no


# ------------------------------------------------------------------ suelo radiante
def _suelo(vs: Sequence[iv.Inventario]) -> List[Calculo]:
    cs = [(v, p, p.rel["calculo"]) for v in vs for p in v.de(iv.TUBO)]
    sup_tubo = "Conductividad del mortero 1,2 W/(m·K) y del tubo 0,35 W/(m·K)"
    emi = Calculo("MC01", "Calor que da cada circuito", "UNE-EN 1264-2 y -3:2022", "parte 2, 6.2 y 6.6; parte 3, 4.1.1.2",
                  "Potencia por m² con la curva característica del suelo y la diferencia media logarítmica entre el agua y el aire. Se compara con la carga de la sala repartida entre sus circuitos.",
                  ["La carga de cada sala es un dato de entrada (lista de cargas): esta memoria no la calcula.", sup_tubo + ".", "Se admite como mucho un 1 % menos que la carga."])
    sup = Calculo("MC02", "Temperatura del suelo", "UNE-EN 1264-2 y -3:2022", "parte 2, 6.5; parte 3, 4.1.1.4 y 4.1.3.2",
                  "La potencia por m² no puede pasar de la curva límite, la que pone el punto más caliente del suelo en su máximo: 29 °C en zona ocupada, 35 °C junto al ventanal y 9 °C más que el aire en baños.",
                  ["La temperatura del suelo que se da es la media, no la del punto más caliente."])
    imp = Calculo("MC03", "Temperatura de ida", "UNE-EN 1264-3:2022", "4.1.3.3", "La fija el circuito que más pide, sin contar baños, con el salto de diseño. La misma para todos los colectores: no hay mezcla.",
                  [f"Salto de diseño {iv.fijo(calc.DEFAULTS['salto_K'], 0)} °C en el circuito que manda, y {iv.fijo(calc.DEFAULTS['salto_min_K'], 0)} °C como mínimo en los demás."])
    dp = Calculo("MC04", "Caudal y pérdida de carga de cada circuito", "UNE-EN 1264-3:2022", "4.1.3.1 y 4.1.3.4",
                 "Caudal con el calor que sube a la sala y el que se va hacia abajo. " + "; ".join(dict.fromkeys(v.resultado.fuente_dp for v in vs)) + ".",
                 ["Los 350 mbar de la norma son una recomendación, y el tope del fabricante, un criterio de diseño: pasarse no es incumplir, es REVISAR."])
    equ = Calculo("MC05", "Equilibrado de los circuitos", "UNE-EN 1264-4:2022", "4.1", "A cada circuito se le quita en su caudalímetro lo que pierde de menos que el peor de su colector.",
                  ["Válvulas del colector abiertas del todo antes de ajustar."])
    ais = Calculo("MC06", "Aislamiento bajo el tubo", "UNE-EN 1264-4:2022", "4.2.2.2", "Resistencia térmica del panel frente a la mínima según lo que hay debajo de la sala.", [])
    rad = Calculo("MC07", "Curvas del tubo", "UNE-EN 1264-4:2022", "4.2.2.7.3", "El radio de la curva más cerrada que se ha dibujado frente al mínimo del fabricante, doblando con ayuda.",
                  ["En el centro de la espiral el dibujo cierra más de lo que admite el tubo: en obra esas curvas se abren en bucle."])
    jts = Calculo("MC08", "Juntas de movimiento", "UNE-EN 1264-4:2022 y criterio del fabricante", "4.2.2.9.4",
                  f"Junta en los huecos de paso y donde la losa pasa de {iv.fijo(jun.DEFAULTS['area_max_m2'], 0)} m² o de {iv.fijo(jun.DEFAULTS['lado_max'] / 1000, 0)} m de lado.",
                  ["Es una propuesta: la norma deja el plano de juntas a quien proyecta el edificio."])
    for v, p, c in cs:
        r, t = v.resultado, v.catalogo.get("tubo") or {}
        paso = f"{c.paso_mm:.0f}" + (f" y {c.paso_fachada_mm:.0f}" if c.suelo_fachada else "")
        emi.filas.append(Fila(p.codigo, [("Sala", "", p.sala, 0), ("Área", "m²", round(c.area_m2, 2), 2), ("Temp interior", "°C", c.t_interior, 1), ("Paso", "mm", paso, 0), ("Acabado", "m²K/W", c.r_acabado, 2),
                                         ("Mortero sobre tubo", "mm", round((c.mortero_m or calc.DEFAULTS["mortero_m"]) * 1000), 0), ("Carga", "W", round(c.carga_W, 1), 0)],
                              [("Potencia por m²", "W", round(c.q, 1), 1), ("Potencia", "W", round(c.q * c.area_m2, 1), 0)], f"Carga de la sala: {iv.fijo(c.carga_W, 0)} W", _mejor(not c.falta_W, REVISAR),
                              f"Le faltan {iv.fijo(c.falta_W, 0)} W ({iv.fijo(100 * c.falta_W / c.carga_W, 0)} %)" if c.falta_W else ""))
        sup.filas.append(Fila(p.codigo, [("Sala", "", p.sala, 0), ("Potencia por m²", "W", round(c.q, 1), 1), ("Baño", "", "Sí" if c.bano else "No", 0)],
                              [("Temp suelo", "°C", round(c.suelo, 1), 1), ("Temp junto al ventanal", "°C", round(c.suelo_fachada, 1) if c.suelo_fachada else "No tiene", 1)],
                              f"Hasta {iv.fijo(c.q_limite, 1)} W/m²", _mejor(c.q <= c.q_limite * 1.0001)))
        d = calc.dp_diseno(v.catalogo)
        mal = [x for x in (f"Más de {iv.fijo(calc.DP_MAX_MBAR, 0)} mbar, lo que recomienda la norma" if c.dp_mbar > calc.DP_MAX_MBAR else "", f"Más de {iv.fijo(d, 0)} mbar, el diseño del fabricante" if d and c.dp_mbar > d else "") if x]
        dp.filas.append(Fila(p.codigo, [("Tubo", "m", round(c.longitud_m, 2), 1), ("Diámetro", "mm", f"{2 * p.geo['radio']:g} x {t.get('espesor', calc.DEFAULTS['espesor']):g}".replace(".", ","), 0), ("Retorno", "°C", round(c.retorno, 1), 1)],
                             [("Caudal", "l/h", round(calc.caudal_l_h(r, c), 1), 0), ("Velocidad", "m/s", round(c.velocidad, 3), 2), ("DP tubo", "mbar", round(c.dp_mbar, 1), 0),
                              ("DP colector", "mbar", round(c.dp_colector_mbar, 1) if r.con_colector else PENDIENTE, 0)],
                             f"Hasta {iv.fijo(calc.DP_MAX_MBAR, 0)} mbar (norma)" + (f" y {iv.fijo(d, 0)} (fabricante)" if d else "") + " en el tubo", _mejor(not mal, REVISAR), "; ".join(mal)))
        i = p.codigo.split(".")[-1]
        equ.filas.append(Fila(p.codigo, [("DP total", "mbar", round(c.dp_total_mbar, 1), 0), ("DP del peor", "mbar", round(r.dp_mbar, 1), 0)],
                              [("Caudalímetro", "l/h", round(calc.caudal_l_h(r, c), 1), 0), ("A quitar", "mbar", round(c.ajuste_mbar, 1), 0)], "Sin límite", DATO,
                              tambien=tuple(q.codigo for q in v.piezas if q.clase == "caudalimetro" and q.codigo.split(".")[-1] == i)))
        pide = calc.aislante_min(c.debajo, c.t_debajo)
        sin = c.debajo == calc.DEBAJO[0]
        ais.filas.append(Fila(p.codigo, [("Sala", "", p.sala, 0), ("Debajo", "", c.debajo, 0), ("Temp debajo", "°C", c.t_debajo, 0)], [("Aislante", "m²K/W", c.r_aislante, 2)],
                              f"Desde {iv.fijo(pide, 2)} m²K/W", PENDIENTE if sin else _mejor(c.r_aislante >= pide), "Falta decir qué hay debajo" if sin else "",
                              tuple(q.codigo for q in v.de(iv.PANEL) if q.zona == p.zona)))
        x, mi = p.datos["Radio_minimo_dibujado_mm"], p.datos["Radio_minimo_fabricante_mm"]
        sabe = isinstance(mi, (int, float))
        rad.filas.append(Fila(p.codigo, [("Curvas", "", p.datos["Curvas"], 0)], [("Radio menor dibujado", "mm", x, 0), ("Curvas más cerradas", "", p.datos["Curvas_mas_cerradas"], 0)],
                              f"Desde {mi:g} mm (fabricante)" if sabe else "Radio del fabricante", PENDIENTE if not sabe else _mejor(not p.datos["Curvas_mas_cerradas"], REVISAR),
                              "Abrirlas en bucle en obra" if sabe and p.datos["Curvas_mas_cerradas"] else ""))
    for v in vs:
        r = v.resultado
        rs = [c.retorno for c in r.circuitos]
        imp.filas.append(Fila(v.codigo, [("Circuitos", "", len(r.circuitos), 0), ("Manda", "", r.manda, 0)], [("Ida", "°C", round(r.impulsion, 1), 1), ("Retorno menor", "°C", round(min(rs), 1), 1),
                                                                                                                   ("Retorno mayor", "°C", round(max(rs), 1), 1)], "Sin límite", DATO))
        for p in v.de(iv.JUNTA):
            jts.filas.append(Fila(p.codigo, [("Motivo", "", str(p.datos.get("Motivo", "")), 0)], [("Largo", "m", round(float(p.medicion), 2), 2)], "Aprobación de la dirección de obra", PENDIENTE))
    return [emi, sup, imp, dp, equ, ais, rad, jts]


# ------------------------------------------------------------------ bomba de calor, ACS y red general
def _generador(g) -> List[Calculo]:
    c, a = g.calculo, g.calculo["ajustes"]
    acs, dep, maq, ta, ra, ve, vo = (c[k] for k in ("acs", "deposito", "maquina", "tubo_acs", "retorno_acs", "vaso", "volumen"))
    n = iv.fijo
    out = []

    def nuevo(*x):
        out.append(Calculo(*x))
        return out[-1].filas.append
    pon = nuevo("MC11", "Agua caliente que hace falta", "CTE DB-HE", "HE 4 y anejo F", f"{n(a['l_persona'], 0)} litros por persona y día a {n(a['t_acs'], 0)} °C, con las personas según los dormitorios, más lo que pierden el depósito y el retorno.",
                [f"Agua fría a {n(a['t_fria'], 0)} °C.", "Dormitorios contados por el nombre de las salas, si no se dicen."])
    pon(Fila("DA1", [("Dormitorios", "", acs["dormitorios"], 0), ("Personas", "", float(acs["personas"]), 1)],
             [("Demanda", "l/día", float(acs["l_dia"]), 0), ("Calor del agua", "kWh/día", _num(acs["kWh_agua"], 2), 1), ("Pérdida del depósito", "kWh/día", _num(acs["kWh_deposito"], 2), 1), ("Pérdida del retorno", "kWh/día", _num(acs.get("kWh_retorno", 0.0), 2), 1),
              ("Calor total", "kWh/día", _num(acs["kWh_dia"], 2), 1)], "Sin límite", DATO))
    pon = nuevo("MC12", "Depósito de agua caliente", "UNE-EN 12831-3:2019", "6.4.1, 6.4.2 y 6.4.3; mínimo, 6.4.2.4.1; arranque, 6.4.2.7.1",
                "Minuto a minuto durante 10 días: lo que se gasta frente a lo que repone el serpentín. Nunca puede quedar menos energía que la mínima.",
                [f"Altura de la sonda al {n(dep['sonda'] * 100, 0)} % del depósito: HIPÓTESIS, PENDIENTE del fabricante.", "Reparto del gasto por horas: perfil L del Reglamento (UE) 814/2013, anexo III.",
                 f"Agua en el grifo a {n(a['t_grifo'], 0)} °C y {a['espera_min']} minutos hasta que la máquina da calor.", "La norma reparte el gasto por horas: no comprueba dos duchas o bañeras seguidas."])
    tope = f"Cumple con la sonda al {n(dep['sonda_max'] * 100, 0)} % o más abajo" if dep["sonda_max"] else "No cumple con la sonda a ninguna altura"
    pon(Fila("DA1", [("Depósito", "l", g.pieza("DA1").datos["Litros"], 0), ("Máquina", "kW", maq["P_menos7_kW"], 0), ("Calor total", "kWh/día", _num(acs["kWh_dia"], 2), 1)],
             [("Energía lleno", "kWh", _num(dep["lleno_kWh"], 2), 1), ("Energía mínima", "kWh", _num(dep["minimo_kWh"], 2), 1), ("Margen", "kWh", abs(_num(dep["margen_kWh"], 2)) if dep["cumple"] and dep["margen_kWh"] < 0 else _num(dep["margen_kWh"], 2), 2),
              ("Recarga más larga", "min", dep["recarga_min"], 0), ("Horas de máquina", "h/día", _num(dep["h_dia"], 2), 1)], "Margen de 0 kWh o más", _mejor(dep["cumple"]), tope, ("UI1",)))
    inte = gc.generadores()[g.pieza("BC1").datos["Fabricante"]]["interior"]
    pon = nuevo("MC13", "Elección de la bomba de calor", "Criterio propio, con las horas de ACS de la UNE-EN 12831-3", "sin apartado: la norma no fija cómo elegirla",
                "La máquina hace suelo o agua caliente, no las dos a la vez: se suman las horas de una y otra en el día más frío, y tienen que caber en 24. Se elige la menor que cabe o, si no cabe ninguna, la mayor.",
                [f"Exterior a {n(c['t_exterior'], 0)} °C: HIPÓTESIS, depende de la localidad.", "El calor del suelo es el que lleva el agua: lo que sube a las salas y lo que se va hacia abajo (UNE-EN 1264-3, 4.1.3.4).", "Potencia de la máquina, la de la tabla del fabricante a esa temperatura."])
    f = next(x for x in c["compara"] if x["ref"] == maq["ref"])
    otras = "; ".join(f"{x['ref']}, {n(x['h_dia'])} h" for x in c["compara"] if x is not f)
    pon(Fila("BC1", [("Modelo", "", maq["ref"], 0), ("Potencia", "kW", maq["P_menos7_kW"], 0), ("Calor del suelo", "kW", _num(c["q_agua_W"] / 1000, 2), 1), ("Del suelo a las salas", "kW", _num(c["q_salas_W"] / 1000, 2), 1)],
             [("Horas de suelo", "h", _num(f["h_suelo"], 2), 1), ("Horas de ACS", "h", _num(f["h_acs"], 2), 1), ("Horas en total", "h", _num(f["h_dia"], 2), 1)], "Hasta 24 h (criterio propio)", _mejor(f["basta"], REVISAR),
             "; ".join(x for x in ("" if f["basta"] else f"Faltan {n((f['h_dia'] - 24) * maq['P_menos7_kW'], 0)} kWh ese día, que pone la resistencia RE1, de {n(inte['resistencia_kW'], 0)} kW", f"Otras: {otras}" if otras else "") if x), ("RE1",)))
    pon = nuevo("MC14", "Diámetro de la red general", "Criterio propio; ninguna UNE lo fija", "sin apartado", "El menor tubo que no pasa de los dos topes. Pérdida por metro, de la tabla del fabricante; accesorios, por su coeficiente.",
                [f"Topes: {n(a['mbar_m_max'], 0)} mbar por metro y {n(a['v_max'], 0)} m/s.", "Entre las dos unidades, el diámetro lo pide el fabricante de la máquina.", "Recorrido propuesto por el techo del pasillo."])
    for t in (t for t in g.tramos if t.red == "Agua"):
        if not t.l_h:
            pon(Fila(t.codigo, [("De", "", t.de, 0), ("A", "", t.a, 0), ("Diámetro", "mm", float(t.d), 0), ("Largo", "m", t.metros, 2), ("Caudal", "l/h", "Sin caudal en proyecto", 0)], [], "Sin límite", DATO))
            continue
        ok = 0 < t.r_mbar_m <= a["mbar_m_max"] and t.v_ms <= a["v_max"]
        pon(Fila(t.codigo, [("De", "", t.de, 0), ("A", "", t.a, 0), ("Diámetro", "mm", float(t.d), 0), ("Largo", "m", t.metros, 2), ("Caudal", "l/h", round(t.l_h, 1), 0)],
                 [("Velocidad", "m/s", round(t.v_ms, 3), 2), ("DP por metro", "mbar", round(t.r_mbar_m, 2), 2), ("DP accesorios", "mbar", round(t.dp_local_mbar, 2), 1), ("DP tramo", "mbar", round(t.dp_mbar, 2), 1)],
                 f"Hasta {n(a['mbar_m_max'], 0)} mbar/m y {n(a['v_max'], 0)} m/s (criterio propio)", PENDIENTE if not t.r_mbar_m else _mejor(ok, REVISAR), "Fuera de la tabla del fabricante" if not t.r_mbar_m else "" if ok else
                 f"Pasa del tope un {n(max(100 * (max(t.r_mbar_m / a['mbar_m_max'], t.v_ms / a['v_max']) - 1), 0.1))} %"))
    pon = nuevo("MC15", "Bomba de circulación", "Curva del fabricante de la máquina", "sin apartado", "Lo que se pierde hasta cada colector y vuelta, más el colector y su peor circuito, frente a lo que da la bomba de la máquina a su velocidad máxima con ese caudal.",
                ["Válvulas anticongelantes, llaves y filtro: sin pérdida declarada, no están sumadas."])
    disp = c["disponible_kPa"]
    for k, (red_, col) in c["por_colector"].items():
        tot = (red_ + col) / 10
        pon(Fila(k, [("Caudal de la máquina", "l/h", round(c["caudal_l_h"], 1), 0), ("DP red", "kPa", _num(red_ / 10, 2), 1), ("DP colector y circuito", "kPa", _num(col / 10, 2), 1)], [("DP total", "kPa", _num(tot, 2), 1)],
                 f"Hasta {n(disp, 0)} kPa (fabricante)" if disp else "Dentro de la curva de la bomba", _mejor(bool(disp) and tot <= disp), "El más desfavorable" if k == c["critico"] else f"Le sobran {n(c['dp_kPa'] * 10 - red_ - col, 0)} mbar: se quitan en sus caudalímetros",
                 ("BA1",) if k == c["critico"] else ()))
    suyos = [t for t in g.tramos if t.red in ("ACS", "Agua fría") and t.codigo[4] in "FC"]
    sup = [x for x in ta["humedos"] if x["supuesto"]]
    pon = nuevo("MC16", "Tubo de agua caliente y fría del depósito", "UNE 149201:2017", "4.1.1 a 4.1.4; pérdida, 4.2.1 y 4.2.2", "Caudal instalado de los aparatos, caudal que pasa a la vez y el menor tubo que no pasa del tope de velocidad.",
                ["Caudal de cada aparato: CTE DB-HS 4, tabla 2.1.", f"Tope propio de {n(a['v_max_acs'], 0)} m/s, por el ruido; la norma llega a 3,5 en tubo multicapa."]
                + (["Aparatos supuestos (HIPÓTESIS): " + "; ".join(f"{x['sala']}, {' y '.join(x['aparatos'])}" for x in sup) + "."] if sup else []))
    for t in suyos:
        if not t.l_h:
            pon(Fila(t.codigo, [("De", "", t.de, 0), ("A", "", t.a, 0), ("Diámetro", "mm", float(t.d), 0), ("Caudal de cálculo", "l/s", "Solo absorbe la dilatación", 0)], [], "Sin límite", DATO))
            continue
        pon(Fila(t.codigo, [("De", "", t.de, 0), ("A", "", t.a, 0), ("Diámetro", "mm", float(t.d), 0), ("Caudal de cálculo", "l/s", round(t.l_h / 3600, 3), 2)],
                 [("Velocidad", "m/s", round(t.v_ms, 3), 2), ("DP tramo", "kPa", round(t.dp_mbar / 10, 3), 1)], "De 0,5 a 3,5 m/s", _mejor(0.5 <= t.v_ms <= 3.5)))
    if ta["humedos"]:
        pon = nuevo("MC17", "Presión del agua caliente", "UNE 149201:2017 y CTE DB-HS 4", "4.2; HS 4, 2.1.3", "Presión de la reductora menos lo que se pierde en la valvulería, el tubo y la altura hasta la última te.",
                    [f"Reductora a {n(a['p_reductora_kPa'], 0)} kPa, la que pide la unidad interior.", "Sin contar lo que pierde el depósito (PENDIENTE del fabricante) ni el ramal hasta el grifo (fontanería).", "Falta la presión de la red."])
        fin = c["locales"][-1].get("te") if c["retorno_acs"] and c["locales"] else None
        ok = 100 <= ta["kPa_final"] <= 500
        pon(Fila(fin or "VC6", [("Reductora", "kPa", a["p_reductora_kPa"], 0), ("Caudal instalado", "l/s", round(ta["l_s_instalado"], 3), 2), ("Caudal de cálculo", "l/s", round(ta["l_s"], 3), 2)],
                 [("DP", "kPa", _num(ta["dp_kPa"], 2), 0), ("Presión al final", "kPa", _num(ta["kPa_final"], 1), 0)], "De 100 a 500 kPa en el grifo", PENDIENTE if ok else NO, "Con lo que se sabe, cabe; faltan el depósito, el ramal y la red" if ok else "", ("VR1",)))
    if ra:
        pon = nuevo("MC18", "Retorno de agua caliente", "CTE DB-HS 4", "2.3 y 4.4.2; la UNE 149201 no lo trata", "Hace falta con 15 m o más de tubo hasta un grifo. Caudal, el mayor de tres: el 10 % del de la ida, 250 l/h y el que deja caer el agua 3 °C.",
                    ["Distancia hasta el centro del mueble de cada local.", f"La bomba del retorno, {n(a['horas_retorno'], 0)} horas al día.", "Sin contar su válvula de retención en la presión de la bomba."])
        lejos = "; ".join(f"{s}, {n(m, 0)} m" for s, m in c["acs_lejos"])
        pon(Fila("BR1", [("Locales lejos", "", lejos, 0), ("Diámetro", "mm", float(ra["d"]), 0)], [("Caudal", "l/h", _num(ra["l_h"], 1), 0), ("Presión de la bomba", "kPa", _num(ra["dp_kPa"], 2), 1), ("Caída de temperatura", "°C", _num(ra["caida_C"], 2), 1),
                                                                                                    ("Pérdida del anillo", "kWh/día", _num(ra["kWh_dia"], 2), 1)], "Desde 250 l/h y hasta 3 °C", _mejor(ra["l_h"] >= 249.9 and ra["caida_C"] <= 3.001), "",
                 tuple(t.codigo for t in g.tramos if t.codigo[4] == "H")))
    hay = ve["trae_l"] + ve["anadir_l"]
    pon = nuevo("MC19", "Vaso de expansión de la calefacción", "UNE 100155:2004, UNE-EN 12828:2012+A1:2014 y fabricante", "UNE 100155, 9.3, 9.4 y 9.6; UNE-EN 12828, 4.6.2.4 y anexo D.2", "Litros por los tres métodos. Manda el que más pide.",
                [f"Precarga {n(ve['p_min_bar_abs'] - 1, 0)} bar; presión final, la de cierre de la válvula de seguridad.", "En la UNE-EN 12828, el suelo a su temperatura y el agua de la máquina a la que calienta el depósito."])
    pide = max(ve["une_l"], ve["en_12828_l"], ve["fabricante_l"])
    vasos = tuple(x for x in ("VE1", "VE2") if any(p.codigo == x for p in g.piezas))
    pon(Fila(vasos[-1], [("Agua de la instalación", "l", _num(vo["total"], 1), 0), ("En el suelo", "l", _num(vo["suelo"], 1), 0), ("En la red", "l", _num(vo["red"], 1), 0), ("En la máquina", "l", _num(vo["maquina"], 1), 0)],
             [("UNE 100155", "l", _num(ve["une_l"], 2), 1), ("UNE-EN 12828", "l", _num(ve["en_12828_l"], 2), 1), ("Fabricante", "l", _num(ve["fabricante_l"], 2), 1), ("Peor caso UNE-EN 12828", "l", _num(ve["en_12828_max_l"], 2), 1), ("Vasos puestos", "l", hay, 0)],
             f"Desde {n(pide)} l", _mejor(hay >= pide), f"El fabricante exige otro vaso con más de {n(ve['agua_max_l'], 0)} l de agua" if ve["agua_l"] > ve["agua_max_l"] else "", vasos[:-1]))
    pon = nuevo("MC20", "Válvula de seguridad de la calefacción", "UNE-EN 12828:2012+A1:2014", "4.6.2.2.1", "Presión de apertura, tamaño y camino libre de llaves entre quien da calor y la válvula.",
                ["La válvula viene dentro de la unidad exterior: su tamaño lo tiene que dar el fabricante.", "La máquina y la resistencia RE1 dan calor: ninguna puede quedar aislada de VS1."])
    libre = not any(p.codigo == "VC4" for p in g.piezas) and next(t for t in g.tramos if t.codigo == "TG1.R01").de == "UI1.RB"
    pon(Fila("VS1", [("Apertura", "bar", a["p_valvula_bar"], 0), ("Tamaño", "", PENDIENTE, 0)], [("Camino libre hasta RE1", "", "Sí" if libre else "No", 0)], "Sin llaves de corte en medio y DN 15 como mínimo", PENDIENTE if libre else NO,
             "El camino cumple; falta su tamaño" if libre else "Hay una llave en medio", ("RE1",)))
    pon = nuevo("MC21", "Aislamiento de los tubos", "RITE", "IT 1.2.4.2.1", "Grueso de la coquilla frente al mínimo según el diámetro y si va dentro o fuera.", ["Material de 0,040 W/(m·K), agua de 40 a 60 °C.", "Entre las dos unidades, el mínimo del fabricante si es mayor."])
    for p in g.de("aislante"):
        d, fuera = float(p.tipo.split("|")[1].split("-")[0]), p.tipo.endswith("-ext")
        mi = gc.aislante_mm(d, fuera)
        pon(Fila(p.codigo, [("Tramo", "", p.datos["Tramo"], 0), ("Diámetro", "mm", d, 0), ("Situación", "", "Fuera" if fuera else "Dentro", 0)], [("Grueso", "mm", float(p.datos["Grueso_mm"]), 0)], f"Desde {n(mi, 0)} mm", _mejor(p.datos["Grueso_mm"] >= mi)))
    pon = nuevo("MC22", "Agua que circula siempre", "Fabricante de la máquina", "sin apartado", "Agua que sigue circulando por el bypass con todos los termostatos cerrados.", ["El fabricante dice que esta unidad no necesita depósito de inercia: hay que pedirlo por escrito."])
    pon(Fila("BC1", [], [("Agua siempre abierta", "l", _num(vo["siempre"], 1), 0)], "Mínimo de la máquina: PENDIENTE del fabricante", PENDIENTE, "", ("VD1",)))
    pon = nuevo("MC23", "Vaso de expansión del agua caliente", "Recomendación del fabricante de la máquina", "sin apartado", "No se calcula: es el que recomienda el manual de la unidad interior.", [])
    pon(Fila("VE3", [("Precarga", "bar", g.pieza("VE3").datos["Precarga_bar"], 1)], [("Litros", "l", g.pieza("VE3").datos["Litros"], 0)], "Sin límite", DATO))
    return out


def calculos(vs: Sequence[iv.Inventario], gs: Sequence = ()) -> List[Calculo]:
    """Todos los cálculos de los colectores y de sus bombas de calor, por su código. Si un inventario lleva una lista ``memoria``, se añade la suya."""
    out = {c.codigo: c for c in _suelo(vs)} if vs else {}
    for g in (g for g in gs if "acs" in g.calculo):
        for c in _generador(g):
            if c.codigo in out:
                out[c.codigo].filas += c.filas
            else:
                out[c.codigo] = c
    for x in [*vs, *gs]:                                 # los de otros módulos (fancoils…), ya hechos
        for c in getattr(x, "memoria", None) or ():
            if c.codigo in out:
                raise ValueError(f"El cálculo {c.codigo} está repetido en la memoria.")
            out[c.codigo] = c
    return [c for c in out.values() if c.filas]


def por_pieza(ms: Sequence[Calculo]) -> List[Tuple[str, Calculo, Fila]]:
    """(código de la pieza, cálculo, fila), también para las piezas que comparten una fila. Una pieza con varias filas de un cálculo (el panel de una sala con
    varios circuitos) se queda con la peor."""
    orden = [NO, REVISAR, PENDIENTE, CUMPLE, DATO]
    out: Dict[tuple, tuple] = {}
    for m in ms:
        for f in m.filas:
            for k in (f.codigo, *f.tambien):
                if (k, m.codigo) not in out or orden.index(f.veredicto) < orden.index(out[k, m.codigo][2].veredicto):
                    out[k, m.codigo] = (k, m, f)
    return list(out.values())


def propiedades(m: Calculo, f: Fila) -> Dict[str, object]:
    """Lo que lleva en el IFC la pieza de esa fila."""
    out = {"Calculo": f"{m.codigo} · {m.titulo}", "Norma": m.norma, "Apartado": m.apartado, "Metodo": m.metodo, "Supuestos": " ".join(m.supuestos) or "Ninguno", "Fila_de_la_memoria": f.codigo}
    out.update({clave(d): d[2] for d in [*f.datos, *f.resultado]})
    return {**out, "Exigencia": f.exige, "Veredicto": f.veredicto, "Nota": f.nota or "Ninguna"}


# ------------------------------------------------------------------ CSV
CAB = ("Cálculo", "Qué se calcula", "Norma", "Apartado", "Código", "Datos", "Resultado", "Exigencia", "Veredicto", "Nota")


def _junto(ds: Sequence[Dato]) -> str:
    return "; ".join(f"{d[0]}: {valor(d)} {d[1]}".strip() for d in ds)


def filas(ms: Sequence[Calculo]) -> List[tuple]:
    """Una fila por pieza y cálculo."""
    return [(m.codigo, m.titulo, m.norma, m.apartado, f.codigo, _junto(f.datos), _junto(f.resultado), f.exige, f.veredicto, f.nota) for m in ms for f in m.filas]


def escribe_csv(ms: Sequence[Calculo], ruta: str) -> str:
    """La memoria en una sola tabla, para filtrar."""
    with open(ruta, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(CAB)
        w.writerows(filas(ms))
    return ruta


# ------------------------------------------------------------------ PDF, en A4 apaisado
ANCHO, ALTO, MARGEN = 297.0, 210.0, 14.0
COLOR = {CUMPLE: "RG_MEMORIA_BIEN", NO: "RG_MEMORIA_MAL", REVISAR: "RG_MEMORIA_OJO", PENDIENTE: "RG_MEMORIA_OJO", DATO: "RG_ROTULOS"}
#: ancho medio de una letra respecto a su alto, con holgura para que nada se salga
LETRA = 0.53


def _ancho(s: str, h: float) -> float:
    """Lo que ocupa un texto (mm), contando que las mayúsculas son más anchas."""
    return sum(0.70 if ch.isupper() else LETRA for ch in s) * h


def _parte(txt: str, ancho: float, h: float) -> List[str]:
    """Un texto en renglones que quepan en ``ancho`` mm."""
    out = [""]
    for p in str(txt).split():
        if out[-1] and _ancho(f"{out[-1]} {p}", h) > ancho:
            out.append("")
        out[-1] = f"{out[-1]} {p}".strip()
    return out


class _Hojas:
    """Va llenando hojas de arriba abajo."""

    def __init__(self, info: Dict[str, str]):
        self.info, self.hojas = info, []
        self.nueva()

    def nueva(self):
        """Empieza otra hoja."""
        self.y = ALTO - MARGEN
        self.hojas.append([])

    def texto(self, x, y, s, h=2.3, capa="RG_ROTULOS"):
        """Una línea, alineada a la izquierda."""
        self.hojas[-1].append(sheet.Prim("text", capa, [(x, y)], s, h, 0.0, "l"))

    def parrafo(self, s, h=2.5, sangria=0.0, capa="RG_ROTULOS", tras=1.0):
        """Texto corrido."""
        for r in _parte(s, ANCHO - 2 * MARGEN - sangria, h):
            if self.y < MARGEN + 8:
                self.nueva()
            self.texto(MARGEN + sangria, self.y - h / 2, r, h, capa)
            self.y -= 1.55 * h
        self.y -= tras

    def titulo(self, s, h=3.8):
        """Título, que no se queda solo al pie."""
        if self.y < MARGEN + 45:
            self.nueva()
        self.y -= 2.5
        self.parrafo(s, h, capa="RG_MEMORIA_TITULO", tras=0.6)

    def tabla(self, cab: Sequence[str], filas_: Sequence[Sequence[str]], h=2.2, color: Optional[int] = None):
        """Tabla a todo lo ancho, con las columnas según lo que llevan. ``color``: la columna del veredicto."""
        cab, filas_ = list(cab), [[str(x) for x in f] for f in filas_]
        util = ANCHO - 2 * MARGEN
        justo = [max(_ancho(w, h) for s in [c, "-", *(f[i] for f in filas_)] for w in s.split()) + 2.4 for i, c in enumerate(cab)]
        quiere = [max(j, min(75.0, max(_ancho(s, h) for s in [f[i] for f in filas_] + [""]) + 2.4)) for i, j in enumerate(justo)]
        sobra, falta = util - sum(justo), sum(q - j for q, j in zip(quiere, justo))
        ws = [j + (q - j) * min(1.0, max(0.0, sobra) / falta if falta else 0.0) for q, j in zip(quiere, justo)]

        def pinta(f, capa=None):
            cs = [_parte(s, w - 2.0, h) for s, w in zip(f, ws)]
            alto = max(len(c) for c in cs) * 1.35 * h + 1.3
            if self.y - alto < MARGEN + 6:
                return False
            x = MARGEN
            for i, (c, w) in enumerate(zip(cs, ws)):
                self.hojas[-1].append(sheet.Prim("poly", "RG_MEMORIA_CABEZA" if capa else "RG_MEMORIA_RAYA", [(x, self.y), (x + w, self.y), (x + w, self.y - alto), (x, self.y - alto)], fill=bool(capa)))
                for k, s in enumerate(c):
                    self.texto(x + 1.0, self.y - 0.9 - h / 2 - k * 1.35 * h, s, h, capa or (COLOR.get(f[i], "RG_ROTULOS") if i == color else "RG_ROTULOS"))
                x += w
            self.y -= alto
            return True
        if self.y < MARGEN + 22:
            self.nueva()
        pinta(cab, "RG_MEMORIA_TITULO")
        for f in filas_:
            if not pinta(f):
                self.nueva()
                pinta(cab, "RG_MEMORIA_TITULO")
                pinta(f)
        self.y -= 3.0

    def cierra(self) -> List[sheet.Sheet]:
        """Las hojas, con su pie."""
        pie = " · ".join(x for x in (self.info.get("obra", ""), "Memoria de cálculo", self.info.get("fecha", "")) if x)
        out = []
        for k, ps in enumerate(self.hojas, 1):
            ps.append(sheet.Prim("text", "RG_ROTULOS", [(MARGEN, MARGEN - 4)], pie, 2.0, 0.0, "l"))
            ps.append(sheet.Prim("text", "RG_ROTULOS", [(ANCHO - MARGEN, MARGEN - 4)], f"{k} de {len(self.hojas)}", 2.0, 0.0, "r"))
            out.append(sheet.Sheet("A4", ANCHO, ALTO, 1, ps, {**self.info, "plano": "Memoria de cálculo"}))
        return out


def hojas(ms: Sequence[Calculo], info: Optional[Dict[str, str]] = None, avisos: Sequence[str] = ()) -> List[sheet.Sheet]:
    """La memoria en hojas: resumen, lo que hay que mirar y cada cálculo con sus piezas."""
    p = _Hojas(dict(info or {}))
    p.parrafo("Memoria de cálculo", 5.5, capa="RG_MEMORIA_TITULO", tras=1.5)
    p.parrafo("Suelo radiante" + (", bomba de calor y agua caliente" if any(m.codigo == "MC13" for m in ms) else "") + ". Los códigos son los del plano, la medición y el IFC, donde cada pieza lleva su fila de esta memoria en el grupo RedAgua_ seguido del "
              "código del cálculo.", 2.6, tras=2.0)
    p.tabla(("Cálculo", "Qué se calcula", "Norma", "Apartado", "Resultado"), [(m.codigo, m.titulo, m.norma, m.apartado, ", ".join(f"{n} {v.lower()}" for v, n in m.cuenta().items())) for m in ms])
    p.parrafo("CUMPLE y NO CUMPLE: frente a una norma o al límite del fabricante. REVISAR: no incumple una norma, pero no llega a una recomendación o a un criterio propio. PENDIENTE: falta un dato. DATO: resultado sin límite.", 2.2)
    mira = [(m.codigo, f.codigo, m.titulo, _junto(f.resultado), f.exige, f.veredicto, f.nota) for v in (NO, REVISAR, PENDIENTE) for m in ms for f in m.filas if f.veredicto == v and m.codigo not in ("MC07", "MC08")]
    p.titulo("Lo que hay que mirar")
    if mira:
        p.tabla(("Cálculo", "Código", "Qué", "Resultado", "Exigencia", "Veredicto", "Nota"), mira, color=5)
    for m in ms:
        if m.codigo in ("MC07", "MC08") and (k := [f.codigo for f in m.filas if f.veredicto not in (CUMPLE, DATO)]):
            p.parrafo(f"{m.codigo}, {m.titulo.lower()}: {len(k)} de {len(m.filas)} por {'revisar' if m.codigo == 'MC07' else 'aprobar'}. {m.supuestos[0]}", 2.3)
    if not mira:
        p.parrafo("Nada más.")
    for m in ms:
        p.titulo(f"{m.codigo} · {m.titulo}")
        p.parrafo(f"Norma: {m.norma}. Apartado: {m.apartado}.", tras=0.2)
        p.parrafo("Cómo: " + m.metodo, tras=0.2)
        if m.supuestos:
            p.parrafo("Se supone: " + " ".join(m.supuestos), tras=0.2)
        p.y -= 1.0
        cab = list(dict.fromkeys(rotulo(d) for f in m.filas for d in [*f.datos, *f.resultado]))
        con = any(f.nota for f in m.filas)
        cuerpo = []
        for f in m.filas:
            ds = {rotulo(d): valor(d) for d in [*f.datos, *f.resultado]}
            cuerpo.append([f.codigo + (f" ({', '.join(f.tambien)})" if f.tambien else ""), *(ds.get(x, "-") for x in cab), f.exige, f.veredicto, *([f.nota] if con else [])])
        p.tabla(["Código", *cab, "Exigencia", "Veredicto", *(["Nota"] if con else [])], cuerpo, color=len(cab) + 2)
    if avisos:
        p.titulo("Avisos del cálculo")
        for x in avisos:
            p.parrafo("· " + x, 2.3, tras=0.4)
    return p.cierra()
