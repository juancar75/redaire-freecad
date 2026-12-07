# SPDX-License-Identifier: GPL-3.0-or-later
"""Compuerta cortafuegos con imán: se pega al conducto, salta al paso por el sector con su EI, dice el modelo de
catálogo y su ΔP, y no deja ponerla donde no toca (≤ 50 cm² o ya hay otra)."""
import os
import sys

import pytest

from redaire.core import fire, guide


def test_core_salta_al_paso_por_el_sector():
    duct = [("Red T1", ("N", ("seg", "T1")), (0, 0, 2500), (6000, 0, 2500), "circular", 250.0, 250.0, "Ø250")]
    wall = [("SECTOR EI 90", [(3000, -2000), (3000, 2000)], 0.0, 3000.0, "")]
    sn = fire.damper_snap(duct, wall, [], (2200, 300, 2500), 200.0)
    assert sn.status == "ok" and sn.point == pytest.approx((3000, 0, 2500)) and sn.rating == "EI 90"
    assert "VERDE" in guide.damper_hint(0, sn.status, sn.reason, "KOOLAIR FDR-3G DN 250")
    far = fire.damper_snap(duct, wall, [], (500, 100, 2500), 200.0)          # lejos del muro: ámbar, sin EI
    assert far.status == "aviso" and far.rating == "PENDIENTE" and far.point == pytest.approx((500, 0, 2500))
    assert fire.damper_snap(duct, wall, [], (500, 3000, 2500), 200.0) is None   # lejos del conducto
    assert fire.damper_snap(duct, wall, [], (2900, 0, 2500), 200.0, [(3000, 0, 2500)]).status == "mal"
    small = [("Red T2", ("N", ("seg", "T2")), (0, 0, 2500), (6000, 0, 2500), "circular", 75.0, 75.0, "Ø75")]
    sn = fire.damper_snap(small, wall, [], (2900, 0, 2500), 200.0)
    assert sn.status == "mal" and "50 cm²" in sn.reason


def test_compuerta_con_iman_en_el_basuras(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
    from test_zonas_de_principio_a_fin import _GuiDoc, _View, _click, _dialogs, _enter, _move
    import FreeCAD as App
    import FreeCADGui as Gui
    from redaire.core import locales as L, plantas
    from redaire.gui import (commands, damper_tool, floor_wizard, floors, guide_panel, objects, route_tool, start,
                             zonas)
    params = {}

    class _P:
        def __getattr__(self, name):
            if name.startswith("Get"):
                return lambda k, d=None: params.get(k, d)
            if name.startswith("Set"):
                return lambda k, v: params.__setitem__(k, v)
            return lambda *a, **k: None
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    _dialogs(monkeypatch, tmp_path, [])
    view = _View()
    monkeypatch.setattr(Gui, "ActiveDocument", _GuiDoc(view), raising=False)
    monkeypatch.setattr(zonas, "setup_dialog", lambda doc, focus=None: None)
    monkeypatch.setattr(guide_panel, "_MARKS", {})
    doc = start.start(None, "zonas_comunes")
    App.ActiveDocument = doc
    floor_wizard.apply_plan(doc, plantas.plan(0, 1, baja=True, libre=2700.0))
    floors.activate(floors.floors(doc)[0])
    tool = zonas.start(doc, view)
    for x, y in [(0, 0), (3000, 0), (3000, 2500), (0, 2500)]:
        _click(view, x / 10, y / 10)
    _enter(view)
    bas = tool.result
    zonas.apply_rows(doc, {bas.Name: {"Tipo": L.TYPES["basuras"][0], "Altura": 2.7}})
    commands.COMMANDS["RedAire_Source"].Activated()
    _click(view, 450, 125)
    t = route_tool.start(doc, view)
    _move(view, 450, 125)
    _click(view, 450, 125)
    _click(view, 150, 125)
    t.finish()

    commands.COMMANDS["RedAire_FireDamper"].Activated()      # sin rejilla la red no está calculada: lo dice
    assert "aún no está calculada" in damper_tool.ACTIVE[-1].panel.step.text()
    damper_tool.ACTIVE[-1].finish()
    from redaire.gui import place_tool
    t = place_tool.start(doc, view)
    _move(view, 150, 125)
    _click(view, 150, 125)
    t.finish()
    commands.COMMANDS["RedAire_FireDamper"].Activated()
    tool = damper_tool.ACTIVE[-1]
    assert "Acerca el ratón" in tool.panel.step.text()
    _move(view, 330, 135)                              # cerca de la pared del basuras (x = 3000)
    assert tool.status == "ok" and tool.snap.point[0] == pytest.approx(3000.0), tool.panel.step.text()
    assert tool.snap.rating.startswith("EI") and "KOOLAIR FDR-3G" in tool.model
    assert "VERDE" in tool.panel.step.text() and "ΔP" in tool.panel.info.text()
    _click(view, 330, 135)
    cf, = damper_tool.existing(doc) and [o for o in doc.Objects if getattr(o, "Label", "") == "CF-01"]
    assert cf.ResistenciaFuego.startswith("EI") and cf.ResistenciaFuego.endswith("(i↔o)")
    _move(view, 305, 125)                              # otra vez en el mismo paso: rojo
    assert tool.status == "mal" and "ya hay" in tool.panel.step.text()
    _click(view, 305, 125)
    assert len(damper_tool.existing(doc)) == 1
    tool.finish()
    ext = next(n for n in commands._networks(doc))
    _n, res = objects.RESULTS[ext.Name]
    assert any("FDR-3G" in f.source and f.dp > 0 for f in res.fittings.values())
    from redaire.core import guide as g
    assert g.done_steps(guide_panel.state(doc))["compuerta_iman"]
