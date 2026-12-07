# SPDX-License-Identifier: GPL-3.0-or-later
"""Rejillas propuestas a lo largo de un conducto de garaje: cuántas y dónde.

El técnico pincha el conducto; RedAire propone el número de rejillas y su sitio, y el técnico lo acepta o lo
cambia (también puede seguir poniéndolas a mano con el imán). El número es el mayor de:

- **1 cada 100 m²** de la zona que sirve el conducto (CTE DB-HS HS 3 3.1.4.2-3 a). La zona del conducto es la
  parte de la zona de garaje más cercana a él que a los otros conductos del mismo circuito en la planta
  (Voronoi de puntos del eje cada ``SAMPLE_MM``: criterio RedAire).
- **Separación < 10 m** entre rejillas a lo largo del conducto (HS 3 3.1.4.2-3 b): repartidas por igual, con
  media separación en cada punta.
- **4·q**: que cada rejilla tenga una medida de catálogo con área efectiva ≥ 4·q cm² que quepa en la cara del
  conducto (tabla 4.1 del HS 3). Lo decide la función ``fits`` que da la interfaz.

Después se comprueba con el **Voronoi** de las rejillas (las propuestas y las que ya hay en la planta): si la
zona de alguna propuesta pasa de 100 m², se añade una más (hasta ``MAX_EXTRA``).

El caudal del conducto es el de la planta por la parte de superficie que sirve (criterio RedAire: misma
densidad de extracción en toda la planta).
Sin FreeCAD; unidades en mm salvo donde se dice.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import garage as gar

Pt = Tuple[float, float]
Seg = Tuple[Tuple[float, float, float], Tuple[float, float, float]]

SAMPLE_MM = 2000.0     # paso de los puntos del eje para repartir la zona entre conductos (criterio RedAire)
MAX_EXTRA = 20         # rejillas de más que puede añadir la comprobación de Voronoi
MAX_N = 200
SRC = ("CTE DB-HS HS 3 3.1.4.2-3 a y b (1 abertura cada 100 m², separación < 10 m) y tabla 4.1 (área efectiva "
       "≥ 4·q cm²); zona de cada conducto y de cada rejilla por Voronoi y caudal por superficie: criterio RedAire")


def chain(segs: Sequence[Seg], seed: int, tol: float = 1.0) -> List[int]:
    """Tramos seguidos desde ``seed`` por los nudos donde solo se juntan dos (codos, rejillas ya puestas), hasta
    una te, una punta o un montante. Devuelve los índices en orden de recorrido."""
    def key(p):
        return (round(p[0] / tol), round(p[1] / tol), round(p[2] / tol))
    at: Dict[tuple, List[int]] = {}
    for i, (a, b) in enumerate(segs):
        at.setdefault(key(a), []).append(i)
        at.setdefault(key(b), []).append(i)

    def horizontal(i):
        a, b = segs[i]
        return abs(b[2] - a[2]) < 0.5 * max(math.hypot(b[0] - a[0], b[1] - a[1]), 1.0)

    def walk(i, end):                       # end: el extremo de i por el que se sigue
        out = []
        seen = {i}
        while True:
            nb = [j for j in at.get(key(end), []) if j not in seen]
            if len(at.get(key(end), [])) != 2 or len(nb) != 1 or not horizontal(nb[0]):
                return out
            j = nb[0]
            seen.add(j)
            out.append(j)
            a, b = segs[j]
            end = b if key(a) == key(end) else a

    if not horizontal(seed):
        return [seed]
    a, b = segs[seed]
    back = walk(seed, a)
    fwd = walk(seed, b)
    return list(reversed(back)) + [seed] + fwd


def ordered_points(segs: Sequence[Seg], run: Sequence[int]) -> List[Tuple[float, float, float]]:
    """Polilínea del recorrido (vértices en orden)."""
    if not run:
        return []
    a, b = segs[run[0]]
    if len(run) > 1:
        n0, n1 = segs[run[1]]
        if min(_d(a, n0), _d(a, n1)) < min(_d(b, n0), _d(b, n1)):
            a, b = b, a
    pts = [a, b]
    for i in run[1:]:
        p, q = segs[i]
        pts.append(q if _d(p, pts[-1]) <= _d(q, pts[-1]) else p)
    return pts


def _d(p, q) -> float:
    return math.hypot(p[0] - q[0], p[1] - q[1])


def plan_length(pts) -> float:
    return sum(_d(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def point_at(pts, s: float):
    """(punto, índice del tramo, mm desde su inicio) a ``s`` mm en planta del inicio de la polilínea."""
    acc = 0.0
    for i in range(len(pts) - 1):
        L = _d(pts[i], pts[i + 1])
        if s <= acc + L or i == len(pts) - 2:
            t = 0.0 if L < 1e-9 else min(max((s - acc) / L, 0.0), 1.0)
            p = tuple(pts[i][k] + t * (pts[i + 1][k] - pts[i][k]) for k in range(3))
            return p, i, t * L
        acc += L
    return pts[-1], len(pts) - 2, 0.0


def stations(length: float, n: int) -> List[float]:
    """Posiciones (mm a lo largo) de n rejillas repartidas por igual, con media separación en las puntas."""
    return [length * (k + 0.5) / n for k in range(n)] if n > 0 else []


def along(pts, p) -> float:
    """Posición (mm a lo largo) del punto p proyectado sobre la polilínea; antes del inicio o después del final
    sale negativa o mayor que el largo (prolonga las puntas)."""
    best, acc, n = None, 0.0, len(pts) - 1
    for i in range(n):
        a, b = pts[i], pts[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        if L < 1e-9:
            continue
        t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (L * L)
        tc = min(max(t, 0.0), 1.0)
        d = math.hypot(p[0] - (a[0] + tc * dx), p[1] - (a[1] + tc * dy))
        if i == 0 and t < 0:
            tc = t
        if i == n - 1 and t > 1:
            tc = t
        if best is None or d < best[0] - 1e-6:
            best = (d, acc + tc * L)
        acc += L
    return best[1] if best else 0.0


def _inside(p, poly) -> bool:
    x, y = p
    c = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            c = not c
    return c


GRID_MM = 500.0


def area_stations(pts, region, n: int, grid: float = GRID_MM) -> List[float]:
    """Posiciones de n rejillas que se reparten la zona del conducto a partes iguales: cada una en el medio
    (a lo largo del conducto) de su parte de superficie (criterio RedAire). Las puntas de la zona más allá del
    conducto cuentan para la primera y la última."""
    ss = []
    for poly in region:
        xs, ys = [v[0] for v in poly], [v[1] for v in poly]
        x = math.floor(min(xs) / grid) * grid + grid / 2
        while x < max(xs):
            y = math.floor(min(ys) / grid) * grid + grid / 2
            while y < max(ys):
                if _inside((x, y), poly):
                    ss.append(along(pts, (x, y)))
                y += grid
            x += grid
    L = plan_length(pts)
    if not ss or n <= 0:
        return stations(L, n)
    ss.sort()
    m = len(ss)
    q = [ss[min(m - 1, int(round(k * m / n)))] if 0 < k < n else (ss[0] if k == 0 else ss[-1]) for k in range(n + 1)]
    return [min(max((q[k] + q[k + 1]) / 2, 0.0), L) for k in range(n)]


def samples(pts, step: float = SAMPLE_MM) -> List[Pt]:
    L = plan_length(pts)
    n = max(1, int(math.ceil(L / step)))
    return [point_at(pts, L * k / n)[0][:2] for k in range(n + 1)]


def run_region(run_pts, other_runs: Sequence[Sequence], box, zones=()) -> List[List[Pt]]:
    """Trozos (polígonos, mm) de la zona de garaje más cercanos a este conducto que a los demás."""
    own = samples(run_pts)
    sites = list(own)
    for o in other_runs:
        sites += samples(o)
    cells = gar.zone_cells(sites, box, zones)
    return [poly for polys in cells[:len(own)] for poly in polys if len(poly) >= 3]


def network_areas(runs: Dict[str, Sequence[Sequence]], box, zones) -> Dict[str, float]:
    """Superficie (m²) de la zona de garaje más cercana a los conductos de cada red: ``runs`` = {red: [polilíneas]}
    (criterio RedAire para repartir el caudal de la planta entre redes en automático)."""
    sites, owner = [], []
    for key, lines in runs.items():
        for ln in lines:
            for p in samples(ln):
                sites.append(p)
                owner.append(key)
    out = {k: 0.0 for k in runs}
    if not sites:
        return out
    for key, polys in zip(owner, gar.zone_cells(sites, box, zones)):
        out[key] += sum(gar.polygon_area(c) for c in polys) / 1e6
    return out


def region_area_m2(region) -> float:
    return sum(gar.polygon_area(p) for p in region) / 1e6


def grille_zones(points: Sequence[Pt], region, box) -> List[Tuple[float, float]]:
    """[(área m², distancia máx. m)] de la zona de cada rejilla (Voronoi entre ellas) dentro de ``region``."""
    out = []
    for p, cell in zip(points, gar.voronoi_cells(points, box)):
        polys = [c for c in (gar.clip_by_convex(r, cell) for r in region) if len(c) >= 3] if cell else []
        area = sum(gar.polygon_area(c) for c in polys) / 1e6
        far = max((math.hypot(v[0] - p[0], v[1] - p[1]) for c in polys for v in c), default=0.0) / 1000.0
        out.append((area, far))
    return out


@dataclass
class Layout:
    n: int
    stations: List[float]                       # mm a lo largo del conducto
    points: List[Tuple[float, float, float]]
    q_each: float                               # m³/h por rejilla
    size: str                                   # medida que cumple 4·q ("" si no hay catálogo)
    area_m2: float                              # superficie que sirve el conducto
    length_m: float
    q_duct_ls: Optional[float]
    reasons: Dict[str, int] = field(default_factory=dict)   # regla → mínimo que pide
    zones: List[Tuple[float, float]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    @property
    def max_zone(self) -> float:
        return max((a for a, _ in self.zones), default=0.0)

    def text(self) -> str:
        r = self.reasons
        parts = [f"{self.n} rejilla(s) a {self.length_m / max(self.n, 1):.1f} m".replace(".", ",")]
        if "area" in r:
            parts.append(f"1 cada 100 m² de {self.area_m2:.0f} m² → {r['area']}")
        parts.append(f"< 10 m en {self.length_m:.1f} m de conducto → {r.get('sep', 1)}".replace(".", ","))
        if "4q" in r:
            parts.append(f"4·q con {self.q_each:.0f} m³/h y {self.size or 'sin medida'} → {r['4q']}")
        if "voronoi" in r:
            parts.append(f"Voronoi (≤ 100 m² por rejilla y < 10 m entre ellas) → {r['voronoi']}")
        return "\n".join(parts + self.notes)


def propose(run_pts, q_duct_ls: Optional[float], area_m2: Optional[float], region=None, box=None,
            others: Sequence[Pt] = (), fits: Optional[Callable[[float], Optional[str]]] = None,
            n: Optional[int] = None) -> Layout:
    """Propuesta para el conducto ``run_pts``. ``q_duct_ls``: caudal que le toca (l/s); ``area_m2``: superficie
    que sirve; ``region``/``box``: su zona (para el Voronoi); ``others``: rejillas del mismo circuito ya puestas
    en la planta (fuera de este conducto); ``fits(q m³/h)`` → medida que cumple 4·q y cabe, o None.
    Con ``n`` (lo que escribe el técnico) no se busca el número: solo se comprueba."""
    L = plan_length(run_pts)
    reasons: Dict[str, int] = {}
    notes: List[str] = []
    if area_m2:
        reasons["area"] = max(1, math.ceil(area_m2 / gar.AREA_POR_ABERTURA - 1e-9))
    reasons["sep"] = int(L // gar.SEP_MAX) + 1
    n_min = max(reasons.values())
    q_m3h = q_duct_ls * 3.6 if q_duct_ls else 0.0
    size = ""
    if fits is not None and q_m3h > 0:
        k = 1
        while k <= MAX_N and fits(q_m3h / k) is None:
            k += 1
        if k > MAX_N:
            notes.append("Ninguna medida del modelo cumple 4·q en esta cara: cambia de modelo o de cara.")
            k = n_min
        reasons["4q"] = k
        n_min = max(n_min, k)

    def build(k):
        st = area_stations(run_pts, region, k) if region else stations(L, k)
        pts = [point_at(run_pts, s)[0] for s in st]
        zs = grille_zones([p[:2] for p in pts] + list(others), region, box)[:k] if region and box else []
        return st, pts, zs

    if n is None:
        k = n_min
        st, pts, zs = build(k)
        def bad(st, zs):
            gaps = [b - a for a, b in zip(st, st[1:])]
            return ((zs and max(a for a, _ in zs) > gar.AREA_POR_ABERTURA + 1e-6)
                    or any(g >= gar.SEP_MAX - 1e-6 for g in gaps))
        while bad(st, zs) and k < n_min + MAX_EXTRA:
            k += 1
            st, pts, zs = build(k)
        if k > n_min:
            reasons["voronoi"] = k
    else:
        k = max(1, int(n))
        st, pts, zs = build(k)
        if k < n_min:
            notes.append(f"Con {k} no se cumple: hacen falta {n_min}.")
    q_each = q_m3h / k if k else 0.0
    if fits is not None and q_each > 0:
        size = fits(q_each) or ""
    if zs and max(a for a, _ in zs) > gar.AREA_POR_ABERTURA + 1e-6:
        notes.append(f"Alguna rejilla tiene más de 100 m² de zona ({max(a for a, _ in zs):.0f} m²).")
    if not region:
        notes.append("Sin zona de garaje dibujada: no se comprueba con Voronoi (botón «Zona de garaje»).")
    return Layout(k, st, pts, q_each, size, area_m2 or 0.0, L / 1000.0, q_duct_ls, reasons, zs, notes)
