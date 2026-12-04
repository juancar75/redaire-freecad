# SPDX-License-Identifier: GPL-3.0-or-later
"""Terminales repartidos en un conducto (core/series.py) y cálculo de la red resultante."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from redaire.core import Network, Settings, solve  # noqa: E402
from redaire.core import series  # noqa: E402


def test_positions_and_margins():
    assert series.positions(10000, 1, 1000, 1000) == [5000]
    assert series.positions(10000, 5, 1000, 1000) == [1000, 3000, 5000, 7000, 9000]
    with pytest.raises(ValueError):
        series.positions(1500, 2, 1000, 1000)


def test_grilles_alternate_sides_with_neck():
    lay = series.layout((0, 0, 3000), (10000, 0, 3000), 4, "rejilla", "alterno", cuello=500)
    ys = [it.point[1] for it in lay.items]
    assert ys == [500, -500, 500, -500]
    for it in lay.items:
        (p, q), = it.lines
        assert p[1] == 0 and q == it.point and p[2] == q[2] == 3000
    both = series.layout((0, 0, 3000), (10000, 0, 3000), 3, "rejilla", "ambos")
    assert len(both.items) == 6


def test_vertical_duct_neck_along_x():
    lay = series.layout((0, 0, 0), (0, 0, 6000), 2, "rejilla", "izquierda", cuello=400)
    assert all(it.point[0] == pytest.approx(400) for it in lay.items)


def test_diffusers_at_ceiling():
    lay = series.layout((0, 0, 3200), (9000, 0, 3200), 3, "difusor", "ambos", separacion=2000, cota_cara=2600)
    assert len(lay.items) == 6 and all(it.point[2] == 2600 and not it.lines for it in lay.items)
    assert sorted({abs(it.point[1]) for it in lay.items}) == [2000]
    with pytest.raises(ValueError):
        series.layout((0, 0, 0), (9000, 0, 0), 3, "difusor")       # falta la cota


def test_close_spacing_warns():
    lay = series.layout((0, 0, 0), (2200, 0, 0), 8, "rejilla", margin_start=100, margin_end=100)
    assert lay.warnings and "separación" in lay.warnings[0]


def test_series_network_calculates():
    """Tronco rectangular + 4 rejillas 20-DH repartidas: cuellos de la medida de la rejilla."""
    a, b = (0, 0, 3000), (13000, 0, 3000)
    lay = series.layout(a, b, 4, "rejilla", "alterno", margin_start=3000, margin_end=1000, cuello=450)
    lines = [(a, b)] + [ln for it in lay.items for ln in it.lines]
    net = Network.from_lines(lines, Settings(shape="rectangular", fixed_height=300, vmax_main=4.0,
                                             vmax_branch=3.0, target_friction=0.5))
    for k, it in enumerate(lay.items, 1):
        net.add_terminal(it.point, 450, name=f"R-{k:02d}", model="KOOLAIR 20-DH")
    net.set_source(a)
    res = solve(net)
    assert res.complete
    assert sum("cuello de rejilla" in s.size_src for s in res.segments.values()) == 4


def test_html_report_critical_first():
    from redaire.core import report_html
    a, b = (0, 0, 3000), (13000, 0, 3000)
    lay = series.layout(a, b, 4, "rejilla", "alterno", margin_start=3000, margin_end=1000, cuello=450)
    net = Network.from_lines([(a, b)] + [ln for it in lay.items for ln in it.lines],
                             Settings(shape="rectangular", fixed_height=300, vmax_main=4.0, vmax_branch=3.0,
                                      target_friction=0.5, circuit_name="UTA-01"))
    for it in lay.items:
        net.add_terminal(it.point, 450, model="KOOLAIR 20-DH")
    net.set_source(a)
    res = solve(net)
    rows, n = report_html.critical_order(res)
    crit = res.terminals[res.critical_terminal].route
    assert [r[0] for r in rows[:n]] == crit and len(rows) == len(res.segments)
    doc = report_html.html_report([(res, ""), (res, "Retorno")], "Obra <prueba>")
    assert doc.startswith("<!DOCTYPE html>") and "Obra &lt;prueba&gt;" in doc
    assert doc.count('class="crit"') == 2 * n and "UTA-01" in doc and "Piezas UNE" in doc


def test_path_listing_like_easyduct():
    """Recorridos: el primero es el crítico y su 1.ª fila acumula toda la ΔP del camino."""
    from redaire.core.report import path_rows
    a, b = (0, 0, 3000), (13000, 0, 3000)
    lay = series.layout(a, b, 4, "rejilla", "alterno", margin_start=3000, margin_end=1000, cuello=450)
    net = Network.from_lines([(a, b)] + [ln for it in lay.items for ln in it.lines],
                             Settings(shape="rectangular", fixed_height=300, vmax_main=4.0, vmax_branch=3.0,
                                      target_friction=0.5))
    for it in lay.items:
        net.add_terminal(it.point, 450, model="KOOLAIR 20-DH")
    net.set_source(a)
    res = solve(net)
    paths = path_rows(res)
    assert len(paths) == len(res.terminals) and "camino crítico" in paths[0][0]
    rows = paths[0][1]
    assert float(rows[0][-1]) == pytest.approx(res.dp_critical, abs=0.06)
    assert rows[-1][1].startswith("Terminal") and float(rows[-1][-1]) == pytest.approx(float(rows[-1][-2]), abs=0.06)
    kinds = {r[1].split(" (")[0].split(",")[0] for p in paths for r in p[1]}
    assert {"Tramo recto", "Te"} <= kinds
    # los recorridos siguientes empiezan donde se separan
    assert all("desde el nudo" in t for t, _ in paths[1:])
