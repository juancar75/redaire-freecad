# SPDX-License-Identifier: GPL-3.0-or-later
"""Bocas de extracción e impulsión Koolair KVE, GPD, GPDI y BEAK."""
import math
import os

from redaire.core import magnet as mg
from redaire.core import terminals as tc
from redaire.core import termgeo


def test_catalogs_and_selection():
    for m in ("KOOLAIR KVE", "KOOLAIR KVE (impulsión)", "KOOLAIR GPD", "KOOLAIR GPDI", "KOOLAIR BEAK"):
        assert tc.catalogs()[m]["type"] == "boca"
    assert tc.catalogs()["KOOLAIR KVE"]["system"] == "retorno"
    s = tc.select("KOOLAIR GPD", 135.0, "GPD-125")             # tabla p. 57: 135 m3/h, 25 dB(A), 38 Pa
    assert math.isclose(s.dp, 38.0) and math.isclose(s.lwa, 25.0)
    s = tc.select("KOOLAIR BEAK", 200.0, "BEAK-160")            # 200 m3/h, 30 dB(A), 22 Pa
    assert math.isclose(s.dp, 22.0) and math.isclose(s.lwa, 30.0)
    k = tc.catalogs()["KOOLAIR KVE"]["groups"][0]
    assert k["sizes"] == ["KVE-100"] and set(k["aperturas"]) == {"5 mm", "10 mm", "15 mm", "20 mm"}
    assert all(len(v) == 5 for v in k["aperturas"].values())    # LwA 20, 25, 30, 35, 40
    assert k["q"][0] == 70.0 and k["q"][-1] == 155.0           # 20 mm: de 70 a 155 m3/h (gráfico retorno)
    assert tc.parse_size("KVE-125") == (175.0, 175.0)


def test_magnet_only_below_or_end():
    du = mg.Duct((0.0, 0.0, 3000.0), (3000.0, 0.0, 3000.0), "circular", 160.0, 160.0,
                 end_a=mg.End("pieza"), end_b=mg.End("libre"))
    assert mg.catalog_size("KOOLAIR GPD", 120.0, 35.0, "abajo", du, False) is not None
    assert mg.catalog_size("KOOLAIR GPD", 120.0, 35.0, "frontal", du, False) is not None
    assert mg.catalog_size("KOOLAIR GPD", 120.0, 35.0, "lateral izquierda", du, False) is None


def test_boca_geometry():
    g = termgeo._boca("B1", (0.0, 0.0, 3000.0), (1.0, 0.0, 0.0), 175.0, "123", None)
    assert g.mount == "techo" and len(g.prims) == 3
    assert math.isclose(g.prims[0].params[0], 87.5) and math.isclose(g.prims[2].params[0], 61.5)


def test_bocas_always_on_flexible():
    """La boca va con flexible (tipo Biflex) aunque la red no tenga «Flexible a difusores»."""
    from redaire.core import flexible as flx
    from redaire.core.model import Network, Node, Segment, Terminal
    net = Network()
    for nid, xyz in (("N0", (0, 0, 3000)), ("N1", (3000, 0, 3000)), ("N2", (3000, 0, 2500))):
        net.nodes[nid] = Node(nid, *xyz)
    net.segments["T1"] = Segment("T1", "N0", "N1")
    net.segments["T2"] = Segment("T2", "N1", "N2")
    net.terminals["B1"] = Terminal("B1", "N2", 120.0, model="KOOLAIR GPD", kind="boca")
    oriented = {"T1": ("N0", "N1"), "T2": ("N1", "N2")}
    parent = {"N1": "T1", "N2": "T2"}
    nt = {"N0": 1, "N1": 1, "N2": 1}
    got = flx.branches(net, {"N2": "B1"}, parent, oriented, nt, kinds=("boca",))
    assert "B1" in got and "T2" in got["B1"]


def test_solver_boca_branch_is_flexible():
    from redaire.core.model import Network, Settings
    from redaire.core.solver import solve
    net = Network.from_lines([((0, 0, 3000), (4000, 0, 3000)), ((2000, 0, 3000), (2000, 0, 2500))],
                             Settings(system="retorno", shape="circular"))
    t = net.add_terminal((2000, 0, 2500), 120, name="B1")
    t.model, t.kind = "KOOLAIR GPD", "boca"
    net.add_terminal((4000, 0, 3000), 200, name="R1")
    net.set_source((0, 0, 3000))
    res = solve(net)
    flex = [s for s in res.segments.values() if s.material == "flexible"]
    assert len(flex) == 1 and abs(flex[0].length - 0.5) < 1e-6
    assert res.terminals[[k for k, v in net.terminals.items() if v.name == "B1"][0]].model == "KOOLAIR GPD"


def test_linear_diffuser_always_flexible_rotational_only_if_asked():
    from redaire.core.model import Network, Settings
    from redaire.core.solver import solve

    def net_with(kind, flex):
        net = Network.from_lines([((0, 0, 3000), (4000, 0, 3000)), ((2000, 0, 3000), (2000, 0, 2500))],
                                 Settings(shape="circular", flex_terminals=flex))
        t = net.add_terminal((2000, 0, 2500), 200, name="D1")
        t.kind = kind
        net.add_terminal((4000, 0, 3000), 200, name="R1").kind = "rejilla"
        net.set_source((0, 0, 3000))
        return sum(1 for s in solve(net).segments.values() if s.material == "flexible")
    assert net_with("difusor lineal", False) == 1
    assert net_with("difusor", False) == 0 and net_with("difusor", True) == 1
    assert net_with("rejilla", True) == 0


def test_df_lit_tables_and_plenum():
    cat = tc.catalogs()["KOOLAIR DF-LIT-E-4.0"]
    assert cat["type"] == "difusor lineal" and cat["system"] == "impulsion"
    s = tc.select("KOOLAIR DF-LIT-E-4.0", 100.0, "LIT-15-600")      # p. 9: 100 m3/h → 31 Pa, 36 dB(A), X 4,4
    assert [round(v, 3) for v in (s.dp, s.lwa, s.x)] == [31.0, 36.0, 4.4]
    s = tc.select("KOOLAIR DF-LIT-E-4.0 vertical", 140.0, "LIT-15-2000")   # p. 11: 7 Pa, 22 dB(A), Y 1,8
    assert [round(v, 3) for v in (s.dp, s.lwa, s.x)] == [7.0, 22.0, 1.8]
    g = [g for g in cat["groups"] if g["sizes"] == ["LIT-40-1500"]][0]
    assert g["plenum"] == {"B": 110, "C": 200, "F": 275, "bocas": 2}     # PFL-RL, p. 4
    assert tc.parse_size("LIT-20-1000") == (1000.0, 48.0)
    geo = termgeo._linear("D1", (0.0, 0.0, 3000.0), (1.0, 0.0, 0.0), 1500.0, 88.0, g["plenum"], None)
    assert geo.mount == "techo" and len(geo.prims) == 3                 # marco, plenum y boca bajo el flexible
    assert geo.prims[2].kind == "cyl" and geo.prims[2].origin == geo.prims[0].origin


def test_linear_branch_flexible_with_plenum_diameter():
    from redaire.core.model import Network, Settings
    from redaire.core.solver import solve
    net = Network.from_lines([((0, 0, 3000), (4000, 0, 3000)), ((2000, 0, 3000), (2000, 0, 2500))],
                             Settings(shape="circular"))
    t = net.add_terminal((2000, 0, 2500), 260, name="D1")
    t.model, t.kind, t.size = "KOOLAIR DF-LIT-E-4.0", "difusor lineal", "LIT-20-1000"
    net.add_terminal((4000, 0, 3000), 200, name="R1").kind = "rejilla"
    net.set_source((0, 0, 3000))
    res = solve(net)
    flex = [s for s in res.segments.values() if s.material == "flexible"]
    assert len(flex) == 1 and abs(flex[0].section.a - 160.0) < 1e-6      # Ø de la boca del plenum (p. 4)


def test_flexible_a_la_boca_del_difusor_cara_en_su_altura_y_curva_rite():
    """Flexible que baja a la boca de un difusor (Juancar: «flexible conectando con la boca de un difusor»):
    la cara queda a la altura pinchada (bajada = lo que se dibuja entre ambas) y una curva del flexible de radio
    menor que su Ø da aviso del RITE IT 1.3.4.2.10.3 (radio ≥ diámetro)."""
    from redaire.core import Network, Settings, connect, solve, termgeo
    from redaire.core import flexible as flx
    assert termgeo.face_drop("KOOLAIR BEAK") == termgeo.REPR_PLENUM + termgeo.REPR_PLACA
    assert termgeo.face_drop("KOOLAIR DF-LIT-E-4.0", "LIT-15-1500") == 200 + 80          # plenum F 200 + boca
    assert termgeo.face_drop("KOOLAIR 22-5") == 0.0 and termgeo.face_drop("manual") == 0.0

    def run(model, kind, q, z_duct):
        main = [((0, 0, z_duct), (8000, 0, z_duct))]
        br = connect.connect((4000, 1500, 2600), main, drop_above=termgeo.face_drop(model))
        st = Settings(shape="rectangular", fixed_height=300, vmax_main=5.0, vmax_branch=3.0, target_friction=0.8,
                      system="impulsion", flex_terminals=True)
        n = Network.from_lines(main + br.lines, st)
        n.add_terminal(br.end, q, kind=kind, model=model)
        n.add_terminal((8000, 0, z_duct), q, kind="difusor", model="KOOLAIR DF-RA")
        n.set_source((0, 0, z_duct))
        res = solve(n)
        tid = next(k for k, v in n.terminals.items() if v.model == model)
        geo = next(g for g in termgeo.plan_terminals(n, res) if g.tid == tid)
        face_z = min(p.origin[2] for p in geo.prims)
        return res, face_z, [w for w in res.warnings if "Curva del flexible" in w]

    for model, kind, q in (("KOOLAIR BEAK", "boca", 100), ("KOOLAIR DF-LIT-E-4.0", "difusor", 200)):
        res, face_z, curva = run(model, kind, q, 3400)          # hay sitio: curva de radio ≥ Ø, sin aviso
        assert abs(face_z - 2600) < 1, (model, face_z)
        assert any(s.material == "flexible" for s in res.segments.values()) and not curva
    _res, _z, curva = run("KOOLAIR DF-LIT-E-4.0", "difusor", 200, 3000)   # 120 mm de bajada para un Ø125
    assert curva and flx.RITE in curva[0]


def test_flexible_horizontal_a_boca_hacia_arriba_avisa():
    """Cara del difusor por encima del conducto (sin bajada): el flexible llega en horizontal a una boca que
    mira hacia arriba (lineal): aviso del RITE (curva de radio ≥ Ø). Con plenum de boca lateral (DF-RA), no."""
    from redaire.core import Network, Settings, connect, solve, termgeo
    assert termgeo.boca_arriba("KOOLAIR DF-LIT-E-4.0") and termgeo.boca_arriba("KOOLAIR KVE (impulsión)")
    assert not termgeo.boca_arriba("KOOLAIR 22-5")
    main = [((0, 0, 2450), (8000, 0, 2450))]
    br = connect.connect((4000, 1500, 2600), main, drop_above=termgeo.face_drop("KOOLAIR DF-LIT-E-4.0"))
    st = Settings(shape="rectangular", fixed_height=300, system="impulsion", flex_terminals=True)
    n = Network.from_lines(main + br.lines, st)
    n.add_terminal(br.end, 200, kind="difusor", model="KOOLAIR DF-LIT-E-4.0")
    n.add_terminal((8000, 0, 2450), 300, kind="difusor", model="KOOLAIR DF-RA")
    n.set_source((0, 0, 2450))
    res = solve(n)
    w = [x for x in res.warnings if "llega en horizontal" in x]
    assert len(w) == 1 and "DF-LIT" in w[0]


def test_climaver_tramo_circular_es_de_chapa():
    """Red CLIMAVER: el tramo que sale circular a la boca Ø del plenum es helicoidal de chapa galvanizada (con
    espesor), no «panel de lana de vidrio»; el injerto al flexible, de chapa en el BC3."""
    import tempfile
    from redaire.core import Network, Settings, connect, solve, termgeo
    from redaire.core.bc3 import write_bc3
    st = Settings(shape="rectangular", fixed_height=300, system="impulsion", flex_terminals=True, duct_type="climaver")
    main = [((0, 0, 3000), (8000, 0, 3000))]
    br = connect.connect((4000, 1500, 2400), main, drop_above=termgeo.face_drop("KOOLAIR DF-LIT-E-4.0"))
    n = Network.from_lines(main + br.lines, st)
    n.add_terminal(br.end, 200, kind="difusor", model="KOOLAIR DF-LIT-E-4.0")
    n.add_terminal((8000, 0, 3000), 300, kind="difusor", model="KOOLAIR DF-RA")
    n.set_source((0, 0, 3000))
    res = solve(n)
    circ = [s for s in res.segments.values() if s.section.shape == "circular" and s.material != "flexible"]
    assert circ and all(s.material == "galvanizado" and s.thickness for s in circ)
    assert all(s.material == "panel_lana_vidrio" for s in res.segments.values() if s.section.shape == "rectangular")
    path = os.path.join(tempfile.mkdtemp(), "cv.bc3")
    write_bc3(res, path, settings=res.settings)
    txt = open(path, encoding="cp1252", errors="replace").read()
    assert "helicoidal panel_lana_vidrio" not in txt and "helicoidal flexible" not in txt


def test_climaver_salida_circular_a_difusor_con_zapato_y_manguito_corona():
    """Juancar: «tienes que sacar un zapato». Manual de montaje CLIMAVER 3.3: del conducto CLIMAVER el ramal
    circular al difusor sale con un zapato (salida a 45°), tapa y manguito corona; no con un injerto de chapa."""
    import tempfile
    from redaire.core import Network, Settings, connect, geom3d, solve, termgeo
    from redaire.core.bc3 import write_bc3
    from redaire.core.climaver import corona_zapato_mm
    st = Settings(shape="rectangular", fixed_height=300, system="impulsion", flex_terminals=True,
                  duct_type="climaver", ins_measure="une92315")
    main = [((0, 0, 2450), (8000, 0, 2450))]
    br = connect.connect((4000, 1500, 2300), main, drop_above=termgeo.face_drop("KOOLAIR DF-RA"))
    n = Network.from_lines(main + br.lines, st)
    n.add_terminal(br.end, 300, kind="difusor", model="KOOLAIR DF-RA")
    n.add_terminal((8000, 0, 2450), 300, kind="difusor", model="KOOLAIR DF-RA")
    n.set_source((0, 0, 2450))
    res = solve(n)
    ramal = [f for f in res.fittings.values() if f.kind == "derivacion" and f.path == "ramal"]
    assert ramal and ramal[0].subtype == "zapato" and "manguito corona" in ramal[0].detail
    from redaire.core.data import load_config
    pl = geom3d.plan(n, res, load_config())
    shoes = [e for g in pl.fittings for e in g.branch_elbows if e.kind == "zapato"]
    assert shoes and shoes[0].subtype == "corona"
    side = corona_zapato_mm(shoes[0].section_out.a)
    assert shoes[0].section_in.a == side and side < 300                     # cabe en el alto del principal
    # principal más bajo que el zapato cuadrado: zapato Ø × alto y transformación excéntrica (Juancar)
    from redaire.core.climaver import zapato_dims
    from redaire.core.section import Section
    assert zapato_dims(Section("rectangular", 300, 200), Section("circular", 200), (1, 0, 0), (0, 1, 0)) == (200, 200)
    # el Ø no cabe en el alto: zapato Ø × alto del principal y transformación excéntrica a Ø (Juancar)
    assert zapato_dims(Section("rectangular", 300, 150), Section("circular", 200), (1, 0, 0), (0, 1, 0)) == (200, 150)
    assert any(ln.kind == "zapato" and ln.m2 > 0 for ln in res.ins_lines)  # se mide (UNE 92315)
    assert not any(p.kind == "injerto plano" for p in res.une.pieces)       # sin injerto de chapa
    path = os.path.join(tempfile.mkdtemp(), "z.bc3")
    write_bc3(res, path, settings=res.settings)
    assert "Manguito corona" in open(path, encoding="cp1252", errors="replace").read()


def test_climaver_sigue_en_circular_con_transformacion_excentrica():
    """Juancar: «tiene que reducir de cuadrado a circular excéntrica y hacer un zapato». Con eje centrado, la
    transformación queda con la cara de arriba recta y el circular rígido que sigue sube (alto − Ø)/2."""
    from redaire.core import Network, Settings, connect, geom3d, solve, termgeo
    from redaire.core.data import load_config
    st = Settings(shape="rectangular", fixed_height=300, system="impulsion", flex_terminals=True,
                  duct_type="climaver", ins_measure="une92315")
    main = [((0, 0, 2450), (8000, 0, 2450)), ((8000, 0, 2450), (10000, 0, 2450))]
    br = connect.connect((4000, 1500, 2300), main, drop_above=termgeo.face_drop("KOOLAIR DF-RA"))
    n = Network.from_lines(main + br.lines, st)
    n.add_terminal(br.end, 300, kind="difusor", model="KOOLAIR DF-RA")
    n.add_terminal((10000, 0, 2450), 40, kind="difusor", model="KOOLAIR KVE (impulsión)")
    n.set_source((0, 0, 2450))
    res = solve(n)
    pl = geom3d.plan(n, res, load_config())
    tr = [g for g in pl.fittings if g.kind == "reduccion" and g.section_in.shape == "rectangular"
          and g.section_out.shape == "circular"]
    assert tr and tr[0].subtype.startswith("excéntrica")
    g = tr[0]
    h = g.section_in.b
    top_in = g.start[2] + h / 2
    top_out = g.end[2] + g.section_out.a / 2
    assert abs(top_in - top_out) < 1.0                           # cara de arriba recta
    assert not any("manguito corona" in w and "no cabe" in w for w in res.warnings)


def test_climaver_zapato_y_transformacion_excentrica_si_el_diametro_no_cabe():
    """Juancar sobre T8 (Ø200 de un 250x150): «no has hecho la excéntrica». Zapato del alto del principal y,
    tras él, transformación excéntrica de cuadrado a Ø con la cara de arriba recta; no sobresale."""
    from redaire.core import Network, Settings, connect, geom3d, solve, termgeo
    from redaire.core.data import load_config
    st = Settings(shape="rectangular", fixed_height=150, system="impulsion", flex_terminals=True,
                  duct_type="climaver", ins_measure="une92315")
    main = [((0, 0, 2450), (8000, 0, 2450))]
    br = connect.connect((4000, 1500, 2300), main, drop_above=termgeo.face_drop("KOOLAIR DF-RA"))
    n = Network.from_lines(main + br.lines, st)
    n.add_terminal(br.end, 300, kind="difusor", model="KOOLAIR DF-RA")
    n.add_terminal((8000, 0, 2450), 300, kind="difusor", model="KOOLAIR DF-RA")
    n.set_source((0, 0, 2450))
    res = solve(n)
    ramal = [f for f in res.fittings.values() if f.kind == "derivacion" and f.path == "ramal"]
    sb = res.segments[ramal[0].seg_out].section
    assert sb.shape == "circular" and sb.a > 150
    assert ramal[0].subtype == "zapato" and "transformación excéntrica" in ramal[0].detail
    pl = geom3d.plan(n, res, load_config())
    shoes = [e for g in pl.fittings for e in g.branch_elbows if e.kind == "zapato"]
    assert shoes and shoes[0].section_in.b == 150                         # del alto del principal: no sobresale
    tr = [g for g in pl.fittings if g.kind == "reduccion" and g.seg_out == ramal[0].seg_out]
    assert tr and tr[0].subtype.startswith("excéntrica")
    assert abs((tr[0].start[2] + 75) - (tr[0].end[2] + sb.a / 2)) < 1.0      # cara de arriba recta
    assert abs(pl.segments[ramal[0].seg_out].start[2] - tr[0].end[2]) < 1.0   # el ramal sale de la transformación


def test_transformaciones_de_climaver_en_la_medicion_une():
    """Juancar: «hazlas entrar en mediciones, para eso tienes las UNE». La transformación excéntrica tras el zapato y
    la del final del principal que sigue en circular se miden por la UNE 100716 3.13 (L = 2,20 excéntrica)."""
    import tempfile
    from redaire.core import Network, Settings, connect, solve, termgeo
    from redaire.core.bc3 import write_bc3
    st = Settings(shape="rectangular", fixed_height=150, system="impulsion", flex_terminals=True,
                  duct_type="climaver", ins_measure="une92315")
    main = [((0, 0, 2450), (8000, 0, 2450)), ((8000, 0, 2450), (10000, 0, 2450))]
    br = connect.connect((4000, 1500, 2300), main, drop_above=termgeo.face_drop("KOOLAIR DF-RA"))
    n = Network.from_lines(main + br.lines, st)
    n.add_terminal(br.end, 300, kind="difusor", model="KOOLAIR DF-RA")
    n.add_terminal((10000, 0, 2450), 40, kind="difusor", model="KOOLAIR KVE (impulsión)")
    n.set_source((0, 0, 2450))
    res = solve(n)
    tr = [p for p in res.une.pieces if p.kind == "transformacion"]
    refs = {res.fittings[p.ref].path for p in tr}
    assert refs == {"recto", "ramal"}                       # final del principal y ramal del zapato
    assert all("excéntrica" in p.note and p.unit == "m2" and p.s >= 1.0 for p in tr)
    path = os.path.join(tempfile.mkdtemp(), "t.bc3")
    write_bc3(res, path, settings=res.settings)
    txt = open(path, encoding="cp1252", errors="replace").read()
    assert "transformacion" in txt and "Manguito corona" not in txt   # el flexible sale de chapa: manguito normal


def test_transformacion_excentrica_l_220():
    from redaire.core.measure_une import transformation_piece
    from redaire.core.section import Section
    a, b = Section("rectangular", 400, 300), Section("circular", 300)
    con = transformation_piece("A1", a, b, 0.20)
    exc = transformation_piece("A1", a, b, 0.20, eccentric=True)
    assert abs(con.length - 2.00) < 1e-9 and abs(exc.length - 2.20) < 1e-9    # UNE 100716 3.13


def test_embocadura_a_maquina_del_fancoil():
    """Juancar (2026-12-20, oficina con fancoil): embocadura de la boca del equipo al conducto, reducción a dos caras
    del manual CLIMAVER (2.5.2) con cada cara a 15° como máximo (3.1); ΔP sumada a la que pide el equipo, medida
    por UNE 92315 y PERFIVER H en el BC3."""
    from redaire.core import bc3
    from redaire.core.geom3d import plan
    from redaire.core.data import load_config
    from redaire.core.model import Network, Settings
    from redaire.core.solver import solve

    def red(mouth):
        net = Network.from_lines([((0, 0, 2500), (2500, 0, 2500)), ((2500, 0, 2500), (2500, -1100, 2500)),
                                  ((2500, 0, 2500), (2500, 1100, 2500))],
                                 Settings(duct_type="climaver", shape="rectangular", machine_mouth=mouth,
                                          machine_mouth_src="prueba"))
        net.set_source((0, 0, 2500), "FC-01")
        net.add_terminal((2500, -1100, 2500), 267.0, name="D1")
        net.add_terminal((2500, 1100, 2500), 267.0, name="D2")
        return net, solve(net)
    net0, r0 = red("")
    net, r = red("600x200")
    mm = r.machine_mouth
    assert r0.machine_mouth is None and mm is not None and mm["size"] == "600x200"
    a, b = r.segments[mm["seg"]].section.a, r.segments[mm["seg"]].section.b
    assert math.isclose(mm["len"], max(100.0, max(abs(600 - a), abs(200 - b)) / 2 / math.tan(math.radians(15))))
    assert mm["dp"] is not None and math.isclose(r.fan_dp_required, r0.fan_dp_required + mm["dp"], rel_tol=1e-6)
    assert any(ln.kind == "embocadura" for ln in r.ins_lines)
    pl = plan(net, r, load_config())
    em = [g for g in pl.fittings if g.kind == "embocadura" and g.subtype == "máquina"]
    assert len(em) == 1 and em[0].section_in.label() == "600x200"
    assert math.isclose(pl.segments[mm["seg"]].trim_start, mm["len"], abs_tol=1.0)
    assert any("salida del equipo" in g.reason for g in r.registros)          # ventilador: registro a su salida
    net.settings.source_kind = "fancoil"
    r = solve(net)
    assert not any("salida del equipo" in g.reason for g in r.registros)      # fancoil: no (lo registra el aparato)
    zap = [f for f in r.fittings.values() if f.kind == "derivacion"]
    assert len(zap) == 2 and all(f.subtype == "zapato" for f in zap)        # te al final: zapato a cada lado
    assert any(ln.kind == "final" for ln in r.ins_lines)
    parts = bc3.build_partidas(r, net.settings)
    assert any("PERFIVER H" in p.summary for ps in parts.values() for p in ps)
