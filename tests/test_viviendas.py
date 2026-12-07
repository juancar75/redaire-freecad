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
    assert V.duct_section_cm2(33, "cubierta") == 49.5 and V.duct_section_cm2(33, "otro") is None
    assert not V.duct_ok(33, 80) and V.duct_ok(33, 80, "cubierta") and V.duct_ok(33, 1, "otro")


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


def test_como_la_justificacion_de_siber_4d_3b():
    """Justificación CTE HS 3 de Siber FV-25-0027 (vivienda de 4 dormitorios, 3 baños y cocina): aireadores 30 + 3×15 +
    45 = 120 m³/h y bocas 3×30 + 30 = 120 m³/h."""
    locs = [Local("Dp", "dormitorio_principal")] + [Local(f"D{i}", "dormitorio") for i in range(3)] + \
        [Local("Salón", "estar"), Local("Cocina", "cocina")] + [Local(f"B{i}", "bano") for i in range(3)]
    d = V.dwelling("A", locs)
    assert d.q_dry == 30 and d.q_total == 33
    sel, adm, ext, warns = V.select_dwelling(d, "Siber BE", "Siber EA", "EA M")
    assert adm == ext == 120 and not warns
    assert sel["Dp"][1].ref == "EA M 30 K" and sel["D0"][1].ref == "EA M 15 K" and sel["Salón"][1].ref == "EA M 45 K"
    assert all(sel[k][0].ref == "BE 30" for k in ("Cocina", "B0", "B1", "B2"))


def test_aireadores_suben_hasta_las_bocas():
    # 1 dormitorio: secos 8 + 6; bocas 2 × BE 30 = 60 > 50,4: los aireadores suben hasta ≥ 60
    d = V.dwelling("B", [Local("D", "dormitorio_principal"), Local("E", "estar"), Local("C", "cocina"),
                         Local("B", "bano")])
    sel, adm, ext, warns = V.select_dwelling(d, "Siber BE", "Siber EA", "EA M")
    assert ext == 60 and adm >= 60 and not warns


def test_higro_multifabricante():
    """Higrorregulable por DIT: Aldes 556R/18 tabla V y Siber 597R/23 tabla VI (3 habitaciones, 2 baños)."""
    assert {"Aldes higrorregulable (DIT 556R/18)", "Siber higrorregulable (DIT 597R/23)"} <= set(V.higro_systems())
    locs = [Local("Dp", "dormitorio_principal"), Local("D1", "dormitorio"), Local("D2", "dormitorio"),
            Local("Salón", "estar"), Local("Cocina", "cocina"), Local("B1", "bano"), Local("B2", "bano"),
            Local("Aseo", "aseo")]
    d = V.dwelling("A", locs)
    sel, ext, warns = V.select_higro(d, "Aldes higrorregulable (DIT 556R/18)", "D")
    assert not warns and sel["Cocina"].ref == "C13" and sel["B1"].ref == "B13" and sel["Aseo"].ref == "W13"
    assert (sel["Salón"].n, sel["Dp"].n) == (2, 1) and sel["Cocina"].q_max == 44
    assert ext == 44 + 36 + 36 + 23
    sel, ext, warns = V.select_higro(d, "Siber higrorregulable (DIT 597R/23)", "E")
    assert sel["Cocina"].ref == "BH 15/75" and sel["B2"].ref == "BH 5/45" and not warns
    # 3 habitaciones y 1 baño: ninguno de los dos DIT lo recoge
    d1 = V.dwelling("B", locs[:5] + [Local("B1", "bano")])
    _s, _e, warns = V.select_higro(d1, "Aldes higrorregulable (DIT 556R/18)", "C")
    assert warns and "PENDIENTE" in warns[0]


def test_condiciones_de_obra_guia():
    """3.1.1-1 e) y f), 3.1.1-2, 3.1.1-3 y 4.4 (DB-HS con comentarios, 2025); -1 = sin indicar → PENDIENTE."""
    from redaire.core import viviendas as V
    assert V.room_works("dormitorio", 10.0)[0] == "PENDIENTE"
    assert V.room_works("dormitorio", 10.0, 1800, 1.0)[0] == "NO CUMPLE"          # «mayor que 1,80 m»
    assert V.room_works("dormitorio", 10.0, 1810, 0.5)[0] == "CUMPLE"            # 0,5 ≥ 10/20
    assert V.room_works("estar", 20.0, 2000, 0.9)[0] == "NO CUMPLE"              # 0,9 < 1,0
    assert V.room_works("cocina", 8.0, -1, 0)[0] == "NO CUMPLE"                  # 3.1.1-2 sin ventana
    assert V.room_works("bano", 4.0)[0] == "CUMPLE"                              # baño interior: no exige ventana
    assert V.room_works("bano", 4.0, -1, 0.1)[0] == "NO CUMPLE"                  # con ventana: 4.4
    assert V.room_works("bano", 4.0, compart=V.COMPART[2])[0] == "NO CUMPLE"
    st, notes = V.room_works("aseo", 3.0, compart=V.COMPART[1])
    assert st == "CUMPLE" and "aberturas de paso" in notes[0]
    assert V.kitchen_duct_check(V.KITCHEN_DUCT[0], True)[0] == "PENDIENTE"
    assert V.kitchen_duct_check(V.KITCHEN_DUCT[0], False)[0] == "CUMPLE"
    assert V.kitchen_duct_check(V.KITCHEN_DUCT[3], True)[0] == "NO CUMPLE"
    assert V.kitchen_duct_check(V.KITCHEN_DUCT[2], True)[0] == "CUMPLE"
