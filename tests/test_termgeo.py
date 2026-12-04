# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometría de terminales: rejilla en el extremo, rejilla de conducto en el lateral, difusor bajo el tubo."""
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import Network, load_config, solve  # noqa: E402
from redaire.core.geom3d import plan  # noqa: E402
from redaire.core.model import Settings  # noqa: E402
from redaire.core.termgeo import REPR_PLACA, plan_terminals  # noqa: E402


def _one(model, size=None, kind="rejilla", flow=400, shape="circular"):
    net = Network.from_lines([((0, 0, 2700), (6000, 0, 2700))], Settings(shape=shape))
    net.set_source((0, 0, 2700))
    net.add_terminal((6000, 0, 2700), flow, 20, kind, "R", model, size)
    res = solve(net)
    tg = plan_terminals(net, res, plan(net, res, load_config()))
    assert len(tg) == 1
    return tg[0], res


def _xs(tg):
    """Coordenada x global del origen de cada primitiva."""
    return [p.origin[0] for p in tg.prims]


def test_wall_grille_on_duct_end_with_catalog_size():
    tg, res = _one("KOOLAIR 20-SH", "400x150", shape="rectangular")
    assert tg.mount == "extremo"
    assert all(p.origin == pytest.approx((6000, 0, 2700)) for p in tg.prims)
    assert all(p.frame[2] == pytest.approx((1, 0, 0)) for p in tg.prims)   # mira hacia +x (sale del tubo)
    top = tg.prims[0].params
    assert top[3] == pytest.approx(400 + 2 * 25)                           # marco: L + 2 anchos
    assert len(tg.prims) > 4                                               # hay lamas


def test_duct_side_grille_on_circular_duct():
    """Ficha 21-SVC: marco curvado al Ø del tubo, largo L+30, fondo 25; tapa con normal = eje."""
    tg, res = _one("KOOLAIR 21-SVC", "325x75")
    R = res.segments["T1"].section.a / 2
    assert tg.mount == "lateral"
    C = tg.prims[0].origin
    assert C == pytest.approx((6000 - (325 + 30) / 2 - 100, 0, 2700))     # en el eje, antes del final
    x, y, z = tg.prims[0].frame
    assert z == pytest.approx((1, 0, 0)) and abs(x[2]) < 1e-9             # eje del tubo; normal horizontal
    band = tg.prims[0]
    assert band.kind == "prism" and band.params[2] == pytest.approx(325 + 30)
    assert all(R - 1e-6 <= math.hypot(px, py) <= R + 2 + 1e-6 for px, py in band.params[0])   # sigue el tubo
    walls = [p for p in tg.prims if p.kind == "box" and p.params[5] == pytest.approx(325 - 5)]
    assert walls and walls[0].params[0] == pytest.approx(max(math.sqrt(R * R - 35 ** 2) + 20, R + 2) - 25)
    cap = tg.prims[-1]
    assert cap.kind == "cyl" and cap.params[0] == pytest.approx(R)
    assert cap.frame[2] == pytest.approx((1, 0, 0)) and cap.origin == pytest.approx((6000, 0, 2700))


def test_double_deflection_duct_grille_is_deeper():
    sv, _ = _one("KOOLAIR 21-SVC", "325x75")
    dv, _ = _one("KOOLAIR 21-DVC", "325x75")
    assert len(dv.prims) > len(sv.prims)                                    # segunda fila de lamas


def test_ceiling_diffuser_with_catalog_plenum_lateral():
    """DF-RO 12 (guía KOOLAIR, PDL-RE): A288 B270 C159 D250 E294; el conducto llega por la boca."""
    tg, res = _one("KOOLAIR DF-RO", "12", kind="difusor", flow=250)
    assert tg.mount == "techo" and "A288" in tg.note and "VERIFICAR" in tg.note
    neck = tg.prims[0]
    assert neck.kind == "cyl" and neck.params[0] == pytest.approx(159 / 2) and neck.origin == (6000, 0, 2700)
    box = tg.prims[1]
    assert box.origin == pytest.approx((6000, 0, 2700 - 125))           # cara del difusor = boca − D/2
    assert box.params[3:6] == pytest.approx((270, 288, 250 - REPR_PLACA))
    plate = tg.prims[2]
    assert plate.origin == pytest.approx((6000 + 30 + 135, 0, 2575)) and plate.params[3] == pytest.approx(294)


def test_diffuser_plenum_top_connection_when_duct_comes_down():
    from redaire.core.termgeo import plenum_lateral
    net = Network.from_lines([((0, 0, 2800), (3000, 0, 2800)), ((3000, 0, 2800), (3000, 0, 2600))],
                             Settings(shape="circular"))
    net.set_source((0, 0, 2800))
    net.add_terminal((3000, 0, 2600), 300, 20, "difusor", "R", "KOOLAIR DF-RA", "16")
    res = solve(net)
    tg = plan_terminals(net, res, plan(net, res, load_config()))[0]
    box = tg.prims[0]
    assert box.origin == pytest.approx((3000, 0, 2600 - 300))           # D = 300 por debajo de la boca
    assert "por arriba" in tg.note
    lat = plenum_lateral({"A": 388, "B": 370, "C": 199, "D": 300})
    assert lat == {"half": 185 + 30, "z_off": 150, "top": 300, "d": 199}


def test_manual_terminal_uses_duct_section_not_invented_size():
    tg, res = _one("manual", None)
    D = res.segments["T1"].section.a
    assert tg.mount == "esquema" and "sin medida" in tg.note
    assert tg.prims[0].params[3] == pytest.approx(D + 2 * 25)


def test_auto_selected_size_is_drawn():
    tg, res = _one("KOOLAIR 20-SH", None, shape="rectangular")
    L, _ = [float(v) for v in res.terminals["R1"].size.split("x")]
    assert tg.prims[0].params[3] == pytest.approx(L + 50)
