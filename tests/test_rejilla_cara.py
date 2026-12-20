# SPDX-License-Identifier: GPL-3.0-or-later
"""Rejillas laterales puestas con cuello en un conducto rectangular (imán, «Rejillas a lo largo del conducto»):
si el cálculo ensancha el conducto, la punta del cuello queda dentro, pero la rejilla se dibuja ENTERA sobre la
chapa del lateral, apoyada por fuera, centrada en su cuello, sin codo ni embocadura, y la reducción del nudo queda
pasada la rejilla (reglas de Juancar)."""
import itertools
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from redaire.core import Network, geom3d, load_config, solve, termgeo  # noqa: E402
from redaire.core.model import Settings  # noqa: E402


def _bounds(tg):
    P = []
    for p in tg.prims:
        if p.kind != "box":
            continue
        x0, y0, z0, dx, dy, dz = p.params[:6]
        X, Y, Z = p.frame
        for a, b, c in itertools.product((x0, x0 + dx), (y0, y0 + dy), (z0, z0 + dz)):
            P.append([p.origin[i] + a * X[i] + b * Y[i] + c * Z[i] for i in range(3)])
    return [min(q[i] for q in P) for i in range(3)], [max(q[i] for q in P) for i in range(3)]


def test_rejillas_enfrentadas_sobre_la_chapa():
    z = 2600
    pts = [(0, 0, z), (5000, 0, z), (10000, 0, z)]
    # cuellos de 250 mm: más cortos que la media anchura del conducto que da el cálculo
    lines = list(zip(pts, pts[1:])) + [((5000, 0, z), (5000, 250, z)), ((5000, 0, z), (5000, -250, z)),
                                       ((10000, 0, z), (10000, 250, z))]
    net = Network.from_lines(lines, Settings(shape="rectangular", circuit_name="EXT", system="extraccion"))
    net.set_source(pts[0])
    for p in ((5000, 250, z), (5000, -250, z), (10000, 250, z)):
        net.add_terminal(p, 2500, 20, kind="rejilla", model="KOOLAIR 20-45-H", size="1000x200")
    res = solve(net)
    g = geom3d.plan(net, res, load_config())
    main = res.segments[[s for s, sg in net.segments.items() if net.nodes[sg.n1].xyz[1] == 0 ==
                         net.nodes[sg.n2].xyz[1] and min(net.nodes[sg.n1].xyz[0], net.nodes[sg.n2].xyz[0]) == 0][0]]
    half = main.section.a / 2
    assert half > 250                                   # el cuello queda dentro del conducto
    tgs = {tg.tid: tg for tg in termgeo.plan_terminals(net, res, g)}
    for tid, sign in (("R1", 1), ("R2", -1)):
        tg = tgs[tid]
        assert tg.mount == "lateral" and tg.hide
        lo, hi = _bounds(tg)
        inner = lo[1] if sign > 0 else -hi[1]
        assert abs(inner - half) < 1.0                  # trasera del marco en la chapa, por fuera
        assert abs((lo[0] + hi[0]) / 2 - 5000) < 1.0    # centrada en su cuello
    kinds = [(f.kind, f.node) for f in g.fittings]
    node = net.find_node((5000, 0, z)).id
    assert ("embocadura", node) not in kinds
    body = [f for f in g.fittings if f.kind == "derivacion" and f.node == node][0]
    assert not body.branch_elbows
    red = [f for f in g.fittings if f.kind == "reduccion" and f.node == node]
    lo, hi = _bounds(tgs["R1"])
    assert red and red[0].start[0] >= hi[0]             # la reducción, pasada la rejilla


def test_rejilla_abajo_colgada_sobre_la_chapa():
    """Rejilla en la cara de abajo puesta con un cuello vertical (imán): por fuera, apoyada en la chapa de abajo."""
    z = 2600
    pts = [(0, 0, z), (5000, 0, z), (6000, 0, z)]
    lines = list(zip(pts, pts[1:])) + [((5000, 0, z), (5000, 0, z - 200))]
    net = Network.from_lines(lines, Settings(shape="rectangular", circuit_name="EXT", system="extraccion",
                                             fixed_height=400))
    net.set_source(pts[0])
    net.add_terminal((5000, 0, z - 200), 1500, 20, kind="rejilla", model="KOOLAIR 22-5", size="600x200")
    res = solve(net)
    g = geom3d.plan(net, res, load_config())
    tg = [t for t in termgeo.plan_terminals(net, res, g) if t.tid == "R1"][0]
    assert tg.mount == "abajo" and tg.hide
    lo, hi = _bounds(tg)
    seg = [s for s in res.segments.values() if s.section and s.section.shape == "rectangular"][0]
    assert abs(hi[2] - (z - seg.section.b / 2)) < 1.0
    assert not [f for f in g.fittings if f.kind == "embocadura"]
    # el conducto sigue hasta su tapa pasada la rejilla, con la medida del que llega (sin codo hacia el cuello)
    tail = [s for s in res.segments.values() if s.q <= 0 and net.nodes[s.n_to].xyz[0] == 6000][0]
    assert tail.section == seg.section and not [f for f in g.fittings if f.kind == "codo"]


def test_rejilla_que_no_cabe_se_alarga():
    """Juancar (2026-12-19): una rejilla de alto H no cabe en un conducto más bajo; no se baja a una más pequeña
    (no cumpliría el barrido): se alarga con la misma área efectiva (medida especial, a verificar)."""
    from redaire.core import terminals as tcat
    m = "KOOLAIR 20-45-H"
    ak = tcat.effective_area_cm2(m, "800x300")
    sel = tcat.longer(m, 900, 35, max_h=300 - 50, min_ak=ak)
    L, H = tcat.parse_size(sel.size)
    assert H + 28 <= 250 and L > 800
    assert tcat.effective_area_cm2(m, sel.size) >= ak
    assert "VERIFICAR" in sel.source and sel.lwa <= 35
