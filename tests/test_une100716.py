# SPDX-License-Identifier: GPL-3.0-or-later
"""Medición UNE 100716:2012 contrastada con la norma: fórmulas, mínimos, transformación e injerto."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import Network, load_config, solve  # noqa: E402
from redaire.core.measure_une import UT_VALUES, measure, transformation_piece  # noqa: E402
from redaire.core.model import Settings  # noqa: E402
from redaire.core.section import Section  # noqa: E402


def test_ut_values_of_the_norm():
    assert UT_VALUES == {"vaina": 0.024, "perfil20": 0.120, "perfil30": 0.170}      # 3.1


def test_transformation_3_13():
    # C = 400 mm (lado mayor), H = 200 ≤ 400/2 + 50 -> L = 2,00; S = (0,4 + 0,4)·2·2,00 = 3,20 m²
    p = transformation_piece("A1", Section("rectangular", 400, 300), Section("circular", 315), 0.20)
    assert p.length == pytest.approx(2.00) and p.s == pytest.approx(3.20)
    # C mínimo 0,250 m
    p = transformation_piece("A2", Section("rectangular", 200, 150), Section("circular", 160), 0.10)
    assert p.s == pytest.approx(0.25 * 2 * 2 * 2.00)
    # H > C/2 + 50: L = 2,00 + exceso (interpretación marcada)
    p = transformation_piece("A3", Section("rectangular", 400, 300), Section("circular", 315), 0.30)
    assert p.length == pytest.approx(2.05) and "VERIFICAR" in p.note


def test_rectangular_network_with_diffuser_branch_has_injerto_not_round_tee():
    from redaire.core.connect import connect
    from redaire.core.termgeo import plenum_lateral
    main = [((0, 0, 3200), (10000, 0, 3200))]
    br = connect((5000, 2600, 2600), main, lateral=plenum_lateral({"A": 388, "B": 370, "C": 199, "D": 300}))
    net = Network.from_lines(main + br.lines, Settings(shape="rectangular", fixed_height=300))
    net.set_source((0, 0, 3200))
    net.add_terminal(br.end, 250, 20, "difusor", "D-01", "KOOLAIR DF-RO")
    net.add_terminal((10000, 0, 3200), 600, 20)
    res = solve(net)
    um = measure(net, res, load_config())
    kinds = [p.kind for p in um.pieces]
    assert "injerto plano" in kinds and "te" not in kinds
    inj = [p for p in um.pieces if p.kind == "injerto plano"][0]
    assert inj.unit == "ml" and inj.size == "Ø200" and inj.s == 1.0 and "4.13" in inj.note
    assert all(p.s >= 1.0 for p in um.pieces)                                          # mínimos 1 m² / 1 ml


def test_caps_une_100717_and_100716():
    """Tapa en el extremo con rejilla de conducto: circular 1 ml (100717 4.15), rectangular (A+B)·0,8 (100716 3.14)."""
    net = Network.from_lines([((0, 0, 0), (6000, 0, 0))])
    net.set_source((0, 0, 0))
    net.add_terminal((6000, 0, 0), 400, 20, "rejilla", "R", "KOOLAIR 21-SVC")
    um = measure(net, solve(net), load_config())
    caps = [p for p in um.pieces if p.kind == "tapa"]
    assert len(caps) == 1 and caps[0].unit == "ml" and caps[0].s == 1.0 and "4.15" in caps[0].note
    st = Settings(shape="rectangular", fixed_height=300)
    net = Network.from_lines([((0, 0, 0), (6000, 0, 0))], st)
    net.set_source((0, 0, 0))
    net.add_terminal((6000, 0, 0), 400, 20, "rejilla", "R", "KOOLAIR 21-SVC")
    um = measure(net, solve(net), load_config())
    caps = [p for p in um.pieces if p.kind == "tapa"]
    assert len(caps) == 1 and caps[0].unit == "m2" and caps[0].s == 1.0 and "3.14" in caps[0].note


def test_transformation_above_1250_uses_une_100717():
    p = transformation_piece("A9", Section("rectangular", 1600, 1000), Section("circular", 1400), 0.30)
    assert p.unit == "ml" and "4.18" in p.note and p.s == pytest.approx(1.0)
    assert p.size == "Ø%d" % round((1.6 + 1.0 + 1.0 + 1.4) / 3 * 1000)


def test_rect_pieces_full_lengths_and_adjust():
    """Troceo de taller: piezas enteras + pieza de ajuste; un resto corto se reparte con la anterior."""
    from redaire.core.measure_une import piece_length, rect_pieces
    assert rect_pieces(1.0, 1.25) == [(1.0, "")]
    assert [round(x, 3) for x, _ in rect_pieces(3.0, 1.25)] == [1.25, 1.25, 0.5]
    assert rect_pieces(3.0, 1.25)[-1][1] == "pieza de ajuste"
    p = rect_pieces(2.6, 1.25)                     # resto 0,10 < 0,30: 1,35 en dos de 0,675
    assert [round(x, 3) for x, _ in p] == [1.25, 0.675, 0.675]
    assert sum(x for x, _ in p) == pytest.approx(2.6)
    assert rect_pieces(2.5, 1.25) == [(1.25, ""), (1.25, "")]
    from redaire.core import load_config
    cfg = load_config()
    assert piece_length(cfg) == 1.25
    cfg["une100716"]["union"] = "perfil30"
    assert piece_length(cfg) == 1.31
    cfg["une100716"]["max_piece_length"] = 1.5
    assert piece_length(cfg) == 1.5
