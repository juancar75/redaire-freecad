# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventilación de viviendas, CTE DB-HS 3 (core/viviendas.py), con ejemplos resueltos a mano."""
from redaire.core import viviendas as V
from redaire.core.viviendas import Local


def _v3():
    return [Local("D1", "dormitorio_principal"), Local("D2", "dormitorio"), Local("D3", "dormitorio"),
            Local("Salón", "estar"), Local("Cocina", "cocina"), Local("Baño", "bano"), Local("Aseo", "aseo")]


def test_tabla_21_filas():
    assert V.row(0) == V.row(1) == (8, 0, 6, 12, 6)
    assert V.row(2) == (8, 4, 8, 24, 7)
    assert V.row(5) == (8, 4, 10, 33, 8)


def test_vivienda_3_dormitorios_manda_la_extraccion():
    # secos: 8 + 4 + 4 + 10 = 26 l/s; húmedos: máx(33, 3·8 = 24) = 33 → admisión sube 33/26
    d = V.dwelling("A", _v3())
    assert d.n_dorm == 3 and d.q_dry == 26 and d.q_wet_min == 33 and d.q_total == 33
    by = {x.name: x for x in d.locales}
    assert by["D1"].q_adm == round(8 * 33 / 26, 1) == 10.2
    assert by["Cocina"].q_ext == 11.0 and by["Baño"].q_ext == 11.0     # 33 / 3
    assert by["Cocina"].ext_cm2 == 44 and by["D1"].adm_cm2 == round(4 * 10.2)
    assert by["D2"].paso_cm2 == 70                                       # 8·5,1 = 41 < 70
    assert by["Cocina"].paso_cm2 == 88                                   # 8·11
    assert d.q_cocina == 50 and V.SRC_EQ in d.sources


def test_vivienda_1_dormitorio_mandan_los_secos():
    # secos 8 + 6 = 14; húmedos máx(12, 2·6) = 12 → total 14; extracción 7 + 7
    d = V.dwelling("B", [Local("D", "dormitorio"), Local("Estar", "estar"), Local("Coc", "cocina"),
                         Local("B", "bano")])
    assert d.q_total == 14
    assert [x.q_ext for x in d.locales if x.q_ext] == [7.0, 7.0]
    assert d.locales[0].q_adm == 8 and "principal" in d.locales[0].notes[0]


def test_dormitorios_que_dice_el_tecnico():
    d = V.dwelling("C", _v3(), n_dorm=2)
    assert d.q_wet_min == 24


def test_seccion_conducto_422():
    assert V.duct_section_cm2(33) == 82.5
    assert V.duct_section_cm2(33, next_to_habitable=False) == 49.5
    assert not V.duct_ok(33, 80) and V.duct_ok(33, 80, next_to_habitable=False)


def test_avisos():
    d = V.dwelling("D", [Local("D", "dormitorio")])
    assert any("húmedos" in w for w in d.warnings)


def test_catalogos_siber_y_sp():
    assert "Siber BE" in V.families("boca_extraccion") and "S&P ALIZE BAR" in V.families("boca_extraccion")
    assert V.select("Siber BE", 11.0)["ref"] == "BE 45"          # 11 l/s = 39,6 m³/h
    assert V.select("S&P ALIZE BAR", 8.0)["ref"] == "BARP 30"     # 28,8 m³/h
    assert V.select("Siber BE", 50.0) is None                     # 180 m³/h: no hay
    m, n = V.select_aireadores("Siber EA", 20.0, "EA M")          # 72 m³/h → 2 × EA M 45
    assert (m["ref"], n) == ("EA M 45 K", 2)
    assert V.balance_check(60, 90) and not V.balance_check(90, 90)
