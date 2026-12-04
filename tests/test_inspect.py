# SPDX-License-Identifier: GPL-3.0-or-later
"""Consultar elemento: el más cercano al punto, su ficha y los puntos de aviso."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from redaire.core import inspect, solve  # noqa: E402
from test_core import _rect_side_grilles  # noqa: E402


def test_nearest_and_describe():
    net = _rect_side_grilles()
    res = solve(net)
    s = next(iter(res.segments.values()))
    a, b = net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz
    mid = tuple((x + y) / 2 for x, y in zip(a, b))
    kind, ident, _ = inspect.nearest(net, res, (mid[0], mid[1] + 100, mid[2]))
    assert (kind, ident) == ("seg", s.id)
    title, rows, warns = inspect.describe(net, res, "seg", s.id)
    keys = dict(rows)
    assert s.section.label() in title and "Velocidad máxima" in keys and "Pa/m" in keys["Pérdida unitaria"]
    t = next(iter(res.terminals.values()))
    p = net.nodes[t.node].xyz
    assert inspect.nearest(net, res, p)[:2] == ("term", t.id)
    title, rows, warns = inspect.describe(net, res, "term", t.id)
    assert t.name in title and dict(rows)["Medida"] == t.size
    f = next(iter(res.fittings.values()))
    title, rows, warns = inspect.describe(net, res, "fit", f.id)
    assert "Coeficiente K" in dict(rows)
    assert inspect.nearest(net, res, (1e6, 1e6, 0)) is None
    h = inspect.html(title, rows, warns)
    assert "<table>" in h


def test_warn_points():
    net = _rect_side_grilles()
    net.settings.nc, net.settings.duct_zone = 25, "visto"        # el cuello pasa de velocidad: aviso
    res = solve(net)
    pts = inspect.warn_points(net, res)
    assert pts and all(len(p[0]) == 3 for p in pts)
    assert any(k == "seg" for _, k, _, _ in pts)
