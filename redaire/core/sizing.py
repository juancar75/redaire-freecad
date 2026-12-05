# SPDX-License-Identifier: GPL-3.0-or-later
"""Dimensionado de tramos con medidas normalizadas."""
from __future__ import annotations

import math
from typing import List, Optional

from .friction import pressure_gradient
from .section import Section


def oval_from_round(d: float, b: float) -> Section:
    """Oval plano fabricado aplanando un tubo de Ø d hasta eje menor b (perímetro conservado)."""
    a = b + math.pi * (d - b) / 2
    return Section("oval", round(a, 1), b)


def candidates(shape: str, cfg: dict, fixed_height: Optional[float], max_aspect: float,
               fixed_width: Optional[float] = None) -> List[Section]:
    """Secciones comerciales posibles para una forma, de la más barata a la más cara.

    Circular: diámetros de la configuración (UNE-EN 1506 tabla 1). Rectangular: pares de lados de
    la tabla 1 de UNE-EN 1505 (``rect_series`` = "UNE-EN 1505", por defecto) o cualquier par de
    ``rect_sides`` (paso de 50 mm, ``rect_series`` = "paso 50"), con altura fija opcional y
    relación de aspecto máxima, ordenadas por perímetro (chapa) y área. Oval: aplanado de cada circular con el eje menor dado.
    """
    if shape == "circular":
        return [Section("circular", d) for d in cfg["circular_diameters"]]

    if shape == "rectangular":
        std = cfg.get("rect_series", "UNE-EN 1505") == "UNE-EN 1505"
        if std:
            from .une_en1506 import RECT_PAIRS, rect_is_standard
            sides = sorted({x for big, smalls in RECT_PAIRS.items() for x in (big,) + smalls})
        else:
            sides = cfg["rect_sides"]
        heights = [fixed_height] if fixed_height else sides
        widths = [fixed_width] if fixed_width else sides
        out = []
        for h in heights:
            for w in widths:
                big, small = max(w, h), min(w, h)
                if fixed_height is None and fixed_width is None and w < h:
                    continue  # sin cota fija: ancho >= alto
                if std and not (fixed_height or fixed_width) and not rect_is_standard(w, h):
                    continue  # par de lados que no está en la tabla 1 de UNE-EN 1505 (con una cota fijada por
                    # el usuario manda su cota: se busca la otra en la serie de lados)
                if big / small <= max_aspect:
                    out.append(Section("rectangular", w, h))
        return sorted(out, key=lambda s: (s.perimeter_m, s.area_m2))

    if shape == "oval":
        minors = [fixed_height] if fixed_height else cfg["oval_minor"]
        out = []
        for b in minors:
            for d in cfg["circular_diameters"]:
                if d <= b:
                    continue
                s = oval_from_round(d, b)
                if s.a / s.b <= max_aspect + 1e-9:
                    out.append(s)
        return sorted(out, key=lambda s: (s.perimeter_m, s.area_m2))

    raise ValueError(f"Forma desconocida: {shape}")


def select(q: float, cands: List[Section], method: str, target_r: float, vmax: float,
           roughness: float, t_c: float) -> tuple[Section, bool]:
    """Primer candidato (de menor perímetro) que cumple. Devuelve (sección, cumple)."""
    if not cands:
        raise ValueError("No hay medidas candidatas (revisa la configuración)")
    for s in cands:
        if s.velocity(q) > vmax:
            continue
        if method == "friccion":
            r, *_ = pressure_gradient(s.q_one(q), s.de_mm, roughness, t_c)
            if r > target_r:
                continue
        return s, True
    # nada cumple: devuelve la mayor disponible y marca el incumplimiento
    return max(cands, key=lambda s: s.area_m2), False
