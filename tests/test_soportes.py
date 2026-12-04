# SPDX-License-Identifier: GPL-3.0-or-later
"""Soportes: SMACNA DCS 2005 (5-1M, 5-3M, 5-4M) y comprobaciones UNE-EN 12236."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from redaire.core import fabrication as fab  # noqa: E402
from redaire.core import load_config, solve  # noqa: E402
from test_core import _rect_side_grilles  # noqa: E402


def test_tables_against_book():
    """Valores leídos sobre la imagen de las págs. 5.8 y 5.12 de la DCS 2005."""
    assert fab.T5_1M[0][1][0] == ("25.4x0.85", 3.4)
    assert fab.T5_1M[3][1] == (("38.1x1.61", 12.7), ("25.4x1.61", 9.5), ("25.4x1.31", 9.5), ("25.4x1.00", 6.4))
    assert fab.T5_1M[5][1][0] == (None, 12.7)                      # «Not Given»
    assert fab.T5_1M_ROD_KG[9.5] == 308 and fab.T5_1M_STRAP_KG["38.1x1.61"] == 500
    row = dict(fab.T5_3M)
    assert row[900][:4] == (27, 59, 72, 154) and row[2130][-1] == 4119 and row[3660][12] == 1098
    assert fab.T5_3M_KG_M["K"] == 6.10 and fab.T5_3M_IX_CM4["M"] == 125


def test_rect_hanger_selection_and_column():
    i = fab.rect_hangers(600, 300, 4.0, 0.7)                      # P/2 = 900 → fila 1830, columna 3 m
    assert (i["n"], i["spacing"], i["strap"], i["rod"]) == (2, 3.0, "25.4x1.31", 9.5)
    i2 = fab.rect_hangers(600, 300, 4.0, 0.7, spacing=2.0)        # 2,0 m → columna de 2,2 m
    assert (i2["n"], i2["strap"], i2["rod"]) == (2, "25.4x1.00", 6.4)
    assert i["trapeze_key"] == "C" and "carril" in i["strut"]
    big = fab.rect_hangers(3500, 1500, 6.0, 1.2)                  # P/2 = 5000
    assert "análisis especial" in big["note"] and big["trapeze"] is None


def test_en12236_checks():
    c = fab.en12236_checks(100.0, 2, 6.4)
    assert c["per_point_kg"] == 50 and c["anchor_kg"] == 150 and c["ok"]        # ×3 al anclaje
    bad = fab.en12236_checks(200.0, 2, 3.4)                                       # 150 > 54 kg
    assert not bad["ok"] and "×1,5" in bad["notes"][0]
    # flecha: perfil A con 1 m de trapecio y 150 kg no cumple el 0,4 %
    f = fab.en12236_checks(150.0, 2, 9.5, None, "A", 1004, 700)
    assert not f["ok"] and "flecha" in f["notes"][-1]
    # la carga de mantenimiento (6 e) se suma y puede cambiar el perfil
    light = fab.rect_hangers(1000, 400, 6.0, 0.8)
    heavy = fab.rect_hangers(1000, 400, 6.0, 0.8, extra_kg=100)
    assert fab.T5_3M_KG_M[heavy["trapeze_key"]] >= fab.T5_3M_KG_M[light["trapeze_key"]]
    assert heavy["en12236"]["load_kg"] == pytest.approx(light["en12236"]["load_kg"] + 100)


def test_network_rect_supports_in_outputs():
    from redaire.core import bc3, workshop
    from redaire.core.report import hanger_rows
    res = solve(_rect_side_grilles())
    rect = [s for s in res.segments.values() if s.section.shape == "rectangular" and s.hangers]
    assert rect and all(s.hanger_info.get("trapeze_key") for s in rect)
    rows = hanger_rows(res)
    assert rows and all(r[11].startswith("CUMPLE") for r in rows)
    text = bc3.to_bc3(res, "x", res.settings)
    assert "Soporte trapecio conducto" in text and "UNE-EN 12236" in text
    ws = workshop.build([(res, "R")], load_config())
    assert any(r[0] == "Soporte" for r in ws.materials) and not any(r[2] == "PENDIENTE" for r in ws.materials)
