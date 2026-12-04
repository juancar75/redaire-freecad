# SPDX-License-Identifier: GPL-3.0-or-later
"""Cuadrícula de edificio al activar RedAire: 100 mm, gruesa cada metro, sin pisar la del usuario."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_freecad"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import FreeCAD as App  # noqa: E402

from redaire.gui import grid  # noqa: E402


class _P:
    def __init__(self, store):
        self.s = store

    def GetString(self, k, d=""):
        return self.s.get(k, d)

    def SetString(self, k, v):
        self.s[k] = v

    def GetBool(self, k, d=False):
        return self.s.get(k, d)

    def SetBool(self, k, v):
        self.s[k] = v

    def SetInt(self, k, v):
        self.s[k] = v


def _params(monkeypatch, draft):
    stores = {grid.DRAFT: draft, grid.OWN: {}}
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(stores[path]), raising=False)
    return stores


def test_spacing():
    assert grid.spacing_mm("1 mm") == 1.0 and grid.spacing_mm("0,1 m") == 100.0
    assert grid.spacing_mm("50") == 50.0 and grid.spacing_mm("") == 0.0


def test_de_fabrica_se_pone_una_vez(monkeypatch):
    st = _params(monkeypatch, {"gridSpacing": "1 mm"})
    assert grid.apply()
    d = st[grid.DRAFT]
    assert d["gridSpacing"] == "100 mm" and d["gridEvery"] == 10 and d["gridSize"] == 200
    d["gridSpacing"] = "1 mm"                       # el usuario la vuelve a dejar así: se respeta
    assert not grid.apply()
    assert d["gridSpacing"] == "1 mm"


def test_la_del_usuario_no_se_toca(monkeypatch):
    st = _params(monkeypatch, {"gridSpacing": "250 mm"})
    assert not grid.apply()
    assert st[grid.DRAFT]["gridSpacing"] == "250 mm"
