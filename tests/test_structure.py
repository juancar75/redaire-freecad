# SPDX-License-Identifier: GPL-3.0-or-later
"""Vigas y pilares dibujados: huellas y aviso al trazar."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import structure as s  # noqa: E402


def test_huellas_y_cruces():
    viga = s.Element("viga", "V-1", s.beam_footprint((5000, -5000), (5000, 5000), 400), 2400, 3000)
    pilar = s.Element("pilar", "P-1", s.column_footprint((10000, 0), 400), 0, 3000)
    assert len(pilar.poly) == 4 and len(s.column_footprint((0, 0), 500, circular=True)) == 16
    # eje a 2000: bajo la viga cabe un conducto de 2·(2400-50-2000) = 700 mm de alto
    c = s.crossings((0, 0), (8000, 0), 2000, [viga, pilar])
    assert c == [(viga, 700.0)]
    assert "cabe con alto ≤ 700" in s.route_hint((0, 0), (8000, 0), 2000, [viga, pilar])
    assert "Choca con la viga" in s.route_hint((0, 0), (8000, 0), 2500, [viga])
    assert "pilar P-1" in s.route_hint((0, 0), (12000, 0), 2000, [pilar])
    assert s.route_hint((0, 1000), (4000, 1000), 2000, [viga, pilar]) == ""
    assert "INICIO" in s.tool_hint("viga", 0) and "FINAL" in s.tool_hint("viga", 1)


def test_rectangulo_orientado_de_viga_en_diagonal():
    import math
    pts = s.beam_footprint((0, 0), (6000, 6000), 300)
    r = s.oriented_rect(pts + [(3000, 3000)])
    area = abs(sum(r[i][0] * r[(i + 1) % 4][1] - r[(i + 1) % 4][0] * r[i][1] for i in range(4))) / 2
    assert abs(area - math.hypot(6000, 6000) * 300) < 1.0
