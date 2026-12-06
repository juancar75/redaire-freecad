# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente garaje: caudales HS 3 / SI 3 y comprobaciones de 3.1.4.2."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import garage as g  # noqa: E402


def test_caudales():
    q, adm, _ = g.required_flow(g.FloorData("S-1", plazas=40, trasteros_m2=100, control_humo=False))
    assert q == 120 * 40 + 70 and adm is None
    q, adm, _ = g.required_flow(g.FloorData("S-1", plazas=40, trasteros_m2=100))
    assert q == 150 * 40 + 70 and adm == 120 * 40
    assert g.required_flow(g.FloorData("S-1"))[0] is None


def test_clasificacion_ventilador():
    assert g.fire_rating_ok("CHGT/4-400-6/-4 (400ºC/2h)") is True
    assert g.fire_rating_ok("F300 60") is True and g.fire_rating_ok("F200 120") is False
    assert g.fire_rating_ok("TD-1000/200 SILENT") is None


def test_planta():
    fd = g.FloorData("S-1", plazas=20, area_m2=550, altura_libre=2800)
    ext = [g.Opening(f"R-{i}", x, 0, 2500, "extraccion", 1800.0) for i, x in enumerate(range(0, 54000, 9000))]
    fans = [g.Fan("V-1", "A", "extraccion", 0, "CHGT/4-400 (400ºC/2h)")]
    rep = g.check_floor(fd, ext, fans, n_ext_networks=2, ceiling_z=2800)
    st = {c.item: c.state for c in rep.checks}
    assert st["Caudal de extracción"] == "CUMPLE"                 # 6 × 1800 m³/h = 3000 l/s = 150 × 20
    assert st["Aberturas de extracción"] == "CUMPLE" and st["Redes de conductos de extracción en la planta"] == "CUMPLE"
    assert st["Separación entre aberturas de extracción más próximas"] == "CUMPLE"
    assert st["Aberturas de extracción cerca del techo"] == "CUMPLE" and st["Ventilador V-1"] == "CUMPLE"
    assert st["Detección de CO"] == "PENDIENTE" and rep.ok is None
    # fallos: una sola red, aberturas a 12 m, bajas, ventilador sin clasificación y menos caudal
    ext2 = [g.Opening(f"R-{i}", x, 0, 1500, "extraccion", 1000.0) for i, x in enumerate(range(0, 72000, 12000))]
    rep2 = g.check_floor(fd, ext2, [g.Fan("V-2", "A", "extraccion", 0, "TD-1000/200 SILENT")], 1, 2800)
    st2 = {c.item: c.state for c in rep2.checks}
    assert st2["Caudal de extracción"] == "NO CUMPLE" and st2["Redes de conductos de extracción en la planta"] == "NO CUMPLE"
    assert st2["Separación entre aberturas de extracción más próximas"] == "NO CUMPLE"
    assert st2["Aberturas de extracción cerca del techo"] == "NO CUMPLE" and st2["Ventilador V-2"] == "PENDIENTE"
    assert rep2.ok is False


def test_criterios_como_en_los_planos():
    # Garaje de referencia A, sótano -1: 30 plazas, Su 1020,65 m², H 3,26 m → HS 12.960, SI 16.200, OCAS 23.291 m³/h
    fd = g.FloorData("S-1", plazas=30, area_m2=1020.65, altura_libre=3260)
    cs = {c.key: c for c in g.criteria(fd)}
    assert round(cs["CTE DB-HS"].q_ls * 3.6) == 12960 and round(cs["CTE DB-SI"].q_ls * 3.6) == 16200
    assert round(cs["OCAS"].q_ls * 3.6) == 23291 and round(cs["REBT"].q_ls * 3.6) == 15310
    assert cs["CTE DB-SI"].chosen                                  # auto con control de humo
    assert round(g.required_flow(fd)[0] * 3.6) == 16200
    fd.criterio = "máximo"
    assert round(g.required_flow(fd)[0] * 3.6) == 23291
    fd.criterio, fd.control_humo = "CTE DB-HS", False
    assert round(g.required_flow(fd)[0] * 3.6) == 12960
    fd.criterio, fd.control_humo = "CTE DB-HS", True               # con control de humo no baja del SI
    assert round(g.required_flow(fd)[0] * 3.6) == 16200
    # huecos de admisión natural, 4·q cm² (HS 3 tabla 4.1). Por defecto q = qv = 120 l/s·plaza (aportación):
    # 3.600 l/s → 14.400 cm² = 1,44 m²; el plano tiene 1,53 m² → CUMPLE
    assert abs(g.min_natural_area(fd) - 1.44) < 1e-9
    fd.huecos_adm_m2 = 1.53
    rep = g.check_floor(fd, [], [], 2, None)
    assert {c.item: c.state for c in rep.checks}["Huecos de admisión natural (superficie útil)"] == "CUMPLE"
    # q = lo extraído (16.200 m³/h = 4.500 l/s) → 18.000 cm² = 1,80 m² → NO CUMPLE
    fd.adm_natural = "extracción"
    assert abs(g.min_natural_area(fd) - 1.80) < 1e-9
    rep = g.check_floor(fd, [], [], 2, None)
    assert {c.item: c.state for c in rep.checks}["Huecos de admisión natural (superficie útil)"] == "NO CUMPLE"
    # Garaje de referencia B, sótano -2: 56 plazas → 2,69 m² (aportación) o 3,36 m² (extracción con humo)
    assert round(g.min_natural_area(g.FloorData("S-2", plazas=56)), 2) == 2.69
    assert round(g.min_natural_area(g.FloorData("S-2", plazas=56, adm_natural="extracción")), 2) == 3.36


def test_tabla41_rejillas_extraccion():
    """HS 3 tabla 4.1: cada rejilla de extracción ≥ 4·qve cm² y el total ≥ 4·qv.

    Ejemplo a mano (garaje de referencia): 30 plazas, control de humo → 18 rejillas de 900 m³/h (250 l/s).
    Funcionamiento HS 3: qv = 3.600 l/s; factor 3.600 / 4.500 = 0,8 → qve = 200 l/s → 800 cm².
    KOOLAIR 20-45-H 1000x200: Ak = media de q/vk de su ficha ≈ 915 cm² ≥ 800 → CUMPLE; total 18 × 915 =
    16.467 ≥ 14.400 cm². Con caudales reales (250 l/s → 1.000 cm²) NO CUMPLE."""
    from redaire.core.terminals import effective_area_cm2
    ak = effective_area_cm2("KOOLAIR 20-45-H", "1000x200")
    assert 900 < ak < 930
    fd = g.FloorData("S-1", plazas=30, area_m2=1020.65)
    ops = [g.Opening(f"R{i}", i * 4500.0, 0, 0, "extraccion", 900.0, "R1", ak) for i in range(18)]
    rep = g.check_floor(fd, ops, [], 2, None)
    st = {c.item: c for c in rep.checks}
    assert st["Área efectiva de cada rejilla de extracción"].ok is True
    assert "0.80" in st["Área efectiva de cada rejilla de extracción"].required
    assert st["Área efectiva total de extracción"].ok is True
    fd.adm_natural = "extracción"
    rep = g.check_floor(fd, ops, [], 2, None)
    assert {c.item: c.ok for c in rep.checks}["Área efectiva de cada rejilla de extracción"] is False
    ops[0].ak_cm2 = None                                   # rejilla manual: PENDIENTE, nunca supuesta
    fd.adm_natural = "aportación"
    rep = g.check_floor(fd, ops, [], 2, None)
    assert {c.item: c.ok for c in rep.checks}["Área efectiva de cada rejilla de extracción"] is None


def test_deteccion_co_ocas():
    """CO: 1 detector por cada 200 m² o fracción a 1,5-2 m (OCAS Madrid art. 19.4); Madrid: 50 ppm siempre.
    Ejemplo: 1.020,65 m² → 1.020,65 / 200 = 5,1 → 6 detectores."""
    fd = g.FloorData("S-1", plazas=30, area_m2=1020.65)
    st = {c.item: c for c in g.check_floor(fd, [], [], 2, None).checks}
    assert st["Detección de CO"].ok is None and "100 ppm" in st["Detección de CO"].required
    assert st["Detectores de CO por superficie"].ok is None and "≥ 6" in st["Detectores de CO por superficie"].required
    fd.detectores_co, fd.madrid = [1700.0] * 5, True
    st = {c.item: c for c in g.check_floor(fd, [], [], 2, None).checks}
    assert "50 ppm" in st["Detección de CO"].required
    assert st["Detectores de CO por superficie"].ok is False
    fd.detectores_co = [1700.0] * 5 + [2500.0]
    st = {c.item: c for c in g.check_floor(fd, [], [], 2, None).checks}
    assert st["Detectores de CO por superficie"].ok is True and st["Altura de los detectores de CO"].ok is False
    assert "GTREBT" in g.SRC_REBT and "0,60 m" in g.SRC_REBT    # origen del 15 m³/h·m² (acta CM 2004)
    assert "talleres" in g.SRC_OCAS                         # 7 ren/h: no es exigencia de la OCAS para garajes


def test_une100166_2025():
    """UNE 100166:2025 (voluntaria): ejemplo a mano, 30 plazas, Su 1.020,65 m², H 3,26 m.
    Salubridad 175 × 30 = 5.250 l/s; incendio 10 ren/h × 3.327 m³ = 9.243 l/s → manda 9.243 l/s (33.274 m³/h).
    18 rejillas de 900 m³/h = 4.500 l/s → NO CUMPLE; área de extracción 4 × 4.500 = 18.000 cm².
    Admisión natural (sin aportación mecánica): 8 × 4.500 = 36.000 cm² = 3,6 m²."""
    fd = g.FloorData("S-1", plazas=30, area_m2=1020.65, altura_libre=3260.0)
    ops = [g.Opening(f"R{i}", i * 4500.0, 0, 3000.0, "extraccion", 900.0, "R1", 915.0) for i in range(18)]
    fans = [g.Fan("EX-01", "R1", "extraccion", 8100.0, "", "F400 120"),
            g.Fan("EX-02", "R2", "extraccion", 8100.0, "", "F300 60")]
    nat = [g.NaturalOpening("AN1", 0, 0, 1.53)]
    ducts = [g.DuctInfo("R1", "extraccion", 7.5, 3.0)]
    une = {c.item: c for c in g.check_une100166(fd, ops, fans, ducts, nat, 3260.0)}
    q = une["Caudal de extracción, nivel máximo (UNE)"]
    assert "9243" in q.required and q.ok is False
    assert une["Extractores (UNE)"].ok is True                       # 2 iguales: con uno parado, 50 %
    assert une["Extractor EX-01 (UNE)"].ok is True and une["Extractor EX-02 (UNE)"].ok is False   # F400 90
    assert une["Área efectiva de aberturas de extracción (UNE)"].ok is False    # 16.470 < 18.000 cm²
    assert "36000" in une["Área efectiva de admisión natural (UNE)"].required
    assert une["Velocidad en conductos R1 (UNE)"].ok is False                   # 7,5 > 4 m/s
    une2 = {c.item: c for c in g.check_une100166(fd, ops, fans, ducts, nat, 3260.0, acoustic=True,
                                                 sprinklers=True)}
    assert une2["Velocidad en conductos R1 (UNE)"].ok is True and une2["Extractor EX-02 (UNE)"].ok is True


def test_separacion_y_voronoi():
    from redaire.core import garage as g
    others = [("R1", (0, 0, 0)), ("R2", (12000, 0, 0))]
    d, who = g.nearest_spacing((8000, 0), others)
    assert who == "R2" and d == 4000
    assert "✓" in g.spacing_hint((8000, 0), others)
    assert "más de 10 m" in g.spacing_hint((30000, 0), others)
    cells = g.voronoi_cells([(0, 0), (10000, 0)], (-5000, -5000, 15000, 5000))
    assert [round(g.polygon_area(c) / 1e6) for c in cells] == [100, 100]
    rep = g.zone_report([(0, 0), (10000, 0)], ["A", "B"], (-5000, -5000, 15000, 5000))
    assert rep[0][0] == "A" and abs(rep[0][2] - 7.07) < 0.01


def test_voronoi_recortado_a_zona_concava():
    from redaire.core import garage as g
    L = [(0, 0), (20000, 0), (20000, 10000), (10000, 10000), (10000, 20000), (0, 20000)]   # 300 m² en L
    rep = g.zone_report([(5000, 5000), (15000, 5000), (5000, 15000)], ["A", "B", "C"],
                        (-1000, -1000, 21000, 21000), [L])
    assert abs(sum(a for _, a, _ in rep) - 300) < 0.5
    assert all(abs(a - 100) < 0.5 for _, a, _ in rep)
    assert "esquinas" in g.zone_hint(0) and "m²" in g.zone_hint(4, 120.0)


def test_impulsor_inmerso_o_fuera_une():
    """UNE 100166 6.9: el ventilador de aportación necesita F400 90 solo si va inmerso en la zona de riesgo."""
    fd = g.FloorData("S-1", plazas=30, area_m2=1000.0)
    fuera = g.Fan("IMP-1", "ADM", "admision", 10000.0, "CVHT-12/12", "", inmerso=False)
    dentro = g.Fan("IMP-2", "ADM", "admision", 10000.0, "CVHT-12/12", "400ºC/2h", inmerso=True)
    une = {c.item: c for c in g.check_une100166(fd, [], [fuera, dentro])}
    assert une["Impulsor IMP-1 (UNE)"].ok is True and "fuera" in une["Impulsor IMP-1 (UNE)"].required
    assert "F400 90" in une["Impulsor IMP-2 (UNE)"].required


def test_ventilador_400_sirve_para_300():
    """Pedir 300 ºC/2h (CTE SI 3-8, F300 60) admite fichas de 400 ºC; pedir 400 no admite las de 300."""
    from redaire.core.equipment import _temp_ok
    assert _temp_ok("400ºC/2h", "300ºC/2h") and _temp_ok("300ºC/2h - 400ºC/2h", "400ºC/2h")
    assert not _temp_ok("300ºC/2h", "400ºC/2h")

