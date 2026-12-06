# SPDX-License-Identifier: GPL-3.0-or-later
"""Pérdidas térmicas del conducto (core/thermal.py)."""
import json
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import Network, Settings, solve  # noqa: E402
from redaire.core import thermal as th  # noqa: E402
from redaire.core.io_json import network_from_dict  # noqa: E402
from redaire.core.section import Section  # noqa: E402

EX = os.path.join(ROOT, "examples", "oficina.json")


def _office(duct_type):
    net = network_from_dict(json.load(open(EX)))
    net.settings.duct_type = duct_type
    return net, solve(net)


def test_punto_de_rocio():
    assert th.dew_point(20, 50) == pytest.approx(9.3, abs=0.1)
    assert th.dew_point(28, 55) == pytest.approx(18.1, abs=0.2)


def test_aislar_baja_las_perdidas_y_cumple_el_4_por_ciento():
    bare = th.thermal(*_office("sin_aislar"), 14, 28, 24, 55)
    ins = th.thermal(*_office("aislado_exterior"), 14, 28, 24, 55)
    assert ins.loss_w < bare.loss_w / 3
    assert bare.status == "NO CUMPLE" and bare.condensation       # chapa desnuda a 14 °C en un techo a 28 °C
    assert ins.status == "CUMPLE" and not ins.condensation
    # la boca más lejana llega más caliente que la más cercana, y todas entre impulsión y ambiente
    ts = [t.t for t in ins.terminals]
    assert all(14 < t < 28 for t in ts) and max(ts) > min(ts)
    assert ins.loss_w == pytest.approx(sum(abs(s.w) for s in ins.segments.values()))


def test_tramo_recto_exponencial_y_balance():
    net = Network.from_lines([((0, 0, 0), (20000, 0, 0))], Settings())
    net.settings.duct_type = "aislado_exterior"
    net.add_terminal((20000, 0, 0), 1000, name="A")
    net.set_source((0, 0, 0))
    res = solve(net)
    r = th.thermal(net, res, 35, 15, 21)
    s = list(r.segments.values())[0]
    mcp = th.RHO * th.CP * 1000 / 3600
    assert s.w == pytest.approx(mcp * (35 - s.t_out))
    assert r.terminals[0].t == pytest.approx(s.t_out)
    assert 33 < s.t_out < 35                              # 20 m con 30 mm: pierde poco
    ua, _ts = th.ua_per_m(res.segments[s.id].section, 1000, th.wall_of(net.settings, res.segments[s.id]), 35, 15, False)
    assert s.t_out == pytest.approx(15 + 20 * math.exp(-ua * 20 / mcp), abs=0.05)


def test_cilindro_frente_a_plano_y_exterior():
    w = th.Wall(30, 0.04, 0.05)
    ua_c, _ = th.ua_per_m(Section("circular", 400), 2000, w, 14, 28, False)
    ua_out, _ = th.ua_per_m(Section("circular", 400), 2000, w, 14, 28, True)
    assert 0.3 < ua_c < 3 and ua_out > ua_c          # al exterior, más convección
    assert th.h_inside(Section("rectangular", 500, 300), 3000) > th.h_inside(Section("rectangular", 500, 300), 1000)


def test_retorno_mezcla_hacia_el_equipo():
    net = Network.from_lines([((0, 0, 0), (10000, 0, 0)), ((5000, 0, 0), (5000, 8000, 0))], Settings(system="retorno"))
    net.add_terminal((10000, 0, 0), 600, name="A")
    net.add_terminal((5000, 8000, 0), 400, name="B")
    net.set_source((0, 0, 0))
    res = solve(net)
    r = th.thermal(net, res, 14, 30, 24)
    assert 24 < r.t_fan < 30 and not r.terminals and r.loss_w > 0


def test_cuadro_guiado_con_la_oficina():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from redaire.gui import thermal_tool
    from redaire.gui.demo import build_demo
    doc = build_demo()
    dlg = thermal_tool.ThermalDialog(doc)
    assert dlg.result is not None and dlg.table.rowCount() == 7
    assert "Pérdida en la red" in dlg.head.text()
    dlg.preset("Invierno")
    assert dlg.t_sup.value() == 35 and dlg.result.t_supply == 35
    dlg.close()


def test_ambiente_climatizacion_enseña_simular_y_perdidas():
    """Juancar: «Pérdidas térmicas no está en este ambiente»: los ambientes de climatización se pueden elegir y
    su barra lleva los dos botones; en un garaje no salen."""
    from redaire.gui import toolbars
    sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))
    from redaire.gui import ambientes
    for k in ("clima_oficinas", "clima_residencias", "clima_viviendas"):
        assert ambientes.AMBIENTES[k][2]
        vis = toolbars.visible_commands("aire", k)
        assert "RedAire_Simulate" in vis and "RedAire_Thermal" in vis
    assert "RedAire_Thermal" in toolbars.hidden_commands("aire", "garaje")
    assert "RedAire_Thermal" in toolbars.visible_commands("aire", "")
