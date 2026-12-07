# SPDX-License-Identifier: GPL-3.0-or-later
"""Recuperador guiado en climatización: antes del clic pregunta la serie del catálogo y la orientación de las bocas
(no supone nada en silencio), y lo que quedó seleccionado de un clic anterior no decide dónde va en zonas comunes."""
import os
import sys

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from test_zonas_de_principio_a_fin import _GuiDoc, _View, _click  # noqa: E402


def test_recuperador_pregunta_serie_y_orientacion(monkeypatch):
    import FreeCAD as App
    import FreeCADGui as Gui
    from PySide6 import QtWidgets
    from redaire.core import equipment as eq, plantas
    from redaire.gui import commands, floor_wizard, floors, objects, start
    params = {}

    class _P:
        def __getattr__(self, name):
            if name.startswith("Get"):
                return lambda k, d=None: params.get(k, d)
            if name.startswith("Set"):
                return lambda k, v: params.__setitem__(k, v)
            return lambda *a, **k: None
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    seen = []

    def ex(self, *a):
        combos = self.findChildren(QtWidgets.QComboBox)
        seen.append((self.windowTitle(), [c.count() for c in combos]))
        combos[0].setCurrentIndex(combos[0].count() - 1)        # la última serie
        combos[1].setCurrentIndex(1)                            # impulsión y retorno hacia +Y
        return 1
    monkeypatch.setattr(QtWidgets.QDialog, "exec", ex)
    monkeypatch.setattr(QtWidgets.QDialog, "exec_", ex, raising=False)
    monkeypatch.setattr(QtWidgets.QMessageBox, "exec", lambda self, *a: QtWidgets.QMessageBox.StandardButton.Ok)
    view = _View()
    monkeypatch.setattr(Gui, "ActiveDocument", _GuiDoc(view), raising=False)
    doc = start.start(None, "clima_oficinas")
    App.ActiveDocument = doc
    floor_wizard.apply_plan(doc, plantas.plan(0, 1, baja=True, libre=2700.0))
    floors.activate(floors.floors(doc)[0])
    commands.COMMANDS["RedAire_Recovery"].Activated()
    assert seen and seen[0][0] == "RedAire · Recuperador de calor" and seen[0][1][1] == 4, seen
    _click(view, 100, 400)
    rec, = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Recovery"]
    assert rec.Familia == eq.fan_families("recuperador")[-1]
    assert abs(rec.Placement.Rotation.Angle - 1.5708) < 1e-3
    assert params["RecuperadorFamilia"] == rec.Familia                  # la próxima vez propone la misma
