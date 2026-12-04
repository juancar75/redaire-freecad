# SPDX-License-Identifier: GPL-3.0-or-later
"""Clases de estanquidad y presión: UNE-EN 1507:2007 (rectangular) y UNE-EN 12237:2003 (circular).

Las dos contrastadas con el texto de las normas (25/11/2026). UNE-EN 1507 tabla 1: f_máx =
k · p^0,65 · 10^-3 (k 0,027 / 0,009 / 0,003 / 0,001 para A / B / C / D); negativa 200 / 500 /
750 / 750 Pa; positiva por clase de presión 1 / 2 / 3: 400 / 1000 / 2000 Pa (la clase A solo 1).
Ensayo de estanquidad (5.2): normalmente 10 m² como mínimo; presiones ± no menores que la de
diseño, 5 min dentro de ±5 %. Requisitos de deformación (4.3–4.5: flecha ≤ 0,4 % de la luz o
20 mm; junta ≤ 1/250 del lado mayor; abombamiento ≤ 3 % del ancho o 30 mm) son de ensayo.

Ninguna de las dos fija espesores: fija requisitos (tabla 1) y ensayos. Aquí se usa la tabla 1 para:
  - comprobar que la presión de diseño cabe en la presión estática límite de la clase elegida;
  - dar la clase de presión positiva necesaria (1: 400 Pa, 2: 1000 Pa, 3: 2000 Pa);
  - calcular la fuga máxima admisible f_máx = k · p^0,65 · 10^-3 (m³/s por m² de conducto).
Requisitos de deformación (apartados 4.3-4.5) se comprueban en ensayo, no en cálculo.

UNE-EN 12237:2003 tabla 2 (circular), contrastada con el texto de la norma (25/11/2026): mismo
límite de fuga f_máx = k · p^0,65 · 10^-3 (k = 0,027 / 0,009 / 0,003 / 0,001 para A / B / C / D) y
un único límite de presión por clase: A +500/-500, B +1000/-750, C y D +2000/-750 Pa (D:
aplicaciones especiales). La norma dice que sus requisitos de fuga valen también para rectangular.
Ensayo in situ (7.1.1, 7.2.1): sección aislada con al menos el 10 % de la superficie de la red y,
si es posible, 10 m²; presiones positiva y negativa no menores que la de diseño, 5 min dentro de
±5 %. El oval se asimila a circular (HIPÓTESIS).
"""
from __future__ import annotations

from typing import List, Optional, Tuple

NORM = "UNE-EN 1507:2007"
NORM_C = "UNE-EN 12237:2003"

# Tabla 2 de UNE-EN 12237: clase -> (positiva, negativa) Pa
TABLE_2_12237 = {"A": (500, 500), "B": (1000, 750), "C": (2000, 750), "D": (2000, 750)}

# Tabla 1: clase -> (k, ps negativa límite, ps positiva límite por clase de presión 1/2/3)
TABLE_1 = {
    "A": (0.027, 200, (400, None, None)),
    "B": (0.009, 500, (400, 1000, 2000)),
    "C": (0.003, 750, (400, 1000, 2000)),
    "D": (0.001, 750, (400, 1000, 2000)),   # aplicaciones especiales
}


def f_max(leak_class: str, p_test: float) -> float:
    """Límite de fuga (m³·s⁻¹·m⁻²) a la presión de ensayo (Pa)."""
    k = TABLE_1[leak_class][0]
    return k * abs(p_test) ** 0.65 * 1e-3


def pressure_class(leak_class: str, p_design: float) -> Tuple[Optional[int], str]:
    """Clase de presión positiva necesaria, o None si la clase de estanquidad no llega."""
    k, neg, pos = TABLE_1[leak_class]
    if p_design < 0:
        ok = -p_design <= neg
        return (None if not ok else 0), (f"depresión {p_design:.0f} Pa ≤ {neg} Pa (clase {leak_class})" if ok
                                         else f"NO CUMPLE: depresión {p_design:.0f} Pa > {neg} Pa admisibles en clase {leak_class}")
    for i, lim in enumerate(pos, start=1):
        if lim is not None and p_design <= lim:
            return i, f"clase de presión {i} (hasta +{lim} Pa)"
    return None, f"NO CUMPLE: +{p_design:.0f} Pa supera la presión límite de la clase {leak_class}"


def circular_ok(leak_class: str, p_design: float) -> Tuple[bool, str]:
    """UNE-EN 12237 Tabla 2: ¿la presión de diseño cabe en la clase de estanquidad?"""
    pos, neg = TABLE_2_12237[leak_class]
    lim = pos if p_design >= 0 else neg
    if abs(p_design) <= lim:
        return True, f"{p_design:+.0f} Pa ≤ {'+' if p_design >= 0 else '-'}{lim} Pa (clase {leak_class})"
    return False, f"NO CUMPLE: {p_design:+.0f} Pa supera ±{lim} Pa de la clase {leak_class}"


def check(res, leak_class: str, p_design: float) -> List[List[str]]:
    """Filas de resumen: clase, presión y fuga máxima admisible por norma."""
    segs = [s for s in res.segments.values() if s.section]
    rect = [s for s in segs if s.section.shape == "rectangular"]
    rnd = [s for s in segs if s.section.shape != "rectangular"]
    from .une_en16798 import ATC_MIN, ATC_OF_CLASS, ATC_REC
    atc = ATC_OF_CLASS.get(leak_class, "-")
    rows = [["Clase de estanquidad", f"{leak_class} (UNE-EN 1507 tabla 1 / UNE-EN 12237 tabla 2)"],
            ["Clase UNE-EN 16798-3 (tabla 23, pág. 55)",
             f"{atc}; por defecto mínima {ATC_MIN} y recomendada {ATC_REC} (anexo B.4.5, pág. 66, informativo)"
             + (": AVISO, por debajo de la mínima" if atc in ("ATC 5", "ATC 6", "-") else "")]]
    if rect:
        pc, msg = pressure_class(leak_class, p_design)
        rows.append(["Presión de diseño rectangular (UNE-EN 1507)", f"{p_design:+.0f} Pa: {msg}"])
    if rnd:
        ok, msg = circular_ok(leak_class, p_design)
        hyp = " — oval asimilado a circular (HIPÓTESIS)" if any(s.section.shape == "oval" for s in rnd) else ""
        rows.append(["Presión de diseño circular (UNE-EN 12237)", msg + hyp])
    if res.fan_dp_required is not None and res.fan_dp_required > abs(p_design):
        rows.append(["Aviso UNE-EN 1507",
                     f"el ventilador necesita {res.fan_dp_required:.0f} Pa, más que la presión de diseño "
                     f"({abs(p_design):.0f} Pa): revisa la clase de presión"])
    area = sum(s.sheet_m2 for s in segs)
    if area:
        q = f_max(leak_class, p_design) * area * 3600
        pct = 100 * q / res.q_total if res.q_total else 0
        rows.append(["Fuga máx. admisible de la red",
                     f"{q:.1f} m3/h ({pct:.1f} % del caudal) en {area:.1f} m2 a {abs(p_design):.0f} Pa"])
        a_rect = sum(x.sheet_m2 for x in rect)
        a_rnd = sum(x.sheet_m2 for x in rnd)
        if a_rect:
            rows.append(["Ensayo de estanquidad rectangular (UNE-EN 1507, 5.2)",
                         f"sección aislada de normalmente 10 m2 como mínimo (hay {a_rect:.1f} m2); a "
                         f"±{abs(p_design):.0f} Pa o más, 5 min dentro de ±5 %"])
        if a_rnd:
            rows.append(["Ensayo de estanquidad circular (UNE-EN 12237, 7.1.1 y 7.2.1)",
                         f"al menos {0.10 * a_rnd:.1f} m2 (10 % de {a_rnd:.1f} m2) y, si es posible, 10 m2; "
                         f"a ±{abs(p_design):.0f} Pa o más, 5 min dentro de ±5 %"])
    return rows
