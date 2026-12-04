# SPDX-License-Identifier: GPL-3.0-or-later
"""Terminales en serie a lo largo de un conducto (como «rejillas en conducto» de EasyDuct).

Python puro: dado un tramo recto (a → b) devuelve dónde va cada terminal y, para las rejillas
laterales, el cuello que las une al conducto. La parte de FreeCAD (gui/series_tool.py) solo crea
las líneas y los terminales.

Modos
-----
* ``rejilla``: rejilla de pared en el **lateral** del conducto. Cuello horizontal y perpendicular
  al eje, de ``cuello`` mm desde el eje (el solver lo hace de la medida de la rejilla y lo mide
  como injerto recto). En un montante el cuello va según X global.
* ``difusor``: difusor de techo a ``separacion`` mm del eje en planta, con la cara a la cota
  ``cota_cara``. La conexión (te, ramal y boca del plenum) la hace luego ``core/connect.py``.
  Con separación 0 el difusor queda bajo el conducto y se conecta por arriba.

Reparto
-------
Las posiciones se reparten a lo largo del eje dejando ``margen_inicio`` desde ``a`` y
``margen_fin`` hasta ``b`` (n = 1: en el centro del tramo útil). Lado: ``izquierda`` o
``derecha`` (mirando de a hacia b), ``alterno`` (empieza por la izquierda) o ``ambos`` (dos
terminales enfrentados en cada posición; con difusores, una fila a cada lado).

Criterios RedAire (ninguna norma los fija): márgenes por defecto 1000 mm, cuello 500 mm,
separación de difusores 1500 mm. Las reglas de colocación del solver (alto de la rejilla,
distancia a piezas) se comprueban después, al calcular.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

Vec = Tuple[float, float, float]

MODES = ("rejilla", "difusor")
SIDES = ("alterno", "izquierda", "derecha", "ambos")
MIN_SPACING_MM = 300.0          # aviso si dos posiciones quedan más cerca (criterio)


@dataclass
class SeriesItem:
    """Un terminal: punto donde va (cara de la rejilla o del difusor) y líneas de cuello a crear."""
    point: Vec
    lines: List[Tuple[Vec, Vec]] = field(default_factory=list)
    side: int = 1                   # +1 izquierda, −1 derecha
    along: float = 0.0              # mm desde a


@dataclass
class SeriesLayout:
    items: List[SeriesItem]
    warnings: List[str] = field(default_factory=list)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b, k=1.0):
    return (a[0] + k * b[0], a[1] + k * b[1], a[2] + k * b[2])


def _norm(v):
    m = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    if m < 1e-9:
        raise ValueError("tramo de longitud nula")
    return (v[0] / m, v[1] / m, v[2] / m)


def positions(length: float, n: int, margin_start: float, margin_end: float) -> List[float]:
    """Distancias desde el inicio del tramo (mm) de n posiciones repartidas por igual."""
    if n < 1:
        raise ValueError("hace falta al menos un terminal")
    useful = length - margin_start - margin_end
    if useful < 0:
        raise ValueError(f"el tramo ({length:.0f} mm) es más corto que los márgenes "
                         f"({margin_start:.0f} + {margin_end:.0f} mm)")
    if n == 1:
        return [margin_start + useful / 2]
    step = useful / (n - 1)
    return [margin_start + i * step for i in range(n)]


def side_vector(u: Vec) -> Vec:
    """Horizontal a la izquierda del eje u (mirando hacia u); en un montante, X global."""
    h = (-u[1], u[0], 0.0)
    if math.hypot(h[0], h[1]) < 1e-6:
        return (1.0, 0.0, 0.0)
    return _norm(h)


def layout(a: Vec, b: Vec, n: int, mode: str = "rejilla", side: str = "alterno",
           margin_start: float = 1000.0, margin_end: float = 1000.0, cuello: float = 500.0,
           separacion: float = 1500.0, cota_cara: Optional[float] = None) -> SeriesLayout:
    """Posiciones de n terminales a lo largo del tramo a → b (ver la cabecera del módulo)."""
    if mode not in MODES:
        raise ValueError(f"modo desconocido: {mode}")
    if side not in SIDES:
        raise ValueError(f"lado desconocido: {side}")
    d = _sub(b, a)
    length = math.sqrt(sum(c * c for c in d))
    u = _norm(d)
    s = side_vector(u)
    warns: List[str] = []
    pos = positions(length, n, margin_start, margin_end)
    if len(pos) > 1 and pos[1] - pos[0] < MIN_SPACING_MM:
        warns.append(f"separación entre terminales {pos[1] - pos[0]:.0f} mm < {MIN_SPACING_MM:.0f} mm")
    if mode == "rejilla" and cuello <= 0:
        raise ValueError("el cuello tiene que ser mayor que 0")
    if mode == "difusor" and cota_cara is None:
        raise ValueError("falta la cota de la cara del difusor")
    items: List[SeriesItem] = []
    for i, t in enumerate(pos):
        c = _add(a, u, t)
        sides = {"izquierda": [1], "derecha": [-1], "ambos": [1, -1]}.get(side, [1 if i % 2 == 0 else -1])
        for sg in sides:
            if mode == "rejilla":
                end = _add(c, s, sg * cuello)
                items.append(SeriesItem(end, [(c, end)], sg, t))
            else:
                p = _add(c, s, sg * separacion)
                items.append(SeriesItem((p[0], p[1], float(cota_cara)), [], sg, t))
            if mode == "difusor" and separacion == 0 and side == "ambos":
                break                    # bajo el conducto: uno por posición
    if mode == "difusor" and abs(u[2]) > 0.99:
        warns.append("difusores a lo largo de un montante: revisa la posición")
    return SeriesLayout(items, warns)


def split_flow(total: float, count: int) -> float:
    """Caudal por terminal al repartir un total por igual."""
    if count < 1:
        raise ValueError("hace falta al menos un terminal")
    return total / count
