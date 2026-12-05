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
MIN_CLEAR = 2200.0        # mm de altura libre de paso bajo el conducto (CTE DB-SUA 2, apdo. 1.1), editable por planta
SRC_SUA = ("CTE DB-SUA 2, apdo. 1.1: altura libre de paso ≥ 2,20 m en zonas de circulación (2,10 m en uso "
           "restringido). Madrid, NN.UU. PGOUM art. 7.5.14 (compendio 2025): garajes 2,30 m, puntualmente 2,10 m "
           "bajo conductos o equipos; manda la más exigente en zonas de circulación")
MIN_DUCT_H = 100.0        # mm: alto mínimo de un conducto aplanado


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


JUMP_MARGIN = 300.0      # mm antes y después de la viga donde baja y sube el conducto (criterio RedAire)
DEFAULT_H = 300.0        # alto supuesto del conducto si aún no se sabe (se dimensiona luego bajo la viga)


def _t_range(p, q, poly) -> Optional[Tuple[float, float]]:
    """(t de entrada, t de salida) del eje p→q en la huella (0..1), o None si no la cruza."""
    L2 = (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2
    if L2 < 1e-9:
        return None
    ts = []
    for i in range(len(poly)):
        x = seg_intersection((p[0], p[1]), (q[0], q[1]), poly[i], poly[(i + 1) % len(poly)])
        if x is not None:
            ts.append(((x[0] - p[0]) * (q[0] - p[0]) + (x[1] - p[1]) * (q[1] - p[1])) / L2)
    if point_in_poly((p[0], p[1]), poly):
        ts.append(0.0)
    if point_in_poly((q[0], q[1]), poly):
        ts.append(1.0)
    return (min(ts), max(ts)) if ts else None


def floor_for(floors, z: float):
    """(cota del suelo, altura libre mínima) de la planta de la cota z; ``floors`` = [(cota, mínimo)]."""
    best = None
    for c, m in sorted(floors or []):
        if c <= z + 1.0:
            best = (c, m)
    return best


def jump_points(p, q, elements: Sequence[Element], h: float = DEFAULT_H, margin: float = JUMP_MARGIN):
    """Puntos del salto bajo las vigas (ver jump_plan), sin altura libre mínima."""
    return jump_plan(p, q, elements, h, margin)[0]


def jump_plan(p, q, elements: Sequence[Element], h: float = DEFAULT_H, margin: float = JUMP_MARGIN,
              floor=None):
    """(puntos, alto del conducto, nota) para pasar BAJO las vigas que choca el tramo horizontal p→q (eje a
    cota p[2]) con un conducto de alto ``h``: baja ``margin`` mm antes de la viga hasta (cara inferior − holgura −
    h/2), la pasa y vuelve a subir ``margin`` mm después. Con ``floor`` = (cota del suelo, altura libre mínima):
    si el conducto quedaría por debajo de la altura libre, se aplana (alto = hueco entre viga y altura libre);
    si ni así cabe, no hay salto y la nota lo dice. Sin vigas que salvar: ([], h, "")."""
    z = p[2]
    if abs(q[2] - z) > 1.0:
        return [], h, ""
    L = math.hypot(q[0] - p[0], q[1] - p[1])
    if L < 1e-6:
        return [], h, ""
    spans = []
    for e in elements:
        if e.kind != "viga" or not (e.z0 <= z + h / 2 + CLEARANCE and z - h / 2 < e.z1):
            continue
        tr = _t_range(p, q, e.poly)
        if tr is None:
            continue
        spans.append([tr[0] - margin / L, tr[1] + margin / L, e.z0 - CLEARANCE - h / 2, e.z0])
    if not spans:
        return [], h, ""
    note = ""
    if floor is not None:
        fz, fmin = floor
        lowest = min(sp[3] for sp in spans)
        room = lowest - CLEARANCE - (fz + fmin)
        if room < MIN_DUCT_H:
            return [], h, (f"✗ No cabe el salto: entre la viga (cara inferior a {lowest - fz:.0f} mm del suelo) y la "
                           f"altura libre de {fmin / 1000:.2f} m quedan {max(room, 0):.0f} mm. Pasa el conducto "
                           "por otro sitio o revisa la altura libre exigida.")
        if room < h:
            note = (f"⚠ Bajo la viga el conducto se aplana a alto ≤ {room:.0f} mm para dejar {fmin / 1000:.2f} m "
                    "libres (CTE DB-SUA 2, 1.1).")
            for sp in spans:
                sp[2] += (h - room) / 2
            h = room
    spans.sort()
    merged = [spans[0][:3]]
    for a, b, zl, _ in spans[1:]:
        if a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
            merged[-1][2] = min(merged[-1][2], zl)
        else:
            merged.append([a, b, zl])
    out = []
    for a, b, zl in merged:
        if a <= 1e-6 or b >= 1 - 1e-6:
            return [], h, ""                           # la viga está en un extremo: no hay sitio para el salto
        pa = (p[0] + a * (q[0] - p[0]), p[1] + a * (q[1] - p[1]))
        pb = (p[0] + b * (q[0] - p[0]), p[1] + b * (q[1] - p[1]))
        out += [(pa[0], pa[1], z), (pa[0], pa[1], zl), (pb[0], pb[1], zl), (pb[0], pb[1], z)]
    return out, h, note


def clearance_hint(z: float, h: float, floor) -> str:
    """Frase si un conducto de eje z y alto h deja menos altura libre de la exigida ("" si cumple o no se sabe)."""
    if floor is None:
        return ""
    fz, fmin = floor
    free = z - h / 2 - fz
    if free + 1e-6 >= fmin:
        return ""
    return (f"✗ Bajo el conducto quedan {free / 1000:.2f} m libres (alto supuesto {h:.0f} mm); mínimo "
            f"{fmin / 1000:.2f} m (CTE DB-SUA 2, 1.1): sube el eje o aplánalo.")
