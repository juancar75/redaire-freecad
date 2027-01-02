# SPDX-License-Identifier: GPL-3.0-or-later
"""Sectorización de incendios: dónde cruzan los conductos los elementos de compartimentación y qué compuerta
cortafuegos hace falta.

CTE DB-SI (2025), Sección SI 1, apartado 3 «Espacios ocultos. Paso de instalaciones a través de elementos de
compartimentación de incendios», punto 2 (página: VERIFICAR en la edición que se use): la resistencia al fuego
del elemento atravesado se mantiene en el paso, excluidas las penetraciones de sección de paso ≤ 50 cm², con
a) un elemento que obture automáticamente la sección, p. ej. una **compuerta cortafuegos automática
EI t (i↔o)** con t la resistencia del elemento atravesado, o b) elementos pasantes de esa resistencia (conducto
EI t (i↔o)). RedAire propone la alternativa a); la b) queda a criterio del proyectista.

Elementos de compartimentación:
  - **Muros**: polilíneas de las capas de sectorización de la plantilla DXF (nombre con SECTOR, SECTORIZ,
    CORTAFUEG, COMPARTIM o «EI 60», «EI90», «RF-120»…), o las indicadas en la planta (*CapasSectores*).
    La resistencia sale del nombre de la capa (EI 90) o de la planta (*ResistenciaSector*); sin ella, PENDIENTE.
  - **Forjados**: el suelo de cada planta marcada como sectorizadora (*ForjadoSectoriza*): los montantes que lo
    atraviesan, con la resistencia de esa planta.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .clash import seg_intersection

SECTOR_RX = re.compile(r"sector|cortafueg|compartim|\bEI[\s_-]?\d{2,3}\b|\bRF[\s_-]?\d{2,3}\b", re.I)
RATING_RX = re.compile(r"\b(?:EI|RF)[\s_-]?(\d{2,3})\b", re.I)
MIN_AREA_CM2 = 50.0          # SI 1 apartado 3.2: se excluyen las penetraciones ≤ 50 cm²
SOURCE = "CTE DB-SI (2025), SI 1, apartado 3, punto 2 (página: VERIFICAR)"


@dataclass
class Crossing:
    duct: str                                  # nombre del tramo (red y tramo)
    ref: tuple                                 # (red, clave del tramo)
    size: str
    area_cm2: float
    element: str                               # capa del muro o «forjado de <planta>»
    kind: str                                  # muro | forjado
    point: Tuple[float, float, float]
    rating: str                                # «EI 90» o «PENDIENTE»

    @property
    def damper(self) -> str:
        t = self.rating
        return f"Compuerta cortafuegos automática {t} (i↔o)" if t != "PENDIENTE" else \
            "Compuerta cortafuegos automática EI t (i↔o), t = resistencia del elemento: PENDIENTE"


def is_sector_layer(name: str, listed: Sequence[str] = ()) -> bool:
    return name in listed or bool(SECTOR_RX.search(name or ""))


def rating_of(name: str, default: str = "") -> str:
    """«EI 90» del nombre de la capa (EI90, EI-90, RF 90 → EI 90) o el de la planta; si no, PENDIENTE."""
    m = RATING_RX.search(name or "")
    if m:
        return f"EI {int(m.group(1))}"
    d = (default or "").strip().upper().replace("EI", "EI ").replace("  ", " ").strip()
    return d if d else "PENDIENTE"


def section_area_cm2(shape: str, a: float, b: float) -> float:
    if shape == "circular":
        return math.pi * (a / 20.0) ** 2
    if shape == "oval":
        return (math.pi * (b / 20.0) ** 2) + (a - b) / 10.0 * b / 10.0
    return a / 10.0 * b / 10.0


def crossings(ducts: List[tuple], walls: List[tuple], slabs: List[tuple]) -> List[Crossing]:
    """``ducts`` = [(nombre, ref, p, q, forma, a, b, medida)] (mm); ``walls`` = [(capa, polilínea, z0, z1,
    resistencia)]; ``slabs`` = [(planta, cota, resistencia)]. Devuelve los cruces que necesitan compuerta."""
    out = []
    for name, ref, p, q, shape, a, b, size in ducts:
        area = section_area_cm2(shape, a, b)
        if area <= MIN_AREA_CM2:
            continue
        for layer, pl, z0, z1, rating in walls:
            zc = (p[2] + q[2]) / 2
            if not (z0 <= zc <= z1):
                continue
            for k in range(len(pl) - 1):
                x = seg_intersection((p[0], p[1]), (q[0], q[1]), pl[k], pl[k + 1])
                if x is not None:
                    out.append(Crossing(name, ref, size, area, layer, "muro", (x[0], x[1], zc),
                                        rating_of(layer, rating)))
        lo, hi = sorted((p[2], q[2]))
        for floor, cota, rating in slabs:
            if lo < cota < hi:                         # el tramo atraviesa el forjado
                t = (cota - p[2]) / (q[2] - p[2])
                pt = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]), cota)
                out.append(Crossing(name, ref, size, area, f"forjado de {floor}", "forjado", pt,
                                    rating_of("", rating)))
    return out


def sin_repetir(cs: List[Crossing], cerca: float = 300.0) -> List[Crossing]:
    """Un solo cruce por conducto y pared, aunque el muro venga dibujado con sus dos caras o de dos sitios (capa del plano,
    local de riesgo especial, sectores propuestos): a menos de ``cerca`` mm se queda el de mayor EI."""
    def ei(c):
        m = RATING_RX.search(c.rating)
        return int(m.group(1)) if m else 0
    out: List[Crossing] = []
    for c in cs:
        i = next((i for i, o in enumerate(out) if o.ref == c.ref and o.kind == c.kind and math.dist(o.point, c.point) <= cerca), None)
        if i is None:
            out.append(c)
        elif ei(c) > ei(out[i]):
            out[i] = c
    return out


# ---------------------------------------------------------------------- tuberías
SELLADO = ("dispositivo intumescente de obturación EI t (i↔o) o sellado ensayado para ese tubo, con t la del elemento atravesado "
           "(SI 1, 3.2 a), o elemento pasante de esa resistencia (b)")


@dataclass
class PipeCrossing:
    """Paso de una tubería por un elemento de sector. ``exenta``: sección de paso ≤ 50 cm², que la norma excluye."""
    pipe: str
    diameter: float
    area_cm2: float
    element: str
    kind: str
    point: Tuple[float, float, float]
    rating: str
    exenta: bool


def pipe_crossings(pipes: List[tuple], walls: List[tuple], slabs: List[tuple]) -> List[PipeCrossing]:
    """Como :func:`crossings`, para tuberías: ``pipes`` = [(nombre, [puntos], Ø exterior con su aislamiento, mm)]. Salen
    también las exentas, marcadas: así se ve que se han mirado. Las tuberías no llevan compuerta."""
    out: List[PipeCrossing] = []
    for name, pts, dia in pipes:
        area = math.pi * (dia / 20.0) ** 2
        vistos: List[Crossing] = []
        for p, q in zip(pts, pts[1:]):                     # un conducto enorme: que crossings no descarte nada por sección
            vistos += crossings([(name, (name,), p, q, "circular", 1000.0, 1000.0, "")], walls, slabs)
        out += [PipeCrossing(name, dia, area, c.element, c.kind, c.point, c.rating, area <= MIN_AREA_CM2)
                for c in sin_repetir(vistos)]
    return out


def summary(cs: List[Crossing]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for c in cs:
        out[c.rating] = out.get(c.rating, 0) + 1
    return out


# ---------------------------------------------------------------------- compuerta con imán
SNAP_CROSS_MM = 1500.0       # criterio RedAire: a menos de esto del paso por un sector, la compuerta salta a él
NEAR_MM = 300.0              # otra compuerta cortafuegos a menos de esto: ya hay una


@dataclass
class DamperSnap:
    """Dónde quedaría la compuerta cortafuegos con el ratón en un punto (herramienta con imán)."""
    duct: str                                  # nombre del tramo
    ref: tuple                                 # (red, clave del tramo)
    shape: str
    a: float
    b: float
    size: str
    point: Tuple[float, float, float]          # punto en el eje del conducto (o el paso por el sector)
    status: str                                # ok (verde) | aviso (ámbar) | mal (rojo)
    reason: str = ""
    crossing: Optional[Crossing] = None        # paso por un muro o forjado de sector, si lo hay cerca
    rating: str = "PENDIENTE"                  # EI que pide el elemento atravesado


def _closest(p, q, x) -> Tuple[Tuple[float, float, float], float]:
    """Punto del eje p-q más cercano a x en planta (los montantes: su punto a la cota de x) y su distancia."""
    dx, dy, dz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
    h2 = dx * dx + dy * dy
    if h2 < 1.0:                                  # montante: en planta es un punto
        t = 0.0 if abs(dz) < 1e-9 else max(0.0, min(1.0, (x[2] - p[2]) / dz))
    else:
        t = max(0.0, min(1.0, ((x[0] - p[0]) * dx + (x[1] - p[1]) * dy) / h2))
    c = (p[0] + t * dx, p[1] + t * dy, p[2] + t * dz)
    return c, math.hypot(c[0] - x[0], c[1] - x[1])


def damper_snap(ducts: List[tuple], walls: List[tuple], slabs: List[tuple], x, tol: float,
                existing: Sequence[Tuple[float, float, float]] = ()) -> Optional[DamperSnap]:
    """Compuerta cortafuegos con imán: se pega al eje del tramo más cercano a ``x`` (a menos de ``tol`` mm más
    medio conducto) y, si ese tramo pasa por un muro o forjado de sector a menos de ``SNAP_CROSS_MM``, salta a ese
    paso con su EI (verde). Sin sector cerca: ámbar (se puede, la EI la pone el técnico). Rojo: sección ≤ 50 cm²
    (SI 1, 3.2: no hace falta) o ya hay otra compuerta cortafuegos a menos de ``NEAR_MM``. None: ningún conducto.
    ``ducts`` y ``walls``/``slabs`` como en :func:`crossings`."""
    best = None
    for d in ducts:
        name, ref, p, q, shape, a, b, size = d
        c, dist = _closest(p, q, x)
        if dist <= tol + max(a, b) / 2.0 and (best is None or dist < best[0]):
            best = (dist, d, c)
    if best is None:
        return None
    _dist, (name, ref, p, q, shape, a, b, size), c = best
    sn = DamperSnap(name, ref, shape, a, b, size, c, "aviso")
    near = [k for k in crossings([(name, ref, p, q, shape, a, b, size)], walls, slabs)
            if math.dist(k.point, c) <= SNAP_CROSS_MM]
    if near:
        k = min(near, key=lambda k: math.dist(k.point, c))
        sn.point, sn.crossing, sn.rating = k.point, k, k.rating
        sn.status = "ok" if k.rating != "PENDIENTE" else "aviso"
        sn.reason = (f"paso por {k.element} ({k.kind})" + ("" if k.rating != "PENDIENTE" else
                     ": resistencia PENDIENTE, ponla en la capa (EI 90) o en la planta, o elígela arriba"))
    else:
        sn.reason = "aquí no hay muro ni forjado de sector: elige arriba la EI del elemento que atraviesa"
    if section_area_cm2(shape, a, b) <= MIN_AREA_CM2:
        sn.status = "mal"
        sn.reason = (f"sección de {section_area_cm2(shape, a, b):.0f} cm² ≤ 50 cm²: el SI 1 (3.2) no pide "
                     "compuerta en este paso")
    elif any(math.dist(e, sn.point) <= NEAR_MM for e in existing):
        sn.status = "mal"
        sn.reason = "ya hay una compuerta cortafuegos aquí"
    return sn
