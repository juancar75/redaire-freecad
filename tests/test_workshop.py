# SPDX-License-Identifier: GPL-3.0-or-later
"""Despiece de taller y lista de materiales (core/workshop.py)."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from redaire.core import load_config, solve, workshop  # noqa: E402
from redaire.core.io_json import network_from_dict  # noqa: E402
from test_core import _rect_side_grilles  # noqa: E402


@pytest.fixture(scope="module")
def ws():
    cfg = load_config()
    r1 = solve(network_from_dict(json.load(open(os.path.join(ROOT, "examples", "oficina.json")))), cfg)
    r2 = solve(_rect_side_grilles(), cfg)
    return workshop.build([(r1, "Oficina"), (r2, "Rejillas")], cfg), r1, r2


def test_every_une_piece_has_a_mark(ws):
    w, r1, r2 = ws
    assert len(w.pieces) == len(r1.une.pieces) + len(r2.une.pieces)
    marks = [p.mark for p in w.pieces]
    assert len(set(marks)) == len(marks) and marks[0] == "I1-001" and any(m.startswith("I2-") for m in marks)


def test_rect_reductions_after_tees_are_pieces(ws):
    w, _, r2 = ws
    reds = [p for p in w.pieces if p.circuit == "Rejillas" and p.kind == "reduccion"]
    straight_changes = [f for f in r2.fittings.values() if f.kind == "derivacion" and f.path == "recto"
                        and f.size_in != f.size_out]
    assert len(reds) == len(straight_changes) > 0 and all(p.length_m == pytest.approx(0.30) for p in reds)


def test_weights_and_materials(ws):
    w, _, _ = ws
    p = next(p for p in w.pieces if p.kind == "recto")
    assert p.kg == pytest.approx(p.area_m2 * p.thickness / 1000 * 7850)
    mats = {r[0] for r in w.materials}
    assert {"Chapa", "Tubo helicoidal", "Pieza circular", "Cuelgue", "Terminal"} <= mats
    tubo = next(r for r in w.materials if r[0] == "Tubo helicoidal")
    assert "tubos de 3 m" in tubo[4]
    codo = next(p for p in w.pieces if p.kind == "codo" and p.shape == "circular")
    assert "90°" in codo.detail and "gajos" in codo.detail and codo.length_m is None
    grouped = workshop.grouped(w.pieces)
    assert sum(r[7] for r in grouped) == len(w.pieces)


def test_outputs(ws, tmp_path):
    w, _, _ = ws
    h = workshop.write_html(w, str(tmp_path / "d.html"), "Obra")
    c = workshop.write_csv(w, str(tmp_path / "d.csv"))
    text = open(h, encoding="utf-8").read()
    assert "Lista de materiales" in text and "I1-001" in text
    rows = open(c, encoding="utf-8-sig").read()
    assert rows.startswith("LISTA DE MATERIALES") and "DESPIECE POR MARCA" in rows
