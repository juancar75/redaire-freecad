# SPDX-License-Identifier: GPL-3.0-or-later
"""Velocidad máxima por criterio acústico (guía ASHRAE de conductos, tabla 3-1)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from redaire.core import acoustic as ac, solve  # noqa: E402
from redaire.core.report import segment_rows, summary_rows  # noqa: E402
from test_core import _rect_side_grilles  # noqa: E402


def test_tabla():
    v, src = ac.vmax(35, "techo_registrable", "rectangular", "troncal")
    assert v == pytest.approx(1750 * 0.00508)                       # 8,89 m/s
    assert ac.vmax(35, "techo_registrable", "circular", "troncal")[0] == pytest.approx(3000 * 0.00508)
    assert ac.vmax(35, "visto", "rectangular", "ramal")[0] == pytest.approx(1450 * 0.00508 * 0.8)
    assert ac.vmax(25, "visto", "rectangular", "final")[0] == pytest.approx(950 * 0.00508 * 0.5)
    assert ac.vmax(40, "patinillo", "rectangular", "troncal")[0] == pytest.approx(2500 * 0.00508)  # fila 35
    assert ac.vmax(20, "patinillo", "oval", "troncal")[0] == pytest.approx(1700 * 0.00508)        # 25 o menos
    assert ac.vmax(0, "visto", "rectangular", "troncal") == (None, "")
    assert "tabla 3-1" in src and "8,9 m/s" in src


def test_red():
    net = _rect_side_grilles()
    net.settings.vmax_main, net.settings.vmax_branch = 12.0, 12.0
    free = solve(net)
    net.settings.nc, net.settings.duct_zone = 25, "visto"
    res = solve(net)
    roles = {s.id: s.v_max_src for s in res.segments.values()}
    assert any("troncal" in x for x in roles.values()) and any("final" in x for x in roles.values())
    for s in res.segments.values():
        if s.section is None or getattr(s, "size_src", ""):
            continue
        assert s.v <= s.v_max + 1e-6 or not s.size_ok
        assert s.v_max <= 950 * 0.00508 + 1e-9
    t1 = min(res.segments, key=lambda k: int(k[1:]))
    assert res.segments[t1].section.area_m2 >= free.segments[t1].section.area_m2
    assert any(r[0] == "Criterio acústico" for r in summary_rows(res))
    assert all(r[-1] for r in segment_rows(res))


def test_resumen_terminal_critico_por_su_marca():
    """El resumen da la marca del terminal crítico (la que ve el técnico), no su id interno."""
    net = _rect_side_grilles()
    res = solve(net)
    row = next(r for r in summary_rows(res) if r[0] == "Terminal crítico")
    assert row[1] == res.terminals[res.critical_terminal].name
