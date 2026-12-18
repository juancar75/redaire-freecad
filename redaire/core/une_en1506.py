# SPDX-License-Identifier: GPL-3.0-or-later
"""UNE-EN 1506:2007 (circular) y UNE-EN 1505 (rectangular): dimensiones de conductos y accesorios.

Lo que usa RedAire (valores de la norma; su texto no se reproduce):

- **Diámetros** (tabla 1): recomendados (ISO 7807) y complementarios.
- **Solape de uniones** (tabla 2): l_p ≥ 25 mm hasta Ø315, ≥ 50 hasta Ø800, ≥ 100 hasta Ø1250.
- **Codos** (tabla 3): radio de curvatura r_m = 100 mm para d ≤ 100 y r_m = d para d > 100
  (R/D = 1); largo efectivo l = r_m · tg(α/2).
- **Piezas en T** (5.4.3): l1 > 0,5·d3 + r y l3 > 0,5·d1 + r con r ≥ 10 mm (embutidas); en T
  cónicas, s > 0,15·d3 en lugar de r.
- **Reducciones** (5.4.5, fig. 8): l = (d1 − d2) / (2·tg(α/2)) en concéntricas y l = (d1 − d2) / tg α en
  excéntricas (una generatriz recta), 15° < α < 60° (hasta Ø315, embutidas, hasta 90°).
  Contrastado con el texto completo de la norma (18/12/2026): diámetros (tabla 1), solapes (tabla 2), codos
  (tabla 3, l = r_m·tg(α/2); segmentados: 90° con tres segmentos como mínimo, 45° y 30° con dos), ramales y T
  (figs. 4 a 6) y cierres (5.4.6).
"""
from __future__ import annotations

import math

NORM = "UNE-EN 1506:2007"

SERIES_R = [63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250]
SERIES_A = [150, 300, 355, 450, 560, 710, 900, 1120]
SERIES = sorted(SERIES_R + SERIES_A)


def overlap_mm(d: float) -> float:
    """Solape mínimo de la unión por recubrimiento, l_p (tabla 2)."""
    return 25.0 if d <= 315 else 50.0 if d <= 800 else 100.0


def elbow_radius_mm(d: float) -> float:
    """Radio de curvatura del codo r_m (tabla 3)."""
    return 100.0 if d <= 100 else float(d)


def reduction_length_mm(d1: float, d2: float, alpha_deg: float = 30.0, with_overlaps: bool = True) -> float:
    """Largo de una reducción concéntrica: tramo cónico (5.4.5) + los dos solapes de unión."""
    a = max(15.0, min(60.0, alpha_deg))
    cone = abs(d1 - d2) / (2 * math.tan(math.radians(a) / 2))
    return cone + (2 * overlap_mm(max(d1, d2)) if with_overlaps else 0.0)


def eccentric_reduction_length_mm(d1: float, d2: float, alpha_deg: float = 30.0, with_overlaps: bool = True) -> float:
    """Largo de una reducción excéntrica (fig. 8 b): l = (d1 − d2) / tg α, más los dos solapes de unión."""
    a = max(15.0, min(60.0, alpha_deg))
    cone = abs(d1 - d2) / math.tan(math.radians(a))
    return cone + (2 * overlap_mm(max(d1, d2)) if with_overlaps else 0.0)


def tee_min_body_mm(d_branch: float, r: float = 10.0) -> float:
    """Largo mínimo del cuerpo de una T embutida: 2·l1 con l1 > 0,5·d3 + r (r ≥ 10 mm)."""
    return d_branch + 2 * max(r, 10.0)


# ----------------------------------------------------------------- UNE-EN 1505 (rectangular)
NORM_RECT = "UNE-EN 1505:1998"
# Tabla 1: lado mayor -> lados menores normalizados (mm)
RECT_PAIRS = {
    200: (100, 150, 200), 250: (100, 150, 200, 250), 300: (100, 150, 200, 250, 300),
    400: (100, 150, 200, 250, 300, 400), 500: (150, 200, 250, 300, 400, 500),
    600: (150, 200, 250, 300, 400, 500, 600), 800: (200, 250, 300, 400, 500, 600, 800),
    1000: (250, 300, 400, 500, 600, 800, 1000), 1200: (300, 400, 500, 600, 800, 1000, 1200),
    1400: (400, 500, 600, 800, 1000, 1200), 1600: (400, 500, 600, 800, 1000, 1200),
    1800: (500, 600, 800, 1000, 1200), 2000: (500, 600, 800, 1000, 1200),
}


def rect_is_standard(w: float, h: float) -> bool:
    """¿La sección w×h (en cualquier orden) está en la tabla 1 de UNE-EN 1505?"""
    big, small = max(w, h), min(w, h)
    return small in RECT_PAIRS.get(big, ())


def rect_elbow_center_radius_mm(a: float, rw: float = 1.0) -> float:
    """Radio al eje de un codo rectangular: R/W de la configuración, con el radio interior mínimo
    de 100 mm de UNE-EN 1505 (figura 3: r ≥ 100 mm) -> R ≥ 0,5·a + 100."""
    return max(rw * a, 0.5 * a + 100.0)
