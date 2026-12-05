# SPDX-License-Identifier: GPL-3.0-or-later
"""Vigas y pilares dibujados: huellas y aviso al trazar."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import structure as s  # noqa: E402


def test_huellas_y_cruces():
    viga = s.Element("viga", "V-1", s.beam_footprint((5000, -5000), (5000, 5000), 400), 2400, 3000)
    pilar = s.Element("pilar", "P-1", s.column_footprint((10000, 0), 400), 0, 3000)
    assert len(pilar.poly) == 4 and len(s.column_footprint((0, 0), 500, circular=True)) == 16
    # eje a 2000: bajo la viga cabe un conducto de 2·(2400-50-2000) = 700 mm de alto
    c = s.crossings((0, 0), (8000, 0), 2000, [viga, pilar])
    assert c == [(viga, 700.0)]
    assert "cabe con alto ≤ 700" in s.route_hint((0, 0), (8000, 0), 2000, [viga, pilar])
    assert "Choca con la viga" in s.route_hint((0, 0), (8000, 0), 2500, [viga])
    assert "pilar P-1" in s.route_hint((0, 0), (12000, 0), 2000, [pilar])
    assert s.route_hint((0, 1000), (4000, 1000), 2000, [viga, pilar]) == ""
    assert "INICIO" in s.tool_hint("viga", 0) and "FINAL" in s.tool_hint("viga", 1)


def test_rectangulo_orientado_de_viga_en_diagonal():
    import math
    pts = s.beam_footprint((0, 0), (6000, 6000), 300)
    r = s.oriented_rect(pts + [(3000, 3000)])
    area = abs(sum(r[i][0] * r[(i + 1) % 4][1] - r[(i + 1) % 4][0] * r[i][1] for i in range(4))) / 2
    assert abs(area - math.hypot(6000, 6000) * 300) < 1.0


def test_dimensiona_bajo_la_viga():
    from redaire.core import Network, solve
    from redaire.core.model import Settings
    st_ = Settings(shape="rectangular", circuit_name="EXT")
    net = Network.from_lines([((0, 0, 2600), (6000, 0, 2600)), ((6000, 0, 2600), (12000, 0, 2600))], st_)
    net.set_source((0, 0, 2600))
    net.add_terminal((12000, 0, 2600), 3000, 20)
    free = solve(net)
    h_free = max(x.section.b for x in free.segments.values())
    room = 2 * (2900 - 50 - 2600)                         # 500 mm
    assert h_free > 200
    net.structure = [s.Element("viga", "V-1", s.beam_footprint((9000, -3000), (9000, 3000), 400), 2900, 3500)]
    res = solve(net)
    under = [x for x in res.segments.values() if "V-1" in (x.size_src or "")]
    assert under and all(x.section.b <= room for x in under)
    net.structure = [s.Element("viga", "V-2", s.beam_footprint((9000, -3000), (9000, 3000), 400), 2620, 3500)]
    res = solve(net)
    assert any("choca con la viga V-2" in w for w in res.warnings)
    net.structure = [s.Element("pilar", "P-1", s.column_footprint((9000, 0), 400), 0, 3500)]
    assert any("pilar P-1" in w for w in solve(net).warnings)


def test_salto_bajo_viga():
    viga = s.Element("viga", "V-1", s.beam_footprint((5000, -3000), (5000, 3000), 400), 2900, 3500)
    pts = s.jump_points((0, 0, 2700), (10000, 0, 2700), [viga], 300)
    assert len(pts) == 4
    zl = 2900 - 50 - 150
    assert pts[0] == (4500, 0, 2700) and pts[1] == (4500, 0, zl) and pts[2] == (5500, 0, zl) and pts[3] == (5500, 0, 2700)
    assert s.jump_points((0, 0, 2400), (10000, 0, 2400), [viga], 300) == []     # ya cabe por debajo
    assert s.jump_points((0, 0, 2700), (5100, 0, 2700), [viga], 300) == []      # acaba en la viga: no hay sitio


def test_salto_respeta_altura_libre():
    # techo 3000, viga de 600 (cara inferior 2400), conducto de 300: bajaría a 2050 libres -> se aplana a 150
    viga = s.Element("viga", "V-1", s.beam_footprint((5000, -3000), (5000, 3000), 400), 2400, 3000)
    pts, h, note = s.jump_plan((0, 0, 2700), (10000, 0, 2700), [viga], 300, floor=(0.0, 2200.0))
    assert h == 150 and "aplana" in note and pts[1][2] - h / 2 == 2200
    pts, h, note = s.jump_plan((0, 0, 2700), (10000, 0, 2700), [viga], 300, floor=(0.0, 2300.0))
    assert pts == [] and "No cabe el salto" in note
    assert "1.80 m libres" in s.clearance_hint(2000, 400, (0.0, 2200.0))
    assert s.clearance_hint(2600, 400, (0.0, 2200.0)) == ""
    assert s.floor_for([(0, 2200), (3500, 2500)], 4000) == (3500, 2500)


def test_calculo_respeta_altura_libre():
    from redaire.core import Network, solve
    from redaire.core.model import Settings
    st_ = Settings(shape="rectangular", circuit_name="EXT")
    net = Network.from_lines([((0, 0, 2450), (12000, 0, 2450))], st_)
    net.set_source((0, 0, 2450))
    net.add_terminal((12000, 0, 2450), 3000, 20)
    net.floors_clear = [(0.0, 2200.0)]
    res = solve(net)
    seg = list(res.segments.values())[0]
    assert seg.section.b <= 500 and seg.clear_height >= 2200 and "altura libre" in seg.size_src
    net.floors_clear = [(0.0, 2500.0)]                        # eje por debajo de la altura exigida
    res = solve(net)
    assert any("libres; mínimo 2.50 m" in w for w in res.warnings)


def _red_bajo_altura_libre(q):
    from redaire.core import Network
    from redaire.core.model import Settings
    st_ = Settings(shape="rectangular", circuit_name="EXT")
    pts = [(0, 0, 2600), (3000, 0, 2600), (3000, 0, 2300), (9000, 0, 2300), (9000, 0, 2600), (12000, 0, 2600)]
    net = Network.from_lines(list(zip(pts, pts[1:])), st_)
    net.set_source(pts[0])
    net.add_terminal(pts[-1], q, 20)
    net.floors_clear = [(0.0, 2200.0)]                          # 2,30 m de eje: alto ≤ 200 mm
    return net


def test_pantalon_cuando_no_cabe_un_conducto():
    from redaire.core import solve
    from redaire.core.bc3 import to_bc3
    res = solve(_red_bajo_altura_libre(2000))                   # cabe uno: sin pantalón
    assert all(s.section.n == 1 for s in res.segments.values())
    res = solve(_red_bajo_altura_libre(4000))
    t3 = res.segments["T3"]
    assert t3.section.n == 2 and t3.section.label() == "2×(800x200)" and "PANTALÓN" in t3.size_src
    assert abs(t3.v - 4000 / 3600 / 0.32) < 1e-6                 # Q/2 por pierna de 800x200
    pants = [f for f in res.fittings.values() if f.kind == "pantalon"]
    assert sorted(f.subtype for f in pants) == ["bifurcación", "unión"]
    assert all(f.k is not None and f.dp > 0 for f in pants)
    assert t3.dp_fittings is not None and t3.dp_fittings >= sum(f.dp for f in pants) - 1e-9
    assert t3.sheet_m2 > 2 * 2 * (0.8 + 0.2) * t3.length - 1e-6  # chapa de los 2 conductos
    assert any(p.kind == "pantalon" for p in res.une.pieces)
    assert "pantalon" in to_bc3(res, settings=res.settings)
    assert any("pantalón 2×(800x200)" in w for w in res.warnings)


def test_pantalon_seccion_y_dibujo():
    from redaire.core.section import Section, parse_label, PANT_GAP
    s = Section("rectangular", 800, 200, 2)
    assert abs(s.area_m2 - 0.32) < 1e-9 and abs(s.perimeter_m - 4.0) < 1e-9
    assert parse_label(s.label()) == ("rectangular", 800.0, 200.0)
    assert s.envelope().a == 1600 + PANT_GAP and s.single() == Section("rectangular", 800, 200)
