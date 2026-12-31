# SPDX-License-Identifier: GPL-3.0-or-later
"""Piezas de conducto como las definen la UNE 100716 (rectangular) y la UNE 100717 (circular): se dibujan y se
miden como una sola pieza cuando la norma las define así (codo reducción, pantalón, cuello, te y cruz cónicas,
derivación en Y, injerto rectangular sobre circular). Redes sintéticas, sin datos de obra."""
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import Network, load_config, solve  # noqa: E402
from redaire.core.model import Settings  # noqa: E402


def _codo_que_reduce():
    st = Settings(shape="rectangular", circuit_name="EXT")
    pts = [(0, 0, 2600), (6000, 0, 2600), (6000, 6000, 2600)]
    net = Network.from_lines(list(zip(pts, pts[1:])), st)
    net.set_source(pts[0])
    net.add_terminal(pts[1], 2500, 20)
    net.add_terminal(pts[2], 800, 20)
    return net


def test_codo_reduccion_una_pieza():
    """UNE 100716 3.5 (fig. 4): codo y cambio de medida en el mismo nudo = un codo reducción, sin reducción aparte;
    L = desarrollo exterior con la boca mayor, S con la boca de mayor perímetro."""
    from redaire.core import geom3d
    from redaire.core.une_en1506 import rect_elbow_center_radius_mm
    net = _codo_que_reduce()
    res = solve(net)
    pcs = res.une.pieces
    cr = [p for p in pcs if p.kind == "codo reduccion"]
    assert len(cr) == 1 and "3.5" in cr[0].note
    assert not [p for p in pcs if p.kind in ("reduccion", "codo")]
    si = res.segments["T1"].section
    so = res.segments["T2"].section
    w = max(si.a, so.a) / 1000
    rc = rect_elbow_center_radius_mm(w * 1000, 1.0) / 1000
    L = math.pi / 2 * (rc + w / 2)
    assert cr[0].s_formula == pytest.approx(max(si.perimeter_m, so.perimeter_m) * (L + 0.024))
    g = geom3d.plan(net, res, load_config())
    codos = [f for f in g.fittings if f.kind == "codo"]
    assert len(codos) == 1 and codos[0].subtype == "reducción"
    assert codos[0].section_in == si and codos[0].section_out == so
    assert not [f for f in g.fittings if f.kind == "reduccion"]


def test_pantalon_una_pieza_con_la_boca_comun():
    """UNE 100716 3.12 (fig. 11): S = 2(A+B)·(L+UT) con la boca común (o el bulto de las piernas si es mayor)."""
    from test_structure import _red_bajo_altura_libre
    res = solve(_red_bajo_altura_libre(4000))
    pants = [p for p in res.une.pieces if p.kind == "pantalon"]
    assert len(pants) == 2 and all("3.12" in p.note for p in pants)
    t3 = res.segments["T3"].section
    env = t3.envelope()
    for p in pants:
        f = res.fittings[p.ref]
        common = res.segments[f.seg_in].section
        perim = max(common.perimeter_m, 2 * (env.a + env.b) / 1000)
        assert p.s_formula == pytest.approx(perim * (0.30 + 0.024))


def _y(shape_legs="circular"):
    st = Settings(shape="circular", circuit_name="EXT")
    lines = [((0, 0, 2600), (3000, 0, 2600)), ((3000, 0, 2600), (5000, 2000, 2600)),
             ((3000, 0, 2600), (5000, -2000, 2600))]
    net = Network.from_lines(lines, st)
    net.set_source((0, 0, 2600))
    net.add_terminal((5000, 2000, 2600), 600, 20)
    net.add_terminal((5000, -2000, 2600), 600, 20)
    return net


def test_derivacion_en_y_sin_diametro():
    """UNE 100717 4.10/4.11: dos piernas a 45° = derivación, L = L1 + L2 + L3 (sin sumar el Ø como la cruz)."""
    res = solve(_y())
    d = [p for p in res.une.pieces if p.kind.startswith("derivacion")]
    assert len(d) == 1 and not [p for p in res.une.pieces if p.kind in ("cruz", "te")]
    body = res.segments["T1"].section.a / 1000
    leg = res.segments["T2"].section.a / 1000
    conical = leg < body
    assert d[0].kind == ("derivacion conica" if conical else "derivacion")
    l1 = body / 2 + (0.30 if conical else 0.0)
    assert d[0].s_formula == pytest.approx(l1 + 2 * (leg + 0.10))


def test_injerto_rectangular_sobre_circular():
    """UNE 100717 4.16: ramal rectangular sobre conducto circular, ØE = 2(A+B)/π y 1 ml."""
    st = Settings(shape="circular", circuit_name="EXT")
    lines = [((0, 0, 2600), (4000, 0, 2600)), ((4000, 0, 2600), (8000, 0, 2600)),
             ((4000, 0, 2600), (4000, 3000, 2600))]
    net = Network.from_lines(lines, st)
    net.set_source((0, 0, 2600))
    net.add_terminal((8000, 0, 2600), 600, 20)
    net.add_terminal((4000, 3000, 2600), 400, 20)
    res0 = solve(net)
    br = next(f for f in res0.fittings.values() if f.kind == "derivacion" and f.path == "ramal")
    net.segments[br.seg_out].shape = "rectangular"
    res = solve(net)
    inj = [p for p in res.une.pieces if p.kind == "injerto rectangular"]
    assert len(inj) == 1 and inj[0].unit == "ml" and inj[0].s == 1.0
    sec = res.segments[br.seg_out].section
    assert sec.shape == "rectangular"
    assert f"ØE {2 * (sec.a + sec.b) / math.pi:.0f}" in inj[0].size


def test_climaver_derivacion_mtr_y_codo_con_reduccion_aparte():
    """CLIMAVER (manual de montaje 2026, 2.4 y Método del Tramo Recto): el ramal a 90° sale a 45° y gira otros 45°
    (codo de tres piezas, el codo por defecto); el codo que cambia de medida va como codo y reducción (UNE 92315
    3.2 y 3.3: el codo reducción es solo de chapa)."""
    from redaire.core import geom3d
    st = Settings(shape="rectangular", circuit_name="IMP", duct_type="climaver")
    lines = [((0, 0, 2600), (4000, 0, 2600)), ((4000, 0, 2600), (8000, 0, 2600)),
             ((4000, 0, 2600), (4000, 3000, 2600))]
    net = Network.from_lines(lines, st)
    net.set_source((0, 0, 2600))
    net.add_terminal((8000, 0, 2600), 600, 20)
    net.add_terminal((4000, 3000, 2600), 400, 20)
    for s in net.segments.values():                  # mismo alto: derivación (más bajo sería un zapato)
        s.fixed_h = 300
    res = solve(net)
    g = geom3d.plan(net, res, load_config())
    body = next(f for f in g.fittings if f.kind == "derivacion")
    assert [e.subtype for e in body.branch_elbows] == ["tres piezas"]
    assert abs(body.branch_elbows[0].angle_deg - 90) < 1e-6
    net = _codo_que_reduce()
    net.settings.duct_type = "climaver"
    res = solve(net)
    g = geom3d.plan(net, res, load_config())
    assert [f.subtype for f in g.fittings if f.kind == "codo"] != ["reducción"]
    assert [f for f in g.fittings if f.kind == "reduccion"]


def test_aislamiento_de_pantalon_con_recargo():
    """UNE 92315 4.6: aislamiento de un pantalón de chapa = (P1·l1 + P2·l2 + P3·l3)·1,4."""
    from test_structure import _red_bajo_altura_libre
    net = _red_bajo_altura_libre(4000)
    net.settings.duct_type = "aislado_exterior"
    res = solve(net)
    pl = [x for x in res.ins_lines if x.kind == "pantalon"]
    assert len(pl) == 2 and all(x.m2 > 0 and "4.6" in x.note for x in pl)


def test_bim_clase_material_y_medicion_une_de_cada_pieza():
    """IFC: cada pieza con su tipo (BEND, TRANSITION, JUNCTION, OBSTRUCTION), su material y sus m² UNE; la tapa del
    extremo cerrado es una pieza (OBSTRUCTION) y el pantalón una bifurcación (JUNCTION)."""
    from redaire.core import geom3d
    from redaire.core.bim import network_elements
    net = _codo_que_reduce()
    net.settings.system = "extraccion"
    res = solve(net)
    pl = geom3d.plan(net, res, load_config())
    els = network_elements(net, res, pl, res.settings)
    by = {}
    for e in els:
        by.setdefault((e.ifc_type, e.predefined), []).append(e)
    bend = by[("Duct Fitting", "BEND")][0]
    assert bend.props["Material"][1] == "galvanizado" and bend.props["Superficie_UNE_m2"][1] > 0
    assert "codo reduccion" in bend.props["Medicion_piezas"][1]
    segs = by[("Duct Segment", "RIGIDSEGMENT")]
    assert all(e.props["Superficie_UNE_m2"][1] > 0 for e in segs)
    total = sum(e.props.get("Superficie_UNE_m2", ("", 0))[1] for e in els)
    assert total == pytest.approx(res.une.total, abs=0.01)     # todas las piezas UNE van a algún elemento
    from test_structure import _red_bajo_altura_libre
    net = _red_bajo_altura_libre(4000)
    res = solve(net)
    els = network_elements(net, res, geom3d.plan(net, res, load_config()), res.settings)
    pant = [e for e in els if e.name.startswith("Pantalón")]
    assert len(pant) == 2 and all(e.predefined == "JUNCTION" and "pantalon" in e.props["Medicion_piezas"][1]
                                  for e in pant)


def test_une_en1506_reduccion_excentrica():
    """UNE-EN 1506 5.4.5 (fig. 8): concéntrica l = (d1 − d2)/(2·tg(α/2)); excéntrica l = (d1 − d2)/tg α."""
    from redaire.core.une_en1506 import eccentric_reduction_length_mm, reduction_length_mm
    assert reduction_length_mm(400, 300, 30, False) == pytest.approx(100 / (2 * math.tan(math.radians(15))))
    assert eccentric_reduction_length_mm(400, 300, 30, False) == pytest.approx(100 / math.tan(math.radians(30)))
    assert eccentric_reduction_length_mm(400, 300, 30) == pytest.approx(100 / math.tan(math.radians(30)) + 2 * 50)


def ejemplo_climaver():
    """Red CLIMAVER de ejemplo: codo, te (derivación MTR), zapato y derivación de 1 a 2 al final."""
    st = Settings(shape="rectangular", circuit_name="IMP", duct_type="climaver")
    A, B, C, D = (0, 0, 2600), (4000, 0, 2600), (4000, 4000, 2600), (7000, 4000, 2600)
    E, F, G = (4000, 8000, 2600), (1500, 8000, 2600), (4000, 11000, 2600)
    H, J = (6500, 11000, 2600), (1500, 11000, 2600)
    net = Network.from_lines([(A, B), (B, C), (C, D), (C, E), (E, F), (E, G), (G, H), (G, J)], st)
    net.set_source(A)
    for p, q in ((D, 1200), (F, 400), (H, 800), (J, 800)):
        net.add_terminal(p, q, 20)
    pos = {n.xyz: nid for nid, n in net.nodes.items()}
    for s in net.segments.values():
        s.fixed_h = 200 if {s.n1, s.n2} == {pos[E], pos[F]} else 300
    return net, pos


def test_climaver_zapato():
    """Manual CLIMAVER 2026, 2.4.4: el ramal más bajo que el principal sale con un zapato (cara de aguas arriba a
    45°, 10 cm); el de su misma altura, con la derivación MTR; la te sin paso recto, con dos codos MTR. La medición
    UNE 92315 suma la cara exterior del zapato y el IFC dice qué pieza lleva cada ramal."""
    from redaire.core import bim, geom3d
    from redaire.core.climaver import ZAPATO_MM
    net, pos = ejemplo_climaver()
    res = solve(net)
    g = geom3d.plan(net, res, load_config())
    bodies = {f.node: f for f in g.fittings if f.kind == "derivacion"}
    kinds = {xyz: [e.kind for e in bodies[nid].branch_elbows] for xyz, nid in pos.items() if nid in bodies}
    assert kinds[(4000, 4000, 2600)] == ["codo"]
    assert kinds[(4000, 8000, 2600)] == ["zapato"]
    assert kinds[(4000, 11000, 2600)] == ["codo", "codo"]
    assert len([f for f in g.fittings if f.kind == "codo"]) == 1
    z = bodies[pos[(4000, 8000, 2600)]].branch_elbows[0]
    trunk = res.segments[[sid for sid, s in res.segments.items() if s.n_to == pos[(4000, 8000, 2600)]][0]].section
    br = res.segments[z.seg_out].section
    assert br.b == 200 and trunk.b == 300
    # el ramal empieza tras el zapato: pared del principal + 10 cm
    sg = g.segments[z.seg_out]
    assert abs(sg.start[0] - (4000 - trunk.a / 2 - ZAPATO_MM)) < 1e-6
    # el cuerpo de la te abarca la base del zapato (ancho del ramal + 45°)
    body = bodies[pos[(4000, 8000, 2600)]]
    assert body.start[1] <= 8000 - br.a / 2 - ZAPATO_MM
    # la norma no cuenta la cara a 45°: se mide como injerto, hasta la cara opuesta del principal (UNE 92315 fig. 5)
    assert not [ln for ln in res.ins_lines if ln.kind == "zapato"]
    e = res.segments[z.seg_out].insulation_mm
    ln = next(x for x in res.ins_lines if x.seg == z.seg_out and x.kind == "derivacion")
    assert ln.m2 == pytest.approx(2 * (br.a + br.b + 4 * e) / 1000 * (trunk.a + 2 * e) / 2000)
    els = bim.network_elements(net, res, g, res.settings)
    j = [x for x in els if x.key[0] == "fit" and x.predefined == "JUNCTION"]
    zj = [x for x in j if any("zapato" in str(v[1]) for v in x.props.values())]
    assert len(zj) == 1 and zj[0].props["Correccion_UNE92315_m2"][1] == pytest.approx(
        sum(ln.m2 for ln in res.ins_lines if ln.kind == "derivacion" and ln.ref in {f.id for f in res.fittings.values()
                                                         if f.node == pos[(4000, 8000, 2600)]}), abs=1e-3)


def test_ifcreal_negativo_no_se_pierde():
    """El exportador IFC de FreeCAD pone 0 en los IfcReal negativos: core/bim los marca como texto y ifc_post los
    devuelve a IfcReal (la corrección UNE 92315 de una derivación resta)."""
    from redaire.core.bim import NEG_REAL, BimElement
    e = BimElement(("fit", 0), "Duct Fitting", "x", props={"A": ("IfcReal", -0.4554), "B": ("IfcReal", 0.531),
                                                           "C": ("IfcReal", 0.0)})
    p = e.ifc_properties()
    assert p["A"].endswith(f";;IfcLabel;;{NEG_REAL}-0.4554")
    assert p["B"].endswith(";;IfcReal;;0.531") and p["C"].endswith(";;IfcReal;;0")


def test_eje_guia_arriba_reduccion_excentrica():
    """Eje guía en la cara de arriba (regla de Juancar: siempre un eje guía en todo el trazado): las caras de arriba
    de todos los tramos quedan a la cota del trazado, la reducción sale excéntrica con la cara de arriba recta y el
    IFC lo dice (TRANSITION, Forma_reduccion, Cara_recta)."""
    from redaire.core import bim, geom3d
    st = Settings(shape="rectangular", circuit_name="EXT", guide="arriba")
    pts = [(0, 0, 2600), (5000, 0, 2600), (10000, 0, 2600), (10000, 3000, 2600)]
    net = Network.from_lines(list(zip(pts, pts[1:])), st)
    net.set_source(pts[0])
    net.add_terminal(pts[1], 2500, 20)
    net.add_terminal(pts[3], 600, 20)
    res = solve(net)
    g = geom3d.plan(net, res, load_config())
    for sid, sg in g.segments.items():
        h = res.segments[sid].section.b
        assert sg.start[2] + h / 2 == pytest.approx(2600) and sg.end[2] + h / 2 == pytest.approx(2600)
    reds = [f for f in g.fittings if f.kind == "reduccion"]
    assert reds and all(f.subtype == "excéntrica, cara de arriba recta" for f in reds
                        if f.section_in.b != f.section_out.b)
    els = bim.network_elements(net, res, g, res.settings)
    tr = [x for x in els if x.predefined == "TRANSITION"]
    assert tr and all(x.props["Forma_reduccion"][1] in ("excéntrica", "concéntrica") for x in tr)
    exc = [x for x in tr if x.props["Forma_reduccion"][1] == "excéntrica"]
    assert exc and all(x.props["Cara_recta"][1] == "arriba" for x in exc)
