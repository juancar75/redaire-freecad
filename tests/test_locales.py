# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventilación de zonas comunes: caudales del CTE DB-HS 3, riesgo especial del DB-SI y comprobación."""
import pytest

from redaire.core import locales as L


def test_basuras_hs3_tabla_22_y_admision():
    n = L.requirement(L.Room("Basuras", "basuras", area=12.0))
    assert n.q_m3h == pytest.approx(10 * 12 * 3.6)            # 10 l/s·m²
    assert n.adm_cm2 == pytest.approx(4 * 120)                  # tabla 4.1: 4·q
    assert "tabla 2.2" in n.cte and "3.1.2" in n.cte
    assert n.fire.level == "bajo" and n.fire.walls == "EI 90"   # 5 < S ≤ 15


def test_trasteros_y_su_riesgo():
    n = L.requirement(L.Room("Trasteros", "trasteros", area=120.0))
    assert n.q_m3h == pytest.approx(0.7 * 120 * 3.6)
    assert "3.1.3" in n.cte
    assert n.fire.level == "medio" and n.fire.vestibule
    assert L.fire_risk(L.Room("t", "trasteros", area=40)).level == ""


@pytest.mark.parametrize("area,level", [(5, ""), (15, "bajo"), (16, "medio"), (31, "alto")])
def test_umbrales_basuras(area, level):
    assert L.fire_risk(L.Room("b", "basuras", area=area)).level == level


def test_ct_en_aceite_y_seco():
    f = L.fire_risk(L.Room("CT", "ct", kva=630, n_trafos=2))
    assert f.level == "bajo"                                     # 630 por trafo, 1260 en total
    assert L.fire_risk(L.Room("CT", "ct", kva=800, n_trafos=2)).level == "medio"
    assert L.fire_risk(L.Room("CT", "ct", kva=1000, n_trafos=3)).level == "medio"  # 3000 kVA total
    assert L.fire_risk(L.Room("CT", "ct", kva=1250)).level == "alto"
    assert L.fire_risk(L.Room("CT", "ct", kva=1250, trafo_kind="seco")).level == "bajo"


def test_ct_perdidas_548_y_caudal():
    p0, pk, _ = L.trafo_losses(1600, "aceite", 2)
    assert (p0, pk) == (1080, 12000)
    n = L.requirement(L.Room("CT", "ct", kva=630))
    assert n.heat_w == pytest.approx(540 + 4600)
    assert n.q_m3h == pytest.approx(5140 / (1.2 * 1005 * 15) * 3600)
    assert "RITE" in n.cte                                       # HS 3, 1.1: fuera de la tabla 2.2


def test_sin_salas_de_calderas():
    assert "calderas" not in L.TYPES                               # no son de este ambiente


def test_en_todo_caso_y_no_listados():
    for k in ("cgbt", "contadores", "grupo"):
        assert L.fire_risk(L.Room("x", k)).level == "bajo"
    for k in ("riti", "bombas"):
        assert not L.fire_risk(L.Room("x", k)).special


def test_comprobar_basuras_conducto_compartido_y_compuertas():
    r = L.Room("Basuras", "basuras", area=20.0)               # medio: EI 120
    c = L.check("Basuras", r, q_ext=800, adm_cm2=1000, n_ext=1, n_adm=1, shared_duct=True,
                crossings=2, dampers=1, has_fan=True)
    st = {i[0]: i[1] for i in c.items}
    assert st["Extracción"] == "CUMPLE"                         # 720 m³/h exigidos
    assert st["Conducto de extracción exclusivo"] == "NO CUMPLE"
    assert st["Paso de conductos por paredes EI"] == "NO CUMPLE"
    assert st["Ruido del extractor"] == "NOTA"
    assert c.status == "NO CUMPLE"
    ok = L.check("Basuras", r, 800, 1000, n_ext=1, n_adm=1, crossings=1, dampers=1, has_fan=True)
    assert ok.status == "CUMPLE"


def test_notas_no_cambian_el_resultado():
    c = L.check("Trasteros", L.Room("T", "trasteros", area=60.0), 0, 0)
    assert c.status == "PENDIENTE"
    assert any(i[1] == "NOTA" and "3.1.3" in i[2] for i in c.items)


def test_grupo_electrogeno_radiador_mas_combustion():
    n = L.requirement(L.Room("GE", "grupo", air_m3h=9000, comb_m3h=600))
    assert n.q_m3h == pytest.approx(9600) and "radiador" in n.how and "combustión" in n.how
    assert any("gases de escape" in x for x in n.notes)
    n = L.requirement(L.Room("GE", "grupo", heat_w=12000, comb_m3h=600))           # radiador remoto
    assert n.q_m3h == pytest.approx(12000 / (1.2 * 1005 * 10) * 3600 + 600)
    n = L.requirement(L.Room("GE", "grupo", air_m3h=9000))
    assert n.q_m3h is None and "aire de combustión" in n.notes[-1]
    assert L.fire_risk(L.Room("GE", "grupo")).level == "bajo"


def test_ct_con_proyecto_tipo_de_la_compania():
    """i-DE MT 2.11.03 6.1.4: 630 kVA a 24 kV, 7,496 kW y H 2,2 m → unos 0,91 m² por rejilla (ejemplo de la norma)."""
    r = L.Room("CT", "ct", kva=630, natural=True, company="i-DE", losses_kw=7.496, h_grilles=2.2)
    n = L.requirement(r)
    assert n.grille_m2 == pytest.approx(0.91, abs=0.01)
    assert any("MT 2.11.03" in s for s in n.sources)
    n = L.requirement(L.Room("CT", "ct", kva=630, company="i-DE"))
    assert any("pide ventilación natural" in x for x in n.notes)
    assert any(s.startswith("UFD") for s in L.requirement(L.Room("CT", "ct", kva=630, company="UFD")).sources)
