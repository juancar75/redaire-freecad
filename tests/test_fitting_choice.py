# SPDX-License-Identifier: GPL-3.0-or-later
"""Piezas especiales elegidas a mano en un nudo (sala de ventiladores): sustituyen a la automática."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import Network, solve  # noqa: E402
from redaire.core.model import Settings  # noqa: E402


def _net(shape="circular", choice=None, vertical=True):
    st = Settings(shape=shape, circuit_name="EXT-01")
    mid = (0, 0, 3000) if vertical else (3000, 0, 0)        # extractor en el suelo y montante
    end = (6000, 0, 3000) if vertical else (3000, 6000, 0)
    net = Network.from_lines([((0, 0, 0), mid), (mid, end)], st)
    net.set_source((0, 0, 0))
    net.add_terminal(end, 3000, 20)
    if choice:
        net.add_fitting_choice(mid, **choice)
    return solve(net)


def _elbow(res):
    return [f for f in res.fittings.values() if f.kind == "codo"][0]


def test_codo_de_radio_y_k_manual():
    auto = _elbow(_net())
    radio = _elbow(_net(choice=dict(piece="codo de radio", rd=1.5, name="C-1")))
    assert "14-10A" in radio.source and "PIEZA ESPECIAL" in radio.detail and radio.k == pytest.approx(0.15)
    assert radio.k < auto.k
    km = _elbow(_net(choice=dict(piece="K manual", k=0.8)))
    assert km.k == 0.8 and "fabricante" in km.source


def test_inglete_rectangular_y_gajos():
    ing = _elbow(_net("rectangular", dict(piece="codo a inglete")))
    rad = _elbow(_net("rectangular", dict(piece="codo de radio", rd=1.0)))
    assert "14-10D" in ing.source and ing.k > rad.k
    g3 = _elbow(_net(choice=dict(piece="codo de gajos", gores=3, rd=1.0)))
    assert "14-10B" in g3.source and g3.gores == 3


def test_pieza_sin_codo_avisa():
    st = Settings(shape="circular")
    net = Network.from_lines([((0, 0, 0), (3000, 0, 0)), ((3000, 0, 0), (6000, 0, 0))], st)
    net.set_source((0, 0, 0))
    net.add_terminal((6000, 0, 0), 1000, 20)
    net.add_fitting_choice((3000, 0, 0), "codo de radio", rd=1.0, name="C-9")
    res = solve(net)
    assert any("C-9" in w and "no se aplica" in w for w in res.warnings)
    with pytest.raises(ValueError):
        net.add_fitting_choice((3000, 0, 0), "otra")
