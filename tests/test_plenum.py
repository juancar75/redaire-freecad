# SPDX-License-Identifier: GPL-3.0-or-later
"""Sala-plenum: el ventilador aspira de la sala (core/plenum.py)."""
import math
import pytest

from redaire.core import Network, solve
from redaire.core import plenum as pl
from redaire.core.model import Settings


def _net(plenum: bool):
    """Extracción: ventilador en (0,0,0) dentro de una sala de 3 m; muro en x = 3000; rejilla a 10 m.
    Dentro de la sala un codo (el eje sube 500 mm) para ver que no cuenta."""
    lines = [((0, 0, 0), (1500, 0, 0)), ((1500, 0, 0), (1500, 0, 500)), ((1500, 0, 500), (3000, 0, 500)),
             ((3000, 0, 500), (10000, 0, 500))]
    net = Network.from_lines(lines, Settings(system="extraccion"))
    net.set_source((0, 0, 0))
    net.add_terminal((10000, 0, 500), 7200, 20)
    if plenum:
        inside = {sid for sid, s in net.segments.items()
                  if max(net.nodes[s.n1].xyz[0], net.nodes[s.n2].xyz[0]) <= 3000}
        net.plenum = {"segs": inside, "label": "sala de ventiladores"}
    return net, solve(net)


def test_plenum_corta_la_red_en_el_muro():
    net0, r0 = _net(False)
    net1, r1 = _net(True)
    inside = net1.plenum["segs"]
    assert len(inside) == 3
    for sid in inside:                                   # dentro de la sala: sin rozamiento ni piezas
        s = r1.segments[sid]
        assert s.dp_friction == 0 and (s.dp_fittings or 0) == 0 and s.plenum == "sala de ventiladores"
    exits = [f for f in r1.fittings.values() if f.subtype == "descarga a sala-plenum"]
    assert len(exits) == 1                               # descarga en el muro, ζ = 1 de la Pv del conducto
    e = exits[0]
    out = r1.segments[e.seg_out]
    assert e.k == 1.0 and e.dp == pytest.approx(0.5 * 1.2 * out.v ** 2, rel=0.02)
    # ejemplo: la red con plenum = la de fuera + la descarga (sin el conducto y el codo de dentro)
    fuera = sum(s.dp_friction for sid, s in r0.segments.items() if sid not in inside)
    assert r1.fan_dp_required == pytest.approx(fuera + e.dp + 20, rel=0.05)
    assert r1.fan_dp_required < r0.fan_dp_required + e.dp
    # medición: lo de dentro no es conducto
    assert all(r1.segments[s].sheet_m2 == 0 for s in inside)
    assert not [p for p in r1.une.pieces if p.ref in inside]


def test_seccion_libre_y_holgura():
    poly = [(0, 0), (6000, 0), (6000, 4500), (0, 4500)]
    fan = pl.Box([(3900, 1850), (6100, 1850), (6100, 2650), (3900, 2650)], 1100, 1900)
    # corte por x = 5000 (perpendicular a +x): 4,5 × 3 m menos el ventilador 0,8 × 0,8
    s = pl.free_section(poly, 0, 3000, (5000, 2250), (1, 0), [fan])
    assert s == pytest.approx(4.5 * 3 - 0.8 * 0.8)
    m = pl.Mouth("VE", (3600, 2250, 1500), (-1, 0, 0), 710)
    assert pl.clearance(poly, 0, 3000, m) == pytest.approx(3600, abs=2)
    m2 = pl.Mouth("VE", (500, 2250, 1500), (-1, 0, 0), 710)
    assert pl.clearance(poly, 0, 3000, m2) == pytest.approx(500, abs=2)
    assert pl.curve_for(500 / 710) == "U" and pl.curve_for(1.2) == "" and pl.curve_for(0.2).startswith("S")


def test_comprobacion_ejemplo_de_la_imagen():
    """Sala 6 × 4,5 × 3 m, 20.000 m³/h, entrada 1000x700 arriba en x = 0, boca Ø710 a x = 3,6 m."""
    poly = [(0, 0), (6000, 0), (6000, 4500), (0, 4500)]
    fan = pl.Box([(3600, 1850), (6100, 1850), (6100, 2650), (3600, 2650)], 1100, 1900)
    e = pl.Entry("Entrada", (0, 3400, 2500), (1, 0, 0), 0.7, 20000, "1000x700")
    m = pl.Mouth("VE", (3600, 2250, 1500), (-1, 0, 0), 710)
    c = pl.check(poly, 0, 3000, e, m, [fan])
    assert c.v_mouth == pytest.approx(14.03, abs=0.05) and c.v_entry == pytest.approx(7.94, abs=0.05)
    assert c.v_room == pytest.approx(5.556 / 13.5, rel=0.01)       # 4,5 × 3 m sin obstáculo entre hueco y boca
    assert c.dp_exit == pytest.approx(0.5 * 1.2 * 7.94 ** 2, rel=0.01)
    assert c.clear_mm == pytest.approx(3600, abs=2) and c.curve == ""
    assert c.facing and c.status == "aviso"           # el hueco mira hacia la boca (22° < 45°): aviso, no rojo
    e3 = pl.Entry("Entrada", (500, 4500, 2500), (0, -1, 0), 0.7, 20000, "1000x700")   # en el muro de y = 4,5, a 54°
    assert not pl.check(poly, 0, 3000, e3, pl.Mouth("VE", (3600, 2250, 1500), (-1, 0, 0), 710), [fan]).facing
    assert not [r for r in c.rows if r.status not in ("ok", "dato", "aviso")]
    # boca a 0,5 m del muro y chorro de frente: avisos (nunca rojo)
    m2 = pl.Mouth("VE", (500, 3400, 2500), (1, 0, 0), 710)
    e2 = pl.Entry("Entrada", (3000, 3400, 2500), (-1, 0, 0), 0.2, 20000, "500x400")
    c2 = pl.check(poly, 0, 3000, e2, m2, [], entry_pct=100, room_pct=25)
    assert c2.facing and c2.status == "aviso"
    m3 = pl.Mouth("VE", (500, 2250, 1500), (-1, 0, 0), 710)           # boca a 0,5 m del muro
    c3 = pl.check(poly, 0, 3000, e, m3, [])
    assert c3.curve == "U" and any("curva U" in r.text and r.status == "aviso" for r in c3.rows)
    assert any("Conducto de entrada" in r.text and r.status == "aviso" for r in c2.rows)


def test_n_veces_y_chorro_enfrentado():
    """Criterio de diseño (Juancar, 2026-12-19): v entrada ≤ v boca / n, n = 1,5; el chorro que apunta a la boca
    decae como chorro libre (ASHRAE K = 6) y dice qué n haría falta."""
    poly = [(0, 0), (6000, 0), (6000, 4500), (0, 4500)]
    m = pl.Mouth("VE", (3600, 2250, 1500), (-1, 0, 0), 710)
    e = pl.Entry("Entrada", (0, 3400, 2500), (1, 0, 0), 0.7, 20000, "1000x700")    # 7,9 m/s frente a 14,0
    c = pl.check(poly, 0, 3000, e, m, [])
    assert c.n == pytest.approx(14.03 / 7.94, rel=0.01)
    assert not any(r.status == "aviso" and "Conducto de entrada" in r.text for r in c.rows)   # 1,8 ≥ 1,5
    assert any(r.status == "aviso" and "n ≥ 2" in r.text
               for r in pl.check(poly, 0, 3000, e, m, [], entry_n=2).rows)
    assert not any(r.status == "aviso" and "Conducto de entrada" in r.text
                   for r in pl.check(poly, 0, 3000, e, m, [], entry_n=1.5).rows)
    x = math.dist(e.center, m.center) / 1000.0
    assert c.facing and c.v_jet == pytest.approx(min(7.94, 6.0 * 7.94 * math.sqrt(0.7) / x), rel=0.01)
    assert c.n_jet == pytest.approx(36 * 20000 / 3600 / (0.0625 * x * x * c.v_mouth), rel=1e-6) and c.n_jet > 10
    assert pl.check(poly, 0, 3000, e, m, [], entry_pct=100).n == c.n                 # forma antigua: n = 1


def test_dos_bocas_en_paralelo():
    """Dos cajas iguales aspirando de la sala: cada boca lleva Q/2 (su velocidad, la mitad)."""
    poly = [(0, 0), (6000, 0), (6000, 4500), (0, 4500)]
    m = pl.Mouth("VE", (3600, 2250, 1500), (-1, 0, 0), 710)
    e = pl.Entry("Entrada", (0, 3400, 2500), (1, 0, 0), 0.7, 20000, "1000x700")
    uno, dos = pl.check(poly, 0, 3000, e, m, []), pl.check(poly, 0, 3000, e, m, [], mouths=2)
    assert dos.v_mouth == pytest.approx(uno.v_mouth / 2) and dos.n == pytest.approx(uno.n / 2)
    assert any("cada una de las 2 en paralelo" in r.text for r in dos.rows)


def test_extractores_gemelos_comparten_salida():
    """El 2.º ventilador en paralelo cuenta como extractor (UNE 100166 5.3-9) pero no repite la salida del aire."""
    from redaire.core import garage as gar
    fd = gar.FloorData("S-1", plazas=60, area_m2=1500.0)

    def checks(twin):
        fans = [gar.Fan("E-1 (1/2)", "Red 1", "extraccion", 11282.0),
                gar.Fan("E-1 (2/2)", "Red 1", "extraccion", 11282.0, twin=twin)]
        return [c for c in gar.check_floor(fd, [], fans, 1).checks if "E-1 (2/2)" in f"{c.item} {c.actual} {c.note}"]
    assert len(checks(True)) < len(checks(False))


def test_tramo_por_la_caja_del_ventilador():
    """La vertical sale de la descarga: el tramo que cruza la caja no roza ni lleva pieza; el codo que sube, sí."""
    from types import SimpleNamespace as NS
    segs = {"T9": NS(dp_friction=12.0, plenum=""), "T10": NS(dp_friction=30.0, plenum="")}
    fits = {"F1": NS(seg_out="T9", k=0.5, dp=4.0, detail="", source=""),
            "F2": NS(seg_out="T10", k=1.2, dp=9.0, detail="codo", source="UNE")}
    pl.apply_body({"segs": {"T9"}, "label": "caja del ventilador"}, segs, fits)
    assert segs["T9"].dp_friction == 0 and segs["T9"].plenum == "caja del ventilador"
    assert fits["F1"].dp == 0 and fits["F2"].dp == 9.0 and segs["T10"].dp_friction == 30.0
