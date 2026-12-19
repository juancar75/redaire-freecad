# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconocer el cuarto de extracción al colocar el extractor (Juancar, 2026-12-19: «hay que reconocer el cuarto de
extracción», «acompaña al técnico en el proceso»): plano inventado con un cuarto de 6 × 4 m rotulado «A plenum»."""
import os
import sys

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))

from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

import planos_sinteticos as P  # noqa: E402
from test_arq_gui import _doc, params  # noqa: E402,F401

from redaire.core import fan_room as fr  # noqa: E402


def _plano():
    e = P.poly("MUROS", [(-300, -300), (40300, -300), (40300, 20300), (-300, 20300)])
    e += P.poly("MUROS", [(0, 0), (40000, 0), (40000, 20000), (0, 20000)])
    e += P.poly("MUROS", [(40300, 8000), (46300, 8000), (46300, 12000), (40300, 12000)])   # cuarto pegado al muro
    e += P.text("ROTULOS", (41500, 10000), "EXT. FORZADA 2", 200)
    e += P.text("ROTULOS", (39000, 10500), "A plenum", 200)                               # junto al cuarto
    return P.make(e)


def test_rotulos_del_cuarto():
    sq = [(0, 0), (6000, 0), (6000, 4000), (0, 4000)]
    hits = fr.room_texts([("A plenum", (-1000, 2000)), ("EXT. FORZADA 2", (3000, 2000)), ("Plaza 12", (3000, 1000)),
                          ("Cuarto de ventilación", (20000, 2000))], sq)
    assert hits == [("A plenum", "plenum"), ("EXT. FORZADA 2", "sala")]
    t = fr.offer_text("extractor", 24.0, "contorno de las capas de muros", hits)
    assert "«A plenum»" in t and "plenum" in t and "¿Es la sala de ventiladores?" in t
    assert "plenum" not in fr.offer_text("extractor", 24.0, "muros", []).split("¿")[0]


def test_extractor_en_el_cuarto_propone_la_sala(params, tmp_path, monkeypatch):  # noqa: F811
    import FreeCAD as App
    from redaire.gui import fan_room_tool as ft
    from redaire.gui import objects
    doc, f = _doc("garaje", "sala.dxf", tmp_path, _plano())
    monkeypatch.setattr(ft, "ask_height", lambda floor, default=0.0: 3200.0)
    monkeypatch.setattr(ft, "ask_sector", lambda: fr.SECTOR_CHOICES[0])
    seen = {}

    def plenum(default_yes=False):
        seen["default"] = default_yes
        return default_yes
    monkeypatch.setattr(ft, "ask_plenum", plenum)
    z = float(f.Cota) + 2500.0
    src = objects.make_source(App.Vector(43000, 10000, z), doc, "extractor")
    room = ft.offer_from_fan(src, force=True)
    assert room is not None and room.Plenum and seen["default"] is True
    assert room.AlturaLibre == pytest.approx(3200.0) and str(src.Ubicacion).startswith("inmerso")
    assert sorted(round(p.x) for p in room.Puntos)[0] == 40300
    assert ft.offer_from_fan(src, force=True) is None                        # ya está dentro de una sala marcada
    otro = objects.make_source(App.Vector(20000, 15000, z), doc, "extractor")
    assert ft.offer_from_fan(otro, force=True) is None                       # en el garaje (800 m²): no es un cuarto


def test_puntas_a_plenum_del_as_built():
    ends = [("T1", (0, 0)), ("T1", (10000, 0)), ("T2", (10000, 5000))]
    got = fr.plenum_ends([("A plenum", (10800, 300)), ("1550x500", (5000, 0)), ("a plenum", (50000, 0))], ends)
    assert got == [("T1", "A plenum")]
