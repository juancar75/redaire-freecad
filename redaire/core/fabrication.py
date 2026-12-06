# SPDX-License-Identifier: GPL-3.0-or-later
"""Reglas de fabricación de conductos de chapa con fuente.

Fuentes (tablas métricas transcritas literalmente, revisadas sobre la imagen de la página):

- DCS 2005 = SMACNA *HVAC Duct Construction Standards Metal and Flexible*, 3ª ed. (2005):
  - Tabla 2-47M: espesor de rectangular sin refuerzo, presión + o -.
  - Tabla 3-5M:  espesor de circular sin refuerzo, presión positiva hasta 2500 Pa.
  - Tablas 3-10M a 3-13M: circular helicoidal en depresión (-500/-1000/-1500/-2500 Pa),
    columna "Unstiff." (sin rigidizadores).
  - Tabla 3-15M: oval plano, presión positiva hasta 2500 Pa.
  - Tabla 5-1M: soportes de rectangular (pares de flejes o varillas) por semiperímetro y separación.
  - Tabla 5-3M: carga admisible de los perfiles de trapecio por largo; Tabla 5-4M: carril (strut)
    equivalente.
- IG 2000 = SMACNA *HVAC Duct Systems Inspection Guide*, 2ª ed. (2000):
  - Tabla C-7 (codos de gajos), C-1 (sellado) y C-10 (cuelgues de circular).

Cuando la tabla no da valor (fuera de rango, casilla vacía o N/A) se devuelve None con el
motivo: nunca se inventa un espesor.
"""
from __future__ import annotations

import math
from typing import Optional, Tuple

DCS = "SMACNA DCS 2005"
IG = "SMACNA Inspection Guide 2000"

# ---------------------------------------------------------------- 2-47M (rectangular)
T2_47M_CLASSES = (125, 250, 500, 750, 1000, 1500, 2500)
_ = None  # casilla vacía: requiere refuerzo
T2_47M = [
    (200, (0.55, 0.55, 0.55, 0.70, 0.70, 0.70, 0.85)),
    (250, (0.55, 0.55, 0.55, 0.70, 0.85, 0.85, 1.00)),
    (300, (0.55, 0.55, 0.55, 0.70, 0.85, 1.00, 1.31)),
    (350, (0.55, 0.55, 0.70, 0.85, 1.00, 1.00, 1.31)),
    (400, (0.55, 0.55, 0.70, 0.85, 1.00, 1.31, 1.61)),
    (450, (0.55, 0.70, 0.85, 1.00, 1.31, 1.31, 1.61)),
    (500, (0.70, 0.70, 1.00, 1.31, 1.31, 1.61, _)),
    (550, (0.85, 0.85, 1.31, 1.31, 1.31, 1.61, _)),
    (600, (0.85, 0.85, 1.31, 1.31, 1.31, 1.61, _)),
    (650, (1.00, 1.00, 1.31, 1.31, 1.61, _, _)),
    (700, (1.31, 1.31, 1.31, 1.31, 1.61, _, _)),
    (750, (1.31, 1.31, 1.31, 1.31, 1.61, _, _)),
    (900, (1.61, 1.31, 1.61, 1.61, _, _, _)),
    (1000, (1.61, 1.61, _, _, _, _, _)),
    (1200, (1.61, 1.61, _, _, _, _, _)),
]

# ---------------------------------------------------------------- 3-5M (circular, +)
# Ø máx (mm) -> (costura longitudinal, helicoidal). Válida hasta +2500 Pa.
T3_5M = [
    (100, 0.48, 0.48), (150, 0.48, 0.48), (200, 0.48, 0.48), (250, 0.48, 0.48),
    (300, 0.48, 0.48), (350, 0.48, 0.48), (400, 0.55, 0.55), (450, 0.55, 0.55),
    (500, 0.70, 0.55), (550, 0.70, 0.55), (600, 0.70, 0.55), (750, 0.85, 0.70),
    (900, 0.85, 0.70), (1000, 0.85, 0.70), (1200, 1.00, 0.85), (1300, 1.00, 0.85),
    (1500, 1.00, 0.85), (1650, 1.31, 0.85), (1800, 1.31, 1.00), (1950, 1.31, 1.00),
    (2100, 1.31, 1.00), (2250, 1.31, 1.00), (2400, 1.31, 1.00),
]

# ---------------------------------------------------------------- 3-10M..3-13M (circular, -)
# Helicoidal en depresión, columna sin rigidizadores. None = N/A (requiere rigidizadores).
NEG_DIAMS = (100, 150, 200, 250, 300, 350, 400, 450, 500, 550, 600, 750, 900, 1000, 1200, 1300)
T_NEG = {  # clase Pa: (tabla, espesores por NEG_DIAMS)
    500: ("3-10M", (0.48, 0.48, 0.48, 0.48, 0.48, 0.48, 0.55, 0.70, 0.70, 0.85, 0.85, 1.00, 1.31, 1.31, 1.61, 1.61)),
    1000: ("3-11M", (0.48, 0.48, 0.48, 0.48, 0.55, 0.70, 0.70, 0.85, 0.85, 1.00, 1.00, 1.31, 1.61, 1.61, _, _)),
    1500: ("3-12M", (0.48, 0.48, 0.48, 0.55, 0.70, 0.70, 0.85, 0.85, 1.00, 1.00, 1.31, 1.31, 1.61, _, _, _)),
    2500: ("3-13M", (0.48, 0.48, 0.55, 0.55, 0.70, 0.85, 0.85, 1.00, 1.31, 1.31, 1.31, 1.61, _, _, _, _)),
}

# ---------------------------------------------------------------- 3-15M (oval, +)
# Eje mayor máx (mm) -> (costura longitudinal, helicoidal, piezas especiales)
T3_15M = [
    (600, 1.00, 0.70, 1.00), (750, 1.00, 0.85, 1.00), (900, 1.00, 0.85, 1.00),
    (1000, 1.31, 0.85, 1.31), (1200, 1.31, 0.85, 1.31), (1300, 1.31, 1.00, 1.31),
    (1500, 1.31, 1.00, 1.31), (1650, 1.61, 1.00, 1.61), (math.inf, 1.61, 1.31, 1.61),
]

# ---------------------------------------------------------------- C-7
# (v máx m/s, R/D, gajos 90°, 60°, 45°)
C7 = [(5.08, 0.6, 3, 2, 2), (7.62, 1.0, 4, 3, 2), (math.inf, 1.5, 5, 4, 3)]

# ---------------------------------------------------------------- C-10
# (Ø máx mm, separación máx m, varilla mm)
C10 = [(250, 3.7, 6.4), (460, 3.7, 6.4), (610, 3.7, 6.4), (900, 3.7, 9.5),
       (1270, 3.7, "2x9.5"), (1520, 3.7, "2x9.5"), (2130, 3.7, "2x9.5")]


def _class_column(classes, pressure: float) -> Optional[int]:
    """Índice de la primera clase de presión >= |pressure| en `classes`; None si la supera."""
    for i, c in enumerate(classes):
        if abs(pressure) <= c:
            return i
    return None


def round_thickness(d_mm: float, pressure: float, spiral: bool = True) -> Tuple[Optional[float], str]:
    """Espesor nominal (mm) de conducto circular y su fuente.

    Positiva: Tabla 3-5M (costura longitudinal o helicoidal). Depresión: Tablas 3-10M a
    3-13M (solo helicoidal, sin rigidizadores). Devuelve (None, motivo) si la tabla no da valor.
    """
    if pressure >= 0:
        if pressure > 2500:
            return None, f"VERIFICAR: +{pressure:.0f} Pa fuera de Tabla 3-5M"
        for dmax, longit, spir in T3_5M:
            if d_mm <= dmax:
                return (spir if spiral else longit), f"{DCS} Tabla 3-5M"
        return None, "VERIFICAR: Ø fuera de Tabla 3-5M"
    if not spiral:
        return None, "VERIFICAR: en depresión solo hay tabla de helicoidal (3-10M a 3-13M)"
    col = _class_column(sorted(T_NEG), pressure)
    if col is None:
        return None, f"VERIFICAR: {pressure:.0f} Pa fuera de Tablas 3-10M a 3-13M"
    cls = sorted(T_NEG)[col]
    table, vals = T_NEG[cls]
    for dmax, t in zip(NEG_DIAMS, vals):
        if d_mm <= dmax:
            if t is None:
                return None, f"REQUIERE RIGIDIZADORES (Tabla {table}, -{cls} Pa)"
            return t, f"{DCS} Tabla {table} (-{cls} Pa, sin rigidizadores)"
    return None, f"REQUIERE RIGIDIZADORES (Tabla {table}, -{cls} Pa)"


SMACNA_CLASSES = (125, 250, 500, 750, 1000, 1500, 2500)     # Pa, clases de presión de construcción SMACNA


def class_for(p_max: float) -> int:
    """Clase de presión SMACNA (Pa) para una presión de diseño de funcionamiento ``p_max``: la menor que la cubre."""
    for c in SMACNA_CLASSES:
        if abs(p_max) <= c + 1e-6:
            return c
    return SMACNA_CLASSES[-1]


def rect_thickness(major_mm: float, pressure: float) -> Tuple[Optional[float], str]:
    """Espesor nominal (mm) de rectangular sin refuerzo por lado mayor y clase (Tabla 2-47M).

    Casilla vacía de la tabla = requiere refuerzo: devuelve (None, motivo).
    """
    col = _class_column(T2_47M_CLASSES, pressure)
    if col is None:
        return None, f"VERIFICAR: presión {abs(pressure):.0f} Pa fuera de Tabla 2-47M"
    cls = T2_47M_CLASSES[col]
    for dmax, vals in T2_47M:
        if major_mm <= dmax:
            t = vals[col]
            if t is None:
                return None, f"REQUIERE REFUERZO (Tabla 2-47M, {cls} Pa): ver Tablas 2-1M a 2-7M"
            return t, f"{DCS} Tabla 2-47M ({cls} Pa, sin refuerzo)"
    return None, "REQUIERE REFUERZO: lado mayor > 1200 mm (Tabla 2-47M)"


def oval_thickness(major_mm: float, pressure: float, spiral: bool = True) -> Tuple[Optional[float], str]:
    """Espesor nominal (mm) de oval plano por eje mayor (Tabla 3-15M, solo presión positiva)."""
    if pressure < 0:
        return None, "VERIFICAR: Tabla 3-15M (oval) solo cubre presión positiva"
    if pressure > 2500:
        return None, f"VERIFICAR: +{pressure:.0f} Pa fuera de Tabla 3-15M"
    for dmax, longit, spir, _fit in T3_15M:
        if major_mm <= dmax:
            return (spir if spiral else longit), f"{DCS} Tabla 3-15M"


def oval_fitting_thickness(major_mm: float) -> float:
    """Espesor de piezas (accesorios) de oval plano por eje mayor (Tabla 3-15M, columna accesorios)."""
    for dmax, _l, _s, fit in T3_15M:
        if major_mm <= dmax:
            return fit


def commercial(t: Optional[float], series) -> Optional[float]:
    """Espesor comercial inmediatamente superior o igual al nominal SMACNA."""
    if t is None:
        return None
    for c in series:
        if c + 1e-9 >= t:
            return c
    return None


def mitered_elbow(v: float, angle: float) -> Tuple[float, int, str]:
    """R/D y nº de gajos de un codo circular (Tabla C-7). Ángulo redondeado al de tabla."""
    for vmax, rd, g90, g60, g45 in C7:
        if v <= vmax:
            g = g90 if angle > 60 else g60 if angle > 45 else g45
            return rd, g, f"{IG} Tabla C-7"
    raise AssertionError


def seal_class(pressure: float) -> str:
    """Clase de sellado SMACNA (Inspection Guide Tabla C-1) según la presión de diseño."""
    p = abs(pressure)
    if p >= 1000:
        return "A"
    if p >= 750:
        return "B"
    if p >= 500:
        return "C"
    return "C (solo si VAV aguas arriba de cajas); si no, sin requisito SMACNA"


def round_hangers(d_mm: float, length_m: float, spacing: Optional[float] = None):
    """Nº de cuelgues, separación y varilla (Tabla C-10). `spacing` permite un criterio propio más estricto."""
    for dmax, smax, rod in C10:
        if d_mm <= dmax:
            s = min(spacing or smax, smax)
            return max(1, math.ceil(length_m / s)), s, rod
    return None, None, None


# ---------------------------------------------------------------- 5-1M (soportes de rectangular)
# Pares de soportes (uno a cada lado o los dos extremos de un trapecio) por semiperímetro P/2 (mm).
# Columnas: separación 3,0 / 2,2 / 1,5 / 1,2 m. Cada casilla: (fleje mm, varilla o alambre Ø mm).
# None = «Not Given». Por encima de P/2 = 4880: «Special Analysis Required».
T5_1M_SPACINGS = (3.0, 2.2, 1.5, 1.2)
T5_1M = [
    (760, (("25.4x0.85", 3.4), ("25.4x0.85", 3.4), ("25.4x0.85", 2.7), ("25.4x0.85", 2.7))),
    (1830, (("25.4x1.31", 9.5), ("25.4x1.00", 6.4), ("25.4x0.85", 6.4), ("25.4x0.85", 6.4))),
    (2440, (("25.4x1.61", 9.5), ("25.4x1.31", 9.5), ("25.4x1.00", 9.5), ("25.4x0.85", 6.4))),
    (3050, (("38.1x1.61", 12.7), ("25.4x1.61", 9.5), ("25.4x1.31", 9.5), ("25.4x1.00", 6.4))),
    (4270, (("38.1x1.61", 12.7), ("38.1x1.61", 12.7), ("25.4x1.61", 9.5), ("25.4x1.31", 9.5))),
    (4880, ((None, 12.7), ("38.1x1.61", 12.7), ("25.4x1.61", 9.5), ("25.4x1.61", 9.5))),
]
# Carga máxima de un solo soporte (kg): fleje y varilla/alambre (Ø mm). El libro pone 15,9 – 9,7 kg
# (errata evidente entre 567 y 1360): no se usa.
T5_1M_STRAP_KG = {"25.4x0.85": 118, "25.4x1.00": 145, "25.4x1.31": 191, "25.4x1.61": 318, "38.1x1.61": 500}
T5_1M_ROD_KG = {2.7: 36, 3.4: 54, 4.1: 73, 6.4: 122, 9.5: 308, 12.7: 567, 19.1: 1360}
T5_1M_INSUL_KG_M2 = 4.89          # nota b: la tabla ya cuenta 4,89 kg/m² de aislamiento

# ---------------------------------------------------------------- 5-3M (trapecios)
# Carga admisible (kg) del perfil del trapecio por largo (mm). Angulares A-M y perfiles U N-P.
T5_3M_SHAPES = {"A": "L 25x25x1,61", "B": "L 25x3,2", "C": "L 38,1x1,61", "D": "L 38,1x3,2",
                "E": "L 38,1x4,8", "F": "L 38,1x6,4", "G": "L 51x3,2", "H": "L 51x3,8", "I": "L 51x6,4",
                "J": "L 63,5x4,8", "K": "L 63,5x6,4", "L": "L 76x6,4", "M": "L 102x6,4",
                "N": "U 76x1,9", "O": "U 76x2,7", "P": "U 102x2,5"}
T5_3M_KG_M = {"A": 0.65, "B": 1.20, "C": 0.98, "D": 1.83, "E": 2.66, "F": 3.48, "G": 2.46, "H": 3.63,
              "I": 4.75, "J": 4.57, "K": 6.10, "L": 7.29, "M": 9.82, "N": 6.10, "O": 8.93, "P": 8.04}
_n = None
T5_3M = [  # largo: A..P
    (450, (36, 68, 81, 159, 231, 295, 295, 426, 558, 680, 889, _n, _n, _n, _n, _n)),
    (600, (34, 68, 81, 159, 231, 295, 295, 426, 558, 680, 889, _n, _n, _n, _n, _n)),
    (760, (32, 68, 81, 159, 231, 295, 295, 426, 558, 680, 889, _n, _n, _n, _n, _n)),
    (900, (27, 59, 72, 154, 227, 281, 281, 417, 549, 671, 880, _n, _n, _n, _n, _n)),
    (1060, (18, 50, 63, 145, 218, 277, 277, 408, 540, 667, 875, _n, _n, _n, _n, _n)),
    (1220, (_n, 36, 50, 132, 204, 263, 263, 395, 526, 653, 862, _n, _n, _n, _n, _n)),
    (1370, (_n, _n, _n, 113, 181, 245, 245, 381, 508, 635, 844, _n, _n, _n, _n, _n)),
    (1520, (_n, _n, _n, 86, 159, 222, 222, 354, 480, 608, 816, _n, _n, _n, _n, _n)),
    (1670, (_n, _n, _n, 45, 86, 181, 181, 318, 444, 571, 780, _n, _n, _n, _n, _n)),
    (1830, (_n, _n, _n, _n, _n, 145, 145, 281, 408, 535, 744, _n, _n, _n, _n, _n)),
    (2010, (_n, _n, _n, _n, _n, 95, 95, 227, 358, 485, 694, _n, _n, _n, _n, _n)),
    (2130, (_n, _n, _n, _n, _n, _n, _n, 454, 299, 426, 635, 1048, 2123, 2109, 2713, 4119)),
    (2440, (_n, _n, _n, _n, _n, _n, _n, _n, 145, 272, 480, 894, 1969, 1755, 2245, 3964)),
    (2740, (_n, _n, _n, _n, _n, _n, _n, _n, _n, _n, _n, 1139, 3284, 2613, 3529, 7010)),
    (3050, (_n, _n, _n, _n, _n, _n, _n, _n, _n, _n, _n, 553, 2699, 1869, 2690, 5987)),
    (3350, (_n, _n, _n, _n, _n, _n, _n, _n, _n, _n, _n, _n, 1973, 1152, 1778, 4908)),
    (3660, (_n, _n, _n, _n, _n, _n, _n, _n, _n, _n, _n, _n, 1098, _n, 907, 3778)),
]
# Tabla 5-4M: carril (strut) 41,3 mm de ancho y 2,45 mm, equivalente a los perfiles de 5-3M
T5_4M_STRUT = {"A": 25.4, "B": 25.4, "C": 25.4, "D": 34.9, "E": 34.9, "F": 41.3, "G": 41.3,
               "H": 61.9, "I": 61.9, "J": 82.6, "K": 82.6}
TRAPEZE_ROD_OFFSET_MM = 152.0     # 5-3M nota b: varilla a 152 mm como máximo del lateral (≤ 2440)


def rect_hangers(w_mm: float, h_mm: float, length_m: float, thickness_mm: Optional[float],
                 spacing: Optional[float] = None, density: float = 7850.0, extra_kg: float = 0.0,
                 insul_kg_m: Optional[float] = None) -> dict:
    """Soportes de un tramo rectangular según SMACNA DCS 2005 (5-1M, 5-3M y 5-4M).

    ``spacing`` (m): criterio de la obra; si es mayor que 3,0 m se limita a 3,0 (máximo de la
    tabla). La columna de 5-1M es la de separación igual o mayor (lado seguro). Trapecio de largo
    W + 2·152 mm (nota b de 5-3M) con la carga de un vano: chapa + 4,89 kg/m² de aislamiento
    (la misma hipótesis que 5-1M) + ``extra_kg`` (mantenimiento, componentes: UNE-EN 12236 6).
    El perfil elegido es el más ligero que aguanta la carga **y** cumple la flecha ≤ 0,4 % de
    UNE-EN 12236 7.2; se comprueban también varillas (×1,5) y anclajes (×3).
    Devuelve n (pares), separación, fleje, varilla, carga, perfil y comprobaciones.
    """
    s = min(spacing or 3.0, 3.0)
    col = max(i for i, sp in enumerate(T5_1M_SPACINGS) if sp >= s - 1e-9)
    half = (w_mm + h_mm)
    out = {"n": max(1, math.ceil(length_m / s - 1e-9)), "spacing": s, "src": f"{DCS} Tabla 5-1M",
           "strap": None, "rod": None, "load_kg": None, "trapeze": None, "strut": None, "note": ""}
    if max(w_mm, h_mm) > 1520 and half > 1.25 * max(w_mm, h_mm):
        out["note"] = "lado > 1520 mm: la tabla limita P/2 a 1,25·w"
    row = next((v for pmax, v in T5_1M if half <= pmax), None)
    if row is None:
        out["note"] = "P/2 > 4880 mm: análisis especial (SMACNA 5-1M)"
        return out
    out["strap"], out["rod"] = row[col]
    if thickness_mm is None:
        out["note"] = (out["note"] + "; " if out["note"] else "") + "sin espesor: carga del trapecio PENDIENTE"
        return out
    per = 2 * (w_mm + h_mm) / 1000
    insul = per * T5_1M_INSUL_KG_M2 if insul_kg_m is None else insul_kg_m   # kg/m del aislamiento real
    load = s * (per * thickness_mm / 1000 * density + insul)
    out["load_kg"] = round(load, 1)
    lt = w_mm + 2 * TRAPEZE_ROD_OFFSET_MM
    trow = next((v for lmax, v in T5_3M if lt <= lmax), None)
    if trow is None:
        out["note"] = (out["note"] + "; " if out["note"] else "") + "trapecio de más de 3660 mm: análisis especial"
        return out
    total = load + extra_kg
    ok = []
    for k, cap in zip("ABCDEFGHIJKLMNOP", trow):
        if cap is None or cap < total:
            continue
        chk = en12236_checks(load, 2, out["rod"], out["strap"], k, lt, w_mm, extra_kg)
        if "flecha del trapecio" in " ".join(chk["notes"]):
            continue                                   # no cumple el 0,4 % de UNE-EN 12236
        ok.append((T5_3M_KG_M[k], k))
    if ok:
        k = min(ok)[1]
        out["trapeze_key"] = k
        out["trapeze"] = f"{k}: {T5_3M_SHAPES[k]} ({DCS} Tabla 5-3M, largo {lt:.0f} mm)"
        if k in T5_4M_STRUT:
            out["strut"] = f"carril 41,3 × {T5_4M_STRUT[k]:g} × 2,45 mm (Tabla 5-4M)".replace(".", ",")
    else:
        out["note"] = (out["note"] + "; " if out["note"] else "") + "ningún perfil de 5-3M cumple: análisis especial"
    out["en12236"] = en12236_checks(load, 2, out["rod"], out["strap"], out.get("trapeze_key"), lt, w_mm, extra_kg)
    return out


# ---------------------------------------------------------------- UNE-EN 12236:2003 (comprobaciones)
# La norma no da tablas de separación ni de tamaños (cap. 6 y 9: no es práctico un método único);
# fija lo que hay que considerar y los coeficientes de seguridad:
#   7.1 anclaje a la estructura: coeficiente ≥ 3 sobre la carga calculada;
#   7.2 componentes verticales (varillas, flejes): coeficiente ≥ 1,5;
#       horizontales (trapecio): flecha entre las varillas ≤ 0,4 % de su distancia;
#   6 e) carga de una persona para limpieza y mantenimiento si puede acceder (sin valor en la norma).
EN12236 = "UNE-EN 12236:2003"
EN12236_ANCHOR_FS = 3.0
EN12236_VERTICAL_FS = 1.5
EN12236_DEFLECTION = 0.004
STEEL_E_MPA = 200000.0            # módulo de elasticidad del acero (valor de referencia)


def en12236_checks(load_kg: float, n_points: int, rod_mm=None, strap=None, trapeze_key=None,
                   bar_mm: float = 0.0, duct_w_mm: float = 0.0, extra_kg: float = 0.0) -> dict:
    """Comprobaciones UNE-EN 12236 de un soporte con la carga de su vano.

    ``load_kg``: carga del vano (conducto + aislamiento); ``extra_kg``: carga de mantenimiento u
    otras (6 e/f), que el usuario pone en la configuración. ``n_points``: varillas que la reparten.
    Devuelve carga de cálculo por anclaje (×3), comprobación de la varilla/fleje (×1,5 frente a la
    carga admisible de SMACNA 5-1M) y flecha del trapecio frente al 0,4 %.
    """
    total = load_kg + extra_kg
    per = total / max(n_points, 1)
    out = {"src": EN12236, "load_kg": round(total, 1), "per_point_kg": round(per, 1),
           "anchor_kg": round(per * EN12236_ANCHOR_FS, 1), "ok": True, "notes": []}
    cap = None
    if isinstance(rod_mm, (int, float)) and rod_mm in T5_1M_ROD_KG:
        cap = T5_1M_ROD_KG[rod_mm]
    elif strap in T5_1M_STRAP_KG:
        cap = T5_1M_STRAP_KG[strap]
    if cap is not None:
        need = per * EN12236_VERTICAL_FS
        out["vertical"] = f"{need:.0f} kg (×1,5) ≤ {cap} kg admisibles SMACNA 5-1M"
        if need > cap:
            out["ok"] = False
            out["notes"].append(f"varilla/fleje insuficiente con ×1,5: {need:.0f} > {cap} kg")
    if trapeze_key and bar_mm and duct_w_mm:
        # dos cargas puntuales (las paredes del conducto) a «a» de cada varilla, viga biapoyada
        ix_mm4 = T5_3M_IX_CM4[trapeze_key] * 1e4
        P = total / 2 * 9.81                      # N por pared
        a = (bar_mm - duct_w_mm) / 2
        L = bar_mm
        d = P * a * (3 * L * L - 4 * a * a) / (24 * STEEL_E_MPA * ix_mm4)
        lim = EN12236_DEFLECTION * L
        out["deflection"] = f"flecha {d:.1f} mm ≤ {lim:.1f} mm (0,4 % de {L:.0f} mm)"
        if d > lim:
            out["ok"] = False
            out["notes"].append(f"flecha del trapecio {d:.1f} mm > 0,4 % ({lim:.1f} mm): perfil mayor")
    return out


# Momento de inercia Ix de los perfiles de 5-3M (fila «Ix», en cm⁴)
T5_3M_IX_CM4 = {"A": 0.494, "B": 0.906, "C": 1.69, "D": 3.21, "E": 4.53, "F": 3.72, "G": 7.82, "H": 11.2,
                "I": 14.3, "J": 22.5, "K": 28.9, "L": 51.0, "M": 125, "N": 68.3, "O": 85.2, "P": 158}


def hanger_text(sec_label: str, info: Optional[dict], rod=None) -> str:
    """Descripción corta del soporte para listados, BC3 y despiece."""
    num = lambda x: f"{x:g}".replace(".", ",") if isinstance(x, (int, float)) else str(x)
    if info and info.get("climaver"):
        from .climaver import support_text
        return support_text(sec_label, info)
    if info and "trapeze" in info:                      # rectangular: par de varillas + trapecio
        tr = info.get("trapeze") or "perfil PENDIENTE"
        return (f"Soporte de trapecio para {sec_label}: 2 varillas Ø{num(info.get('rod'))} mm "
                f"(o fleje {str(info.get('strap') or '—').replace('.', ',')}), {tr.split(' (')[0]}"
                + (f" o {info['strut']}" if info.get("strut") else ""))
    return f"Cuelgue para {sec_label}: varilla Ø{num(rod if rod is not None else (info or {}).get('rod'))} mm"
