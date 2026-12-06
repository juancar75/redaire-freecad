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


def test_sala_de_reuniones_y_gimnasio_por_ocupacion_con_recuperador():
    # reuniones: IDA 2, 12,5 l/s·persona; sin ocupación, DB-SI 1 m²/persona
    r = L.Room("Sala", "reuniones", area=40.0, height=3.0)
    n = L.requirement(r)
    assert n.people == 40 and n.q_m3h == pytest.approx(40 * 12.5 * 3.6)          # 1800 m³/h
    assert n.supply_m3h == n.q_m3h and n.adm_cm2 is None
    assert any("obligatorio" in x for x in n.notes) and "RITE IT 1.1.4.2" in n.cte
    # con la ocupación del proyecto
    r.people = 15
    n = L.requirement(r)
    assert n.q_m3h == pytest.approx(15 * 12.5 * 3.6) and any("no obliga" in x for x in n.notes)   # 675 m³/h
    # gimnasio: IDA 3, 8 l/s·persona; con aparatos 5 m²/persona
    g = L.requirement(L.Room("Gym", "gimnasio", area=101.0))
    assert g.people == 21 and g.q_m3h == pytest.approx(21 * 8 * 3.6)
    assert L.fire_risk(L.Room("Gym", "gimnasio", area=101.0)).level == ""
    # comprobación: impulsión del recuperador en vez de rejilla de admisión
    c = L.check("Gym", L.Room("Gym", "gimnasio", area=101.0), 610, 0.0, n_ext=2, q_sup=610, n_sup=2)
    st = {i[0]: i[1] for i in c.items}
    assert st["Extracción"] == "CUMPLE" and st["Impulsión (recuperador)"] == "CUMPLE"
    assert "Admisión de aire" not in st and c.status == "CUMPLE"
    c = L.check("Gym", L.Room("Gym", "gimnasio", area=101.0), 610, 0.0, n_ext=2)
    assert {i[0]: i[1] for i in c.items}["Impulsión (recuperador)"] == "PENDIENTE"


def test_umbral_de_recuperacion_rd_178_2021():
    from redaire.core import equipment as eq
    assert eq.RITE_RECOVERY_Q == pytest.approx(1008.0) and L.RECOVERY_Q == pytest.approx(1008.0)


def test_grupo_de_presion_de_agua_fria():
    # sin datos: 2 ren/h del volumen (criterio RedAire)
    r = L.Room("GP", "presion_af", area=10.0, height=2.5)
    n = L.requirement(r)
    assert n.q_m3h == pytest.approx(50.0) and "HS 4" in n.sources[0]
    # con la potencia de las bombas: 10 % en calor a ΔT 10 K, si da más que 2 ren/h
    r.power_kw = 15.0
    n = L.requirement(r)
    assert n.heat_w == pytest.approx(1500.0)
    assert n.q_m3h == pytest.approx(1500 / (1.2 * 1005 * 10) * 3600)              # ≈ 448 m³/h
    # con el calor de la ficha manda ese
    r.heat_w = 600.0
    assert L.requirement(r).q_m3h == pytest.approx(600 / (1.2 * 1005 * 10) * 3600)
    assert L.fire_risk(r).level == ""


def test_sala_de_acs_alimentada_con_agua():
    r = L.Room("ACS", "acs", area=20.0, height=3.0, power_kw=50.0)
    n = L.requirement(r)
    assert n.q_m3h == pytest.approx(120.0)                                        # 2 ren/h × 60 m³
    assert L.fire_risk(r).level == "" and any("no es sala de máquinas" in x for x in n.notes)
    assert L.fire_risk(L.Room("ACS", "acs")).level == "PENDIENTE"
    r.power_kw, r.heat_w = 120.0, 2000.0
    n = L.requirement(r)
    assert n.q_m3h == pytest.approx(2000 / (1.2 * 1005 * 10) * 3600)
    assert L.fire_risk(r).level == "bajo" and L.fire_risk(r).walls == "EI 90"
    assert not any("378" in x for x in n.sources + n.notes)                       # sin refrigerante: no es sala frigorífica


def test_sala_de_maquinas_de_acs_rite_1_3_4_1_2_7():
    r = L.Room("ACS", "acs", area=20.0, height=3.0, power_kw=120.0, heat_w=500.0)
    n = L.requirement(r)
    assert n.q_m3h == pytest.approx(1.8 * 120 + 10 * 20)                         # forzada: 1,8·PN + 10·A
    assert any("1.3.4.1.2.7" in x for x in n.sources) and any("50 cm" in x for x in n.notes)
    r.natural = True
    need, how, src = L.natural_openings_need(r)
    assert need >= 5.0 * 120 / 2 and "5 cm²/kW" in how
