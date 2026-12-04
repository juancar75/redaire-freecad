# SPDX-License-Identifier: GPL-3.0-or-later
"""Interferencias de los conductos con la estructura, la arquitectura, los equipos y las otras redes.

Cada elemento es una **huella en planta** (polígono) con su **franja de cotas** (z mín – z máx). Dos elementos
chocan si se solapan sus huellas y sus franjas. Es exacto para conductos horizontales y montantes (lo
habitual) y conservador en los tramos inclinados (se toma su caja).

Fuentes:
  - Conductos: los tramos calculados, con su medida (ancho en planta y alto), sin los tramos que se tocan en
    un mismo nudo de la misma red (se unen ahí por una pieza).
  - Pilares: polilíneas **cerradas** de las capas de pilares de la plantilla DXF, de suelo a techo.
  - Vigas: polilíneas de las capas de vigas, de (techo − canto) a techo; sin canto, no se comprueban.
  - Muros: líneas de las capas de muros. Cruzarlas no es interferencia, es un **paso de muro**: se listan
    con el hueco que hace falta (medida del conducto + holgura de 50 mm por lado, criterio RedAire, VERIFICAR).
  - Objetos 3D del documento (estructura de un IFC, equipos de otros oficios): su caja.

Las capas se reconocen por su nombre (PILAR, COLUMN, VIGA, BEAM, MURO, TABIQUE, WALL…) o las que se indiquen.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

Pt = Tuple[float, float]
WALL_CLEARANCE = 50.0            # mm por lado alrededor del conducto en un paso de muro (criterio RedAire)
TOUCH_TOL = 5.0                  # mm: solapes menores no cuentan (redondeos)

PILLAR_RX = re.compile(r"pilar|column|soport|estruc.*pil", re.I)
BEAM_RX = re.compile(r"viga|beam|jacena|zuncho", re.I)
WALL_RX = re.compile(r"muro|tabiq|wall|pared|cerram|fachad|partici", re.I)


@dataclass
class Item:
    """Elemento para el cruce: huella en planta (polígono) y franja de cotas."""
    kind: str                    # conducto | pilar | viga | objeto | equipo
    name: str
    poly: List[Pt]
    z0: float
    z1: float
    group: str = ""              # red (para no cruzar tramos contiguos de la misma red)
    nodes: Tuple[str, ...] = ()  # nudos del tramo
    size: str = ""
    ref: tuple = ()              # (objeto, clave) para seleccionarlo


@dataclass
class Clash:
    a: Item
    b: Item
    point: Tuple[float, float, float]
    overlap_z: float             # mm de solape en altura

    @property
    def text(self) -> str:
        what = {"pilar": "pilar", "viga": "viga", "objeto": "objeto", "equipo": "equipo",
                "conducto": "conducto"}[self.b.kind]
        return (f"{self.a.name} ({self.a.size}) choca con {what} {self.b.name}"
                f" en ({self.point[0]:.0f}, {self.point[1]:.0f}, {self.point[2]:.0f}); solape vertical "
                f"{self.overlap_z:.0f} mm")


@dataclass
class WallPass:
    duct: Item
    wall_layer: str
    point: Tuple[float, float, float]
    hole: str                    # hueco necesario (ancho x alto o Ø) con la holgura


@dataclass
class Report:
    clashes: List[Clash] = field(default_factory=list)
    walls: List[WallPass] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


# ------------------------------------------------------------------ geometría 2D
def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def seg_intersection(p1: Pt, p2: Pt, q1: Pt, q2: Pt) -> Optional[Pt]:
    """Punto de cruce de dos segmentos (None si no se cruzan)."""
    d = (p2[0] - p1[0]) * (q2[1] - q1[1]) - (p2[1] - p1[1]) * (q2[0] - q1[0])
    if abs(d) < 1e-12:
        return None
    t = ((q1[0] - p1[0]) * (q2[1] - q1[1]) - (q1[1] - p1[1]) * (q2[0] - q1[0])) / d
    u = ((q1[0] - p1[0]) * (p2[1] - p1[1]) - (q1[1] - p1[1]) * (p2[0] - p1[0])) / d
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return (p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1]))
    return None


def point_in_poly(p: Pt, poly: Sequence[Pt]) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        if (a[1] > p[1]) != (b[1] > p[1]):
            x = a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if x > p[0]:
                inside = not inside
    return inside


def _shrink(poly, d):
    """Encoge un polígono convexo d mm hacia su centro (para no contar los contactos de borde)."""
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    out = []
    for x, y in poly:
        L = math.hypot(x - cx, y - cy)
        k = max(L - d, 0.0) / L if L > 0 else 0.0
        out.append((cx + (x - cx) * k, cy + (y - cy) * k))
    return out


def polys_overlap(a: Sequence[Pt], b: Sequence[Pt]) -> Optional[Pt]:
    """Un punto del solape de dos polígonos en planta, o None."""
    a, b = _shrink(list(a), TOUCH_TOL / 2), _shrink(list(b), TOUCH_TOL / 2)
    for i in range(len(a)):
        for j in range(len(b)):
            x = seg_intersection(a[i], a[(i + 1) % len(a)], b[j], b[(j + 1) % len(b)])
            if x is not None:
                return x
    if point_in_poly(a[0], b):
        return a[0]
    if point_in_poly(b[0], a):
        return b[0]
    return None


def duct_footprint(p: Tuple[float, float, float], q: Tuple[float, float, float], width: float,
                   height: float) -> Tuple[List[Pt], float, float]:
    """Huella y franja de un tramo recto de eje p→q con su ancho y alto (mm)."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    L = math.hypot(dx, dy)
    zlo, zhi = min(p[2], q[2]), max(p[2], q[2])
    if L < 1.0:                                   # montante: la sección en planta
        w, h = width / 2, (height if height else width) / 2
        return [(p[0] - w, p[1] - h), (p[0] + w, p[1] - h), (p[0] + w, p[1] + h), (p[0] - w, p[1] + h)], zlo, zhi
    ux, uy = dx / L, dy / L
    nx, ny = -uy * width / 2, ux * width / 2
    poly = [(p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny), (q[0] - nx, q[1] - ny), (p[0] - nx, p[1] - ny)]
    hz = (height if height else width) / 2
    return poly, zlo - hz, zhi + hz


def classify_layer(name: str, pillars=(), beams=(), walls=()) -> str:
    """'pilar' | 'viga' | 'muro' | '' por el nombre de la capa (o las listas dadas)."""
    if name in pillars:
        return "pilar"
    if name in beams:
        return "viga"
    if name in walls:
        return "muro"
    if PILLAR_RX.search(name):
        return "pilar"
    if BEAM_RX.search(name):
        return "viga"
    if WALL_RX.search(name):
        return "muro"
    return ""


def closed(pl: Sequence[Pt], tol: float = 1.0) -> bool:
    return len(pl) >= 4 and math.dist(pl[0], pl[-1]) <= tol


def architecture_items(layers: Dict[str, List[List[Pt]]], floor_z: float, ceiling_z: float,
                       beam_depth: float = 0.0, pillars=(), beams=(), walls=()):
    """(pilares y vigas como Item, muros como [(capa, polilínea)]) de las capas de la plantilla."""
    items, wall_lines, notes = [], [], []
    for lay, pls in layers.items():
        k = classify_layer(lay, pillars, beams, walls)
        if k == "pilar":
            for i, pl in enumerate(pls):
                if closed(pl):
                    items.append(Item("pilar", f"{lay} #{i + 1}", list(pl[:-1]), floor_z, ceiling_z))
        elif k == "viga":
            if beam_depth <= 0:
                notes.append(f"capa {lay}: vigas sin canto en la planta (CantoVigas): no se comprueban")
                continue
            for i, pl in enumerate(pls):
                if closed(pl):
                    items.append(Item("viga", f"{lay} #{i + 1}", list(pl[:-1]), ceiling_z - beam_depth, ceiling_z))
        elif k == "muro":
            wall_lines += [(lay, pl) for pl in pls]
    return items, wall_lines, notes


def hole_text(size: str, shape: str, a: float, b: float, clearance: float = WALL_CLEARANCE) -> str:
    if shape == "circular":
        return f"Ø{a + 2 * clearance:.0f} (o {a + 2 * clearance:.0f}x{a + 2 * clearance:.0f})"
    return f"{a + 2 * clearance:.0f}x{b + 2 * clearance:.0f}"


def check(ducts: List[Item], others: List[Item], wall_lines=(), duct_dims: Optional[Dict[str, tuple]] = None,
          clearance: float = WALL_CLEARANCE) -> Report:
    """Cruza conductos con conductos y con los demás elementos; lista los pasos de muro."""
    rep = Report()
    for i, a in enumerate(ducts):
        for b in ducts[i + 1:]:
            if a.group == b.group and set(a.nodes) & set(b.nodes):
                continue                                  # contiguos: los une una pieza
            _test(rep, a, b)
        for b in others:
            if b.group and b.group == a.group:
                continue                                  # el equipo de la propia red: se conecta a ella
            _test(rep, a, b)
    for d in ducts:
        if len(d.nodes) < 2 or d.ref == ():
            continue
        dims = (duct_dims or {}).get(d.name)
        if not dims:
            continue
        (p, q, shape, w, h) = dims
        for lay, pl in wall_lines:
            for k in range(len(pl) - 1):
                x = seg_intersection((p[0], p[1]), (q[0], q[1]), pl[k], pl[k + 1])
                if x is not None:
                    z = (p[2] + q[2]) / 2
                    rep.walls.append(WallPass(d, lay, (x[0], x[1], z), hole_text(d.size, shape, w, h, clearance)))
    return rep


def _test(rep, a, b):
    lo, hi = max(a.z0, b.z0), min(a.z1, b.z1)
    if hi - lo <= TOUCH_TOL:
        return
    x = polys_overlap(a.poly, b.poly)
    if x is not None:
        rep.clashes.append(Clash(a, b, (x[0], x[1], (lo + hi) / 2), hi - lo))
