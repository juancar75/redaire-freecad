# SPDX-License-Identifier: GPL-3.0-or-later
"""Montante entre plantas, como en EasyDuct: planta y cota de origen, planta y cota de destino, y un clic en
planta. Sin FreeCAD (se prueba sin pantalla); la herramienta está en ``gui/riser_tool.py``.

- Las cotas se dan sobre el suelo de cada planta (por defecto, su altura de instalación de conductos).
- El clic se engancha al conducto horizontal más cercano a la cota de origen o de destino (al extremo si está
  cerca; si no, sobre el tramo: ahí sale una te) y entonces la cota es la de ese conducto.
- El montante es una línea vertical: los codos, la te, el cálculo y la medición (BC3) salen solos al calcular,
  como cualquier tramo.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

P3 = Tuple[float, float, float]
SNAP_XY = 400.0          # mm en planta para engancharse a un conducto (criterio RedAire)
SNAP_END = 600.0         # mm: más cerca que esto del extremo, se usa el extremo (criterio RedAire)
Z_TOL = 300.0            # mm: un conducto está «a la cota» si su eje dista menos que esto


@dataclass
class Snap:
    point: P3
    kind: str                  # extremo | tramo | libre
    index: Optional[int]       # línea enganchada (índice en la lista dada)


def _horizontal(a: P3, b: P3) -> bool:
    return abs(a[2] - b[2]) < 1.0 and math.hypot(b[0] - a[0], b[1] - a[1]) > 1.0


def snap(xy: Tuple[float, float], z: float, lines: Sequence[Tuple[P3, P3]]) -> Snap:
    """Engancha el clic al conducto horizontal más cercano cuya cota esté a ±Z_TOL de z."""
    ends, segs = [], []
    for i, (a, b) in enumerate(lines):
        if not _horizontal(a, b) or abs(a[2] - z) > Z_TOL:
            continue
        for e in (a, b):
            ends.append((math.hypot(xy[0] - e[0], xy[1] - e[1]), Snap((e[0], e[1], e[2]), "extremo", i)))
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = max(0.0, min(1.0, ((xy[0] - a[0]) * dx + (xy[1] - a[1]) * dy) / (dx * dx + dy * dy)))
        q = (a[0] + t * dx, a[1] + t * dy, a[2])
        segs.append((math.hypot(xy[0] - q[0], xy[1] - q[1]), Snap(q, "tramo", i)))
    ends = [e for e in ends if e[0] <= SNAP_END]
    if ends:                                     # cerca de un final: el final (sigue el conducto)
        return min(ends, key=lambda e: e[0])[1]
    segs = [g for g in segs if g[0] <= SNAP_XY]
    if segs:
        return min(segs, key=lambda g: g[0])[1]
    return Snap((xy[0], xy[1], z), "libre", None)


def heights(cota0: float, h0: float, cota1: float, h1: float) -> Tuple[float, float]:
    """Cotas absolutas (mm) de origen y destino: cota de suelo de la planta + altura sobre el suelo."""
    z0, z1 = cota0 + h0, cota1 + h1
    if abs(z1 - z0) < 50.0:
        raise ValueError("El origen y el destino están a la misma cota: cambia de planta o de altura")
    return z0, z1


def plan(xy: Tuple[float, float], z0: float, z1: float, lines: Sequence[Tuple[P3, P3]]):
    """Montante: (punto de abajo/origen, punto de destino, enganche en origen, enganche en destino). El enganche
    manda en planta (x, y) y en su cota; el del origen tiene preferencia."""
    s0 = snap(xy, z0, lines)
    p_xy = (s0.point[0], s0.point[1]) if s0.kind != "libre" else xy
    s1 = snap(p_xy, z1, lines)
    if s0.kind == "libre" and s1.kind != "libre":
        p_xy = (s1.point[0], s1.point[1])
        s0 = Snap((p_xy[0], p_xy[1], z0), "libre", None)
    a = (p_xy[0], p_xy[1], s0.point[2])
    b = (p_xy[0], p_xy[1], s1.point[2] if s1.kind != "libre" else z1)
    return a, b, s0, s1


def describe(floor0: str, floor1: str, a: P3, b: P3, s0: Snap, s1: Snap) -> str:
    """Frase para el técnico tras crear el montante."""
    how = {"extremo": "enganchado al final del conducto", "tramo": "sobre el conducto (sale una te)",
           "libre": "sin conducto todavía"}
    up = "sube" if b[2] > a[2] else "baja"
    txt = (f"Montante de {abs(b[2] - a[2]):.0f} mm: {up} de {floor0} (cota {a[2]:.0f}, {how[s0.kind]}) a "
           f"{floor1} (cota {b[2]:.0f}, {how[s1.kind]}).")
    if s1.kind == "libre":
        txt += (f" Ahora, en {floor1}, traza el conducto desde el extremo del montante (Dibujar conducto, R, T): "
                "el imán lo engancha.")
    if s0.kind == "libre":
        txt += f" En {floor0}, lleva el conducto hasta su pie."
    return txt


# ------------------------------------------------------------------ vertical hasta cubierta (zonas comunes)
#: CTE DB-HS 3, 3.2.1.4: boca de expulsión en la cubierta, a 3 m como mínimo de tomas, aberturas de admisión,
#: puertas y ventanas exteriores y de zonas con personas de forma habitual (terrazas, galerías, balcones).
#: 3.2.1.5 (ventilación híbrida): boca a 1 m sobre la cubierta como mínimo, 2 m si es transitable; RedAire usa
#: esas alturas también para la expulsión mecánica (criterio RedAire). 3.2.3.5 / 3.2.4.5: un conducto que
#: atraviese elementos de compartimentación cumple DB-SI, SI 1, 3.
SRC_ROOF = ("CTE DB-HS 3, 3.2.1.4 (expulsión en cubierta a ≥ 3 m de tomas, ventanas, puertas y zonas con personas) y "
            "3.2.1.5 (boca a ≥ 1 m sobre la cubierta, 2 m si es transitable)")
SRC_SHAFT = "CTE DB-HS 3, 3.2.3.5 y 3.2.4.5 → DB-SI, SI 1, 3 (paso por elementos de compartimentación)"
ROOF_UP = 1000.0
ROOF_UP_WALK = 2000.0
EXPULSION_GAP = 3000.0


@dataclass
class RoofRiser:
    z0: float                        # pie (cota del conducto en la planta de origen)
    z_roof: float                    # cara superior de la cubierta
    z_top: float                     # boca de expulsión
    slabs: list                      # [(planta encima del forjado, cota del forjado)] que atraviesa
    notes: list


def roof_level(floors: Sequence[Tuple[str, float, float]], forjado: float) -> float:
    """Cota de la cubierta: suelo de la planta más alta + su altura libre + canto de forjado. ``floors`` =
    [(nombre, cota de suelo, altura libre)] de abajo arriba."""
    name, cota, libre = floors[-1]
    return cota + (libre or 2700.0) + forjado


def roof_plan(floors: Sequence[Tuple[str, float, float]], z0: float, forjado: float,
              walkable: bool = False, z_roof: Optional[float] = None) -> RoofRiser:
    """Vertical desde la cota z0 hasta la boca de expulsión en cubierta, con los forjados que atraviesa.
    ``z_roof``: cota de la cubierta de su plano (planta marcada como cubierta); sin ella se estima con
    ``roof_level`` y el técnico lo ve avisado."""
    zr = float(z_roof) if z_roof is not None else roof_level(floors, forjado)
    if z0 >= zr:
        raise ValueError("El pie está por encima de la cubierta: elige una planta más baja")
    slabs = [(n, c) for n, c, _l in floors if z0 < c < zr] + [("Cubierta", zr)]
    top = zr + (ROOF_UP_WALK if walkable else ROOF_UP)
    notes = [f"Boca de expulsión a {top - zr:.0f} mm sobre la cubierta{' transitable' if walkable else ''} y a "
             f"≥ 3 m de tomas de aire, ventanas, puertas y zonas con personas ({SRC_ROOF})",
             f"Atraviesa {len(slabs)} forjado(s): {', '.join(n for n, _c in slabs)}. Cada paso por un elemento de "
             "compartimentación va en patinillo EI con la resistencia del sector, con conducto EI t (i↔o) o con "
             f"compuerta cortafuegos en cada forjado ({SRC_SHAFT})",
             "Hueco de paso por forjado con holgura perimetral de 20 mm rellena de aislante (HS 3, 6.1.2)"]
    return RoofRiser(z0, zr, top, slabs, notes)


ROOF_RUN = 500.0        # mm: eje del conducto que corre sobre la cubierta hasta la boca (criterio RedAire)
SAME_XY = 300.0         # mm: un segundo clic a menos de esto del primero = la vertical sube recta


def roof_route(xy0: Tuple[float, float], xy1: Tuple[float, float], z0: float, rr: RoofRiser) -> list:
    """Puntos del eje: sube recta en xy0; si la boca (xy1, clic en el plano de cubierta) está en otro sitio, sale por
    encima de la cubierta a ROOF_RUN y corre hasta ella antes de subir a la boca."""
    if math.hypot(xy1[0] - xy0[0], xy1[1] - xy0[1]) <= SAME_XY:
        return [(xy0[0], xy0[1], z0), (xy0[0], xy0[1], rr.z_top)]
    zh = rr.z_roof + ROOF_RUN
    return [(xy0[0], xy0[1], z0), (xy0[0], xy0[1], zh), (xy1[0], xy1[1], zh), (xy1[0], xy1[1], rr.z_top)]


def expulsion_clearance(top_xy: Tuple[float, float], openings: Sequence[Tuple[str, float, float]]) -> list:
    """[(nombre, distancia mm)] de las tomas/aberturas dibujadas a menos de 3 m en planta de la boca."""
    out = []
    for name, x, y in openings:
        d = math.hypot(x - top_xy[0], y - top_xy[1])
        if d < EXPULSION_GAP:
            out.append((name, d))
    return sorted(out, key=lambda t: t[1])
