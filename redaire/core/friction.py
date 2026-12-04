# SPDX-License-Identifier: GPL-3.0-or-later
"""Pérdida por fricción en tramo recto: Darcy-Weisbach + Colebrook-White."""
from __future__ import annotations

import math

P_ATM = 101325.0


def air_props(t_c: float = 20.0):
    """Densidad (kg/m3) y viscosidad dinámica (Pa·s) del aire seco a nivel del mar."""
    T = t_c + 273.15
    rho = P_ATM / (287.05 * T)
    mu = 1.458e-6 * T ** 1.5 / (T + 110.4)  # Sutherland
    return rho, mu


def friction_factor(re: float, rel_rough: float) -> float:
    """Colebrook-White resuelto por iteración, arrancando de Swamee-Jain."""
    if re <= 0:
        return 0.0
    if re < 2300:
        return 64.0 / re
    f = 0.25 / math.log10(rel_rough / 3.7 + 5.74 / re ** 0.9) ** 2
    for _ in range(50):
        new = (-2.0 * math.log10(rel_rough / 3.7 + 2.51 / (re * math.sqrt(f)))) ** -2
        if abs(new - f) < 1e-12:
            return new
        f = new
    return f


def pressure_gradient(q_m3h: float, de_mm: float, roughness_mm: float, t_c: float = 20.0):
    """Gradiente de fricción (Pa/m) con diámetro equivalente y su velocidad V_eq.

    Devuelve (R Pa/m, V_eq m/s, Re, f).
    """
    rho, mu = air_props(t_c)
    d = de_mm / 1000
    v = q_m3h / 3600 / (math.pi * d * d / 4)
    re = rho * v * d / mu
    f = friction_factor(re, roughness_mm / de_mm)
    return f / d * rho * v * v / 2, v, re, f


def dynamic_pressure(v: float, t_c: float = 20.0) -> float:
    """Presión dinámica Pv = rho·v²/2 (Pa) con la densidad del aire a t_c °C."""
    rho, _ = air_props(t_c)
    return rho * v * v / 2
