# SPDX-License-Identifier: GPL-3.0-or-later
"""Un garaje de principio a fin, como lo haría un técnico nuevo siguiendo Pasos: Inicio → asistente de plantas
→ datos → zona por clics → extractor → conducto por clics → rejillas por clics → admisión natural → CO →
cuadros → repartir y calcular → Comprobar CTE → informe, BC3, DXF, IFC y lámina. En cada paso, el panel Pasos
debe marcarlo hecho y proponer el siguiente."""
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


class _View:
    """Vista en planta: 1 píxel = 10 mm."""

    def __init__(self):
        self.cbs = []

    def getPoint(self, x, y):
        from FreeCAD import Vector
        return Vector(x * 10.0, y * 10.0, 10000.0)

    def getViewDirection(self):
        from FreeCAD import Vector
        return Vector(0, 0, -1)

    def getCameraNode(self):
        raise RuntimeError("sin cámara")

    def addEventCallback(self, kind, cb):
        self.cbs.append(cb)
        return cb

    def removeEventCallback(self, kind, cb):
        if cb in self.cbs:
            self.cbs.remove(cb)


def _click(view, x, y):
    view.cbs[-1]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (x, y)})


def _move(view, x, y):
    view.cbs[-1]({"Type": "SoLocation2Event", "Position": (x, y)})


def _enter(view):
    view.cbs[-1]({"Type": "SoKeyboardEvent", "State": "DOWN", "Key": "RETURN"})


def test_garaje_de_principio_a_fin(monkeypatch, tmp_path):
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.core import guide, plantas
    from redaire.gui import (ambientes, commands, floor_wizard, floors, guide_panel, objects, place_tool,
                             route_tool, start, zone_tool)
    params = {}

    class _P:
        def __getattr__(self, name):
            if name.startswith("Get"):
                return lambda k, d=None: params.get(k, d)
            if name.startswith("Set"):
                return lambda k, v: params.__setitem__(k, v)
            return lambda *a, **k: None
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)

    def done():
        return guide.done_steps(guide_panel.state(doc))

    def todo():
        """Pasos obligatorios que aún faltan, en orden."""
        d = done()
        return [s.key for s in guide.steps_for("garaje") if not s.optional and not d.get(s.key)]

    # 1. Inicio: «Ventilación de garajes»
    doc = start.start(None, "garaje")
    App.ActiveDocument = doc
    assert ambientes.current(doc) == "garaje" and todo()[0] == "datos"

    # 2. Asistente de plantas: un sótano de 2,90 m libres bajo la calle
    rows = plantas.plan(1, 0, baja=False, libre=2900.0)
    floor_wizard.apply_plan(doc, rows)
    f = floors.floors(doc)[0]
    assert float(f.Cota) == pytest.approx(-3200.0) and floors.altura_libre(f) == pytest.approx(2900.0)
    z_duct = float(f.Cota) + float(getattr(f, "AlturaInstalacion", 2600) or 2600)

    # 3. Datos del garaje: 40 plazas, con control de humo
    ambientes.apply_garage_rows(doc, {f.Label: {"Plazas": 40}})
    view = _View()

    # 4. Zona de garaje por clics: 40 x 25 m
    tool = zone_tool.ZoneTool(doc, f, view)
    for x, y in ((0, 0), (4000, 0), (4000, 2500), (0, 2500)):
        _click(view, x, y)
    _enter(view)
    assert abs(f.SuperficieUtil - 1000.0) < 0.5
    assert done()["datos"] and done()["zona"], todo()
    assert todo()[0] == "equipo"

    # 5-7. Dos redes (40 plazas: ≥ 2 por planta): extractor, conducto por clics y 5 rejillas por clics en cada
    for k, y in enumerate((750, 1750)):
        ex = objects.make_source(Vector(500, y * 10, z_duct), doc, "extractor")
        commands.apply_fan_setup(ex, "S&P CHGT", "300ºC/2h", "colgado del techo")
        if k == 0:
            assert done()["equipo"] and todo()[0] == "conducto"
        tool = route_tool.start(doc, view)
        _move(view, 50, y)
        _click(view, 50, y)                              # engancha a la boca del extractor
        assert tool.route.points[0][:2] == pytest.approx((500, y * 10))
        _click(view, 3700, y)
        tool.finish()
        if k == 0:
            assert done()["conducto"] and todo()[0] == "terminales"
        tool = place_tool.start(doc, view)
        for x in (500, 1300, 2100, 2900, 3650):         # cada 8 m: ninguna a 10 m o más de otra
            _move(view, x, y + 50)
            _click(view, x, y + 50)
        tool.finish()
    terms = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]
    assert len(terms) == 10 and done()["terminales"]

    # 8. Admisión natural: 10 persianas KOOLAIR 210-TA (1 por cada 100 m²) en las fachadas
    for x in (2000, 10000, 18000, 26000, 34000):
        for y in (0, 25000):
            objects.make_natural_opening(Vector(x, y, z_duct), doc)
    assert done()["admision"] and todo()[0] == "co"

    # 9. CO: reparto automático, central; cuadro de mando
    n = ambientes.auto_detectors(doc, f)
    assert n >= 5                                        # 1 cada 200 m² en 1000 m²
    objects.make_co_detector(Vector(1000, 1000, float(f.Cota) + 1500), doc, element="central")
    objects.make_fan_panel(Vector(1000, 2000, float(f.Cota) + 1500), doc)
    assert done()["co"] and done()["mando"] and todo()[0] == "salida"

    # 9 bis. Salida del aire de cada extractor (OCAS art. 20): a cubierta, lejos de huecos y sobre los edificios
    from redaire.gui import garage_outlet
    for s in garage_outlet.extractors(doc):
        garage_outlet.ensure_props(s)
        s.SalidaAire = "cubierta"
        s.SalidaDistanciaHueco, s.SalidaSobreEdificios = 5.0, 1.2
    assert done()["salida"] and todo()[0] == "calcular"

    # 10. Repartir caudal y calcular
    out = ambientes.distribute_garage(doc)
    assert out, "Repartir no ha repartido nada"
    nets = commands._networks(doc)
    assert nets and all(n.Name in objects.RESULTS for n in nets), [(n.Label, n.Estado, n.Name in objects.RESULTS) for n in nets]
    assert done()["calcular"] and todo()[0] == "revisar"

    # clase de presión de construcción según el ventilador elegido (presión máxima de su curva)
    from redaire.core import equipment as eq
    for n in nets:
        net_, r_ = objects.RESULTS[n.Name]
        fs = r_.fan_selection
        pmax = eq.fan_max_pressure(fs.family, fs.model, fs.setting)
        assert n.ClasePresionAuto and n.ClasePresion >= pmax and n.ClasePresion < 500, (n.ClasePresion, pmax)
        assert "según el ventilador" in r_.pressure_class_src
        assert all(s.thickness is not None for s in r_.segments.values() if s.section is not None), \
            [(s.id, s.section, s.thickness_src) for s in r_.segments.values() if s.thickness is None]

    # 11. Comprobar CTE: nada en NO CUMPLE; el caudal y las aberturas cumplen
    rep = ambientes.check_garage(doc)[0]
    bad = [(c.item, c.required, c.actual) for c in rep.checks if c.ok is False]
    assert not bad, bad
    by = {c.item: c for c in rep.checks}
    assert by["Caudal de extracción"].ok and by["Aberturas de extracción"].ok
    assert by["Separación entre aberturas de extracción más próximas"].ok
    salidas = [c for c in rep.checks if "altura sobre los edificios" in c.item or "tomas, ventanas" in c.item]
    assert salidas and all(c.ok for c in salidas), [(c.item, c.state) for c in salidas]
    html = ambientes.report_html(doc, [rep], str(tmp_path / "cte.html"))
    assert os.path.exists(html)
    guide_panel.mark(doc, "comprobado")
    assert done()["revisar"]

    # 11 bis. Ruido del extractor en la ventana del vecino (paso opcional de Pasos)
    from redaire.gui import noise_tool
    r0 = objects.RESULTS[nets[0].Name][1]
    assert r0.fan_sound is not None and r0.fan_sound.lwa.get("descarga"), "sin potencia sonora del extractor"
    from redaire.core.report import summary_rows
    rows_ = summary_rows(r0)
    assert any("LwA" in str(r[0]) for r in rows_), rows_
    nt = noise_tool.NoiseTool(doc, view)
    assert "VENTILADOR" in nt.panel.step.text()
    _click(view, 3000, 2400)                             # lejos de todo: avisa y sigue en el paso 1
    assert nt.fan is None and "ningún ventilador" in nt.panel.step.text()
    _click(view, 50, 750)                                # el extractor de la primera red
    assert nt.fan is not None and "VECINO" in nt.panel.step.text()
    _click(view, 50, 450)                                # ventana a ~3 m
    lev = nt.level
    assert lev is not None and lev.limit == 45.0 and nt.panel.dist.value() > 2.5   # residencial, de noche
    assert lev.status in ("CUMPLE", "NO CUMPLE")
    if lev.status == "NO CUMPLE":
        assert "silenciador" in lev.notes[0].lower()
    pt = nt.save_point()
    assert pt is not None and pt.Label == "RU-01" and done()["ruido"]
    nt.finish()
    nt = noise_tool.NoiseTool(doc, view)                 # rejillas en un local (aquí, las del garaje)
    nt.panel.r_room.setChecked(True)
    assert "REJILLAS" in nt.panel.step.text()
    _click(view, 500, 800)
    _click(view, 1300, 800)
    assert len(nt.terms) == 2 and "QUIEN ESCUCHA" in nt.panel.step.text()
    _click(view, 900, 1000)
    lev = nt.level                                       # rejillas KOOLAIR 22-5 (de partida en garaje)
    assert lev is not None and lev.limit is not None
    # el LwA de la 22-5 y el ruido del extractor que llega por el conducto (UNE-EN 12354-5)
    assert lev.parts and any("(ventilador)" in n_ for n_, _v in lev.parts), lev.parts
    assert {t.Modelo for t in terms} == {"KOOLAIR 22-5"}
    assert any("derivación" in n_ for n_ in lev.notes) and any("reflexión final" in n_ for n_ in lev.notes)
    assert any("UFC 3-450-01" in n_ for n_ in lev.notes)
    assert lev.status in ("CUMPLE", "NO CUMPLE")
    view.cbs[-1]({"Type": "SoKeyboardEvent", "State": "DOWN", "Key": "BACKSPACE"})   # quita el oyente
    assert nt.ear is None and nt.level is None
    nt.finish()

    # 12. Informe, BC3, DXF, IFC y lámina
    from redaire.core import load_config
    from redaire.core.bc3 import write_bc3
    from redaire.core.report_html import write_html
    res = [objects.RESULTS[n.Name] for n in nets]
    p = tmp_path / "informe.html"
    write_html([(r_, n.Label) for n, (_n, r_) in zip(nets, res)], str(p), doc.Name)
    assert p.exists() and "CÁLCULO" in p.read_text(encoding="utf-8")
    nb = write_bc3([(r_, n_.settings) for n_, r_ in res], str(tmp_path / "garaje.bc3"), "Garaje")
    assert nb > 0
    txt = (tmp_path / "garaje.bc3").read_text(encoding="cp1252", errors="replace")
    assert "PENDIENTE" not in txt.split("~C|RA1")[0] if "~C|RA1" in txt else True
    assert load_config(objects.CONFIG_PATH)

    # DXF de la planta (capas RA_*), lámina con cajetín y lo que irá al IFC
    from redaire.gui import export_dialog
    out = commands.plan_labels(doc, str(tmp_path), open_it=False)
    dxf = open(out[0], encoding="cp1252").read()
    for layer in ("RA_ZONA_GARAJE", "RA_DETECCION", "RA_ELECTRICO", "RA_CONDUCTOS", "RA_RUIDO"):
        assert f"\n{layer}\n" in dxf, layer
    sheets = commands.plan_sheets(doc, str(tmp_path), open_it=False)
    assert sheets and all(os.path.exists(x) for x in sheets)
    rows = dict(export_dialog.ifc_counts(doc))
    assert rows["Zonas de garaje → IfcSpace"] == 1 and rows["Tramos de conducto"] >= 2
    # al final, todos los pasos obligatorios hechos salvo los que se marcan al pulsar su botón
    assert set(todo()) <= {"informe", "bc3"}, todo()
    # dos redes de extracción en la planta, cada una con su ventilador
    assert len([n for n in nets if (n.TipoRed or "") == "extraccion"]) == 2


def test_dos_ventiladores_del_mismo_circuito_dos_redes():
    """Dos extractores, cada uno con su conducto: dos redes automáticas (una por ventilador). Lo que se dibuja
    después unido a la segunda va a la segunda."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects
    doc = App.newDocument("dos_redes")

    def line(a, b, name):
        o = doc.addObject("Part::Feature", name)
        o.Shape = Part.LineSegment(Vector(*a), Vector(*b)).toShape()
        o.addProperty("App::PropertyString", "RedAireCircuito")
        o.RedAireCircuito = "extraccion"
        return o
    for k, y in enumerate((0, 10000)):
        objects.make_source(Vector(0, y, 2800), doc, "extractor")
        line((0, y, 2800), (12000, y, 2800), f"Eje{k}")
        for x in (4000, 8000, 12000):
            objects.make_terminal(Vector(x, y, 2800), 1000, doc)
    commands.auto_calculate(doc, show=False)
    nets = commands._networks(doc)
    assert len(nets) == 2 and all(n.Estado.startswith("CÁLCULO") for n in nets), [n.Estado for n in nets]
    assert sorted(len(objects.auto_lines(doc, n)) for n in nets) == [1, 1]
    # un ramal nuevo desde el segundo conducto: va a la segunda red, sin romper la primera
    line((6000, 10000, 2800), (6000, 14000, 2800), "Ramal")
    objects.make_terminal(Vector(6000, 14000, 2800), 1000, doc)
    commands.auto_calculate(doc, show=False)
    second = next(n for n in nets if n.Origen and doc.getObject(n.Origen).Placement.Base.y == 10000)
    assert "Ramal" in [o.Name for o in objects.auto_lines(doc, second)]
    assert all(n.Estado.startswith("CÁLCULO") for n in commands._networks(doc))


def test_admision_natural_dice_cuantas_faltan(monkeypatch):
    """Al poner rejillas de admisión natural: cuántas lleva la planta, cuántas pide el HS 3 y la superficie útil."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import ambientes, floors, objects
    monkeypatch.setattr(App, "ParamGet", lambda path: type("P", (), {"__getattr__": lambda s, n: (
        lambda *a, **k: (a[1] if len(a) > 1 else None))})(), raising=False)
    doc = App.newDocument("adm_nat")
    ambientes.apply(doc, "garaje")
    f = floors.make_floor(doc, "Sótano 1", -3000.0)
    f.Plazas, f.SuperficieUtil = 20, 600.0
    objects.make_natural_opening(Vector(0, 0, -500), doc)
    txt = ambientes.natural_hint(doc, -500.0)
    assert "1 rejilla(s)" in txt and "hacen falta 6" in txt and "faltan 5" in txt and "4·q" in txt
