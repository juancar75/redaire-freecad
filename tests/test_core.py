# SPDX-License-Identifier: GPL-3.0-or-later
import json
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import Network, NetworkError, Settings, load_config, solve  # noqa: E402
from redaire.core.fittings import StrictLibrary  # noqa: E402
from redaire.core.friction import pressure_gradient  # noqa: E402
from redaire.core.io_json import network_from_dict  # noqa: E402
from redaire.core.section import Section  # noqa: E402
from redaire.core.sizing import oval_from_round  # noqa: E402
from redaire.core.solver import fan_operating_point  # noqa: E402

EX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", "oficina.json")


# --------------------------------------------------------------- física
def test_friction_round_duct_matches_ashrae_chart():
    # Ø250, 1000 m3/h, galvanizado: el ábaco ASHRAE da ~1.4-1.5 Pa/m a ~5.7 m/s
    r, v, re, f = pressure_gradient(1000, 250, 0.09, 20)
    assert v == pytest.approx(5.66, abs=0.01)
    assert 1.3 < r < 1.6


def test_colebrook_against_explicit_haaland():
    r, v, re, f = pressure_gradient(3000, 400, 0.09, 20)
    eps = 0.09 / 400
    haaland = (-1.8 * math.log10((eps / 3.7) ** 1.11 + 6.9 / re)) ** -2
    assert f == pytest.approx(haaland, rel=0.02)


def test_rectangular_equivalent_huebscher():
    # tabla ASHRAE/SMACNA: 400x200 -> De ~ 305 mm
    assert Section("rectangular", 400, 200).de_mm == pytest.approx(305, abs=2)


def test_oval_keeps_round_perimeter():
    s = oval_from_round(500, 250)
    assert s.perimeter_m == pytest.approx(math.pi * 0.5, rel=1e-4)  # eje mayor redondeado a 0,1 mm
    assert s.de_mm < 500


# --------------------------------------------------------------- red
def simple_tee(**settings):
    net = Network.from_lines([((0, 0, 0), (4000, 0, 0)),
                              ((2000, 0, 0), (2000, 3000, 0))], Settings(**settings))
    net.add_terminal((4000, 0, 0), 600, name="A")
    net.add_terminal((2000, 3000, 0), 400, name="B")
    net.set_source((0, 0, 0))
    return net


def test_t_junction_is_split_and_flows_add_up():
    net = simple_tee()
    assert len(net.segments) == 3  # el tramo largo se parte en la T
    res = solve(net)
    first = [s for s in res.segments.values() if s.n_from == net.source.node][0]
    assert first.q == pytest.approx(1000)
    kinds = sorted((f.kind, f.path) for f in res.fittings.values())
    assert kinds == [("derivacion", "ramal"), ("derivacion", "recto")]


def test_critical_path_is_sum_of_route():
    res = solve(network_from_dict(json.load(open(EX))))
    for t in res.terminals.values():
        route = sum(res.segments[s].dp_total for s in t.route)
        assert t.dp_total == pytest.approx(route + t.dp_terminal)
    assert res.dp_critical == max(t.dp_total for t in res.terminals.values())
    assert min(t.imbalance for t in res.terminals.values()) == 0


def test_sizing_respects_limits():
    res = solve(network_from_dict(json.load(open(EX))))
    for s in res.segments.values():
        vmax = 7.0 if s.n_terminals > 1 else 4.5
        assert s.v <= vmax + 1e-9
        assert s.r <= 1.0 + 1e-9


def test_rectangular_fixed_height():
    res = solve(simple_tee(shape="rectangular", fixed_height=250))
    for s in res.segments.values():
        assert s.section.b == 250
        assert max(s.section.a, s.section.b) / min(s.section.a, s.section.b) <= 4


def test_strict_library_leaves_pending_not_zero():
    cfg = load_config()
    res = solve(simple_tee(), cfg, StrictLibrary(cfg))
    assert not res.complete
    assert res.dp_critical is None
    assert "INCOMPLETO" in res.status


def test_generic_coefficients_are_not_validated():
    from redaire.core.fittings import GenericLibrary
    cfg = load_config()
    res = solve(simple_tee(), cfg, GenericLibrary(cfg))
    assert res.complete and not res.validated


def test_ring_is_rejected():
    net = Network.from_lines([((0, 0, 0), (1000, 0, 0)), ((1000, 0, 0), (1000, 1000, 0)),
                              ((1000, 1000, 0), (0, 1000, 0)), ((0, 1000, 0), (0, 0, 0))])
    net.add_terminal((1000, 1000, 0), 100)
    net.set_source((0, 0, 0))
    with pytest.raises(NetworkError):
        solve(net)


def test_terminal_off_network_raises():
    net = Network.from_lines([((0, 0, 0), (1000, 0, 0))])
    with pytest.raises(ValueError):
        net.add_terminal((5000, 0, 0), 100)


def test_sheet_area_is_perimeter_times_length():
    res = solve(simple_tee())
    for s in res.segments.values():
        assert s.sheet_m2 == pytest.approx(s.section.perimeter_m * s.length)


# --------------------------------------------------------------- ventilador
def test_fan_point_exact_intersection():
    # curva recta 200 Pa a 0 y 0 Pa a 2000 m3/h; red k=1e-4 (100 Pa a 1000 m3/h)
    q, p = fan_operating_point([(0, 200), (2000, 0)], 1000, 100)
    expected = (-0.1 + math.sqrt(0.01 + 4 * 1e-4 * 200)) / (2 * 1e-4)
    assert q == pytest.approx(expected, rel=1e-6)
    assert p == pytest.approx(200 - 0.1 * q, rel=1e-6)


# --------------------------------------------------------------- fabricación (SMACNA)
from redaire.core import fabrication as fab  # noqa: E402


def test_round_thickness_dcs2005():
    assert fab.round_thickness(400, 500)[0] == 0.55          # 3-5M helicoidal
    assert fab.round_thickness(500, 500, spiral=False)[0] == 0.70  # 3-5M costura long.
    assert fab.round_thickness(800, 1000)[0] == 0.70         # fila 900 mm
    assert fab.round_thickness(250, -500)[0] == 0.48         # 3-10M sin rigidizadores
    assert fab.round_thickness(450, -1000)[0] == 0.85        # 3-11M
    t, why = fab.round_thickness(1200, -1000)
    assert t is None and "RIGIDIZADORES" in why


def test_rect_thickness_2_47m_and_reinforcement():
    assert fab.rect_thickness(400, 500)[0] == 0.70
    assert fab.rect_thickness(400, -250)[0] == 0.55          # vale para + y -
    assert fab.rect_thickness(700, 500)[0] == 1.31
    t, why = fab.rect_thickness(700, 1500)
    assert t is None and "REFUERZO" in why
    assert fab.rect_thickness(1300, 125)[0] is None


def test_oval_thickness_3_15m():
    assert fab.oval_thickness(600, 500)[0] == 0.70
    assert fab.oval_thickness(1100, 500)[0] == 0.85
    assert fab.oval_thickness(600, -500)[0] is None
    assert fab.oval_fitting_thickness(800) == 1.00


def test_commercial_rounds_up():
    s = [0.5, 0.6, 0.8, 1.0]
    assert fab.commercial(0.48, s) == 0.5
    assert fab.commercial(0.55, s) == 0.6
    assert fab.commercial(0.70, s) == 0.8
    assert fab.commercial(1.31, s) is None


def test_mitered_elbow_c7_and_seal_class():
    assert fab.mitered_elbow(4.0, 90)[:2] == (0.6, 3)
    assert fab.mitered_elbow(6.0, 45)[:2] == (1.0, 2)
    assert fab.mitered_elbow(9.0, 90)[:2] == (1.5, 5)
    assert fab.seal_class(1000) == "A" and fab.seal_class(750) == "B" and fab.seal_class(500) == "C"


def test_reinforcement_flag_reaches_result():
    net = simple_tee(shape="rectangular", fixed_height=200, pressure_class=1000, max_aspect=6)
    for t in net.terminals.values():
        t.flow = 3000
    res = solve(net)
    big = [s for s in res.segments.values() if s.section.major_mm > 450]
    assert big                                     # 1000 Pa sin refuerzo solo hasta 450 mm (2-47M): con refuerzo
    assert all(s.thickness and s.reinforcement_code and "1-7M" in s.thickness_src for s in big)
    assert not res.fabrication_issues


# --------------------------------------------------------------- SMACNA Duct Design 1990
from redaire.core import smacna_fittings as sf  # noqa: E402
from redaire.core.fittings import Fitting  # noqa: E402


def _fit(**kw):
    base = dict(id="A", node="N", seg_in="T1", seg_out="T2")
    base.update(kw)
    return Fitting(**base)


LIB = sf.SmacnaLibrary(load_config())


def test_round_tee_branch_hand_calc():
    # Ø400 2450 m3/h -> Ø200 350 m3/h, θ=90: Qb/Qc=1/7, Ab/Ac=0.25 (Tabla 14-14A)
    f = _fit(kind="derivacion", path="ramal", shape="circular", shape_in="circular", angle=90,
             q_in=2450, q_out=350, v_in=5.4, v_out=3.1,
             a_in=math.pi * 0.4 ** 2 / 4, a_out=math.pi * 0.2 ** 2 / 4)
    k, src = LIB.k(f)
    qb = 350 / 2450
    row02 = 1.3 + (1.9 - 1.3) * (qb - 0.1) / 0.1
    row03 = 1.1 + (1.4 - 1.1) * (qb - 0.1) / 0.1
    c = (row02 + row03) / 2
    assert k == pytest.approx(c * (5.4 / 3.1) ** 2, rel=1e-9)
    assert "14-14A" in src and "FUERA" not in src


def test_round_tee_no_data_is_pending():
    f = _fit(kind="derivacion", path="ramal", shape="circular", shape_in="circular", angle=90,
             q_in=1000, q_out=600, v_in=5, v_out=10, a_in=0.1, a_out=0.02)
    k, src = LIB.k(f)
    assert k is None and "PENDIENTE" in src


def test_main_path_coefficient():
    f = _fit(kind="derivacion", path="recto", shape="circular", shape_in="circular",
             q_in=1000, q_out=800, v_in=5, v_out=4, a_in=0.1, a_out=0.1)
    k, src = LIB.k(f)
    assert k == pytest.approx(0.02 * (5 / 4) ** 2)          # Vs/Vc = 0.8 -> C = 0.02


def test_round_gore_elbow_and_angle_factor():
    f = _fit(kind="codo", shape="circular", angle=45, rd=1.0, gores=4, v_in=6, v_out=6)
    k, src = LIB.k(f)
    assert k == pytest.approx(0.37 * 0.60)
    assert "14-10B" in src


def test_rect_elbow_with_reynolds():
    # 600x300 horizontal, R/W=1: H/W=0.5 -> C=0.25; D=400 mm, v=5 -> Re·1e-4=13.28
    f = _fit(kind="codo", shape="rectangular", angle=90, bend_w=600, bend_h=300, v_in=5, v_out=5)
    k, src = LIB.k(f)
    re4 = 66.4 * 400 * 5 * 1e-4
    kre = 1.30 + (1.15 - 1.30) * (re4 - 10) / 4
    assert k == pytest.approx(0.25 * kre)


def test_contraction_safe_side_and_expansion():
    f = _fit(kind="reduccion", shape="circular", a_in=0.1, a_out=0.07, v_in=4, v_out=5.7)
    k, src = LIB.k(f)
    assert k == pytest.approx(0.05) and "lado seguro" in src
    # ampliación en impulsión: 14-11A sobre la Pv de la entrada (pequeña) -> K sobre la salida ×(Vin/Vout)²
    f2 = _fit(kind="reduccion", shape="circular", a_in=0.05, a_out=0.1, v_in=6, v_out=3)
    k2, src2 = LIB.k(f2)
    assert "14-11A (ampliación)" in src2 and k2 > 0
    c = k2 / 4                                       # (6/3)² = 4
    assert 0.05 < c < 1.0
    # transformación de la boca Ø315 de un equipo a 400x300: 14-11B
    f3 = _fit(kind="reduccion", shape="rectangular", shape_in="circular", a_in=0.0779, a_out=0.12, v_in=5.7, v_out=3.7)
    k3, src3 = LIB.k(f3)
    assert "14-11B (ampliación)" in src3 and "transformación" in src3 and k3 > 0


def test_example_is_validated_with_smacna():
    res = solve(network_from_dict(json.load(open(EX))))
    assert res.library.startswith("SMACNA") and res.validated


# --------------------------------------------------------------- UNE 100716
def _rect_res(**cfg_over):
    d = json.load(open(EX))
    d["settings"].update(shape="rectangular", fixed_height=250)
    cfg = load_config()
    cfg["une100716"].update(cfg_over)
    return solve(network_from_dict(d), cfg)


def test_une100716_straight_piece_formula_and_minimum():
    res = _rect_res(max_piece_length=10.0)
    p = [p for p in res.une.pieces if p.kind == "recto" and p.ref == "T1"][0]
    sec = res.segments["T1"].section
    assert (sec.a, sec.b) == (600, 250)                         # par de la tabla 1 de UNE-EN 1505
    # T1 600x250, 3 m menos lo que ocupan las piezas de sus extremos; UT vaina 0,024
    assert p.s_formula == pytest.approx(2 * (0.60 + 0.25) * (p.length + 0.024))
    assert p.length < 3.0
    assert all(x.s >= 1.0 for x in res.une.pieces)
    assert all(x.s == max(x.s_formula, 1.0) for x in res.une.pieces)


def test_une100716_bifurcation_l2_is_90_elbow():
    """UNE 100716 3.9-3.11: cada ramal es un codo de 90° (L = desarrollo exterior); con paso recto, el tronco
    lleva su tramo L1 (lo que ocupa el codo mayor). En el ejemplo, cruces: bifurcación triple (3.11)."""
    res = _rect_res()
    b = [p for p in res.une.pieces if p.kind.startswith("bifurcacion")][0]
    f = res.fittings[b.ref]
    node = f.node
    main = res.segments[f.seg_in].section
    rams = [x for x in res.fittings.values() if x.node == node and x.kind == "derivacion" and x.path == "ramal"]
    straight = [x for x in res.fittings.values() if x.node == node and x.kind == "derivacion" and x.path == "recto"]
    from redaire.core.une_en1506 import rect_elbow_center_radius_mm
    s_exp, occ = 0.0, 0.0
    for r in rams:
        br = res.segments[r.seg_out].section
        rc = rect_elbow_center_radius_mm(br.a, 1.0) / 1000          # R/W 1 con r interior ≥ 100 mm
        s_exp += br.perimeter_m * (math.pi / 2 * (rc + br.a / 2000) + 0.024)
        occ = max(occ, rc)
    if straight:
        s_exp += main.perimeter_m * (occ + 0.024)
    assert b.kind == ("bifurcacion triple" if straight and len(rams) == 2 else b.kind)
    assert b.s_formula == pytest.approx(s_exp)


def test_une100716_union_profiles():
    s_vaina = _rect_res(union="vaina").une.total
    s_p30 = _rect_res(union="perfil30").une.total
    assert s_p30 > s_vaina


def test_une100716_m2_only_for_rectangular():
    res = solve(network_from_dict(json.load(open(EX))))
    assert res.une.total == 0 and res.une.total_ml > 0


# --------------------------------------------------------------- UNE 100717
def test_une100717_round_pieces_in_ml():
    res = solve(network_from_dict(json.load(open(EX))))
    pcs = res.une.pieces
    assert pcs and all(p.unit == "ml" and p.norm.startswith("UNE 100717") for p in pcs)
    assert all(p.s == max(p.s_formula, 1.0) for p in pcs)          # mínimo 1 ml por pieza
    cruz = [p for p in pcs if p.kind == "cruz conica" and p.ref == "A2"][0]
    # cruz cónica (4.9) Ø400 a Ø355 con dos ramales Ø200: L = L1 + L2 + L3 + Ø, L1 = 0,20 + 0,10 + cono 0,30,
    # L2 = L3 = 0,10; el cono va en la pieza, no como reducción aparte
    assert cruz.s_formula == pytest.approx(0.30 + 0.30 + 0.10 + 0.10 + 0.40)
    assert not [p for p in pcs if p.kind == "reduccion"]
    codo = [p for p in pcs if p.kind == "codo"][0]
    # codo Ø200, R = D (UNE-EN 1506 tabla 3): desarrollo exterior = π/2 · (0,20 + 0,10)
    assert codo.s_formula == pytest.approx(math.pi / 2 * (1.0 * 0.2 + 0.1))


def test_une100717_tubes_split_by_commercial_length():
    d = {"settings": {"shape": "circular"},
         "lines": [[[0, 0, 0], [7500, 0, 0]]],
         "terminals": [{"at": [7500, 0, 0], "flow": 500}],
         "source": {"at": [0, 0, 0]}}
    res = solve(network_from_dict(d))
    tubes = [p.s for p in res.une.pieces if p.kind == "tubo"]
    assert tubes == [3.0, 3.0, 1.5]
    d["lines"] = [[[0, 0, 0], [6400, 0, 0]]]
    d["terminals"][0]["at"] = [6400, 0, 0]
    tubes = [(p.s_formula, p.s) for p in solve(network_from_dict(d)).une.pieces if p.kind == "tubo"]
    assert tubes[-1][0] == pytest.approx(0.4) and tubes[-1][1] == 1.0


# --------------------------------------------------------------- UNE-EN 1507
from redaire.core import une_en1507 as en1507  # noqa: E402


def test_en1507_leak_limit_formula():
    assert en1507.f_max("B", 500) == pytest.approx(0.009 * 500 ** 0.65 * 1e-3)
    assert en1507.f_max("A", 400) / en1507.f_max("C", 400) == pytest.approx(9.0)


def test_en1507_pressure_classes():
    assert en1507.pressure_class("B", 300)[0] == 1
    assert en1507.pressure_class("B", 800)[0] == 2
    assert en1507.pressure_class("C", 1500)[0] == 3
    assert en1507.pressure_class("A", 500)[0] is None          # clase A solo hasta +400 Pa
    assert en1507.pressure_class("B", -500)[0] == 0
    assert en1507.pressure_class("B", -600)[0] is None         # B: depresión límite 500 Pa
    assert en1507.pressure_class("C", -750)[0] == 0


def test_en12237_circular_limits():
    assert en1507.circular_ok("A", 500)[0] and not en1507.circular_ok("A", 600)[0]
    assert en1507.circular_ok("B", 1000)[0] and not en1507.circular_ok("B", -800)[0]
    assert en1507.circular_ok("C", -750)[0] and en1507.circular_ok("D", 2000)[0]
    res = solve(network_from_dict(json.load(open(EX))))
    rows = dict((r[0], r[1]) for r in en1507.check(res, "B", 500))
    assert "UNE-EN 12237" in "".join(rows) and "Fuga máx. admisible de la red" in rows


# --------------------------------------------------------------- terminales de catálogo
from redaire.core import terminals as tcat  # noqa: E402


def test_koolair_exact_table_points():
    s = tcat.select("KOOLAIR 20-SH", 600, size="400x150")
    assert (s.dp, s.lwa, s.x, s.vk) == pytest.approx((10, 32, 5.2, 4.5))


def test_koolair_power_law_interpolation():
    s = tcat.select("KOOLAIR 20-SH", 300, size="300x100")
    tl = math.log(300 / 240) / math.log(340 / 240)
    assert s.dp == pytest.approx(7 * (13 / 7) ** tl)


def test_koolair_auto_selection_respects_lwa():
    s = tcat.select("KOOLAIR 20-SH", 900, lwa_max=35)
    assert s.lwa <= 35 and s.size == "600x150"
    assert tcat.select("KOOLAIR 20-SH", 900, lwa_max=25).size == "1000x150"   # 900 m3/h -> 25 dB(A)
    assert tcat.select("KOOLAIR 20-SH", 5000) is None


def test_catalog_terminals_in_network():
    d = json.load(open(EX))
    for t in d["terminals"]:
        t["model"] = "KOOLAIR 20-SH"
    res = solve(network_from_dict(d))
    # 350 m3/h y LwA <= 35: la menor que cumple es 300x100 (o 200x150)
    assert all(t.size == "300x100" and t.dp_terminal > 0 for t in res.terminals.values())
    assert res.complete
    d["terminals"][0]["size"] = "200x100"           # 350 m3/h está en el último punto de la tabla
    d["terminals"][1]["flow"] = 9000
    res = solve(network_from_dict(d))
    assert not res.complete                          # terminal sin medida posible -> PENDIENTE


def test_koolair_return_grille_20_45h():
    assert "KOOLAIR 20-45-H" in tcat.models()
    s = tcat.select("KOOLAIR 20-45-H", 550, size="400x300")
    assert (s.dp, s.lwa, s.vk) == pytest.approx((6, 32, 2.7)) and s.x is None
    auto = tcat.select("KOOLAIR 20-45-H", 600, lwa_max=32)
    assert auto.size == "800x200" and auto.lwa <= 32      # 300x300 llega a 660 pero con 40 dB(A) antes


def test_koolair_double_deflection_20dh():
    s = tcat.select("KOOLAIR 20-DH", 760, size="600x150")
    assert (s.dp, s.lwa, s.x, s.vk) == pytest.approx((9, 32, 6.1, 4.8))
    # doble deflexión pierde más que simple a igual medida y caudal
    assert tcat.select("KOOLAIR 20-DH", 600, size="400x150").dp > tcat.select("KOOLAIR 20-SH", 600, size="400x150").dp


def test_koolair_21svc_duct_compatibility():
    s = tcat.select("KOOLAIR 21-SVC", 420, size="625x75")
    assert (s.dp, s.lwa, s.x, s.vk) == pytest.approx((20, 32, 6.7, 4.9))
    # en conducto Ø250 solo valen alturas de 75 mm (Ø100-400)
    auto = tcat.select("KOOLAIR 21-SVC", 420, duct_d=250)
    assert auto.size.endswith("x75")
    # 325x125 comparte datos con 625x75 pero en Ø250 no cabe: aviso
    assert "AVISO" in tcat.select("KOOLAIR 21-SVC", 420, size="325x125", duct_d=250).source


def test_koolair_21dvc():
    s = tcat.select("KOOLAIR 21-DVC", 960, size="1225x125")
    assert (s.dp, s.lwa, s.x, s.vk) == pytest.approx((9, 32, 7.1, 3.7))
    assert set(tcat.models()) >= {"manual", "KOOLAIR 20-SH", "KOOLAIR 20-DH", "KOOLAIR 20-45-H",
                                  "KOOLAIR 21-SVC", "KOOLAIR 21-DVC"}


def test_koolair_22_5_reticula():
    s = tcat.select("KOOLAIR 22-5", 1315, size="400x300")
    assert (s.dp, s.lwa, s.vk) == pytest.approx((21, 32, 3.6))
    si = tcat.select("KOOLAIR 22-5-I", 780, size="400x300")
    assert (si.dp, si.lwa, si.vk) == pytest.approx((20, 32, 3.6))
    # la inclinada pasa menos caudal a igual ruido
    assert tcat.select("KOOLAIR 22-5-I", 1000).size != tcat.select("KOOLAIR 22-5", 1000).size


def test_koolair_210ta_louver_matches_catalog_example():
    # ejemplo del catálogo: 3000 m3/h, 850x500 -> Af 0,3268 m2, 2,5 m/s; malla: 28 Pa toma, 30 Pa expulsión
    t = tcat.select("KOOLAIR 210-TA", 3000, size="850x500", direction="toma")
    e = tcat.select("KOOLAIR 210-TA", 3000, size="850x500", direction="expulsion")
    assert t.vk == pytest.approx(2.55, abs=0.01)
    assert t.dp == pytest.approx(28, abs=2) and e.dp == pytest.approx(30, abs=2)
    auto = tcat.select("KOOLAIR 210-TA", 3000)
    assert auto.vk <= 2.5


def test_koolair_rotational_diffusers_40_2():
    s = tcat.select("KOOLAIR DF-RO", 690, size="24")     # ficha DFRO (con plénum)
    assert (s.dp, s.lwa) == pytest.approx((27, 40)) and s.vk is None
    assert "594x594" in s.source and "Ø249" in s.source and "B ≈ 5.5" in s.source
    auto = tcat.select("KOOLAIR DF-RA", 650, lwa_max=35)
    assert auto.lwa <= 35 and auto.size == "32"     # el 24 pasa de 35 dB(A) a 650 m3/h; el 32 da ~33,6
    assert tcat.select("KOOLAIR DF-RQ", 900, size="36").dp == pytest.approx(34)


def test_extra_loss_and_locked_size():
    from redaire.core import Network, solve
    from redaire.core.model import seg_key
    def build():
        net = Network.from_lines([((0, 0, 0), (6000, 0, 0))])
        net.set_source((0, 0, 0))
        net.add_terminal((6000, 0, 0), 600, 20)
        return net
    base = solve(build())
    net = build()
    net.add_extra_loss((6000, 0, 0), 50, "batería")
    res = solve(net)
    assert res.dp_critical == pytest.approx(base.dp_critical + 50)
    assert any(f.kind == "adicional" and f.dp == 50 for f in res.fittings.values())
    net = build()
    assert net.lock_sizes({seg_key((6000, 0, 0), (0, 0, 0)): "400x200"}) == 1
    res = solve(net)
    s = list(res.segments.values())[0]
    assert s.section.label() == "400x200" and s.locked


def _demo_result(shape="circular"):
    from redaire.core.io_json import load_network
    from redaire.core import solve
    net = load_network(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", "oficina.json"))
    net.settings.shape = shape
    if shape != "circular":
        net.settings.fixed_height = 250
    return net, solve(net)


@pytest.mark.parametrize("shape", ["circular", "rectangular"])
def test_bc3_export(tmp_path, shape):
    from redaire.core import bc3
    net, res = _demo_result(shape)
    path = tmp_path / "red.bc3"
    n = bc3.write_bc3(res, str(path), "Oficina", net.settings)
    raw = path.read_bytes()
    assert b"\r\n" in raw and raw.decode("cp1252")
    text = raw.decode("cp1252")
    assert text.startswith("~V|RedAire|FIEBDC-3/2002|") and "|ANSI|" in text.splitlines()[0]
    recs = [l for l in text.split("\r\n") if l]
    codes = [r.split("|")[1] for r in recs if r.startswith("~C|")]
    assert len(codes) == len(set(codes)) and all(len(c.rstrip("#")) <= 12 for c in codes)
    assert sum(1 for c in codes if "#" not in c) == n
    # el total de cada ~M coincide con la suma de sus líneas y con la medición UNE
    tot = {"m2": 0.0, "ml": 0.0}
    units = {r.split("|")[1]: r.split("|")[2] for r in recs if r.startswith("~C|")}
    for r in recs:
        if r.startswith("~M|"):
            f = r.split("|")
            child = f[1].split("\\")[1]
            vals = f[4].split("\\")
            rows = [vals[i:i + 6] for i in range(0, len(vals) - 1, 6)]
            assert all(len(r) == 6 for r in rows)
            lines = [float(r[3]) for r in rows if r[0] == "" and r[2] != ""]
            assert float(f[3]) == pytest.approx(sum(lines), abs=0.01)
            if units[child] in tot:
                tot[units[child]] += float(f[3])
    assert tot["m2"] == pytest.approx(res.une.total, abs=0.05)
    assert tot["ml"] == pytest.approx(res.une.total_ml, abs=0.05)
    assert "RA3#" in text  # terminales


def _m_rows(text, child):
    """Líneas (tipo, comentario, uds, largo) del ~M de una partida."""
    for r in text.split("\r\n"):
        if r.startswith("~M|") and r.split("|")[1].endswith("\\" + child):
            vals = r.split("|")[4].split("\\")
            return [vals[i:i + 4] for i in range(0, len(vals) - 1, 6)], float(r.split("|")[3])
    raise KeyError(child)


def test_circuit_label():
    from redaire.core.model import Settings
    assert Settings(system="retorno", floor="Sótano 1", circuit_name="UTA-01").circuit_label == \
        "Retorno · Sótano 1 · UTA-01"
    assert Settings(system="admision").circuit_label == "Admisión"
    assert Settings(system="admision", pressure_class=500).signed_pressure == -500
    assert Settings(system="expulsion", pressure_class=500).signed_pressure == 500


def test_bc3_breakdown_by_circuit():
    """Dos circuitos con las mismas partidas: una sola partida con desglose y subtotales."""
    from redaire.core import bc3
    net1, res1 = _demo_result()
    net1.settings.floor, net1.settings.circuit_name = "Sótano 1", "UTA-01"
    net2, res2 = _demo_result()
    net2.settings.system, net2.settings.floor = "retorno", "Planta 1"
    text = bc3.to_bc3([(res1, net1.settings), (res2, net2.settings)], "Obra")
    rows, total = _m_rows(text, "RA2.001")
    heads = [r[1] for r in rows if r[0] == "" and r[2] == ""]
    subs = [r[1] for r in rows if r[0] == "1"]
    assert heads == ["Impulsión · Sótano 1 · UTA-01", "Retorno · Planta 1"]
    assert subs == ["Subtotal " + h for h in heads]
    single, _ = _m_rows(bc3.to_bc3(res1, "x", net1.settings), "RA2.001")
    one = sum(float(r[3]) for r in single if r[0] == "" and r[2])
    assert total == pytest.approx(2 * one, abs=0.02)
    assert "→" not in text and text.encode("cp1252")


def _simple_net(q, system, length=6000):
    from redaire.core import Network, solve
    from redaire.core.model import Settings
    net = Network.from_lines([((0, 0, 0), (length, 0, 0))], Settings(system=system))
    net.set_source((0, 0, 0))
    net.add_terminal((length, 0, 0), q, 20)
    return solve(net)


def test_available_pressure_interpolation():
    from redaire.core.equipment import available_pressure
    curve = [[1000, 500], [2000, 300]]
    assert available_pressure(curve, 1500) == pytest.approx(400)
    assert available_pressure(curve, 900) is None and available_pressure(curve, 2100) is None


def test_recuperador_luymar_auto_and_fixed():
    from redaire.core import equipment as eq
    nets = {"impulsion": _simple_net(2000, "impulsion"), "admision": _simple_net(2000, "admision", 2000),
            "retorno": _simple_net(2000, "retorno"), "expulsion": _simple_net(2000, "expulsion", 2000)}
    r = eq.check("Luymar UR-EC", "auto", "F6+F8", "F6", nets)
    assert r.status == "CUMPLE" and r.model == "UR-2200-EC"     # UR-1800 no llega a 2000 m³/h
    sup = r.fans["impulsion"]
    assert sup.required == pytest.approx(nets["impulsion"].dp_critical + nets["admision"].dp_critical)
    # UR-2200 F6+F8 a 2000 m³/h: entre (1880, 200) y (2050, 105) -> 132,9 Pa (leído de gráfica)
    assert sup.available == pytest.approx(200 + (105 - 200) * (2000 - 1880) / (2050 - 1880), abs=0.1)
    assert sup.margin == pytest.approx(sup.available - sup.required)
    small = eq.check("Luymar UR-EC", "UR-800-EC", "F6", "F6", nets)
    assert small.status == "FUERA DE CURVA"
    assert any("RITE" in n for n in r.notes)                     # 2000 m³/h > 1008 m³/h


def test_recuperador_pending_and_imbalance():
    from redaire.core import equipment as eq
    nets = {"impulsion": _simple_net(3000, "impulsion"), "retorno": _simple_net(2400, "retorno")}
    r = eq.check("ARFIT ECOEVO 3", "ECOEVO 3 40", "F7", "M5", nets)
    assert r.fans["extraccion"].status == "PENDIENTE"            # falta la red de expulsión
    assert r.status == "PENDIENTE"
    assert any("Equilibrado" in n for n in r.notes) is False     # sin caudal de expulsión no hay comparación
    nets["expulsion"] = _simple_net(2400, "expulsion", 1000)
    r = eq.check("ARFIT ECOEVO 3", "ECOEVO 3 40", "F7", "M5", nets)
    assert any("tabla 15): AB 5" in n and "0,80" in n for n in r.notes)   # 2400/3000 = 0,80: sobrepresión fuerte
    assert r.fans["impulsion"].status == "CUMPLE"                # 3000 m³/h a ~600 Pa disponibles


def test_sp_cad_compact_curves_match_nominal_table():
    """Validación de la digitalización: a caudal nominal el catálogo da 150 Pa disponibles (F7)."""
    from redaire.core import equipment as eq
    cat = eq.families()["S&P CAD-COMPACT"]
    for name, md in cat["models"].items():
        p = eq.available_pressure(md["curves"]["F7"], md["q_nominal"])
        if name == "CAD-COMPACT 3200":
            assert p == pytest.approx(116, abs=10)        # discrepancia del catálogo (nota en JSON)
        else:
            assert p == pytest.approx(150, abs=10), name


def test_cad_compact_minimum_speed_note():
    from redaire.core import equipment as eq
    nets = {"impulsion": _simple_net(400, "impulsion"), "expulsion": _simple_net(400, "expulsion", 1000),
            "retorno": _simple_net(400, "retorno")}
    r = eq.check("S&P CAD-COMPACT", "CAD-COMPACT 500", "F7", "M5", nets)
    assert r.status == "CUMPLE"
    assert any(n.startswith("Basta con la consigna") for n in r.fans["impulsion"].notes)


def test_cvht_catalog_example():
    """Ejemplo del catálogo S&P: 3000 m³/h a 30 mmcda (294 Pa) -> CVHT-9/9 a 1300 rpm.

    La curva de 1300 rpm leída da 290 Pa a 3000 m³/h (−1,3 %, dentro de la precisión del
    dibujo); RedAire no redondea a favor y elige la siguiente, 1350 rpm.
    """
    from redaire.core import equipment as eq
    md = eq.families()["S&P CVHT"]["models"]["CVHT-9/9"]
    assert eq._rpm_pressure(md, 1300, 3000) == pytest.approx(294.2, rel=0.02)
    fs = eq.check_fan("S&P CVHT", "CVHT-9/9", "auto", 3000, 294.2)
    assert fs.status == "CUMPLE" and fs.setting == "1350 rpm"
    fixed = eq.check_fan("S&P CVHT", "CVHT-9/9", "1300 rpm", 3000, 294.2)
    assert fixed.status == "NO CUMPLE" and fixed.margin == pytest.approx(-3.7, abs=1)
    auto = eq.check_fan("S&P CVHT", "auto", "auto", 3000, 294.2)
    assert auto.model == "CVHT-9/9"


def test_chgt_against_erp_table_and_auto_angle():
    """Curva estática + Pv de salida = presión total del punto ErP (dato tabulado del catálogo)."""
    import math
    from redaire.core import equipment as eq
    md = eq.families()["S&P CHGT"]["models"]["CHGT/4-1000-3 (300ºC/2h - 400ºC/2h)"]
    e = md["erp"]["8°"]                      # 21.339 m³/h, 234 Pa totales
    pv = 1.204 * (e["q_opt"] / 3600 / (math.pi * 1.0 ** 2 / 4)) ** 2 / 2
    assert eq.available_pressure(md["settings"]["8°"], e["q_opt"]) + pv == pytest.approx(234, abs=5)
    fs = eq.check_fan("S&P CHGT", "CHGT/4-1000-3 (300ºC/2h - 400ºC/2h)", "auto", 30000, 150)
    assert fs.status == "CUMPLE" and fs.motor_kw is not None
    first_ok = [a for a in md["settings"] if (eq.available_pressure(md["settings"][a], 30000) or -1) >= 150][0]
    assert fs.setting == first_ok
    t400 = eq.check_fan("S&P CHGT", "auto", "auto", 20000, 200, temperature="400ºC/2h")
    assert "400ºC/2h" in t400.model and t400.status == "CUMPLE"


def _rect_side_grilles(stub=450):
    """Conducto rectangular con rejillas 20-DH en los dos laterales y una al final."""
    st = Settings(shape="rectangular", fixed_height=300, vmax_main=4.0, vmax_branch=3.0, target_friction=0.5)
    xs = (3000, 6000, 9000, 12000)
    ys = [stub if i % 2 == 0 else -stub for i in range(len(xs))]
    net = Network.from_lines([((0, 0, 3000), (13000, 0, 3000))] +
                             [((x, 0, 3000), (x, y, 3000)) for x, y in zip(xs, ys)], st)
    for i, (x, y) in enumerate(zip(xs, ys)):
        net.add_terminal((x, y, 3000), 450, name=f"R-{i + 1:02d}", model="KOOLAIR 20-DH")
    net.add_terminal((13000, 0, 3000), 450, name="R-05", model="KOOLAIR 20-DH")
    net.set_source((0, 0, 3000))
    return net


def test_grille_neck_takes_grille_size():
    """El cuello corto y perpendicular de una rejilla de pared en red rectangular es de su medida."""
    net = _rect_side_grilles()
    res = solve(net)
    assert res.status.startswith("CÁLCULO VALIDADO")
    necks = [s for s in res.segments.values() if "cuello de rejilla" in s.size_src]
    assert len(necks) == 4                      # la del final va en línea: es frontal, no cuello
    for s in necks:
        t = next(t for t in res.terminals.values() if s.id in t.route[-1:])
        assert s.section.label() == t.size and "lateral" in t.fit_note
    # cuello recto medido como cuello UNE 100716 3.17 (sin codo) y sin avisos de piezas que no caben
    assert sum(p.kind == "cuello" for p in res.une.pieces) == 4
    assert not any("ocupan más" in w for w in res.warnings)
    # un ramal largo (> 1 m) se dimensiona normal
    res2 = solve(_rect_side_grilles(stub=1500))
    assert not any("cuello" in s.size_src for s in res2.segments.values() if s.length > 1.0)


def test_grille_rules_frontal_and_lateral():
    """Reglas de colocación: la rejilla se adapta al conducto (frontal) y cabe en su alto (lateral)."""
    from redaire.core.solver import GRILLE_SIDE_MARGIN_MM
    res = solve(_rect_side_grilles())
    r5 = next(t for t in res.terminals.values() if t.name == "R-05")
    feed = res.segments[r5.route[-1]].section
    L, H = (float(x) for x in r5.size.split("x"))
    assert (L <= feed.a and H <= feed.b) or (L <= feed.b and H <= feed.a)
    assert "frontal" in r5.fit_note
    # conducto bajo (150): las laterales tienen que ser de H ≤ 100
    net = _rect_side_grilles()
    net.settings.fixed_height = 150
    res = solve(net)
    for t in res.terminals.values():
        if "lateral" in t.fit_note:
            assert float(t.size.split("x")[1]) <= 150 - GRILLE_SIDE_MARGIN_MM
    # la red del usuario no se toca (las medidas van en una copia)
    assert all(t.size is None for t in net.terminals.values())


def test_grille_frontal_no_fit_measures_transformation():
    """Si ninguna medida cabe en la cara, aviso (no validado) y transformación medida UNE 100716."""
    net = Network.from_lines([((0, 0, 0), (3000, 0, 0))], Settings(shape="rectangular"))
    net.add_terminal((3000, 0, 0), 600, name="R", model="KOOLAIR 20-DH")
    net.set_source((0, 0, 0))
    seg = next(iter(net.segments.values()))
    seg.fixed_w, seg.fixed_h = 150, 100
    res = solve(net)
    t = next(iter(res.terminals.values()))
    assert "AVISO" in t.dp_source and not res.validated
    assert any("rejilla" in p.size and p.kind == "reduccion" for p in res.une.pieces)


def test_grille_min_distance_to_fittings():
    """Recto previo a una rejilla ≥ 1,5 × lado mayor desde codo/te/reducción: aviso, sin invalidar."""
    # frontal a 0,25 m de un codo
    net = Network.from_lines([((0, 0, 0), (3000, 0, 0)), ((3000, 0, 0), (3000, 250, 0))],
                             Settings(shape="rectangular", fixed_height=200))
    net.add_terminal((3000, 250, 0), 300, name="R", model="KOOLAIR 20-DH")
    net.set_source((0, 0, 0))
    res = solve(net)
    t = next(iter(res.terminals.values()))
    assert "recto previo 0,25 m desde codo" in t.fit_note and "1,5 ×" in t.fit_note
    assert any(w.startswith("R: recto previo") for w in res.warnings)
    assert "AVISO" not in t.dp_source          # aviso de colocación: no cambia el estado
    # lateral: te a 0,5 m de un codo en un tronco de 600 (pide 0,90 m)
    net = _rect_side_grilles()
    res = solve(net)
    assert not any("recto previo" in t.fit_note for t in res.terminals.values())
    net = Network.from_lines([((0, 0, 0), (0, 3000, 0)), ((0, 3000, 0), (4000, 3000, 0)),
                              ((500, 3000, 0), (500, 3450, 0))],
                             Settings(shape="rectangular", fixed_height=300, vmax_main=4.0, vmax_branch=3.0,
                                      target_friction=0.5))
    net.add_terminal((500, 3450, 0), 450, name="L", model="KOOLAIR 20-DH")
    net.add_terminal((4000, 3000, 0), 1500, name="F", model="KOOLAIR 20-DH")
    net.set_source((0, 0, 0))
    res = solve(net)
    lat = next(t for t in res.terminals.values() if t.name == "L")
    assert "lateral" in lat.fit_note and "recto previo 0,50 m desde codo" in lat.fit_note
    # configurable
    cfg = load_config()
    cfg["rejillas"]["dist_min_piezas"] = 0.5
    assert "recto previo" not in next(t for t in solve(net, cfg).terminals.values() if t.name == "L").fit_note


# --------------------------------------------------------------- retorno (SMACNA 14-13 / 14-11)
def test_smacna_converging_tables_against_book():
    """Valores leídos en la imagen de SMACNA Duct Design 1990, págs. 14.24, 14.28 y 14.29."""
    assert sf.CTEE_BRANCH[4][3] == 1.1 and sf.CTEE_BRANCH[0][0] == 0.40 and sf.CTEE_BRANCH[9][6] == 1.1
    assert sf.CTEE_MAIN == [0.16, 0.27, 0.38, 0.46, 0.53, 0.57, 0.59, 0.60, 0.59, 0.55]
    assert sf.CRT_C["14-13D"][0][4] == 1.03 and sf.CRT_C["14-13D"][1][9] == 5.13
    assert sf.CRT_C["14-13C"][0][6] == 1.93 and sf.CRT_C["14-13C"][1][0] == -0.49
    assert sf.CWYE_BRANCH[6][6] == 0.69 and sf.CWYE_MAIN[0][0] == -8.6
    assert sf.DIV_RECT[0] == [0.18, 0.22, 0.25, 0.29, 0.31, 0.32, 0.33, 0.30]
    assert sf.DIV_ROUND[2][4][7] == 0.89


def _conv(**kw):
    base = dict(id="A", kind="derivacion", node="N", seg_in="T1", seg_out="T2", shape="circular",
                shape_in="circular", angle=90.0, path="ramal", q_in=1000.0, q_out=500.0,
                v_in=5.0, v_out=5.0, a_in=0.0556, a_out=0.0222)
    base.update(kw)
    return Fitting(**base)


def test_converging_junction_coefficients():
    lib = sf.SmacnaLibrary(load_config(), converging=True)
    # te 90° circular, Qb/Qc 0,5, Ab/Ac 0,4 -> C = 1,1 sobre Pv del tramo común (v_in)
    k, src = lib.k(_conv(a_out=0.4 * 0.0556, v_out=10.0))
    assert k == pytest.approx(1.1 * (5 / 10) ** 2) and "14-13B" in src and "convergente" in src
    # paso recto: C(Qb/Qc 0,5) = 0,53
    k, src = lib.k(_conv(path="recto", angle=0.0, q_out=500.0, a_out=0.0556, v_out=2.5))
    assert k == pytest.approx(0.53 * (5 / 2.5) ** 2) and "14-13B (paso recto" in src
    # rectangular: 14-13D, Vc < 6 m/s, Qb/Qc 0,5 -> 1,03 (Ab/Ac 0,5: sin hipótesis)
    k, src = lib.k(_conv(shape="rectangular", shape_in="rectangular", a_in=0.12, a_out=0.06, v_out=5.0))
    assert k == pytest.approx(1.03) and "14-13D" in src and "HIPÓTESIS" not in src
    k, src = lib.k(_conv(shape="rectangular", shape_in="rectangular", a_in=0.12, a_out=0.06, v_in=7.0, v_out=7.0))
    assert k == pytest.approx(1.17)
    _, src = lib.k(_conv(shape="rectangular", shape_in="rectangular", a_in=0.12, a_out=0.03))
    assert "HIPÓTESIS: la tabla es para Ab/Ac = 0,5" in src
    # en impulsión la misma pieza sigue con 14-14
    _, src = sf.SmacnaLibrary(load_config()).k(_conv())
    assert "14-14A" in src


def test_return_reduction_is_expansion():
    """En retorno la reducción del solver es una ampliación en el sentido del aire: 14-11, Pv aguas arriba."""
    lib = sf.SmacnaLibrary(load_config(), converging=True)       # θ = 30° por defecto
    f = _conv(kind="reduccion", path="", shape="rectangular", shape_in="rectangular",
              a_in=0.24, a_out=0.06, v_in=2.0, v_out=8.0)        # A1/A = 4
    k, src = lib.k(f)
    assert k == pytest.approx(0.50) and "14-11B" in src
    k, src = sf.SmacnaLibrary(load_config()).k(f)
    assert "14-12A" in src


def test_return_network_uses_converging_and_checks_catalog():
    net = _rect_side_grilles()
    net.settings.system = "retorno"
    res = solve(net)                       # 20-DH es de impulsión
    srcs = " ".join(f.source for f in res.fittings.values() if f.kind == "derivacion")
    assert "14-13" in srcs and "14-14" not in srcs
    assert all("AVISO: KOOLAIR 20-DH es de impulsion" in t.dp_source for t in res.terminals.values())
    assert not res.validated
    for t in net.terminals.values():
        t.model = "KOOLAIR 22-5"
    res = solve(net)
    assert not any("es de impulsion" in t.dp_source for t in res.terminals.values())
    # la distancia a piezas no se aplica en aspiración
    assert not any("recto previo" in t.fit_note for t in res.terminals.values())


def test_fancoil_check():
    from redaire.core.equipment import check_fancoil
    sp = [("V1", 400, 20), ("V2", 600, 40), ("V3", 800, 60)]
    c = check_fancoil(550, 35, sp)
    assert c.ok and c.speed == "V2"
    c = check_fancoil(550, 35, sp, "V1")
    assert c.ok is False and "AVISO" in c.text
    assert check_fancoil(900, 30, sp).ok is False
    assert check_fancoil(500, 30, []).ok is None and "PENDIENTE" in check_fancoil(500, 30, []).text


def test_fancoil_catalogo_daikin():
    from redaire.core import equipment as eq
    cat = eq.fancoil_catalogs()
    assert cat["FWD08AF"]["tubos"] == 4 and cat["FWD08AT"]["tubos"] == 2
    sp = eq.fancoil_speeds("FWD08AF")
    assert sp == [("baja", 1194, 38), ("alta", 1600, 67)]
    c = eq.check_fancoil(1300, 50, sp)
    assert c.ok and c.speed == "alta"
    w = eq.fancoil_water("FWD08AF", "alta")
    assert "1322 l/h" in w and "23 kPa" in w and "4 tubos" in w
    w = eq.fancoil_water("FWD08AT", "alta")
    assert "1344 l/h" in w and "24 kPa" in w and "2 tubos" in w and "PENDIENTE" not in w
    assert eq.fancoil_speeds("FWD08AT") == [("baja", 1208, 38), ("alta", 1600, 67)]
    assert cat["FWD12AF"]["conexion_agua_calor"] == '1" macho' and cat["FWD04AT"]["conexion_agua"] == '3/4" macho'
    assert not any("pendiente" in m for m in cat.values())
    assert cat["FWD08AT"]["media"]["q"] == 1384 and "65/55" in eq.fancoil_water("FWD08AF", "alta")


def test_rite_tabla_2451_y_erp():
    from redaire.core import equipment as eq
    assert eq.rite_recovery_min(3000, 1800) is None                       # la tabla empieza en > 0,5 m³/s
    assert eq.RITE_RECOVERY_Q == pytest.approx(1008.0)                    # recuperación obligatoria desde 0,28 m³/s
    assert eq.rite_recovery_min(1500, 2000) == (40, 100)                  # ≤ 2000 h, 0,56 m³/s
    assert eq.rite_recovery_min(5000, 3.5 * 3600) == (55, 200)            # 4000-6000 h, 3-6 m³/s
    assert eq.rite_recovery_min(8760, 20 * 3600) == (75, 260)
    # ErP 2018: E = (0,772 - 0,73)·3000 = 126; límite = 1100 + 126 - 300·0,986/2 = 1078,1
    assert eq.erp_sfp_limit(0.772, 0.986) == pytest.approx(1078.1, abs=0.1)
    assert eq.erp_sfp_limit(0.70, 2.5) == 800
    nets = {"impulsion": _simple_net(2000, "impulsion"), "admision": _simple_net(2000, "admision", 2000),
            "retorno": _simple_net(2000, "retorno"), "expulsion": _simple_net(2000, "expulsion", 2000)}
    r = eq.check("Luymar UR-EC", "UR-2200-EC", "F6+F8", "F6", nets)
    assert any("IT 1.2.4.5.2.2" in n for n in r.notes) and not any("HorasFuncionamiento" in n for n in r.notes)
    r = eq.check("Luymar UR-EC", "UR-2200-EC", "F6+F8", "F6", nets, 3000)
    assert any("eficiencia ≥ 44 %" in n and "73,5 % → CUMPLE" in n for n in r.notes)
    cat = eq.families()
    assert cat["S&P CAD-COMPACT"]["models"]["CAD-COMPACT 4500"]["size_mm"] == [2207, 1993, 598]
    assert cat["ARFIT ECOEVO 3"]["models"]["ECOEVO 3 40"]["connection"] == "Ø450"


def test_bocas_recuperador():
    from redaire.core import recovery_geom as rg
    assert rg.parse_connection("Ø315") == ("circular", 315.0)
    assert rg.parse_connection("570x375") == ("rectangular", 570.0, 375.0)
    p = rg.ports([2200, 1300, 600], "Ø450", (0, 0, 3000))
    assert p["admision"].tip == (-1250.0, 325.0, 3000.0) and p["impulsion"].tip == (1250.0, 325.0, 3000.0)
    assert p["retorno"].tip[1] < 0 and p["expulsion"].direction == (-1.0, 0.0, 0.0) and p["impulsion"].d == 450
    r = rg.ports([1000, 1000, 300], "Ø200", angle_deg=90)          # girado 90º: la impulsión mira a +Y
    assert abs(r["impulsion"].direction[1] - 1) < 1e-9 and abs(r["impulsion"].tip[0] + 250) < 1e-6
    big = rg.ports([1000, 600, 300], "Ø400")                       # boca más grande que media caja: se limita
    assert big["impulsion"].d == 280


def test_embocadura_de_rejilla():
    from redaire.core import Network, Settings, solve
    from redaire.core import embocadura as emb
    from redaire.core.geom3d import plan
    from redaire.core.section import Section
    assert emb.oriented(150, 300, 300, 150) == (150, 300, True)          # solo cabe girada
    assert emb.needed(Section("rectangular", 300, 100), 300, 100) is None  # cuello a medida: sin embocadura
    assert emb.length_mm(Section("rectangular", 500, 300), 300, 100) == pytest.approx(100 / math.tan(math.radians(15)))
    st = Settings(shape="rectangular", fixed_height=300, vmax_main=4.0, system="impulsion")
    net = Network.from_lines([((0, 0, 0), (3000, 0, 0))], st)
    net.add_terminal((3000, 0, 0), 600, kind="rejilla", model="KOOLAIR 20-DH", size="400x150")
    net.set_source((0, 0, 0))
    res = solve(net, load_config())
    tr = next(iter(res.terminals.values()))
    face = res.segments["T1"].section.label()
    assert tr.emb_face == face and tr.emb_size == "400x150" and tr.emb_len >= emb.MIN_MM
    assert tr.emb_dp is not None and tr.emb_dp >= 0 and "embocadura" in tr.emb_src
    assert tr.dp_total == pytest.approx(res.segments["T1"].dp_cum + tr.dp_terminal + tr.emb_dp)
    assert any("embocadura de rejilla" in p.ref or "embocadura" in p.note for p in res.une.pieces)
    pl = plan(net, res, load_config())
    e = [f for f in pl.fittings if f.kind == "embocadura"]
    assert len(e) == 1 and e[0].section_out.label() == "400x150"
    assert math.dist(e[0].end, (3000, 0, 0)) < 1e-6 and pl.segments["T1"].trim_end == pytest.approx(tr.emb_len)


def test_detalle_dxf_recorte_rayado_y_escritura(tmp_path):
    from redaire.core import detail_dxf as dd
    assert dd.clip((-10, 5), (20, 5), (0, 0, 10, 10)) == ((0.0, 5.0), (10.0, 5.0))
    assert dd.clip((-10, 50), (20, 50), (0, 0, 10, 10)) is None
    outer = [(0, 0), (460, 0), (460, 360), (0, 360)]           # 400x300 con 30 mm de aislamiento
    inner = [(30, 30), (430, 30), (430, 330), (30, 330)]
    lines = dd.hatch([outer, inner], 40.0)
    assert lines
    for a, b in lines:                                        # ningún trazo cruza el hueco del conducto
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        assert not (30 + 1 < mx < 430 - 1 and 30 + 1 < my < 330 - 1)
    cut = dd.Cut("A", (0, -500), (0, 500), 1, {"RA_DET_SECCION": [inner]}, [outer, inner], ["Red 1 T2: 400x300"])
    det = dd.Detail("Prueba", (-1000, -1000, 1000, 1000), [("RA_DET_CONDUCTOS", [(-2000, 0), (2000, 0)])],
                    [dd.Mark(1, (0, 0), "Conducto 400x300, aislado 30 mm")], [cut], 20.0)
    p = dd.write(str(tmp_path / "d.dxf"), det)
    txt = open(p, encoding="cp1252").read()
    for layer in ("RA_DET_AISLAMIENTO", "RA_DET_RAYADO", "RA_DET_CORTE", "DASHED", "CENTER"):
        assert layer in txt
    assert "Corte A-A" in txt and "Conducto 400x300" in txt and txt.rstrip().endswith("EOF")
    assert txt.count("RA_DET_RAYADO") > 5                     # rayado del aislamiento en la sección


def test_flexible_a_difusores():
    from redaire.core import Network, Settings, solve
    from redaire.core import flexible as flx
    from redaire.core.bc3 import write_bc3
    # PDCF de la figura 2-3 (ASHRAE Duct Systems Design Guide 2019 pág. 34): 30 % → 4 in 11,5; 10 in 5,9; 20 in 2,4
    assert flx.pdcf(4 * 25.4, 30) == pytest.approx(11.5, abs=0.1)
    assert flx.pdcf(10 * 25.4, 30) == pytest.approx(5.94, abs=0.1)
    assert flx.pdcf(20 * 25.4, 30) == pytest.approx(2.40, abs=0.1) and flx.pdcf(200, 0) == 1.0

    def net(flex):
        st = Settings(shape="rectangular", fixed_height=300, vmax_main=5.0, vmax_branch=3.0, target_friction=0.8,
                      system="impulsion", flex_terminals=flex, flex_compression=4.0)
        lines = [((0, 0, 3000), (6000, 0, 3000)),
                 ((3000, 0, 3000), (3000, 1000, 3000)),            # 1,0 m hasta el difusor
                 ((6000, 0, 3000), (6000, 0, 2700)), ((6000, 0, 2700), (6000, 2000, 2700))]   # 2,0 m + bajada
        n = Network.from_lines(lines, st)
        n.add_terminal((3000, 1000, 3000), 300, kind="difusor", model="KOOLAIR DF-RA")
        n.add_terminal((6000, 2000, 2700), 300, kind="difusor", model="KOOLAIR DF-RA")
        n.set_source((0, 0, 3000))
        return n
    rigid, fl = solve(net(False), load_config()), solve(net(True), load_config())
    flex_segs = [s for s in fl.segments.values() if s.material == "flexible"]
    assert flex_segs and all(s.section.shape == "circular" and s.flex_pdcf > 1 for s in flex_segs)
    s = flex_segs[0]
    assert s.flex_pdcf == pytest.approx(flx.pdcf(s.section.a, 4.0)) and "fig. 2-3" in s.flex_src
    assert {x["terminal"] for x in fl.flex} and sorted(round(x["m"], 1) for x in fl.flex) == [1.0, 2.0]
    assert any("1,5" in w and flx.RITE in w for w in fl.warnings)            # 2,0 m > 1,5 m (el difusor necesita su tramo)
    assert not any("1,5" in w and flx.RITE in w for w in rigid.warnings)
    curva = [f for f in fl.fittings.values() if f.kind == "codo" and "flexible" in f.source]
    assert curva and curva[0].k == 3.3
    # el flexible no se mide como tubo helicoidal
    assert not any(p.kind == "tubo" and p.ref in {x.id for x in flex_segs} for p in fl.une.pieces)
    import tempfile
    path = os.path.join(tempfile.mkdtemp(), "flex.bc3")
    write_bc3(fl, path, settings=fl.settings)
    txt = open(path, encoding="cp1252", errors="replace").read()
    assert "Conducto flexible" in txt and "Manguito para flexible" in txt


def test_registros_une_en_12097():
    from redaire.core import Network, Settings, solve
    from redaire.core import registros as rg
    from redaire.core.section import Section
    # tablas 1 y 2 (UNE-EN 12097:2007 págs. 8 y 9)
    assert rg.size_for(Section("circular", 160))[:2] == (180, 80)
    assert rg.size_for(Section("circular", 315))[:2] == (200, 100)
    assert rg.size_for(Section("circular", 400))[:2] == (300, 200)
    assert rg.size_for(Section("circular", 630))[:2] == (400, 300)
    assert rg.size_for(Section("circular", 80))[0] is None
    assert rg.size_for(Section("rectangular", 400, 200))[:3] == (400, 200, "inferior")
    assert rg.size_for(Section("rectangular", 150, 300))[:3] == (300, 100, "inferior")
    assert rg.size_for(Section("rectangular", 600, 300))[:3] == (500, 400, "inferior")
    assert rg.size_for(Section("rectangular", 120, 300))[:3] == (400, 200, "lateral")   # B no cabe abajo
    st = Settings(shape="rectangular", fixed_height=300, vmax_main=5.0, vmax_branch=3.0, target_friction=0.8,
                  system="impulsion")
    lines = [((0, 0, 3000), (10000, 0, 3000)), ((10000, 0, 3000), (20000, 0, 3000)),
             ((20000, 0, 3000), (20000, 3000, 3000))]
    n = Network.from_lines(lines, st)
    n.add_terminal((20000, 3000, 3000), 800, kind="rejilla")
    n.add_extra_loss((10000, 0, 3000), 15.0, kind="compuerta cortafuegos")
    n.set_source((0, 0, 3000))
    res = solve(n, load_config())
    regs = res.registros
    reasons = " | ".join(r.reason for r in regs)
    assert "salida del equipo" in reasons and "aguas arriba de compuerta cortafuegos" in reasons
    assert "aguas abajo de compuerta cortafuegos" in reasons and "salida del equipo" in reasons
    assert "7,5 m" not in reasons      # 10 m entre equipo y compuerta: llega desde los dos registros
    # tramo recto de 20 m hasta una rejilla: la rejilla cuenta como abertura (4.2.1), sobra uno de los dos
    st2 = Settings(shape="rectangular", fixed_height=300, vmax_main=5.0, vmax_branch=3.0, target_friction=0.8,
                   system="impulsion")
    n2 = Network.from_lines([((0, 0, 3000), (20000, 0, 3000))], st2)
    n2.add_terminal((20000, 0, 3000), 800, kind="rejilla")
    n2.set_source((0, 0, 3000))
    r_on = solve(n2, load_config()).registros
    old_flag = rg.TERMINAL_ACCESS
    rg.TERMINAL_ACCESS = False
    try:
        r_off = solve(n2, load_config()).registros
    finally:
        rg.TERMINAL_ACCESS = old_flag
    assert len(r_off) == 3 and len(r_on) == 2          # salida del equipo + uno a mitad; sin el de los 15 m
    mid = [r for r in r_on if "4.4" in r.reason][0]
    assert abs(mid.pos_m - 7.8) < 0.01                 # el de los 15,3 m sobra: la rejilla queda a 4,7 m
    assert all(r.a for r in regs)
    st.access_panels = False
    assert solve(n, load_config()).registros == []


def test_une_en16798_3_estanquidad_y_equilibrado():
    from redaire.core import une_en16798 as u
    # tabla 23 (pág. 55): ATC 4 a 200 Pa, 10 m² → 0,009·200^0,65·1e-3·10·3600
    assert u.leakage_m3h(10, 200, "ATC 4") == pytest.approx(0.009 * 200 ** 0.65 * 1e-3 * 10 * 3600)
    assert u.leakage_m3h(10, 200, "ATC 7") is None and u.ATC_MIN == "ATC 4" and u.ATC_REC == "ATC 3"
    # tabla 15 (pág. 42): límites cerrados por abajo
    assert u.balance_category(1000, 1150)[0] == "AB 1" and u.balance_category(1000, 1050)[0] == "AB 2"
    assert u.balance_category(1000, 950)[0] == "AB 3" and u.balance_category(1000, 849)[0] == "AB 5"


def test_codo_de_tacon_si_no_cabe():
    from redaire.core import Network, Settings, solve
    from redaire.core.geom3d import plan
    from redaire.core import smacna_fittings as sf
    st = Settings(shape="rectangular", fixed_height=300, vmax_main=5.0, vmax_branch=4.0, target_friction=0.8,
                  system="impulsion")
    # dos codos de 90° separados 700 mm en un conducto de unos 500 mm de ancho: el de radio no cabe
    n = Network.from_lines([((0, 0, 3000), (3000, 0, 3000)), ((3000, 0, 3000), (3000, 700, 3000)),
                            ((3000, 700, 3000), (6000, 700, 3000))], st)
    n.add_terminal((6000, 700, 3000), 2400, kind="rejilla")
    n.set_source((0, 0, 3000))
    res = solve(n, load_config())
    tac = [f for f in res.fittings.values() if f.kind == "codo" and f.subtype == "tacón"]
    assert tac and all("14-10D" in f.source and f.k is not None for f in tac)
    f = tac[0]
    # 14-10D, 90°: C(H/W) de la tabla por la corrección de Reynolds de la nota 2
    hw = f.bend_h / f.bend_w
    c, _ = sf.interp1(sf.RECT_HW, sf.MITER_C[-1], hw)
    assert f.k == pytest.approx(c * sf.interp1(sf.MITER_RE_X, sf.MITER_RE_K,
                                               66.4 * 2 * f.bend_h * f.bend_w / (f.bend_h + f.bend_w) * f.v_in * 1e-4)[0])
    pl = plan(n, res, load_config())
    assert {g.node for g in pl.fittings if g.subtype == "tacón"} == {x.node for x in tac}
    assert any("tacón" in w for w in res.warnings)
    # en chapa se dibuja y se mide como el codo recto de la UNE 100716 (3.4, fig. 3): S = 2(A+B)·(C+D+UT)
    assert not any(g.climaver for g in pl.fittings if g.subtype == "tacón")
    rectos = [p for p in res.une.pieces if p.kind == "codo recto"]
    assert len(rectos) == len(tac) and all("3.4" in p.note for p in rectos)
    w = tac[0].bend_w / 1000
    assert rectos[0].length == pytest.approx(2 * w, rel=1e-6)        # C = D = lado, a 90°
    # con sitio, codos de radio
    n2 = Network.from_lines([((0, 0, 3000), (3000, 0, 3000)), ((3000, 0, 3000), (3000, 4000, 3000)),
                             ((3000, 4000, 3000), (6000, 4000, 3000))], st)
    n2.add_terminal((6000, 4000, 3000), 2400, kind="rejilla")
    n2.set_source((0, 0, 3000))
    assert not [f for f in solve(n2, load_config()).fittings.values() if f.subtype == "tacón"]


def test_zonas_de_mantenimiento():
    from redaire.core import service as sv
    # Daikin FWD (4TW60229-3): 500/720 mm lado agua y 200 mm el opuesto
    z = sv.equipment_zones("FC-01", "daikin_fwd", (0.0, 0.0), (1.0, 0.0), 559.0, 754.0, [], "+Y", valves=False)
    assert [round(x.depth) for x in z] == [500, 200] and not any(x.pending for x in z)
    ys = sorted(p[1] for p in z[0].poly)
    assert ys[0] == pytest.approx(377.0) and ys[-1] == pytest.approx(877.0)        # pegada al lado izquierdo
    assert sv.equipment_zones("FC", "daikin_fwd", (0, 0), (1, 0), 559, 754, [], "-Y", valves=True)[0].depth == 720
    # ARFIT ECOEVO 3: 750 mm (p. 135); Luymar por modelo (manual ap. 10); S&P 500 (manual p. 12)
    assert sv.equipment_zones("R", "arfit_ecoevo3", (0, 0), (1, 0), 2000, 1000, ["-Y"])[0].depth == 750
    lz = sv.equipment_zones("R", "luymar_ur_ec", (0, 0), (1, 0), 1500, 1400, ["+Y", "-Y"], model="UR-2200-EC")
    assert len(lz) == 2 and all(x.depth == 800 and not x.pending for x in lz)
    assert sv.equipment_zones("R", "sp_cad_compact", (0, 0), (1, 0), 1845, 1495, ["-Y"])[0].depth == 500
    unk = sv.equipment_zones("R", "luymar_ur_ec", (0, 0), (1, 0), 1500, 1400, ["-Y"], model="UR-9999")
    assert unk[0].pending and unk[0].depth == sv.CRITERIO_MM          # modelo fuera de la tabla
    # compuerta cortafuegos: la compuerta y sus registros de 4.3, a lo ancho del conducto, centrada
    d = sv.damper_zone("CF-1", (1000.0, 0.0), (0.0, 1.0), 200.0, 400.0, 400.0)
    xs, ys = [p[0] for p in d.poly], [p[1] for p in d.poly]
    assert min(xs) == pytest.approx(800.0) and max(xs) == pytest.approx(1200.0)
    assert min(ys) == pytest.approx(-500.0) and max(ys) == pytest.approx(500.0) and not d.pending
    # interferencias y rayado
    z0 = sv.number(z)[0]
    assert z0.ref == "ZM-01"
    assert sv.clashes(z0, [("T9", (-1000.0, 600.0), (1000.0, 600.0))]) == ["T9"]
    assert sv.clashes(z0, [("T1", (-1000.0, 0.0), (1000.0, 0.0))]) == []
    h = sv.hatch(z0.poly, 100.0)
    assert h and all(sv.inside(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), z0.poly) for a, b in h)
    rows = sv.legend_rows([z0, unk[0]])
    assert "PENDIENTE" in rows[1][-1] and "(criterio)" in rows[1][3] and "4TW60229-3" in rows[0][-1]


def test_cotas_fijadas_en_la_linea():
    """Como EasyDuct: al dibujar se fija el alto (falso techo), el ancho, ambos o el Ø; lo demás lo calcula."""
    from redaire.core import load_config
    from redaire.core.model import Network, Settings
    from redaire.core.solver import solve
    lines = [((0, 0, 0), (5000, 0, 0)), ((5000, 0, 0), (9000, 0, 0))]
    def run(rule):
        net = Network.from_lines(lines, Settings(shape="rectangular"))
        net.set_source((0, 0, 0))
        net.add_terminal((9000, 0, 0), 2000)
        if rule:
            assert net.apply_line_sizes([((0, 0, 0), (5000, 0, 0), rule)]) == 1
        res = solve(net, load_config())
        segs = sorted(res.segments.values(), key=lambda s: s.id)
        return [s.section for s in segs], [s.locked for s in segs]
    (s1, s2), lk = run({"forma": "", "alto": 200})
    assert s1.b == 200 and lk[0] and not lk[1]                    # solo alto: ancho calculado
    (s1, _), _ = run({"forma": "rectangular", "ancho": 600})
    assert s1.a == 600 and s1.b > 0
    (s1, _), _ = run({"forma": "rectangular", "ancho": 500, "alto": 250})
    assert (s1.a, s1.b) == (500, 250)
    (s1, s2), _ = run({"forma": "circular", "diametro": 355})
    assert s1.shape == "circular" and s1.a == 355 and s2.shape == "rectangular"


def test_franja_de_planta_para_el_corte():
    from redaire.core.organizer import floor_slab
    cs = [("Sótano", -3000.0), ("Baja", 0.0), ("Primera", 3500.0)]
    assert floor_slab(cs, "Baja") == (-50.0, 3499.0)
    assert floor_slab(cs, "Primera") == (3450.0, 6999.0)
    assert floor_slab(cs, "Nada") is None


def test_rectangular_con_refuerzo_smacna_1995():
    """Cuando la tabla sin refuerzo (2-47M) no da espesor, el de las tablas de refuerzo (SMACNA 1995, 1-3M a 1-9M)
    con uniones cada pieza recta; fuera de tabla, VERIFICAR."""
    from redaire.core.smacna_reinf import T, reinforced
    assert set(T) == {125, 250, 500, 750, 1000, 1500, 2500}
    assert all(len(r[2]) == 8 for rows in T.values() for r in rows)
    t, code, src = reinforced(1000, -500, 1.25)                     # tabla 1-5M, 901-1000, columna 1,5 m
    assert (t, code) == (1.00, "G") and "1-5M" in src and "1,5 m" in src
    assert reinforced(1200, 500, 1.36)[:2] == (1.00, "H")
    t, code, src = reinforced(2000, 500, 1.25)                      # 1,5 m sin diseñar: 1,2 m con intermedio
    assert (t, code) == (1.31, "J") and "intermedios" in src
    assert reinforced(3500, 500, 1.25)[0] is None


def test_fixed_grille_taller_than_duct_warns():
    """Rejilla lateral con medida fija más alta que el conducto (alto − 50 mm, criterio RedAire): aviso."""
    from redaire.core.solver import GRILLE_SIDE_MARGIN_MM
    net = _rect_side_grilles()
    net.settings.fixed_height = 150
    for t in net.terminals.values():
        t.size = "1000x300"
    res = solve(net)
    lat = [t for t in res.terminals.values() if "más alta que el conducto" in t.fit_note]
    assert lat and all(t.fit_note.startswith("AVISO") for t in lat)
    assert any(f"− {GRILLE_SIDE_MARGIN_MM:.0f} = 100 mm" in w for w in res.warnings)
    # una que cabe no avisa
    net.settings.fixed_height = 400
    for t in net.terminals.values():
        t.size = "600x200"
    assert not any("más alta" in w for w in solve(net).warnings)


def test_inline_grille_frame_stays_on_straight_face():
    """Rejilla en línea a 0,3 m del final del conducto: con marco (ficha KOOLAIR: L + 28) no puede salirse
    del tramo recto. Sin medida fija se elige una que cabe; con medida fija, aviso."""
    from redaire.core import terminals as tcat
    from redaire.core.solver import _inline_room
    net = Network.from_lines([((0, 0, 0), (5700, 0, 0)), ((5700, 0, 0), (6000, 0, 0))],
                             Settings(shape="rectangular", fixed_height=400, system="extraccion"))
    net.add_terminal((5700, 0, 0), 400, name="R", model="KOOLAIR 22-5")
    net.add_terminal((6000, 0, 0), 900, name="F", model="KOOLAIR 22-5")
    net.set_source((0, 0, 0))
    res = solve(net)
    r = next(t for t in res.terminals.values() if t.name == "R")
    assert "en línea" in r.fit_note
    L, _H = tcat.exterior("KOOLAIR 22-5", r.size)
    assert L <= 600.0 + 1e-6 and "L ≤ 600 mm" in r.fit_note   # cara recta: 2 × 300 hasta la tapa del final
    node = next(t.node for t in net.terminals.values() if t.name == "R")
    assert abs(_inline_room(net, res, node) - 600.0) < 1e-6
    for t in net.terminals.values():
        t.size = "1000x200"
    res = solve(net)
    assert any("se sale del tramo recto" in w and "1028 > 600" in w for w in res.warnings)


def test_lowest_grille_in_row_with_frame():
    """«Medida más baja» (Juancar): de la misma fila de la ficha (mismo caudal y Ak), la más baja; con alto
    máximo, contando el marco (KOOLAIR 22-5: H + 28)."""
    from redaire.core import terminals as tcat
    assert tcat.lowest("KOOLAIR 22-5", "600x600") == "1200x300"
    assert tcat.lowest("KOOLAIR 22-5", "600x600", max_h=350) == "1200x300"      # 328 ≤ 350
    assert tcat.lowest("KOOLAIR 22-5", "600x600", max_h=300) is None             # 328 > 300: otra fila
    assert tcat.lowest("KOOLAIR 20-45-H", "1000x200") == "1000x200"             # garaje de referencia: igual
    assert tcat.exterior("KOOLAIR 22-5", "1200x300") == (1228.0, 328.0)


def test_tramo_sube_de_alto_para_que_quepa_la_rejilla():
    """Juancar (2026-12-20, «Subir el alto del tramo»): rejilla en línea de medida fija más alta que el conducto
    (con marco + 50 mm): el tramo donde va y el que sigue suben de alto en vez de quedar solo el aviso."""
    from redaire.core.solver import GRILLE_SIDE_MARGIN_MM
    from redaire.core import terminals as tcat
    st = Settings(shape="rectangular", system="extraccion", vmax_main=5.0, vmax_branch=4.0)
    xs = (4000, 8000, 12000)
    net = Network.from_lines([((0, 0, 2500), (12800, 0, 2500))], st, split_points=[(x, 0, 2500) for x in xs])
    for i, x in enumerate(xs):
        net.add_terminal((x, 0, 2500), 410, name=f"R-{i + 1:02d}", model="KOOLAIR 20-45-H", size="950x100")
    net.set_source((0, 0, 2500))
    res = solve(net)
    H = tcat.exterior("KOOLAIR 20-45-H", "950x100")[1]
    assert all(s.section.b >= H + GRILLE_SIDE_MARGIN_MM for s in res.segments.values())
    assert not [w for w in res.warnings if "más alta que el conducto" in w]
    assert any("Alto del conducto subido" in w for w in res.warnings)
    assert net.segments["T3"].fixed_h is None            # la red del técnico no se toca (se calcula una copia)
    # con alto fijo de la red (falso techo) manda el técnico: queda el aviso
    net.settings.fixed_height = 150
    res = solve(net)
    assert any("más alta que el conducto" in w for w in res.warnings)


def test_tramo_subido_puede_abrirse_en_pantalon():
    """El alto subido por la rejilla no es del técnico: bajo la altura libre el tramo aún puede ir en pantalón."""
    st = Settings(shape="rectangular", system="extraccion", vmax_main=5.0, vmax_branch=4.0)
    net = Network.from_lines([((0, 0, 2350), (8800, 0, 2350))], st, split_points=[(4000, 0, 2350), (8000, 0, 2350)])
    for i, x in enumerate((4000, 8000)):
        net.add_terminal((x, 0, 2350), 3600, name=f"R-{i + 1:02d}", model="KOOLAIR 20-45-H", size="800x200")
    net.set_source((0, 0, 2350))
    net.floors_clear = [(0.0, 2200.0)]                    # alto ≤ 300 mm por la altura libre
    res = solve(net)
    assert res.segments["T1"].section.n == 2 and res.segments["T1"].section.b == 300
    assert not [w for w in res.warnings if "ninguna medida cumple" in w]
