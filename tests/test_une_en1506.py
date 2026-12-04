# SPDX-License-Identifier: GPL-3.0-or-later
"""UNE-EN 1506:2007: serie de diámetros, radio de codos, reducciones y T."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import load_config  # noqa: E402
from redaire.core.une_en1506 import (SERIES, elbow_radius_mm, overlap_mm, reduction_length_mm,  # noqa: E402
                                     tee_min_body_mm)


def test_series_table_1_and_config():
    assert 180 not in SERIES and 224 not in SERIES and 280 not in SERIES     # no son de la norma
    assert {150, 300, 355, 450, 560, 710, 900, 1120} <= set(SERIES)          # complementarios
    assert set(load_config()["circular_diameters"]) <= set(SERIES)


def test_elbow_overlap_reduction_tee():
    assert elbow_radius_mm(100) == 100 and elbow_radius_mm(80) == 100 and elbow_radius_mm(315) == 315
    assert (overlap_mm(315), overlap_mm(400), overlap_mm(1000)) == (25, 50, 100)
    # 400 -> 315 con α = 30°: cono 85/(2·tg 15°) + 2·50
    assert reduction_length_mm(400, 315, 30) == pytest.approx(85 / (2 * 0.2679492) + 100, rel=1e-5)
    assert tee_min_body_mm(200) == 220
    assert load_config()["une100717"]["tee_body_extra"] * 1000 >= 20         # nuestro cuerpo cumple el mínimo


def test_round_elbows_use_r_equal_d():
    from redaire.core import Network, solve
    net = Network.from_lines([((0, 0, 0), (5000, 0, 0)), ((5000, 0, 0), (5000, 4000, 0))])
    net.set_source((0, 0, 0))
    net.add_terminal((5000, 4000, 0), 800, 20)
    f = next(f for f in solve(net).fittings.values() if f.kind == "codo")
    assert f.rd == 1.0 and "UNE-EN 1506" in f.detail
    cfg = load_config()
    cfg["fittings"]["round_elbow_radius"] = "SMACNA C-7"
    f = next(f for f in solve(net, cfg).fittings.values() if f.kind == "codo")
    assert "UNE-EN 1506" not in f.detail


def test_flexible_outside_en13180_warns():
    from redaire.core import Network, Settings, solve
    net = Network.from_lines([((0, 0, 0), (3000, 0, 0))], Settings(material="flexible"))
    net.set_source((0, 0, 0))
    net.add_terminal((3000, 0, 0), 9000, 20)
    res = solve(net)
    assert any("UNE-EN 13180" in w for w in res.warnings)


def test_en1505_rect_pairs_and_elbow_radius():
    from redaire.core.sizing import candidates
    from redaire.core.une_en1506 import rect_elbow_center_radius_mm, rect_is_standard
    cfg = load_config()
    cands = candidates("rectangular", cfg, None, 4.0)
    assert cands and all(rect_is_standard(c.a, c.b) for c in cands)
    assert not any(550 in (c.a, c.b) or 350 in (c.a, c.b) for c in cands)
    assert rect_is_standard(2000, 500) and not rect_is_standard(2000, 400)
    cfg["rect_series"] = "paso 50"
    assert any(550 in (c.a, c.b) for c in candidates("rectangular", cfg, None, 4.0))
    assert rect_elbow_center_radius_mm(150, 1.0) == 175      # r interior 100 mm: R = 75 + 100
    assert rect_elbow_center_radius_mm(400, 1.0) == 400      # R/W 1 ya da r interior 200 mm
