"""Sala de ventiladores (core/fan_room.py): piezas de la sala en el orden del aire, con su medida y su estado."""
from redaire.core import load_config
from redaire.core import fan_room as fr
from redaire.core.geom3d import plan
from redaire.core.model import Network, Settings
from redaire.core.solver import solve


def _sala():
    """Extractor en (0,0); sube por un codo, codo otra vez a 300 mm (piezas muy juntas) y sale de la sala."""
    net = Network.from_lines([((0, 0, 2500), (1500, 0, 2500)), ((1500, 0, 2500), (1500, 300, 2500)),
                              ((1500, 300, 2500), (6000, 300, 2500))],
                             Settings(shape="rectangular", system="extraccion"))
    net.add_terminal((6000, 300, 2500), 9000, name="R", model="KOOLAIR 22-5")
    net.set_source((0, 0, 2500))
    return net


def test_piezas_en_orden_del_aire_y_achicadas():
    net = _sala()
    res = solve(net)
    pl = plan(net, res, load_config())
    ps = fr.pieces(net, res, pl, "Red 1")
    order = fr.order_from(net, res, pl, ps)
    kinds = [p.kind for p in order]
    assert kinds[0] == "tramo" and kinds.index("codo") < len(kinds) - 1
    codos = [p for p in order if p.kind == "codo"]
    assert len(codos) == 2 and all(p.at is not None for p in codos)
    # el tramo de 300 mm entre los dos codos: RedAire tiene que achicarlos (tacón o radio reducido)
    assert any(p.note for p in codos), [p.desc for p in codos]
    for p in codos:
        fr.judge(p, 0.0, [])
    assert {p.status for p in codos} & {"achicada"}
    assert "R " in codos[0].desc and "°" in codos[0].desc


def test_choque_y_fuera_de_la_sala():
    a = fr.Piece(("fit", 0), "codo", "N2", "90° 800x400", frozenset({"N2"}), "Red 1")
    b = fr.Piece(("fit", 1), "codo", "N3", "90° 800x400", frozenset({"N3"}), "Red 1")
    t = fr.Piece(("seg", "T2"), "tramo", "T2", "", frozenset({"N2", "N3"}), "Red 1")
    assert fr.adjacent(a, t) and fr.adjacent(b, t) and not fr.adjacent(a, b)
    assert fr.overlap_counts(2e5, 1e8, 1e8) and not fr.overlap_counts(5e3, 1e8, 1e8)
    fr.judge(a, 3e6, [b.title])
    assert a.status == "no cabe" and "muro" in a.why[0] and "choca con Codo" in a.why[1]
    fr.judge(t, 3e6, [])                       # el tramo recto sí puede pasar el muro
    assert t.status == "ok"
    s = fr.summary([a, t])
    assert "1 no caben" in s and "Pieza especial" in s
    assert "Todo cabe" in fr.summary([t])
    assert fr.row_text(a).startswith("✗ Codo")


def test_pasos_por_muro_con_hueco_y_sector():
    """El conducto sale de la sala por un muro: hueco = conducto + 50 mm por lado; sala EI 90 → compuerta."""
    net = _sala()
    res = solve(net)
    sala = [(-500, -500), (3000, -500), (3000, 2500), (-500, 2500)]
    ps = fr.passes(sala, 0.0, 3000.0, net, res, "Red 1")
    assert len(ps) == 1 and ps[0].where == "muro" and abs(ps[0].point[0] - 3000) < 1
    a, b = res.segments[ps[0].seg].section.a, res.segments[ps[0].seg].section.b
    assert ps[0].hole == f"{a + 100:.0f}x{b + 100:.0f}" and not ps[0].fire
    ps = fr.passes(sala, 0.0, 3000.0, net, res, "Red 1", ei=fr.ei_of("EI 90"))
    assert "EI 90 (i↔o)" in ps[0].fire and "SI 1" in ps[0].fire
    # techo: una sala baja (2 m) con el conducto a 2,5 m no tiene pasos por muro (va por encima)
    assert fr.passes(sala, 0.0, 2000.0, net, res) == []
    assert "hueco" in ps[0].text()
