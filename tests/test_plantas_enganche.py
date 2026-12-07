# SPDX-License-Identifier: GPL-3.0-or-later
"""En un garaje de varios sótanos, el trazado de un sótano no se engancha a lo del de encima (mismo sitio en
planta): bocas, extremos y tramos de otra planta no cuentan; un montante que llega a la planta sí."""
from redaire.core.plantas import level_of, same_level
from redaire.core.route import Route

COTAS = [-6400.0, -3200.0]          # Sótano 2, Sótano 1


def test_misma_planta():
    assert level_of(COTAS, -3600.0) == 0 and level_of(COTAS, -400.0) == 1 and level_of(COTAS, -7000.0) == -1
    assert same_level(COTAS, -3600.0, -4700.0) and not same_level(COTAS, -3600.0, -400.0)
    assert same_level([], -3600.0, -400.0)              # sin plantas, todo vale


def test_no_se_engancha_al_extractor_del_sotano_de_encima():
    boca_s1 = ((500.0, 7500.0, -400.0), (1.0, 0.0, 0.0))     # extractor del sótano 1
    conducto_s1 = ((500.0, 7500.0, -400.0), (37000.0, 7500.0, -400.0))
    r = Route(-3600.0, [conducto_s1], ports=[boca_s1], levels=COTAS)
    s = r.snap((520.0, 7510.0, 0.0), tol=100.0)
    assert s.kind == "libre" and abs(s.point[2] + 3600.0) < 1e-6
    s = r.snap((10000.0, 7520.0, 0.0), tol=100.0)
    assert s.kind == "libre"                             # tampoco al interior de su conducto
    # sin plantas (proyecto antiguo), como antes: se engancha a la boca
    assert Route(-3600.0, [conducto_s1], ports=[boca_s1]).snap((520.0, 7510.0, 0.0), tol=100.0).kind == "boca"


def test_si_a_su_planta_y_al_montante_que_llega():
    boca_s2 = ((500.0, 7500.0, -3600.0), (1.0, 0.0, 0.0))
    montante = ((20000.0, 5000.0, -400.0), (20000.0, 5000.0, -3600.0))
    r = Route(-3600.0, [montante], ports=[boca_s2], levels=COTAS)
    assert r.snap((520.0, 7510.0, 0.0), tol=100.0).kind == "boca"
    assert r.snap((20010.0, 5010.0, 0.0), tol=100.0).kind == "extremo"
