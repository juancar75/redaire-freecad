# SPDX-License-Identifier: GPL-3.0-or-later
"""Zonas de mantenimiento: el espacio libre que hay que dejar junto a cada equipo y compuerta para
cambiar filtros, maniobrar válvulas, revisar o rearmar compuertas cortafuegos y desmontar piezas.

Sin FreeCAD. Cada zona es un rectángulo en planta pegado a un lado del equipo, con su fondo y la
fuente del dato. Si el fabricante no da la distancia se usa ``CRITERIO_MM`` y la zona sale marcada
«PENDIENTE» (no es un dato del fabricante). Se dibujan en las láminas (capa RA_MANTENIMIENTO,
rayadas) y se comprueba que ningún conducto pase por dentro.

Datos (página del documento del fabricante):

* Daikin FWD-AT/AF (fancoil de conductos): plano de instalación 4TW60229-3, hoja C («ducted unit with
  filter only»): 500 mm libres del lado de las conexiones de agua y 200 mm del lado opuesto (para
  desmontar batería o ventilador); hay que prever la extracción del filtro y llegar al equipo para
  quitar los paneles. Hoja E (con válvulas): 500 mm desde las válvulas, unos 720 mm en total.
* ARFIT ECOEVO 3: catálogo, p. 135 (Dimensiones): «distancia para el mantenimiento y el acceso al
  equipo: 750 mm», del lado de las puertas.
* S&P CAD-COMPACT: manual de instrucciones (Ins_CAD-COMPACT_BASIC_es), p. 12, «Cotas libres para
  mantenimiento» (vista superior, accesos laterales a filtros, intercambiador y ventiladores): la cota
  C del intercambiador es 500 mm para «inspección o limpieza in situ (recomendado)» en todos los
  modelos (el desmontaje del intercambiador, «no recomendado», pide 550 a 1020 según modelo); las
  cotas de filtros (B) y ventiladores (F) son 300 a 450 mm, menores. Se toman 500 mm en el lateral.
  Filtros por los dos paneles del lateral del armario eléctrico (p. 37).
* Luymar UR-EC: manual de instalación de recuperadores UR-EC, apartado 10 «Mantenimiento y
  recomendaciones», tabla por modelo: UR-800/1200 500 mm, UR-1800 650, UR-2200/2800 800,
  UR-3400/4200/5200 850, UR-6500 900. Puertas de inspección en el lateral largo (catálogo UR-EC 2020,
  fotografía del UR-2200-EC, p. 34), el de las conexiones eléctricas (cuadro). Leído del texto del manual (la cabecera de la tabla no se ve en el
  texto extraído: es la tabla del apartado de mantenimiento).
* Compuertas cortafuegos Koolair FDR-3G / FDS-3G: el mecanismo debe quedar «en una posición que
  garantice un acceso fácil para inspección» (FDR-3G p. 22, FDS-3G p. 28); revisión mínima cada 12
  meses (FDS-3G p. 9). Koolair no da una distancia libre; la UNE-EN 12097 (4.3, p. 10) pide acceso a
  ambos lados de la compuerta con las aberturas de sus tablas 1 y 2. La zona de la compuerta es por
  eso la que hay que poder alcanzar desde abajo (trampilla): la compuerta y sus dos registros de
  4.3 (core/registros.py), a lo ancho del conducto.
* Ventiladores S&P CVHT y CHGT: ver core/fan_geom.py (CHGT: barrido de sus puertas de inspección a
  ambos lados; CVHT: lado de la transmisión, sin distancia del fabricante).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

Pt = Tuple[float, float]
CRITERIO_MM = 600.0          # solo para equipos sin datos en DATA (familia o modelo desconocidos): PENDIENTE

#: datos por familia: lados de servicio con su fondo (mm)
DATA: Dict[str, dict] = {
    "daikin_fwd": {"fuente": "Daikin FWD 4TW60229-3, hoja C",
                   "agua": 500.0, "opuesto": 200.0, "agua_con_valvulas": 720.0,
                   "nota": "prever extracción del filtro y desmontaje de paneles (trampilla bajo el equipo)"},
    "arfit_ecoevo3": {"fuente": "ARFIT ECOEVO 3, catálogo p. 135", "puertas": 750.0,
                      "nota": "lado de las puertas de registro"},
    "sp_cad_compact": {"fuente": "S&P CAD-COMPACT, manual p. 12 (cota C)", "puertas": 500.0,
                       "nota": "inspección y limpieza in situ; filtros por el lateral del armario eléctrico (p. 37)"},
    "luymar_ur_ec": {"fuente": "Luymar UR-EC, manual de instalación ap. 10",
                     "por_modelo": {"UR-800-EC": 500.0, "UR-1200-EC": 500.0, "UR-1800-EC": 650.0,
                                    "UR-2200-EC": 800.0, "UR-2800-EC": 800.0, "UR-3400-EC": 850.0,
                                    "UR-4200-EC": 850.0, "UR-5200-EC": 850.0, "UR-6500-EC": 900.0},
                     "nota": "puertas de inspección en el lateral largo de las conexiones eléctricas"},
    "koolair_cortafuegos": {"fuente": "Koolair FDR-3G p. 22 / FDS-3G pp. 9 y 28; UNE-EN 12097 4.3 (p. 10)",
                            "nota": "mecanismo accesible; inspección mínima cada 12 meses; acceso a ambos lados"},
}


@dataclass
class Zone:
    """Zona de mantenimiento en planta."""
    ref: str                      # ZM-01...
    owner: str                    # equipo o compuerta
    purpose: str                  # para qué (filtros, válvulas, rearme...)
    poly: List[Pt]
    depth: float                  # mm
    source: str
    pending: bool = False         # sin dato del fabricante: fondo por criterio
    note: str = ""
    clashes: List[str] = field(default_factory=list)
    z: float = 0.0                # cota del equipo (para repartir por plantas)


def family_of(name: str) -> Optional[str]:
    """Clave de DATA a partir del nombre de la familia o del catálogo."""
    n = (name or "").lower()
    if "fwd" in n:
        return "daikin_fwd"
    if "ecoevo" in n or "arfit" in n:
        return "arfit_ecoevo3"
    if "cad-compact" in n or "cad compact" in n or "s&p" in n:
        return "sp_cad_compact"
    if "luymar" in n or "ur-ec" in n or "ur_ec" in n:
        return "luymar_ur_ec"
    if "cortafuegos" in n or "fds" in n or "fdr" in n or "koolair" in n:
        return "koolair_cortafuegos"
    return None


def side_rect(center: Pt, ux: Pt, L: float, W: float, side: str, depth: float, extra: float = 0.0) -> List[Pt]:
    """Rectángulo de fondo ``depth`` pegado al lado ``side`` de una caja L (según ux) x W en planta.
    side: «+Y»/«-Y» (lados largos, a la izquierda/derecha de ux) o «+X»/«-X» (testeros). ``extra``:
    lo que sobresale la zona por cada extremo del lado."""
    cx, cy = center
    vx, vy = -ux[1], ux[0]                       # +Y local
    if side in ("+Y", "-Y"):
        s = 1 if side == "+Y" else -1
        a, b = -L / 2 - extra, L / 2 + extra
        d0, d1 = s * W / 2, s * (W / 2 + depth)
        pts = [(a, d0), (b, d0), (b, d1), (a, d1)]
    else:
        s = 1 if side == "+X" else -1
        a, b = -W / 2 - extra, W / 2 + extra
        d0, d1 = s * L / 2, s * (L / 2 + depth)
        pts = [(d0, a), (d1, a), (d1, b), (d0, b)]
    return [(cx + x * ux[0] + y * vx, cy + x * ux[1] + y * vy) for x, y in pts]


def equipment_zones(owner: str, family: str, center: Pt, ux: Pt, L: float, W: float,
                    sides: Sequence[str], water_side: str = "-Y", valves: bool = False,
                    model: str = "") -> List[Zone]:
    """Zonas de un equipo (recuperador o fancoil). ``sides``: lados de servicio elegidos («+Y»…);
    para Daikin FWD, ``water_side`` es el de las conexiones de agua y el opuesto lleva 200 mm."""
    d = DATA.get(family or "", {})
    out: List[Zone] = []
    if family == "daikin_fwd":
        opp = {"-Y": "+Y", "+Y": "-Y", "-X": "+X", "+X": "-X"}[water_side]
        dw = d["agua_con_valvulas"] if valves else d["agua"]
        src = d["fuente"] + (" y hoja E (con válvulas)" if valves else "")
        out.append(Zone("", owner, "conexiones de agua y válvulas", side_rect(center, ux, L, W, water_side, dw),
                        dw, src, note=d["nota"]))
        out.append(Zone("", owner, "desmontaje de batería y ventilador", side_rect(center, ux, L, W, opp, d["opuesto"]),
                        d["opuesto"], d["fuente"]))
        return out
    depth = d.get("puertas")
    if depth is None and model:
        depth = (d.get("por_modelo") or {}).get(model)
    for sd in sides or ["-Y"]:
        out.append(Zone("", owner, "puertas de registro: filtros, ventiladores, intercambiador",
                        side_rect(center, ux, L, W, sd, depth or CRITERIO_MM), depth or CRITERIO_MM,
                        d.get("fuente", "sin datos del fabricante"), depth is None, d.get("nota", "")))
    return out


def fan_zones(owner: str, box, center: Pt, ux: Pt) -> List[Zone]:
    """Zonas de un ventilador de catálogo (core/fan_geom.FanBox): los lados de servicio con el fondo del
    fabricante o, si no lo da, ``CRITERIO_MM`` marcado PENDIENTE."""
    depth = box.service_depth
    out = []
    for sd in box.service_sides:
        if sd == "bajo":                          # acceso desde abajo a toda la planta del equipo
            poly = side_rect(center, ux, box.L, 0.0, "+Y", box.W)
            vx, vy = -ux[1], ux[0]
            poly = [(x - vx * box.W / 2, y - vy * box.W / 2) for x, y in poly]
            out.append(Zone("", owner, box.service_purpose, poly, box.W, box.source, False, box.note))
            continue
        out.append(Zone("", owner, box.service_purpose, side_rect(center, ux, box.L, box.W, sd, depth or CRITERIO_MM),
                        depth or CRITERIO_MM, box.source, depth is None, box.note))
    return out


def damper_zone(owner: str, center: Pt, ux: Pt, length: float, width: float, reach: float) -> Zone:
    """Zona de la compuerta cortafuegos: la compuerta (``length``) y, por cada lado, ``reach`` (hasta el
    borde lejano de su registro de 4.3), a lo ancho del conducto: lo que debe alcanzarse desde abajo."""
    d = DATA["koolair_cortafuegos"]
    poly = side_rect(center, ux, length + 2 * reach, 0.0, "+Y", width)
    vx, vy = -ux[1], ux[0]
    poly = [(x - vx * width / 2, y - vy * width / 2) for x, y in poly]      # centrada en el eje
    return Zone("", owner, "compuerta cortafuegos: mecanismo, ventana y registros", poly, width, d["fuente"],
                False, d["nota"])


def number(zones: List[Zone]) -> List[Zone]:
    for k, z in enumerate(zones, 1):
        z.ref = f"ZM-{k:02d}"
    return zones


# ------------------------------------------------------------------ geometría
def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def inside(p: Pt, poly: Sequence[Pt]) -> bool:
    """Punto dentro de un polígono convexo (cualquier sentido)."""
    s = [_cross(poly[i], poly[(i + 1) % len(poly)], p) for i in range(len(poly))]
    return all(x >= -1e-9 for x in s) or all(x <= 1e-9 for x in s)


def clip_convex(p: Pt, q: Pt, poly: Sequence[Pt]) -> Optional[Tuple[Pt, Pt]]:
    """Recorta el segmento pq a un polígono convexo (Cyrus-Beck); None si queda fuera."""
    n = len(poly)
    area = sum(_cross(poly[0], poly[i], poly[(i + 1) % n]) for i in range(1, n - 1))
    sgn = 1.0 if area > 0 else -1.0
    t0, t1 = 0.0, 1.0
    d = (q[0] - p[0], q[1] - p[1])
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        nx, ny = -(b[1] - a[1]) * sgn, (b[0] - a[0]) * sgn          # normal hacia dentro
        num = nx * (p[0] - a[0]) + ny * (p[1] - a[1])
        den = nx * d[0] + ny * d[1]
        if abs(den) < 1e-12:
            if num < 0:
                return None
            continue
        t = -num / den
        if den > 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (p[0] + d[0] * t0, p[1] + d[1] * t0), (p[0] + d[0] * t1, p[1] + d[1] * t1)


def hatch(poly: Sequence[Pt], step: float, angle_deg: float = 45.0) -> List[Tuple[Pt, Pt]]:
    """Rayado de un polígono convexo: líneas a ``angle_deg`` cada ``step``."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    nx, ny = -dy, dx
    proj = [x * nx + y * ny for x, y in poly]
    lo, hi = min(proj), max(proj)
    big = 1e7
    out = []
    k = math.ceil(lo / step)
    while k * step <= hi:
        c = k * step
        p = (nx * c - dx * big, ny * c - dy * big)
        q = (nx * c + dx * big, ny * c + dy * big)
        seg = clip_convex(p, q, poly)
        if seg is not None:
            out.append(seg)
        k += 1
    return out


def clashes(zone: Zone, segments: Sequence[Tuple[str, Pt, Pt]]) -> List[str]:
    """Referencias de los tramos (ref, a, b) que pasan por dentro de la zona."""
    out = []
    for ref, a, b in segments:
        c = clip_convex(a, b, zone.poly)
        if c is not None and math.dist(*c) > 50.0:          # más de 5 cm dentro (criterio)
            out.append(ref)
    return out


def legend_rows(zones: List[Zone]) -> List[List[str]]:
    return [[z.ref, z.owner, z.purpose, f"{z.depth:.0f}" + (" (criterio)" if z.pending else ""),
             ", ".join(z.clashes) if z.clashes else "-", z.source + (" · PENDIENTE" if z.pending else "")]
            for z in zones]


LEGEND_HEAD = ["Zona", "Equipo", "Para", "Fondo (mm)", "Interfiere", "Fuente"]
