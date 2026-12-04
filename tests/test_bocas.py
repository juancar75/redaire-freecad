# SPDX-License-Identifier: GPL-3.0-or-later
"""Bocas de extracción e impulsión Koolair KVE, GPD, GPDI y BEAK."""
import math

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
