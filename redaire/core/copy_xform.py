# SPDX-License-Identifier: GPL-3.0-or-later
"""Copiar o mover una red o parte de ella, como en EasyDuct: punto base → punto de destino, giro y simetría.
Sin FreeCAD (se prueba sin pantalla); la herramienta guiada está en ``gui/copy_tool.py``.

La transformación es en planta, alrededor del punto base: primero simetría (respecto a la recta por el punto
base paralela a X o a Y), después giro (grados, antihorario visto desde arriba) y por último traslado al
destino (dx, dy) y cambio de planta (dz).
"""
from __future__ import annotations

import math
from typing import Optional, Sequence, Tuple

P3 = Tuple[float, float, float]
MIRRORS = ("ninguna", "respecto a X", "respecto a Y")
ANGLES = (0.0, 90.0, 180.0, 270.0)
NEAR_XY = 600.0          # mm: un terminal o equipo «es de la red» si está a menos de esto de un tramo (en planta)
NEAR_Z = 1500.0          # mm: y a menos de esto en altura (criterios RedAire)


def transform(p: P3, base: Tuple[float, float], dx: float = 0.0, dy: float = 0.0, dz: float = 0.0,
              angle: float = 0.0, mirror: str = "ninguna") -> P3:
    """Punto transformado (mm)."""
    x, y = p[0] - base[0], p[1] - base[1]
    if mirror == "respecto a X":
        y = -y
    elif mirror == "respecto a Y":
        x = -x
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    x, y = x * c - y * s, x * s + y * c
    return (round(base[0] + x + dx, 6), round(base[1] + y + dy, 6), p[2] + dz)


def yaw(old_deg: float, angle: float = 0.0, mirror: str = "ninguna") -> float:
    """Giro en planta (grados) de un terminal o equipo tras la simetría y el giro."""
    y = old_deg
    if mirror == "respecto a X":
        y = -y
    elif mirror == "respecto a Y":
        y = 180.0 - y
    return (y + angle) % 360.0


def _seg_dist_xy(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def near(p: P3, segments: Sequence[Tuple[P3, P3]]) -> bool:
    """¿El punto p (terminal o equipo) está junto a alguno de los tramos?"""
    for a, b in segments:
        zlo, zhi = min(a[2], b[2]) - NEAR_Z, max(a[2], b[2]) + NEAR_Z
        if zlo <= p[2] <= zhi and _seg_dist_xy(p, a, b) <= NEAR_XY:
            return True
    return False


def summary(n_lines: int, n_items: int, op: str, target: Optional[str], angle: float, mirror: str) -> str:
    """Frase del recuadro amarillo con lo que se va a hacer."""
    txt = f"{op} {n_lines} tramos y {n_items} terminales/equipos"
    if target:
        txt += f" a {target} (misma altura sobre el suelo)"
    if mirror != "ninguna":
        txt += f", simetría {mirror}"
    if angle:
        txt += f", girado {angle:.0f}°"
    return txt + "."
