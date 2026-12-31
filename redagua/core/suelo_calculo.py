# SPDX-License-Identifier: GPL-3.0-or-later
"""Cálculo del suelo radiante en calefacción: emisión, impulsión, caudal y pérdida de carga. Sin FreeCAD ni Qt.

PROVISIONAL. Método de la UNE-EN 1264 (tubo embebido en mortero, tipo A) **sin cotejar con el texto de la edición de 2022**:

* Constantes ``B``, ``ALFA``, ``SU0``, ``LU0`` y tabla ``AT``: anexo A de la UNE-EN 1264 tal como lo publica CYPE en su
  «Cálculo de la instalación» de CYPECAD MEP (info.cype.com, consultado el 2026-12-31).
* VERIFICAR con la norma: la fórmula de ``a_B``, el exponente de ``a_T``, la curva básica 8,92·Δθ^1,1 y la conductividad del
  mortero (1,2 W/mK). Están escritas de memoria.
* VERIFICAR: no se aplica el factor del diámetro del tubo (``a_D``) ni el del espesor de mortero (``a_U``), que sí están en la
  norma: valen 1 con tubo de 20 mm y 45 mm de mortero. Con tubo de 16 la emisión real es algo menor.
* La pérdida de carga la calcula «fluids» (Caleb Bell, MIT; copia en redagua/terceros): Darcy con el factor de Colebrook exacto,
  laminar por debajo de Re 2040, y las curvas con el método de Rennels. PENDIENTE: caudalímetro y válvula del colector.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

from ..terceros.fluids.fittings import bend_rounded
from ..terceros.fluids.friction import friction_factor

B, ALFA, SU0, LU0 = 6.7, 10.8, 0.045, 1.0
AT = ((0.0, 1.23), (0.05, 1.188), (0.10, 1.156), (0.15, 1.134))
#: máximos publicados (Orkli 2017, que cita la UNE-EN 1264-2; Interempresas, sobre la edición de 2022). VERIFICAR
SUELO_MAX = {"ocupada": 29.0, "baño": 33.0, "fachada": 35.0}
DP_MAX_MBAR = 350.0
#: HIPÓTESIS de partida, editables
DEFAULTS = {"d_ext": 16.0, "espesor": 1.8, "mortero_m": 0.045, "lambda_mortero": 1.2, "salto_K": 5.0, "salto_min_K": 3.0,
            "r_forjado": 0.25, "alfa_abajo": 5.9, "rugosidad_mm": 0.0015}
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
    r_acabado: float = 0.05          # m²K/W
    r_aislante: float = 0.75
    t_debajo: float = 20.0
    bano: bool = False
    curvas: Sequence[Tuple[float, float]] = ()   # (grados, radio en mm) de cada curva
    # resultados
    q: float = 0.0                   # W/m² medios
    retorno: float = 0.0
    caudal_kg_h: float = 0.0
    velocidad: float = 0.0
    dp_mbar: float = 0.0             # tubo recto y curvas
    dp_curvas_mbar: float = 0.0
    reynolds: float = 0.0
    suelo: float = 0.0
    suelo_fachada: float = 0.0
    falta_W: float = 0.0
    ajuste_mbar: float = 0.0         # lo que hay que estrangular respecto al más desfavorable
    avisos: List[str] = field(default_factory=list)


@dataclass
class Resultado:
    impulsion: float
    caudal_kg_h: float
    dp_mbar: float
    manda: str                       # circuito que fija la impulsión
    circuitos: List[Circuito] = field(default_factory=list)


def _at(r: float) -> float:
    if r <= 0:
        return AT[0][1]
    for (a, x), (b, y) in zip(AT, AT[1:]):
        if r <= b:
            return x + (y - x) * (r - a) / (b - a)
    return AT[-1][1]


def kh(paso_mm: float, r_acabado: float, s=None) -> float:
    """Coeficiente K_H (W/m²K): potencia por grado de diferencia media entre agua y aire."""
    s = {**DEFAULTS, **(s or {})}
    a_b = (1 / ALFA + SU0 / LU0) / (1 / ALFA + SU0 / s["lambda_mortero"] + r_acabado)
    return B * a_b * _at(r_acabado) ** (1 - paso_mm / 75.0)


def temperatura_suelo(q: float, ti: float) -> float:
    """Temperatura media del suelo que da ``q`` W/m² (curva básica)."""
    return ti + (max(q, 0.0) / 8.92) ** (1 / 1.1)


def flujo_max(ti: float, suelo_max: float) -> float:
    """W/m² que da el suelo a su temperatura máxima."""
    return 8.92 * max(0.0, suelo_max - ti) ** 1.1


def salto_medio(tv: float, tr: float, ti: float) -> float:
    """Diferencia media logarítmica entre agua y aire."""
    a, b = tv - ti, tr - ti
    if a <= 0 or b <= 0:
        return 0.0
    return a if abs(a - b) < 1e-6 else (a - b) / math.log(a / b)


def _k_media(c: Circuito, s) -> float:
    f = min(c.area_fachada_m2, c.area_m2) if c.paso_fachada_mm else 0.0
    return (kh(c.paso_mm, c.r_acabado, s) * (c.area_m2 - f)
            + (kh(c.paso_fachada_mm, c.r_acabado, s) * f if f else 0.0)) / c.area_m2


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
    """Impulsión (la fija el circuito que más pide, sin contar baños, con el salto de diseño), caudales y pérdidas."""
    s = {**DEFAULTS, **(ajustes or {})}
    if not cs:
        raise ValueError("No hay circuitos que calcular.")
    sin = [c.nombre for c in cs if c.carga_W <= 0]
    if sin:
        raise ValueError("Falta la carga de calefacción de: " + ", ".join(sin) + ".")
    pide = {}
    for c in cs:
        c.avisos, c.falta_W = [], 0.0
        k = _k_media(c, s)
        q = c.carga_W / c.area_m2
        # el suelo no puede pasar de su máximo: ni el paso normal ni el de fachada
        dt = q / k
        topes = [flujo_max(c.t_interior, SUELO_MAX["baño" if c.bano else "ocupada"]) / kh(c.paso_mm, c.r_acabado, s)]
        if c.area_fachada_m2 and c.paso_fachada_mm:
            topes.append(flujo_max(c.t_interior, SUELO_MAX["fachada"]) / kh(c.paso_fachada_mm, c.r_acabado, s))
        dt = min([dt] + topes)
        pide[id(c)] = dt
    if impulsion <= 0:
        base = [c for c in cs if not c.bano] or list(cs)
        impulsion = max(c.t_interior + _biseca(lambda x, c=c: salto_medio(x + s["salto_K"], x, 0.0) - pide[id(c)], 0.01, 80)
                        + s["salto_K"] for c in base)
        manda = max(base, key=lambda c: c.t_interior + pide[id(c)]).nombre
    else:
        manda = "impulsión fijada por el técnico"
    d_int = s["d_ext"] - 2 * s["espesor"]
    for c in cs:
        dt, k = pide[id(c)], _k_media(c, s)
        top = salto_medio(impulsion, impulsion - s["salto_min_K"], c.t_interior)
        por_agua = top < dt
        dt = min(dt, top)
        c.q = k * dt
        falta = c.carga_W - c.q * c.area_m2
        c.falta_W = falta if falta > 0.01 * c.carga_W else 0.0
        c.retorno = _biseca(lambda x, c=c, dt=dt: salto_medio(impulsion, x, c.t_interior) - dt,
                            c.t_interior + 0.01, impulsion - 0.5)
        c.suelo = temperatura_suelo(kh(c.paso_mm, c.r_acabado, s) * dt, c.t_interior)
        c.suelo_fachada = (temperatura_suelo(kh(c.paso_fachada_mm, c.r_acabado, s) * dt, c.t_interior)
                           if c.area_fachada_m2 and c.paso_fachada_mm else 0.0)
        ro = 1 / ALFA + c.r_acabado + s["mortero_m"] / s["lambda_mortero"]
        ru = c.r_aislante + s["r_forjado"] + 1 / s["alfa_abajo"]
        abajo = max(0.0, (c.q * ro + c.t_interior - c.t_debajo) / ru)   # W/m² que se van hacia abajo
        c.caudal_kg_h = (c.q + abajo) * c.area_m2 / (4186.0 * (impulsion - c.retorno)) * 3600
        c.dp_mbar, c.dp_curvas_mbar, c.velocidad, c.reynolds = perdida_mbar(
            c.caudal_kg_h, c.longitud_m, d_int, (impulsion + c.retorno) / 2, c.curvas, s["rugosidad_mm"])
        if c.falta_W:
            c.avisos.append(f"faltan {c.falta_W:.0f} W: " + ("más impulsión, menos paso u otro emisor" if por_agua else
                                                              "el suelo ya está a su máximo, hace falta otro emisor"))
        if c.dp_mbar > DP_MAX_MBAR:
            c.avisos.append(f"pérdida de carga de {c.dp_mbar:.0f} mbar, más de {DP_MAX_MBAR:.0f}: divide el circuito")
    peor = max(c.dp_mbar for c in cs)
    for c in cs:
        c.ajuste_mbar = peor - c.dp_mbar
    return Resultado(impulsion, sum(c.caudal_kg_h for c in cs), peor, manda, list(cs))


CABECERA = ("Circuito", "Área m²", "Paso mm", "Tubo m", "W", "W/m²", "Suelo °C", "Retorno °C", "Caudal l/h", "Pérdida mbar",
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
        out.append((c.nombre, f"{c.area_m2:.1f}", paso, f"{c.longitud_m:.0f}", f"{c.q * c.area_m2:.0f}", f"{c.q:.0f}", suelo,
                    f"{c.retorno:.1f}", f"{caudal_l_h(r, c):.0f}", f"{c.dp_mbar:.0f}", f"{c.ajuste_mbar:.0f}", "; ".join(c.avisos)))
    return out
