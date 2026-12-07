# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconocer plano, Contar plazas, Pinchar dentro y Locales desde el plano con FreeCAD simulado y planos inventados
(tests/planos_sinteticos.py)."""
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
from test_garaje_de_principio_a_fin import _View, _click, _enter  # noqa: E402


@pytest.fixture
def params(monkeypatch):
    import FreeCAD as App
    store = {}

    class _P:
        def __getattr__(self, name):
            if name.startswith("Get"):
                return lambda k, d=None: store.get(k, d)
            if name.startswith("Set"):
                return lambda k, v: store.__setitem__(k, v)
            return lambda *a, **k: None
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    QD = QtWidgets.QDialog
    monkeypatch.setattr(QD, "exec", lambda self, *a: 1)
    monkeypatch.setattr(QD, "exec_", lambda self, *a: 1, raising=False)
    QMB = QtWidgets.QMessageBox
    monkeypatch.setattr(QMB, "question", staticmethod(lambda *a, **k: QMB.Yes))
    for n in ("information", "warning", "critical"):
        monkeypatch.setattr(QMB, n, staticmethod(lambda *a, **k: QMB.Ok))
    return store


def _doc(amb, name, tmp_path, text):
    import FreeCAD as App
    from redaire.gui import floors, start
    doc = start.start(None, amb)
    App.ActiveDocument = doc
    f = floors.floors(doc)[0] if floors.floors(doc) else floors.make_floor(doc, "Sótano 1", -3000.0)
    p = tmp_path / name
    p.write_text(text)
    floors.load_plan(f, str(p), "mm")
    floors.activate(f)
    return doc, f


def test_garaje_reconocer_contar_y_pinchar_dentro(params, tmp_path):
    from redaire.core import guide
    from redaire.gui import arq_tool, commands, guide_panel, zone_tool
    doc, f = _doc("garaje", "garaje.dxf", tmp_path, P.garaje())
    assert commands.COMMANDS["RedAire_ReadPlan"].IsActive() and commands.COMMANDS["RedAire_CountParking"].IsActive()
    roles = arq_tool.run_recognize(doc)
    assert roles["MUROS"] == "muros" and roles["PLAZAS"] == "plazas" and roles["VEHICULOS"] == "coches"
    assert arq_tool.saved_roles(f) == roles and "PLAZAS" in params[arq_tool.PARAM_ROLES]
    assert guide.done_steps(guide_panel.state(doc))["reconocer"]

    panel = arq_tool.start_count(doc)
    assert panel.n.value() == 24 and doc.getObject("PlazasReconocidas") is not None
    assert "24" in panel.step.text() and "moto" in panel.step.text()
    panel.motos.setChecked(True)
    assert panel.n.value() == 25
    panel.n.setValue(24)
    panel.accept()
    assert f.Plazas == 24 and doc.getObject("PlazasReconocidas") is None

    # Zona de garaje pinchando dentro: 40 × 20 m con un pilar de 0,4 × 0,4 dentro (se descuenta: «Sí»)
    view = _View()
    tool = zone_tool.ZoneTool(doc, f, view)
    tool.set_inside(True)
    _click(view, 1500, 1400)
    assert tool.region is not None and tool.region.area_m2 == pytest.approx(800.0, abs=0.01)
    assert doc.getObject("ContornoPropuesto") is not None and "800.00 m²" in tool.panel.step.text()
    _enter(view)
    z, = zone_tool.zones_of(doc, f)
    assert z.Descuento == pytest.approx(0.16) and f.SuperficieUtil == pytest.approx(799.8, abs=0.1)
    assert doc.getObject("ContornoPropuesto") is None, [o.Name for o in doc.Objects]


def test_pinchar_fuera_avisa_y_sin_plano_no_deja(params, tmp_path):
    from redaire.gui import floors, zone_tool
    doc, f = _doc("garaje", "garaje.dxf", tmp_path, P.garaje())
    view = _View()
    tool = zone_tool.ZoneTool(doc, f, view)
    tool.set_inside(True)
    _click(view, -500, -500)
    assert tool.region is None and "no hay un recinto cerrado" in tool.panel.step.text()
    tool.cancel()
    g = floors.make_floor(doc, "Sótano 2", -6000.0)
    tool = zone_tool.ZoneTool(doc, g, view)
    tool.set_inside(True)
    assert not tool.inside and "no tiene plano" in tool.panel.step.text()
    tool.cancel()


def test_viviendas_locales_desde_el_plano(params, tmp_path):
    from redaire.gui import arq_tool, commands, viviendas
    doc, f = _doc("ventilacion_viviendas", "vivienda.dxf", tmp_path, P.vivienda())
    assert commands.COMMANDS["RedAire_DwFromPlan"].IsActive()
    rows, names = arq_tool.rooms_in_box(f, [(-1000, -1000), (11000, 9000)])
    assert names == ["1ºA"]
    by = {r["kind"]: r for r in rows}
    assert set(by) == {"dormitorio", "cocina", "estar"}
    assert by["dormitorio"]["area"] == pytest.approx(17.89, abs=0.01) and not by["dormitorio"]["warn"]
    assert "pilar" in by["estar"]["warn"]
    made = arq_tool.finish_rooms(doc, f, [(-1000, -1000), (11000, 9000)])
    assert len(made) == 3 and {o.Vivienda for o in made} == {"1ºA"}
    assert sorted(viviendas.kind_of(o) for o in made) == ["cocina", "dormitorio", "estar"]
    d = viviendas.compute(doc, "1ºA")
    assert d.n_dorm == 1


def test_local_de_vivienda_pinchando_dentro(params, tmp_path, monkeypatch):
    from redaire.gui import viviendas
    doc, f = _doc("ventilacion_viviendas", "vivienda.dxf", tmp_path, P.vivienda())
    monkeypatch.setattr(viviendas, "ask_kind", lambda parent=None, area=0.0: "cocina")
    cls = viviendas._tool_class()
    cls.dwelling, cls.dorm = "B", 2
    view = _View()
    tool = cls(doc, f, view)
    tool.set_inside(True)
    _click(view, 260, 600)
    _enter(view)
    room, = viviendas.rooms(doc, "B")
    assert room.Area == pytest.approx(17.42, abs=0.02) and viviendas.kind_of(room) == "cocina"


def test_superficie_eligiendo_una_polilinea_del_plano(params, tmp_path):
    """Zona de garaje y local de zonas comunes eligiendo una polilínea cerrada del DXF con un clic (tecla L)."""
    from redaire.gui import zonas, zone_tool
    doc, f = _doc("garaje", "garaje.dxf", tmp_path, P.garaje())
    view = _View()
    tool = zone_tool.ZoneTool(doc, f, view)
    tool.set_poly(True)
    _click(view, 1500, 1400)                         # dentro del muro interior (40 × 20 m)
    assert tool.region.area_m2 == pytest.approx(800.0) and len(tool.pts) == 4
    tool.set_poly(True)
    _click(view, 4025, 1000)                         # sobre el lado derecho de la cara exterior (40,6 × 20,6 m)
    assert tool.region.area_m2 == pytest.approx(40.6 * 20.6, abs=0.01)
    _enter(view)
    assert f.SuperficieUtil == pytest.approx(836.4, abs=0.1)
    doc2, f2 = _doc("zonas_comunes", "garaje2.dxf", tmp_path, P.garaje())
    tool = zonas._tool_class()(doc2, f2, view)
    tool.set_poly(True)
    _click(view, 900, 1000)                          # dentro del rectángulo de plaza de 2,4 × 4,8 m (≥ 1 m²)
    assert tool.region.area_m2 == pytest.approx(11.52, abs=0.01)
    tool.cancel()
