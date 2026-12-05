# SPDX-License-Identifier: GPL-3.0-or-later
"""Curva del ventilador con el punto de trabajo en el informe (core/fan_chart.py)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import equipment, fan_chart  # noqa: E402


def test_curvas_de_los_modelos_sp():
    for fam in ("S&P CHGT", "S&P CVHT", "S&P TD-SILENT", "S&P TD-SILENT ECOWATT"):
        cat = equipment.families()[fam]
        model = next(iter(cat["models"]))
        assert fan_chart.model_curves(fam, model), fam


def test_svg_con_punto_de_trabajo_y_rpm_escaladas():
    fs = equipment.check_fan("S&P CVHT", "auto", "auto", 9000.0, 250.0)
    assert fs.model and fs.setting
    s = fan_chart.svg(fs.family, fs.model, fs.setting, fs.q, fs.required)
    assert s.startswith("<svg") and "9000 m³/h · 250 Pa" in s and fs.setting in s
    assert fan_chart.svg("S&P CHGT", "no existe", None, 1, 1) == ""
