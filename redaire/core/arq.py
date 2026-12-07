# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconocer la arquitectura de un plano (DXF, DWG o PDF ya leído en :class:`core.dxf.Drawing`).

Todo lo de aquí es una PROPUESTA para que el técnico la confirme («Acompaña siempre al técnico»): cada estudio
nombra sus capas a su manera, así que nada se da por bueno en silencio.

1. :func:`classify_layers`: qué es cada capa (muros, pilares, puertas, ventanas, rótulos de locales, plazas,
   coches, mobiliario, cotas u otros), por el nombre de la capa (español e inglés, AIA «A-WALL»…) y, si el nombre
   no dice nada, por lo que contiene (rótulos de locales, rayas de plazas, bloques de coche, arcos de puerta).
2. :func:`region_at`: el recinto cerrado que rodea un punto (pinchar dentro de un local), sacado de las líneas
   de muros, pilares, puertas y ventanas. Las puertas abiertas (arco + hoja) se cierran por la línea de la
   puerta cerrada. Devuelve el contorno, su área y las islas que quedan dentro (pilares, patinillos).
3. :func:`count_parking`: plazas de aparcamiento por tres vías (bloques de coche o plaza, rectángulos con
   tamaño de plaza y rayas de separación paralelas), cada una con sus posiciones, y las distintas sin repetir.
4. :func:`room_labels`: rótulos de locales de vivienda (DORMITORIO, SALÓN, COCINA, BAÑO…) con el tipo de
   ``core.viviendas.KINDS`` y la superficie escrita al lado (S = 12,35 m²), si la hay.

Medidas de reconocimiento (no son exigencias, solo para encontrar cosas en el dibujo; criterio RedAire):
coche o plaza 1,5-3,6 × 3,5-6,0 m, rayas de 4,0-6,0 m separadas 2,0-3,6 m, de moto 0,7-1,6 × 1,6-2,8 m; arco de puerta de radio 0,45-1,4 m y
45-120°; holgura de dibujo 30 mm (líneas que casi se tocan se unen).

Python puro, sin FreeCAD.
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

Pt = Tuple[float, float]
Seg = Tuple[Pt, Pt]

# ------------------------------------------------------------------ roles de capa
ROLES: Dict[str, str] = {
    "muros": "Muros y tabiques",
    "estructura": "Pilares y estructura",
    "puertas": "Puertas",
    "ventanas": "Ventanas y carpintería",
    "textos": "Rótulos de locales",
    "superficies": "Contornos de superficie útil",
    "plazas": "Plazas de aparcamiento",
    "coches": "Coches (bloques)",
    "mobiliario": "Mobiliario y aparatos",
    "cotas": "Cotas",
    "otros": "Otros (no se usa)",
}
#: capas que cierran los recintos al pinchar dentro
BOUNDARY = ("muros", "estructura", "puertas", "ventanas", "superficies")

#: palabras del nombre de la capa (sin tildes, en mayúsculas) → rol. Se mira cada palabra (separadas por
#: guion, punto, espacio…) por su comienzo; el orden importa (la primera que encaja manda).
NAME_RULES: List[Tuple[str, Tuple[str, ...]]] = [
    ("cotas", ("COTA", "ACOT", "DIM", "DIMS", "DIMENSION")),
    ("textos", ("TEXT", "ROTUL", "NOMBRE", "ESTANCIA", "LOCALES", "ROOM", "IDEN", "ANNO",
                "TXT", "TEXTO")),
    ("superficies", ("SUPUTIL", "SUPERF", "SUP", "AREA", "AREAS", "SUPERFICIE", "SPACE", "RECINTO")),
    ("plazas", ("PLAZA", "APARC", "PARKING", "ESTACIONAM", "STALL", "BAND", "MARCA", "SENALIZ", "PINTURA")),
    ("coches", ("COCHE", "VEHIC", "AUTOMOV", "TURISMO", "CARS", "CAR", "AUTO", "MOTO")),
    ("estructura", ("PILAR", "COLUM", "COLS", "ESTRUC", "STRUCT", "HORMIG", "SOPORT", "PANTALLA")),
    ("puertas", ("PUERTA", "DOOR", "PTA", "PTAS", "DOORS")),
    ("ventanas", ("VENTAN", "WINDOW", "GLAZ", "CARPINT", "VIDRI", "ACRIST", "HUECO")),
    ("mobiliario", ("MOBIL", "FURN", "SANIT", "EQUIP", "APARAT", "MUEBLE", "FFE", "ELECTRO", "AMUEBL")),
    ("muros", ("MURO", "WALL", "TABIQ", "CERRAM", "FACHAD", "FABRIC", "LADRIL", "PARTIC", "PARAM", "DIVIS",
               "MAMPAR", "TRASDOS", "PLADUR", "CERR")),
]
#: palabras que solo valen enteras (CAR no es CARPINTERIA, DIM no es DIMMER…)
WHOLE = {"CAR", "CARS", "AUTO", "DIM", "DIMS", "PTA", "PTAS", "TXT", "CERR", "BAND", "AREA", "AREAS", "IDEN", "COLS",
         "MOTO", "FFE", "ANNO", "SUP"}
#: capas típicas del «0» y de ejes: no dicen nada
ROLE_EXACT = {"0": "otros", "DEFPOINTS": "otros"}


def norm(s: str) -> str:
    """Mayúsculas y sin tildes (Ñ → N), para comparar nombres y rótulos."""
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).upper()


def _words(name: str) -> List[str]:
    return [w for w in re.split(r"[^A-Z0-9]+", norm(name)) if w]


def role_by_name(name: str) -> Optional[str]:
    """Rol que sugiere el nombre de la capa, o None."""
    n = norm(name).strip()
    if n in ROLE_EXACT:
        return ROLE_EXACT[n]
    words = _words(name)
    for role, keys in NAME_RULES:
        for w in words:
            for k in keys:
                if k in WHOLE:
                    if w == k:
                        return role          # palabras cortas: enteras (CAR no es CARPINTERIA)
                elif w.startswith(k):
                    return role
    return None


def name_says(name: str, roles: Sequence[str]) -> bool:
    """¿Alguna palabra del nombre (capa o bloque) es de uno de esos roles? (APA_Plazas_Coche → plazas)."""
    words = _words(name)
    for role, keys in NAME_RULES:
        if role not in roles:
            continue
        for w in words:
            for k in keys:
                if (w == k) if k in WHOLE else w.startswith(k):
                    return True
    return False


@dataclass
class LayerGuess:
    """Rol propuesto para una capa, con el porqué (se enseña al técnico)."""
    layer: str
    role: str
    why: str
    n_lines: int = 0
    n_texts: int = 0
    n_blocks: int = 0


def classify_layers(d, remembered: Optional[Dict[str, str]] = None) -> List[LayerGuess]:
    """Propone el rol de cada capa del dibujo ``d``. ``remembered``: {capa: rol} que el técnico ya eligió otras
    veces (manda sobre todo lo demás)."""
    remembered = remembered or {}
    names = set(d.layers) | {t.layer for t in d.texts} | {i.layer for i in d.inserts}
    room_hits: Dict[str, int] = {}
    texts_by: Dict[str, int] = {}
    for t in d.texts:
        texts_by[t.layer] = texts_by.get(t.layer, 0) + 1
        if room_kind(t.text):
            room_hits[t.layer] = room_hits.get(t.layer, 0) + 1
    blocks_by: Dict[str, int] = {}
    car_blocks: Dict[str, int] = {}
    for b in d.inserts:
        blocks_by[b.layer] = blocks_by.get(b.layer, 0) + 1
        if _car_sized(b.size) or name_says(b.name, ("coches", "plazas")):
            car_blocks[b.layer] = car_blocks.get(b.layer, 0) + 1
    out = []
    for name in sorted(names):
        pls = d.layers.get(name, [])
        g = LayerGuess(name, "otros", "no se ha reconocido: elige qué es si hace falta", len(pls),
                       texts_by.get(name, 0), blocks_by.get(name, 0))
        if name in remembered and remembered[name] in ROLES:
            g.role, g.why = remembered[name], "elegido por ti en otro plano"
        elif role_by_name(name):
            g.role, g.why = role_by_name(name), "por el nombre de la capa"
        elif room_hits.get(name, 0) >= 2 and room_hits[name] >= 0.3 * texts_by.get(name, 1):
            g.role, g.why = "textos", f"tiene {room_hits[name]} rótulos de locales"
        elif car_blocks.get(name, 0) >= 3:
            g.role, g.why = "coches", f"tiene {car_blocks[name]} bloques con tamaño de coche o plaza"
        elif pls and len(_stripe_gaps(_segments(pls))[0]) >= 6:
            g.role, g.why = "plazas", "tiene rayas paralelas con separación de plaza"
        elif pls and sum(1 for pl in pls if _door_arc(pl)) >= 2 and sum(1 for pl in pls if _door_arc(pl)) >= 0.2 * len(pls):
            g.role, g.why = "puertas", "tiene arcos de apertura de puerta"
        out.append(g)
    return out


def roles_dict(guesses: Iterable[LayerGuess]) -> Dict[str, str]:
    return {g.layer: g.role for g in guesses}


def boundary_layers(d, roles: Dict[str, str]) -> Tuple[List[str], str]:
    """Capas que cierran los recintos y una frase que lo explica. Si ninguna capa es de muros, pilares, puertas
    o ventanas (p. ej. un PDF o un DXF de una sola capa), todas salvo rótulos, cotas, plazas, coches y mobiliario."""
    keep = [n for n in d.layers if roles.get(n) in BOUNDARY]
    if keep:
        return sorted(keep), "capas " + ", ".join(sorted(keep))
    skip = ("textos", "cotas", "plazas", "coches", "mobiliario", "superficies")
    keep = [n for n in d.layers if roles.get(n) not in skip]
    return sorted(keep), ("no hay capas de muros reconocidas: se usan todas las líneas salvo rótulos, cotas, "
                          "plazas, coches y mobiliario")


# ------------------------------------------------------------------ geometría básica
def polygon_area(poly: Sequence[Pt]) -> float:
    """Área con signo (positiva si va en sentido antihorario)."""
    n = len(poly)
    return sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1] for i in range(n)) / 2.0


def point_in_polygon(p: Pt, poly: Sequence[Pt]) -> bool:
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xc = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xc > x:
                inside = not inside
    return inside


def _segments(polylines: Iterable[Sequence[Pt]]) -> List[Seg]:
    out = []
    for pl in polylines:
        for a, b in zip(pl, pl[1:]):
            if abs(a[0] - b[0]) + abs(a[1] - b[1]) > 1e-6:
                out.append((tuple(a), tuple(b)))
    return out


def _dist(a: Pt, b: Pt) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _circumcenter(a: Pt, b: Pt, c: Pt) -> Optional[Pt]:
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-9:
        return None
    ux = ((a[0] ** 2 + a[1] ** 2) * (b[1] - c[1]) + (b[0] ** 2 + b[1] ** 2) * (c[1] - a[1])
          + (c[0] ** 2 + c[1] ** 2) * (a[1] - b[1])) / d
    uy = ((a[0] ** 2 + a[1] ** 2) * (c[0] - b[0]) + (b[0] ** 2 + b[1] ** 2) * (a[0] - c[0])
          + (c[0] ** 2 + c[1] ** 2) * (b[0] - a[0])) / d
    return (ux, uy)


DOOR_R = (450.0, 1400.0)      # radio del arco de una puerta (mm), reconocimiento
DOOR_SWEEP = (45.0, 120.0)    # grados
GAP_MM = 30.0                 # líneas que casi se tocan (mm)


def _door_arc(pl: Sequence[Pt]) -> Optional[Tuple[Pt, float]]:
    """(centro, radio) si la polilínea es un arco con forma de apertura de puerta; si no, None."""
    if len(pl) < 3 or _dist(pl[0], pl[-1]) < 1.0:
        return None
    c = _circumcenter(pl[0], pl[len(pl) // 2], pl[-1])
    if c is None:
        return None
    r = _dist(c, pl[0])
    if not DOOR_R[0] <= r <= DOOR_R[1]:
        return None
    if any(abs(_dist(c, p) - r) > 0.02 * r for p in pl):
        return None
    a0 = math.atan2(pl[0][1] - c[1], pl[0][0] - c[0])
    a1 = math.atan2(pl[-1][1] - c[1], pl[-1][0] - c[0])
    sweep = abs(math.degrees((a1 - a0 + math.pi) % (2 * math.pi) - math.pi))
    if not DOOR_SWEEP[0] <= sweep <= DOOR_SWEEP[1]:
        return None
    return c, r


def close_doors(polylines: Sequence[Sequence[Pt]]) -> Tuple[List[Seg], int]:
    """Segmentos de las polilíneas con cada arco de puerta cambiado por la línea de la puerta cerrada (de la
    bisagra al extremo del arco que no toca la hoja abierta; si no se sabe, los dos radios). Devuelve
    (segmentos, puertas cerradas)."""
    straight = [pl for pl in polylines if not _door_arc(pl)]
    segs = _segments(straight)
    n = 0
    for pl in polylines:
        arc = _door_arc(pl)
        if not arc:
            continue
        c, r = arc
        n += 1
        ends = [tuple(pl[0]), tuple(pl[-1])]
        leaf = []
        for e in ends:                       # ¿hay una hoja (línea de largo ≈ r) de la bisagra a este extremo?
            hit = any(abs(_dist(a, b) - r) < 0.1 * r and
                      ((_dist(a, c) < 3 * GAP_MM and _dist(b, e) < 3 * GAP_MM + 0.15 * r) or
                       (_dist(b, c) < 3 * GAP_MM and _dist(a, e) < 3 * GAP_MM + 0.15 * r)) for a, b in segs)
            leaf.append(hit)
        if leaf[0] != leaf[1]:
            closed_end = ends[1] if leaf[0] else ends[0]
            segs.append((tuple(c), closed_end))
        else:
            segs += [(tuple(c), ends[0]), (tuple(c), ends[1])]
    return segs, n


# ------------------------------------------------------------------ recintos (pinchar dentro)
class _Nodes:
    """Nudos con fusión de puntos a menos de ``tol``."""

    def __init__(self, tol: float):
        self.tol = tol
        self.pts: List[Pt] = []
        self.grid: Dict[Tuple[int, int], List[int]] = {}

    def id(self, p: Pt) -> int:
        k = (int(math.floor(p[0] / self.tol)), int(math.floor(p[1] / self.tol)))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for i in self.grid.get((k[0] + dx, k[1] + dy), ()):
                    if _dist(self.pts[i], p) <= self.tol:
                        return i
        self.pts.append((float(p[0]), float(p[1])))
        self.grid.setdefault(k, []).append(len(self.pts) - 1)
        return len(self.pts) - 1


def _split(segs: List[Seg], touch: float) -> List[Seg]:
    """Parte los segmentos por sus cruces y por los extremos que tocan a otro (a menos de ``touch``)."""
    cell = 2000.0
    grid: Dict[Tuple[int, int], List[int]] = {}
    for i, (a, b) in enumerate(segs):
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        for gx in range(int(math.floor((x0 - touch) / cell)), int(math.floor((x1 + touch) / cell)) + 1):
            for gy in range(int(math.floor((y0 - touch) / cell)), int(math.floor((y1 + touch) / cell)) + 1):
                grid.setdefault((gx, gy), []).append(i)
    cuts: List[List[float]] = [[0.0, 1.0] for _ in segs]
    seen = set()
    for ids in grid.values():
        for ii in range(len(ids)):
            for jj in range(ii + 1, len(ids)):
                i, j = ids[ii], ids[jj]
                key = (i, j) if i < j else (j, i)
                if key in seen:
                    continue
                seen.add(key)
                _cut_pair(segs, i, j, cuts, touch)
    out = []
    for (a, b), ts in zip(segs, cuts):
        ts = sorted(set(round(t, 9) for t in ts))
        for t0, t1 in zip(ts, ts[1:]):
            if t1 - t0 < 1e-9:
                continue
            p = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
            q = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
            out.append((p, q))
    return out


def _proj(p: Pt, a: Pt, b: Pt) -> Tuple[float, float]:
    """(t, distancia) de p sobre el segmento ab (t entre 0 y 1)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 < 1e-12:
        return 0.0, _dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return t, _dist(p, (a[0] + t * dx, a[1] + t * dy))


def _cut_pair(segs, i, j, cuts, touch) -> None:
    (a, b), (c, d) = segs[i], segs[j]
    r = (b[0] - a[0], b[1] - a[1])
    s = (d[0] - c[0], d[1] - c[1])
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) > 1e-9:
        t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den
        u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
        if 0.0 < t < 1.0 and 0.0 < u < 1.0:
            cuts[i].append(t)
            cuts[j].append(u)
    # extremos que tocan (o casi) al otro segmento: T, solapes y huecos de dibujo
    for p, k, (e0, e1) in ((c, i, (a, b)), (d, i, (a, b)), (a, j, (c, d)), (b, j, (c, d))):
        t, dd = _proj(p, e0, e1)
        if dd <= touch and 0.0 < t < 1.0:
            cuts[k].append(t)


@dataclass
class Region:
    """Recinto encontrado: contorno (antihorario), área bruta (m²), islas dentro (pilares…) y su área."""
    outline: List[Pt]
    area_m2: float
    holes: List[List[Pt]] = field(default_factory=list)
    holes_m2: float = 0.0
    doors_closed: int = 0
    note: str = ""

    @property
    def net_m2(self) -> float:
        return self.area_m2 - self.holes_m2


def _graph(segs: List[Seg], tol: float):
    nodes = _Nodes(tol)
    adj: Dict[int, set] = {}
    for a, b in segs:
        i, j = nodes.id(a), nodes.id(b)
        if i == j:
            continue
        adj.setdefault(i, set()).add(j)
        adj.setdefault(j, set()).add(i)
    # quitar ramas sueltas (hojas de puerta, rayas que no cierran nada)
    stack = [n for n, v in adj.items() if len(v) <= 1]
    while stack:
        n = stack.pop()
        if n not in adj or len(adj[n]) > 1:
            continue
        for m in adj.pop(n):
            if m in adj:
                adj[m].discard(n)
                if len(adj[m]) <= 1:
                    stack.append(m)
    return nodes.pts, adj


def _faces(pts: List[Pt], adj: Dict[int, set]) -> List[List[int]]:
    """Caras del grafo plano (cada una a la izquierda de sus aristas)."""
    order = {}
    for n, nb in adj.items():
        order[n] = sorted(nb, key=lambda m: math.atan2(pts[m][1] - pts[n][1], pts[m][0] - pts[n][0]))
    used = set()
    faces = []
    for u in adj:
        for v in adj[u]:
            if (u, v) in used:
                continue
            face = []
            a, b = u, v
            for _ in range(200000):
                if (a, b) in used:
                    break
                used.add((a, b))
                face.append(a)
                lst = order[b]
                k = lst.index(a)
                c = lst[k - 1]                   # la siguiente en sentido horario desde la vuelta
                a, b = b, c
            faces.append(face)
    return faces


def _components(adj) -> Dict[int, int]:
    comp = {}
    c = 0
    for n in adj:
        if n in comp:
            continue
        stack = [n]
        comp[n] = c
        while stack:
            x = stack.pop()
            for y in adj[x]:
                if y not in comp:
                    comp[y] = c
                    stack.append(y)
        c += 1
    return comp


def _simplify(poly: List[Pt], tol: float = 5.0) -> List[Pt]:
    """Quita vértices alineados (a menos de ``tol`` mm de la recta de sus vecinos)."""
    out = list(poly)
    changed = True
    while changed and len(out) > 3:
        changed = False
        for i in range(len(out)):
            a, b, c = out[i - 1], out[i], out[(i + 1) % len(out)]
            if _proj(b, a, c)[1] <= tol:
                del out[i]
                changed = True
                break
    return out


def region_at(polylines: Sequence[Sequence[Pt]], p: Pt, window: float = 30000.0, max_window: float = 400000.0,
              tol: float = GAP_MM) -> Optional[Region]:
    """Recinto cerrado más pequeño que contiene ``p``, de las polilíneas dadas (las de las capas de muros,
    pilares, puertas y ventanas). Busca primero en un cuadro de ``window`` mm alrededor del punto y lo agranda
    si el recinto toca el borde. None si el punto no queda encerrado."""
    allsegs, ndoors = close_doors(polylines)
    if not allsegs:
        return None
    xs = [c for s in allsegs for c in (s[0][0], s[1][0])]
    ys = [c for s in allsegs for c in (s[0][1], s[1][1])]
    full = max(max(xs) - min(xs), max(ys) - min(ys)) + 2000.0
    w = window
    while True:
        h = w / 2.0
        box = (p[0] - h, p[1] - h, p[0] + h, p[1] + h)
        segs = [s for s in allsegs if not (max(s[0][0], s[1][0]) < box[0] or min(s[0][0], s[1][0]) > box[2]
                                           or max(s[0][1], s[1][1]) < box[1] or min(s[0][1], s[1][1]) > box[3])]
        frame = [((box[0], box[1]), (box[2], box[1])), ((box[2], box[1]), (box[2], box[3])),
                 ((box[2], box[3]), (box[0], box[3])), ((box[0], box[3]), (box[0], box[1]))]
        reg, touches = _region_in(segs + frame, p, box, tol)
        if reg is not None and not touches:
            reg.doors_closed = ndoors
            return reg
        if w >= min(max_window, full * 2):
            return None
        w *= 2.0


def _region_in(segs, p, box, tol):
    pts, adj = _graph(_split(segs, tol), tol)
    if not adj:
        return None, False
    faces = _faces(pts, adj)
    best, best_a = None, None
    for f in faces:
        poly = [pts[i] for i in f]
        a = polygon_area(poly)
        if a <= 0 or len(poly) < 3:
            continue
        if point_in_polygon(p, poly) and (best_a is None or a < best_a):
            best, best_a = f, a
    if best is None:
        return None, False
    eps = 1.0
    touches = any(abs(pts[i][0] - box[0]) < eps or abs(pts[i][0] - box[2]) < eps or abs(pts[i][1] - box[1]) < eps
                  or abs(pts[i][1] - box[3]) < eps for i in best)
    outline = [pts[i] for i in best]
    comp = _components(adj)
    mine = comp[best[0]]
    holes = []
    seen = set()
    for f in faces:
        c = comp[f[0]]
        if c == mine or c in seen:
            continue
        poly = [pts[i] for i in f]
        a = polygon_area(poly)
        if a >= 0:
            continue                       # contorno exterior de la isla: la cara de fuera va en sentido horario
        if all(point_in_polygon(q, outline) for q in poly):
            seen.add(c)
            holes.append(list(reversed(poly)))
    reg = Region(_simplify(outline), best_a / 1e6, [_simplify(h) for h in holes],
                 sum(abs(polygon_area(h)) for h in holes) / 1e6)
    return reg, touches


def polyline_at(polylines: Sequence[Sequence[Pt]], p: Pt, tol: float = 300.0,
                min_area_mm2: float = 1.0e6) -> Optional[Region]:
    """Polilínea CERRADA del plano elegida con un clic: la que tiene un lado a menos de ``tol`` del punto (la
    más cercana) o, si no, la más pequeña que lo contiene. Solo las de al menos ``min_area_mm2``. None si no hay."""
    best, best_key = None, None
    for pl in polylines:
        if len(pl) < 4 or _dist(pl[0], pl[-1]) > 1.0:
            continue
        poly = list(pl[:-1])
        a = abs(polygon_area(poly))
        if a < min_area_mm2:
            continue
        d = min(_proj(p, x, y)[1] for x, y in zip(pl, pl[1:]))
        inside = point_in_polygon(p, poly)
        if d <= tol:
            key = (0, d, a)
        elif inside:
            key = (1, a, 0)
        else:
            continue
        if best_key is None or key < best_key:
            best, best_key = poly, key
    if best is None:
        return None
    if polygon_area(best) < 0:
        best = list(reversed(best))
    return Region(_simplify(best, 1.0), abs(polygon_area(best)) / 1e6, note="polilínea del plano")


# ------------------------------------------------------------------ plazas de aparcamiento
CAR = ((3500.0, 6000.0), (1500.0, 3600.0))     # coche (≈ 4,4 × 1,8) o plaza (≈ 4,5 × 2,25): largo, ancho (mm)
MOTO = ((1600.0, 2800.0), (700.0, 1600.0))
STRIPE = (4000.0, 6000.0)                       # largo de la raya de separación entre plazas
STRIPE_GAP = (2000.0, 3600.0)                   # separación entre rayas = ancho de plaza
SAME_PLAZA = 1500.0                             # dos hallazgos a menos de esto son la misma plaza


def _car_sized(size: Tuple[float, float]) -> bool:
    return CAR[0][0] <= size[0] <= CAR[0][1] and CAR[1][0] <= size[1] <= CAR[1][1]


def _moto_sized(size: Tuple[float, float]) -> bool:
    return MOTO[0][0] <= size[0] <= MOTO[0][1] and MOTO[1][0] <= size[1] <= MOTO[1][1]


def _rect(pl: Sequence[Pt]) -> Optional[Tuple[Pt, Tuple[float, float]]]:
    """(centro, (largo, ancho)) si la polilínea es un rectángulo cerrado; si no, None."""
    pts = list(pl)
    if len(pts) >= 2 and _dist(pts[0], pts[-1]) < 1.0:
        pts = pts[:-1]
    if len(pts) != 4 or _dist(pl[0], pl[-1]) > 1.0:
        return None
    for i in range(4):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % 4]
        u = (a[0] - b[0], a[1] - b[1])
        v = (c[0] - b[0], c[1] - b[1])
        nu, nv = math.hypot(*u), math.hypot(*v)
        if nu < 1 or nv < 1 or abs(u[0] * v[0] + u[1] * v[1]) / (nu * nv) > 0.03:
            return None
    s1, s2 = _dist(pts[0], pts[1]), _dist(pts[1], pts[2])
    cx = sum(p[0] for p in pts) / 4
    cy = sum(p[1] for p in pts) / 4
    return (cx, cy), (max(s1, s2), min(s1, s2))


MERGE_GAP = 600.0             # trozos de una misma raya cortados por un número o un hueco (mm), reconocimiento
CLOSE_TOL = 300.0             # la línea de fondo de una plaza, a menos de esto del final de las rayas (mm)


def _merge_collinear(segs: List[Seg], gap: float = MERGE_GAP) -> List[Seg]:
    """Une los trozos alineados de una misma recta separados menos de ``gap`` (rayas cortadas por el número
    de la plaza)."""
    groups: Dict[Tuple[int, int], list] = {}
    for a, b in segs:
        ang = math.atan2(b[1] - a[1], b[0] - a[0]) % math.pi
        ux, uy = math.cos(ang), math.sin(ang)
        off = -a[0] * uy + a[1] * ux
        s0, s1 = sorted((a[0] * ux + a[1] * uy, b[0] * ux + b[1] * uy))
        groups.setdefault((int(round(math.degrees(ang) * 2)) % 360, int(round(off / 10.0))), []).append(
            (s0, s1, ang, off))
    out = []
    for items in groups.values():
        items.sort()
        cur = list(items[0])
        for it in items[1:]:
            if it[0] - cur[1] <= gap:
                cur[1] = max(cur[1], it[1])
            else:
                out.append(cur)
                cur = list(it)
        out.append(cur)
    res = []
    for s0, s1, ang, off in out:
        ux, uy = math.cos(ang), math.sin(ang)
        nx, ny = -uy, ux
        res.append(((s0 * ux + off * nx, s0 * uy + off * ny), (s1 * ux + off * nx, s1 * uy + off * ny)))
    return res


def _stripe_gaps(segs: List[Seg]) -> Tuple[List[Pt], List[Pt]]:
    """Plazas entre rayas paralelas de largo de plaza: (centros de plazas de coche, de moto).

    Si el plano dibuja cada plaza cerrada (línea de fondo o de frente entre sus dos rayas), como hacen la
    mayoría de los planos con plazas numeradas, solo cuentan los huecos cerrados así: el pasillo entre dos
    plazas sueltas no es una plaza. Si casi ninguna lo está (rayas pintadas solas), cuentan todos."""
    raw = segs
    segs = _merge_collinear(segs)
    lines = []
    for a, b in segs:
        L = _dist(a, b)
        if STRIPE[0] <= L <= STRIPE[1] or MOTO[0][0] <= L <= MOTO[0][1]:
            ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180.0
            lines.append((ang, a, b, L))
    cand = []                                          # (centro, coche, cerrada)
    groups: Dict[int, list] = {}
    for ln in lines:
        groups.setdefault(int(round(ln[0])) % 180, []).append(ln)
    short = [(a, b) for a, b in raw if 500.0 <= _dist(a, b) <= STRIPE_GAP[1] + 600.0]
    done = set()
    for key in sorted(groups):
        if key in done:
            continue
        grp = groups.get(key, []) + groups.get((key + 1) % 180, []) + groups.get((key - 1) % 180, [])
        done |= {key, (key + 1) % 180, (key - 1) % 180}
        ang = math.radians(key)
        ux, uy = math.cos(ang), math.sin(ang)          # dirección de las rayas
        nx, ny = -uy, ux                               # normal: hacia donde van las plazas en fila
        items = []
        for _, a, b, L in grp:
            s0 = a[0] * ux + a[1] * uy
            s1 = b[0] * ux + b[1] * uy
            n = ((a[0] + b[0]) / 2) * nx + ((a[1] + b[1]) / 2) * ny
            items.append((n, min(s0, s1), max(s0, s1), L))
        items.sort()
        # líneas cortas casi perpendiculares a las rayas (fondos y frentes de plaza), en coordenadas (s, n)
        perp = []
        for a, b in short:
            d = (b[0] - a[0], b[1] - a[1])
            L = math.hypot(*d)
            if abs(d[0] * ux + d[1] * uy) / L < 0.09:
                sa = (a[0] + b[0]) / 2 * ux + (a[1] + b[1]) / 2 * uy
                na, nb = sorted((a[0] * nx + a[1] * ny, b[0] * nx + b[1] * ny))
                perp.append((sa, na, nb))
        rows: List[list] = []
        for it in items:
            for row in rows:
                r0, r1 = row[0][1], row[0][2]
                ov = min(r1, it[2]) - max(r0, it[1])
                if ov >= 0.8 * min(r1 - r0, it[2] - it[1]) and abs((r1 - r0) - (it[2] - it[1])) < 800:
                    row.append(it)
                    break
            else:
                rows.append([it])
        for row in rows:
            row.sort()
            for p, q in zip(row, row[1:]):
                gap = q[0] - p[0]
                L = (p[3] + q[3]) / 2
                lo, hi = max(p[1], q[1]), min(p[2], q[2])
                s_mid = (lo + hi) / 2
                n_mid = (p[0] + q[0]) / 2
                c = (s_mid * ux + n_mid * nx, s_mid * uy + n_mid * ny)
                car = STRIPE[0] <= L <= STRIPE[1] and STRIPE_GAP[0] <= gap <= STRIPE_GAP[1]
                moto = MOTO[0][0] <= L <= MOTO[0][1] and MOTO[1][0] <= gap <= MOTO[1][1]
                if not (car or moto):
                    continue
                closed = any((abs(sa - lo) <= CLOSE_TOL or abs(sa - hi) <= CLOSE_TOL)
                             and min(nb, q[0]) - max(na, p[0]) >= 0.8 * gap for sa, na, nb in perp)
                cand.append((c, car, closed))
    strict = cand and sum(1 for c in cand if c[2]) >= 0.5 * len(cand)
    cars = [c for c, car, cl in cand if car and (cl or not strict)]
    motos = [c for c, car, cl in cand if not car and (cl or not strict)]
    return cars, motos


def _rect_faces(segs: List[Seg]) -> Tuple[List[Pt], List[Pt]]:
    """Plazas dibujadas como recintos cerrados con líneas sueltas (cada lado una línea, a veces cortada por el
    número): caras del dibujo con forma de rectángulo de plaza. (coches, motos)."""
    segs = _merge_collinear(segs)
    if not segs or len(segs) > 60000:
        return [], []
    pts, adj = _graph(_split(segs, GAP_MM), GAP_MM)
    cars, motos = [], []
    for f in _faces(pts, adj):
        poly = [pts[i] for i in f]
        if polygon_area(poly) <= 0:
            continue
        poly = _simplify(poly, 20.0)
        r = _rect(poly + [poly[0]]) if len(poly) == 4 else None
        if not r:
            continue
        if _car_sized(r[1]):
            cars.append(r[0])
        elif _moto_sized(r[1]):
            motos.append(r[0])
    return cars, motos


def _dedupe(pts: List[Pt], d: float = SAME_PLAZA) -> List[Pt]:
    out: List[Pt] = []
    for p in pts:
        if all(_dist(p, q) > d for q in out):
            out.append(p)
    return out


@dataclass
class ParkingCount:
    """Plazas encontradas por cada vía y las distintas (sin repetir la misma plaza)."""
    blocks: List[Pt] = field(default_factory=list)
    rects: List[Pt] = field(default_factory=list)
    stripes: List[Pt] = field(default_factory=list)
    numbers: List[str] = field(default_factory=list)
    motos: List[Pt] = field(default_factory=list)
    plazas: List[Pt] = field(default_factory=list)
    layers: List[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = [f"bloques de coche o plaza: {len(self.blocks)}", f"rectángulos de plaza: {len(self.rects)}",
                 f"huecos entre rayas: {len(self.stripes)}"]
        if self.numbers:
            parts.append(f"números de plaza escritos: {len(self.numbers)}")
        return " · ".join(parts)


def _inside_any(p: Pt, polys) -> bool:
    return not polys or any(point_in_polygon(p, pl) for pl in polys)


def count_parking(d, roles: Dict[str, str], within: Optional[Sequence[Sequence[Pt]]] = None) -> ParkingCount:
    """Plazas del dibujo ``d`` (coordenadas del DXF, mm). ``within``: contornos (zonas de garaje) donde contar;
    vacío = todo el plano. Las rayas y rectángulos se buscan en las capas de plazas; si no hay ninguna, en todas
    salvo muros, pilares, puertas, ventanas, cotas y rótulos."""
    within = [list(w) for w in (within or []) if len(w) >= 3]
    res = ParkingCount()
    plaza_layers = [n for n in d.layers if roles.get(n) == "plazas"]
    if not plaza_layers:
        skip = ("muros", "estructura", "puertas", "ventanas", "cotas", "textos", "mobiliario")
        plaza_layers = [n for n in d.layers if roles.get(n) not in skip]
    res.layers = sorted(plaza_layers)
    named_any = any(name_says(b.name, ("coches", "plazas")) and _car_sized(b.size) for b in d.inserts)
    for b in d.inserts:
        named = name_says(b.name, ("coches", "plazas"))
        c = ((b.box[0] + b.box[2]) / 2, (b.box[1] + b.box[3]) / 2)
        if not _inside_any(c, within):
            continue
        # si hay bloques llamados «plaza» o «coche», solo esos (no los de ancho de calle, radio de giro…);
        # si no, los de tamaño de coche de las capas de coches o plazas
        ok = named if named_any else roles.get(b.layer) in ("coches", "plazas")
        if ok and _car_sized(b.size):
            res.blocks.append(c)
        elif ok and _moto_sized(b.size):
            res.motos.append(c)
    res.blocks = _dedupe(res.blocks)
    pls = [pl for n in plaza_layers for pl in d.layers.get(n, [])]
    for pl in pls:
        r = _rect(pl)
        if r and _inside_any(r[0], within):
            if _car_sized(r[1]):
                res.rects.append(r[0])
            elif _moto_sized(r[1]):
                res.motos.append(r[0])
    segs = _segments(pls)
    if within:
        xs = [p[0] for w in within for p in w]
        ys = [p[1] for w in within for p in w]
        bx = (min(xs), min(ys), max(xs), max(ys))
        segs = [sg for sg in segs if all(bx[0] <= q[0] <= bx[2] and bx[1] <= q[1] <= bx[3] for q in sg)]
    fc, fm = _rect_faces(segs)
    res.rects += [c for c in fc if _inside_any(c, within)]
    res.motos += [c for c in fm if _inside_any(c, within)]
    res.rects = _dedupe(res.rects)
    cars, motos = _stripe_gaps(segs)
    res.stripes = _dedupe([c for c in cars if _inside_any(c, within)])
    res.motos = _dedupe(res.motos + [c for c in motos if _inside_any(c, within)])
    allp = _dedupe(res.blocks + res.rects + res.stripes)
    res.plazas = allp
    res.motos = [m for m in res.motos if all(_dist(m, p) > SAME_PLAZA for p in allp)]
    for t in d.texts:
        if roles.get(t.layer) in ("plazas", "coches", "textos") and re.fullmatch(r"(P[-.\s]?)?\d{1,4}", norm(t.text)):
            if _inside_any(t.pos, within) and any(_dist(t.pos, p) < 3000 for p in allp):
                res.numbers.append(t.text)
    return res


# ------------------------------------------------------------------ rótulos de locales de vivienda
#: (expresión sobre el rótulo normalizado, tipo de core.viviendas.KINDS); la primera que encaja manda
ROOM_RULES: List[Tuple[str, str]] = [
    (r"\b(TERRAZA|BALCON|SOLARIUM|PORCHE|JARDIN|PATIO|GARAJE|TRASTERO|AZOTEA)\b", ""),
    (r"\bCOCINA\b.*\b(COMEDOR|ESTAR|SALON)\b|\b(COMEDOR|ESTAR|SALON)\b.*\bCOCINA\b", "cocina_comedor"),
    (r"\b(DORMITORIO|DORM|HABITACION|HAB|BEDROOM|ALCOBA)\b.*\b(PRINCIPAL|PPAL|SUITE|MASTER|MATRIMONIO)\b|"
     r"\b(SUITE|MASTER BEDROOM)\b", "dormitorio_principal"),
    (r"\b(DORMITORIO|DORM|HABITACION|HAB|BEDROOM|ALCOBA)\b|^D\.?\s?\d$", "dormitorio"),
    (r"\b(SALON|ESTAR|COMEDOR|SALA|LIVING|ESTUDIO|DESPACHO|BIBLIOTECA)\b", "estar"),
    (r"\b(COCINA|COC|KITCHEN|OFFICE)\b", "cocina"),
    (r"\b(LAVADERO|TENDEDERO|COLADA|LAUNDRY|PLANCHA)\b", "lavadero"),
    (r"\b(BANO|BANOS|BATH|BATHROOM)\b", "bano"),
    (r"\b(ASEO|WC|TOILET|ASEOS)\b", "aseo"),
    (r"\b(PASILLO|DISTRIBUIDOR|DISTRIB|DIST|VESTIBULO|HALL|RECIBIDOR|ENTRADA|PASO|VESTIDOR)\b", "paso"),
]
_RX = [(re.compile(rx), k) for rx, k in ROOM_RULES]
#: superficie escrita: «S=12,35 m²», «Su: 12.35», «12,35 m2»
AREA_RX = re.compile(r"(?:\b(?:S|SU|S\.U|SUP|SUPERFICIE|AREA|A)\s*[.:=]?\s*(?:UTIL\s*)?[:=]?\s*)?"
                     r"(\d{1,4}(?:[.,]\d{1,2})?)\s*(M2|M\^2|M²|M 2)\b|\b(?:S|SU|S\.U|SUP|SUPERFICIE|AREA)\s*"
                     r"(?:UTIL\s*)?[.:=]\s*(\d{1,4}(?:[.,]\d{1,2})?)")
DWELLING_RX = re.compile(r"\b(VIVIENDA|VIV|TIPO|PUERTA|LETRA|UNIDAD)\b\.?\s*([A-Z0-9º°ª\-]{1,6})")


def room_kind(text: str) -> Optional[str]:
    """Tipo de local (clave de core.viviendas.KINDS) que dice el rótulo; '' si es un espacio exterior o sin
    ventilación (terraza, trastero…); None si no es un rótulo de local."""
    n = norm(text).replace("Ñ", "N")
    n = re.sub(r"[_]+", " ", n)
    for rx, k in _RX:
        if rx.search(n):
            return k
    return None


def area_in(text: str) -> Optional[float]:
    """Superficie (m²) escrita en el texto, o None."""
    n = norm(text).replace("M²", "M2")
    m = AREA_RX.search(n.replace("²", "2"))
    if not m:
        return None
    v = m.group(1) or m.group(3)
    try:
        return float(v.replace(",", "."))
    except (TypeError, ValueError):
        return None


@dataclass
class RoomLabel:
    """Rótulo de un local de vivienda en el plano."""
    text: str
    kind: str
    pos: Pt
    layer: str
    area_written: Optional[float] = None


def room_labels(d, roles: Dict[str, str], box: Optional[Tuple[float, float, float, float]] = None) -> List[RoomLabel]:
    """Rótulos de locales (tipo reconocido) dentro de ``box`` (xmin, ymin, xmax, ymax; None = todo), con la
    superficie escrita en el propio rótulo o en un texto de superficie cercano (a menos de 4 alturas o 1,5 m).
    Se leen los textos de las capas de rótulos; si no hay ninguna, todos menos los de cotas."""
    layers = {n for n, r in roles.items() if r == "textos"}
    texts = [t for t in d.texts if (t.layer in layers if layers else roles.get(t.layer) != "cotas")]
    if box:
        texts = [t for t in texts if box[0] <= t.pos[0] <= box[2] and box[1] <= t.pos[1] <= box[3]]
    labels, areas = [], []
    for t in texts:
        k = room_kind(t.text)
        a = area_in(t.text)
        if k is not None:
            labels.append(RoomLabel(t.text, k, t.pos, t.layer, a))
        elif a is not None:
            areas.append((t, a))
    for t, a in areas:                      # cada superficie suelta, al rótulo más cercano que no tenga
        reach = max(4 * (t.height or 0), 1500.0)
        cand = [lb for lb in labels if lb.area_written is None and _dist(lb.pos, t.pos) <= reach]
        if cand:
            min(cand, key=lambda lb: _dist(lb.pos, t.pos)).area_written = a
    return labels


def dwelling_names(d, box=None) -> List[str]:
    """Nombres de vivienda escritos en el plano dentro de ``box`` («VIVIENDA A», «TIPO B», «PUERTA 2»…)."""
    out = []
    for t in d.texts:
        if box and not (box[0] <= t.pos[0] <= box[2] and box[1] <= t.pos[1] <= box[3]):
            continue
        m = DWELLING_RX.search(t.text.upper())
        if m and m.group(2) not in out:
            out.append(m.group(2))
    return out
