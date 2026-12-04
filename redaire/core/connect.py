# SPDX-License-Identifier: GPL-3.0-or-later
"""Conectar un terminal (rejilla o difusor) al conducto más cercano, como «Conectar en» de Revit.

Dado el punto donde va el terminal (p. ej. un difusor en el falso techo) y las líneas de eje de
la red, devuelve las líneas del ramal:

    te en el conducto ─▶ tramo perpendicular ─▶ [tramo paralelo] ─▶ bajada vertical ─▶ terminal

- El conducto elegido es el horizontal más cercano en planta (a igualdad, el de cota más
  próxima). Los montantes no se usan como conducto de conexión.
- La te se pone en el pie de la perpendicular; si cae a menos de ``min_tee`` mm de un extremo
  del tramo (o fuera de él) se corre hacia dentro y el ramal hace una L (se avisa).
- ``drop_above``: mm entre la cara del terminal y el final de la bajada. Para difusores es el
  cuello + placa que dibuja ``termgeo`` (así la cara queda donde se pinchó); para rejillas, 0.
- Si el terminal está a la cota del conducto o por encima, no hay bajada: el terminal se lleva
  a la cota del conducto (se avisa).

El resultado son líneas normales: el cálculo parte el conducto en la te y pone las piezas.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

Point = Tuple[float, float, float]
Line = Tuple[Point, Point]

MIN_TEE = 300.0       # mm, criterio de dibujo: te a no menos de esto de un extremo del tramo


@dataclass
class Branch:
    """Ramal propuesto para un terminal."""
    lines: List[Line] = field(default_factory=list)
    end: Optional[Point] = None          # donde queda el nudo del terminal
    target: Optional[int] = None         # índice de la línea a la que se conecta
    notes: List[str] = field(default_factory=list)


def _plan_dist_to_segment(p, a, b) -> Tuple[float, float, float]:
    """(distancia en planta, s a lo largo de ab en mm, longitud en planta de ab)."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(ux, uy)
    if L < 1e-9:
        return math.hypot(p[0] - a[0], p[1] - a[1]), 0.0, 0.0
    ux, uy = ux / L, uy / L
    s = (p[0] - a[0]) * ux + (p[1] - a[1]) * uy
    sc = max(0.0, min(L, s))
    qx, qy = a[0] + ux * sc, a[1] + uy * sc
    return math.hypot(p[0] - qx, p[1] - qy), s, L


def nearest_line(t: Point, lines: Sequence[Line]) -> Optional[int]:
    """Índice de la línea horizontal más cercana en planta a t (None si no hay)."""
    best, best_key = None, None
    for i, (a, b) in enumerate(lines):
        if abs(a[2] - b[2]) > 1.0:                 # montante: no
            continue
        d, _, L = _plan_dist_to_segment(t, a, b)
        if L < 1e-6:
            continue
        key = (round(d, 3), abs(a[2] - t[2]))
        if best_key is None or key < best_key:
            best, best_key = i, key
    return best


def approach_length(d_mm: float) -> float:
    """Tramo recto horizontal antes de la boca lateral de un plenum (criterio de dibujo: cabe el codo)."""
    return max(1.5 * d_mm + 100.0, 300.0)


def connect(t: Point, lines: Sequence[Line], drop_above: float = 0.0, min_tee: float = MIN_TEE,
            target: Optional[int] = None, lateral: Optional[dict] = None) -> Branch:
    """Ramal desde el conducto ``lines[target]`` (o el más cercano) hasta el terminal en t.

    ``lateral`` (difusores con plenum de catálogo, ver ``termgeo.plenum_lateral``): el ramal llega
    en horizontal a la boca del plenum, a ``z_off`` sobre la cara y a ``half`` del eje del
    difusor, mirando al conducto. Si no hay sitio (difusor casi debajo del conducto) se conecta
    por arriba, a ``top`` sobre la cara, y se avisa.
    """
    br = Branch()
    i = nearest_line(t, lines) if target is None else target
    if i is None:
        br.notes.append("No hay ningún conducto horizontal al que conectar")
        return br
    br.target = i
    a, b = lines[i]
    zd = a[2]
    d, s, L = _plan_dist_to_segment(t, a, b)
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    lo, hi = min_tee, L - min_tee
    if hi < lo:
        s_t = L / 2
        br.notes.append(f"Tramo corto ({L:.0f} mm): la te va en su centro")
    else:
        s_t = max(lo, min(hi, s))
        if abs(s_t - s) > 1.0:
            br.notes.append("Te corrida hacia dentro del tramo (cerca de un extremo): el ramal hace una L")
    tee = (a[0] + ux * s_t, a[1] + uy * s_t, zd)
    # lado (perpendicular en planta) y distancia del terminal al eje
    nx, ny = -uy, ux
    off = (t[0] - a[0]) * nx + (t[1] - a[1]) * ny
    pts = None
    if lateral:
        sg = 1.0 if off >= 0 else -1.0
        mx, my = nx * sg, ny * sg                            # del conducto hacia el difusor
        half, z_c = lateral["half"], t[2] + lateral["z_off"]
        appr = approach_length(lateral.get("d", 200.0))
        run = abs(off) - half - appr
        if run >= 0:
            p1 = (tee[0] + mx * run, tee[1] + my * run, zd)
            q = (p1[0] + ux * (s - s_t), p1[1] + uy * (s - s_t), zd)
            r = (q[0], q[1], z_c)
            boca = (r[0] + mx * appr, r[1] + my * appr, z_c)
            pts = [tee, p1, q, r, boca]
            if abs(z_c - zd) < 1.0:
                pts = [tee, p1, q, boca]
            elif abs(z_c - zd) < 1.5 * lateral.get("d", 200.0):
                br.notes.append(f"Desnivel de {abs(z_c - zd):.0f} mm entre el conducto y la boca del plenum: "
                                "no caben dos codos de radio normal (se dibujan a inglete). Sube el "
                                "conducto o baja el difusor")
        else:
            br.notes.append("No cabe la conexión lateral al plenum (difusor casi bajo el conducto): "
                            "se conecta por arriba")
            drop_above = lateral["top"]
    if pts is None:
        p1 = (tee[0] + nx * off, tee[1] + ny * off, zd)      # fin del tramo perpendicular
        q = (t[0], t[1], zd)                                 # encima del terminal
        pts = [tee, p1, q]
        z_end = t[2] + drop_above
        if z_end < zd - 1.0:
            pts.append((t[0], t[1], z_end))
        else:
            br.notes.append("El terminal está a la cota del conducto o por encima: se conecta sin bajada")
    clean = [pts[0]]
    for p in pts[1:]:
        if math.dist(p, clean[-1]) > 1.0:
            clean.append(p)
    br.lines = list(zip(clean, clean[1:]))
    br.end = clean[-1]
    if not br.lines:
        br.notes.append("El terminal ya está sobre el conducto: no hace falta ramal")
    return br
