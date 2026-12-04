# SPDX-License-Identifier: GPL-3.0-or-later
"""Equilibrado: apertura del terminal (curvas de catálogo) y compuerta de mariposa con lo que quede."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import load_config  # noqa: E402
from redaire.core.balance import _interp_log, balance, damper_angle, openings  # noqa: E402
from redaire.core.model import Network, Settings  # noqa: E402
from redaire.core.solver import solve  # noqa: E402


def _net(opening="", damper=None):
    """Extracción con dos bocas KVE-125: una cerca del ventilador y otra a 25 m."""
    lines = [((0, 0, 0), (3000, 0, 0)), ((3000, 0, 0), (3000, 1000, 0)), ((3000, 0, 0), (28000, 0, 0))]
    net = Network.from_lines(lines, Settings(system="extraccion", shape="circular"), split_points=[(3000, 500, 0)])
    net.set_source((0, 0, 0))
    a = net.add_terminal((3000, 1000, 0), 150, kind="boca", name="B-01", model="KOOLAIR KVE", size="KVE-125")
    a.opening = opening
    net.add_terminal((28000, 0, 0), 150, kind="boca", name="B-02", model="KOOLAIR KVE", size="KVE-125")
    if damper:
        net.add_extra_loss((3000, 500, 0), 0.0, "CR B-01", "compuerta de regulación", None, "mariposa", damper)
    return net


def test_curvas_de_apertura():
    ops = openings("KOOLAIR KVE", "KVE-125", 150)
    assert set(ops) == {"10 mm", "15 mm", "20 mm"}        # a 150 m³/h la curva de 5 mm no llega (sin extrapolar)
    assert ops["10 mm"][0] > ops["15 mm"][0] > ops["20 mm"][0]
    assert _interp_log([[10, 5, 20], [20, 20, 30]], 30) is None          # sin extrapolar


def test_angulo_de_mariposa():
    ang, k, _ = damper_angle(4.5, "circular")
    assert ang == pytest.approx(30.0) and k == pytest.approx(4.5)
    assert damper_angle(0.1, "circular")[0] == 0.0
    assert damper_angle(500, "circular")[0] is None


def test_equilibrado_y_aplicarlo():
    cfg = load_config()
    res = solve(_net(), cfg)
    b = balance(res)
    it = next(i for i in b.items if i.terminal == "B-01")
    assert it.excess > b.tolerance and (it.opening or it.damper_angle is not None)
    assert it.residual <= b.tolerance
    # aplicado (apertura + compuerta a ese ángulo en el ramal): el exceso baja a la tolerancia
    res2 = solve(_net(it.opening, it.damper_angle), cfg)
    t1 = next(t for t in res2.terminals.values() if t.name == "B-01")
    assert t1.imbalance is not None and t1.imbalance <= b.tolerance + 1.0
