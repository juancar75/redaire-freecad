# SPDX-License-Identifier: GPL-3.0-or-later
"""Detección de gases de un garaje: CO y NO₂ por municipio, reparto de detectores, cobertura y cableado.

Sin FreeCAD (se prueba sin pantalla). Lo usan el botón «Detección de CO/NO₂», la comprobación del garaje,
el BC3 y el panel Pasos.

Normativa (citas, sin copiar texto con derechos):
  - CTE DB-HS 3, 3.1.4.2-7: detección de CO obligatoria con más de 5 plazas o de 100 m² (activa la ventilación;
    50 ppm con trabajadores, 100 ppm sin ellos).
  - Madrid, Ordenanza 4/2021 de Calidad del Aire y Sostenibilidad (OCAS), art. 18.2 (CO < 50 ppm en todo punto) y
    art. 19 (detectores homologados, alarma a 50 ppm, ventilación conectada, 1 por cada 200 m² o fracción por
    planta, a 1,5-2 m del suelo, en las zonas peor ventiladas, lectura cada 10 min).
  - UNE 100166:2025 (voluntaria), apdo. 4.21-4.24: detectores de CO y de NO₂; ningún punto a más de 10 m de un
    detector (+10 % por arquitectura); al menos 1 cada 200 m²; a 1,5-2 m; ventilación a 35 ppm CO / 3 ppm NO₂ y
    paro a 25 / 2 ppm; alarma a 100 ppm CO / 5 ppm NO₂ con paneles óptico-acústicos «Atmósfera peligrosa — No
    acceder» en todas las entradas, 1 cada 50 m de circulación y al menos 1 por planta; central en sitio vigilado
    con baterías para 3 h + 30 min en alarma.
  - Madrid y Alcobendas: el proyectista (Juancar) indica que piden detectores de NO₂ además de CO. En los textos
    de Madrid revisados (OCAS 2021 art. 18-19, sus FAQ 2022, NN.UU. del PGOUM 7.5.15 tras la MPG 00/343 de
    2023) solo aparece el CO; el NO₂ se justifica con la UNE 100166. El Libro Blanco de la Ventilación en
    Aparcamientos (AEDICI, 2026, cap. 12) añade que, según el anexo B de la UNE, el caudal para diluir el CO
    de un vehículo es muy superior al del NO₂, así que la ventilación por CO a 50 ppm ya diluye el NO₂: el
    detector de NO₂ es una exigencia de UNE/ayuntamiento, no de caudal. Las ordenanzas de Alcobendas no se han
    podido leer: mismos valores que Madrid hasta tener el artículo (VERIFICAR).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

SRC_HS3 = "CTE DB-HS 3, 3.1.4.2 punto 7"
SRC_OCAS = "Madrid, OCAS 4/2021, art. 18.2 y 19"
SRC_UNE = "UNE 100166:2025, apdo. 4.23-4.24"
SRC_ALCO = "Alcobendas: criterio del proyectista (CO y NO₂); valores de Madrid y UNE 100166 hasta tener el artículo"

AREA_PER_DETECTOR = 200.0          # m² (OCAS 19.4, UNE 4.23)
H_MIN, H_MAX = 1500.0, 2000.0      # mm sobre el suelo
H_DEFAULT = 1700.0
COVER_M = 10.0                     # UNE 4.23: ningún punto a más de 10 m
COVER_TOL = 1.10                   # +10 % por motivos arquitectónicos
PANEL_EVERY_M = 50.0               # UNE 4.24: 1 panel cada 50 m de recorrido de vehículos
PANEL_H = 2200.0                   # mm, altura del panel óptico-acústico (criterio RedAire: visible sobre los coches)
CENTRAL_H = 1500.0                 # mm, central (criterio RedAire: lectura cómoda)
DROP_M = 1.0                       # m de bajada del cable del techo a cada aparato (criterio RedAire)
CABLE_RESERVE = 0.10               # 10 % de reserva en el cableado (criterio RedAire)

MUNICIPIOS = ("otro", "Madrid", "Alcobendas")


@dataclass
class Rule:
    """Exigencias de detección de una planta según su municipio."""
    municipio: str
    co_ppm: int                    # activa la ventilación / alarma
    no2: bool                      # detectores de NO₂ además de CO
    coverage: bool                 # comprobar la cobertura de 10 m (UNE)
    panels: bool                   # paneles óptico-acústicos de alarma (UNE 4.24)
    source: str


def rule(municipio: str, trabajadores: bool = False, no2: Optional[bool] = None) -> Rule:
    """Regla de la planta. ``no2`` None = la del municipio (sí en Madrid y Alcobendas)."""
    m = municipio if municipio in MUNICIPIOS else "otro"
    if m == "Madrid":
        r = Rule(m, 50, True, True, True, f"{SRC_OCAS}; NO₂: {SRC_UNE}")
    elif m == "Alcobendas":
        r = Rule(m, 50, True, True, True, SRC_ALCO)
    else:
        r = Rule(m, 50 if trabajadores else 100, False, False, False, SRC_HS3)
    if no2 is not None:
        r.no2 = bool(no2)
        if no2:
            r.coverage = r.panels = True
        if no2 and SRC_UNE not in r.source:
            r.source += f"; NO₂: {SRC_UNE}"
    return r


def detectors_needed(area_m2: Optional[float]) -> int:
    """Detectores por superficie: 1 por cada 200 m² o fracción (mínimo 1)."""
    if not area_m2:
        return 1
    return max(1, math.ceil(area_m2 / AREA_PER_DETECTOR - 1e-9))


def gases_label(no2: bool) -> str:
    """Texto de los gases del detector."""
    return "CO + NO₂" if no2 else "CO"


# ------------------------------------------------------------------ geometría en planta (m)
def _inside(p, poly) -> bool:
    """Punto en polígono (rayo)."""
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _area(poly) -> float:
    return abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                   for i in range(len(poly)))) / 2


def grid(poly: Sequence[Tuple[float, float]], spacing_m: Optional[float] = None) -> List[Tuple[float, float]]:
    """Reparto automático de detectores dentro del contorno (m): malla cuadrada de lado 10·√2 = 14,1 m (cada
    punto queda a ≤ 10 m de un detector y cada detector cubre 200 m², las dos reglas a la vez), centrada en
    el contorno. Si no cabe ninguno, el centro."""
    poly = [tuple(p[:2]) for p in poly]
    if len(poly) < 3:
        return []
    s = spacing_m or COVER_M * math.sqrt(2)
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    nx = max(1, math.ceil((x1 - x0) / s - 1e-9))
    ny = max(1, math.ceil((y1 - y0) / s - 1e-9))
    ox = x0 + ((x1 - x0) - (nx - 1) * s) / 2
    oy = y0 + ((y1 - y0) - (ny - 1) * s) / 2
    pts = [(ox + i * s, oy + j * s) for j in range(ny) for i in range(nx)]
    pts = [p for p in pts if _inside(p, poly)]
    if not pts:
        cx = sum(xs) / len(xs)
        cy = sum(ys) / len(ys)
        pts = [(cx, cy)]
    # zonas cóncavas: añade un detector donde quede un hueco sin cubrir
    for _ in range(50):
        gap = uncovered_point(poly, pts)
        if gap is None:
            break
        pts.append(gap)
    return pts


def _samples(poly, step):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    y = min(ys) + step / 2
    while y < max(ys):
        x = min(xs) + step / 2
        while x < max(xs):
            if _inside((x, y), poly):
                yield (x, y)
            x += step
        y += step


def uncovered_point(poly, dets, radius_m: float = COVER_M, step: float = 1.0):
    """Primer punto del contorno a más de ``radius_m`` de todos los detectores (None si está todo cubierto)."""
    for p in _samples(poly, step):
        if not dets or min(math.dist(p, d) for d in dets) > radius_m + 1e-9:
            return p
    return None


def coverage(poly, dets, radius_m: float = COVER_M * COVER_TOL, step: float = 1.0) -> Tuple[float, float]:
    """(m² sin cubrir, m² del contorno) con el radio de cobertura (10 m + 10 %), muestreando cada ``step`` m."""
    poly = [tuple(p[:2]) for p in poly]
    dets = [tuple(d[:2]) for d in dets]
    if len(poly) < 3:
        return 0.0, 0.0
    total = 0
    bad = 0
    for p in _samples(poly, step):
        total += 1
        if not dets or min(math.dist(p, d) for d in dets) > radius_m + 1e-9:
            bad += 1
    k = _area(poly) / total if total else 0.0
    return bad * k, _area(poly)


def cable_length(central, devices, ceiling_drop_m: float = DROP_M) -> float:
    """Metros de cable de bus de la central a los detectores y paneles de una planta: árbol de longitud mínima en
    planta con recorridos en ángulo recto (por techo, paralelos a muros), + bajada a cada aparato y + 10 % de
    reserva (criterio RedAire). Puntos en m (x, y)."""
    pts = [tuple(central[:2])] + [tuple(d[:2]) for d in devices]
    if len(pts) < 2:
        return 0.0
    manh = lambda a, b: abs(a[0] - b[0]) + abs(a[1] - b[1])  # noqa: E731
    used = {0}
    best = {i: manh(pts[0], pts[i]) for i in range(1, len(pts))}
    total = 0.0
    while best:
        i = min(best, key=best.get)
        total += best.pop(i)
        used.add(i)
        for j in best:
            best[j] = min(best[j], manh(pts[i], pts[j]))
    total += ceiling_drop_m * len(pts)
    return total * (1 + CABLE_RESERVE)


def panels_needed(circulation_m: Optional[float] = None, entries: int = 0) -> int:
    """Paneles de alarma (UNE 4.24): uno por entrada + 1 cada 50 m de circulación; al menos 1 por planta."""
    run = math.ceil(circulation_m / PANEL_EVERY_M - 1e-9) if circulation_m else 0
    return max(1, entries + run)


def hint(n_det: int, need: int, rule_: Rule, gap: bool = False) -> str:
    """Frase del recuadro amarillo al poner detectores."""
    what = gases_label(rule_.no2)
    head = f"Detectores de {what}: {n_det} de {need} (1 cada 200 m², a 1,5-2 m del suelo)"
    if rule_.coverage:
        head += "; ningún punto a más de 10 m de un detector" + (" (aún hay huecos)" if gap else "")
    return head + f". Norma: {rule_.source}."
