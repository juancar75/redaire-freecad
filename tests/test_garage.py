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
    # huecos de admisión natural (HS 3 tabla 4.1, 4·q cm² con q en l/s = lo extraído, por equilibrado):
    # con control de humo entra lo extraído, 16.200 m³/h = 4.500 l/s → 4 × 4.500 = 18.000 cm² = 1,80 m².
    # El plano de referencia (1,53 m²) se hizo con 120 l/s·plaza (12.960 m³/h → 1,44 m²): ahora NO CUMPLE.
    assert abs(g.min_natural_area(fd) - 1.80) < 1e-9
    fd.huecos_adm_m2 = 1.53
    rep = g.check_floor(fd, [], [], 2, None)
    assert {c.item: c.state for c in rep.checks}["Huecos de admisión natural (superficie útil)"] == "NO CUMPLE"
    fd.control_humo = False                                         # sin control de humo: qv = 120 l/s·plaza
    assert abs(g.min_natural_area(fd) - 1.44) < 1e-9
    rep = g.check_floor(fd, [], [], 2, None)
    assert {c.item: c.state for c in rep.checks}["Huecos de admisión natural (superficie útil)"] == "CUMPLE"
    # Garaje de referencia B, sótano -2: 56 plazas, control de humo → 8.400 l/s → 3,36 m² (con 120: 2,69)
    assert round(g.min_natural_area(g.FloorData("S-2", plazas=56)), 2) == 3.36
    assert round(g.min_natural_area(g.FloorData("S-2", plazas=56, control_humo=False)), 2) == 2.69
