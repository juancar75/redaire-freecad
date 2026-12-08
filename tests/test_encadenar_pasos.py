# SPDX-License-Identifier: GPL-3.0-or-later
"""Panel Pasos: «Encadenar pasos» lanza la herramienta del siguiente paso al terminar uno, sin pisar la que está
abierta, y se puede desmarcar."""
import os
import sys

import pytest

pytest.importorskip("PySide6")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _panel(monkeypatch, states):
    import FreeCAD as App
    from redaire.gui import guide_panel
    doc = App.newDocument("Encadenar")
    seq = iter(states)
    cur = {"st": next(seq)}
    monkeypatch.setattr(guide_panel, "state", lambda d: dict(cur["st"]))
    monkeypatch.setattr(guide_panel, "_ambiente", lambda d: "")
    ran = []
    monkeypatch.setattr(guide_panel, "_run", lambda c: ran.append(c))
    p = guide_panel.GuidePanel()
    p.chain.setChecked(True)
    p.form.show()                                      # encadena solo con el panel a la vista
    p.refresh(doc)
    return p, doc, cur, seq, ran


def test_chain_runs_next_tool_when_step_done(monkeypatch):
    from redaire.gui import guide_panel
    st0 = {"equipos": 0, "lineas": 0, "tes": 0, "terminales": 0, "calculada": False}
    p, doc, cur, seq, ran = _panel(monkeypatch, [st0, dict(st0, equipos=1)])
    assert ran == []                                   # abrir el documento no lanza nada
    busy = {"v": True}
    monkeypatch.setattr(p, "_busy", lambda: busy["v"])
    cur["st"] = next(seq)
    p.refresh(doc)
    assert ran == []                                   # la herramienta del equipo sigue abierta: espera
    busy["v"] = False
    p.refresh(doc)                                     # el temporizador: ya se cerró
    assert ran == [guide_panel.guide.STEPS[[s.key for s in guide_panel.guide.STEPS].index("conducto")].command]
    p.refresh(doc)
    assert len(ran) == 1                               # una sola vez


def test_chain_off_does_nothing(monkeypatch):
    st0 = {"equipos": 0, "lineas": 0, "tes": 0, "terminales": 0, "calculada": False}
    p, doc, cur, seq, ran = _panel(monkeypatch, [st0, dict(st0, equipos=1)])
    p.chain.setChecked(False)
    monkeypatch.setattr(p, "_busy", lambda: False)
    cur["st"] = next(seq)
    p.refresh(doc)
    assert ran == []
