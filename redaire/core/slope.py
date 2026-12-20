# SPDX-License-Identifier: GPL-3.0-or-later
"""Suelo en pendiente bajo los conductos (rampas, zonas inclinadas del garaje).

Hasta ahora RedAire tomaba el suelo de cada planta como un plano a su cota. Una zona con pendiente es un contorno
en planta y dos puntos de cota conocida (el bajo y el alto, sobre la cota de la planta): el suelo es el plano que
sube de uno a otro y es horizontal en perpendicular. El cálculo mide la altura libre de cada tramo contra el suelo
más alto bajo él (en sus extremos y cada ``STEP_MM``) y AVISA si no llega al mínimo de la planta (CTE DB-SUA 2, 1.1;
en Madrid 2,10 m puntual bajo conductos, NN.UU. 7.5.14). No cambia el conducto: lo decide el técnico (Juancar,
2026-12-19: «lo que quiero es que avises»)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

STEP_MM = 250.0


@dataclass
class FloorSlope:
    name: str
    poly: List[Tuple[float, float]]           # contorno en planta (mm)
    low: Tuple[float, float, float]           # (x, y, z absoluta) del punto bajo
    high: Tuple[float, float, float]          # (x, y, z absoluta) del punto alto

    def z_at(self, x: float, y: float) -> float:
        """Cota del suelo en (x, y): plano que sube de ``low`` a ``high`` (horizontal en perpendicular)."""
        dx, dy = self.high[0] - self.low[0], self.high[1] - self.low[1]
        d2 = dx * dx + dy * dy
        if d2 < 1e-9:
            return max(self.low[2], self.high[2])
        t = min(1.0, max(0.0, ((x - self.low[0]) * dx + (y - self.low[1]) * dy) / d2))
        return self.low[2] + t * (self.high[2] - self.low[2])

    @property
    def percent(self) -> float:
        dx, dy = self.high[0] - self.low[0], self.high[1] - self.low[1]
        run = (dx * dx + dy * dy) ** 0.5
        return 100.0 * (self.high[2] - self.low[2]) / run if run > 1e-9 else 0.0


def _inside(poly: Sequence[Tuple[float, float]], x: float, y: float) -> bool:
    ins = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            ins = not ins
    return ins


def _edge_hits(poly, p1, p2) -> List[float]:
    """Parámetros t (0..1) donde el tramo p1-p2 corta el contorno: el borde de la zona también es suelo suyo."""
    out = []
    rx, ry = p2[0] - p1[0], p2[1] - p1[1]
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        sx, sy = x2 - x1, y2 - y1
        den = rx * sy - ry * sx
        if abs(den) < 1e-12:
            continue
        t = ((x1 - p1[0]) * sy - (y1 - p1[1]) * sx) / den
        u = ((x1 - p1[0]) * ry - (y1 - p1[1]) * rx) / den
        if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
            out.append(min(1.0, max(0.0, t)))
    return out


def floor_under(p1, p2, base_z: float, slopes: Sequence[FloorSlope]) -> Tuple[float, Optional[FloorSlope]]:
    """(cota del suelo más alta bajo el tramo p1-p2, zona en pendiente que la da o None). Fuera de toda zona, el
    suelo es ``base_z`` (la cota de la planta). Mira cada ``STEP_MM`` y donde el tramo cruza el borde de la zona."""
    best, which = base_z, None
    L = ((p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2) ** 0.5
    n = max(1, int(L // STEP_MM))
    grid = [k / n for k in range(n + 1)]
    top = min(p1[2], p2[2]) if len(p1) > 2 and len(p2) > 2 else float("inf")
    for s in slopes:
        zs = (s.low[2], s.high[2])
        if max(zs) <= base_z + 1e-6 or min(zs) >= top:     # zona de otra planta (o toda por debajo del suelo)
            continue
        hits = _edge_hits(s.poly, p1, p2)
        for t in grid + hits:
            x, y = p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1])
            if t in hits or _inside(s.poly, x, y):
                z = s.z_at(x, y)
                if z > best + 1e-6:
                    best, which = z, s
    return best, which
