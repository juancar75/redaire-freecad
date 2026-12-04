# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometría auxiliar pura (sin FreeCAD) usada por la GUI: testeable aparte."""
from __future__ import annotations

import math
from typing import List, Sequence, Tuple

Vec = Tuple[float, float, float]


def _norm(v: Sequence[float]) -> Vec:
    """Vector unitario de v."""
    n = math.sqrt(sum(c * c for c in v))
    return (v[0] / n, v[1] / n, v[2] / n)


def _cross(a, b) -> Vec:
    """Producto vectorial a × b."""
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def duct_frame(direction: Sequence[float]) -> Tuple[Vec, Vec, Vec]:
    """Ejes locales (x=ancho, y=alto, z=eje del conducto).

    El alto se orienta con la vertical global salvo en montantes, donde se usa X global.
    """
    z = _norm(direction)
    up = (0.0, 0.0, 1.0) if abs(z[2]) < 0.99 else (1.0, 0.0, 0.0)
    x = _norm(_cross(up, z))
    y = _cross(z, x)
    return x, y, z


def nearest_endpoint(p: Sequence[float], ends: List[Sequence[float]]) -> Sequence[float]:
    """De la lista `ends`, el punto más cercano a p."""
    return min(ends, key=lambda e: math.dist(e, p))


def snap_on_segment(p: Sequence[float], a: Sequence[float], b: Sequence[float],
                    end_tol: float = 300.0) -> Vec:
    """Punto del eje ab para colocar un terminal pinchado en p.

    Cerca de un extremo (<= end_tol mm) se ajusta al extremo; si no, se proyecta
    sobre el tramo (rejilla a mitad de conducto).
    """
    for e in (a, b):
        if math.dist(e, p) <= end_tol:
            return (float(e[0]), float(e[1]), float(e[2]))
    ab = [b[i] - a[i] for i in range(3)]
    L2 = sum(c * c for c in ab)
    if L2 == 0:
        return (float(a[0]), float(a[1]), float(a[2]))
    t = sum((p[i] - a[i]) * ab[i] for i in range(3)) / L2
    t = min(1.0, max(0.0, t))
    return tuple(float(a[i] + t * ab[i]) for i in range(3))
