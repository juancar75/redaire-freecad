# SPDX-License-Identifier: GPL-3.0-or-later
"""Simular la red con el ventilador real (core/simulate.py)."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import Network, Settings, solve  # noqa: E402
from redaire.core import simulate as sm  # noqa: E402
from redaire.core.io_json import network_from_dict  # noqa: E402

EX = os.path.join(ROOT, "examples", "oficina.json")


def _tee():
    net = Network.from_lines([((0, 0, 0), (4000, 0, 0)), ((2000, 0, 0), (2000, 3000, 0))], Settings())
    net.add_terminal((4000, 0, 0), 600, name="A")
    net.add_terminal((2000, 3000, 0), 400, name="B")
    net.set_source((0, 0, 0))
    return net


def _curve_through(q, p, shut=2.0):
    """Curva recta que pasa por (q, p) con presión a caudal nulo = shut·p."""
    q_max = q * shut / (shut - 1)
    return [(0.0, shut * p), (q_max, 0.0)]


def test_equilibrada_con_ventilador_justo_da_los_caudales_de_proyecto():
    net = _tee()
    res = solve(net)
    sim = sm.simulate(net, res, _curve_through(res.q_total, res.fan_dp_required), balanced=True)
    assert sim.q_fan == pytest.approx(res.q_total, rel=1e-3)
    assert sim.p_fan == pytest.approx(res.fan_dp_required, rel=1e-3)
    for t in sim.terminals:
        assert t.q == pytest.approx(t.q_design, rel=2e-3) and t.ok
    assert sim.status == "CUMPLE"
    assert sum(t.q for t in sim.terminals) == pytest.approx(sim.q_fan, rel=1e-9)


def test_sin_equilibrar_la_rama_corta_se_lleva_mas_aire():
    net = _tee()
    res = solve(net)
    crit = res.terminals[res.critical_terminal]
    sim = sm.simulate(net, res, _curve_through(res.q_total, res.fan_dp_required), balanced=False)
    by = {t.id: t for t in sim.terminals}
    # la crítica recibe menos que en proyecto y la otra más
    assert by[crit.id].q < crit.q
    other = next(t for t in sim.terminals if t.id != crit.id)
    assert other.q > other.q_design
    assert sim.q_fan > res.q_total                   # red más abierta: el ventilador da más caudal


def test_ventilador_sobrado_y_corto():
    net = network_from_dict(json.load(open(EX)))
    res = solve(net)
    big = sm.simulate(net, res, _curve_through(res.q_total * 1.3, res.fan_dp_required * 1.69), balanced=True)
    assert big.q_fan == pytest.approx(res.q_total * 1.3, rel=1e-3)
    assert all(t.deviation == pytest.approx(0.3, abs=0.01) for t in big.terminals)
    assert big.status == "REVISAR" and big.worst() is not None
    none = sm.simulate(net, res, [(5000, 10.0), (6000, 0.0)], balanced=True)
    assert none.q_fan is None and none.status == "PENDIENTE" and "no corta" in none.notes[0]
    assert sm.simulate(net, res, [], balanced=True).status == "PENDIENTE"


def test_paralelo_y_corte():
    assert sm._parallel([4.0, 4.0]) == pytest.approx(1.0)
    q, p = sm.operating_point([(0, 200), (1000, 0)], 1e-4)
    assert p == pytest.approx(200 - 0.2 * q) and p == pytest.approx(1e-4 * q * q)


def test_cuadro_guiado_con_la_oficina():
    """El cuadro lista la red de la oficina, enseña el punto de trabajo y rellena la tabla en los dos modos."""
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from redaire.gui import objects, simulate_tool
    from redaire.gui.demo import build_demo
    doc = build_demo()
    n = simulate_tool.networks(doc)[0][0]
    net, _res = objects.RESULTS[n.Name]
    cur, src = simulate_tool.fan_curve(n)
    if not cur:                                   # la demo sin curva: el cuadro lo explica y no simula
        net.source.fan_curve = [(0, 300), (2450, 200), (4000, 0)]
    dlg = simulate_tool.SimulateDialog(doc)
    assert dlg.sim is not None and dlg.sim.q_fan
    assert dlg.table.rowCount() == len(dlg.sim.terminals) == 7
    assert "Trabaja a" in dlg.fan.text()
    dlg.r_bal.setChecked(True)
    assert dlg.sim.balanced and dlg.table.rowCount() == 7
    dlg.close()
