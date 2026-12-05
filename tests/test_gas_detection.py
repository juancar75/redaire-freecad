# SPDX-License-Identifier: GPL-3.0-or-later
"""Detección de gases del garaje (core/gas_detection.py)."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import gas_detection as gd  # noqa: E402


def test_reglas_por_municipio():
    m = gd.rule("Madrid")
    assert m.no2 and m.coverage and m.panels and m.co_ppm == 50 and "OCAS" in m.source and "UNE 100166" in m.source
    a = gd.rule("Alcobendas")
    assert a.no2 and "Alcobendas" in a.source
    o = gd.rule("otro")
    assert not o.no2 and o.co_ppm == 100 and gd.rule("otro", trabajadores=True).co_ppm == 50
    assert gd.rule("otro", no2=True).no2 and not gd.rule("Madrid", no2=False).no2


def test_densidad_y_malla():
    assert gd.detectors_needed(1020.65) == 6 and gd.detectors_needed(200) == 1 and gd.detectors_needed(None) == 1
    rect = [(0, 0), (50, 0), (50, 30), (0, 30)]
    pts = gd.grid(rect)
    assert len(pts) >= gd.detectors_needed(1500) and gd.coverage(rect, pts)[0] == 0
    ele = [(0, 0), (60, 0), (60, 20), (20, 20), (20, 50), (0, 50)]           # en L: sin huecos
    assert gd.coverage(ele, gd.grid(ele))[0] == 0
    bad, tot = gd.coverage(rect, [(0, 0)])
    assert bad > 0 and abs(tot - 1500) < 1e-9


def test_cableado_y_paneles():
    # central en (0,0) y dos detectores en línea: árbol 10 + 10 m, 3 bajadas de 1 m, +10 %
    assert abs(gd.cable_length((0, 0), [(10, 0), (20, 0)]) - (20 + 3) * 1.1) < 1e-9
    assert gd.panels_needed() == 1 and gd.panels_needed(120, 2) == 2 + math.ceil(120 / 50)
