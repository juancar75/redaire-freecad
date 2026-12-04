# SPDX-License-Identifier: GPL-3.0-or-later
"""Conexiones de agua, condensados y eléctrica de los equipos (core/equip_ports.py)."""
import math

import pytest

from redaire.core import equip_ports as ep
from redaire.core import equipment as eq
from redaire.core.route import Route
from redaire.core.sheet import port_prims


def _fwd(model):
    return eq.fancoil_catalogs()[model]


def test_fwd_four_pipes_faces_and_sizes():
    ps = ep.daikin_fwd("FC-1", _fwd("FWD04AF"), (0.0, 0.0, 2800.0), (1.0, 0.0), "+Y")
    codes = [p.code for p in ps]
    assert codes == ["AI", "AR", "CI", "CR", "C", "E"]
    w = _fwd("FWD04AF")["medidas_mm"]["ancho"]
    water = [p for p in ps if p.code != "E"]
    assert all(math.isclose(p.point[1], w / 2) and p.normal[1] > 0 for p in water)     # lateral hidráulico
    e = ps[-1]
    assert math.isclose(e.point[1], -w / 2) and e.normal[1] < 0                       # panel opuesto (p. 25)
    assert ps[0].size == '3/4" macho' and ps[4].size.startswith("Ø17")
    assert all(p.exact for p in ps[:5]) and not e.exact               # agua y desagüe acotados; cables no
    # 4TW60224-1A_A, vista inferior (lateral izquierdo): boca 4 baja a 363 de la admisión y 166 de arriba
    ai = ps[0]
    assert math.isclose(ai.point[0], -559 / 2 + 363) and math.isclose(ai.point[2], 2800 + 140 - 166)
    cr = ps[3]                                                         # 4DF alta: 409 / 49
    assert math.isclose(cr.point[0], -559 / 2 + 409) and math.isclose(cr.point[2], 2800 + 140 - 49)
    assert math.isclose(ps[4].point[2], 2800 - 140 + 28)               # desagüe a 28 mm de la base


def test_fwd_two_pipes_and_thread_12_18():
    ps = ep.daikin_fwd("FC-2", _fwd("FWD12AT"), (0.0, 0.0, 0.0), (0.0, 1.0), "-Y")
    assert [p.code for p in ps] == ["AI", "AR", "C", "E"]
    assert ps[0].size.startswith('1"')
    # hoja B, lateral derecho (vista superior girada): boca 4 baja a 506 de la admisión y 241 de arriba
    assert math.isclose(ps[0].point[1], -718 / 2 + 506) and math.isclose(ps[0].point[2], 176 - 241)
    # ux = +Y: la izquierda es -X; lado del agua -Y local = +X
    assert ps[0].point[0] > 0 and ps[-1].point[0] < 0


def test_recovery_electric_side():
    ps = ep.recovery("REC-1", "luymar_ur_ec", (1000.0, 0.0, 3000.0), (1.0, 0.0), 1000.0, 1000.0, 300.0, "-Y")
    e = [p for p in ps if p.kind == "electrica"][0]
    assert math.isclose(e.point[1], -500.0) and "Luymar" in e.source
    c = [p for p in ps if p.kind == "condensados"][0]
    assert c.size == "Ø12 mm" and math.isclose(c.point[2], 2850.0) and math.isclose(c.point[0], 500.0)  # p. 46


def test_recovery_cad_compact_and_arfit():
    ps = ep.recovery("R", "sp_cad_compact", (0.0, 0.0, 0.0), (1.0, 0.0), 1120.0, 698.0, 289.0, "+Y",
                     "CAD-COMPACT 500")
    cs = [p for p in ps if p.kind == "condensados"]
    assert len(cs) == 2 and all(p.exact and p.size == '1/2"' for p in cs)       # pp. 55-57, K = 256
    assert sorted(round(p.point[0]) for p in cs) == [-304, 304] and all(p.point[1] == 349.0 for p in cs)
    ar = ep.recovery("A", "arfit_ecoevo3", (0.0, 0.0, 0.0), (1.0, 0.0), 2200.0, 1300.0, 600.0, "-Y")
    e = [p for p in ar if p.kind == "electrica"][0]
    c = [p for p in ar if p.kind == "condensados"][0]
    assert e.point[1] == -650.0 and c.point[1] == 650.0 and c.size == "Ø22 mm"   # p. 135: lados opuestos


def test_ifc_item_roundtrip():
    p = ep.EqPort("X", "condensados", "Ø16", (1.0, 2.0, 3.0), (0, 1, 0), "s")
    name, d, pt, t, sy = ep.parse_ifc(p.ifc())
    assert (name, d, pt, t, sy) == ("condensados", "SOURCE", (1.0, 2.0, 3.0), "PIPE", "DRAINAGE")
    assert ep.parse_ifc("a,SINK,0,0,0")[3] is None
    with pytest.raises(ValueError):
        ep.parse_ifc("a,SINK,0,0")


def test_sheet_symbols_share_point():
    ps = ep.daikin_fwd("FC-1", _fwd("FWD04AF"), (0.0, 0.0, 2800.0), (1.0, 0.0), "+Y")
    prims = port_prims(ps, lambda p: (p[0] / 50.0, p[1] / 50.0), 2.5)
    texts = sorted(p.text for p in prims if p.kind == "text")
    assert texts == ["AI/AR/CI/CR/C", "E"]          # una guía por cara del equipo
    assert {p.layer for p in prims} == {"RA_PUERTOS_AGUA", "RA_PUERTOS_COND", "RA_PUERTOS_ELEC"}


def test_route_magnet_to_equipment_mouth():
    r = Route(2800.0, ports=[((0.0, 0.0, 3000.0), (1.0, 0.0, 0.0))])
    s = r.propose((20.0, 15.0, 0.0), 10.0)          # dentro del imán (3 × tolerancia)
    assert s.kind == "boca" and s.point == (0.0, 0.0, 3000.0)
    r.add(s)
    assert r.z == 3000.0
    s2 = r.propose((1500.0, 300.0, 0.0), 10.0)       # primer tramo: en el eje de la boca
    assert s2.kind == "eje de la boca" and s2.point == (1500.0, 0.0, 3000.0)


def test_fwd_cooling_tables():
    from redaire.core.equipment import cooling_text, fancoil_cooling
    c = fancoil_cooling("FWD04AF", 700.0, "27/19", "7/12")       # 4TW60222-1_C: 600 → 3150 W, 800 → 3900 W
    assert math.isclose(c["total_kw"], 3.525) and math.isclose(c["agua_l_h"], 607.0)
    assert "4TW60222-1_C" in c["fuente"] and not c["nota"]
    hi = fancoil_cooling("FWD18AT", 3500.0, "22/16", "9/14")      # fuera de tabla: extremo, sin extrapolar
    assert math.isclose(hi["total_kw"], 7.56) and "sin extrapolar" in hi["nota"]
    assert fancoil_cooling("XYZ", 500.0) is None and cooling_text(None) == ""
    assert "kW total" in cooling_text(c)


def test_fwd_heating_tables():
    from redaire.core.equipment import fancoil_heating, heating_text
    h = fancoil_heating("FWD06AT", 900.0, "22", "50/45")          # 4TW60222-1_B: 800 → 5320 W, 1000 → 6270 W
    assert math.isclose(h["kw"], 5.795) and math.isclose(h["agua_l_h"], 1010.0) and "Hoja 5/7" in h["fuente"]
    af = fancoil_heating("FWD06AF", 900.0, "tabla", "50/45")     # 4TW60222-1_C (hoja 6/7), aire 20 °C
    assert math.isclose(af["kw"], 3.465) and af["aire"] == "20" and "Hoja 6/7" in af["fuente"]
    assert fancoil_heating("FWD06AT", 900.0, "20", "50/45")["aire"] == "22"   # la tabla del AT es a 22 °C
    assert "kW" in heating_text(h) and heating_text(None) == ""


def test_fan_boxes_zones_ports():
    from redaire.core import fan_geom as fg
    from redaire.core import service as sv
    cv = fg.fan_box("S&P CVHT", "CVHT-9/9")
    assert (cv.L, cv.W, cv.H) == (783.0, 759.0, 592.0) and cv.service_sides == ("+Y",)
    assert math.isclose(cv.outlet[2], 592 / 2 - 96 - 264 / 2)                 # boca a F1 de arriba (p. 5)
    c = cv.center_from_connection((0.0, 0.0, 3000.0), (1.0, 0.0), True)
    assert math.isclose(c[0], -391.5) and math.isclose(c[2], 3000.0 - cv.outlet[2])
    zs = sv.fan_zones("V-01", cv, (c[0], c[1]), (1.0, 0.0))
    assert len(zs) == 1 and zs[0].pending                                    # S&P no da distancia
    ch = fg.fan_box("S&P CHGT", "CHGT/4-400-6 (300ºC/2h - 400ºC/2h)", {"diameter_mm": 400})
    assert (ch.L, ch.W, ch.service_depth) == (520.0, 509.0, 304.0)          # p. 329: E, □A, F
    zs = sv.fan_zones("V-02", ch, (0.0, 0.0), (1.0, 0.0))
    assert len(zs) == 2 and not any(z.pending for z in zs)
    e = ep.fan("V-02", ch, (0.0, 0.0, 0.0), (1.0, 0.0))[0]
    assert e.kind == "electrica" and math.isclose(e.point[1], 509 / 2)
    assert fg.fan_box("S&P CVHT", "CVHT-99/99") is None and fg.fan_box("otro", "x") is None


def test_td_silent_catalogs():
    from redaire.core import equipment as eq
    from redaire.core import fan_geom as fg
    from redaire.core import service as sv
    fams = eq.fan_families("ventilador")
    assert "S&P TD-SILENT" in fams and "S&P TD-SILENT ECOWATT" in fams
    cat = eq.families()["S&P TD-SILENT"]
    md = cat["models"]["TD-1000/200 SILENT 3V"]
    assert list(md["settings"]) == ["VL", "VM", "VR"]
    for s, q in md["q_free"].items():                     # descarga libre de la pág. 23
        assert abs(md["settings"][s][-1][0] - q) <= q * 0.03 + 5
    fs = eq.check_fan("S&P TD-SILENT", "auto", "auto", 600.0, 120.0)
    assert fs.status == "CUMPLE" and fs.model == "TD-800/200 SILENT 3V"
    box = fg.fan_box("S&P TD-SILENT", "TD-1000/200 SILENT 3V", md)
    assert (box.L, box.W, box.H) == (568.0, 327.0, 264.0)
    z = sv.fan_zones("V-03", box, (0.0, 0.0), (1.0, 0.0))[0]
    xs = sorted(p[0] for p in z.poly); ys = sorted(p[1] for p in z.poly)
    assert (xs[0], xs[-1], ys[0], ys[-1]) == (-284.0, 284.0, -163.5, 163.5) and not z.pending
    eco = eq.families()["S&P TD-SILENT ECOWATT"]["models"]["TD-500/150-160 SILENT ECOWATT"]
    assert list(eco["settings"]) == ["4 V", "6 V", "8 V", "10 V"] and "274" in eco["note"]


def test_fan_mouths_for_magnet():
    from redaire.core import fan_geom as fg
    box = fg.fan_box("S&P CVHT", "CVHT-9/9")
    c = box.center_from_connection((0.0, 0.0, 3000.0), (1.0, 0.0), True)     # impulsión: la red sale en +X
    (n1, out_p, d1), (n2, in_p, d2) = fg.mouths(box, c, (1.0, 0.0))
    assert n1 == "impulsión" and math.isclose(out_p[0], 0.0) and math.isclose(out_p[2], 3000.0) and d1[0] == 1.0
    assert n2 == "aspiración" and math.isclose(in_p[0], -783.0) and d2[0] == -1.0
    r = Route(2800.0, ports=[(p, d) for _, p, d in fg.mouths(box, c, (1.0, 0.0))][1:])
    s = r.propose((-790.0, 10.0, 0.0), 10.0)
    assert s.kind == "boca" and math.isclose(s.point[0], -783.0)
