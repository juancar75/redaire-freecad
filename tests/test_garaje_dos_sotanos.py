# SPDX-License-Identifier: GPL-3.0-or-later
"""Garaje de dos sótanos con lo mismo en el mismo sitio en planta (como en las obras): el sótano 2 se dibuja
igual que el 1 y cada extractor tiene su red; el conducto y las rejillas del -2 no se enganchan a lo del -1."""
import os
import sys

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from test_garaje_de_principio_a_fin import _View, _click, _move  # noqa: E402


def test_dos_sotanos_cada_extractor_su_red(monkeypatch):
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.core import plantas
    from redaire.gui import commands, floor_wizard, floors, objects, place_tool, route_tool, start
    params = {}

    class _P:
        def __getattr__(self, name):
            if name.startswith("Get"):
                return lambda k, d=None: params.get(k, d)
            if name.startswith("Set"):
                return lambda k, v: params.__setitem__(k, v)
            return lambda *a, **k: None
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    doc = start.start(None, "garaje")
    App.ActiveDocument = doc
    floor_wizard.apply_plan(doc, plantas.plan(2, 0, baja=False, libre=2900.0))
    s2, s1 = floors.floors(doc)
    view = _View()
    for f in (s1, s2):                              # primero el -1, luego el -2, con lo mismo en planta
        floors.activate(f)
        z_duct = float(f.Cota) + float(getattr(f, "AlturaInstalacion", 2600) or 2600)
        params["AlturaTrabajo"] = z_duct
        params["AlturaTerminal"] = float(f.Cota) + float(getattr(f, "AlturaTerminal", 2400) or 2400)
        for y in (750, 1750):
            ex = objects.make_source(Vector(500, y * 10, z_duct), doc, "extractor")
            commands.apply_fan_setup(ex, "S&P CHGT", "300ºC/2h", "colgado del techo")
            tool = route_tool.start(doc, view)
            _move(view, 50, y)
            _click(view, 50, y)
            assert tool.route.points[0] == pytest.approx((500, y * 10, z_duct))   # su extractor, no el de encima
            _click(view, 3700, y)
            tool.finish()
            tool = place_tool.start(doc, view)
            for x in (500, 1300, 2100, 2900, 3690):        # la última, en la punta: sin te
                _move(view, x, y + 50)
                _click(view, x, y + 50)
            tool.finish()
    commands.auto_calculate(doc, show=False)
    nets = [n for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"]
    fans = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Source"]
    assert len(nets) == 4 and sorted(n.Origen for n in nets) == sorted(o.Name for o in fans)
    for n in nets:
        lines = objects.auto_lines(doc, n)
        zs = {round(p[2]) for o in lines for seg in objects._segments(o) for p in seg}
        src = doc.getObject(n.Origen)
        assert all(abs(z - src.Placement.Base.z) < 1000 for z in zs), (n.Label, zs)   # todo en su planta
        _net, res = objects.RESULTS[n.Name]
        assert not [w for w in res.warnings if "varios ventiladores" in w or "fondo de saco" in w], res.warnings
