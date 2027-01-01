# SPDX-License-Identifier: GPL-3.0-or-later
"""Sectores de incendio propuestos (core/sectores.py), con una planta inventada: garaje, trasteros, escalera con su
vestíbulo y cuartos."""
import math

import pytest

from redaire.core import sectores as S


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def hoja(cx, cy, r, a0):
    """Arco de 90° de una puerta con la bisagra en (cx, cy)."""
    return [(cx + r * math.cos(math.radians(a0 + 9 * i)), cy + r * math.sin(math.radians(a0 + 9 * i))) for i in range(11)]


GARAJE = rect(0, 0, 40000, 20000)
VESTIBULO = rect(40200, 0, 42200, 3000)
ESCALERA = rect(42400, 0, 46400, 5000)
PASILLO = rect(0, 20200, 20000, 21400)
TRASTEROS = [rect(i * 4000, 21600, i * 4000 + 3900, 24600) for i in range(5)]      # 11,7 m² cada uno
PUERTA_TRASTEROS = hoja(10000, 20100, 900, 0)
PUERTAS = [hoja(40100, 1000, 900, 0), hoja(42300, 1000, 900, 0), PUERTA_TRASTEROS] + \
    [hoja(i * 4000 + 1000, 21500, 900, 0) for i in range(5)]
PLAZAS = [(2500.0 * i + 1500, 3000.0) for i in range(10)]
NUCLEOS = [("escalera", (44400.0, 2500.0))]
VIVIENDAS = S.Datos("vivienda", True, 15.0, False, 2.5)


def planta(extra=(), nombres=(), d=VIVIENDAS):
    c = [GARAJE, VESTIBULO, ESCALERA, PASILLO] + TRASTEROS + list(extra)
    return S.propone(c, [""] * (len(c) - len(extra)) + list(nombres), PUERTAS, d, PLAZAS, NUCLEOS)


def zona(zs, uso):
    z = [x for x in zs if x.uso == uso]
    assert len(z) == 1, [x.nombre for x in zs]
    return z[0]


def test_planta_entera():
    salas, puertas, zs = planta()
    assert len(salas) == 9 and len(puertas) == len(PUERTAS)
    g, t, e, v = (zona(zs, k) for k in ("aparcamiento", "trasteros", "escalera", "vestibulo"))
    assert (g.clase, g.ei, g.vestibulo) == ("sector", 120, True) and g.util_m2 == pytest.approx(800)
    assert len(t.salas) == 6 and t.nivel == "bajo" and t.ei == 90            # 82,5 útiles más tabiques: 50 < S ≤ 100
    assert 82.5 < t.construida_m2 < 92
    assert e.ei == 120 and "especialmente protegida" in e.porque and not any("puerta directa" in x for x in e.dudas)
    assert v.ei == 120
    assert all(any("supuesto" in x for x in z.dudas) for z in (t, e, v))      # lo que se supone, se dice
    assert S.AVISO in S.texto(zs)


def test_sin_puertas_ni_plazas_no_inventa_usos():
    _s, _p, zs = S.propone([GARAJE, VESTIBULO], ["", ""], [], S.Datos())
    assert all(z.clase == "duda" and z.ei == 0 and z.dudas for z in zs)


def test_trasteros_con_puerta_directa_y_riesgo_medio_avisa():
    grandes = [rect(i * 4000, 21600, i * 4000 + 3900, 25300) for i in range(5)]
    _s, _p, zs = S.propone([GARAJE, PASILLO] + grandes, [""] * 7, PUERTAS[2:], VIVIENDAS, PLAZAS)
    t = zona(zs, "trasteros")
    assert t.nivel in ("bajo", "medio") and any("límite de 100" in x for x in t.dudas)
    t.uso = "basuras"
    S.evalua(zs, _s, _p, VIVIENDAS)
    assert t.nivel == "alto" and t.ei == 180 and any("puerta directa" in x for x in t.dudas)


@pytest.mark.parametrize("m2, nivel, ei", [(4, "", 0), (10, "bajo", 90), (20, "medio", 120), (35, "alto", 180)])
def test_residuos_por_superficie(m2, nivel, ei):
    _s, _p, zs = S.propone([rect(0, 0, m2 * 250, 4000)], ["Cuarto de basuras"], [], VIVIENDAS)
    assert (zs[0].nivel, zs[0].ei) == (nivel, ei) and zs[0].clase == ("riesgo" if nivel else "nada")


@pytest.mark.parametrize("uso, bajo, h, ei", [
    ("vivienda", True, None, 120), ("vivienda", False, 15, 60), ("vivienda", False, 28, 90), ("vivienda", False, 29, 120),
    ("vivienda", False, None, 0), ("comercial", True, 29, 180), ("comercial", False, 10, 90), ("aparcamiento", None, None, 120)])
def test_resistencia_de_la_tabla_1_2(uso, bajo, h, ei):
    assert S._ei_t12(uso, S.Datos("vivienda", bajo, h))[0] == ei


def test_lo_que_falta_queda_pendiente():
    _s, _p, zs = S.propone([rect(0, 0, 5000, 4000), rect(6000, 0, 9000, 4000)], ["Sala de calderas", "Cuarto de bombas PCI"],
                           [], S.Datos())
    c, b = zona(zs, "calderas"), zona(zs, "bombas")
    assert c.nivel == "PENDIENTE" and c.resistencia == "PENDIENTE" and any("kW" in x for x in c.dudas)
    assert not b.ei and any("tabla 2.1" in x for x in b.dudas)
    c.dato = 150.0
    S.evalua(zs, _s, _p, S.Datos())
    assert (c.nivel, c.ei) == ("bajo", 90)


def test_maximo_del_sector_y_rociadores():
    for roc, sobra in ((False, True), (True, False)):
        _s, _p, zs = S.propone([rect(0, 0, 60000, 50000)], ["Oficina"], [], S.Datos("administrativo", False, 10.0, roc))
        assert any("pasa del máximo" in x for x in zs[0].dudas) is sobra


@pytest.mark.parametrize("t, uso", [("TRASTEROS", "trasteros"), ("Cuarto de contadores de agua", ""), ("R.I.T.I.", ""),
                                    ("RITI", "riti"), ("Vestíbulo de independencia", "vestibulo"), ("Vestíbulo", ""),
                                    ("Maquinaria ascensor", "maquinaria_ascensor"), ("Cuarto PCI", "bombas")])
def test_uso_por_rotulo(t, uso):
    assert S.uso_rotulo(t) == uso


def test_une_zonas_del_mismo_uso():
    _s, _p, zs = S.propone([rect(0, 0, 9000, 5000), rect(20000, 0, 29000, 5000)], ["Trastero 1", "Trastero 2"], [], VIVIENDAS)
    assert [z.nivel for z in zs] == ["", ""]
    zs = S.evalua(S.une(zs, {2: 1}), _s, _p, VIVIENDAS)
    assert len(zs) == 1 and zs[0].nivel == "bajo"
    _s, _p, zs = planta()
    with pytest.raises(ValueError):
        S.une(zs, {2: 1})


def test_limites_para_los_cruces_de_conductos():
    from redaire.core import fire
    s, _p, zs = planta()
    ls = S.limites(zs, s)
    t = zona(zs, "trasteros")
    comun = [x for x in ls if x.ei == 120 and {x.zona, x.otra} == {zona(zs, "aparcamiento").n, t.n}]
    assert sum(math.dist(x.a, x.b) for x in comun) == pytest.approx(20000, abs=600)       # una sola vez, no dos
    muros = [("sector", [x.a, x.b], 0.0, 3000.0, f"EI {x.ei}") for x in ls]
    cs = fire.crossings([("T1", "T1", (5000, 15000, 2500), (5000, 20800, 2500), "rect", 400, 300, "400×300")], muros, [])
    assert [c.rating for c in cs] == ["EI 120"]


def test_tabiques_de_un_nucleo_no_son_un_local():
    nucleo = rect(9800, 9800, 14200, 14200)
    dentro = [rect(10000, 10000, 11900, 14000), rect(12100, 10000, 14000, 14000)]
    s = S.salas_de([GARAJE, nucleo] + dentro)
    assert [x.malla for x in s] == [False, False, False, True] and len(S.locales(s)) == 3
    assert S.sala_en((12000, 12000), s) is None
    assert s[0].neta == pytest.approx(800 - 4.4 ** 2)
