# SPDX-License-Identifier: GPL-3.0-or-later
"""La guía de ventilación del Ayto. de Madrid en la interfaz (FreeCAD simulado): garaje natural guiado, «Salida del
aire» de los extractores, escalera protegida y trasteros en zonas comunes y boca de expulsión híbrida."""
import os
import sys

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))

from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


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
    return store


def _accept(monkeypatch, code=1):
    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self, *a: code, raising=False)
    monkeypatch.setattr(QtWidgets.QDialog, "exec_", lambda self, *a: code, raising=False)


def test_garaje_natural_guiado(monkeypatch, params):
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.core import guide, plantas
    from redaire.gui import ambientes, floor_wizard, floors, guide_panel, objects, start
    doc = start.start(None, "garaje")
    App.ActiveDocument = doc
    floor_wizard.apply_plan(doc, plantas.plan(1, 0, baja=False, libre=2600.0))
    f = floors.floors(doc)[0]
    ambientes.apply_garage_rows(doc, {f.Label: {"Plazas": 4, "SuperficieUtil": 90.0, "Ventilacion": "natural",
                                                "AparcamientoAbierto": "sí"}})
    assert ambientes.garage_rows(doc)[f.Label]["Ventilacion"] == "natural"
    st = guide_panel.state(doc)
    assert st["garaje_natural"]
    d = guide.done_steps(st)
    assert d["equipo"] and d["co"] and d["salida"]                 # sin extractores: nada de eso hace falta
    # el cuadro de la abertura pregunta función, fachada y altura (garaje pequeño: admisión y extracción)
    _accept(monkeypatch)
    pick = ambientes.natural_choice_dialog(doc, f, float(f.Cota) + 300.0)
    assert pick == ("mixta", "A", pytest.approx(300.0))
    z0 = float(f.Cota)
    a = objects.make_natural_opening(Vector(0, 4000, z0 + 300), doc)
    a.Funcion, a.Fachada, a.Alto = "admisión", "A", 300.0
    e = objects.make_natural_opening(Vector(0, 4000, z0 + 2300), doc)
    e.Funcion, e.Fachada, e.Alto = "extracción", "A", 300.0
    doc.recompute()
    out = ambientes.distribute_garage(doc)
    assert any("admisión" in k for k in out) and a.Medida                 # 210-TA con medida para qv = 480 l/s
    rep = ambientes.check_garage(doc)[0]
    by = {c.item: c for c in rep.checks}
    assert by["Separación vertical admisión–extracción"].ok and by["Control de humo (DB-SI)"].ok
    assert by["Área de admisión"].ok, by["Área de admisión"].actual
    assert "Caudal de extracción" not in by
    assert "ventilación natural" in ambientes.natural_hint(doc, z0 + 300)


def test_salida_del_aire_de_un_extractor(monkeypatch, params):
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.core import plantas
    from redaire.gui import ambientes, floor_wizard, floors, garage_outlet, guide_panel, objects, start
    doc = start.start(None, "garaje")
    App.ActiveDocument = doc
    floor_wizard.apply_plan(doc, plantas.plan(1, 0, baja=False, libre=2600.0))
    f = floors.floors(doc)[0]
    ambientes.apply_garage_rows(doc, {f.Label: {"Plazas": 20, "SuperficieUtil": 500.0, "Municipio": "Madrid"}})
    ex = objects.make_source(Vector(0, 0, float(f.Cota) + 2400), doc)
    ex.addProperty("App::PropertyString", "FuncionGaraje", "Red", "")
    ex.FuncionGaraje = "extractor"
    st = guide_panel.state(doc)
    assert st["extractores"] == 1 and not st.get("salidas")
    _accept(monkeypatch, 0)                                               # cancelar no cambia nada
    assert garage_outlet.dialog(doc) is None and not garage_outlet.is_set(ex)
    _accept(monkeypatch, 1)
    assert garage_outlet.dialog(doc) == 0                                 # aceptado sin elegir: sigue sin decir
    ex.SalidaAire, ex.SalidaBajoRasante, ex.SalidaRejillaM2 = "calzada", True, 1.0
    assert garage_outlet.is_set(ex) and guide_panel.state(doc)["salidas"] == 1
    o = garage_outlet.outlet(ex, 10800.0)
    assert o.tipo == "calzada" and o.bajo_rasante and o.rejilla_m2 == 1.0
    from redaire.core import garage_outlet as go
    c = {x.item: x for x in go.check(o)}
    assert "3.00 m/s" in c[f"{ex.Label}: velocidad de salida por la rejilla"].actual     # 10.800 / 3.600 / 1 m²


def test_escalera_protegida_y_trasteros(monkeypatch, params):
    import FreeCAD as App
    from redaire.core import plantas
    from redaire.gui import floor_wizard, floors, start, zonas
    doc = start.start(None, "zonas_comunes")
    App.ActiveDocument = doc
    floor_wizard.apply_plan(doc, plantas.plan(0, 1, baja=True, libre=2700.0))
    f = floors.floors(doc)[0]
    esc = zonas.make_room([(0, 0), (4000, 0), (4000, 3000), (0, 3000)], f, doc, "escalera_protegida")
    tra = zonas.make_room([(10000, 0), (50000, 0), (50000, 3000), (10000, 3000)], f, doc, "trasteros")
    zonas.apply_rows(doc, {esc.Name: {"ProteccionHumo": "conductos", "ConductoCm2": 2000.0, "ConductoRelacion": 2.0},
                           tra.Name: {"VentilacionNatural": True, "SeparacionPaso": 1600.0}})
    # 12 m² × 2,7 m = 32,4 m³ → 1.620 cm²
    assert zonas.summary_row(zonas.room_data(esc))[1].startswith("humo: 2 conductos (entrada y salida) de ≥ 1620")
    r, made, _e = zonas.make_v60_pair(doc, 2000, 0, segments=[])
    assert r is esc and {o.Posicion for o in made} == {"inferior", "superior"}
    _r2, made2, _e2 = zonas.make_v60_pair(doc, 10000, 1500, segments=[])
    for o in made2:
        o.Posicion = "mixta"
    doc.recompute()
    checks = {c.room: c for c in zonas.check_all(doc)}
    items = {i[0]: i for i in checks[esc.Label].items}
    assert items["Sección útil de cada conducto (entrada y salida)"][1] == "CUMPLE"
    assert items["Altura de la rejilla de entrada"][1] == "CUMPLE"
    assert items["Altura de la rejilla de salida"][1] == "CUMPLE"
    assert "Ventilación natural inferior" not in items
    titems = {i[0]: i for i in checks[tra.Label].items}
    assert titems["Aberturas mixtas de la zona común"][1] == "CUMPLE"
    assert titems["Distancia a la abertura mixta más próxima"][1] == "NO CUMPLE"     # 40 m de largo, todo a un lado
    assert titems["Aberturas de paso de cada trastero"][1] == "CUMPLE"
    _accept(monkeypatch, 0)
    assert zonas.setup_dialog(doc) is None                                 # el cuadro con las columnas nuevas se monta


def test_boca_hibrida_con_obstaculo(monkeypatch, params):
    import FreeCAD as App
    import Part
    from redaire.core import plantas
    from redaire.gui import floor_wizard, floors, objects, riser_tool, start
    doc = start.start(None, "zonas_comunes")
    App.ActiveDocument = doc
    floor_wizard.apply_plan(doc, plantas.plan(1, 1, baja=True, libre=2500.0))
    sot = floors.floors(doc)[0]
    h = float(sot.AlturaInstalacion)
    z = float(sot.Cota) + h
    ln = doc.addObject("Part::Feature", "Linea")
    ln.Shape = Part.LineSegment(App.Vector(0, 0, z), App.Vector(3000, 0, z)).toShape()
    objects.tag_line(ln, "extraccion")
    hint = riser_tool.roof_hint(doc, sot, h, hybrid=True, obstacles=[(2.0, 1.5)])
    assert "2600 mm" in hint                                               # 1,3 × 2 m
    o, p, txt = riser_tool.make_roof(doc, sot, h, (2900, 100), hybrid=True, obstacles=[(2.0, 1.5)], up_mm=1500.0)
    assert p.ok is False and "NO CUMPLE" in txt and o.Hibrida and list(o.Obstaculos) == [2.0, 1.5]
    assert o.AlturaBoca == pytest.approx(1500.0)
    _o, p2, txt2 = riser_tool.make_roof(doc, sot, h, (9000, 9000))
    assert p2.ok and "no fija" in txt2


def test_salida_igual_para_los_que_faltan(monkeypatch, params):
    """Botón «Igual para los extractores que faltan»: lo dicho para uno se copia a los que están sin decir (los ya
    dichos no se tocan)."""
    import FreeCAD as App
    from FreeCAD import Vector
    from PySide6 import QtWidgets
    from redaire.core import plantas
    from redaire.gui import floor_wizard, floors, garage_outlet, objects, start
    doc = start.start(None, "garaje")
    App.ActiveDocument = doc
    floor_wizard.apply_plan(doc, plantas.plan(1, 0, baja=False, libre=2600.0))
    f = floors.floors(doc)[0]
    exs = []
    for x in (0, 9000, 18000):
        e = objects.make_source(Vector(x, 0, float(f.Cota) + 2400), doc)
        e.addProperty("App::PropertyString", "FuncionGaraje", "Red", "")
        e.FuncionGaraje = "extractor"
        exs.append(e)
    garage_outlet.ensure_props(exs[2])
    exs[2].SalidaAire, exs[2].SalidaBajoRasante, exs[2].SalidaRejillaM2 = "calzada", True, 1.0

    def fill(dlg, *a):
        cb, tipo = dlg.findChildren(QtWidgets.QComboBox)[:2]
        cb.setCurrentIndex(0)
        tipo.setCurrentText("cubierta")
        dlg.findChildren(QtWidgets.QDoubleSpinBox)[4].setValue(5.0)
        assert dlg.redaire_copy_to_rest() == 1
        return 1
    monkeypatch.setattr(QtWidgets.QDialog, "exec", fill, raising=False)
    monkeypatch.setattr(QtWidgets.QDialog, "exec_", fill, raising=False)
    assert garage_outlet.dialog(doc) == 3
    assert [str(e.SalidaAire) for e in exs] == ["cubierta", "cubierta", "calzada"]
    assert float(exs[1].SalidaDistanciaHueco) == 5.0
