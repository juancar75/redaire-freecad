# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometría de un recuperador de calor: caja y sus cuatro bocas (sin FreeCAD).

Disposición genérica (criterio, la de los planos de Luymar UR-EC, S&P CAD-COMPACT y ARFIT
ECOEVO 3 horizontal): el largo del equipo va en X local; en la cara del lado exterior (x = -L/2)
están la **admisión** (aire exterior, y > 0) y la **expulsión** (y < 0); en la cara del lado
interior (x = +L/2), la **impulsión** (y > 0) y el **retorno** (y < 0). Cada boca sale un
cuello (``SPIGOT`` mm) y la red se conecta en su punta.
"""
import math
import re
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

SPIGOT = 150.0                  # largo del cuello de cada boca (mm)
DEFAULT_SIZE = (1000.0, 1000.0, 400.0)
# boca -> (cara: -1 exterior / +1 interior, lado: +1 / -1 en Y)
LAYOUT = {"admision": (-1, 1), "expulsion": (-1, -1), "impulsion": (1, 1), "retorno": (1, -1)}
NAMES = {"admision": "Admisión (aire exterior)", "expulsion": "Expulsión", "impulsion": "Impulsión",
         "retorno": "Retorno / extracción"}


@dataclass
class Port:
    """Boca del recuperador: punto de la cara, punta del cuello (donde empieza la red) y sentido."""
    side: str
    face: Tuple[float, float, float]
    tip: Tuple[float, float, float]
    direction: Tuple[float, float, float]
    shape: str                   # "circular" o "rectangular"
    d: float = 0.0               # Ø (circular)
    w: float = 0.0               # ancho (rectangular, en Y)
    h: float = 0.0               # alto (rectangular, en Z)


def parse_connection(text: Optional[str]):
    """'Ø315' -> ('circular', 315); '570x375' -> ('rectangular', 570, 375); None si no se entiende."""
    t = (text or "").replace(" ", "").lower()
    m = re.search(r"(?:ø|d=?)(\d+(?:[.,]\d+)?)", t)
    if m:
        return ("circular", float(m.group(1).replace(",", ".")))
    m = re.search(r"(\d+)x(\d+)", t)
    if m:
        return ("rectangular", float(m.group(1)), float(m.group(2)))
    return None


def _rot(p, angle_deg):
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)
    return (p[0] * c - p[1] * s, p[0] * s + p[1] * c, p[2])


def ports(size_mm=None, connection: Optional[str] = None, origin=(0.0, 0.0, 0.0),
          angle_deg: float = 0.0, layout: Optional[dict] = None, offset_mm: Optional[float] = None) -> Dict[str, Port]:
    """Las cuatro bocas en coordenadas absolutas (equipo centrado en ``origin``, girado en Z).

    ``layout``: disposición de la versión del catálogo (``layouts`` del JSON: boca -> [cara, lado]); sin ella, la
    genérica. ``offset_mm``: del eje de la boca al costado del equipo, si el catálogo lo acota."""
    L, W, H = (float(v) for v in (size_mm or DEFAULT_SIZE))
    con = parse_connection(connection) or ("circular", min(W / 2, H) * 0.8)
    if con[0] == "circular":
        d = min(con[1], W / 2 - 20, H - 20)
        w = h = d
    else:
        w, h = min(con[1], W / 2 - 20), min(con[2], H - 20)
        d = 0.0
    out = {}
    y = W / 2 - offset_mm if offset_mm else W / 4
    lay = layout or LAYOUT
    for side in LAYOUT:
        fx, sy = lay[side]
        face = (fx * L / 2, sy * y, 0.0)
        tip = (fx * (L / 2 + SPIGOT), sy * y, 0.0)
        f, t = _rot(face, angle_deg), _rot(tip, angle_deg)
        dr = _rot((float(fx), 0.0, 0.0), angle_deg)
        out[side] = Port(side, tuple(o + v for o, v in zip(origin, f)), tuple(o + v for o, v in zip(origin, t)),
                         dr, con[0], d, w, h)
    return out


def ports_text(pts: Dict[str, Port]) -> str:
    """Texto de las bocas para la propiedad del equipo (mm)."""
    rows = []
    for side in ("admision", "impulsion", "retorno", "expulsion"):
        p = pts[side]
        size = f"Ø{p.d:.0f}" if p.shape == "circular" else f"{p.w:.0f}x{p.h:.0f}"
        rows.append(f"{NAMES[side]}: {size} en ({p.tip[0]:.0f}, {p.tip[1]:.0f}, {p.tip[2]:.0f})")
    return " | ".join(rows)
