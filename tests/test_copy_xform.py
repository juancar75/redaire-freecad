# SPDX-License-Identifier: GPL-3.0-or-later
"""Copiar o mover red: transformación en planta (core/copy_xform.py)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import copy_xform as cx  # noqa: E402


def test_traslado_giro_y_simetria():
    assert cx.transform((1000, 0, 2800), (0, 0), 5000, 0, 3500) == (6000, 0, 6300)
    x, y, z = cx.transform((1000, 0, 2800), (0, 0), angle=90)
    assert (x, y, z) == pytest.approx((0, 1000, 2800))
    assert cx.transform((1000, 500, 0), (0, 0), mirror="respecto a X")[:2] == (1000, -500)
    assert cx.transform((1000, 500, 0), (0, 0), mirror="respecto a Y")[:2] == (-1000, 500)
    assert cx.transform((0, 0, 0), (0, 0), 10, 20, angle=270) == (10, 20, 0)   # el punto base va al destino


def test_giro_de_terminales():
    assert cx.yaw(0, 90) == 90
    assert cx.yaw(30, mirror="respecto a X") == 330
    assert cx.yaw(30, mirror="respecto a Y") == 150


def test_terminales_junto_a_la_red():
    segs = [((0, 0, 2800), (10000, 0, 2800))]
    assert cx.near((5000, 400, 2600), segs)
    assert not cx.near((5000, 900, 2800), segs)
    assert not cx.near((5000, 0, 6300), segs)                              # otra planta


def test_frase():
    s = cx.summary(4, 3, "Copiar", "Planta 1", 90, "respecto a X")
    assert "4 tramos" in s and "Planta 1" in s and "90°" in s and "simetría" in s
