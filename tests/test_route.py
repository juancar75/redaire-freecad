# SPDX-License-Identifier: GPL-3.0-or-later
"""Trazado interactivo (core/route.py): enganches, ejes, longitud tecleada, montantes y tes."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import Network, solve  # noqa: E402
from redaire.core.route import Route, Snap  # noqa: E402

EXIST = [((0, 0, 2800), (5000, 0, 2800))]          # un conducto ya dibujado


def test_first_click_snaps_to_end_and_axis_lock():
    r = Route(2800, EXIST)
    s = r.propose((5030, 40, 0), tol=100)              # cerca del extremo: se engancha
    assert s.kind == "extremo" and s.point == (5000, 0, 2800)
    r.add(s)
    s = r.propose((5100, 3000, 2800), tol=100)         # casi en Y: se alinea con Y
    assert s.kind == "eje Y" and s.point == pytest.approx((5000, 3000, 2800))
    r.add(s)
    r.axis = "libre"
    s = r.propose((6000, 3500, 2800), tol=100)
    assert s.kind == "libre" and s.point == pytest.approx((6000, 3500, 2800))
    r.axis = "x"
    assert r.propose((6000, 5000, 2800), tol=100).point == pytest.approx((6000, 3000, 2800))


def test_click_inside_existing_duct_makes_tee_and_network_splits():
    r = Route(2800, EXIST)
    s = r.propose((2500, 60, 2800), tol=100)
    assert s.kind == "en tramo" and s.point == pytest.approx((2500, 0, 2800))
    r.add(s)
    r.add(r.propose((2550, -4000, 2800), tol=100))     # ramal en -Y
    assert r.tees() == [0]
    net = Network.from_lines(EXIST + r.lines())
    assert len(net.segments) == 3                       # el conducto existente se parte en la te
    net.set_source((0, 0, 2800))
    net.add_terminal((5000, 0, 2800), 400, 20)
    net.add_terminal((2500, -4000, 2800), 400, 20)
    res = solve(net)
    assert any(f.kind == "derivacion" for f in res.fittings.values())


def test_typed_length_follows_mouse_direction():
    r = Route(2800)
    r.add(Snap((0, 0, 2800)))
    p = r.add_length(3250, toward=(10, 900, 2800), tol=50)      # el ratón apunta a +Y (cerca del eje)
    assert p == pytest.approx((0, 3250, 2800))
    p = r.add_length(1000, toward=(-5000, 3260, 2800), tol=50)  # ahora -X
    assert p == pytest.approx((-1000, 3250, 2800))
    with pytest.raises(ValueError):
        r.add_length(-5)


def test_riser_changes_working_height_and_undo_restores_it():
    r = Route(2800)
    r.add(Snap((0, 0, 2800)))
    r.add(r.propose((4000, 20, 0), tol=10))
    r.change_height(-600)
    assert r.z == 2200 and r.last == (4000, 0, 2200)
    r.add(r.propose((4000, 3000, 0), tol=10))
    assert r.last == pytest.approx((4000, 3000, 2200))
    assert [round(b[2] - a[2]) for a, b in r.lines()] == [0, -600, 0]
    r.undo()
    r.undo()
    assert r.z == 2800 and len(r.lines()) == 1
    # la red resultante tiene montante con dos codos
    r.change_height(-600)
    r.add(r.propose((4000, 3000, 0), tol=10))
    net = Network.from_lines(r.lines())
    net.set_source((0, 0, 2800))
    net.add_terminal((4000, 3000, 2200), 500, 20)
    res = solve(net)
    assert sum(f.kind == "codo" for f in res.fittings.values()) == 2


def test_start_on_duct_end_at_other_height_adopts_it():
    r = Route(2800, [((0, 0, 3200), (3000, 0, 3200))])
    s = r.propose((2990, 15, 0), tol=50)               # en planta, el extremo está a 3200
    r.add(s)
    assert r.z == 3200 and r.last == (3000, 0, 3200)
    r.add(r.propose((3000, 2000, 0), tol=50))
    assert r.last == pytest.approx((3000, 2000, 3200))


def test_zero_length_clicks_are_ignored():
    r = Route(2800)
    r.add(Snap((0, 0, 2800)))
    r.add(Snap((0, 0, 2800)))
    assert len(r.points) == 1 and r.lines() == [] and r.total_length() == 0


def test_connect_to_other_floor_makes_riser_not_slope():
    """Trazando en planta 1, pinchar el extremo de un conducto de la planta baja: horizontal + montante."""
    from redaire.core.route import Route
    low = ((0, 0, 3000), (5000, 0, 3000))                    # conducto de la planta baja
    r = Route(6500, [low])
    r.add(r.propose((8000, 3000, 6500), 50))                 # origen en planta 1
    r.add(r.propose((8000, 0, 6500), 50))
    r.add(r.propose((5010, 5, 6500), 50))                    # encima del extremo de abajo
    pts = r.points
    assert pts[-1] == (5000, 0, 3000) and pts[-2] == (5000, 0, 6500)
    for a, b in r.lines():                                   # ningún tramo inclinado
        moves = sum(abs(a[i] - b[i]) > 1e-6 for i in range(3))
        assert moves == 1
    assert r.z == 3000


def test_no_snap_into_duct_of_other_floor_while_drawing():
    from redaire.core.route import Route
    low = ((0, 0, 3000), (10000, 0, 3000))
    r = Route(6500, [low])
    r.add(r.propose((5000, 3000, 6500), 50))
    s = r.propose((5000, 10, 6500), 50)                     # encima del tramo de abajo
    assert s.kind != "en tramo" and s.point[2] == 6500
    # empezar un ramal pinchando en el conducto sí adopta su cota (como antes)
    r2 = Route(6500, [low])
    first = r2.propose((5000, 10, 6500), 50)
    assert first.kind == "en tramo"
    r2.add(first)
    assert r2.z == 3000
