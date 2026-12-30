# SPDX-License-Identifier: GPL-3.0-or-later
"""Trazar un local diciendo por dónde va (core/trazar_local.py). Local inventado."""
import math

import pytest

from redaire.core import trazar_local as TL

SALA = [(0, 0), (20000, 0), (20000, 14000), (0, 14000)]
OTROS = {"Pesas": [(20200, 0), (30000, 0), (30000, 14000), (20200, 14000)],
         "Cardio": [(-9000, 0), (-200, 0), (-200, 14000), (-9000, 14000)]}
PS = TL.paredes(SALA, OTROS, [((3000, 0), (6000, 0))])


def redes(dz=0.0):
    e, o = TL.buscar_pared("Pesas", PS), TL.buscar_pared("Cardio", PS)
    return {"impulsion": {"pared": e, "q": 2500.0, "boca": (10500, 12000, 3800 + dz), "sentido": (0, -1)},
            "retorno": {"pared": o, "q": 2500.0, "boca": (9500, 12000, 3800 + dz), "sentido": (0, -1)}}


def test_paredes_por_su_nombre():
    assert TL.buscar_pared("la pared de Pesas", PS).lado == "este"
    assert TL.buscar_pared("oeste", PS).vecinos == ("Cardio",)
    assert TL.buscar_pared("la de las ventanas", PS).lado == "sur"
    assert TL.buscar_pared("fachada norte", PS).lado == "norte"
    assert "3,0 m de ventana" in TL.buscar_pared("sur", PS).texto
    assert TL.de_enfrente(TL.buscar_pared("Pesas", PS), PS).lado == "oeste"


@pytest.mark.parametrize("dicho", ["", "Boxeo", "fachada", "pared 9"])
def test_lo_que_no_se_sabe_se_pregunta(dicho):
    with pytest.raises(TL.Duda) as e:
        TL.buscar_pared(dicho, PS)
    assert "lado" in str(e.value)                         # la pregunta lleva las opciones


def test_dos_lados_con_el_mismo_vecino_se_toma_el_de_enfrente():
    ps = [TL.Pared(1, (0, 0), (8000, 0), "sur", ("Cardio",)), TL.Pared(2, (0, 9000), (0, 0), "oeste", ("Cardio",)),
          TL.Pared(3, (8000, 0), (8000, 9000), "este", ("Pesas",))]
    with pytest.raises(TL.Duda):
        TL.buscar_pared("Cardio", ps)
    assert TL.buscar_pared("Cardio", ps, ps[2]).lado == "oeste"


def test_ventilacion_por_el_perimetro():
    r = redes()
    tr = TL.ventilacion(SALA, r, 3800.0)
    imp, ret = ([x for x in tr.rejillas if x.circuito == c] for c in ("impulsion", "retorno"))
    assert len(imp) == 6 and len(ret) == 4                # 2.500 m³/h a unos 450 y 650 m³/h por rejilla
    assert abs(sum(x.q for x in imp) - 2500) < 1 and tr.cruces == 0
    assert all(x.eje[0] > 19000 and x.hacia == (-1, 0) and x.boca[0] < x.eje[0] for x in imp)      # soplan hacia dentro
    assert all(x.eje[0] < 1000 and x.hacia[0] == 1 for x in ret)
    assert not TL.comprobar(tr, SALA) and any("HIPÓTESIS" in s for s in tr.supuestos)
    # el conducto sigue pasada la última rejilla y acaba en tapa
    fin = min(b[1] for c, _a, b, _k in tr.tramos if c == "impulsion")
    assert min(x.eje[1] for x in imp) - fin >= 200


def test_cambio_de_cota_inclinado_en_la_direccion_de_la_boca():
    tr = TL.ventilacion(SALA, redes(dz=700.0), 3800.0)
    ab = [(a, b) for c, a, b, _k in tr.tramos if c == "impulsion" and abs(a[2] - b[2]) > 1]
    assert len(ab) == 1
    (a, b), = ab
    assert math.isclose(abs(a[2] - b[2]), math.dist(a[:2], b[:2])) and a[0] == b[0]      # 45°, sin vertical


def test_unos_milimetros_no_son_un_cambio_de_cota():
    tr = TL.ventilacion(SALA, redes(dz=-5.0), 3800.0)
    assert all(abs(a[2] - b[2]) < 1e-6 for _c, a, b, _k in tr.tramos)


def test_clima_del_centro_a_las_paredes():
    tr = TL.clima(SALA, 4000.0, (0 + 300, 7000, 3500), (1, 0), 3500.0)
    assert len(tr.rejillas) == 6 and all(abs(r.eje[1] - 7000) < 1 and r.clima for r in tr.rejillas)
    assert {r.hacia[1] for r in tr.rejillas} == {1, -1}
