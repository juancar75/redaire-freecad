# SPDX-License-Identifier: GPL-3.0-or-later
"""DXF de detalle (planta y cortes) para GstarCAD/AutoCAD, sin FreeCAD.

La parte de FreeCAD (``gui/detail.py``) proyecta los sólidos del modelo en planta y los corta por
las líneas de corte que marca el usuario; aquí solo se recorta, se raya, se numera y se escribe.

Representación (criterio RedAire, la habitual en planos de climatización):

* **Planta**: contorno real de conductos, piezas, embocaduras, rejillas y equipos (proyección del
  3D, sin aristas ocultas); el aislamiento, en línea discontinua y capa propia.
* **Corte**: sección real por la línea marcada; chapa en línea gruesa, aislamiento rayado a 45°.
* **Marcas numeradas** con directriz y **leyenda** (nº y descripción con los datos del cálculo).
* Coordenadas en mm reales (1:1 en el modelo); textos y marcas a la escala del detalle
  (``scale``: 20 → texto de 2,5 mm en papel = 50 mm en el modelo).

DXF R12 (AC1009): sin HATCH ni LWPOLYLINE, así que el rayado son líneas y los contornos, LINE.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .dxf_out import _ascii, _ent, _line, _table

Pt = Tuple[float, float]

#: capas del detalle: nombre → (color ACI, tipo de línea)
LAYERS: Dict[str, Tuple[int, str]] = {
    "RA_DET_CONDUCTOS": (4, "CONTINUOUS"),
    "RA_DET_AISLAMIENTO": (30, "DASHED"),
    "RA_DET_EQUIPOS": (5, "CONTINUOUS"),
    "RA_DET_TERMINALES": (3, "CONTINUOUS"),
    "RA_DET_REGISTROS": (6, "CONTINUOUS"),
    "RA_DET_CORTE": (1, "CENTER"),
    "RA_DET_SECCION": (7, "CONTINUOUS"),
    "RA_DET_RAYADO": (30, "CONTINUOUS"),
    "RA_DET_MARCAS": (7, "CONTINUOUS"),
    "RA_DET_TEXTOS": (7, "CONTINUOUS"),
}
#: tipos de línea R12: nombre → (descripción, [trazos en mm de papel; negativo = hueco])
LTYPES = {
    "CONTINUOUS": ("Solid line", []),
    "DASHED": ("__ __ __", [5.0, -2.5]),
    "CENTER": ("____ _ ____", [12.5, -2.5, 2.5, -2.5]),
}
TEXT_MM = 2.5        # altura de texto en papel (mm)
BUBBLE_MM = 4.0      # radio de la marca numerada en papel (mm)
HATCH_MM = 2.0       # separación del rayado en papel (mm)


@dataclass
class Mark:
    """Marca numerada: punto del dibujo al que apunta y texto de la leyenda."""
    num: int
    at: Pt
    text: str


@dataclass
class Cut:
    """Corte: letra, línea en planta (p0 → p1), sentido de vista (+1: a la izquierda de p0→p1) y
    la sección: lazos por capa en coordenadas del corte (u a lo largo de la línea, v = cota z)."""
    letter: str
    p0: Optional[Pt]                 # None: el eje no se ve en esta vista (solo la sección)
    p1: Optional[Pt]
    side: int = 1
    loops: Dict[str, List[List[Pt]]] = field(default_factory=dict)      # capa → lazos cerrados
    hatch: List[List[Pt]] = field(default_factory=list)                 # lazos a rayar (par-impar)
    notes: List[str] = field(default_factory=list)


@dataclass
class Detail:
    title: str
    zone: Tuple[float, float, float, float]          # x0, y0, x1, y1 (mm)
    polys: List[Tuple[str, List[Pt]]] = field(default_factory=list)  # (capa, polilínea abierta)
    marks: List[Mark] = field(default_factory=list)
    cuts: List[Cut] = field(default_factory=list)
    scale: float = 20.0
    notes: List[str] = field(default_factory=list)


# ---------------------------------------------------------------- geometría 2D
def clip(p: Pt, q: Pt, box) -> Optional[Tuple[Pt, Pt]]:
    """Recorta el segmento pq al rectángulo (x0, y0, x1, y1) (Liang-Barsky); None si queda fuera."""
    x0, y0, x1, y1 = box
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, p[0] - x0), (dx, x1 - p[0]), (-dy, p[1] - y0), (dy, y1 - p[1])):
        if abs(pk) < 1e-12:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (p[0] + t0 * dx, p[1] + t0 * dy), (p[0] + t1 * dx, p[1] + t1 * dy)


def clip_poly(pts: Sequence[Pt], box) -> List[Tuple[Pt, Pt]]:
    """Segmentos de la polilínea que caen dentro del rectángulo."""
    out = []
    for a, b in zip(pts, pts[1:]):
        c = clip(a, b, box)
        if c is not None and math.dist(*c) > 1e-6:
            out.append(c)
    return out


def hatch(loops: Sequence[Sequence[Pt]], spacing: float, angle_deg: float = 45.0) -> List[Tuple[Pt, Pt]]:
    """Rayado par-impar de una región (lazos cerrados: el exterior y sus huecos, en cualquier orden)."""
    edges = [(lp[i], lp[(i + 1) % len(lp)]) for lp in loops if len(lp) >= 3 for i in range(len(lp))]
    if not edges or spacing <= 0:
        return []
    a = math.radians(angle_deg)
    d = (math.cos(a), math.sin(a))                    # dirección del rayado
    n = (-d[1], d[0])                                 # normal: recorre las líneas
    ss = [p[0] * n[0] + p[1] * n[1] for e in edges for p in e]
    out = []
    k = math.floor(min(ss) / spacing) + 1
    while k * spacing < max(ss):
        s = k * spacing
        ts = []
        for p, q in edges:
            sp, sq = p[0] * n[0] + p[1] * n[1], q[0] * n[0] + q[1] * n[1]
            if (sp <= s < sq) or (sq <= s < sp):          # semiabierto: un vértice cuenta una vez
                t = (s - sp) / (sq - sp)
                x, y = p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])
                ts.append(x * d[0] + y * d[1])
        ts.sort()
        for i in range(0, len(ts) - 1, 2):
            u0, u1 = ts[i], ts[i + 1]
            out.append(((n[0] * s + d[0] * u0, n[1] * s + d[1] * u0), (n[0] * s + d[0] * u1, n[1] * s + d[1] * u1)))
        k += 1
    return out


def _bbox(pts: Sequence[Pt]):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


# ---------------------------------------------------------------- escritura
def _circle(layer, c, r):
    return _ent("CIRCLE", layer, [(10, float(c[0])), (20, float(c[1])), (30, 0.0), (40, float(r))])


def _text(layer, p, h, text, align="left"):
    pairs = [(10, float(p[0])), (20, float(p[1])), (30, 0.0), (40, float(h)), (1, _ascii(text))]
    if align == "center":
        pairs += [(72, 1), (11, float(p[0])), (21, float(p[1])), (31, 0.0), (73, 2)]
    return _ent("TEXT", layer, pairs)


def _arrow(layer, tip, direction, size):
    """Flecha de vista del corte: triángulo de líneas."""
    ux, uy = direction
    px, py = -uy, ux
    b = (tip[0] - ux * size, tip[1] - uy * size)
    return (_line(layer, tip, (b[0] + px * size * 0.35, b[1] + py * size * 0.35)) +
            _line(layer, tip, (b[0] - px * size * 0.35, b[1] - py * size * 0.35)) +
            _line(layer, (b[0] + px * size * 0.35, b[1] + py * size * 0.35),
                  (b[0] - px * size * 0.35, b[1] - py * size * 0.35)))


def entities(d: Detail) -> List[str]:
    s = d.scale or 1.0
    h = TEXT_MM * s
    ents: List[str] = []
    x0, y0, x1, y1 = d.zone
    # planta recortada a la zona
    for layer, pts in d.polys:
        for a, b in clip_poly(pts, d.zone):
            ents += _line(layer, a, b)
    # marco de la zona (fino) y título
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        ents += _line("RA_DET_MARCAS", a, b)
    ents += _text("RA_DET_TEXTOS", (x0, y1 + 3.5 * h), 1.4 * h, d.title)
    ents += _text("RA_DET_TEXTOS", (x0, y1 + 1.6 * h), h, f"Planta E 1:{s:g} · cotas en mm")
    # líneas de corte con sus flechas de vista y letras
    for c in d.cuts:
        if c.p0 is None or c.p1 is None:
            continue
        ents += _line("RA_DET_CORTE", c.p0, c.p1)
        L = math.dist(c.p0, c.p1) or 1.0
        u = ((c.p1[0] - c.p0[0]) / L, (c.p1[1] - c.p0[1]) / L)
        v = (-u[1] * c.side, u[0] * c.side)               # sentido en que se mira
        for p in (c.p0, c.p1):
            tail = (p[0] + v[0] * 3 * h, p[1] + v[1] * 3 * h)
            ents += _line("RA_DET_CORTE", p, (p[0] + v[0] * 2 * h, p[1] + v[1] * 2 * h))
            ents += _arrow("RA_DET_CORTE", tail, v, h)
            ents += _text("RA_DET_TEXTOS", (p[0] - u[0] * 1.2 * h * (1 if p is c.p0 else -1),
                                            p[1] - u[1] * 1.2 * h * (1 if p is c.p0 else -1)), 1.4 * h,
                          c.letter, "center")
    # marcas numeradas: burbuja arriba a la derecha de su punto, desplazada si pisa otra
    r = BUBBLE_MM * s
    placed: List[Pt] = []
    for m in sorted(d.marks, key=lambda m: (-m.at[1], m.at[0])):
        c = (m.at[0] + 2.5 * r, m.at[1] + 2.5 * r)
        for _ in range(60):
            if all(math.dist(c, o) >= 2.3 * r for o in placed):
                break
            c = (c[0] + 0.8 * r, c[1] + 1.6 * r)
        placed.append(c)
        ents += _circle("RA_DET_MARCAS", c, r)
        ents += _text("RA_DET_MARCAS", c, h, str(m.num), "center")
        dx, dy = m.at[0] - c[0], m.at[1] - c[1]
        L = math.hypot(dx, dy) or 1.0
        ents += _line("RA_DET_MARCAS", (c[0] + dx / L * r, c[1] + dy / L * r), m.at)
        ents += _circle("RA_DET_MARCAS", m.at, 0.25 * r)
    # cortes: a la derecha de la planta, uno debajo de otro
    cx, cy = x1 + 8 * h, y1
    for c in d.cuts:
        allp = [p for lps in c.loops.values() for lp in lps for p in lp] + [p for lp in c.hatch for p in lp]
        if not allp:
            continue
        u0, v0, u1, v1 = _bbox(allp)
        dx, dy = cx - u0, cy - v1 - 3 * h
        T = (lambda p, dx=dx, dy=dy: (p[0] + dx, p[1] + dy))
        ents += _text("RA_DET_TEXTOS", (cx, cy), 1.4 * h, f"Corte {c.letter}-{c.letter} · E 1:{s:g}")
        for a, b in hatch(c.hatch, HATCH_MM * s):
            ents += _line("RA_DET_RAYADO", T(a), T(b))
        for layer, lps in c.loops.items():
            for lp in lps:
                for i in range(len(lp)):
                    ents += _line(layer, T(lp[i]), T(lp[(i + 1) % len(lp)]))
        ny = cy - (v1 - v0) - 5 * h
        for k, note in enumerate(c.notes):
            ents += _text("RA_DET_TEXTOS", (cx, ny - k * 1.6 * h), h, note)
        cy = ny - len(c.notes) * 1.6 * h - 4 * h
    # leyenda bajo la planta (y bajo los cortes si bajan más: una leyenda ancha no los pisa)
    ly = min(y0, cy + 4 * h) if any(c.loops or c.hatch for c in d.cuts) else y0
    if d.marks:
        rows = [[str(m.num), m.text] for m in sorted(d.marks, key=lambda m: m.num)]
        ents += [e.replace("RA_LEYENDA", "RA_DET_TEXTOS") for e in _table(x0, ly - 2 * h, h, [("Leyenda", ["Nº", "Descripción"], rows)])]
    for k, note in enumerate(d.notes):
        ents += _text("RA_DET_TEXTOS", (x0, ly - (len(d.marks) + 6 + k * 1.2) * 2 * h), 0.8 * h, note)
    return ents


def write(path: str, d: Detail) -> str:
    """Escribe el DXF R12 del detalle (capas y tipos de línea incluidos)."""
    s = d.scale or 1.0
    head = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$DWGCODEPAGE", "3", "ANSI_1252",
            "9", "$INSUNITS", "70", "4", "9", "$LTSCALE", "40", f"{s:g}", "0", "ENDSEC",
            "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LTYPE", "70", str(len(LTYPES))]
    for name, (desc, dashes) in LTYPES.items():
        head += ["0", "LTYPE", "2", name, "70", "0", "3", desc, "72", "65", "73", str(len(dashes)),
                 "40", f"{sum(abs(x) for x in dashes):g}"]
        for x in dashes:
            head += ["49", f"{x:g}"]
    head += ["0", "ENDTAB", "0", "TABLE", "2", "LAYER", "70", str(len(LAYERS))]
    for name, (color, lt) in LAYERS.items():
        head += ["0", "LAYER", "2", name, "70", "0", "62", str(color), "6", lt]
    head += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    tail = ["0", "ENDSEC", "0", "EOF"]
    with open(path, "w", encoding="cp1252", errors="replace", newline="\r\n") as fh:
        fh.write("\n".join(head + entities(d) + tail) + "\n")
    return path
