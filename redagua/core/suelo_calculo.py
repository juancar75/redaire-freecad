# SPDX-License-Identifier: GPL-3.0-or-later
"""Cálculo del suelo radiante en calefacción: emisión, impulsión, caudal y pérdida de carga. Sin FreeCAD ni Qt.

Cotejado el 2026-12-31 con la UNE-EN 1264, partes 2, 3 y 4 (edición de febrero de 2022). Tubo dentro del mortero (tipo A):

* Emisión: parte 2, fórmulas 4 a 9; pared del tubo, fórmula 26; tubo en régimen laminar, anexo B; tetones, fórmula 28.
* Máximo del suelo: parte 2, fórmulas 19 a 21 (curva límite). No basta con la temperatura media: el punto más caliente queda
  encima del tubo.
* Impulsión, salto y caudal: parte 3, fórmulas 1, 13, 14 y 15. La fórmula 1 se resuelve exacta, en vez de con sus aproximaciones
  8 a 11.
* 350 mbar por circuito es un «no debería exceder» de la parte 3, 4.1.3.1: se avisa, no se impide.
* Las tablas llevan solo los valores que hacen falta para calcular; el texto de la norma no está aquí.
* La pérdida de carga la calcula «fluids» (Caleb Bell, MIT; copia en redagua/terceros): Darcy con el factor de Colebrook exacto,
  laminar por debajo de Re 2040, y las curvas con el método de Rennels. PENDIENTE: caudalímetro y válvula del colector.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from ..terceros.fluids.fittings import bend_rounded
from ..terceros.fluids.friction import friction_factor

NORMA = "UNE-EN 1264-2, -3 y -4:2022"
B, ALFA, SU0, LU0 = 6.7, 10.8, 0.045, 1.0
#: tubo de referencia de la norma: conductividad (W/mK) y pared (m)
TUBO_LAMBDA0, TUBO_PARED0 = 0.35, 0.002
#: anexo B: W/m²K dentro del tubo, viscosidad (m²/s) y Reynolds desde el que se toma turbulento
ALFA_TURB, ALFA_LAM, VISCOSIDAD, RE_LAMINAR = 2200.0, 200.0, 8.0e-7, 2320.0
R_ACABADOS = (0.0, 0.05, 0.10, 0.15)
A_T = (1.23, 1.188, 1.156, 1.134)
PASOS = (0.05, 0.075, 0.10, 0.15, 0.20, 0.225, 0.30, 0.375)
A_U = ((1.069, 1.056, 1.043, 1.037), (1.066, 1.053, 1.041, 1.035), (1.063, 1.05, 1.039, 1.0335), (1.057, 1.046, 1.035, 1.0305),
       (1.051, 1.041, 1.0315, 1.0275), (1.048, 1.038, 1.0295, 1.026), (1.0395, 1.031, 1.024, 1.021), (1.03, 1.0221, 1.0181, 1.015))
A_D = ((1.013, 1.013, 1.012, 1.011), (1.021, 1.019, 1.016, 1.014), (1.029, 1.025, 1.022, 1.018), (1.04, 1.034, 1.029, 1.024),
       (1.046, 1.04, 1.035, 1.03), (1.049, 1.043, 1.038, 1.033), (1.053, 1.049, 1.044, 1.039), (1.056, 1.051, 1.046, 1.042))
#: curva límite según el paso (filas) y mortero sobre el tubo / conductividad (columnas, m²K/W)
SU_LAMBDA = (0.0208, 0.0292, 0.0375, 0.0458, 0.0542, 0.0625, 0.0708, 0.0792)
B_G = ((91.5, 96.8, 100, 100, 100, 100, 100, 100), (83.5, 89.9, 96.3, 99.5, 100, 100, 100, 100),
       (75.4, 82.9, 89.3, 95.5, 98.8, 100, 100, 100), (61.1, 69.2, 76.3, 82.7, 87.5, 91.8, 95.1, 97.8),
       (48.2, 56.2, 63.1, 69.1, 74.5, 81.3, 86.4, 90.0), (42.5, 49.5, 56.5, 62.0, 67.5, 75.3, 81.6, 86.1),
       (26.8, 31.6, 36.4, 41.5, 47.5, 57.5, 65.3, 72.4), (13.7, 15.5, 18.2, 21.5, 27.5, 40.0, 49.1, 58.3))
N_G = ((0.005, 0.002, 0, 0, 0, 0, 0, 0), (0.021, 0.018, 0.011, 0.002, 0, 0, 0, 0), (0.043, 0.041, 0.033, 0.014, 0.005, 0, 0, 0),
       (0.085, 0.082, 0.076, 0.055, 0.038, 0.024, 0.014, 0.006), (0.13, 0.129, 0.123, 0.105, 0.083, 0.057, 0.040, 0.028),
       (0.154, 0.153, 0.146, 0.13, 0.11, 0.077, 0.056, 0.041), (0.253, 0.253, 0.245, 0.228, 0.195, 0.145, 0.114, 0.086),
       (0.421, 0.421, 0.405, 0.385, 0.325, 0.230, 0.183, 0.142))
#: °C del punto más caliente del suelo; en baños, grados por encima del aire
SUELO_MAX, BANO_MAS = {"ocupada": 29.0, "fachada": 35.0}, 9.0
DP_MAX_MBAR = 350.0
R_ACABADO_MAX = 0.15
MORTERO_MIN_M = 0.030
#: qué hay debajo de la sala
DEBAJO = ("Sin indicar", "Local calefactado", "Local sin calefactar o terreno", "Exterior")
#: HIPÓTESIS de partida, editables: tubo, forjado y rugosidad. La conductividad del tubo (PE-X) y del mortero son de la norma.
#: fraccion_tetones: volumen de los tetones en el mortero, PENDIENTE del fabricante del panel
DEFAULTS = {"d_ext": 16.0, "espesor": 1.8, "lambda_tubo": 0.35, "mortero_m": 0.045, "lambda_mortero": 1.2, "fraccion_tetones": 0.0,
            "lambda_tetones": 0.035, "salto_K": 5.0, "salto_min_K": 3.0, "r_forjado": 0.25, "r_techo": 0.17, "rugosidad_mm": 0.0015,
            "curva_tubo": None, "kvs_ida": 0.0, "kvs_retorno": 0.0, "fuente_kvs": ""}
FUENTE_DP = "fluids 1.3.1: Darcy-Colebrook y curvas por Rennels"


@dataclass
class Circuito:
    """Datos de un circuito y, tras :func:`calcular`, sus resultados."""
    nombre: str
    area_m2: float
    area_fachada_m2: float
    paso_mm: float
    paso_fachada_mm: float
    longitud_m: float
    carga_W: float
    t_interior: float = 20.0
    r_acabado: float = 0.10          # m²K/W; 0,10 es lo que la norma asume para diseñar viviendas
    r_aislante: float = 0.75
    t_debajo: float = 20.0
    bano: bool = False
    curvas: Sequence[Tuple[float, float]] = ()   # (grados, radio en mm) de cada curva
    mortero_m: float = 0.0           # mortero sobre el tubo; 0: el de los ajustes
    debajo: str = "Local calefactado"
    # resultados
    q: float = 0.0                   # W/m² medios
    q_limite: float = 0.0            # W/m² con el suelo a su temperatura máxima
    laminar: bool = False
    retorno: float = 0.0
    caudal_kg_h: float = 0.0
    velocidad: float = 0.0
    dp_mbar: float = 0.0             # tubo recto y curvas
    dp_curvas_mbar: float = 0.0
    dp_colector_mbar: float = 0.0    # caudalímetro y válvula de retorno, abiertos del todo; 0 si el fabricante no da su kvs
    reynolds: float = 0.0
    suelo: float = 0.0
    suelo_fachada: float = 0.0
    falta_W: float = 0.0
    ajuste_mbar: float = 0.0         # lo que hay que estrangular respecto al más desfavorable
    avisos: List[str] = field(default_factory=list)

    @property
    def dp_total_mbar(self) -> float:
        """Tubo, curvas y colector."""
        return self.dp_mbar + self.dp_colector_mbar


@dataclass
class Resultado:
    impulsion: float
    caudal_kg_h: float
    dp_mbar: float
    manda: str                       # circuito que fija la impulsión
    circuitos: List[Circuito] = field(default_factory=list)
    fuente_dp: str = FUENTE_DP       # de dónde sale la pérdida de carga
    con_colector: bool = False       # si la pérdida lleva las válvulas del colector

    @property
    def aviso_dp(self) -> str:
        """Qué lleva la pérdida de carga."""
        return ("La pérdida incluye el tubo y el caudalímetro y la válvula del colector, abiertos" if self.con_colector
                else "La pérdida no incluye las válvulas del colector")


def del_catalogo(cat: Optional[dict]) -> dict:
    """Ajustes del cálculo que da un catálogo: medidas y curva de pérdida del tubo, y kvs del colector."""
    t, c = (cat or {}).get("tubo") or {}, (cat or {}).get("colector") or {}
    out = {k: t[k] for k in ("d_ext", "espesor") if k in t}
    if t.get("perdida"):
        out["curva_tubo"] = t["perdida"]
    out.update({k: c[k] for k in ("kvs_ida", "kvs_retorno", "fuente_kvs") if c.get(k)})
    return out


def perdida_de_curva(curva: dict, m_kg_h: float, t: float) -> Optional[float]:
    """mbar por metro de tubo recto según la gráfica del fabricante (una recta en escala logarítmica); ``None`` fuera de ella."""
    if not curva["desde_kg_h"] <= m_kg_h <= curva["hasta_kg_h"]:
        return None
    r = curva["mbar_m_a_100_kg_h"] * (m_kg_h / 100.0) ** curva["exponente"]
    f = sorted((float(k), v) for k, v in (curva.get("por_temperatura") or {}).items())
    if f:
        xs, ys = [x for x, _ in f], [y for _, y in f]
        r *= _entre(xs, ys, t) / _entre(xs, ys, curva["temperatura"])
    return r


def _entre(xs, ys, x: float) -> float:
    """Interpolación lineal; fuera de la tabla, su extremo."""
    if x <= xs[0]:
        return ys[0]
    for x0, x1, y0, y1 in zip(xs, xs[1:], ys, ys[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return ys[-1]


def _tabla(tabla, columnas, paso: float, x: float) -> float:
    return _entre(PASOS, [_entre(columnas, f, x) for f in tabla], paso)


def _mortero(s) -> float:
    """Conductividad del mortero, con sus tetones."""
    v = s["fraccion_tetones"]
    return (1 - v) * s["lambda_mortero"] + v * s["lambda_tetones"]


def _comprueba(paso_mm: float, s) -> None:
    """El método solo vale dentro de sus límites: fuera no se inventa nada."""
    x = s["mortero_m"] / _mortero(s)
    if not PASOS[0] <= paso_mm / 1000 <= PASOS[-1]:
        raise ValueError(f"Paso de {paso_mm:.0f} mm: el cálculo de la norma va de 50 a 375 mm.")
    if not SU_LAMBDA[0] <= x <= SU_LAMBDA[-1]:
        raise ValueError(f"{s['mortero_m'] * 1000:.0f} mm de mortero sobre el tubo: el cálculo va de "
                         f"{math.ceil(SU_LAMBDA[0] * _mortero(s) * 1000)} a {SU_LAMBDA[-1] * _mortero(s) * 1000:.0f} mm.")
    if not 0.008 <= s["d_ext"] / 1000 <= 0.030:
        raise ValueError("Diámetro del tubo fuera de la norma (8 a 30 mm).")


def kh(paso_mm: float, r_acabado: float, s=None, laminar: bool = False) -> float:
    """Coeficiente K_H (W/m²K): potencia por grado de diferencia media entre agua y aire."""
    s = {**DEFAULTS, **(s or {})}
    _comprueba(paso_mm, s)
    t, d, pared, su = paso_mm / 1000, s["d_ext"] / 1000, s["espesor"] / 1000, s["mortero_m"]
    prod = ((1 / ALFA + SU0 / LU0) / (1 / ALFA + su / _mortero(s) + r_acabado)
            * _entre(R_ACABADOS, A_T, r_acabado) ** (1 - t / 0.075)
            * _tabla(A_U, R_ACABADOS, t, r_acabado) ** (100 * (0.045 - su))
            * _tabla(A_D, R_ACABADOS, t, r_acabado) ** (250 * (d - 0.020)))
    extra = (math.log(d / (d - 2 * pared)) / (2 * s["lambda_tubo"])
             - math.log(d / (d - 2 * TUBO_PARED0)) / (2 * TUBO_LAMBDA0))
    if laminar:
        extra += 1 / (ALFA_LAM * (d - 2 * pared)) - 1 / (ALFA_TURB * (d - 2 * TUBO_PARED0))
    return prod / (1 / B + 1.1 / math.pi * prod * t * extra)


def salto_limite(paso_mm: float, k: float, ti: float, suelo_max: float, s=None) -> float:
    """Diferencia media entre agua y aire con la que el punto más caliente del suelo llega a ``suelo_max`` (curva límite)."""
    s = {**DEFAULTS, **(s or {})}
    _comprueba(paso_mm, s)
    if suelo_max <= ti:
        return 0.0
    x, t = s["mortero_m"] / _mortero(s), paso_mm / 1000
    phi = ((suelo_max - ti) / 9.0) ** 1.1
    dt = phi * (_tabla(B_G, SU_LAMBDA, t, x) / k) ** (1 / (1 - _tabla(N_G, SU_LAMBDA, t, x)))
    return min(dt, flujo_max(ti, suelo_max) / k)


def aislante_min(debajo: str, t_debajo: float) -> float:
    """Resistencia mínima del aislante (m²K/W) según lo que hay debajo."""
    if debajo == DEBAJO[3]:
        return 1.25 if t_debajo >= 0 else 1.5 if t_debajo >= -5 else 2.0
    return 1.25 if debajo == DEBAJO[2] else 0.75


def temperatura_suelo(q: float, ti: float) -> float:
    """Temperatura media del suelo que da ``q`` W/m² (curva básica)."""
    return ti + (max(q, 0.0) / 8.92) ** (1 / 1.1)


def flujo_max(ti: float, suelo_max: float) -> float:
    """W/m² de un suelo que estuviera entero a ``suelo_max`` (curva básica)."""
    return 8.92 * max(0.0, suelo_max - ti) ** 1.1


def salto_medio(tv: float, tr: float, ti: float) -> float:
    """Diferencia media logarítmica entre agua y aire."""
    a, b = tv - ti, tr - ti
    if a <= 0 or b <= 0:
        return 0.0
    return a if abs(a - b) < 1e-6 else (a - b) / math.log(a / b)


def _k_media(c: Circuito, s) -> float:
    f = min(c.area_fachada_m2, c.area_m2) if c.paso_fachada_mm else 0.0
    return (kh(c.paso_mm, c.r_acabado, s, c.laminar) * (c.area_m2 - f)
            + (kh(c.paso_fachada_mm, c.r_acabado, s, c.laminar) * f if f else 0.0)) / c.area_m2


def _del_circuito(c: Circuito, s) -> dict:
    return {**s, "mortero_m": c.mortero_m} if c.mortero_m else s


def _biseca(f, lo: float, hi: float) -> float:
    """Cero de una función creciente."""
    for _ in range(60):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if f(m) < 0 else (lo, m)
    return (lo + hi) / 2


def agua(t: float):
    """(densidad kg/m³, viscosidad dinámica Pa·s) del agua a ``t`` °C: ajuste de Kell y de Vogel."""
    rho = 1000.0 * (1 - (t + 288.9414) * (t - 3.9863) ** 2 / (508929.2 * (t + 68.12963)))
    return rho, 2.414e-5 * 10 ** (247.8 / (t + 273.15 - 140.0))


def perdida_mbar(m_kg_h: float, longitud_m: float, d_int_mm: float, t: float, curvas=(), rugosidad_mm: float = 0.0015):
    """(total en mbar, parte de las curvas en mbar, velocidad en m/s, Reynolds). ``longitud_m``: la del tubo entero; la de las
    curvas se descuenta, porque su coeficiente ya lleva la fricción."""
    rho, mu = agua(t)
    d = d_int_mm / 1000.0
    v = m_kg_h / 3600.0 / rho / (math.pi * d * d / 4)
    if v <= 0:
        return 0.0, 0.0, 0.0, 0.0
    re = rho * v * d / mu
    f = friction_factor(Re=re, eD=rugosidad_mm / d_int_mm)
    pv = rho * v * v / 2 / 100.0
    recto = max(0.0, longitud_m - sum(math.radians(a) * r for a, r in curvas) / 1000.0)
    iguales: dict = {}
    for a, r in curvas:
        k = (round(a, 1), round(r, 1))
        iguales[k] = iguales.get(k, 0) + 1
    dc = pv * sum(n * bend_rounded(Di=d, angle=a, rc=r / 1000.0, fd=f) for (a, r), n in iguales.items())
    return f * recto / d * pv + dc, dc, v, re


def calcular(cs: Sequence[Circuito], impulsion: float = 0.0, ajustes=None) -> Resultado:
    """Impulsión (la fija el circuito que más pide, sin contar baños, con el salto de diseño), caudales y pérdidas.

    Un circuito con poco caudal va en laminar y emite menos: se repite el cálculo hasta que no cambia ninguno más."""
    s = {**DEFAULTS, **(ajustes or {})}
    if not cs:
        raise ValueError("No hay circuitos que calcular.")
    sin = [c.nombre for c in cs if c.carga_W <= 0]
    if sin:
        raise ValueError("Falta la carga de calefacción de: " + ", ".join(sin) + ".")
    for c in cs:
        c.laminar = False
    d_int = s["d_ext"] - 2 * s["espesor"]
    while True:
        r = _pasada(cs, impulsion, s)
        nuevos = [c for c in cs if not c.laminar and c.velocidad * d_int / 1000 / VISCOSIDAD < RE_LAMINAR]
        if not nuevos:
            return r
        for c in nuevos:
            c.laminar = True


def dp_diseno(cat: Optional[dict]) -> float:
    """mbar con que el fabricante diseña el tubo de un circuito, como mucho; 0 si no lo dice. No es un límite de la norma."""
    return float(((cat or {}).get("diseno") or {}).get("dp_max_mbar") or 0.0)


def sobre_diseno(cs: Sequence[Circuito], cat: Optional[dict]) -> List[str]:
    """Circuitos cuyo tubo pierde más de lo que recomienda el fabricante. Es un criterio suyo, no un incumplimiento de la norma."""
    d = dp_diseno(cat)
    return [f"{c.nombre}: {c.dp_mbar:.0f} mbar en su tubo; {cat['fabricante']} diseña con {d:.0f} como mucho (criterio de diseño del fabricante, no de la "
            f"norma: {cat['diseno']['fuente']}). Con un circuito más en la sala, baja." for c in cs if d and c.dp_mbar > d]


def calcular_juntos(grupos: Sequence[Tuple[Sequence[Circuito], Optional[dict]]]) -> List[Resultado]:
    """Varios colectores, (circuitos, ajustes) de cada uno, con una sola impulsión: la del que más pide. Supone un generador sin mezcla por
    colector."""
    rs = [calcular(cs, ajustes=a) for cs, a in grupos]
    if len(rs) < 2:
        return rs
    peor = max(rs, key=lambda r: r.impulsion)
    out = []
    for (cs, a), r in zip(grupos, rs):
        if r is not peor:
            r = calcular(cs, peor.impulsion, a)
            r.manda = peor.manda
        out.append(r)
    return out


def _pasada(cs: Sequence[Circuito], impulsion: float, s0) -> Resultado:
    """Un cálculo completo con el régimen (laminar o no) que ya tiene cada circuito."""
    pide = {}
    for c in cs:
        s = _del_circuito(c, s0)
        c.avisos, c.falta_W = [], 0.0
        k = _k_media(c, s)
        # el suelo no puede pasar de su máximo: ni el paso normal ni el de fachada
        topes = [salto_limite(c.paso_mm, kh(c.paso_mm, c.r_acabado, s, c.laminar), c.t_interior,
                              c.t_interior + BANO_MAS if c.bano else SUELO_MAX["ocupada"], s)]
        if c.area_fachada_m2 and c.paso_fachada_mm:
            topes.append(salto_limite(c.paso_fachada_mm, kh(c.paso_fachada_mm, c.r_acabado, s, c.laminar), c.t_interior,
                                      SUELO_MAX["fachada"], s))
        c.q_limite = k * min(topes)
        pide[id(c)] = min([c.carga_W / c.area_m2 / k] + topes)
    s = s0
    if impulsion <= 0:
        base = [c for c in cs if not c.bano] or list(cs)
        impulsion = max(c.t_interior + _biseca(lambda x, c=c: salto_medio(x + s["salto_K"], x, 0.0) - pide[id(c)], 0.01, 80)
                        + s["salto_K"] for c in base)
        manda = max(base, key=lambda c: c.t_interior + pide[id(c)]).nombre
    else:
        manda = "impulsión fijada por el técnico"
    d_int = s["d_ext"] - 2 * s["espesor"]
    for c in cs:
        s = _del_circuito(c, s0)
        dt, k = pide[id(c)], _k_media(c, s)
        top = salto_medio(impulsion, impulsion - s["salto_min_K"], c.t_interior)
        por_agua = top < dt
        dt = min(dt, top)
        c.q = k * dt
        falta = c.carga_W - c.q * c.area_m2
        c.falta_W = falta if falta > 0.01 * c.carga_W else 0.0
        c.retorno = _biseca(lambda x, c=c, dt=dt: salto_medio(impulsion, x, c.t_interior) - dt,
                            c.t_interior + 0.01, impulsion - 0.5)
        c.suelo = temperatura_suelo(kh(c.paso_mm, c.r_acabado, s, c.laminar) * dt, c.t_interior)
        c.suelo_fachada = (temperatura_suelo(kh(c.paso_fachada_mm, c.r_acabado, s, c.laminar) * dt, c.t_interior)
                           if c.area_fachada_m2 and c.paso_fachada_mm else 0.0)
        ro = 1 / ALFA + c.r_acabado + s["mortero_m"] / _mortero(s)
        ru = c.r_aislante + s["r_forjado"] + s["r_techo"]
        abajo = max(0.0, (c.q * ro + c.t_interior - c.t_debajo) / ru)   # W/m² que se van hacia abajo
        c.caudal_kg_h = (c.q + abajo) * c.area_m2 / (4190.0 * (impulsion - c.retorno)) * 3600
        c.dp_mbar, c.dp_curvas_mbar, c.velocidad, c.reynolds = perdida_mbar(
            c.caudal_kg_h, c.longitud_m, d_int, (impulsion + c.retorno) / 2, c.curvas, s["rugosidad_mm"])
        if s["curva_tubo"]:                          # el tubo recto, de la gráfica del fabricante; las curvas, por fórmula
            pm = perdida_de_curva(s["curva_tubo"], c.caudal_kg_h, (impulsion + c.retorno) / 2)
            if pm is None:
                c.avisos.append(f"caudal de {c.caudal_kg_h:.0f} kg/h, fuera de la gráfica del tubo: su pérdida va por fórmula")
            else:
                c.dp_mbar = c.dp_curvas_mbar + pm * max(0.0, c.longitud_m - sum(math.radians(a) * r for a, r in c.curvas) / 1000.0)
        c.dp_colector_mbar = sum(1000.0 * (c.caudal_kg_h / 1000.0 / kv) ** 2 for kv in (s["kvs_ida"], s["kvs_retorno"]) if kv)
        if c.falta_W:
            c.avisos.append(f"faltan {c.falta_W:.0f} W: " + ("más impulsión, menos paso u otro emisor" if por_agua else
                                                              "el suelo ya está a su máximo; junta el tubo o pon otro emisor"))
        if c.dp_mbar > DP_MAX_MBAR:
            c.avisos.append(f"pérdida de carga de {c.dp_mbar:.0f} mbar; la norma recomienda no pasar de {DP_MAX_MBAR:.0f}: "
                            "divide el circuito")
        if c.r_acabado > R_ACABADO_MAX:
            c.avisos.append("acabado del suelo de más de 0,15 m²K/W: fuera de la norma")
        if s["mortero_m"] < MORTERO_MIN_M:
            c.avisos.append("menos de 30 mm de mortero sobre el tubo: solo con un mortero especial y el visto bueno del proveedor")
        if c.debajo == DEBAJO[0]:
            c.avisos.append("di qué hay debajo de la sala, para comprobar el aislante")
        pide_r = aislante_min(c.debajo, c.t_debajo)
        if c.r_aislante < pide_r:
            c.avisos.append(f"aislante de {c.r_aislante:.2f} m²K/W y hacen falta {pide_r:.2f}".replace(".", ","))
    peor = max(c.dp_total_mbar for c in cs)
    for c in cs:
        c.ajuste_mbar = peor - c.dp_total_mbar
    con = bool(s0["kvs_ida"] and s0["kvs_retorno"])
    fuente = FUENTE_DP
    if s0["curva_tubo"]:
        fuente = f"Tubo: {s0['curva_tubo']['fuente']}. Curvas del trazado: {FUENTE_DP}"
    if con:
        fuente += f". Colector: kvs {s0['kvs_ida']:g} y {s0['kvs_retorno']:g} m³/h ({s0['fuente_kvs']})"
    return Resultado(impulsion, sum(c.caudal_kg_h for c in cs), peor, manda, list(cs), fuente, con)


CABECERA = ("Circuito", "Área m²", "Paso mm", "Tubo m", "W", "W/m²", "Límite W/m²", "Suelo °C", "Retorno °C", "Caudal l/h", "Tubo mbar", "Colector mbar",
            "Ajuste mbar", "Avisos")


def caudal_l_h(r: Resultado, c: Circuito) -> float:
    """Caudal del circuito en litros por hora."""
    return c.caudal_kg_h / agua((r.impulsion + c.retorno) / 2)[0] * 1000


def filas(r: Resultado) -> List[tuple]:
    """Tabla del colector, para la pantalla y el informe."""
    out = []
    for c in r.circuitos:
        paso = f"{c.paso_mm:.0f}" + (f"/{c.paso_fachada_mm:.0f}" if c.suelo_fachada else "")
        suelo = f"{c.suelo:.1f}" + (f"/{c.suelo_fachada:.1f}" if c.suelo_fachada else "")
        out.append((c.nombre, f"{c.area_m2:.1f}", paso, f"{c.longitud_m:.0f}", f"{c.q * c.area_m2:.0f}", f"{c.q:.0f}", f"{c.q_limite:.0f}", suelo,
                    f"{c.retorno:.1f}", f"{caudal_l_h(r, c):.0f}", f"{c.dp_mbar:.0f}",
                    f"{c.dp_colector_mbar:.0f}" if r.con_colector else "-", f"{c.ajuste_mbar:.0f}", "; ".join(c.avisos)))
    return out
