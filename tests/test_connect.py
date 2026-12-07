# SPDX-License-Identifier: GPL-3.0-or-later
"""Conectar terminales al conducto (core/connect.py): te, ramal perpendicular, bajada y cálculo."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import Network, solve  # noqa: E402
from redaire.core.connect import connect, nearest_line  # noqa: E402

MAIN = [((0, 0, 2800), (10000, 0, 2800)), ((10000, 0, 2800), (10000, 0, 3800)),
        ((0, 6000, 2800), (10000, 6000, 2800))]


def test_nearest_horizontal_line_in_plan():
    assert nearest_line((4000, 1500, 2600), MAIN) == 0
    assert nearest_line((4000, 4500, 2600), MAIN) == 2
    assert nearest_line((10050, 0, 3300), MAIN) == 0          # el montante no cuenta


def test_diffuser_in_ceiling_gets_tee_branch_and_drop():
    br = connect((4000, 2000, 2400), MAIN, drop_above=165)
    assert br.target == 0 and not br.notes
    assert br.lines == [((4000, 0, 2800), (4000, 2000, 2800)), ((4000, 2000, 2800), (4000, 2000, 2565))]
    assert br.end == (4000, 2000, 2565)


def test_tee_near_end_is_moved_inside_and_makes_an_l():
    br = connect((9900, -1500, 2400), MAIN[:1], drop_above=0, min_tee=300)
    assert br.lines[0][0] == pytest.approx((9700, 0, 2800))
    pts = [br.lines[0][0]] + [b for _, b in br.lines]
    assert pts == [pytest.approx(p) for p in [(9700, 0, 2800), (9700, -1500, 2800), (9900, -1500, 2800),
                                              (9900, -1500, 2400)]]
    assert any("corrida" in n for n in br.notes)


def test_terminal_under_duct_and_at_duct_height():
    br = connect((5000, 0, 2500), MAIN[:1])
    assert br.lines == [((5000, 0, 2800), (5000, 0, 2500))]          # bajada directa desde la te
    br = connect((5000, 1200, 2900), MAIN[:1])
    assert br.end == (5000, 1200, 2800) and any("sin bajada" in n for n in br.notes)


def test_connected_network_calculates_with_tees():
    main = [((0, 0, 2800), (10000, 0, 2800))]
    lines = list(main)
    ends = []
    for x, y in ((3000, 2000), (6000, -2000), (9000, 2000)):
        br = connect((x, y, 2400), main, drop_above=165)
        lines += br.lines
        ends.append(br.end)
    net = Network.from_lines(lines)
    net.set_source((0, 0, 2800))
    for e in ends:
        net.add_terminal(e, 300, 20, "difusor")
    net.add_terminal((10000, 0, 2800), 300, 20)
    res = solve(net)
    assert res.q_total == pytest.approx(1200)
    assert sum(f.kind == "derivacion" for f in res.fittings.values()) >= 3
    assert sum(f.kind == "codo" for f in res.fittings.values()) == 3       # una bajada por difusor


def test_diffuser_with_lateral_plenum():
    """DF-RO 16 (B370, D300, C199): llega en horizontal a la boca, D/2 sobre la cara, mirando al conducto."""
    from redaire.core.connect import approach_length
    from redaire.core.termgeo import plenum_lateral
    lat = plenum_lateral({"A": 388, "B": 370, "C": 199, "D": 300})
    br = connect((4000, 2500, 2600), MAIN[:1], lateral=lat)
    appr = approach_length(199)
    half = 185 + 30
    pts = [br.lines[0][0]] + [b for _, b in br.lines]
    assert pts == [pytest.approx(p) for p in [
        (4000, 0, 2800), (4000, 2500 - half - appr, 2800), (4000, 2500 - half - appr, 2750),
        (4000, 2500 - half, 2750)]]
    assert br.end == pytest.approx((4000, 2500 - half, 2750))       # boca a 2600 + 150


def test_diffuser_too_close_for_lateral_connects_from_top():
    from redaire.core.termgeo import plenum_lateral
    lat = plenum_lateral({"A": 388, "B": 370, "C": 199, "D": 300})
    br = connect((4000, 300, 2300), MAIN[:1], lateral=lat)
    assert br.end == pytest.approx((4000, 300, 2600)) and any("por arriba" in n for n in br.notes)


def test_diffuser_branch_takes_plenum_spigot_diameter():
    """El ramal exclusivo de un DF-RO 16 (boca C=199) va en Ø200, no en el Ø del dimensionado."""
    from redaire.core.termgeo import plenum_lateral
    main = [((0, 0, 3200), (10000, 0, 3200))]
    lat = plenum_lateral({"A": 388, "B": 370, "C": 199, "D": 300})
    br = connect((5000, 2600, 2600), main, lateral=lat)
    net = Network.from_lines(main + br.lines)
    net.set_source((0, 0, 3200))
    net.add_terminal(br.end, 250, 20, "difusor", "D-01", "KOOLAIR DF-RO")
    net.add_terminal((10000, 0, 3200), 300, 20)
    res = solve(net)
    branch = [s for s in res.segments.values() if s.n_terminals == 1 and s.q == pytest.approx(250)]
    assert branch and all(s.section.label() == "Ø200" and "C=199" in s.size_src for s in branch)
    others = [s for s in res.segments.values() if s not in branch]
    assert all(not s.size_src for s in others)


def test_rejilla_en_la_punta_libre_sin_te():
    """Pinchada junto a la punta libre (o más allá), el conducto sigue hasta ella: sin te ni fondo de saco."""
    from redaire.core.connect import connect, free_ends
    lines = [((9000.0, 5000.0, 2500.0), (4000.0, 5000.0, 2500.0))]
    ends = free_ends(lines, blocked=[(9000.0, 5000.0, 2500.0)])          # la boca del impulsor no es punta
    assert ends == [(4000.0, 5000.0, 2500.0)]
    br = connect((4050.0, 5000.0, 2400.0), lines, ends=ends)               # 5 cm antes de la punta
    assert br.at_end and br.lines == [((4000.0, 5000.0, 2500.0), (4000.0, 5000.0, 2400.0))]
    assert "punta" in br.notes[0]
    br = connect((3000.0, 5600.0, 2400.0), lines, ends=ends)               # más allá y a un lado: L desde la punta
    assert br.at_end and br.lines[0][0] == (4000.0, 5000.0, 2500.0)
    assert br.lines[0][1] == (3000.0, 5000.0, 2500.0) and br.end == (3000.0, 5600.0, 2400.0)
    br = connect((6000.0, 5600.0, 2400.0), lines, ends=ends)               # en medio: te, como siempre
    assert not br.at_end and br.lines[0][0] == (6000.0, 5000.0, 2500.0)
    br = connect((4050.0, 5000.0, 2400.0), lines)                          # sin puntas libres: te corrida
    assert not br.at_end and "Te corrida" in br.notes[0]


def test_place_hint_en_la_punta():
    from redaire.core import guide
    assert "PUNTA" in guide.place_hint(0, ("punta", 50.0)) and "te, ramal" in guide.place_hint(0, 370.0)


def test_terminal_on_duct_axis_never_left_loose():
    """Pinchado sobre el eje y a la cota del conducto o por encima: bajada corta y aviso, nunca suelto."""
    from redaire.core.connect import ON_DUCT_DROP
    for z in (2800, 3000):
        br = connect((4000, 0, z), MAIN)
        assert br.lines, "el terminal no puede quedar sin ramal"
        assert abs(br.end[2] - (2800 - ON_DUCT_DROP)) < 1.0
        assert any("eje del conducto" in n for n in br.notes)
