# SPDX-License-Identifier: GPL-3.0-or-later
"""Cálculo de la bomba de calor, el ACS y la red general hasta los colectores. Sin FreeCAD ni Qt.

* **ACS**: demanda del CTE DB-HE, anejo F (28 l por persona y día a 60 °C, con las personas según los dormitorios).
* **Depósito de ACS**: UNE-EN 12831-3, minuto a minuto: la curva de lo que se gasta contra la de lo que se repone.
* **Tubo de ACS**: UNE 149201: caudal de cálculo, velocidad y pérdida. El retorno no lo trata: CTE DB-HS 4.
* **Potencia**: las horas que pide el agua del suelo radiante (salas más lo que se va hacia abajo) en el día de proyecto, más las que pide el ACS, en 24 h.
* **Red**: pérdida del tubo y coeficientes de los accesorios, del fabricante (``catalogs/red``); diámetro, el menor que cumple los topes de
  :data:`DEFAULTS`, que son criterio propio.
* **Vaso**: UNE 100155, UNE-EN 12828 (anexo D) y el método del fabricante de la máquina si lo da. Manda el que pide más.
"""
from __future__ import annotations

import json
import math
import os
from typing import Dict, List, Optional, Sequence, Tuple

from . import suelo_calculo as calc

_CAT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs")
#: HIPÓTESIS editables. Red: tope de pérdida por metro y de velocidad (40 mm c.a. por metro y 1 m/s, práctica habitual; ninguna UNE los fija)
DEFAULTS = {"mbar_m_max": 4.0, "v_max": 1.0, "t_fria": 10.0, "t_acs": 60.0, "l_persona": 28.0, "p_valvula_bar": 4.0, "p_llenado_bar_abs": 2.0,
            "t_exterior": -7.0,
            "l_h_retorno": 250.0, "horas_retorno": 24.0, "t_pasillo": 20.0,
            # depósito: altura de la sonda sobre la del depósito (HIPÓTESIS: a la mitad), agua mezclada en el grifo, parte del depósito que se calienta
            # (vertical con serpentín), espera hasta que la máquina da calor y coeficiente de su pérdida, en kWh al día por raíz de litro
            "sonda": 0.5, "t_grifo": 42.0, "f_carga": 0.96, "espera_min": 4, "k_perdida": 0.11,
            # tubo de ACS: tope propio de velocidad, por el ruido (la UNE 149201 deja de 0,5 a 3,5 m/s en multicapa), y rugosidad del PE-RT
            "v_max_acs": 2.0, "rugosidad_mm": 0.0004, "p_reductora_kPa": 350.0}
#: kWh de cada uso de un día del perfil de extracción L, por hora: Reglamento (UE) 814/2013, anexo III. Es el que declara el fabricante de la máquina
PERFIL_L = {7: 1.715, 8: 3.92, 9: 0.21, 10: 0.105, 11: 0.21, 12: 0.315, 14: 0.105, 15: 0.105, 16: 0.105, 18: 0.315, 19: 0.105, 20: 0.735, 21: 3.71}
#: l/s de agua caliente de cada aparato: CTE DB-HS 4, tabla 2.1
APARATOS = {"lavamanos": 0.03, "lavabo": 0.065, "ducha": 0.10, "bañera": 0.20, "bañera pequeña": 0.15, "bidé": 0.065, "fregadero": 0.10, "lavavajillas": 0.10,
            "lavadero": 0.10, "lavadora": 0.15}
#: aparatos que se suponen en cada local si no se dicen (HIPÓTESIS)
SUPUESTOS = {"baño": ("lavabo", "bañera"), "aseo": ("lavabo", "ducha"), "cocina": ("fregadero", "lavavajillas"), "lavadero": ("lavadero", "lavadora")}
#: diámetro interior mínimo del retorno de ACS (mm): CTE DB-HS 4, 4.4.2
D_INT_RETORNO = 16.0
#: personas según los dormitorios (CTE DB-HE, anejo F)
PERSONAS = {1: 1.5, 2: 3.0, 3: 4.0, 4: 5.0, 5: 6.0, 6: 6.0}
#: capacidades comerciales habituales de los vasos (l)
VASOS = (8, 12, 18, 25, 35, 50, 80)
#: espesor mínimo del aislamiento (mm) con agua de 40 a 60 °C y 0,040 W/(m·K): RITE, IT 1.2.4.2.1; diámetro hasta, interior, exterior
AISLANTE = ((35.0, 25.0, 35.0), (60.0, 30.0, 40.0), (90.0, 30.0, 40.0))
NORMAS = "CTE DB-HE (HE 4 y anejo F), CTE DB-HS 4, UNE-EN 12831-3, UNE 149201, RITE (IT 1.2.4.2.1), UNE-EN 12828 y UNE 100155"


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
def acs(dormitorios: int, a=None, bruto_l: float = 200.0) -> dict:
    """Demanda de ACS de una vivienda: personas, litros al día a 60 °C y kWh al día, con lo que pierde un depósito de esos litros brutos."""
    a = {**DEFAULTS, **(a or {})}
    if dormitorios < 1:
        raise ValueError("Falta el número de dormitorios: sin él no se sabe cuánta agua caliente hace falta (CTE DB-HE, anejo F).")
    n = PERSONAS.get(dormitorios, 7.0)
    litros = n * a["l_persona"]
    kwh = litros * 1.163 * (a["t_acs"] - a["t_fria"]) / 1000.0
    pierde = a["k_perdida"] * math.sqrt(bruto_l) * (a["t_acs"] - a["t_pasillo"]) / 45.0
    return {"dormitorios": dormitorios, "personas": n, "l_dia": litros, "kWh_agua": kwh, "kWh_deposito": pierde, "kWh_dia": kwh + pierde}


def deposito_acs(litros: float, kW: float, t_carga: float, demanda: dict, kwh_retorno: float = 0.0, a=None, dias: int = 10) -> dict:
    """El depósito de ACS con serpentín según la UNE-EN 12831-3, minuto a minuto durante varios días (así la punta le pilla en distintos momentos).

    Arranca cuando el agua fría llega a la sonda y para con el depósito lleno. Mientras recalienta, el agua se mezcla, y por eso la norma pide que nunca
    quede menos de ``minimo_kWh``. El serpentín da menos cuanto más caliente está el depósito. Devuelve las energías, el margen peor (negativo: no
    cumple), las horas de máquina al día y lo que dura la recarga más larga. No hace falta la transmisión del serpentín: la temperatura media sale de la
    energía que hay dentro."""
    a = {**DEFAULTS, **(a or {})}
    k = litros * a["f_carga"] * 1.163 / 1000.0
    lleno, arranca = k * (a["t_acs"] - a["t_fria"]), k * (a["t_acs"] - a["t_fria"]) * (1 - a["sonda"])
    minimo = k * (1 - a["sonda"] / 2) * (a["t_grifo"] - a["t_fria"])
    total = sum(PERFIL_L.values())
    gasto = [PERFIL_L.get(h, 0.0) / total * demanda["kWh_agua"] / 60 for h in range(24)]
    pierde = (demanda["kWh_deposito"] + kwh_retorno) / 1440.0
    q, marcha, lleva, minutos, larga, peor = lleno, False, 0, 0, 0, math.inf
    for i in range(1440 * dias):
        q -= pierde + gasto[i // 60 % 24]
        if not marcha and q <= arranca:
            marcha, lleva = True, 0
        if marcha:
            if lleva >= a["espera_min"]:
                q += kW * max(0.0, 1 - q / k / (t_carga - a["t_fria"])) / 60.0
            lleva, minutos = lleva + 1, minutos + 1
            larga = max(larga, lleva)
            marcha = q < lleno and lleva < 1440
        peor = min(peor, q - minimo)
        if q < 0:                                        # se ha vaciado: no hay más que calcular
            q = 0.0
    return {"lleno_kWh": lleno, "arranca_kWh": arranca, "minimo_kWh": minimo, "margen_kWh": peor, "cumple": peor >= -0.005, "h_dia": minutos / 60.0 / dias, "recarga_min": larga,
            "l_grifo_lleno": lleno / 1.163e-3 / (a["t_grifo"] - a["t_fria"]), "l_grifo_arranca": arranca / 1.163e-3 / (a["t_grifo"] - a["t_fria"])}


def sonda_mas_alta(litros: float, kW: float, t_carga: float, demanda: dict, kwh_retorno: float = 0.0, a=None) -> Optional[float]:
    """Lo más arriba que puede estar la sonda del depósito, de 0 a 1 y de 5 en 5 centésimas, para que cumpla; ``None`` si no cumple en ningún sitio."""
    return next((s / 100 for s in range(90, 5, -5) if deposito_acs(litros, kW, t_carga, demanda, kwh_retorno, {**(a or {}), "sonda": s / 100})["cumple"]), None)


def caudal_instalado(local: str, aparatos: Optional[Sequence[str]] = None) -> Tuple[float, Tuple[str, ...]]:
    """(l/s de agua caliente de un local, sus aparatos). Sin aparatos, los de :data:`SUPUESTOS`."""
    ap = tuple(x.strip().lower() for x in aparatos or () if x.strip()) or next((v for k, v in SUPUESTOS.items() if local.lower().startswith(k)), ())
    malos = [x for x in ap if x not in APARATOS]
    if malos or not ap:
        raise ValueError(f"{local}: no sé cuánta agua caliente gasta «{', '.join(malos) or 'ese local'}». Aparatos que conozco: {', '.join(APARATOS)}.")
    return sum(APARATOS[x] for x in ap), ap


def caudal_calculo(instalado: float) -> float:
    """l/s que pasan a la vez en una vivienda (UNE 149201, edificios de viviendas de hasta 20 l/s), nunca más que los instalados."""
    return min(instalado, 0.682 * instalado ** 0.45 - 0.14) if instalado > 0 else 0.0


def mbar_m_formula(t: dict, l_h: float, temp: float, a=None) -> float:
    """Pérdida por metro con la fórmula de Swamee y Jain (UNE 149201), para los caudales a los que no llega la tabla del fabricante."""
    a = {**DEFAULTS, **(a or {})}
    rho, v, d = calc.agua(temp)[0], velocidad(t, l_h), d_int(t) / 1000.0
    nu = 1.78e-6 / (1 + 0.0337 * temp + 0.000221 * temp ** 2)             # Poiseuille
    f = 0.25 / math.log10(a["rugosidad_mm"] / 1000 / (3.7 * d) + 5.74 / (v * d / nu) ** 0.9) ** 2
    return f / d * rho * v * v / 200.0


def diametro_acs(red: dict, l_s: float, a=None) -> str:
    """El menor tubo, de 25 mm en adelante (CTE DB-HS 4, tabla 4.3: 20 mm como mínimo a un cuarto húmedo), que no pasa del tope de velocidad."""
    a = {**DEFAULTS, **(a or {})}
    ds = [d for d in sorted(red["tubos"], key=int) if red["tubos"][d].get("zeta") and int(d) >= 25]
    return next((d for d in ds if velocidad(red["tubos"][d], l_s * 3600) <= a["v_max_acs"]), ds[-1])


def retorno_acs(red: dict, d_ida: str, m_ida: float, m_retorno: float, codos: int = 0, tes: int = 0, adaptadores: int = 0, a=None, l_h_ida: float = 0.0) -> dict:
    """Retorno de ACS (CTE DB-HS 4, 4.4.2; la UNE 149201 no lo trata): tubo, caudal (el 10 % del de la ida, 250 l/h como poco y que no caiga más de 3 °C), lo que pierde el anillo y lo que tiene que dar su bomba, sin su válvula de retención."""
    a = {**DEFAULTS, **(a or {})}
    d = next(k for k in sorted(red["tubos"], key=int) if d_int(red["tubos"][k]) >= D_INT_RETORNO)

    def w_m(k):
        """W por metro con su coquilla y 0,040 W/(m·K), sin contar la capa de aire."""
        e = red["tubos"][k]["d_ext"]
        return 2 * math.pi * 0.040 * (a["t_acs"] - a["t_pasillo"]) / math.log((e + 2 * aislante_mm(e, False)) / e)
    w = w_m(d_ida) * m_ida, w_m(d) * m_retorno
    q3 = w[0] / (1.163 * 3.0)                            # para que el agua no pierda más de 3 °C en la ida
    q = max(a["l_h_retorno"], q3, 0.1 * l_h_ida)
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


def elige(cat: dict, q_suelo_W: float, demanda: dict, kwh_retorno: float = 0.0, a=None) -> Tuple[dict, List[dict]]:
    """(la máquina más pequeña que puede con el día de proyecto entero, comparación de todas). Si ninguna llega, la mayor. La máquina hace suelo o ACS, no las
    dos cosas a la vez: se suman las horas de una y otra, y las del ACS las da :func:`deposito_acs`."""
    inte = cat["interior"]
    dep = {m["ref"]: deposito_acs(inte["acs_l"], m["P_menos7_kW"], inte["t_carga_max"], demanda, kwh_retorno, a) for m in cat["maquinas"]}
    filas = [{"ref": m["ref"], "nombre": m["nombre"], "kW": m["P_menos7_kW"], "h_suelo": q_suelo_W / 1000.0 * 24 / m["P_menos7_kW"],
              "h_acs": dep[m["ref"]]["h_dia"]} for m in cat["maquinas"]]
    for f in filas:
        f["h_dia"] = f["h_suelo"] + f["h_acs"]
        f["basta"] = f["h_dia"] <= 24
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


def vaso_12828(litros: float, expansion_l: float, p0: float, p_fin: float) -> float:
    """Litros que pide la UNE-EN 12828 (anexo D) a un vaso de membrana: la expansión más su reserva de agua (la quinta parte del vaso hasta 15 l; por
    encima, el 0,5 % del agua y 3 l como poco), entre la presión de precarga y la final, las dos relativas."""
    f = (p_fin + 1) / (p_fin - p0)
    v = expansion_l * f / (1 - 0.2 * f) if 0.2 * f < 1 else math.inf
    return v if v <= 15 else max(15.0, (expansion_l + max(3.0, 0.005 * litros)) * f)


def vaso(litros: float, t: float, cat: Optional[dict] = None, a=None, maquina_l: float = 0.0) -> dict:
    """Vaso de expansión de membrana: litros por la UNE 100155, por la UNE-EN 12828 y por el fabricante, los que trae la máquina y el que hay que añadir.

    La 12828 se calcula con la temperatura real de cada parte: el suelo a ``t`` y los ``maquina_l`` litros de la máquina a la que calienta el ACS. Aparte
    sale su caso más desfavorable, con toda el agua a esa temperatura. La presión final es la de cierre de la válvula de seguridad, no la de apertura."""
    a = {**DEFAULTS, **(a or {})}
    pvs = a["p_valvula_bar"]
    pM, pm = min(0.9 * pvs + 1, pvs + 0.65), a["p_llenado_bar_abs"]
    une = litros * dilatacion(max(t, 30.0)) * pM / (pM - pm)
    f, inte = (cat or {}).get("vaso"), (cat or {}).get("interior") or {}
    fab = f["epsilon"] * litros / (1 - (98 + f["p1_kPa"]) / (98 + f["p2_kPa"])) * f["margen"] if f else 0.0
    trae, tope = float(inte.get("vaso_l") or 0), float(inte.get("agua_max_l") or math.inf)
    t_max = max(float(inte.get("t_carga_max") or t), t)
    p0, cierra = float(inte.get("precarga_bar") or pm - 1), float(inte.get("seguridad_cierra_bar") or 0.9 * pvs)

    def e(temp):
        """Lo que se dilata un litro desde el agua fría."""
        return 1 - calc.agua(temp)[0] / calc.agua(a["t_fria"])[0]
    en = vaso_12828(litros, (litros - maquina_l) * e(t) + maquina_l * e(t_max), p0, cierra)
    en_max = vaso_12828(litros, litros * e(t_max), p0, cierra)
    falta = max(une, en, fab if litros > tope else 0.0) - trae
    otro = next((v for v in VASOS if v >= falta), VASOS[-1]) if falta > 0 or litros > tope else 0
    return {"agua_l": litros, "une_l": une, "en_12828_l": en, "en_12828_max_l": en_max, "fabricante_l": fab, "trae_l": trae, "agua_max_l": tope, "anadir_l": otro, "p_max_bar_abs": pM, "p_min_bar_abs": pm}
