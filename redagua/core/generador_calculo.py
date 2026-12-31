# SPDX-License-Identifier: GPL-3.0-or-later
"""Cálculo de la bomba de calor, el ACS y la red general hasta los colectores. Sin FreeCAD ni Qt.

* **ACS**: demanda del CTE DB-HE, anejo F (28 l por persona y día a 60 °C, con las personas según los dormitorios).
* **Potencia**: la del agua del suelo radiante (salas más lo que se va hacia abajo) durante todo el día de proyecto, más el ACS de ese día.
* **Red**: pérdida del tubo y coeficientes de los accesorios, del fabricante (``catalogs/red``); diámetro, el menor que cumple los topes de
  :data:`DEFAULTS`, que son criterio propio.
* **Vaso**: UNE 100155, y el método del fabricante de la máquina si lo da. Manda el que pide más.
"""
from __future__ import annotations

import json
import math
import os
from typing import Dict, List, Optional, Sequence, Tuple

from . import suelo_calculo as calc

_CAT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs")
#: HIPÓTESIS editables. Red: tope de pérdida por metro y de velocidad (40 mm c.a. por metro y 1 m/s, práctica habitual; ninguna UNE los fija)
DEFAULTS = {"mbar_m_max": 4.0, "v_max": 1.0, "t_fria": 10.0, "t_acs": 60.0, "l_persona": 28.0, "perdida_deposito_kWh": 1.0, "p_valvula_bar": 4.0, "p_llenado_bar_abs": 2.0,
            "t_exterior": -7.0,
            "l_h_retorno": 250.0, "horas_retorno": 24.0, "t_pasillo": 20.0}
#: diámetro interior mínimo del retorno de ACS (mm): CTE DB-HS 4, 4.4.2
D_INT_RETORNO = 16.0
#: personas según los dormitorios (CTE DB-HE, anejo F)
PERSONAS = {1: 1.5, 2: 3.0, 3: 4.0, 4: 5.0, 5: 6.0, 6: 6.0}
#: capacidades comerciales habituales de los vasos (l)
VASOS = (8, 12, 18, 25, 35, 50, 80)
#: espesor mínimo del aislamiento (mm) con agua de 40 a 60 °C y 0,040 W/(m·K): RITE, IT 1.2.4.2.1; diámetro hasta, interior, exterior
AISLANTE = ((35.0, 25.0, 35.0), (60.0, 30.0, 40.0), (90.0, 30.0, 40.0))
NORMAS = "CTE DB-HE (HE 4 y anejo F), CTE DB-HS 4, RITE (IT 1.2.4.2.1) y UNE 100155"


def _lee(carpeta: str, nombre: str) -> dict:
    with open(os.path.join(_CAT, carpeta, nombre), encoding="utf-8") as fh:
        return json.load(fh)


def _todos(carpeta: str) -> Dict[str, dict]:
    ds = [_lee(carpeta, n) for n in sorted(os.listdir(os.path.join(_CAT, carpeta))) if n.endswith(".json")]
    return {d["fabricante"]: d for d in ds}


def generadores() -> Dict[str, dict]:
    """Catálogos de bombas de calor: fabricante → datos."""
    return _todos("generador")


def redes() -> Dict[str, dict]:
    """Catálogos de tubo y accesorios para la red general: fabricante → datos."""
    return _todos("red")


def d_int(t: dict) -> float:
    """Diámetro interior (mm) de un tubo del catálogo."""
    return t["d_ext"] - 2 * t["espesor"]


def litros_m(t: dict) -> float:
    """Agua por metro de tubo."""
    return math.pi * d_int(t) ** 2 / 4000.0


def velocidad(t: dict, l_h: float) -> float:
    """m/s."""
    return l_h / 3600.0 / litros_m(t)


def mbar_m(t: dict, l_h: float, temp: float, factor_60: float = 1.0) -> Optional[float]:
    """Pérdida por metro según la tabla del fabricante (recta en escala logarítmica entre dos caudales), corregida por la temperatura del agua
    en proporción entre sus dos datos, 10 y 60 °C. ``None`` si la tabla no llega a ese caudal."""
    tabla = sorted((float(k), v) for k, v in (t.get("mbar_m") or {}).items())
    q = l_h / 3600.0
    if not tabla or q > tabla[-1][0] * 1.001 or q <= 0:
        return None
    for (a, ra), (b, rb) in zip(tabla, tabla[1:]):
        if q <= b * 1.001:                               # por debajo del primero, con su misma pendiente
            break
    r = ra * (q / a) ** (math.log(rb / ra) / math.log(b / a))
    return r * (1 + (factor_60 - 1) * (temp - 10.0) / 50.0)


def diametro(red: dict, l_h: float, temp: float, a=None) -> str:
    """El menor tubo de la red que cumple los topes; el más barato, por tanto. Si ninguno llega, el mayor."""
    a = {**DEFAULTS, **(a or {})}
    ds = sorted(red["tubos"], key=int)
    for d in ds:
        t = red["tubos"][d]
        r = mbar_m(t, l_h, temp, red.get("factor_60C", 1.0))
        if r is not None and r <= a["mbar_m_max"] and velocidad(t, l_h) <= a["v_max"]:
            return d
    return ds[-1]


def perdida_local(zeta: float, t: dict, l_h: float, temp: float) -> float:
    """mbar de un accesorio por su coeficiente."""
    return zeta * calc.agua(temp)[0] * velocidad(t, l_h) ** 2 / 200.0


def aislante_mm(d_ext: float, fuera: bool, minimo: float = 0.0) -> float:
    """Espesor del aislamiento de un tubo de calefacción."""
    f = next((x for x in AISLANTE if d_ext <= x[0]), AISLANTE[-1])
    return max(f[2] if fuera else f[1], minimo)


# ------------------------------------------------------------------ ACS y potencia
def acs(dormitorios: int, a=None) -> dict:
    """Demanda de ACS de una vivienda: personas, litros al día a 60 °C y kWh al día, con lo que pierde el depósito."""
    a = {**DEFAULTS, **(a or {})}
    if dormitorios < 1:
        raise ValueError("Falta el número de dormitorios: sin él no se sabe cuánta agua caliente hace falta (CTE DB-HE, anejo F).")
    n = PERSONAS.get(dormitorios, 7.0)
    litros = n * a["l_persona"]
    kwh = litros * 1.163 * (a["t_acs"] - a["t_fria"]) / 1000.0
    return {"dormitorios": dormitorios, "personas": n, "l_dia": litros, "kWh_agua": kwh, "kWh_dia": kwh + a["perdida_deposito_kWh"]}


def retorno_acs(red: dict, d_ida: str, m_ida: float, m_retorno: float, codos: int = 0, tes: int = 0, adaptadores: int = 0, a=None) -> dict:
    """Retorno de ACS (CTE DB-HS 4, 4.4.2): tubo, caudal, lo que pierde el anillo y lo que tiene que dar su bomba, sin su válvula de retención."""
    a = {**DEFAULTS, **(a or {})}
    d = next(k for k in sorted(red["tubos"], key=int) if d_int(red["tubos"][k]) >= D_INT_RETORNO)

    def w_m(k):
        """W por metro con su coquilla y 0,040 W/(m·K), sin contar la capa de aire."""
        e = red["tubos"][k]["d_ext"]
        return 2 * math.pi * 0.040 * (a["t_acs"] - a["t_pasillo"]) / math.log((e + 2 * aislante_mm(e, False)) / e)
    w = w_m(d_ida) * m_ida, w_m(d) * m_retorno
    q3 = w[0] / (1.163 * 3.0)                            # para que el agua no pierda más de 3 °C en la ida
    q = max(a["l_h_retorno"], q3)
    t = red["tubos"][d_ida]
    z = t["zeta"]
    dp = sum((mbar_m(red["tubos"][k], q, a["t_acs"], red.get("factor_60C", 1.0)) or 0.0) * m for k, m in ((d_ida, m_ida), (d, m_retorno)))
    dp += perdida_local(z["codo"] * codos + z["paso"] * tes + z["adaptador"] * adaptadores, t, q, a["t_acs"])
    return {"d": d, "l_h": q, "l_h_3K": q3, "W": sum(w), "kWh_dia": sum(w) * a["horas_retorno"] / 1000.0, "caida_C": w[0] / (1.163 * q), "dp_kPa": dp / 10.0}


def potencia_suelo(rs: Sequence[calc.Resultado]) -> Tuple[float, float, float]:
    """(W que lleva el agua de los colectores, W que piden las salas, temperatura del retorno común)."""
    cs = [(r, c) for r in rs for c in r.circuitos]
    q = sum(c.caudal_kg_h * 4190.0 / 3600.0 * (r.impulsion - c.retorno) for r, c in cs)
    m = sum(c.caudal_kg_h for _, c in cs)
    return q, sum(c.carga_W for _, c in cs), sum(c.caudal_kg_h * c.retorno for _, c in cs) / m


def elige(cat: dict, q_suelo_W: float, kwh_acs: float) -> Tuple[dict, List[dict]]:
    """(la máquina más pequeña que puede con el día de proyecto entero, comparación de todas). Si ninguna llega, la mayor."""
    pide = q_suelo_W / 1000.0 * 24 + kwh_acs
    filas = [{"ref": m["ref"], "nombre": m["nombre"], "kW": m["P_menos7_kW"], "da_kWh": m["P_menos7_kW"] * 24, "pide_kWh": pide,
              "basta": m["P_menos7_kW"] * 24 >= pide} for m in cat["maquinas"]]
    i = next((k for k, f in enumerate(filas) if f["basta"]), len(filas) - 1)
    return cat["maquinas"][i], filas


def altura_bomba(cat: dict, l_h: float) -> Optional[float]:
    """kPa que le quedan a la bomba de la máquina para la instalación a su velocidad máxima; ``None`` por encima de su curva. Por debajo de su
    primer punto, el de ese punto."""
    c = sorted((float(k), v) for k, v in cat["curva_bomba"].items())
    q = l_h / 60.0
    if q > c[-1][0]:
        return None
    if q <= c[0][0]:
        return c[0][1]
    (a, pa), (b, pb) = next((x, y) for x, y in zip(c, c[1:]) if q <= y[0])
    return pa + (pb - pa) * (q - a) / (b - a)


# ------------------------------------------------------------------ expansión
def dilatacion(t: float) -> float:
    """Coeficiente de expansión del agua (UNE 100155), de 30 a 140 °C."""
    if not 30 <= t <= 140:
        raise ValueError("El coeficiente de expansión de la UNE 100155 vale de 30 a 140 °C.")
    return (-1.75 + 0.064 * t + 0.0036 * t * t if t <= 70 else -33.48 + 0.738 * t) / 1000.0


def vaso(litros: float, t: float, cat: Optional[dict] = None, a=None) -> dict:
    """Vaso de expansión de membrana: litros por la UNE 100155 y por el fabricante, los que trae la máquina y el que hay que añadir."""
    a = {**DEFAULTS, **(a or {})}
    pvs = a["p_valvula_bar"]
    pM, pm = min(0.9 * pvs + 1, pvs + 0.65), a["p_llenado_bar_abs"]
    une = litros * dilatacion(max(t, 30.0)) * pM / (pM - pm)
    f, inte = (cat or {}).get("vaso"), (cat or {}).get("interior") or {}
    fab = f["epsilon"] * litros / (1 - (98 + f["p1_kPa"]) / (98 + f["p2_kPa"])) * f["margen"] if f else 0.0
    trae, tope = float(inte.get("vaso_l") or 0), float(inte.get("agua_max_l") or math.inf)
    falta = max(une, fab if litros > tope else 0.0) - trae
    otro = next((v for v in VASOS if v >= falta), VASOS[-1]) if falta > 0 or litros > tope else 0
    return {"agua_l": litros, "une_l": une, "fabricante_l": fab, "trae_l": trae, "agua_max_l": tope, "anadir_l": otro, "p_max_bar_abs": pM, "p_min_bar_abs": pm}
