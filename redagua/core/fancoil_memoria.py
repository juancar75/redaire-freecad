# SPDX-License-Identifier: GPL-3.0-or-later
"""La memoria de cálculo de los fancoils (MC31 a MC37), que ``core/memoria.py`` suma a la del suelo y la bomba de calor. Sin FreeCAD ni Qt.

Nada se vuelve a calcular: se lee de ``core/fancoil.py``, con los códigos de sus piezas.
"""
from __future__ import annotations

from typing import List

from . import fancoil_calculo as fc
from . import suelo_inventario as iv
from .memoria import CUMPLE, DATO, NO, PENDIENTE, REVISAR, Calculo, Fila

n = iv.fijo


def memoria(x, gen) -> List[Calculo]:
    """Los cálculos de unos fancoils y de su bomba de calor en frío."""
    c, a = x.calculo, x.calculo["ajustes"]
    out: List[Calculo] = []

    def nuevo(*q):
        out.append(Calculo(*q))
        return out[-1].filas.append
    pon = nuevo("MC31", "Elección de cada fancoil", "Criterio propio, con la tabla del fabricante", "sin apartado: ninguna UNE de las usadas dice cómo elegirlo",
                "El modelo más pequeño que da la carga total y la sensible de la sala. En los dormitorios, sin pasar de la velocidad media; en las demás, hasta un "
                f"{n(a['margen_velocidad'] * 100, 0)} % de lo que va de la media a la máxima. Caudal y potencia, los de velocidad media.",
                [f"Cargas de cada sala: dato de entrada ({c['fuente_cargas']}); esta memoria no las calcula.", f"Tabla del fabricante: {x.catalogo['condiciones']}.",
                 f"Rebaja del {n((1 - a['factor_aire']) * 100, 0)} % porque la sala estará a {n(a['t_sala'], 0)} °C: HIPÓTESIS, a confirmar con el programa del fabricante."])
    for u in c["us"]:
        q, v = u["q"], u["v"]
        pon(Fila(u["c"], [("Sala", "", q.sala, 0), ("Carga total", "W", round(q.total_W, 1), 0), ("Carga sensible", "W", round(q.sensible_W, 1) if q.sensible_W else PENDIENTE, 0), ("Modelo", "", u["m"]["modelo"], 0)],
                 [("Potencia total", "W", round(u["total_W"], 1), 0), ("Potencia sensible", "W", round(u["sensible_W"], 1), 0), ("Velocidad necesaria", "", x.pieza(u["c"]).datos["Velocidad_necesaria"], 0), ("Caudal", "l/h", round(u["l_h"], 1), 0)],
                 "Total y sensible de la sala, sin pasar de la velocidad máxima", REVISAR if v is None else PENDIENTE if not q.sensible_W else CUMPLE,
                 "No llega ni a la máxima" if v is None else "Falta la carga sensible" if not q.sensible_W else "El día peor pasa de la velocidad media" if v > 1 else ""))
    fr = c["frio"]
    pon = nuevo("MC32", "Bomba de calor en frío", "Criterio propio, con la tabla del fabricante de la máquina", "sin apartado", "La carga de todas las salas a la vez frente a lo que da la máquina en frío, en el modo más suave que llega.",
                ["Exterior a 35 °C y agua a 7 °C.", "Mientras calienta el agua sanitaria no refresca: esas horas no están descontadas."] + ([] if c["simultanea_dicha"] else ["Falta la carga simultánea: se ha sumado la punta de cada sala, que pide de más."]))
    pon(Fila("BC1", [("Máquina", "", c["maquina"], 0), ("Carga a la vez", "kW", round(c["simultanea_W"] / 1000, 3), 1), ("Suma de puntas", "kW", round(c["suma_W"] / 1000, 3), 1)],
             [("Potencia en frío", "kW", fr["kW"], 1), ("Modo", "", fr["modo"] or "Ninguno llega", 0), ("EER", "", fr["EER"], 2)] if fr else [("Potencia en frío", "kW", PENDIENTE, 1)],
             f"Desde {n(c['simultanea_W'] / 1000)} kW", PENDIENTE if not fr else CUMPLE if fr["modo"] else REVISAR, fr["nota"][0].upper() + fr["nota"][1:] if fr else "No está en el catálogo de RedAgua"))
    g = gen.calculo["ajustes"]
    pon = nuevo("MC33", "Tubos de agua fría", "Criterio propio; ninguna UNE lo fija", "sin apartado", "El menor tubo que no pasa de los dos topes, con el caudal de los fancoils a los que sirve. Pérdida por metro, de la tabla del fabricante; accesorios, por su coeficiente.",
                [f"Topes: {n(g['mbar_m_max'], 0)} mbar por metro y {n(g['v_max'], 0)} m/s.", f"Agua a {n(c['t_ida'], 0)} °C en la ida.", f"En los ramales, {a['d_ramal']} mm como mínimo.", "Recorrido propuesto por el techo del pasillo."])
    for t in x.tramos:
        ok = 0 < t.r_mbar_m <= g["mbar_m_max"] and t.v_ms <= g["v_max"]
        pon(Fila(t.codigo, [("De", "", t.de, 0), ("A", "", t.a, 0), ("Sirve a", "", t.circula, 0), ("Diámetro", "mm", float(t.d), 0), ("Largo", "m", t.metros, 2), ("Caudal", "l/h", round(t.l_h, 1), 0)],
                 [("Velocidad", "m/s", round(t.v_ms, 3), 2), ("DP por metro", "mbar", round(t.r_mbar_m, 2), 2), ("DP accesorios", "mbar", round(t.dp_local_mbar, 2), 1), ("DP tramo", "mbar", round(t.dp_mbar, 2), 1)],
                 f"Hasta {n(g['mbar_m_max'], 0)} mbar/m y {n(g['v_max'], 0)} m/s (criterio propio)", PENDIENTE if not t.r_mbar_m else CUMPLE if ok else REVISAR, "Fuera de la tabla del fabricante" if not t.r_mbar_m else ""))
    disp = c["disponible_kPa"]
    pon = nuevo("MC34", "Bomba de circulación en verano", "Curva del fabricante de la máquina", "sin apartado", "Lo que se pierde de la unidad exterior a cada fancoil y vuelta, con su batería, frente a lo que da la bomba de la máquina con ese caudal.",
                ["Válvulas de tres vías (la de cambio y la de cada fancoil) y llaves: sin dato del fabricante, no están sumadas.", "Todos los fancoils abiertos, a velocidad media."])
    for u in c["us"]:
        tot, k = (c["caminos"][u["c"]] + c["dp_comun_mbar"]) / 10, u["c"] == c["critico"]
        pon(Fila(u["c"], [("Caudal total", "l/h", round(c["caudal_l_h"], 1), 0), ("DP tramo común", "kPa", round(c["dp_comun_mbar"] / 10, 2), 1), ("DP tubos", "kPa", round(c["caminos"][u["c"]] / 10 - u["dp_kPa"], 2), 1), ("DP batería", "kPa", u["dp_kPa"], 1)],
                 [("DP total", "kPa", round(tot, 2), 1)], f"Hasta {n(disp, 0)} kPa (fabricante)" if disp else "Dentro de la curva de la bomba", NO if not disp or tot > disp else PENDIENTE,
                 ("El más desfavorable" if k else f"Le sobran {n((c['caminos'][c['critico']] - c['caminos'][u['c']]) / 10)} kPa frente al peor: se quitan en su llave de retorno") + "; faltan las válvulas", ("BA1",) if k else ()))
    pon = nuevo("MC35", "Aislamiento de los tubos de agua fría", "RITE y UNE-EN ISO 12241", "RITE, IT 1.2.4.2.1; UNE-EN ISO 12241, 4.1.3 y 4.5", "El mayor de dos mínimos: el del RITE para agua fría y el que deja la superficie por encima del punto de rocío.",
                [f"Aire alrededor del tubo: {n(a['t_aire'], 0)} °C y {n(a['hr_aire'] * 100, 0)} % dentro, {n(a['t_fuera'], 0)} °C y {n(a['hr_fuera'] * 100, 0)} % fuera (HIPÓTESIS).", f"Material de {n(a['lambda_aislante'], 3)} W/(m·K), acabado mate; con aluminio brillante haría falta más del doble contra la condensación.",
                 "Aire quieto y tubo horizontal; no se cuenta la pared del tubo.", "Juntas pegadas y sin cortes en llaves, tes y soportes."])

    def aisla(cod, tramo, d, mm, k, fuera):
        pide = max(k["rite_mm"], k["condensa_mm"])
        pon(Fila(cod, [("Tramo", "", tramo, 0), ("Diámetro", "mm", float(d), 0), ("Situación", "", "Fuera" if fuera else "Dentro", 0), ("Agua", "°C", a["t_ida_frio"], 0), ("Punto de rocío", "°C", round(k["rocio_C"], 2), 1)],
                 [("Mínimo del RITE", "mm", k["rite_mm"], 0), ("Mínimo sin condensar", "mm", k["condensa_mm"], 1), ("Grueso", "mm", float(mm), 0), ("Superficie", "°C", round(fc.t_superficie(float(d), mm, a["t_ida_frio"], k["t_aire"], a["emisividad"], a["lambda_aislante"]), 2), 1)],
                 f"Desde {n(pide)} mm", CUMPLE if mm >= pide else NO, "Manda " + ("el RITE" if k["manda"] == "RITE" else "la condensación")))
    for p in x.de("aislante"):
        d = p.tipo.split("|")[1].split("-")[0]
        aisla(p.codigo, p.datos["Tramo"], d, p.datos["Grueso_mm"], c["aislante"][d], False)
    corte = {t.codigo for t in gen.tramos if t.corte}
    for p in gen.de("aislante"):                         # por aquí también pasa el agua fría
        if p.datos["Tramo"] in corte:
            d, fuera = p.tipo.split("|")[1].split("-")[0], p.tipo.endswith("-ext")
            aisla(p.codigo, p.datos["Tramo"], d, p.datos["Grueso_mm"], fc.aislante_frio(float(d), fuera, a), fuera)
    pon = nuevo("MC36", "Condensados", "Criterio propio; las normas usadas no fijan este diámetro", "sin apartado", "El agua que corresponde a la parte latente de lo que da cada fancoil a velocidad media.",
                [f"Tubo de {n(a['d_desague'], 0)} mm y pendiente del {n(a['pendiente'] * 100, 0)} % como mínimo: HIPÓTESIS.", "Con sifón antes del saneamiento."])
    for u in c["us"]:
        d = x.pieza(f"DF{u['n']}")
        pon(Fila(d.codigo, [("Fancoil", "", u["c"], 0), ("Calor latente", "W", round(u["total_W"] - u["sensible_W"], 1), 0), ("Vierte en", "", u["st"].desagua or PENDIENTE, 0)], [("Agua", "l/h", d.datos["Condensado_l_h"], 2), ("Largo", "m", d.medicion, 2)],
                 "Tener dónde desaguar" if not u["st"].desagua else "Sin límite", DATO if u["st"].desagua else PENDIENTE, "" if u["st"].desagua else "No hay un desagüe al lado: a fachada, con bomba de condensados o a un sifón nuevo"))
    pon = nuevo("MC37", "Agua que circula en verano", "Fabricante de la máquina", "sin apartado", "Agua de los tubos de los fancoils, de los dos tramos hasta la unidad exterior y de la máquina.", ["Sin contar lo de dentro de los fancoils (PENDIENTE del fabricante)."])
    pon(Fila("BC1", [("Tubos de los fancoils", "l", round(c["agua_l"], 1), 0)], [("Agua que circula", "l", round(c["circula_l"], 1), 0)], "Mínimo de la máquina: PENDIENTE del fabricante", PENDIENTE, f"Como orientación, {c['volumen_referencia']}"))
    return out
