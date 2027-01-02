# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que va al plano DXF además de los conductos: zona de garaje, vigas y pilares, detección de CO/NO₂ (detectores,
central y paneles), cuadros de mando y de bomberos, equipos, admisión natural, silenciadores y compuertas,
zonas de extracción y de cobertura (Voronoi) y, si se pide, el resultado del CFD.

Cada cosa en su capa, con una **marca corta** junto al símbolo y su descripción en la **leyenda aparte**
(preferencia del proyectista: el plano sin llenarse de textos). Sin FreeCAD: ``gui/plan_extras.py`` saca estos
elementos del documento y ``dxf_out.write`` los dibuja.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

Pt = Tuple[float, float]

#: tipo → (capa, color ACI, grupo de la leyenda, descripción)
KINDS: Dict[str, Tuple[str, int, str, str]] = {
    "zona": ("RA_ZONA_GARAJE", 1, "Garaje", "Zona de garaje (contorno)"),
    "local": ("RA_LOCALES", 5, "Zonas comunes", "Local de zonas comunes (tipo, m² y caudal exigido)"),
    "local_vivienda": ("RA_VIVIENDAS", 3, "Viviendas", "Local de vivienda (tipo, caudal HS 3 y boca o aireador)"),
    "viga": ("RA_ESTRUCTURA", 8, "Estructura", "Viga (descuelgue)"),
    "pilar": ("RA_ESTRUCTURA", 8, "Estructura", "Pilar"),
    "zona_extraccion": ("RA_ZONAS_EXTRACCION", 6, "Garaje", "Zona de extracción de cada rejilla (Voronoi)"),
    "zona_deteccion": ("RA_ZONAS_DETECCION", 6, "Detección", "Cobertura de cada detector (Voronoi)"),
    "detector": ("RA_DETECCION", 1, "Detección", "Detector"),
    "central": ("RA_DETECCION", 1, "Detección", "Central de detección"),
    "panel de alarma": ("RA_DETECCION", 1, "Detección", "Panel de alarma «Atmósfera peligrosa»"),
    "cuadro": ("RA_ELECTRICO", 2, "Eléctrico", "Cuadro de mando de ventiladores"),
    "bomberos": ("RA_ELECTRICO", 2, "Eléctrico", "Cuadro de bomberos"),
    "equipo": ("RA_EQUIPOS", 6, "Equipos", "Ventilador"),
    "natural": ("RA_ADMISION_NATURAL", 3, "Garaje", "Rejilla de admisión natural"),
    "silenciador": ("RA_ACCESORIOS", 5, "Accesorios", "Silenciador"),
    "compuerta": ("RA_ACCESORIOS", 5, "Accesorios", "Compuerta / pérdida adicional"),
    "pieza": ("RA_ACCESORIOS", 5, "Accesorios", "Pieza especial"),
    "ei": ("RA_PROTECCION_EI", 6, "Protección contra incendios",
           "Tramo con conducto EI o foseado (EI, solución y motivo)"),
    "sector": ("RA_SECTORES", 1, "Protección contra incendios",
               "Zona de incendio propuesta (paredes con EI), a validar por el técnico"),
    "boca": ("RA_EXPULSION", 1, "Zonas comunes", "Boca de expulsión en cubierta y radio de 3 m (HS 3, 3.2.1.4)"),
    "ruido": ("RA_RUIDO", 1, "Ruido", "Punto de comprobación de ruido"),
    "cfd": ("RA_CFD", 9, "CFD", "Resultado CFD (velocidad a 1,7 m, flechas, líneas de corriente)"),
}
#: capas que el cuadro ofrece, en orden, con su nombre para el técnico (CFD apagada por defecto)
LAYER_CHOICES: List[Tuple[str, str, bool]] = [
    ("RA_ZONA_GARAJE", "Zona de garaje", True), ("RA_LOCALES", "Locales de zonas comunes", True),
    ("RA_VIVIENDAS", "Locales de vivienda (VMC)", True), ("RA_ESTRUCTURA", "Vigas y pilares", True),
    ("RA_EQUIPOS", "Ventiladores", True), ("RA_ACCESORIOS", "Silenciadores, compuertas y piezas", True),
    ("RA_PROTECCION_EI", "Conductos EI y foseados", True), ("RA_SECTORES", "Sectores de incendio", True), ("RA_ADMISION_NATURAL", "Admisión natural", True),
    ("RA_DETECCION", "Detección CO / NO₂", True),
    ("RA_ELECTRICO", "Cuadros eléctricos", True), ("RA_RUIDO", "Puntos de ruido", True),
    ("RA_EXPULSION", "Bocas de expulsión en cubierta (radio 3 m)", True),
    ("RA_ZONAS_EXTRACCION", "Zonas de extracción (Voronoi)", False),
    ("RA_ZONAS_DETECCION", "Cobertura de detectores (Voronoi)", False), ("RA_CFD", "Resultado CFD", False),
]
SYMBOL = 300.0          # mm: tamaño de los símbolos (como el de las rejillas)


@dataclass
class Extra:
    kind: str
    z: float                                   # cota (para repartir por plantas)
    polys: List[List[Pt]] = field(default_factory=list)   # contornos o líneas en planta (mm)
    closed: bool = True
    at: Optional[Pt] = None                    # dónde va la marca
    mark: str = ""                             # marca corta (D-01, CM-1…)
    data: str = ""                             # dato para la leyenda (modelo, medida, caudal…)

    @property
    def layer(self) -> str:
        return KINDS[self.kind][0]


def circle(c: Pt, r: float, n: int = 16) -> List[Pt]:
    return [(c[0] + r * math.cos(2 * math.pi * k / n), c[1] + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def square(c: Pt, r: float) -> List[Pt]:
    return [(c[0] - r, c[1] - r), (c[0] + r, c[1] - r), (c[0] + r, c[1] + r), (c[0] - r, c[1] + r)]


def triangle(c: Pt, r: float) -> List[Pt]:
    return [(c[0] - r, c[1] - r * 0.8), (c[0] + r, c[1] - r * 0.8), (c[0], c[1] + r)]


def symbol(kind: str, c: Pt, scale: float = 1.0) -> List[List[Pt]]:
    """Símbolo en planta de un elemento puntual (criterio RedAire)."""
    r = SYMBOL / 2 / (scale or 1.0)
    if kind == "detector":
        return [circle(c, r)]
    if kind == "central":
        return [square(c, r * 1.4), square(c, r * 0.7)]
    if kind == "panel de alarma":
        return [triangle(c, r * 1.2)]
    if kind in ("cuadro", "bomberos"):
        b = [(c[0] - r * 1.6, c[1] - r * 0.6), (c[0] + r * 1.6, c[1] - r * 0.6),
             (c[0] + r * 1.6, c[1] + r * 0.6), (c[0] - r * 1.6, c[1] + r * 0.6)]
        return [b] + ([[(c[0] - r * 1.6, c[1] - r * 0.6), (c[0] + r * 1.6, c[1] + r * 0.6)]]
                      if kind == "bomberos" else [])
    if kind == "ruido":
        return [circle(c, r), circle(c, r * 0.5)]
    if kind == "natural":
        return [[(c[0] - r * 1.5, c[1] - r * 0.3), (c[0] + r * 1.5, c[1] - r * 0.3),
                 (c[0] + r * 1.5, c[1] + r * 0.3), (c[0] - r * 1.5, c[1] + r * 0.3)]]
    return [square(c, r * 0.8)]


def legend(extras: List[Extra]) -> List[Tuple[str, List[str], List[List[str]]]]:
    """Tablas de la leyenda de lo que no es conducto: una fila por tipo y dato, con sus marcas y unidades."""
    groups: Dict[Tuple[str, str, str], List[str]] = {}
    for e in extras:
        if e.kind in ("zona_extraccion", "zona_deteccion", "cfd", "viga", "pilar", "zona") and not e.mark:
            groups.setdefault((KINDS[e.kind][2], KINDS[e.kind][3], ""), [])
            continue
        groups.setdefault((KINDS[e.kind][2], KINDS[e.kind][3], e.data), []).append(e.mark)
    if not groups:
        return []
    rows = []
    for (grp, desc, data), marks in sorted(groups.items()):
        marks = sorted(m for m in marks if m)
        rows.append([", ".join(marks) or "-", desc + (f" ({data})" if data else ""), str(len(marks) or "-")])
    return [("Garaje, equipos y accesorios", ["Marcas", "Elemento", "Uds."], rows)]


def by_floor(extras: List[Extra], cotas: List[Tuple[str, float]]) -> Dict[str, List[Extra]]:
    """Reparte por plantas como las etiquetas: la más alta con cota ≤ z."""
    if not cotas:
        return {"": list(extras)}
    cs = sorted(cotas, key=lambda kv: kv[1])
    out: Dict[str, List[Extra]] = {name: [] for name, _ in cs}
    for e in extras:
        name = cs[0][0]
        for n, z in cs:
            if z <= e.z + 1.0:
                name = n
        out[name].append(e)
    return out


def layers_used(extras: List[Extra]) -> Dict[str, int]:
    return {KINDS[e.kind][0]: KINDS[e.kind][1] for e in extras}
