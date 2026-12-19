# SPDX-License-Identifier: GPL-3.0-or-later
"""Coeficientes de pérdida de piezas especiales: SMACNA *HVAC Systems Duct Design*.

Fuente principal: 3ª ed. (1990), capítulo 14, tablas revisadas sobre la imagen de cada página:
  14-10A  codo circular de radio (factor de ángulo, nota 1)
  14-10B  codo circular de 3 a 5 gajos, 90°
  14-10D  codo rectangular a inglete (+ nota 2, corrección por Reynolds): el codo de tacón
  14-10F  codo rectangular de radio sin álabes (+ nota 3, corrección por Reynolds)
  14-12A  contracción circular y rectangular
  14-14A  te o injerto circular 30°-90° (ramal) y coeficiente de paso recto (Vs/Vc)
  14-14Q  te rectangular (tronco y ramal rectangulares)
Redes de retorno, extracción y admisión (el aire va de los terminales al ventilador):
  14-11A/B  transición divergente circular cónica / rectangular piramidal (la «reducción» de la
            red vista desde el ventilador es una ampliación en el sentido del aire)
  14-13A  unión convergente circular a 45° (ramal y paso recto)
  14-13B  te convergente circular a 90° (ramal y paso recto)
  14-13C  te convergente, ramal circular a tronco rectangular (paso recto: 14-13B)
  14-13D  te convergente rectangular, tronco y ramal (paso recto: 14-13B)

Velocidad de referencia (cabecera de cada tabla de la edición 1990):
  - codos y derivaciones divergentes: presión dinámica del tramo de ENTRADA (aguas arriba);
  - contracciones (14-12) y uniones convergentes (14-13): la del tramo de SALIDA (aguas abajo);
  - transiciones divergentes (14-11): la del tramo de ENTRADA (aguas arriba).
En retorno el «aguas abajo» del aire es el tramo del lado del ventilador (``seg_in`` del solver).
RedAire refiere siempre K a la velocidad real de salida: K = C · (v_ref / v_salida)².

Nota: el borrador de la 4ª ed. (2006) que circula en PDF dice "aguas abajo" en las derivaciones
y tiene intercambiadas las rejillas de 30° y 90° de la 14-14A; se usa la 1990 publicada.

Si la combinación cae en una casilla sin dato ("—") la pieza queda PENDIENTE (None).
Si se limita al borde de la tabla se indica "FUERA DE RANGO" y el cálculo sale NO VALIDADO.
"""
from __future__ import annotations

import bisect
from typing import List, Optional, Sequence, Tuple

SRC = "SMACNA Duct Design 1990"
_ = None

# ------------------------------------------------------------------ 14-10A / B / F
ANGLE_THETA = [0, 20, 30, 45, 60, 75, 90, 110, 130, 150, 180]
ANGLE_K = [0, 0.31, 0.45, 0.60, 0.78, 0.90, 1.00, 1.13, 1.20, 1.28, 1.40]

SMOOTH_RD = [0.5, 0.75, 1.0, 1.5, 2.0, 2.5]
SMOOTH_C = [0.71, 0.33, 0.22, 0.15, 0.13, 0.12]

GORE_RD = [0.5, 0.75, 1.0, 1.5, 2.0]
GORE_C = {5: [_, 0.46, 0.33, 0.24, 0.19],
          4: [_, 0.50, 0.37, 0.27, 0.24],
          3: [0.98, 0.54, 0.42, 0.34, 0.33]}

RECT_HW = [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0]
RECT_RW = [0.5, 0.75, 1.0, 1.5, 2.0]
RECT_C = [
    [1.5, 1.4, 1.3, 1.2, 1.1, 1.0, 1.0, 1.1, 1.1, 1.2, 1.2],
    [0.57, 0.52, 0.48, 0.44, 0.40, 0.39, 0.39, 0.40, 0.42, 0.43, 0.44],
    [0.27, 0.25, 0.23, 0.21, 0.19, 0.18, 0.18, 0.19, 0.20, 0.27, 0.21],  # 0.27 (H/W=6) tal cual en SMACNA
    [0.22, 0.20, 0.19, 0.17, 0.15, 0.14, 0.14, 0.15, 0.16, 0.17, 0.17],
    [0.20, 0.18, 0.16, 0.15, 0.14, 0.13, 0.13, 0.14, 0.14, 0.15, 0.15],
]
# 14-10D (p. 14.20), codo rectangular a inglete: C por ángulo (filas) y H/W (columnas, RECT_HW)
MITER_THETA = [20, 30, 45, 60, 75, 90]
MITER_C = [
    [0.08, 0.08, 0.08, 0.07, 0.07, 0.07, 0.06, 0.06, 0.05, 0.05, 0.05],
    [0.18, 0.17, 0.17, 0.16, 0.15, 0.15, 0.13, 0.13, 0.12, 0.12, 0.11],
    [0.38, 0.37, 0.36, 0.34, 0.33, 0.31, 0.28, 0.27, 0.26, 0.25, 0.24],
    [0.60, 0.59, 0.57, 0.55, 0.52, 0.49, 0.46, 0.43, 0.41, 0.39, 0.38],
    [0.89, 0.87, 0.84, 0.81, 0.77, 0.73, 0.67, 0.63, 0.61, 0.58, 0.57],
    [1.3, 1.3, 1.2, 1.2, 1.1, 1.1, 0.98, 0.92, 0.89, 0.85, 0.83],
]
# nota 2 (p. 14.19): corrección por Reynolds de los codos a inglete, Re·1e-4 = 1 ... ≥ 14
MITER_RE_X = [1, 2, 3, 4, 6, 8, 10, 14]
MITER_RE_K = [1.40, 1.26, 1.19, 1.14, 1.09, 1.06, 1.04, 1.0]
RE_X = [1, 2, 3, 4, 6, 8, 10, 14, 20]            # Re·1e-4
RE_K_05 = [1.40, 1.26, 1.19, 1.14, 1.09, 1.06, 1.04, 1.0, 1.0]
RE_K_075 = [2.0, 1.77, 1.64, 1.56, 1.46, 1.38, 1.30, 1.15, 1.0]

# ------------------------------------------------------------------ 14-12A
CONTR_THETA = [10, 15, 40, 50, 60, 90, 120, 150, 180]   # columnas 15°-40° y 50°-60° como mesetas
CONTR_A1A = [2, 4, 6, 10]
CONTR_C = [
    [0.05, 0.05, 0.05, 0.06, 0.06, 0.12, 0.18, 0.24, 0.26],
    [0.05, 0.04, 0.04, 0.07, 0.07, 0.17, 0.27, 0.35, 0.41],
    [0.05, 0.04, 0.04, 0.07, 0.07, 0.18, 0.28, 0.36, 0.42],
    [0.05, 0.05, 0.05, 0.08, 0.08, 0.19, 0.29, 0.37, 0.43],
]

# ------------------------------------------------------------------ 14-14A
MAIN_VS_VC = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0]
MAIN_C = [0.35, 0.28, 0.22, 0.17, 0.13, 0.09, 0.06, 0.02, 0.0]
WYE_QB_QC = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
WYE_AB_AC = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]          # ascendente (la tabla va de 0.8 a 0.1)
WYE = {  # filas en orden Ab/Ac ascendente 0.1 ... 0.8
    30: [[0.28, 1.5, _, _, _, _, _, _, _],
         [0.40, 0.26, 0.58, 1.3, 2.5, _, _, _, _],
         [0.55, 0.28, 0.24, 0.38, 0.76, 1.3, 2.0, _, _],
         [0.59, 0.33, 0.21, 0.20, 0.27, 0.40, 0.62, 0.92, 1.3],
         [0.65, 0.41, 0.26, 0.19, 0.18, 0.22, 0.32, 0.47, 0.67],
         [0.69, 0.46, 0.31, 0.21, 0.17, 0.16, 0.20, 0.28, 0.39],
         [0.72, 0.51, 0.36, 0.25, 0.18, 0.15, 0.16, 0.20, 0.26],
         [0.75, 0.55, 0.40, 0.28, 0.21, 0.16, 0.15, 0.16, 0.19]],
    45: [[0.60, 2.1, _, _, _, _, _, _, _],
         [0.56, 0.56, 1.0, 1.8, _, _, _, _, _],
         [0.66, 0.48, 0.52, 0.73, 1.2, 1.8, 2.7, _, _],
         [0.66, 0.47, 0.40, 0.43, 0.54, 0.69, 0.95, 1.3, 1.7],
         [0.71, 0.52, 0.41, 0.38, 0.40, 0.45, 0.59, 0.78, 1.0],
         [0.74, 0.56, 0.44, 0.37, 0.35, 0.36, 0.43, 0.54, 0.68],
         [0.77, 0.59, 0.47, 0.38, 0.34, 0.32, 0.35, 0.41, 0.50],
         [0.78, 0.62, 0.49, 0.40, 0.34, 0.31, 0.32, 0.35, 0.40]],
    60: [[1.0, 2.9, _, _, _, _, _, _, _],
         [0.77, 0.96, 1.6, 2.5, _, _, _, _, _],
         [0.80, 0.75, 0.89, 1.2, 1.8, 2.6, 3.5, _, _],
         [0.76, 0.65, 0.65, 0.74, 0.89, 1.1, 1.4, 1.8, 2.3],
         [0.79, 0.66, 0.61, 0.62, 0.68, 0.76, 0.94, 1.2, 1.5],
         [0.81, 0.68, 0.60, 0.58, 0.58, 0.61, 0.72, 0.87, 1.1],
         [0.82, 0.69, 0.61, 0.56, 0.54, 0.54, 0.60, 0.70, 0.82],
         [0.83, 0.71, 0.62, 0.56, 0.52, 0.50, 0.53, 0.60, 0.68]],
    90: [[2.1, _, _, _, _, _, _, _, _],
         [1.3, 1.9, 2.9, _, _, _, _, _, _],
         [1.1, 1.4, 1.8, 2.3, _, _, _, _, _],
         [0.99, 1.1, 1.3, 1.5, 1.7, 2.0, 2.4, _, _],
         [0.97, 1.0, 1.1, 1.2, 1.4, 1.5, 1.8, 2.1, 2.5],
         [0.96, 0.97, 1.0, 1.1, 1.1, 1.2, 1.4, 1.7, 2.0],
         [0.95, 0.94, 0.95, 0.98, 1.0, 1.1, 1.2, 1.4, 1.6],
         [0.95, 0.92, 0.92, 0.93, 0.94, 0.95, 1.1, 1.2, 1.4]],
}

# ------------------------------------------------------------------ 14-14Q
RTEE_VB_VC = [0.2, 0.4, 0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 1.8]
RTEE_QB_QC = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
RTEE_C = [
    [1.03, _, _, _, _, _, _, _, _],
    [1.04, 1.01, _, _, _, _, _, _, _],
    [1.11, 1.03, 1.05, _, _, _, _, _, _],
    [1.16, 1.21, 1.17, 1.12, _, _, _, _, _],
    [1.38, 1.40, 1.30, 1.36, 1.27, _, _, _, _],
    [1.52, 1.61, 1.68, 1.91, 1.47, 1.66, _, _, _],
    [1.79, 2.01, 1.90, 2.31, 2.28, 2.20, 1.95, _, _],
    [2.07, 2.28, 2.13, 2.71, 2.99, 2.81, 2.09, 2.20, _],
    [2.32, 2.54, 2.64, 3.09, 3.72, 3.48, 2.21, 2.29, 2.57],
]


# ------------------------------------------------------------------ 14-13 (convergentes)
# A. Unión convergente circular a 45° (wye). Ramal: C(Vb/Vc, Ab/Ac); paso recto: C(Vs/Vc, Ab/Ac).
CWYE_AB_AC = [0.1, 0.2, 0.3, 0.4, 0.6, 0.8, 1.0]
CWYE_VB_VC = [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.5, 2.0, 2.5, 3.0]
CWYE_BRANCH = [
    [-0.56, -0.44, -0.35, -0.28, -0.15, -0.04, 0.05],
    [-0.48, -0.37, -0.28, -0.21, -0.09, 0.02, 0.11],
    [-0.38, -0.27, -0.19, -0.12, 0.0, 0.10, 0.18],
    [-0.26, -0.16, -0.08, -0.01, 0.10, 0.20, 0.28],
    [-0.21, -0.02, 0.05, 0.12, 0.23, 0.32, 0.40],
    [0.04, 0.13, 0.21, 0.27, 0.37, 0.46, 0.53],
    [0.22, 0.31, 0.38, 0.44, 0.53, 0.62, 0.69],
    [1.4, 1.5, 1.5, 1.6, 1.7, 1.7, 1.8],
    [3.1, 3.2, 3.2, 3.2, 3.3, 3.3, 3.3],
    [5.3, 5.3, 5.3, 5.4, 5.4, 5.4, 5.4],
    [8.0, 8.0, 8.0, 8.0, 8.0, 8.0, 8.0],
]
CWYE_VS_VC = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
CWYE_MAIN = [
    [-8.6, -4.1, -2.5, -1.7, -0.97, -0.58, -0.34],
    [-6.7, -3.1, -1.9, -1.3, -0.67, -0.36, -0.18],
    [-5.0, -2.2, -1.3, -0.88, -0.42, -0.19, -0.05],
    [-3.5, -1.5, -0.88, -0.55, -0.21, -0.05, 0.05],
    [-2.3, -0.95, -0.51, -0.28, -0.06, 0.06, 0.13],
    [-1.3, -0.50, -0.22, -0.09, 0.05, 0.12, 0.17],
    [-0.63, -0.18, -0.03, 0.04, 0.12, 0.16, 0.18],
    [-0.18, 0.01, 0.07, 0.10, 0.13, 0.15, 0.17],
    [0.03, 0.07, 0.08, 0.09, 0.10, 0.11, 0.13],
    [-0.01, 0.0, 0.0, 0.10, 0.02, 0.04, 0.05],   # 0,10 en Ab/Ac 0,4: tal cual en SMACNA
]
# B. Te convergente circular a 90°. Ramal: C(Qb/Qc, Ab/Ac); paso recto (As = Ac): C(Qb/Qc).
CTEE_QB_QC = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
CTEE_AB_AC = [0.1, 0.2, 0.3, 0.4, 0.6, 0.8, 1.0]
CTEE_BRANCH = [
    [0.40, -0.37, -0.51, -0.46, -0.50, -0.51, -0.52],
    [3.8, 0.72, 0.17, -0.02, -0.14, -0.18, -0.24],
    [9.2, 2.3, 1.0, 0.44, 0.21, 0.11, -0.08],
    [16, 4.3, 2.1, 0.94, 0.54, 0.40, 0.32],
    [26, 6.8, 3.2, 1.1, 0.66, 0.49, 0.42],
    [37, 9.7, 4.7, 1.6, 0.92, 0.69, 0.57],
    [43, 13, 6.3, 2.1, 1.2, 0.88, 0.72],
    [65, 17, 7.9, 2.7, 1.5, 1.1, 0.86],
    [82, 21, 9.7, 3.4, 1.8, 1.2, 0.99],
    [101, 26, 12, 4.0, 2.1, 1.4, 1.1],
]
CTEE_MAIN = [0.16, 0.27, 0.38, 0.46, 0.53, 0.57, 0.59, 0.60, 0.59, 0.55]
# C (ramal circular a tronco rectangular) y D (rectangular): ramal C(Qb/Qc) según Vc < o > 6 m/s,
# solo para Ab/As = 0,5, As/Ac = 1,0 y Ab/Ac = 0,5. Paso recto: 14-13B.
CRT_QB_QC = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
CRT_C = {"14-13C": ([-0.63, -0.55, 0.13, 0.23, 0.78, 1.30, 1.93, 3.10, 4.88, 5.60],
                    [-0.49, -0.21, 0.23, 0.60, 1.27, 2.06, 2.75, 3.70, 4.93, 5.95]),
         "14-13D": ([-0.75, -0.53, -0.03, 0.33, 1.03, 1.10, 2.15, 2.93, 4.18, 4.78],
                    [-0.69, -0.21, 0.23, 0.67, 1.17, 1.66, 2.67, 3.36, 3.93, 5.13])}
CRT_AB_AC = 0.5          # condición de la tabla (Ab/Ac; también Ab/As = 0,5 y As/Ac = 1)

# ------------------------------------------------------------------ 14-11 (divergentes)
DIV_THETA = [16, 20, 30, 45, 60, 90, 120, 180]
# A. Circular cónica, por Re (·1e5): 0,5 / 2 / ≥ 6; filas A1/A = 2, 4, 6, 10, ≥16
DIV_ROUND_RE = [0.5, 2.0, 6.0]
DIV_ROUND_A1A = [2, 4, 6, 10, 16]
DIV_ROUND = [
    [[0.14, 0.19, 0.32, 0.33, 0.33, 0.32, 0.31, 0.30],
     [0.23, 0.30, 0.46, 0.61, 0.68, 0.64, 0.63, 0.62],
     [0.27, 0.33, 0.48, 0.66, 0.77, 0.74, 0.73, 0.72],
     [0.29, 0.38, 0.59, 0.76, 0.80, 0.83, 0.84, 0.83],
     [0.31, 0.38, 0.60, 0.84, 0.88, 0.88, 0.88, 0.88]],
    [[0.07, 0.12, 0.23, 0.28, 0.27, 0.27, 0.27, 0.26],
     [0.15, 0.18, 0.36, 0.55, 0.59, 0.59, 0.58, 0.57],
     [0.19, 0.28, 0.44, 0.90, 0.70, 0.71, 0.71, 0.69],     # 0,90 (45°): tal cual en SMACNA
     [0.20, 0.24, 0.43, 0.76, 0.80, 0.81, 0.81, 0.81],
     [0.21, 0.28, 0.52, 0.76, 0.87, 0.87, 0.87, 0.87]],
    [[0.05, 0.07, 0.12, 0.27, 0.27, 0.27, 0.27, 0.27],
     [0.17, 0.24, 0.38, 0.51, 0.56, 0.58, 0.58, 0.57],
     [0.16, 0.29, 0.46, 0.60, 0.69, 0.71, 0.70, 0.70],
     [0.21, 0.33, 0.52, 0.60, 0.76, 0.83, 0.84, 0.83],
     [0.21, 0.34, 0.56, 0.72, 0.79, 0.85, 0.87, 0.89]],
]
# B. Rectangular piramidal: filas A1/A = 2, 4, 6, ≥10
DIV_RECT_A1A = [2, 4, 6, 10]
DIV_RECT = [
    [0.18, 0.22, 0.25, 0.29, 0.31, 0.32, 0.33, 0.30],
    [0.36, 0.43, 0.50, 0.56, 0.61, 0.63, 0.63, 0.63],
    [0.42, 0.47, 0.58, 0.68, 0.72, 0.76, 0.76, 0.75],
    [0.42, 0.49, 0.59, 0.70, 0.80, 0.87, 0.85, 0.86],
]


# ------------------------------------------------------------------ interpolación
def _clamp(xs: Sequence[float], x: float) -> Tuple[float, bool]:
    """Limita x al rango de la tabla; devuelve (x_limitado, True si se salió del rango)."""
    if x < xs[0]:
        return xs[0], True
    if x > xs[-1]:
        return xs[-1], True
    return x, False


def interp1(xs: Sequence[float], ys: Sequence[Optional[float]], x: float):
    """Lineal con límite en los bordes. Devuelve (valor o None, limitado)."""
    x, clamped = _clamp(xs, x)
    i = max(1, min(bisect.bisect_left(xs, x), len(xs) - 1))
    x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
    if x == x0:
        return y0, clamped
    if x == x1:
        return y1, clamped
    if y0 is None and y1 is None:
        return None, clamped
    if y0 is None or y1 is None:
        # borde de una tabla triangular: se toma el último valor con dato y se avisa
        return (y1 if y0 is None else y0), True
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0), clamped


def interp2(xs, ys, table: List[List[Optional[float]]], x: float, y: float):
    """Bilineal: table[fila de y][columna de x]. None si toca una casilla sin dato."""
    y, cy = _clamp(ys, y)
    j = max(1, min(bisect.bisect_left(ys, y), len(ys) - 1))
    v0, c0 = interp1(xs, table[j - 1], x)
    v1, c1 = interp1(xs, table[j], x)
    y0, y1 = ys[j - 1], ys[j]
    if y == y0:
        return v0, cy or c0
    if y == y1:
        return v1, cy or c1
    if v0 is None or v1 is None:
        return None, cy or c0 or c1
    return v0 + (v1 - v0) * (y - y0) / (y1 - y0), cy or c0 or c1


def _src(table: str, clamped: bool, extra: str = "") -> str:
    """Texto de fuente 'SMACNA 1990 Tabla X', marcado FUERA DE RANGO si se limitó."""
    s = f"{SRC} Tabla {table}{extra}"
    return s + " — FUERA DE RANGO (valor límite de tabla)" if clamped else s


NO_DATA = "PENDIENTE: combinación sin dato en Tabla {} (casilla '—')"


# ------------------------------------------------------------------ compuertas (Tabla 14-18)
# SMACNA HVAC Systems Duct Design 1990, Tabla 14-18 "Obstructions (Constant Velocities)".
# C sobre la Pv del tramo de entrada. Ángulo 0° = compuerta abierta.
DAMPER_ANGLE = [0, 10, 20, 30, 40, 50, 60]
DAMPER_BUTTERFLY_ROUND = [0.20, 0.52, 1.5, 4.5, 11, 29, 108]      # 14-18 A, mariposa chapa fina, circular
DAMPER_BUTTERFLY_RECT = [0.04, 0.33, 1.2, 3.3, 9.0, 26, 70]       # 14-18 B, mariposa chapa fina, rectangular
DAMPER_AIRFOIL_RECT = [0.50, 0.65, 1.6, 4.0, 9.4, 24, 67]         # 14-18 G, mariposa perfil aerodinámico, rect.
BLADE_ANGLE = [0, 10, 20, 30, 40, 50, 60, 70, 80]
BLADE_LR = [0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.5]                      # L/R = N·W / 2(H+W)
# 14-18 E, lamas paralelas (filas L/R; columnas 0°..80°)
BLADE_PARALLEL = [
    [0.52, 0.79, 1.4, 2.3, 5.0, 9.0, 14, 32, 116],
    [0.52, 0.85, 1.5, 2.4, 6.0, 9.0, 16, 38, 152],
    [0.52, 0.92, 1.5, 2.4, 6.0, 9.0, 18, 45, 188],
    [0.52, 0.92, 1.5, 2.4, 5.4, 9.0, 21, 45, 245],
    [0.52, 0.92, 1.5, 2.5, 5.4, 9.0, 22, 55, 284],
    [0.52, 1.0, 1.6, 2.6, 5.4, 10, 24, 65, 361],
    [0.52, 1.0, 1.6, 2.7, 5.4, 10, 28, 102, 576]]
# 14-18 F, lamas opuestas
BLADE_OPPOSED = [
    [0.52, 0.85, 2.1, 4.1, 9.0, 21, 73, 284, 807],
    [0.52, 0.92, 2.2, 5.0, 11, 28, 100, 332, 915],
    [0.52, 1.0, 2.3, 5.4, 13, 33, 122, 377, 1045],
    [0.52, 1.0, 2.3, 6.0, 14, 38, 148, 411, 1121],
    [0.52, 1.1, 2.4, 6.6, 18, 54, 188, 495, 1299],
    [0.52, 1.2, 2.7, 7.3, 21, 65, 245, 547, 1521],
    [0.52, 1.4, 3.2, 9.0, 28, 107, 361, 677, 1654]]
DAMPER_METHODS = ("catálogo", "mariposa", "mariposa perfil aerodinámico", "lamas paralelas", "lamas opuestas")


def damper_k(method: str, shape: str, angle: float, w: float = 0.0, h: float = 0.0,
             blades: Optional[int] = None) -> Tuple[Optional[float], str]:
    """C de una compuerta según SMACNA 1990 Tabla 14-18 (sobre la Pv del tramo de entrada).

    w = lado paralelo al eje de las lamas, h = lado perpendicular (mm). Devuelve (None, motivo)
    si la combinación no está en la tabla.
    """
    if method == "mariposa":
        if shape == "circular":
            c, cl = interp1(DAMPER_ANGLE, DAMPER_BUTTERFLY_ROUND, angle)
            return c, _src("14-18 A", cl, f" (mariposa circular, {angle:g}°)")
        if shape == "rectangular":
            c, cl = interp1(DAMPER_ANGLE, DAMPER_BUTTERFLY_RECT, angle)
            return c, _src("14-18 B", cl, f" (mariposa rectangular, {angle:g}°)")
        return None, "PENDIENTE: la Tabla 14-18 no da mariposa en conducto oval"
    if shape != "rectangular":
        return None, f"PENDIENTE: la Tabla 14-18 solo da '{method}' en conducto rectangular"
    if method == "mariposa perfil aerodinámico":
        c, cl = interp1(DAMPER_ANGLE, DAMPER_AIRFOIL_RECT, angle)
        return c, _src("14-18 G", cl, f" (mariposa de perfil aerodinámico, {angle:g}°)")
    if method in ("lamas paralelas", "lamas opuestas"):
        table, letter = (BLADE_PARALLEL, "E") if method == "lamas paralelas" else (BLADE_OPPOSED, "F")
        if angle == 0:                     # abierta: 0,52 para cualquier L/R
            return 0.52, _src(f"14-18 {letter}", False, f" ({method}, abierta)")
        if not blades or w <= 0 or h <= 0:
            return None, f"PENDIENTE: falta el nº de lamas para '{method}' a {angle:g}°"
        lr = blades * w / (2 * (h + w))
        c, cl = interp2(BLADE_ANGLE, BLADE_LR, table, angle, lr)
        return c, _src(f"14-18 {letter}", cl, f" ({method}, {blades} lamas, L/R {lr:.2f}, {angle:g}°)")
    return None, f"PENDIENTE: método de compuerta desconocido '{method}'"


# ------------------------------------------------------------------ librería
class SmacnaLibrary:
    """Coeficientes K de SMACNA HVAC Systems Duct Design (1990), tablas transcritas.

    Ojo: las derivaciones de SMACNA van referidas a la velocidad AGUAS ARRIBA; aquí se
    convierten a la de salida para cargarlas en el tramo de salida (ver docs/reglas-calculo.md).
    """
    name = "SMACNA Duct Design 1990"

    def __init__(self, cfg: dict, converging: bool = False):
        self.cfg = cfg
        # True en retorno, extracción y admisión: el aire va de los terminales al ventilador
        self.converging = converging
        fcfg = cfg.get("fittings", {})
        self.rect_rw = fcfg.get("rect_elbow_rw", 1.0)        # criterio HVACDUCT4: R/W = 1,0
        self.contraction_angle = fcfg.get("contraction_angle", 30.0)

    def k(self, f) -> Tuple[Optional[float], str]:
        """K referido a la velocidad de salida y fuente de la pieza f; reparte por tipo."""
        if f.kind == "codo":
            return self._elbow(f)
        if f.kind == "derivacion":
            return self._junction_conv(f) if self.converging else self._junction(f)
        if f.kind == "reduccion":
            return self._reduction_conv(f) if self.converging else self._contraction(f)
        return None, f"tipo de accesorio desconocido: {f.kind}"

    # ---------------------------------------------------------- codos
    def _elbow(self, f):
        """Codos: 14-10A (circular de radio), 14-10B (circular de gajos), 14-10F (rectangular de radio sin álabes)."""
        kth, _c = interp1(ANGLE_THETA, ANGLE_K, f.angle)
        note = f", factor ángulo {kth:.2f}" if abs(f.angle - 90) > 0.5 else ""
        if f.shape == "circular":
            pieces = f.gores or 5
            table, eq = pieces, ""
            if table not in GORE_C:
                # La 14-10B da gajos de codos de 90°. Un codo de otro ángulo (C-7 da 2 gajos a 45°)
                # se lleva al de 90° con el mismo ángulo por junta: n90 = 90/(θ/(n-1)) + 1.
                # HIPÓTESIS documentada en docs/reglas-calculo.md (codos de gajos).
                joint = (f.angle or 90.0) / max(pieces - 1, 1)
                table = min(5, max(3, round(90.0 / joint) + 1))
                eq = f", tabla de {table} gajos por ángulo de junta (HIPÓTESIS)"
            c, clamped = interp1(GORE_RD, GORE_C[table], f.rd or 1.5)
            if c is None:
                return None, NO_DATA.format("14-10B")
            return c * kth, _src("14-10B", clamped, f" ({pieces} gajos, R/D {f.rd}{eq}){note}")
        if f.shape == "rectangular" and f.subtype == "tacón":
            w, h = f.bend_w, f.bend_h
            c, clamped = interp2(RECT_HW, MITER_THETA, MITER_C, h / w, min(max(f.angle, 20.0), 90.0))
            d = 2 * h * w / (h + w)
            kre, _ = interp1(MITER_RE_X, MITER_RE_K, 66.4 * d * f.v_in * 1e-4)
            return c * kre, _src("14-10D", clamped,
                                 f" (codo de tacón como codo a inglete, lado seguro: el talón achaflanado pierde "
                                 f"menos; H/W {h / w:.2f}, K_Re {kre:.2f})")
        if f.shape == "rectangular":
            w, h = f.bend_w, f.bend_h
            c, clamped = interp2(RECT_HW, RECT_RW, RECT_C, h / w, self.rect_rw)
            d = 2 * h * w / (h + w)                              # mm
            re4 = 66.4 * d * f.v_in * 1e-4                        # SMACNA Re = 66,4·D·V
            kre, _ = interp1(RE_X, RE_K_05 if self.rect_rw <= 0.5 else RE_K_075, re4)
            return c * kth * kre, _src("14-10F", clamped,
                                       f" (R/W {self.rect_rw}, H/W {h / w:.2f}, K_Re {kre:.2f}){note}")
        # oval: sin tabla SMACNA propia
        c, clamped = interp1(SMOOTH_RD, SMOOTH_C, f.rd or 1.0)
        return c * kth, _src("14-10A", clamped,
                             f" (R/D {f.rd}){note} — HIPÓTESIS: oval como circular equivalente")

    # ---------------------------------------------------------- derivaciones
    def _junction(self, f):
        """Derivaciones: 14-14A (circular) y 14-14Q (rectangular), paso recto o ramal."""
        ratio = (f.v_in / f.v_out) ** 2 if f.v_out > 0 else 0.0   # referida a entrada -> salida
        if f.path == "recto":
            c, clamped = interp1(MAIN_VS_VC, MAIN_C, f.v_out / f.v_in)
            return c * ratio, _src("14-14A (paso recto)", clamped)
        qb = f.q_out / f.q_in
        if f.shape == "rectangular" and f.shape_in == "rectangular":
            c, clamped = interp2(RTEE_QB_QC, RTEE_VB_VC, RTEE_C, qb, f.v_out / f.v_in)
            if c is None:
                return None, NO_DATA.format("14-14Q")
            return c * ratio, _src("14-14Q (ramal)", clamped)
        theta = min(WYE, key=lambda t: abs(t - f.angle))
        c, clamped = interp2(WYE_QB_QC, WYE_AB_AC, WYE[theta], qb, f.a_out / f.a_in)
        if c is None:
            return None, NO_DATA.format(f"14-14A θ={theta}°")
        hyp = "" if f.shape == f.shape_in == "circular" else " — HIPÓTESIS: tabla circular para sección no circular"
        return c * ratio, _src(f"14-14A (ramal θ={theta}°)", clamped, hyp)

    # ---------------------------------------------------------- retorno: uniones convergentes
    def _junction_conv(self, f):
        """Uniones convergentes (14-13). En el solver, ``seg_in`` es el tramo común (c, hacia el
        ventilador) y ``seg_out`` el ramal (b) o el paso recto (s). C va referido a la Pv del
        tramo común (aguas abajo del aire) y se pasa a la del tramo de salida del solver."""
        ratio = (f.v_in / f.v_out) ** 2 if f.v_out > 0 else 0.0
        qc = f.q_in or 0.0
        if qc <= 0:
            return None, NO_DATA.format("14-13")
        rect_main = f.shape_in == "rectangular"
        round_main = f.shape_in == "circular"
        if f.path == "recto":
            qb = max(qc - f.q_out, 0.0) / qc
            if round_main and abs(f.branch_angle - 45) < 7.5 and f.a_branch:
                c, clamped = interp2(CWYE_AB_AC, CWYE_VS_VC, CWYE_MAIN, f.a_branch / f.a_in, f.v_out / f.v_in)
                if c is None:
                    return None, NO_DATA.format("14-13A")
                return c * ratio, _src("14-13A (paso recto, convergente)", clamped)
            c, clamped = interp1(CTEE_QB_QC, CTEE_MAIN, qb)
            note = " (tronco rectangular: lo indican 14-13C/D)" if rect_main else ""
            hyp = ""
            if not round_main and not rect_main:
                hyp = " — HIPÓTESIS: tabla circular para sección no circular"
            elif abs(f.a_out / f.a_in - 1.0) > 0.15:
                hyp = f" — HIPÓTESIS: la tabla es para As = Ac (aquí As/Ac {f.a_out / f.a_in:.2f})".replace(".", ",")
            return c * ratio, _src("14-13B (paso recto, convergente)", clamped, note + hyp)
        qb = f.q_out / qc
        if rect_main:
            table = "14-13D" if f.shape == "rectangular" else "14-13C"
            low, high = CRT_C[table]
            c, clamped = interp1(CRT_QB_QC, low if f.v_in < 6.0 else high, qb)
            hyp = ""
            if abs(f.a_out / f.a_in - CRT_AB_AC) > 0.15:
                hyp = (f" — HIPÓTESIS: la tabla es para Ab/Ac = 0,5 (aquí {f.a_out / f.a_in:.2f})"
                       .replace(".", ",", 1))
            return c * ratio, _src(f"{table} (ramal, convergente, Vc {'<' if f.v_in < 6 else '>'} 6 m/s)",
                                   clamped, hyp)
        if abs(f.angle - 45) < 7.5:
            c, clamped = interp2(CWYE_AB_AC, CWYE_VB_VC, CWYE_BRANCH, f.a_out / f.a_in, f.v_out / f.v_in)
            table = "14-13A"
        else:
            c, clamped = interp2(CTEE_AB_AC, CTEE_QB_QC, CTEE_BRANCH, f.a_out / f.a_in, qb)
            table = "14-13B"
        if c is None:
            return None, NO_DATA.format(table)
        hyp = ""
        if not round_main:
            hyp = " — HIPÓTESIS: tabla circular para sección no circular"
        elif table == "14-13B" and abs(f.angle - 90) > 7.5:
            hyp = f" — HIPÓTESIS: ramal a {f.angle:.0f}° con la te de 90°"
        return c * ratio, _src(f"{table} (ramal, convergente)", clamped, hyp)

    # ---------------------------------------------------------- retorno: transiciones
    def _theta(self, f):
        """Ángulo de la reducción: 180° (cambio brusco) en la tapa con manguito corona de CLIMAVER."""
        return 180.0 if getattr(f, "subtype", "") == "tapa" else self.contraction_angle

    def _reduction_conv(self, f):
        """En retorno la «reducción» del solver es una ampliación en el sentido del aire (de la
        sección pequeña del lado del terminal a la grande del lado del ventilador): 14-11, sobre
        la Pv de la sección pequeña, que es la de salida del solver. Si el solver ve una ampliación,
        en el sentido del aire es una contracción: 14-12A sobre la Pv del lado del ventilador."""
        theta = self._theta(f)
        if f.a_in < f.a_out:                     # contracción en el sentido del aire
            a1_a = f.a_out / f.a_in
            c, clamped = interp2(CONTR_THETA, CONTR_A1A, CONTR_C, theta, max(a1_a, 2.0))
            ratio = (f.v_in / f.v_out) ** 2 if f.v_out > 0 else 0.0
            return c * ratio, _src("14-12A (contracción, retorno)", clamped, f" (θ supuesto {theta:.0f}°)")
        a1_a = f.a_in / f.a_out
        safe = a1_a < 2
        if f.shape == "rectangular" or f.shape_in == "rectangular":
            c, clamped = interp2(DIV_THETA, DIV_RECT_A1A, DIV_RECT, theta, min(max(a1_a, 2.0), 10.0))  # fila «≥10»
            table = "14-11B"
        else:
            d = (4 * f.a_out / 3.141592653589793) ** 0.5 * 1000          # mm, sección pequeña
            re5 = 66.4 * d * f.v_out / 1e5
            rows = [interp2(DIV_THETA, DIV_ROUND_A1A, t, theta, min(max(a1_a, 2.0), 16.0))[0]  # fila «≥16»
                    for t in DIV_ROUND]
            c, clamped = interp1(DIV_ROUND_RE, rows, min(re5, 6.0))                  # fila «≥6·10⁵»
            table = "14-11A"
        extra = f" (θ supuesto {theta:.0f}°" + (", A1/A<2: se toma 2, del lado seguro)" if safe else ")")
        hyp = " — HIPÓTESIS: oval como rectangular" if "oval" in (f.shape, f.shape_in) else ""
        return c, _src(f"{table} (ampliación, retorno)", clamped, extra + hyp)

    # ---------------------------------------------------------- ampliaciones (impulsión)
    def _expansion(self, f):
        """Ampliación en impulsión (p. ej. de la boca Ø de un equipo a un conducto mayor): 14-11A
        (cónica, circular) o 14-11B (piramidal, rectangular o transformación), C sobre la Pv de la
        sección pequeña, que aquí es la de entrada: K (sobre la salida) = C·(Vin/Vout)²."""
        theta = self._theta(f)
        a1_a = f.a_out / f.a_in
        safe = a1_a < 2
        if f.shape == "rectangular" or f.shape_in == "rectangular":
            c, clamped = interp2(DIV_THETA, DIV_RECT_A1A, DIV_RECT, theta, min(max(a1_a, 2.0), 10.0))
            table = "14-11B"
        else:
            d = (4 * f.a_in / 3.141592653589793) ** 0.5 * 1000          # mm, sección pequeña (entrada)
            re5 = 66.4 * d * f.v_in / 1e5
            rows = [interp2(DIV_THETA, DIV_ROUND_A1A, t, theta, min(max(a1_a, 2.0), 16.0))[0]
                    for t in DIV_ROUND]
            c, clamped = interp1(DIV_ROUND_RE, rows, min(re5, 6.0))
            table = "14-11A"
        ratio = (f.v_in / f.v_out) ** 2 if f.v_out > 0 else 0.0
        extra = f" (θ supuesto {theta:.0f}°" + (", A1/A<2: se toma 2, del lado seguro)" if safe else ")")
        hyp = " — HIPÓTESIS: oval como rectangular" if "oval" in (f.shape, f.shape_in) else ""
        if f.shape != f.shape_in and "oval" not in (f.shape, f.shape_in):
            hyp += " — transformación circular/rectangular como piramidal"
        return c * ratio, _src(f"{table} (ampliación)", clamped, extra + hyp)

    # ---------------------------------------------------------- reducciones
    def _contraction(self, f):
        """Reducciones: 14-12A (contracción con el ángulo de configuración)."""
        a1_a = f.a_in / f.a_out
        if a1_a < 1:
            return self._expansion(f)
        safe = a1_a < 2
        theta = self._theta(f)
        c, clamped = interp2(CONTR_THETA, CONTR_A1A, CONTR_C, theta, max(a1_a, 2.0))
        extra = (" (θ 180°: tapa CLIMAVER con manguito corona" if theta >= 180 else f" (θ supuesto {theta:.0f}°") + (", A1/A<2: se toma 2, del lado seguro)" if safe else ")")
        return c, _src("14-12A", clamped, extra)
