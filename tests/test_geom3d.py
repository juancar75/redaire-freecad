# SPDX-License-Identifier: GPL-3.0-or-later
"""Plan 3D: tramos recortados, codos, reducciones y derivaciones casan entre sí."""
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import Network, load_config, solve  # noqa: E402
from redaire.core.geom3d import elbow_end, plan  # noqa: E402
from redaire.core.model import Settings  # noqa: E402


def _net(lines, terms, shape="circular", source=(0, 0, 0), **kw):
    net = Network.from_lines(lines, Settings(shape=shape, **kw))
    net.set_source(source)
    for p, q in terms:
        net.add_terminal(p, q, 20)
    return net, solve(net)


def test_elbow_geometry_matches_segments():
    net, res = _net([((0, 0, 0), (5000, 0, 0)), ((5000, 0, 0), (5000, 4000, 0))], [((5000, 4000, 0), 800)])
    pl = plan(net, res, load_config())
    elbows = [f for f in pl.fittings if f.kind == "codo"]
    assert len(elbows) == 1
    e = elbows[0]
    d = res.segments["T1"].section.a
    rd = res.fittings[[k for k, f in res.fittings.items() if f.kind == "codo"][0]].rd
    assert e.radius == pytest.approx(rd * d) and e.angle_deg == pytest.approx(90)
    t1, t2 = pl.segments["T1"], pl.segments["T2"]
    assert t1.end == pytest.approx(e.start)                  # el codo empieza donde acaba T1
    assert elbow_end(e) == pytest.approx(t2.start, abs=1e-6)  # y acaba donde empieza T2
    assert t1.trim_end == pytest.approx(e.radius)            # 90°: t = R·tan45 = R


def test_reduction_and_branch_trim():
    lines = [((0, 0, 0), (6000, 0, 0)), ((6000, 0, 0), (12000, 0, 0)), ((6000, 0, 0), (6000, 3000, 0))]
    net, res = _net(lines, [((12000, 0, 0), 600), ((6000, 3000, 0), 600)])
    pl = plan(net, res, load_config())
    main = res.segments["T1"].section
    straight = [s for s in res.segments.values() if s.n_from == "N2" and pos_dir(net, s)[0] > 0][0]
    branch = [s for s in res.segments.values() if s.n_from == "N2" and pos_dir(net, s)[1] > 0][0]
    red = [f for f in pl.fittings if f.kind == "reduccion"]
    body = [f for f in pl.fittings if f.kind == "derivacion"][0]
    l1 = branch.section.a + 100                                 # UNE 100717: Ø ramal + 0,10 m
    assert math.dist(body.start, body.end) == pytest.approx(l1)
    assert pl.segments["T1"].end == pytest.approx(body.start)   # el tronco llega a la te
    if straight.section != main:
        assert len(red) == 1 and red[0].start == pytest.approx(body.end)
        from redaire.core.une_en1506 import reduction_length_mm
        lr = reduction_length_mm(main.a, straight.section.a, 30.0)   # UNE-EN 1506 5.4.5 + solapes
        assert pl.segments[straight.id].trim_start == pytest.approx(l1 / 2 + lr)
    assert pl.segments[branch.id].trim_start == pytest.approx(main.a / 2)   # nace en la pared
    assert body.branch_starts == [(branch.id, pytest.approx(pl.segments[branch.id].start))]


def pos_dir(net, s):
    a, b = net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz
    return tuple(b[i] - a[i] for i in range(3))


def test_rect_riser_frames_match_elbow():
    """Montante rectangular: la sección del montante es la del horizontal girada por el codo."""
    lines = [((0, 0, 0), (0, 0, 3000)), ((0, 0, 3000), (0, 5000, 3000))]
    net, res = _net(lines, [((0, 5000, 3000), 1500)], shape="rectangular", fixed_height=250)
    pl = plan(net, res, load_config())
    riser, horiz = pl.segments["T1"], pl.segments["T2"]
    assert horiz.frame[1] == pytest.approx((0, 0, 1))         # alto en vertical en el horizontal
    e = [f for f in pl.fittings if f.kind == "codo"][0]
    from redaire.core.geom3d import _rotate
    x_out = _rotate(riser.frame[0], e.axis, math.radians(e.angle_deg))
    assert x_out == pytest.approx(horiz.frame[0], abs=1e-9)   # el ancho casa tras el codo
    # rectangular: R = R/W (1,0) × lado en el plano del codo (el alto, 250 mm, va vertical)
    assert e.radius == pytest.approx(250)


def test_short_segment_reduces_radius():
    net, res = _net([((0, 0, 0), (150, 0, 0)), ((150, 0, 0), (150, 3000, 0))], [((150, 3000, 0), 2000)])
    pl = plan(net, res, load_config())
    e = [f for f in pl.fittings if f.kind == "codo"][0]
    assert e.note and pl.segments["T1"].length >= 0 and any("radio reducido" in n for n in pl.notes)


def test_demo_plan_is_consistent():
    from redaire.core.io_json import load_network
    net = load_network(os.path.join(ROOT, "examples", "oficina.json"))
    res = solve(net)
    pl = plan(net, res, load_config())
    assert not [n for n in pl.notes if "más corto" in n]
    for sg in pl.segments.values():
        assert sg.length > 0


def _check_ports(net, res, has_fan=True):
    from redaire.core.ports import plan_ports
    pl = plan(net, res, load_config())
    pp = plan_ports(net, res, pl, net.settings, has_fan)
    pts = {(k, p.name): p for k, ports in pp.ports.items() for p in ports}
    for k1, p1, k2, p2 in pp.links:
        a, b = pts[(k1, p1)], pts[(k2, p2)]
        assert math.dist(a.point, b.point) < 1.0, (k1, p1, k2, p2, a.point, b.point)   # las bocas coinciden
        assert a.direction != b.direction                                         # una sale, otra entra
    return pl, pp


def test_ports_demo_all_connected():
    from redaire.core.io_json import load_network
    net = load_network(os.path.join(ROOT, "examples", "oficina.json"))
    res = solve(net)
    pl, pp = _check_ports(net, res)
    n_ports = sum(len(v) for v in pp.ports.values())
    assert 2 * len(pp.links) == n_ports                    # todas las bocas conectadas
    fan = pp.ports[("fan",)][0]
    assert fan.direction == "SOURCE"                       # impulsión: el aire sale del ventilador
    assert all(p.direction == "SINK" for k, v in pp.ports.items() if k[0] == "term" for p in v)


def test_ports_return_network_reversed():
    net, res = _net([((0, 0, 0), (5000, 0, 0)), ((5000, 0, 0), (5000, 4000, 0))], [((5000, 4000, 0), 800)],
                    system="retorno")
    pl, pp = _check_ports(net, res, has_fan=False)
    assert pp.ports[("seg", "T1")][0].direction == "SOURCE"   # en retorno el aire va hacia el equipo
    assert pp.root[0] == ("seg", "T1")
