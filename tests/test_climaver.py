# SPDX-License-Identifier: GPL-3.0-or-later
"""Conducto CLIMAVER: cálculo, RITE, soportes, medición UNE 92315, BC3, despiece y BIM."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from redaire.core import bc3, climaver as cv, load_config, solve, tarifa, workshop  # noqa: E402
from test_core import _rect_side_grilles  # noqa: E402


def _net(**kw):
    net = _rect_side_grilles()
    net.settings.duct_type = "climaver"
    for k, v in kw.items():
        setattr(net.settings, k, v)
    return net


def test_tables():
    assert cv.support_spacing(800, 300) == 2.40 and cv.support_spacing(1000, 300) == 1.80
    assert cv.support_spacing(1600, 300) == 1.20
    assert cv.reinforcement(400, 300, 800) is None
    assert cv.reinforcement(550, 300, 500) == 1200 and cv.reinforcement(550, 300, 700) == 600
    assert cv.reinforcement(1300, 300, 100) == 600 and cv.reinforcement(1300, 300, 700) == 400
    assert cv.measured_m2(500, 300, 25, 2) == pytest.approx(2 * (0.55 + 0.35) * 2)
    assert cv.panel_m2(500, 300, 25, 2) == pytest.approx((1.6 + 0.2) * 2)
    assert cv.panel_m2(500, 300, 40, 1) == pytest.approx(1.9)


def test_calculo():
    res = solve(_net())
    segs = [s for s in res.segments.values() if s.section]
    assert all(s.material == "panel_lana_vidrio" and s.thickness is None for s in segs)
    assert all(s.insulation_mm == 25 and s.climaver_m2 > s.sheet_m2 for s in segs)
    assert all(s.hanger_info["climaver"] and s.hanger_rod == "M4" for s in segs)
    assert not any("RITE" in w for w in res.warnings)          # 25 mm a λ 0,032 ≥ 24 mm
    assert res.une.total == 0                                    # sin UNE 100716 (es de chapa)
    bare = solve(_rect_side_grilles())
    seg = next(iter(bare.segments))
    # Neto y Plus R: rozamiento de chapa galvanizada (Manual de conductos CLIMAVER 2021, 6.2.1.1); los demás, sin
    # ensayo publicado, con la rugosidad del panel de lana de vidrio de ASHRAE (más rugoso)
    assert res.segments[seg].r == pytest.approx(bare.segments[seg].r)
    apta = solve(_net(climaver="apta"))
    assert apta.segments[seg].r > bare.segments[seg].r


def test_derivacion_1_a_2_y_simetrica():
    """Te sin paso recto en dos ramales rectangulares: C de la Y simétrica del manual de conductos (6.3.1.2), no
    PENDIENTE; en chapa solo si la te de SMACNA no tiene dato."""
    from test_piezas_une import ejemplo_climaver
    net, pos = ejemplo_climaver()
    res = solve(net)
    g = pos[(4000, 11000, 2600)]
    fs = [f for f in res.fittings.values() if f.node == g and f.kind == "derivacion"]
    assert len(fs) == 2 and all(f.k is not None and "Y simétrica" in f.source for f in fs)
    c, _ = cv.y_symmetric_c(fs[0].a_out / fs[0].a_in, False)
    assert fs[0].k == pytest.approx(c * (fs[0].v_in / fs[0].v_out) ** 2)
    assert cv.y_symmetric_c(0.5, False)[0] == 0.30 and cv.y_symmetric_c(1.0, True)[0] == 0.07
    assert cv.y_symmetric_c(0.2, False)[0] == 0.30


def test_avisos():
    res = solve(_net(location="exterior"))
    assert any("no es para exterior" in w for w in res.warnings)
    assert any("no llega a 40 mm" in w for w in res.warnings)
    res = solve(_net(location="exterior", climaver="star"))
    assert not any("no es para exterior" in w or "RITE" in w for w in res.warnings)
    assert any("800 Pa" in w for w in solve(_net(pressure_class=1000)).warnings)


def test_bc3_y_despiece():
    res = solve(_net())
    tar = tarifa.from_config(load_config())
    text = bc3.to_bc3(res, "Obra", res.settings, tarifa=tar)
    assert "CLIMAVER Neto 25 mm" in text and "UNE 92315" in text and "RA7#" not in text
    rec = [r.split("|") for r in text.split("\r\n") if r.startswith("~C|ISOCVNETO|")]
    assert rec and float(rec[0][4]) == 29.10
    dec = [r for r in text.split("\r\n") if r.startswith("~D|RA1.001|")]
    assert dec and "ISOCVNETO" in dec[0]
    ext = sum(ln.m2 for ln in res.ins_lines)
    m2 = sum(s.climaver_m2 for s in res.segments.values()) + ext
    pm2 = sum(s.panel_m2 for s in res.segments.values()) + ext      # 25 mm: panel ≈ medición
    rend = float(dec[0].split("|")[2].split("\\")[2])
    assert rend == pytest.approx(pm2 / m2 * 1.10, abs=5e-3)  # 25 mm: + 20 cm = + 8·e: ≈ 1; + 10 % de merma
    assert "ISOCINTA360\\" in dec[0]                         # cinta 1,5 m/m² en rollos de 50 m
    cinta = [r.split("|") for r in text.split("\r\n") if r.startswith("~C|ISOCINTA360|")]
    assert float(cinta[0][4]) == 29.25
    assert "Soporte CLIMAVER" in text
    ws = workshop.build([(res, "R")], load_config())
    assert not ws.pieces or all(p.shape != "rectangular" for p in ws.pieces)
    row = next(r for r in ws.materials if r[0] == "Panel CLIMAVER")
    assert row[2] == pytest.approx(round(pm2 * 1.10, 2), abs=0.02)
    assert not any(r[0] == "Chapa" for r in ws.materials)


def test_bim():
    from redaire.core.bim import network_elements
    from redaire.core.geom3d import plan
    net = _net()
    res = solve(net)
    els = network_elements(net, res, plan(net, res, load_config()), net.settings)
    assert not [e for e in els if e.ifc_type == "Covering"]
    seg = next(e for e in els if e.key[0] == "seg" and "Producto" in e.props)
    assert seg.props["Producto"][1] == "CLIMAVER Neto" and seg.props["Espesor_panel_mm"][1] == 25


def _codo_y_reduccion(duct_type, **kw):
    """Tramo recto, reducción (medida fijada) y codo de 90º, con una rejilla al final."""
    from redaire.core.model import Network, Settings
    st = Settings(shape="rectangular", fixed_height=300, duct_type=duct_type, **kw)
    net = Network.from_lines([((0, 0, 3000), (4000, 0, 3000)), ((4000, 0, 3000), (8000, 0, 3000)),
                              ((8000, 0, 3000), (8000, 3000, 3000))], st)
    big = next(s for s in net.segments.values()
               if (0, 0, 3000) in (tuple(net.nodes[s.n1].xyz), tuple(net.nodes[s.n2].xyz)))
    big.fixed_w, big.fixed_h = 800, 300
    net.add_terminal((8000, 3000, 3000), 1500, name="R1", model="manual")
    net.set_source((0, 0, 3000))
    return solve(net)


def test_une92315_piezas():
    """Cap. 3 (CLIMAVER) y cap. 4 (aislamiento de chapa): correcciones de piezas sobre los ejes."""
    import math
    from redaire.core.une92315 import ext_perimeter_m
    res = solve(_net())
    der = [ln for ln in res.ins_lines if ln.kind == "derivacion"]
    assert der and all(ln.m2 > 0 for ln in der)                  # fig. 5: hasta la cara opuesta del principal
    for ln in der:
        f = res.fittings[ln.ref]
        P, half = (ext_perimeter_m(res.segments[f.seg_out].section, 25), (res.segments[f.seg_in].section.a + 50) / 2000)
        assert ln.m2 == pytest.approx(P * half)
    res = _codo_y_reduccion("climaver")
    red = next(ln for ln in res.ins_lines if ln.kind == "reduccion")
    f = res.fittings[red.ref]
    pi, po = (ext_perimeter_m(res.segments[x].section, 25) for x in (f.seg_in, f.seg_out))
    from redaire.core.climaver import reduction_length_mm
    si, so = res.segments[f.seg_in].section, res.segments[f.seg_out].section
    l_red = reduction_length_mm(max(abs(si.a - so.a), abs(si.b - so.b)), 300) / 1000   # 7 a 1, como se dibuja
    assert red.m2 == pytest.approx((pi - po) * l_red)            # sección mayor en toda la pieza, en el tramo que sale
    from redaire.core.une_en1506 import rect_elbow_center_radius_mm
    codo = next(ln for ln in res.ins_lines if ln.kind == "codo")
    f = res.fittings[codo.ref]
    assert f.subtype == "tres piezas"                            # codo MTR por defecto
    w = f.bend_w / 1000
    w_ext = (f.bend_w + 50) / 1000
    P = ext_perimeter_m(res.segments[f.seg_out].section, 25)
    r = rect_elbow_center_radius_mm(f.bend_w, 1.0) / 1000
    t, q = r, math.tan(math.pi / 8)                              # 90°: tan 45° = 1, dos cambios de 45°
    g = min(w / 2 * q + 0.01, t)
    L = 2 * g + 2 * (t - g) * math.cos(math.pi / 4) + 2 * w_ext * q
    assert codo.m2 == pytest.approx(P * (L - 2 * t))             # 3.2.2: L1 + L2 + L3 por la cara exterior
    res = _codo_y_reduccion("climaver", climaver_elbow="redondo")
    codo = next(ln for ln in res.ins_lines if ln.kind == "codo")
    assert codo.m2 == pytest.approx(P * (math.pi / 2 * (r + w_ext / 2) - 2 * r))   # 3.2.1: arco exterior
    steel = _codo_y_reduccion("aislado_exterior", insulation_mm=30)
    red = next(ln for ln in steel.ins_lines if ln.kind == "reduccion")
    f = steel.fittings[red.ref]
    pm = sum(ext_perimeter_m(steel.segments[x].section, 30) for x in (f.seg_in, f.seg_out)) / 2
    assert red.m2 == pytest.approx(0.4 * pm * 0.30)              # (Pm·L)·1,4 sobre Pm·L de los ejes
    codo = next(ln for ln in steel.ins_lines if ln.kind == "codo")
    assert 0 < codo.m2 < ext_perimeter_m(steel.segments[steel.fittings[codo.ref].seg_out].section, 30) * 0.4
    assert math.isclose(sum(s.insulation_m2 for s in steel.segments.values() if s.section),
                        sum(ext_perimeter_m(s.section, 30) * s.length for s in steel.segments.values() if s.section))


def _linea_con_punta(system="impulsion", z_rejilla=0.0, **kw):
    """Principal de 600x300 que baja a 300x300, una derivación en cada nudo y una punta de 0,5 m hasta la tapa."""
    from redaire.core.model import Network, Settings
    st = Settings(shape="rectangular", fixed_height=300, system=system, **{"duct_type": "climaver", **kw})
    y = 0 if z_rejilla else 2000
    p = [(0, 0, 3000), (4000, 0, 3000), (8000, 0, 3000), (8500, 0, 3000)]
    b = [(4000, y, 3000 + z_rejilla), (8000, y, 3000 + z_rejilla)]
    net = Network.from_lines(list(zip(p, p[1:])) + [(p[1], b[0]), (p[2], b[1])], st)
    for s in net.segments.values():
        xs = sorted((net.nodes[s.n1].x, net.nodes[s.n2].x))
        if xs[0] != xs[1]:
            s.fixed_w, s.fixed_h = (600 if xs[1] <= 4000 else 300), 300
        else:
            s.fixed_w, s.fixed_h = 200, 200
    for i, q in enumerate(b):
        net.add_terminal(q, 600, name=f"R{i}", model="manual")
    net.set_source(p[0])
    return net, solve(net)


def test_une92315_punta_reduccion_tras_te_y_bajadas():
    """Lo que se dibuja se mide: la punta pasada la última rejilla (3.1), la reducción del paso recto de una te (3.3) y
    el injerto hasta la cara opuesta del principal, que en una bajada es su alto (3.4, fig. 5)."""
    net, res = _linea_con_punta(z_rejilla=-1000)
    punta = next(s for s in res.segments.values() if s.q == 0)
    assert punta.climaver_m2 == pytest.approx(cv.measured_m2(300, 300, 25, 0.5)) and punta.panel_m2 > 0
    kinds = {k: [ln for ln in res.ins_lines if ln.kind == k] for k in ("reduccion", "derivacion")}
    assert len(kinds["reduccion"]) == 1                          # 600 a 300: 7 a 1 = 2,1 m con la sección mayor
    assert kinds["reduccion"][0].m2 == pytest.approx(2 * 0.3 * 2.1)
    assert [ln.m2 for ln in kinds["derivacion"]] == pytest.approx([1.0 * 0.175] * 2)     # medio alto: 350/2
    _, lado = _linea_con_punta()
    assert sorted(ln.m2 for ln in lado.ins_lines if ln.kind == "derivacion") == pytest.approx([1.0 * 0.175, 1.0 * 0.325])
    # la chapa aislada: la punta también lleva aislamiento
    _, aisl = _linea_con_punta(duct_type="aislado_exterior", insulation_mm=30)
    assert next(s for s in aisl.segments.values() if s.q == 0).insulation_m2 == pytest.approx(2 * 0.72 * 0.5)


def test_reduccion_no_mas_larga_que_su_tramo():
    from redaire.core.une92315 import ext_perimeter_m, fitting_lines
    res = _codo_y_reduccion("climaver")
    f = next(x for x in res.fittings.values() if x.kind == "reduccion")
    si, so = res.segments[f.seg_in], res.segments[f.seg_out]
    so.length = 0.38
    ln = next(x for x in fitting_lines(res, "climaver", load_config()) if x.kind == "reduccion")
    assert ln.m2 == pytest.approx((ext_perimeter_m(si.section, 25) - ext_perimeter_m(so.section, 25)) * 0.38)


def test_zapato_en_retorno_con_te_convergente():
    """En retorno el aire se junta: el zapato lleva la te convergente, no la tabla del bisel, que es de reparto."""
    for system in ("impulsion", "retorno"):
        _, res = _linea_con_punta(system)
        z = [f for f in res.fittings.values() if f.subtype == "zapato"]
        assert z and all(("14-13" in f.source) == (system == "retorno") for f in z), [f.source for f in z]
        assert all(("bisel de 45°" in f.source) == (system == "impulsion") for f in z)


def test_medicion_entre_ejes():
    """Opción «ejes» (como CYPE): sin líneas de piezas; la UNE 92315 da algo más por los codos."""
    une = _codo_y_reduccion("climaver")
    ejes = _codo_y_reduccion("climaver", ins_measure="ejes")
    assert une.ins_lines and not ejes.ins_lines
    tot = lambda r: sum(s.climaver_m2 for s in r.segments.values()) + sum(ln.m2 for ln in r.ins_lines)
    assert tot(une) > tot(ejes)
    text = bc3.to_bc3(ejes, "Obra", ejes.settings, tarifa=tarifa.from_config(load_config()))
    assert "entre ejes" in text and "(UNE 92315)" not in text


def test_piezas_mtr():
    from redaire.core.geom3d import plan
    from redaire.core.section import Section
    # anexo III tabla 2 (p. 105): 4,60 y 3,70 mm c.a. a 10 m/s en 390x310 → K 0,75 / 0,60
    assert cv.ELBOW_K90["redondo"] == pytest.approx(4.60 * 9.80665 / (0.6 * 100), abs=0.01)
    assert cv.ELBOW_K90["tres piezas"] == pytest.approx(3.70 * 9.80665 / (0.6 * 100), abs=0.01)
    assert cv.reduction_length_mm(100) == 700 and cv.reduction_length_mm(20, 300) == 300   # p. 64: 7 a 1
    from redaire.core import Network, Settings

    def l_net(kind):
        st = Settings(shape="rectangular", fixed_height=300, vmax_main=5.0, vmax_branch=3.0, target_friction=0.8,
                      system="impulsion", duct_type="climaver", climaver_elbow=kind)
        n = Network.from_lines([((0, 0, 3000), (4000, 0, 3000)), ((4000, 0, 3000), (8000, 0, 3000)),
                                ((8000, 0, 3000), (8000, 4000, 3000)), ((4000, 0, 3000), (4000, 2000, 3000))], st)
        n.add_terminal((8000, 4000, 3000), 800, kind="rejilla")
        n.add_terminal((4000, 2000, 3000), 1600, kind="rejilla")
        n.set_source((0, 0, 3000))
        return n
    for kind in cv.ELBOW_TYPES:
        net = l_net(kind)
        res = solve(net, load_config())
        codos = [f for f in res.fittings.values() if f.kind == "codo" and f.shape == "rectangular"]
        assert codos and all("anexo III" in f.source for f in codos)
        assert all(f.k == pytest.approx(cv.elbow_k(f.angle, kind, load_config()["fittings"]["angle_factor"])[0])
                   for f in codos)
        pl = plan(net, res, load_config())
        assert all(g.subtype == kind for g in pl.fittings if g.kind == "codo")
        txt = bc3.to_bc3(res, "Obra", net.settings)
        assert "Puerta de acceso en conducto de lana mineral" in txt and "Registro de inspección y limpieza" not in txt
    red = [g for g in pl.fittings if g.kind == "reduccion"]
    assert red, [g.kind for g in pl.fittings]
    for g in red:
        d = max(abs(g.section_in.a - g.section_out.a), abs(g.section_in.b - g.section_out.b))
        L = sum((g.end[i] - g.start[i]) ** 2 for i in range(3)) ** 0.5
        assert L == pytest.approx(min(cv.reduction_length_mm(d, 300), L), abs=1) and L >= 299
    assert Section("rectangular", 300, 300).a == 300


def test_une_en_13403_restricciones():
    from redaire.core import Network, Settings
    st = Settings(shape="rectangular", fixed_height=300, vmax_main=5.0, vmax_branch=3.0, target_friction=0.8,
                  system="extraccion", duct_type="climaver", air_temp=95.0)
    n = Network.from_lines([((0, 0, 0), (0, 0, 6000)), ((0, 0, 6000), (0, 0, 12000)),
                            ((0, 0, 12000), (3000, 0, 12000))], st)
    n.add_terminal((3000, 0, 12000), 1200, kind="rejilla")
    n.set_source((0, 0, 0))
    w = " | ".join(solve(n, load_config()).warnings)
    assert "montante de 12.0 m" in w and "humos de cocinas" in w and "95 °C" in w and cv.NORM in w
    st.system, st.air_temp = "impulsion", 20.0
    w = " | ".join(solve(n, load_config()).warnings)
    assert "humos de cocinas" not in w and "°C fuera" not in w and "montante de 12.0 m" in w


def test_bc3_fancoil_sin_precio():
    """Fancoil de catálogo en RA5: ud, con su punto de trabajo y sin precio."""
    from redaire.core.equipment import FancoilCheck
    net = _rect_side_grilles()
    res = solve(net, load_config())
    fc = FancoilCheck("media", 1200.0, 60.0, 1100.0, 45.0, True, "")
    it = bc3.fancoil_item("Daikin FWD10AT", fc)
    txt = bc3.to_bc3(res, "Obra", net.settings, equipment=[(it, "FC-01")], tarifa=tarifa.from_config(load_config()))
    line = next(ln for ln in txt.split("\r\n") if ln.startswith("~C|RA5.001"))
    assert "Fancoil Daikin FWD10AT" in line and line.split("|")[4] in ("", "0")
    assert "velocidad media" in txt and "FC-01" in txt
    assert bc3.fancoil_item("", fc) is None


def test_zapato_con_c_de_derivacion_a_bisel():
    """El zapato (ramal más bajo, entrada a 45°) lleva la C de la derivación a bisel de 45° del manual de conductos,
    sobre la mayor Pv de entrada y ramal; la te de su misma altura sigue con SMACNA."""
    from test_piezas_une import ejemplo_climaver
    from redaire.core.solver import dynamic_pressure
    net, pos = ejemplo_climaver()
    res = solve(net)
    z = [f for f in res.fittings.values() if f.subtype == "zapato"]
    assert len(z) == 1 and z[0].node == pos[(4000, 8000, 2600)] and "bisel de 45°" in z[0].source
    c, _ = cv.zapato_c(z[0].v_out / z[0].v_in)
    assert z[0].dp == pytest.approx(c * dynamic_pressure(max(z[0].v_in, z[0].v_out), res.settings.air_temp))
    te = [f for f in res.fittings.values() if f.node == pos[(4000, 4000, 2600)] and f.path == "ramal"]
    assert te and "SMACNA" in te[0].source
    assert cv.zapato_c(1.0)[0] == 0.24 and cv.zapato_c(0.05)[0] == 0.87
