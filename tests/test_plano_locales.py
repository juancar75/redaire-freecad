# SPDX-License-Identifier: GPL-3.0-or-later
"""Leer todos los locales de un plano, también las salas abiertas entre sí (core/plano_locales.py). Plano inventado."""
import math

import pytest

from redaire.core import arq, gimnasio
from redaire.core import plano_locales as PL


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


#: nave de 30 x 12 m con un tabique de 100 mm en x = 18 m al que le falta un paso de 4 m
NAVE = [rect(0, 0, 30000, 12000), rect(17950, 0, 18050, 5000), rect(17950, 9000, 18050, 12000)]


def test_salas_abiertas_se_cierran_por_el_paso():
    rs = PL.recintos(NAVE)
    assert [round(r.area_m2, 1) for r in rs] == [215.6, 143.6]      # 17,95 x 8 + 18 x 4: el paso, por el eje del tabique
    assert [r.n for r in rs] == [1, 2]                    # de izquierda a derecha
    assert all(len(r.abiertos) == 1 and abs(math.dist(*r.abiertos[0]) - 4000) < 1 for r in rs)
    assert all(arq.point_in_polygon(r.centro, r.contorno) for r in rs)


def test_un_paso_mas_ancho_que_el_pedido_no_se_cierra():
    assert len(PL.recintos(NAVE, hueco=3000)) == 1
    assert len(PL.recintos(NAVE, hueco=0)) == 1


def test_los_pilares_no_parten_la_sala():
    pilares = [rect(x, 6000, x + 400, 6300) for x in (4000, 8000, 12000)]
    assert len(PL.recintos(NAVE + pilares)) == 2


def test_limpia_quita_pilares_y_deja_los_quiebros():
    con_pilar = [(0, 0), (4000, 0), (4000, 300), (4400, 300), (4400, 0), (10000, 0), (10000, 7700), (9600, 7700),
                 (9600, 8000), (0, 8000)]
    assert sorted((round(x), round(y)) for x, y in PL.limpia(con_pilar)) == [(0, 0), (0, 8000), (10000, 0), (10000, 8000)]
    en_l = [(0, 0), (10000, 0), (10000, 4000), (5000, 4000), (5000, 8000), (0, 8000)]
    assert len(PL.limpia(en_l)) == len(PL.alisa(en_l)) == 6


def test_alisa_lleva_la_pared_a_la_linea_que_mas_entra():
    p = PL.alisa([(0, 0), (10000, 0), (10000, 4000), (9700, 4000), (9700, 8000), (0, 8000)])
    assert sorted((round(x), round(y)) for x, y in p) == [(0, 0), (0, 8000), (9700, 0), (9700, 8000)]


def test_nombre_y_ventanas():
    T = type("T", (), {})
    textos = []
    for s, pos, h, c in (("Sala A", (5000, 5000), 300, "ROTULOS"), ("120,50 m2", (5000, 4500), 400, "ROTULOS"),
                         ("3.20", (6000, 5000), 900, "COTAS"), ("Banco", (7000, 5000), 800, "0")):
        t = T()
        t.text, t.pos, t.height, t.layer = s, pos, h, c
        textos.append(t)
    r = PL.recintos(NAVE)[0]
    assert PL.nombre_en(r.contorno, textos, {"ROTULOS": "textos", "COTAS": "cotas"}) == "Sala A"
    assert PL.nombre_en(PL.recintos(NAVE)[1].contorno, textos) == ""
    v = PL.ventanas_en(r.contorno, [rect(3000, -200, 6000, 0)])
    assert len(v) == 1 and abs(math.dist(*v[0]) - 3000) < 1


def test_vigas_por_parejas_de_lineas():
    ls = [[(x + d, 0), (x + d, 12000)] for x in (5000, 10000, 15000) for d in (0, 200)] + [[(0, 6000), (30000, 6000)]]
    vs = PL.vigas(ls)
    assert len(vs) == 3 and all(abs(v.ancho - 200) < 1 and abs(v.largo - 12000) < 1 for v in vs)
    assert sorted(round(v.a[0]) for v in vs) == [5100, 10100, 15100]


@pytest.mark.parametrize("capa, rol", [("ARQ_CERCHAS", "vigas"), ("E-VIGAS", "vigas"), ("PILARES", "estructura")])
def test_capas_de_vigas(capa, rol):
    assert arq.role_by_name(capa) == rol
    assert "vigas" not in arq.BOUNDARY                    # una viga no cierra un local


def test_sala_por_el_rotulo():
    assert gimnasio.sala_del_rotulo("HYBRID TRAINING") == "funcional"
    assert gimnasio.sala_del_rotulo("Vestuario masculino") == "vestuario"
    assert gimnasio.sala_del_rotulo("Sala 3") == ""
