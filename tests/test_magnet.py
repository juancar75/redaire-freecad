# SPDX-License-Identifier: GPL-3.0-or-later
"""Imán de rejillas: cara, posición, medida y estado según el ratón."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import magnet as mg  # noqa: E402

DOWN = (0.0, 0.0, -1.0)              # vista en planta: rayo vertical


def _duct(**kw):
    d = dict(a=(0.0, 0.0, 3000.0), b=(6000.0, 0.0, 3000.0), shape="rectangular", w=600.0, h=300.0,
             end_a=mg.End("pieza"), end_b=mg.End("libre"))
    d.update(kw)
    return mg.Duct(**d)


def fixed(face, du, rot):
    return (400.0, 150.0, "400x150") if not rot else (150.0, 400.0, "400x150")


def test_lateral_en_planta():
    du = _duct()
    sn = mg.snap([du], (3020.0, 450.0, 9000.0), DOWN, 200.0, fixed)
    assert sn.face == "lateral izquierda" and sn.along == 3000.0            # paso de 50 mm
    assert sn.center == pytest.approx((3000.0, 300.0 + mg.COLLAR_MM, 3000.0))
    assert sn.neck[0] == pytest.approx((3000.0, 0.0, 3000.0))
    assert sn.status == "ok" and sn.L == 400 and sn.H == 150
    assert mg.snap([du], (3000.0, -420.0, 9000.0), DOWN, 200.0, fixed).face == "lateral derecha"
    assert mg.snap([du], (3000.0, 1500.0, 9000.0), DOWN, 200.0, fixed) is None       # lejos: sin imán


def test_dentro_abajo_arriba():
    du = _duct()
    assert mg.snap([du], (3000.0, 50.0, 9000.0), DOWN, 200.0, fixed).face == "abajo"
    sn = mg.snap([du], (3000.0, 50.0, 9000.0), DOWN, 200.0, fixed, inner_face="arriba")
    assert sn.face == "arriba" and sn.center[2] == pytest.approx(3000 + 150 + mg.COLLAR_MM)
    # vista de lado (rayo según -Y): por encima del conducto → arriba
    sn = mg.snap([du], (3000.0, 5000.0, 3300.0), (0.0, -1.0, 0.0), 200.0, fixed)
    assert sn.face == "arriba"
    circ = _duct(shape="circular", w=400.0, h=400.0)
    assert mg.snap([circ], (3000.0, 5000.0, 3350.0), (0.0, -1.0, 0.0), 200.0, fixed).face != "arriba"


def test_frontal_y_recto_previo():
    du = _duct()
    sn = mg.snap([du], (6150.0, 0.0, 9000.0), DOWN, 200.0, fixed)
    assert sn.face == "frontal" and sn.center == pytest.approx(du.b) and sn.neck is None
    sn = mg.snap([du], (300.0, 450.0, 9000.0), DOWN, 200.0, fixed)          # pegado a la pieza
    assert sn.status == "aviso" and "1,5 × lado mayor" in sn.reasons[0]
    du2 = _duct(positive=False)
    assert mg.snap([du2], (300.0, 450.0, 9000.0), DOWN, 200.0, fixed).status == "ok"   # retorno


def test_solape_y_partir():
    ducts = [_duct()]
    sn = mg.snap(ducts, (3000.0, 450.0, 9000.0), DOWN, 200.0, fixed)
    ducts = mg.split(ducts, sn)
    assert len(ducts) == 2 and ducts[0].end_b.kind == "rejilla" and ducts[1].end_a.kind == "rejilla"
    # junto a la anterior: se aparta hasta dejar el hueco
    sn2 = mg.snap(ducts, (3100.0, 450.0, 9000.0), DOWN, 200.0, fixed)
    assert sn2.duct == 1 and sn2.along >= 200 + mg.GAP_MM + 200 - 1e-6
    tiny = [_duct(b=(500.0, 0.0, 3000.0), end_b=mg.End("rejilla", 200.0))]
    assert mg.snap(tiny, (250.0, 450.0, 9000.0), DOWN, 200.0, fixed).status == "mal"


def test_sin_medida_y_catalogo():
    du = _duct(h=200.0)
    assert mg.snap([du], (3000.0, 450.0, 9000.0), DOWN, 200.0, lambda f, d, r: None).status == "mal"
    from redaire.core import terminals as tc
    model = next(m for m, c in tc.catalogs().items() if c.get("type") == "rejilla")
    sz = mg.catalog_size(model, 300.0, 40.0, "lateral izquierda", _duct(), False)
    assert sz is None or sz[1] <= 300 - mg.SIDE_MARGIN_MM
    assert mg.catalog_size("manual", 300.0, 35.0, "abajo", _duct(), False)[2] == ""
    assert mg.catalog_size(model, 300.0, 35.0, "abajo", _duct(), False, fixed="600x150")[:2] == (600.0, 150.0)


def test_montante():
    du = _duct(a=(0.0, 0.0, 0.0), b=(0.0, 0.0, 3000.0), end_a=mg.End("pieza"), end_b=mg.End("pieza"))
    sn = mg.snap([du], (450.0, 0.0, 1500.0), (0.0, -1.0, 0.0), 200.0, fixed)
    assert sn.face.startswith("lateral") and sn.center[0] > 300


def test_anchor_points_like_easyduct():
    from redaire.core import magnet as mg
    du = mg.Duct((0.0, 0.0, 3000.0), (4000.0, 0.0, 3000.0), "rectangular", 400.0, 300.0,
                 end_a=mg.End("pieza"), end_b=mg.End("pieza"))
    size = lambda face, d, rot: (300.0, 150.0, "300x150")
    # ratón junto a la cara izquierda, cerca del centro del tramo (2000 mm): se engancha al centro
    sn = mg.snap([du], (2060.0, 400.0, 5000.0), (0.0, 0.0, -1.0), 600.0, size)
    names = [n for n, _ in sn.anchors]
    assert names == ["primero", "recto suficiente", "centro", "último"]
    assert sn.anchor == "centro" and abs(sn.along - 2000.0) < 1e-6
    # cerca del recto suficiente (1,5 × 400 + 150 = 750 mm)
    sn = mg.snap([du], (700.0, 400.0, 5000.0), (0.0, 0.0, -1.0), 600.0, size)
    assert sn.anchor == "recto suficiente" and abs(sn.along - 750.0) < 1e-6 and sn.status == "ok"
    # lejos de los anclajes: por pasos de 50 mm
    sn = mg.snap([du], (1420.0, 400.0, 5000.0), (0.0, 0.0, -1.0), 600.0, size)
    assert sn.anchor == "" and abs(sn.along - 1400.0) < 1e-6


def test_opposite_grille_same_tee():
    """Rejillas enfrentadas (extracción de garaje a dos caras): la segunda se engancha enfrente de la primera."""
    from redaire.core import magnet as mg
    du = mg.Duct((0.0, 0.0, 3000.0), (6000.0, 0.0, 3000.0), "rectangular", 600.0, 300.0,
                 end_a=mg.End("pieza"), end_b=mg.End("libre"), positive=False)
    size = lambda face, d, rot: (400.0, 150.0, "400x150")
    a = mg.snap([du], (3000.0, 600.0, 5000.0), (0.0, 0.0, -1.0), 600.0, size)
    assert a.face == "lateral izquierda" and abs(a.along - 3000.0) < 1e-6
    ducts = mg.split([du], a, "R-01")
    # enfrente (lateral derecha), cerca del punto de la primera: engancha en la misma te
    b = mg.snap(ducts, (3080.0, -600.0, 5000.0), (0.0, 0.0, -1.0), 600.0, size)
    assert b.face == "lateral derecha" and b.opposite and b.anchor == "enfrente de R-01" and b.status == "ok"
    assert abs(b.axis_point[0] - 3000.0) < 1e-6
    ducts2 = mg.split(ducts, b, "R-02")
    assert len(ducts2) == 2 and ducts2[0].end_b.double and ducts2[1].end_a.double
    assert not ducts[0].end_b.double                              # deshacer: la lista anterior queda intacta
    # en la misma cara que la primera, junto a ella: no cabe (se solapa)
    c = mg.snap(ducts, (3080.0, 600.0, 5000.0), (0.0, 0.0, -1.0), 600.0, size)
    assert not c.opposite and abs(c.along - 3000.0) > 1.0


def test_alignment_guides_like_easyduct():
    """Líneas de alineación: la rejilla se engancha a la misma X (o Y) que otra ya puesta, con su guía."""
    from redaire.core import magnet as mg
    du = mg.Duct((0.0, 3000.0, 3000.0), (6000.0, 3000.0, 3000.0), "rectangular", 400.0, 300.0,
                 end_a=mg.End("pieza"), end_b=mg.End("libre"))
    size = lambda face, d, rot: (300.0, 150.0, "300x150")
    others = [("R-01", (2380.0, 300.0, 3000.0))]                    # rejilla de otro conducto, en x = 2380
    sn = mg.snap([du], (2450.0, 3400.0, 5000.0), (0.0, 0.0, -1.0), 600.0, size, others=others)
    assert sn.anchor == "alineada con R-01 (X)" and abs(sn.axis_point[0] - 2380.0) < 1e-6
    assert sn.guides and sn.guides[0][0] == (2380.0, 300.0, 3000.0) and abs(sn.guides[0][1][0] - 2380.0) < 1e-6
    far = mg.snap([du], (1600.0, 3400.0, 5000.0), (0.0, 0.0, -1.0), 600.0, size, others=others)
    assert not far.anchor.startswith("alineada") and not far.guides
