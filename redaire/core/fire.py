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
from typing import Dict, List, Sequence, Tuple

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


def summary(cs: List[Crossing]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for c in cs:
        out[c.rating] = out.get(c.rating, 0) + 1
    return out
