# SPDX-License-Identifier: GPL-3.0-or-later
"""Anotaciones del plano: texto libre y cotas (como «Insertar texto» y «Poner cota» de EasyDuct).

Sin FreeCAD: ``gui/annot_tool.py`` las saca del documento y aquí se convierten en líneas y textos para la vista,
el DXF de la planta (``dxf_out.write``) y la lámina con cajetín (``sheet.build``). Cada una en su capa: RA_TEXTOS y
RA_COTAS. Cota con trazos oblicuos a 45° (cota de arquitectura), líneas de referencia separadas medio texto del
punto medido y prolongadas un texto más allá de la línea de cota.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

Pt = Tuple[float, float]
LAYERS = {"RA_TEXTOS": 7, "RA_COTAS": 2}
SIZES = {"normal": 1.0, "grande": 1.5, "muy grande": 2.0}
UNITS = ("m", "mm", "cm")


@dataclass
class Note:
    kind: str                     # texto | cota
    z: float                      # cota (para repartir por plantas)
    at: Pt = (0.0, 0.0)           # texto: punto de inserción (centro)
    text: str = ""
    size: float = 1.0             # × altura de las etiquetas
    angle: float = 0.0            # grados
    p1: Optional[Pt] = None       # cota: puntos medidos
    p2: Optional[Pt] = None
    offset: float = 0.0           # cota: desfase de la línea de cota (mm, con signo: a la izquierda de p1→p2)
    unit: str = "m"

    @property
    def layer(self) -> str:
        return "RA_TEXTOS" if self.kind == "texto" else "RA_COTAS"


def fmt(mm: float, unit: str = "m") -> str:
    """5230 → '5,23' (m), '5230' (mm), '523' (cm)."""
    if unit == "mm":
        return f"{mm:.0f}"
    if unit == "cm":
        return f"{mm / 10:.0f}"
    return f"{mm / 1000:.2f}".replace(".", ",")


def distance(p1: Pt, p2: Pt) -> float:
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])


def offset_for(p1: Pt, p2: Pt, q: Pt) -> float:
    """Desfase con signo para que la línea de cota pase por q (tercer clic)."""
    L = distance(p1, p2) or 1.0
    ux, uy = (p2[0] - p1[0]) / L, (p2[1] - p1[1]) / L
    return (q[0] - p1[0]) * -uy + (q[1] - p1[1]) * ux


def readable(deg: float) -> float:
    """Ángulo de texto legible: en (-90, 90]."""
    a = (deg + 180.0) % 360.0 - 180.0
    if a > 90.0:
        a -= 180.0
    elif a <= -90.0:
        a += 180.0
    return a


def geometry(n: Note, h: float) -> Tuple[List[Tuple[Pt, Pt]], List[Tuple[Pt, str, float, float]]]:
    """(líneas, textos) de la anotación en coordenadas de modelo. ``h``: altura del texto normal en mm de modelo.
    Texto: [(punto, texto, altura, ángulo)], varias líneas apiladas y centradas en el punto."""
    if n.kind == "texto":
        hh = h * (n.size or 1.0)
        lines = (n.text or "").split("\n")
        a = math.radians(n.angle)
        nx, ny = -math.sin(a), math.cos(a)
        out = []
        for k, ln in enumerate(lines):
            o = ((len(lines) - 1) / 2 - k) * hh * 1.5
            out.append(((n.at[0] + nx * o, n.at[1] + ny * o), ln, hh, n.angle))
        return [], out
    p1, p2 = n.p1, n.p2
    L = distance(p1, p2)
    if L < 1e-6:
        return [], []
    ux, uy = (p2[0] - p1[0]) / L, (p2[1] - p1[1]) / L
    nx, ny = -uy, ux
    d = n.offset
    s = 1.0 if d >= 0 else -1.0
    q1 = (p1[0] + nx * d, p1[1] + ny * d)
    q2 = (p2[0] + nx * d, p2[1] + ny * d)
    gap, ext = 0.5 * h, 1.0 * h
    lines = []
    for p, q in ((p1, q1), (p2, q2)):
        if abs(d) > gap:
            lines.append(((p[0] + nx * s * gap, p[1] + ny * s * gap), (q[0] + nx * s * ext, q[1] + ny * s * ext)))
    lines.append((q1, q2))
    t = 0.75 * h                                    # trazos oblicuos a 45°
    tx, ty = (ux + nx) / math.sqrt(2) * t, (uy + ny) / math.sqrt(2) * t
    for q in (q1, q2):
        lines.append(((q[0] - tx, q[1] - ty), (q[0] + tx, q[1] + ty)))
    ang = readable(math.degrees(math.atan2(uy, ux)))
    a = math.radians(ang)
    tnx, tny = -math.sin(a), math.cos(a)            # normal del texto: «encima» de la línea, siempre legible
    mid = ((q1[0] + q2[0]) / 2 + tnx * 0.8 * h, (q1[1] + q2[1]) / 2 + tny * 0.8 * h)
    return lines, [(mid, n.text or fmt(L, n.unit), h, ang)]


def by_floor(notes, cotas):
    """{planta: [Note]} por la cota (la planta más alta con cota ≤ z); sin plantas, todas en ''."""
    cs = sorted(cotas, key=lambda kv: kv[1])
    out = {}
    for n in notes:
        name = cs[0][0] if cs else ""
        for nm, c in cs:
            if c <= n.z + 1.0:
                name = nm
        out.setdefault(name, []).append(n)
    return out
