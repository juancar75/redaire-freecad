# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente de gimnasios: aire de cada sala, equilibrio, trazado, cruces, bocas, salidas de aire y registros."""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from redaire.core import Network, geom3d, guide, load_config, solve  # noqa: E402
from redaire.core import equipment as eq  # noqa: E402
from redaire.core import gimnasio as G  # noqa: E402
from redaire.core import recovery_geom as rg  # noqa: E402
from redaire.core import salidas_aire as SA  # noqa: E402
from redaire.core.model import Settings  # noqa: E402

SALA = [(0, 0), (12000, 0), (12000, 8000), (0, 8000)]


def st(items):
    return {i[0]: i[1] for i in items}


def test_cardio_manda_el_co2():
    # a mano: 100/8 = 13 personas × 0,00417·5/800 ppm = 26,06 l/s → 338,8 l/s = 1219,8 m³/h (DB-SI: 20 × 8 = 160 l/s)
    r = G.caudal_sala("cardio", 100)
    assert r.personas == 13 and r.estimada and r.aire_exterior_m3h == pytest.approx(1219.7, abs=0.3)


def test_personas_del_proyecto_y_carga():
    r = G.caudal_sala("Recepción, vestíbulo o descanso", 50, personas=10)
    assert r.aire_exterior_m3h == 288.0 and not r.estimada              # 1,2 met: 6,3 l/s; manda 8 l/s·persona
    assert G.caudal_sala("recepcion", 50, 10, 900).q_m3h == 900


def test_locales_de_servicio():
    assert G.caudal_sala("aseo", 20).q_m3h == 0
    assert G.extraccion_sala("aseo", 20, 0) == 144.0                    # 20 m² × 2 l/s·m² × 3,6
    assert any("VERIFICAR" in s for s in G.caudal_sala("Vestuario", 30).sources)
    e = st(G.equilibrio("vestuario", 30, 200, 210))
    assert e["Extracción del local de servicio"] == "NO CUMPLE" and e["Local en depresión"] == "CUMPLE"


def test_equilibrio_con_transferencia():
    assert st(G.equilibrio("cardio", 100, 1200, 1200))["Equilibrio de aire"] == "CUMPLE"
    assert st(G.equilibrio("cardio", 100, 1200, 900))["Equilibrio de aire"] == "REVISAR"
    assert st(G.equilibrio("cardio", 100, 1200, 900, -300))["Equilibrio de aire"] == "CUMPLE"


def _trazado(y_imp, y_ret, d_imp=1, clima=(6000, 4000)):
    T = [G.Tramo("IMP", "impulsion", False, (500, y_imp, 3000), (11000, y_imp, 3000), 400, 300),
         G.Tramo("RET", "retorno", False, (500, y_ret, 3000), (11000, y_ret, 3000), 400, 300)]
    B = [G.Boca("I1", "IMP", "impulsion", False, (5000, y_imp + 200 * d_imp, 3000), 500, (0, d_imp, 0)),
         G.Boca("R1", "RET", "retorno", False, (5000, y_ret - 200, 3000), 500, (0, -1, 0)),
         G.Boca("D1", "CLI", "impulsion", True, (*clima, 3000), 900)]
    return st(G.trazado(SALA, T, B))


def test_reglas_de_trazado():
    bien = _trazado(300, 7700)
    assert set(bien.values()) == {"CUMPLE"} and len(bien) == 5
    mal = _trazado(3000, 7700, d_imp=-1, clima=(1000, 1000))
    assert mal["Conductos de ventilación pegados a la pared"] == "REVISAR"
    assert mal["Rejillas hacia el interior"] == "REVISAR" and mal["Clima centrado en la sala"] == "REVISAR"


def test_cortocircuito_en_la_misma_pared():
    B = [G.Boca("I", "A", "impulsion", False, (3000, 300, 3000), 1, (0, 1, 0)),
         G.Boca("R", "B", "retorno", False, (4500, 300, 3000), 1, (0, 1, 0))]
    assert st(G.trazado(SALA, [], B))["Sin cortocircuito entre impulsión y retorno"] == "REVISAR"


def test_cruces_y_hueco():
    a = G.Tramo("A", "impulsion", False, (0, 0, 3000), (4000, 0, 3000), 400, 300)
    b = G.Tramo("B", "retorno", False, (2000, -2000, 3400), (2000, 2000, 3400), 400, 300)
    c, = G.cruces([a, b])
    assert c.hueco == pytest.approx(100) and not c.choque
    b.p, b.q = (2000, -2000, 3200), (2000, 2000, 3200)
    assert G.cruces([a, b])[0].choque


def test_recuperadores_sp_curvas_y_versiones():
    fam = eq.families()["S&P CADB/T-HE-D PRO-REG"]
    assert len(fam["models"]) == 9 and set(fam["layouts"]) == {"LH", "RH"}
    for m in fam["models"].values():
        for lado in ("F7", "M5"):
            q, p = zip(*m["curves"][lado])
            assert list(q) == sorted(q) and p[0] > p[-1] >= 0
    md = fam["models"]["CADB-HE-D 33"]
    pt = {v: rg.ports(md["size_mm"], md["connection"], layout=lay, offset_mm=md["port_offset_mm"])
          for v, lay in fam["layouts"].items()}
    for v, lay in fam["layouts"].items():
        y = {k: p.face[1] for k, p in pt[v].items()}
        x = {k: p.face[0] for k, p in pt[v].items()}
        assert y["admision"] * lay["cuadro"] < 0 and y["retorno"] * lay["cuadro"] < 0     # contrarias al cuadro
        assert x["impulsion"] == x["retorno"] == -x["admision"] == -x["expulsion"]
        assert abs(y["impulsion"]) == md["size_mm"][1] / 2 - md["port_offset_mm"]
    assert pt["LH"]["impulsion"].face[1] == -pt["RH"]["impulsion"].face[1]


def test_elegir_bocas_la_que_no_cruza():
    fam = eq.families()["S&P CADB/T-HE-D PRO-REG"]
    md = fam["models"]["CADB-HE-D 33"]
    dest = {"impulsion": (9000, 5000), "retorno": (9000, -5000)}
    ops = G.elegir_bocas(fam["layouts"], md["size_mm"], md["connection"], (0, 0, 0), 0, dest, md["port_offset_mm"])
    assert (ops[0].version, ops[0].cruces, ops[1].cruces) == ("LH", 0, 1)


def test_salidas_torrejon():
    t = "Torrejón de Ardoz"
    # 1,26 m³/s: con ventanas a 2 y 3,5 m, dos salidas; con ventanas a 1 m, siete de menos de 0,2 m³/s
    assert SA.repartir(4536, t, 2, 3.5)["n"] == 2 and SA.repartir(4536, t, 1, 1)["n"] == 7
    assert SA.repartir(4536, t, 0.5, 5) is None and SA.repartir(4536, SA.OTRO, 5, 5) is None
    s = lambda x, **k: SA.Salida(f"E{x}", 2268, (x, 0), 500, **k)       # noqa: E731
    lejos = SA.comprobar([s(0, ventana_misma_m=3, ventana_otra_m=4), s(6000, ventana_misma_m=3, ventana_otra_m=4)], t)
    assert st(lejos)["Salida E0"] == "CUMPLE"
    cerca = SA.comprobar([s(0, ventana_misma_m=3, ventana_otra_m=4), s(3000)], t)
    assert st(cerca)["Salida E0"] == "NO CUMPLE"                          # juntas pasan de 1 m³/s: chimenea
    assert st(SA.comprobar([s(0)], t))["Salida E0"] == "PENDIENTE"
    assert SA.comprobar([s(0)], SA.OTRO)[0][1] == "PENDIENTE"


def _red(duct="climaver", **kw):
    """Conducto recto de 14 m con tres rejillas de techo de catálogo colgadas de un cuello de 700 mm."""
    z, xs = 3000, (4000, 8000, 12000)
    pts = [(0, 0, z)] + [(x, 0, z) for x in xs] + [(14000, 0, z), (14000, 0, z - 700)]
    lines = list(zip(pts, pts[1:])) + [((x, 0, z), (x, 0, z - 700)) for x in xs]
    net = Network.from_lines(lines, Settings(shape="rectangular", duct_type=duct, **kw))
    net.set_source(pts[0])
    for p in [(x, 0, z - 700) for x in xs] + [pts[-1]]:
        net.add_terminal(p, 900, 20, kind="rejilla", model="KOOLAIR 20-DH", size="500x200")
    return net, solve(net)


@pytest.mark.parametrize("duct", ["climaver", "sin_aislar"])
def test_cuello_de_rejilla_de_techo_a_lo_largo_del_conducto(duct):
    net, res = _red(duct)
    pl = geom3d.plan(net, res, load_config())
    n = 0
    for sid, g in pl.segments.items():
        s = res.segments[sid]
        if abs(g.frame[2][2]) > 0.9 and s.section.a > s.section.b:
            x, y, z = g.frame
            assert abs(x[0]) > 0.99                                        # el lado largo, en la dirección del conducto
            assert sum(x[i] * (y[(i + 1) % 3] * z[(i + 2) % 3] - y[(i + 2) % 3] * z[(i + 1) % 3]) for i in range(3)) > 0.99
            n += 1
    assert n


def test_sin_registros_junto_a_rejillas():
    _net, antes = _red()
    _net, res = _red(panel_clear_m=2.5)
    xs = lambda r: [(g.seg, g.pos_m) for g in r.registros]                 # noqa: E731
    assert antes.registros and set(xs(res)) <= set(xs(antes))
    _net, todo = _red(panel_clear_m=50.0)
    assert not todo.registros                                              # cualquier punto está a menos de 50 m de una


def test_registro_tras_compuerta_se_queda():
    z = 3000
    net = Network.from_lines([((0, 0, z), (4000, 0, z)), ((4000, 0, z), (5000, 0, z))],
                             Settings(shape="rectangular", panel_clear_m=2.5), split_points=[(4000, 0, z)])
    net.set_source((0, 0, z))
    net.add_extra_loss((4000, 0, z), 10, "Compuerta", "compuerta de regulación")
    net.add_terminal((5000, 0, z), 500, 20, kind="rejilla", model="KOOLAIR 20-45-H", size="400x200")
    r = solve(net).registros
    pos = [net.nodes[net.segments[g.seg].n1].x + g.pos_m * 1000 for g in r]
    assert pos and all(p < 4000 for p in pos)                              # solo los del otro lado de la compuerta


def test_codo_que_gira_la_seccion():
    z = 3000
    L = [((0, 0, z), (4000, 0, z)), ((4000, 0, z), (4000, 0, z + 3000)), ((4000, 0, z + 3000), (4000, 4000, z + 3000))]
    net = Network.from_lines(L, Settings(shape="rectangular", fixed_height=250))
    net.set_source((0, 0, z))
    net.add_terminal((4000, 4000, z + 3000), 3000, 20)
    res = solve(net)
    assert G.codos_girados(geom3d.plan(net, res, load_config()), res)
    L[2] = ((4000, 0, z + 3000), (8000, 0, z + 3000))                      # sube y sigue recto: se puede fabricar
    net = Network.from_lines(L, Settings(shape="rectangular", fixed_height=250))
    net.set_source((0, 0, z))
    net.add_terminal((8000, 0, z + 3000), 3000, 20)
    res = solve(net)
    assert not G.codos_girados(geom3d.plan(net, res, load_config()), res)


def test_pasos_y_barra():
    from redaire.gui import toolbars
    keys = [s.key for s in guide.steps_for("clima_gimnasio")]
    assert keys.index("locales_clima") < keys.index("gimnasio_datos") < keys.index("conducto") < keys.index("gimnasio_comprobar")
    assert "gimnasio_datos" not in [s.key for s in guide.steps_for("clima_oficinas")]
    assert "RedAire_GymCheck" in toolbars.toolbar_commands("aire", "clima_gimnasio")
    assert "RedAire_GymCheck" not in toolbars.toolbar_commands("aire", "clima_oficinas")
    assert math.isclose(G.ls_persona_co2(5.0), 26.0625)
