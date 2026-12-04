# SPDX-License-Identifier: GPL-3.0-or-later
"""Lector DXF (core/dxf.py): entidades, bloques, unidades y avisos."""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from redaire.core import dxf  # noqa: E402


def make(entities, units=4, blocks=""):
    """DXF ASCII mínimo: cabecera con $INSUNITS, bloques y entidades (pares código/valor)."""
    head = f"0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n{units}\n0\nENDSEC\n" if units is not None else ""
    blk = f"0\nSECTION\n2\nBLOCKS\n{blocks}0\nENDSEC\n" if blocks else ""
    return head + blk + f"0\nSECTION\n2\nENTITIES\n{entities}0\nENDSEC\n0\nEOF\n"


def ent(kind, *pairs):
    return f"0\n{kind}\n" + "".join(f"{c}\n{v}\n" for c, v in pairs)


def near(p, q, tol=1e-6):
    return abs(p[0] - q[0]) < tol and abs(p[1] - q[1]) < tol


def test_line_and_units():
    d = dxf.parse(make(ent("LINE", (8, "MUROS"), (10, 0), (20, 0), (11, 5), (21, 2)), units=6))
    assert d.scale_to_mm == 1000 and "m" in d.units_src
    (pl,), = d.layers.values()
    assert near(pl[0], (0, 0)) and near(pl[1], (5000, 2000))
    d = dxf.parse(make(ent("LINE", (10, 0), (20, 0), (11, 5), (21, 2)), units=None))
    assert d.scale_to_mm == 1 and d.warnings and "unidades" in d.warnings[0]
    d = dxf.parse(make(ent("LINE", (10, 0), (20, 0), (11, 5), (21, 2)), units=None), units="cm")
    assert near(d.layers["0"][0][1], (50, 20))


def test_lwpolyline_closed_and_bulge():
    sq = ent("LWPOLYLINE", (8, "A"), (90, 4), (70, 1), (10, 0), (20, 0), (10, 10), (20, 0),
             (10, 10), (20, 10), (10, 0), (20, 10))
    semi = ent("LWPOLYLINE", (8, "B"), (90, 2), (70, 0), (10, 0), (20, 0), (42, 1), (10, 2), (20, 0))
    d = dxf.parse(make(sq + semi))
    pl = d.layers["A"][0]
    assert len(pl) == 5 and near(pl[0], pl[-1])
    arc = d.layers["B"][0]
    assert near(arc[0], (0, 0)) and near(arc[-1], (2, 0))
    assert all(abs(math.hypot(x - 1, y) - 1) < 1e-9 for x, y in arc)
    assert min(y for _, y in arc) == pytest.approx(-1, abs=0.02)        # bulge + : por la derecha


def test_arc_circle_polyline():
    a = ent("ARC", (10, 0), (20, 0), (40, 10), (50, 0), (51, 90))
    c = ent("CIRCLE", (8, "C"), (10, 5), (20, 5), (40, 1))
    p = (ent("POLYLINE", (8, "P"), (66, 1), (70, 0)) + ent("VERTEX", (10, 0), (20, 0)) +
         ent("VERTEX", (10, 3), (20, 4)) + ent("SEQEND"))
    d = dxf.parse(make(a + c + p))
    arc = d.layers["0"][0]
    assert near(arc[0], (10, 0)) and near(arc[-1], (0, 10))
    assert near(d.layers["C"][0][0], d.layers["C"][0][-1])
    assert d.layers["P"][0] == [(0, 0), (3, 4)]


def test_insert_block_scale_rotation_and_layer():
    blocks = (ent("BLOCK", (2, "PUERTA"), (10, 1), (20, 0)) + ent("LINE", (8, "0"), (10, 1), (20, 0), (11, 2), (21, 0))
              + ent("LINE", (8, "FIJA"), (10, 1), (20, 0), (11, 1), (21, 1)) + ent("ENDBLK"))
    ins = ent("INSERT", (8, "CARP"), (2, "PUERTA"), (10, 100), (20, 50), (41, 2), (42, 2), (50, 90))
    d = dxf.parse(make(ins, blocks=blocks))
    a = d.layers["CARP"][0]                   # capa 0 del bloque -> capa del INSERT
    assert near(a[0], (100, 50)) and near(a[1], (100, 52))      # (1,0)-(2,0), base 1, ×2, 90°
    b = d.layers["FIJA"][0]
    assert near(b[1], (98, 50))


def test_skipped_and_binary():
    d = dxf.parse(make(ent("LINE", (10, 0), (20, 0), (11, 1), (21, 0)) + ent("SPLINE", (8, "x"))
                       + ent("TEXT", (1, "hola"))))
    assert d.skipped == {"SPLINE": 1} and "SPLINE" in d.warnings[-1]
    with pytest.raises(ValueError):
        dxf.parse(b"AutoCAD Binary DXF\r\n\x1a\x00")
    with pytest.raises(ValueError):
        dxf.parse("0\nEOF\n")


def test_bbox_and_origin():
    d = dxf.parse(make(ent("LINE", (8, "M"), (10, 10), (20, 20), (11, 30), (21, 40))
                       + ent("LINE", (8, "T"), (10, -5), (20, 0), (11, 0), (21, 0))))
    assert d.bbox() == (-5, 0, 30, 40) and d.bbox(["M"]) == (10, 20, 30, 40)
    t = d.transformed(["M"], origin=(10, 20))
    assert list(t) == ["M"] and t["M"][0] == [(0, 0), (20, 20)]


def test_place_and_unplace_roundtrip():
    kw = dict(origin=(1000, 2000), scale=2.0, angle_deg=30, offset=(500, -300))
    for p in [(0, 0), (1000, 2000), (12345.6, -789)]:
        q = dxf.place_point(p, **kw)
        r = dxf.unplace_point(q, **kw)
        assert near(r, p, 1e-6)
    assert near(dxf.place_point((1000, 2000), **kw), (500, -300))      # el origen va al desplazamiento
