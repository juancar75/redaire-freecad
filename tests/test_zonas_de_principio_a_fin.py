# SPDX-License-Identifier: GPL-3.0-or-later
"""Zonas comunes de principio a fin, como lo haría un técnico nuevo siguiendo Pasos: Inicio → plantas y cubierta →
locales por clics → datos → extractor (pregunta el local) → conducto por clics → vertical hasta cubierta (pregunta
origen y destino) → rejilla dentro del local → rejillas en el muro → recuperador del gimnasio → compuertas →
comprobación CTE → informe, BC3, DXF e IFC. En cada paso, Pasos debe marcarlo hecho y proponer el siguiente."""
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

    def __getattr__(self, name):
        return lambda *a, **k: None


class _GuiDoc:
    def __init__(self, view):
        self.ActiveView = view

    def setEdit(self, *a):
        return True

    def resetEdit(self):
        pass

    def getObject(self, name):
        return None


def _click(view, x, y):
    view.cbs[-1]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (x, y)})


def _move(view, x, y):
    view.cbs[-1]({"Type": "SoLocation2Event", "Position": (x, y)})


def _enter(view):
    view.cbs[-1]({"Type": "SoKeyboardEvent", "State": "DOWN", "Key": "RETURN"})


def _dialogs(monkeypatch, tmp_path, said):
    """Los cuadros se aceptan con lo propuesto; los avisos se guardan para comprobar lo que lee el técnico."""
    from PySide6 import QtGui
    QD, QMB = QtWidgets.QDialog, QtWidgets.QMessageBox
    monkeypatch.setattr(QD, "exec", lambda self, *a: 1)
    monkeypatch.setattr(QD, "exec_", lambda self, *a: 1, raising=False)
    monkeypatch.setattr(QMB, "exec", lambda self, *a: (said.append(self.text()), QMB.StandardButton.Ok)[1])
    for name in ("warning", "information", "critical"):
        monkeypatch.setattr(QMB, name, staticmethod(lambda *a, **k: (said.append(a[2] if len(a) > 2 else ""),
                                                                      QMB.StandardButton.Ok)[1]))
    monkeypatch.setattr(QMB, "clickedButton", lambda self: self.defaultButton())
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", staticmethod(lambda *a, **k: True))


def _after_rec(todo):
    """Primer paso pendiente sin contar el del recuperador (el gimnasio lo tiene más adelante en esta prueba)."""
    return [k for k in todo if k != "recuperador"][0]


def test_zonas_comunes_de_principio_a_fin(monkeypatch, tmp_path):
    import FreeCAD as App
    import FreeCADGui as Gui
    from redaire.core import guide, locales as L, plantas
    from redaire.gui import (ambientes, commands, floor_wizard, floors, guide_panel, objects, place_tool,
                             riser_tool, route_tool, start, zonas)
    params = {}

    class _P:
        def __getattr__(self, name):
            if name.startswith("Get"):
                return lambda k, d=None: params.get(k, d)
            if name.startswith("Set"):
                return lambda k, v: params.__setitem__(k, v)
            return lambda *a, **k: None
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    said = []
    _dialogs(monkeypatch, tmp_path, said)
    view = _View()
    monkeypatch.setattr(Gui, "ActiveDocument", _GuiDoc(view), raising=False)
    monkeypatch.setattr(zonas, "setup_dialog", lambda doc, focus=None: None)

    def done():
        return guide.done_steps(guide_panel.state(doc))

    def todo():
        d = done()
        return [s.key for s in guide.steps_for("zonas_comunes") if not s.optional and not d.get(s.key)]

    # 1. Inicio: «Ventilación de zonas comunes»
    doc = start.start(None, "zonas_comunes")
    App.ActiveDocument = doc
    assert ambientes.current(doc) == "zonas_comunes" and todo()[0] == "locales", todo()

    # 2. Plantas: sótano, baja y dos plantas; y la cubierta con su plano (cota real)
    floor_wizard.apply_plan(doc, plantas.plan(1, 2, baja=True, libre=2700.0))
    sot = floors.floors(doc)[0]
    roof = floors.make_floor(doc, "Cubierta", 9300.0)
    floors.mark_roof(roof)
    floors.activate(sot)

    # 3. Locales por clics en el sótano: basuras (extractor), CT (natural) y gimnasio (recuperador)
    def room(pts):
        tool = zonas.start(doc, view)
        for x, y in pts:
            _click(view, x / 10, y / 10)
        _enter(view)
        return tool.result
    bas = room([(0, 0), (3000, 0), (3000, 2500), (0, 2500)])
    ct = room([(6000, 0), (10000, 0), (10000, 4000), (6000, 4000)])
    gym = room([(0, 6000), (8000, 6000), (8000, 12000), (0, 12000)])
    assert bas is not None and abs(bas.Area - 7.5) < 0.01 and done()["locales"], todo()

    # 4. Tipo y datos de cada local
    zonas.apply_rows(doc, {bas.Name: {"Tipo": L.TYPES["basuras"][0],
                                      "VentilacionNatural": False, "Altura": 2.7},
                           ct.Name: {"Tipo": L.TYPES["ct"][0], "PotenciaTrafoKVA": 630.0, "Compania": "i-DE",
                                     "VentilacionNatural": True, "Altura": 2.7},
                           gym.Name: {"Tipo": L.TYPES["gimnasio"][0], "Personas": 30, "Altura": 2.7,
                                     "ConRecuperador": True}})
    assert zonas.kind_of(bas) == "basuras" and zonas.kind_of(ct) == "ct" and zonas.kind_of(gym) == "gimnasio"
    assert done()["locales_datos"], todo()
    assert todo()[0] == "equipo", todo()
    assert [r.Label for r in zonas.rooms(doc)] == ["Basuras Sótano 1", "CT Sótano 1", "Gimnasio Sótano 1"]
    z = float(sot.Cota) + float(sot.AlturaInstalacion)

    # 5. Extractor: el botón pregunta el local (solo los de extracción mecánica) y propone la serie
    commands.COMMANDS["RedAire_Source"].Activated()
    _click(view, 350, 125)                           # junto al basuras, en el patinillo
    ex = next(o for o in doc.Objects if hasattr(o, "FuncionGaraje"))
    assert ex.Label == "EX-Basuras Sótano 1" and ex.Local == bas.Label and ex.Catalogo.startswith("S&P")
    assert (ex.Placement.Base.x, ex.Placement.Base.y, ex.Placement.Base.z) == pytest.approx((3500, 1250, z))
    assert done()["equipo"] and _after_rec(todo()) == "conducto", todo()

    # 6. Conducto desde el extractor hasta dentro del basuras
    tool = route_tool.start(doc, view)
    _move(view, 350, 125)
    _click(view, 350, 125)
    _click(view, 150, 125)
    tool.finish()
    assert done()["conducto"] and _after_rec(todo()) == "terminales", todo()

    # 7. Rejilla de extracción dentro del basuras (KOOLAIR 22-5 de partida)
    tool = place_tool.start(doc, view)
    _move(view, 150, 125)
    _click(view, 150, 125)
    tool.finish()
    terms = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]
    assert len(terms) == 1 and terms[0].Modelo == "KOOLAIR 22-5", [t.Modelo for t in terms]
    assert done()["terminales"] and _after_rec(todo()) == "admision", todo()

    # 8. Aporte: rejilla en el muro del basuras (V60, la propuesta) y 210-TA en la fachada del CT (natural)
    commands.COMMANDS["RedAire_RoomVent"].Activated()
    _click(view, 150, 250)                           # muro superior del basuras
    nat = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_NaturalOpening"]
    assert len(nat) == 1 and nat[0].ModeloRejilla == objects.V60 and nat[0].Medida, [o.Label for o in nat]
    assert done()["admision"], todo()
    commands.CmdRoomVent.last = "KOOLAIR 210-TA"
    commands.COMMANDS["RedAire_RoomVent"].Activated()
    _click(view, 1000, 200)                          # fachada este del CT
    nat_ct = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_NaturalOpening"
              and zonas._in_room(doc, ct, tuple(o.Placement.Base), zonas.WALL_MM)]
    assert {o.Posicion for o in nat_ct} == {"inferior", "superior"}, [(o.Label, o.Posicion) for o in nat_ct]

    # 9. Recuperador del gimnasio: pregunta el local y pide el clic
    commands.COMMANDS["RedAire_Recovery"].Activated()
    _click(view, 400, 900)
    rec = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Recovery"]
    assert len(rec) == 1 and rec[0].Local == gym.Label and done()["recuperador"], todo()

    # 10. Vertical hasta cubierta: origen el basuras, destino la cubierta con su plano; boca a 4 m en planta
    commands.COMMANDS["RedAire_RoofRiser"].Activated()
    _click(view, 350, 125)                           # clic 1: el patinillo, junto al conducto
    _click(view, 350, 525)                           # clic 2: en el plano de cubierta
    v, = riser_tool.roof_verticals(doc)
    assert v.Origen == bas.Label and not v.CubiertaEstimada and v.CotaCubierta == pytest.approx(9300.0)
    assert v.Shape.Vertexes[-1].Point.z == pytest.approx(10300.0) and done()["vertical"]
    said.clear()
    commands.auto_calculate(doc, show=False)
    nets = commands._networks(doc)
    ext = next(n for n in nets if n.TipoRed == "extraccion")
    _n, r0 = objects.RESULTS[ext.Name]
    outlet = next(t for t in r0.terminals.values() if t.name.startswith("Boca de expulsión"))
    grille = next(t for t in r0.terminals.values() if t is not outlet)
    assert r0.q_total == pytest.approx(grille.q) and outlet.q == pytest.approx(grille.q)   # la descarga lleva todo
    assert r0.fan_dp_required == pytest.approx(grille.dp_total + outlet.dp_total)
    assert not [w for w in r0.warnings if "fondo de saco" in w or "sin caudal" in w or "SUA" in w], r0.warnings
    rec_nets = [n for n in nets if n is not ext]
    assert all(n.Estado.startswith("PENDIENTE") for n in rec_nets), [n.Estado for n in rec_nets]

    # 11. Compuertas cortafuegos: el CT (riesgo especial) es sector; el conducto del basuras no lo cruza
    from redaire.gui import fire_tool
    cs, notes = fire_tool.find(doc)
    assert [(c.element, c.rating) for c in cs] == [("local Basuras Sótano 1", "EI 90")], (cs, notes)
    out = fire_tool.run(doc)
    cf, = out["compuertas"]
    _n, r0 = objects.RESULTS[ext.Name]
    assert any("FDR-3G" in f_.source and f_.dp > 0 for f_ in r0.fittings.values()) and cf.Label == "CF-01"

    # 12. Comprobación CTE: reparte el caudal exigido, calcula y abre el informe
    checks = zonas.run_check(doc)
    by = {c.room: {i[0]: (i[1], i[2]) for i in c.items} for c in checks}
    bad = {k: [(a, b) for a, b in v.items() if b[0] == "NO CUMPLE"] for k, v in by.items()}
    assert not any(bad.values()), bad
    assert by["Basuras Sótano 1"]["Conducto de extracción exclusivo"][0] == "CUMPLE"
    assert by["Gimnasio Sótano 1"]["Extracción"][0] == "PENDIENTE"          # sus redes aún sin rejillas
    assert done()["revisar"] and set(todo()) <= {"informe", "bc3"}, todo()

    # 13. Informe de la red, BC3, DXF de la planta (locales, boca de expulsión) e IFC
    from redaire.core.bc3 import write_bc3
    from redaire.core.report_html import write_html
    from redaire.gui import export_dialog
    nets = [n for n in commands._networks(doc) if n.Name in objects.RESULTS]
    res = [objects.RESULTS[n.Name] for n in nets]
    p = tmp_path / "informe.html"
    write_html([(r_, n.Label) for n, (_n, r_) in zip(nets, res)], str(p), doc.Name)
    html = p.read_text(encoding="utf-8")
    assert "Boca de expulsión" in html and "salida libre" in html
    nb = write_bc3([(r_, n_.settings) for n_, r_ in res], str(tmp_path / "zonas.bc3"), "Zonas comunes")
    bc3 = (tmp_path / "zonas.bc3").read_text(encoding="cp1252", errors="replace")
    assert nb > 0 and "FDR-3G" in bc3
    out = commands.plan_labels(doc, str(tmp_path), open_it=False)
    dxf = "".join(open(x, encoding="cp1252", errors="replace").read() for x in out)
    for layer in ("RA_LOCALES", "RA_EXPULSION", "RA_ADMISION_NATURAL", "RA_ACCESORIOS"):
        assert f"\n{layer}\n" in dxf, layer
    rows = dict(export_dialog.ifc_counts(doc))
    assert rows["Locales de zonas comunes → IfcSpace"] == 3 and rows["Compuertas"] == 1 and rows["Recuperadores"] == 1
    assert not said, said
