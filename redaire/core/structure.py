# SPDX-License-Identifier: GPL-3.0-or-later
"""Vigas (descuelgues) y pilares dibujados por el técnico: su huella en planta y su franja de cotas, y la
frase del modo guiado al trazar un conducto que los cruza.

Sin FreeCAD. Criterios RedAire (no son de norma):
  - una viga ocupa de (techo − descuelgue) a techo; un pilar, de suelo a techo;
  - un conducto que cruza una viga cabe por debajo si su cara superior queda bajo la cara inferior de la
    viga con una holgura de montaje (``CLEARANCE``, 50 mm, VERIFICAR en obra);
  - un conducto no puede atravesar un pilar: hay que desviarlo.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from .clash import point_in_poly, seg_intersection

Pt = Tuple[float, float]
CLEARANCE = 50.0          # mm entre la cara superior del conducto y la inferior de la viga (criterio RedAire)


@dataclass
class Element:
    """Viga o pilar: huella en planta (polígono cerrado, sin repetir el primero) y franja de cotas."""
    kind: str                 # viga | pilar
    name: str
    poly: List[Pt]
    z0: float                 # cara inferior (viga) o suelo (pilar)
    z1: float                 # techo


def beam_footprint(a: Pt, b: Pt, width: float) -> List[Pt]:
    """Rectángulo de la viga de eje a→b y ancho ``width`` (mm)."""
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    if L < 1e-9:
        return []
    nx, ny = -(b[1] - a[1]) / L * width / 2, (b[0] - a[0]) / L * width / 2
    return [(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)]


def column_footprint(c: Pt, a: float, b: float = 0.0, circular: bool = False) -> List[Pt]:
    """Pilar de centro c: rectángulo a × b (mm) o circular de Ø a (polígono de 16 lados)."""
    if circular:
        r = a / 2
        return [(c[0] + r * math.cos(2 * math.pi * i / 16), c[1] + r * math.sin(2 * math.pi * i / 16))
                for i in range(16)]
    b = b or a
    return [(c[0] - a / 2, c[1] - b / 2), (c[0] + a / 2, c[1] - b / 2), (c[0] + a / 2, c[1] + b / 2),
            (c[0] - a / 2, c[1] + b / 2)]


def oriented_rect(points: Sequence[Pt]) -> List[Pt]:
    """Rectángulo orientado que envuelve los puntos (eje principal por sus momentos): la huella en planta de
    una viga o un pilar de un modelo BIM, también si va en diagonal."""
    n = len(points)
    if n < 2:
        return []
    cx = sum(p[0] for p in points) / n
    cy = sum(p[1] for p in points) / n
    sxx = sum((p[0] - cx) ** 2 for p in points)
    syy = sum((p[1] - cy) ** 2 for p in points)
    sxy = sum((p[0] - cx) * (p[1] - cy) for p in points)
    th = 0.5 * math.atan2(2 * sxy, sxx - syy)
    u, v = (math.cos(th), math.sin(th)), (-math.sin(th), math.cos(th))
    us = [(p[0] - cx) * u[0] + (p[1] - cy) * u[1] for p in points]
    vs = [(p[0] - cx) * v[0] + (p[1] - cy) * v[1] for p in points]
    a0, a1, b0, b1 = min(us), max(us), min(vs), max(vs)
    if a1 - a0 < 1e-6 or b1 - b0 < 1e-6:
        return []
    return [(cx + a * u[0] + b * v[0], cy + a * u[1] + b * v[1]) for a, b in ((a0, b0), (a1, b0), (a1, b1), (a0, b1))]


def axis_crosses(p: Pt, q: Pt, poly: Sequence[Pt]) -> bool:
    """El eje p→q pasa por la huella (corta un borde o tiene un extremo dentro)."""
    if point_in_poly(p, poly) or point_in_poly(q, poly):
        return True
    return any(seg_intersection(p, q, poly[i], poly[(i + 1) % len(poly)]) is not None for i in range(len(poly)))


def crossings(p, q, z: float, elements: Sequence[Element]) -> List[Tuple[Element, Optional[float]]]:
    """[(elemento, alto máximo del conducto en mm)] que cruza el tramo horizontal p→q de eje a cota z.
    Viga: alto máximo para pasar por debajo (None = el eje ya está dentro de la viga). Pilar: None."""
    out = []
    for e in elements:
        if not (e.z0 - 1e-6 <= z + 2000 and z - 2000 <= e.z1):        # otra planta
            continue
        if not axis_crosses((p[0], p[1]), (q[0], q[1]), e.poly):
            continue
        if e.kind == "pilar":
            out.append((e, None))
        else:
            room = 2 * (e.z0 - CLEARANCE - z)
            out.append((e, room if room > 0 else None))
    return out


def route_hint(p, q, z: float, elements: Sequence[Element]) -> str:
    """Frase del recuadro amarillo mientras se traza el tramo p→q a cota de eje z ("" si no cruza nada)."""
    lines = []
    for e, room in crossings(p, q, z, elements):
        if e.kind == "pilar":
            lines.append(f"✗ Atraviesa el pilar {e.name}: desvía el conducto.")
        elif room is None:
            lines.append(f"✗ Choca con la viga {e.name} (cara inferior a {e.z0:.0f} mm): baja el eje "
                         f"(Altura) por debajo de {e.z0 - CLEARANCE:.0f} mm menos medio alto del conducto.")
        else:
            lines.append(f"⚠ Pasa bajo la viga {e.name} (cara inferior a {e.z0:.0f} mm): el conducto cabe con "
                         f"alto ≤ {room:.0f} mm (holgura {CLEARANCE:.0f} mm, criterio RedAire).")
    return "\n".join(lines)


def tool_hint(mode: str, n_clicks: int) -> str:
    """Frase del recuadro amarillo de la herramienta *Vigas y pilares*."""
    if mode == "pilar":
        return ("Pincha el CENTRO de cada pilar sobre el DXF (medida arriba). O selecciona antes los contornos "
                "cerrados de los pilares del DXF y pulsa «Tomar del DXF». Enter o Esc termina.")
    if n_clicks % 2 == 0:
        return ("1 · Pincha el INICIO del eje de la viga sobre el DXF (ancho y descuelgue arriba). O selecciona "
                "los contornos cerrados de las vigas del DXF y pulsa «Tomar del DXF». Enter o Esc termina.")
    return "2 · Pincha el FINAL del eje de la viga. Luego sigue con la siguiente viga."
