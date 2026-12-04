# SPDX-License-Identifier: GPL-3.0-or-later
"""UNE-EN 16798-3:2025: SFP (tablas 16 y 17) y equilibrado de caudales (tabla 15)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core.une_en16798 import SFP_EXTRAS, balance_category, sfp, sfp_category, sfp_from_pressure  # noqa: E402


def test_sfp_formula_and_categories():
    assert sfp(3600, 900) == pytest.approx(900)                 # 900 W con 1 m³/s
    assert [sfp_category(v) for v in (300, 301, 750, 1250, 1251, 4500, 4501)] == \
        ["SFP 0", "SFP 1", "SFP 2", "SFP 3", "SFP 4", "SFP 6", "SFP 7"]
    # ejemplo de la norma: SFP 3 con etapa de filtro complementaria -> 1050–1550
    extra = SFP_EXTRAS["etapa de filtro mecánico complementaria"]
    assert sfp_category(1500, extra) == "SFP 3" and sfp_category(1600, extra) == "SFP 4"
    assert sfp_from_pressure(3600, 500, 0.5) == pytest.approx(1000)
    assert sfp_category(None) == "PENDIENTE"


def test_balance_categories_table_15():
    assert balance_category(1000, 1200)[0] == "AB 1"
    assert balance_category(1000, 1100)[0] == "AB 2"
    assert balance_category(1000, 1000)[0] == "AB 3"
    assert balance_category(1000, 900)[0] == "AB 4"
    assert balance_category(1000, 800)[0] == "AB 5"
    assert balance_category(0, 800) == ("PENDIENTE", None)
