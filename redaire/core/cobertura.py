# SPDX-License-Identifier: GPL-3.0-or-later
"""Distancia de cualquier punto de un local a la abertura más próxima (garajes con ventilación natural a 25 m,
almacenes de residuos y trasteros a 15 m: CTE DB-HS 3, 3.1.2.1, 3.1.3.1, 3.1.3.2-5 y 3.1.4.1).

Sin FreeCAD. Se mide en línea recta en planta, muestreando el contorno cada ``step`` (criterio RedAire). El
HS 3 habla del «recorrido mínimo libre de obstáculos» en garajes: la recta es el mínimo posible, así que si la
recta ya pasa del límite NO CUMPLE seguro, y si no pasa, con muros o rampas por medio hay que mirar el recorrido
en el plano (se avisa en la nota).
"""
from __future__ import annotations

import math
from typing import Optional, Sequence, Tuple

from .gas_detection import _samples

NOTA_RECTA = ("medido en línea recta en planta; si hay muros, rampas o trasteros por medio, comprueba el recorrido "
              "libre en el plano")


def farthest(poly: Sequence[Tuple[float, float]], points: Sequence[Tuple[float, float]],
             step: float = 0.5) -> Tuple[Optional[float], Optional[Tuple[float, float]]]:
    """(distancia máxima, punto) del contorno ``poly`` a la abertura más próxima de ``points``. Mismas unidades
    en todo (m en garajes y locales). (None, None) si no hay contorno o aberturas."""
    poly = [tuple(p[:2]) for p in poly]
    pts = [tuple(p[:2]) for p in points]
    if len(poly) < 3 or not pts:
        return None, None
    worst, where = 0.0, None
    cand = list(_samples(poly, step)) + list(poly)          # las esquinas también cuentan
    for p in cand:
        d = min(math.dist(p, q) for q in pts)
        if d > worst:
            worst, where = d, p
    return worst, where


def farthest_many(polys, points, step: float = 0.5):
    """Lo mismo para varios contornos (zonas de garaje de una planta): el peor de todos."""
    worst, where = None, None
    for poly in polys or []:
        d, p = farthest(poly, points, step)
        if d is not None and (worst is None or d > worst):
            worst, where = d, p
    return worst, where
