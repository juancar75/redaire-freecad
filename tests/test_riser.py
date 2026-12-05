# SPDX-License-Identifier: GPL-3.0-or-later
"""Montante entre plantas (core/riser.py)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import riser as r  # noqa: E402

LINES = [((0, 0, -700), (10000, 0, -700)),              # sótano, conducto de extracción
         ((0, 0, 2800), (0, 5000, 2800)),               # planta baja
         ((3000, 3000, -3000), (3000, 3000, 0))]        # vertical: no engancha


def test_cotas():
    assert r.heights(-3000, 2300, 0, 2800) == (-700, 2800)
    with pytest.raises(ValueError):
        r.heights(0, 2800, 0, 2800)


def test_engancha_extremo_tramo_o_libre():
    s = r.snap((9700, 200), -700, LINES)
    assert s.kind == "extremo" and s.point == (10000, 0, -700) and s.index == 0
    s = r.snap((5000, 300), -600, LINES)
    assert s.kind == "tramo" and s.point == (5000, 0, -700)
    assert r.snap((5000, 900), -700, LINES).kind == "libre"
    assert r.snap((5000, 100), 1500, LINES).kind == "libre"          # otra cota


def test_montante_conectado_en_las_dos_plantas():
    a, b, s0, s1 = r.plan((150, 4800), -700, 2800, LINES)
    assert s0.kind == "libre" and s1.kind == "extremo" and a == (0, 5000, -700) and b == (0, 5000, 2800)
    a, b, s0, s1 = r.plan((9800, 100), -700, 2800, LINES)
    assert s0.kind == "extremo" and s1.kind == "libre" and a == (10000, 0, -700) and b == (10000, 0, 2800)
    txt = r.describe("Sótano 1", "Planta baja", a, b, s0, s1)
    assert "3500 mm" in txt and "sube" in txt and "traza el conducto" in txt
