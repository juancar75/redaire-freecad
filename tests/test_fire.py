# SPDX-License-Identifier: GPL-3.0-or-later
"""Sectorización: compuertas cortafuegos en los cruces con muros de sector y forjados (CTE DB-SI SI 1-3)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import fire  # noqa: E402


def test_capas_y_resistencia():
    assert fire.is_sector_layer("A-SECTOR EI90") and fire.is_sector_layer("RF-120")
    assert not fire.is_sector_layer("TABIQUES") and fire.is_sector_layer("X", ["X"])
    assert fire.rating_of("SECTOR EI90") == "EI 90" and fire.rating_of("RF-120") == "EI 120"
    assert fire.rating_of("SECTOR", "EI 60") == "EI 60" and fire.rating_of("SECTOR") == "PENDIENTE"


def test_cruces_muro_forjado_y_seccion_pequena():
    ducts = [("Red T1", ("n", ("seg", "T1")), (0, 0, 2800), (10000, 0, 2800), "rectangular", 400, 300, "400x300"),
             ("Red T2", ("n", ("seg", "T2")), (5000, 5000, 1000), (5000, 5000, 6000), "circular", 250, 0, "Ø250"),
             ("Red T3", ("n", ("seg", "T3")), (0, 1000, 2800), (10000, 1000, 2800), "circular", 75, 0, "Ø75")]
    walls = [("SECTOR EI90", [(6000, -2000), (6000, 2000)], 0.0, 3200.0, "")]
    slabs = [("Planta 1", 3200.0, "EI 60")]
    cs = fire.crossings(ducts, walls, slabs)
    assert [(c.duct, c.kind, c.rating) for c in cs] == [("Red T1", "muro", "EI 90"), ("Red T2", "forjado", "EI 60")]
    assert cs[0].point[:2] == (6000.0, 0.0) and cs[1].point[2] == 3200.0
    assert "EI 90 (i↔o)" in cs[0].damper
    # Ø75 = 44 cm² ≤ 50 cm²: excluida aunque cruce el muro
    assert not any(c.duct == "Red T3" for c in cs)
