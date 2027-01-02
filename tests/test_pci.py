# SPDX-License-Identifier: GPL-3.0-or-later
"""PCI con BIE de RedAgua: cálculo con EPANET, comprobaciones, colocación y trazado. Sin FreeCAD.

Las tablas de la UNE 23500 de estas pruebas son INVENTADAS: solo sirven para comprobar que el programa las usa bien.
"""
import json
import math

import pytest

from redagua.core import pci_colocar as col
from redagua.core import pci_comprobar as com
from redagua.core import pci_normas as N
from redagua.core import pci_red as R
from redagua.core import pci_trazado as tz
from pci_ayuda import INVENTADAS

CURVA = [[0, 80], [12, 70], [24, 40]]


def rect(a, b, c, d):
    return [(a, b), (c, b), (c, d), (a, d)]


@pytest.fixture(autouse=True)
def tablas(tmp_path, monkeypatch):
    r = tmp_path / "une.json"
    r.write_text(json.dumps(INVENTADAS), encoding="utf-8")
    monkeypatch.setattr(N, "rutas_tablas", lambda: [str(r)])


def red_de_dos():
    """Un tubo DN65 de 30 m desde el grupo, una te y dos ramales DN40 de 10 y 20 m que bajan 1 m hasta su BIE."""
    r = R.Red({R.GRUPO: (0, 0, 2500), "T": (30000, 0, 2500), "B1": (30000, 10000, 1500), "B2": (50000, 0, 1500)}, bies={b: {"tipo": 25, "K": 42.0} for b in ("B1", "B2")})
    r.tramos = [R.Tramo(R.GRUPO, "T", 65, [(0, 0, 2500), (30000, 0, 2500)]), R.Tramo("T", "B1", 40, [(30000, 0, 2500), (30000, 10000, 2500), (30000, 10000, 1500)]),
                R.Tramo("B2", "T", 40, [(50000, 0, 1500), (50000, 0, 2500), (30000, 0, 2500)])]
    return r


def datos(**k):
    return {**N.datos_vacios(), **k}


def test_tubo_y_perdida():
    assert N.interior_mm(40) == pytest.approx(41.9) and N.interior_mm(65) == pytest.approx(68.9)
    assert N.velocidad(85, 41.9) == pytest.approx(85 / 60000 / (math.pi * .0419 ** 2 / 4), rel=1e-3)
    assert N.dn_para(120, 2.0, 40) == 40 and N.dn_para(240, 2.0, 40) == 50
    with pytest.raises(N.Duda):
        N.interior_mm(55)


def test_sin_tablas_lo_dice(monkeypatch, tmp_path):
    monkeypatch.setattr(N, "rutas_tablas", lambda: [str(tmp_path / "no.json")])
    with pytest.raises(N.Duda, match="anexo E"):
        R.calcular(red_de_dos(), datos(), CURVA)


def test_accesorios_de_la_geometria():
    """Te solo en el ramal que gira; un codo donde baja el tubo y otro en la válvula."""
    r = red_de_dos()
    R.accesorios(r, 120)
    assert [t.accesorios for t in r.tramos] == [[], ["codo 90°", "te", "codo 90°"], ["codo 90°", "codo 90°"]]
    assert r.tramos[1].leq == pytest.approx(1 + 2 + 1) and r.tramos[2].leq == pytest.approx(2)


def test_epanet_cuadra_a_mano():
    """Presión de cada BIE = agua + bomba − Hazen-Williams − cota, y Q = K·√P."""
    r = red_de_dos()
    x = R.calcular(r, datos(), CURVA).peor
    q = sum(x.q.values())
    assert x.q_bomba == pytest.approx(q, abs=.3)
    h = N.altura_bomba(CURVA, q * .06)
    for b, t in (("B1", r.tramos[1]), ("B2", r.tramos[2])):
        mca = h + 2.5 - 1.5 - sum(N.perdida_mca(t_.largo + t_.leq, q_, t_.d, 100) for t_, q_ in ((r.tramos[0], q), (t, x.q[b])))
        assert x.p[b] * N.MCA_POR_BAR == pytest.approx(mca, abs=.05)
        assert x.q[b] == pytest.approx(42 * math.sqrt(x.p[b]), rel=1e-6)
    assert [y[0].n for y in R.recorrido(r, x, "B2")] == ["T01", "T03"]
    assert len(R.filas_tramos(r, x, 100)[0]) == len(R.CAB_TRAMOS)


def test_lo_que_impide_calcular():
    r = red_de_dos()
    r.tramos.pop()
    with pytest.raises(N.Duda, match="B2 no está unida"):
        R.calcular(r, datos(), CURVA)
    with pytest.raises(N.Duda, match="tres puntos"):
        R.calcular(red_de_dos(), datos(), [[0, 50], [10, 60], [20, 30]])
    with pytest.raises(N.Duda, match="Hace falta uno mayor"):
        R.calcular(red_de_dos(), datos(), [[0, 60], [3, 55], [6, 50]])


def test_comprobaciones():
    r = red_de_dos()
    vacio = com.comprobar(r, datos(), R.calcular(r, datos(), CURVA), 12)
    v = {c.titulo: c for c in vacio}
    assert v["Presión mínima en la entrada"].veredicto == N.CUMPLE
    assert v["Volumen útil"].veredicto == v["NPSH disponible"].veredicto == N.PENDIENTE and "Falta" in v["NPSH disponible"].nota
    assert com.resumen(vacio) == N.PENDIENTE
    d = datos(eje_m=.5, impulsion_dn=65, impulsion_leq_m=5, dep_superficie_m2=6, dep_nivel_m=2, toma_dn=65, toma_recta=True, placa=True, llenado_auto=True, llenado_lmin=20,
              en_carga=True, asp_dn=65, asp_longitud_m=3, asp_codos=1, asp_valvulas=1, altitud_m=640, temperatura_c=25, npshr_nominal_m=2, npshr_140_m=3)
    v = {c.titulo: c for c in com.comprobar(r, d, R.calcular(r, d, CURVA), 12)}
    assert v["Volumen útil, caudal mínimo de norma"].valor == "10,4 m³"           # 6 × (2 − 0,09 − 0,1 − 0,0689)
    assert v["NPSH disponible, caudal nominal"].veredicto == N.CUMPLE
    assert not [c for c in v.values() if c.veredicto == N.PENDIENTE]
    v = {c.titulo: c for c in com.comprobar(r, {**d, "llenado_auto": False, "en_carga": False}, R.calcular(r, d, CURVA), 12)}
    assert v["Volumen útil, caudal mínimo de norma"].veredicto == v["Diámetro"].veredicto == N.NO_CUMPLE


def test_una_sola_abierta_tambien_cuenta():
    """Con las dos abiertas no pasa de 9 bar, pero con una sola sí: el máximo vale para todas."""
    r = red_de_dos()
    c = {x.titulo: x.veredicto for x in com.comprobar(r, datos(), R.calcular(r, datos(), [[0, 102], [8, 97], [14, 84], [24, 50]]), 12)}
    assert c["Presión máxima, abiertas a la vez"] == N.CUMPLE and c["Presión máxima, una sola abierta"] == N.NO_CUMPLE


def test_elegir_grupo_y_que_cambiar():
    r, d, g = red_de_dos(), datos(), N.grupos()
    assert all(x["fuente"] and x["curva"][0][0] == 0 for x in g)
    e = com.elige_grupo(r, d, g)
    vale = [m for m, x in e.items() if not isinstance(x, str)]
    assert vale and "presión mínima" in e["EVMS 15-3"] and "presión máxima" in e["EVMS 15-9"]
    assert vale[0] in com.que_cambiar(r, d, "EVMS 15-9", g)[0]
    assert "diámetro mayor" in " ".join(com.que_cambiar(r, d, "", [])) and r.tramos[0].dn == 65


# ------------------------------------------------------------------ colocar
NAVE, CUARTO = rect(0, 0, 60000, 40000), rect(25000, 15000, 32000, 24000)
SALIDAS = [(28000, 15000), (0, 20000), (60000, 5000)]


def test_se_mide_andando():
    """Al otro lado del cuarto, la distancia rodea."""
    s = col.Suelo([(NAVE, [CUARTO])])
    d = s.andando((24900, 19500))
    real = 2 * math.hypot(100, 4500) + 7000
    assert real <= s.distancia(d, (32100, 19500)) < real * 1.08
    assert s.distancia(d, (4900, 19500)) == pytest.approx(20000, rel=.03)


def test_la_propuesta_cumple():
    s = col.Suelo([(NAVE, [CUARTO])], puertas=[(p, 900) for p in SALIDAS])
    bs = col.propone(s, SALIDAS, 25000)
    r = col.revisa(s, SALIDAS, {f"B{i}": (x.p, 25000) for i, x in enumerate(bs)}, {"B0": 1500})
    assert 3 <= len(bs) <= 5 and all(c.veredicto == N.CUMPLE for c in r.lineas), r.lineas
    assert all(math.dist(x.p, p) >= 1200 for x in bs for p in SALIDAS)
    assert col.propone(s, SALIDAS, 25000, ya=[x.p for x in bs]) == []             # con las puestas ya vale


def test_lo_que_falta_se_ve():
    s = col.Suelo([(NAVE, [CUARTO])])
    r = col.revisa(s, SALIDAS, {"B1": ((0, 18000), 25000)}, {"B1": 1700})
    v = {c.titulo: c.veredicto for c in r.lineas}
    assert v["BIE junto a la salida 2"] == N.CUMPLE and v["BIE junto a la salida 3"] == v["Superficie sin cubrir"] == v["Altura de la válvula y la boquilla"] == N.NO_CUMPLE
    assert sum((c - a) * (d - b) for a, b, c, d in r.sin_cubrir) / 1e6 == pytest.approx(r.sin_cubrir_m2)
    assert {c.titulo: c.veredicto for c in col.revisa(s, [], {}).lineas}["BIE junto a cada salida"] == N.PENDIENTE


def test_cuarto_al_que_no_se_llega_y_su_puerta():
    dos = [(rect(0, 0, 20000, 10000), []), (rect(20200, 0, 24000, 4000), [])]
    sin = col.revisa(col.Suelo(dos), [(0, 5000)], {"B": ((0, 3000), 25000)})
    con = col.revisa(col.Suelo(dos, puertas=[((20100, 2000), 900)]), [(0, 5000)], {"B": ((0, 3000), 25000)})
    assert sin.aislado_m2 > 12 and con.aislado_m2 == 0 and con.sin_cubrir_m2 == 0


def test_no_detras_de_una_plaza_si_se_puede():
    s = col.Suelo([(rect(0, 0, 20000, 15000), [])])
    plazas = [(x, 2500) for x in range(1250, 20000, 2500)]
    assert not [x for x in col.propone(s, [(10000, 15000)], 25000, plazas) if x.malo]


# ------------------------------------------------------------------ trazar
def planta(nombre, z, pre, **k):
    b = {"1": ((60000, 3500), (-1, 0)), "2": ((26500, 15000), (0, -1)), "3": ((0, 18500), (1, 0))}
    return tz.Planta(nombre, z + 2800, {pre + c: (p, n, z + 1500) for c, (p, n) in b.items()}, [(NAVE, [CUARTO])], **k)


DATOS = {p + c: {"tipo": 25, "K": 42.0} for p in "AB" for c in "123"}


def test_dos_plantas():
    conducto = (rect(10000, 0, 10800, 40000), 2600, 3000, "Extracción 1")
    t = tz.traza([planta("S-1", 0, "A", conductos=[conducto]), planta("S-2", -3200, "B")], ((33000, 16000), "S-1", 700), DATOS, [(33000, 20000)])
    assert t.red.revisa() == [] and len(t.red.bies) == 6
    for x in t.red.tramos:
        assert all(sum(abs(u - v) > 1 for u, v in zip(a, b)) == 1 for a, b in zip(x.pts, x.pts[1:])), x        # todo a escuadra
        assert x.pts[0] == t.red.nudos[x.a] and x.pts[-1] == t.red.nudos[x.b]
    assert {x.dn for x in t.red.tramos if x.b in t.red.bies} == {40} and {x.dn for x in t.red.tramos if R.GRUPO in (x.a, x.b)} == {65}
    assert [a for a in t.avisos if "choca con Extracción 1" in a] and len(t.avisos) == 1
    assert len([x for x in t.red.tramos if x.a.startswith("M1") and x.b.startswith("M1")]) == 1
    assert R.calcular(t.red, datos(), CURVA).peor.p_min > 3
    with pytest.raises(N.Duda, match="sube o baja"):
        tz.traza([planta("S-1", 0, "A"), planta("S-2", -3200, "B")], ((33000, 16000), "S-1", 700), DATOS)


def test_punto_de_paso_y_giro_del_edificio():
    """El tubo pasa por donde se dice; y con el edificio girado, sale lo mismo girado."""
    g = ((33000, 16000), "S-1", 700)
    for q in ((40000, 30000), (45000, 20000)):
        a = tz.traza([planta("S-1", 0, "A", paso=[q])], g, DATOS)
        assert a.avisos == [] and a.red.revisa() == [] and any(tz._sobre(q, u, v) for x in a.red.tramos for u, v in zip(x.pts, x.pts[1:]))
        assert len(a.red.tramos) == len(a.red.nudos) - 1                         # ramificada, sin anillos
    libre = tz.traza([planta("S-1", 0, "A")], g, DATOS)

    def gira(p):
        c, s = math.cos(.3), math.sin(.3)
        return p[0] * c - p[1] * s, p[0] * s + p[1] * c
    o = planta("S-1", 0, "A")
    o.bies = {b: (gira(p), gira(n), h) for b, (p, n, h) in o.bies.items()}
    o.recintos = [([gira(p) for p in NAVE], [[gira(p) for p in CUARTO]])]
    otra = tz.traza([o], (gira(g[0]), "S-1", 700), DATOS)
    assert sum(x.largo for x in otra.red.tramos) == pytest.approx(sum(x.largo for x in libre.red.tramos), rel=.02)
