# SPDX-License-Identifier: GPL-3.0-or-later
"""Interferencias: conductos entre sí, pilares y vigas del DXF y pasos de muro."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import clash as cl  # noqa: E402


def _duct(name, p, q, w, h, group="A", nodes=("n1", "n2")):
    poly, z0, z1 = cl.duct_footprint(p, q, w, h)
    return cl.Item("conducto", name, poly, z0, z1, group, nodes, f"{w:.0f}x{h:.0f}", ref=("x", name))


def test_capas():
    assert cl.classify_layer("A-PILARES") == "pilar" and cl.classify_layer("VIGAS P1") == "viga"
    assert cl.classify_layer("TABIQUERIA") == "muro" and cl.classify_layer("COTAS") == ""
    assert cl.classify_layer("X", pillars=["X"]) == "pilar"


def test_conductos_que_se_cruzan_y_que_no():
    a = _duct("T1", (0, 0, 2800), (5000, 0, 2800), 400, 300)
    b = _duct("T9", (2500, -2000, 2800), (2500, 2000, 2800), 300, 200, group="B", nodes=("m1", "m2"))
    c = _duct("T10", (2500, -2000, 2400), (2500, 2000, 2400), 300, 200, group="B", nodes=("m3", "m4"))  # por debajo
    rep = cl.check([a, b, c], [])
    assert len(rep.clashes) == 1 and {rep.clashes[0].a.name, rep.clashes[0].b.name} == {"T1", "T9"}
    x, y, z = rep.clashes[0].point
    assert abs(x - 2500) < 300 and abs(y) < 300
    # contiguos en la misma red (comparten nudo): no cuentan
    d = _duct("T2", (5000, 0, 2800), (5000, 3000, 2800), 400, 300, nodes=("n2", "n3"))
    assert not cl.check([a, d], []).clashes


def test_pilar_viga_y_muro():
    sq = [(2000, -300), (2300, -300), (2300, 300), (2000, 300), (2000, -300)]
    beam = [(3000, -2000), (3300, -2000), (3300, 2000), (3000, 2000), (3000, -2000)]
    layers = {"PILARES": [sq], "VIGAS": [beam], "MUROS": [[(4000, -1000), (4000, 1000)]]}
    items, walls, notes = cl.architecture_items(layers, 0.0, 3000.0, beam_depth=500)
    assert [i.kind for i in items] == ["pilar", "viga"] and len(walls) == 1 and not notes
    a = _duct("T1", (0, 0, 2800), (5000, 0, 2800), 400, 300)
    rep = cl.check([a], items, walls, {"T1": ((0, 0, 2800), (5000, 0, 2800), "rectangular", 400, 300)})
    assert sorted(c.b.kind for c in rep.clashes) == ["pilar", "viga"]
    assert len(rep.walls) == 1 and rep.walls[0].hole == "500x400"
    # sin canto: la viga no se comprueba y se avisa
    _, _, notes = cl.architecture_items(layers, 0.0, 3000.0)
    assert notes and "canto" in notes[0]
    # el conducto por debajo de la viga no choca
    low = _duct("T1", (0, 1000, 2200), (5000, 1000, 2200), 400, 300)
    assert not [c for c in cl.check([low], items).clashes if c.b.kind == "viga"]


def test_bcf(tmp_path):
    import zipfile
    from redaire.core import bcf
    t = [bcf.Topic("Choque 01: T1 / pilar", (4000, 0, 2800), "desc", components=["0QRQhbsj1SUhwEzHhOI_G9"]),
         bcf.Topic("Paso de muro 01", (8000, 0, 2800), topic_type="Request")]
    p = bcf.write(str(tmp_path / "x.bcfzip"), t, "Obra")
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        assert "bcf.version" in names and len([n for n in names if n.endswith("markup.bcf")]) == 2
        vp = z.read(f"{t[0].guid}/viewpoint.bcfv").decode()
        assert 'IfcGuid="0QRQhbsj1SUhwEzHhOI_G9"' in vp and "<PerspectiveCamera>" in vp
        import xml.dom.minidom
        for n in names:
            xml.dom.minidom.parseString(z.read(n))            # XML bien formado
    assert sorted(bcf.read_titles(p)) == ["Choque 01: T1 / pilar", "Paso de muro 01"]
