# SPDX-License-Identifier: GPL-3.0-or-later
"""Prueba de humo de la GUI con un FreeCAD simulado y Qt sin pantalla.

Comprueba el cableado (objetos -> red -> cálculo -> tablas). La geometría 3D
real y la integración con FreeCAD hay que probarlas dentro de FreeCAD.
"""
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


@pytest.fixture()
def demo():
    from redaire.gui.demo import build_demo
    doc = build_demo()
    net = [o for o in doc.Objects if getattr(o, "Proxy", None) and o.Proxy.Type == "RedAire_Network"][0]
    return doc, net


def test_demo_network_calculates(demo):
    doc, net = demo
    assert net.Estado.startswith("CÁLCULO") and "INCOMPLETO" not in net.Estado, net.Estado
    assert net.CaudalTotal == pytest.approx(2450)
    assert net.PresionCritica == pytest.approx(48.3, abs=0.1)  # mismo valor que la CLI
    assert len(net.Shape.children) == 11 + _n_fittings_3d(net) + 7   # tramos + piezas + 7 terminales


def _n_fittings_3d(net_obj):
    """Número de piezas 3D que debe dibujar la red (según el plan del motor)."""
    from redaire.core import load_config
    from redaire.core.geom3d import plan
    from redaire.gui import objects
    n, res = objects.RESULTS[net_obj.Name]
    pl = plan(n, res, load_config())
    assert pl.fittings, "la red de ejemplo tiene codos y reducciones"
    return len(pl.fittings) + len([r for r in res.registros if r.a])     # + registros UNE-EN 12097


def test_terminal_off_network_is_ignored(demo):
    from FreeCAD import Vector
    from redaire.gui import objects
    doc, net = demo
    objects.make_terminal(Vector(50000, 0, 0), 999, doc)
    doc.recompute()
    assert net.CaudalTotal == pytest.approx(2450)


def test_rectangular_and_oval_build(demo):
    doc, net = demo
    for shape in ("rectangular", "oval"):
        net.Forma = shape
        net.AlturaFija = 250.0
        doc.recompute()
        assert net.Estado.startswith("CÁLCULO"), net.Estado
        assert len(net.Shape.children) == 11 + _n_fittings_3d(net) + 7


def test_missing_source_goes_to_free_end(demo):
    doc, net = demo
    doc.Objects = [o for o in doc.Objects if getattr(o, "Proxy", None) is None or o.Proxy.Type != "RedAire_Source"]
    doc.recompute()
    assert net.Estado.startswith("CÁLCULO"), net.Estado
    assert any("extremo libre" in w for w in objects_results(net).warnings)


def objects_results(net):
    from redaire.gui import objects
    return objects.RESULTS[net.Name][1]


def test_results_dock_and_panel(demo):
    from redaire.gui import panels
    doc, net = demo
    panels.show_results(net)
    w = panels.Gui.getMainWindow().findChild(QtWidgets.QDockWidget, panels.DOCK_NAME).widget()
    assert w.tables["seg"].rowCount() == 11
    assert w.tables["term"].rowCount() == 7
    assert w.tables["fit"].rowCount() == 10

    p = panels.NetworkTaskPanel(net)
    p.system.setCurrentIndex(p.system.findData("retorno"))
    assert p.vmain.value() == 4.0 and p.vbranch.value() == 3.0
    p.shape.setCurrentIndex(p.shape.findData("rectangular"))
    # campos según lo elegido: CLIMAVER enseña su panel y quita la chapa
    p.w["TipoConducto"].setCurrentIndex(p.w["TipoConducto"].findData("climaver"))
    assert not p.w["ProductoClimaver"].isHidden() and p.w["Material"].isHidden()
    p.w["TipoConducto"].setCurrentIndex(p.w["TipoConducto"].findData("sin_aislar"))
    assert p.w["ProductoClimaver"].isHidden() and not p.w["Material"].isHidden()
    assert p.w["EspesorAislamiento"].isHidden()
    p.height.setValue(300)
    assert p.accept()
    assert net.Forma == "rectangular" and net.AlturaFija == 300 and net.TipoRed == "retorno"
    res = panels.RESULTS[net.Name][1]
    assert res.pressure == -500
    assert all(s.section.b == 300 for s in panels.RESULTS[net.Name][1].segments.values())


def _route_doc(extra_end=False):
    import FreeCAD as App
    import Part
    doc = App.newDocument("ruta")
    pts = [((0, 0, 2800), (8000, 0, 2800)), ((4000, 0, 2800), (4000, 3000, 2800))]
    if extra_end:
        pts.append(((8000, 0, 2800), (8000, -3000, 2800)))
    for i, (a, b) in enumerate(pts):
        o = doc.addObject("Part::Feature", f"Linea{i}")
        o.Shape = Part.LineSegment(App.Vector(*a), App.Vector(*b)).toShape()
    return doc


def test_route_grilles_calculate():
    """Dibujo ruta, pongo rejillas (una a mitad de tramo) y calcula sin crear red ni ventilador."""
    from FreeCAD import Vector
    from redaire.gui import commands, objects
    doc = _route_doc()
    for p in [(8000, 0, 2800), (4000, 3000, 2800), (6000, 0, 2800)]:
        objects.make_terminal(Vector(*p), 400, doc)
    net = commands.auto_calculate(doc, show=False)
    assert net is not None and net.LineasAuto
    assert net.Estado.startswith("CÁLCULO"), net.Estado
    assert net.CaudalTotal == pytest.approx(1200)
    _, res = objects.RESULTS[net.Name]
    assert any("extremo libre" in w for w in res.warnings)
    assert len(net.Elementos) == 3


def test_route_needs_fan_when_several_free_ends():
    from FreeCAD import Vector
    from redaire.gui import commands, objects
    doc = _route_doc(extra_end=True)
    objects.make_terminal(Vector(4000, 3000, 2800), 400, doc)
    net = commands.auto_calculate(doc, show=False)
    assert net.Estado.startswith("ERROR") and "extremos sin rejilla" in net.Estado
    objects.make_source(Vector(0, 0, 2800), doc)
    objects.make_terminal(Vector(8000, -3000, 2800), 400, doc)
    commands.auto_calculate(doc, show=False)
    assert net.Estado.startswith("CÁLCULO"), net.Estado


def test_help_dialog():
    from redaire import __version__
    from redaire.gui import help as rhelp
    d = rhelp.HelpDialog()
    assert __version__ in d.windowTitle()
    assert "Flujo rápido" in d.view.toPlainText()


def test_extra_loss_and_size_edit(demo):
    from FreeCAD import Vector
    from redaire.gui import commands, objects, panels
    doc, net = demo
    base = net.PresionCritica
    term = [o for o in doc.Objects if getattr(o, "Proxy", None) and o.Proxy.Type == "RedAire_Terminal"][0]
    objects.make_extra_loss(Vector(*term.Placement.Base), 40, "silenciador", doc)
    commands.auto_calculate(doc, show=False)
    assert net.PresionCritica >= base  # está en un ramal: el crítico no baja
    _, res = objects.RESULTS[net.Name]
    assert any(f.kind == "adicional" and f.dp == 40 for f in res.fittings.values())

    panels.show_results(net)
    w = panels.Gui.getMainWindow().findChild(QtWidgets.QDockWidget, panels.DOCK_NAME).widget()
    t = w.tables["seg"]
    item = t.item(0, w.SIZE_COL)
    item.setText("Ø800")                     # edición del usuario -> fija y recalcula
    _, res = objects.RESULTS[net.Name]
    s = res.segments[t.item(0, 0).text()]
    assert s.section.label() == "Ø800" and s.locked
    w.lock_all()
    assert len(net.MedidasFijas) == 11
    w.resize_all()
    assert net.MedidasFijas == []
    _, res = objects.RESULTS[net.Name]
    assert not any(s.locked for s in res.segments.values())


def test_two_circuits_same_document_and_bc3(tmp_path):
    """Impulsión (líneas seleccionadas) y retorno (resto de líneas) en el mismo documento."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects, panels
    doc = App.newDocument("dos")
    def line(name, a, b):
        o = doc.addObject("Part::Feature", name)
        o.Shape = Part.LineSegment(Vector(*a), Vector(*b)).toShape()
        return o
    imp = [line("I1", (0, 0, 2800), (6000, 0, 2800))]
    line("R1", (0, 2000, 2800), (6000, 2000, 2800))
    objects.make_terminal(Vector(6000, 0, 2800), 500, doc)
    objects.make_terminal(Vector(6000, 2000, 2800), 500, doc)
    n_imp = objects.make_network(imp, doc)
    n_imp.Planta, n_imp.Circuito = "Sótano 1", "UTA-01"
    commands.auto_calculate(doc, show=False)          # crea la red automática con el resto
    nets = commands._networks(doc)
    assert len(nets) == 2
    n_ret = [n for n in nets if n.LineasAuto][0]
    n_ret.TipoRed = "retorno"
    commands.auto_calculate(doc, show=False)
    assert len(commands._networks(doc)) == 2
    assert [o.Name for o in n_ret.Lineas] == ["R1"]
    assert n_imp.CaudalTotal == pytest.approx(500) and n_ret.CaudalTotal == pytest.approx(500)
    path = panels.export_bc3_dialog(commands._networks(doc), path=str(tmp_path / "obra.bc3"))
    text = open(path, encoding="cp1252").read()
    assert "Impulsión · Sótano 1 · UTA-01" in text and "Retorno" in text


def test_recuperador_with_four_networks(tmp_path):
    """Cuatro circuitos + recuperador: se enlazan por tipo, se comprueba y sale en el BC3."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects, panels
    doc = App.newDocument("recup")
    nets = {}
    for i, kind in enumerate(("impulsion", "admision", "retorno", "expulsion")):
        y = i * 3000
        o = doc.addObject("Part::Feature", f"L{i}")
        o.Shape = Part.LineSegment(Vector(0, y, 2800), Vector(5000, y, 2800)).toShape()
        objects.make_terminal(Vector(5000, y, 2800), 1500, doc)
        n = objects.make_network([o], doc)
        n.TipoRed = kind
        nets[kind] = n
    rec = objects.make_recovery(Vector(-1000, 0, 2800), doc)
    assert rec.RedImpulsion is nets["impulsion"] and rec.RedRetorno is nets["retorno"]
    rec.Familia = "ARFIT ECOEVO 3"                      # cambia modelos y filtros
    assert "ECOEVO 3 40" in rec.getEnumerationsOfProperty("Modelo")
    assert rec.FiltroImpulsion in rec.getEnumerationsOfProperty("FiltroImpulsion")
    commands.auto_calculate(doc, show=False)
    assert rec.Estado == "CUMPLE" and rec.ModeloElegido == "ECOEVO 3 40" and rec.MargenImpulsion > 0
    assert "Impulsión: Ø450" in rec.Bocas
    starts = objects.start_lines(rec, ["impulsion"])
    assert len(starts) == 1 and objects.line_system(starts[0]) == "impulsion"
    rows = panels.equipment_rows(doc)
    assert any(r[0] == "Estado" and r[1] == "CUMPLE" for r in rows)
    path = panels.export_bc3_dialog(commands._networks(doc), path=str(tmp_path / "r.bc3"))
    text = open(path, encoding="cp1252").read()
    assert "~C|RA5#||Equipos|" in text and "ECOEVO 3 40" in text


def test_catalog_fan_on_network(tmp_path):
    """Extracción de garaje con caja CHGT de catálogo: selección de ángulo y partida en el BC3."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects, panels
    doc = App.newDocument("garaje")
    o = doc.addObject("Part::Feature", "L")
    o.Shape = Part.LineSegment(Vector(0, 0, 2500), Vector(20000, 0, 2500)).toShape()
    t = objects.make_terminal(Vector(20000, 0, 2500), 20000, doc)
    t.PerdidaPropia = 30.0
    src = objects.make_source(Vector(0, 0, 2500), doc)
    src.Catalogo = "S&P CHGT"
    assert "auto" in src.getEnumerationsOfProperty("ModeloVentilador")
    src.TemperaturaHumos = "400ºC/2h"
    net = objects.make_network([o], doc)
    net.TipoRed = "extraccion"
    commands.auto_calculate(doc, show=False)
    fs = objects.RESULTS[net.Name][1].fan_selection
    assert fs is not None and fs.status == "CUMPLE" and "400ºC/2h" in fs.model and fs.motor_kw
    src.ModeloVentilador = fs.model                    # al fijar modelo, aparecen sus ángulos
    assert fs.setting in src.getEnumerationsOfProperty("Ajuste")
    rows = panels.equipment_rows(doc)
    assert any("Ventilador de catálogo" in r[0] for r in rows)
    path = panels.export_bc3_dialog([net], path=str(tmp_path / "g.bc3"))
    assert "Ventilador S&P CHGT" in open(path, encoding="cp1252").read()


def test_make_bim_groups_and_regeneration(demo):
    from redaire.gui import bim
    doc, net = demo
    info = bim.make_bim(doc)
    comps = bim.bim_components(doc)
    types = sorted({c.IfcType for c in comps})
    assert types == ["Air Terminal", "Duct Fitting", "Duct Segment", "Fan"]
    assert info["elementos"] == len(comps) and sum(c.IfcType == "Air Terminal" for c in comps) == 7
    seg = [c for c in comps if c.IfcType == "Duct Segment"][0]
    assert "RedAire_Calculo;;" in seg.IfcProperties["Caudal_m3h"]
    assert ";;a,SINK," in seg.IfcProperties["Puertos"] and ">" in seg.IfcProperties["Conexiones"]
    n_objs = len(doc.Objects)
    bim.make_bim(doc)                                   # regenerar no duplica
    assert len(doc.Objects) == n_objs and len(bim.bim_components(doc)) == len(comps)


def test_damper_object_with_smacna_method():
    """Compuerta de regulación en FreeCAD (simulado): Tipo/Metodo/Angulo/Lamas llegan al cálculo y al 3D."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects
    doc = App.newDocument("comp")
    lines = []
    for i, (a, b) in enumerate((((0, 0, 2800), (3000, 0, 2800)), ((3000, 0, 2800), (6000, 0, 2800)))):
        o = doc.addObject("Part::Feature", f"E{i}")
        o.Shape = Part.LineSegment(Vector(*a), Vector(*b)).toShape()
        lines.append(o)
    objects.make_terminal(Vector(6000, 0, 2800), 800, doc)
    net = objects.make_network(lines, doc)
    objects.make_source(Vector(0, 0, 2800), doc)
    d = objects.make_extra_loss(Vector(3000, 0, 2800), 0, "CR-1", doc, kind="compuerta de regulación",
                                method="mariposa", angle=10)
    assert d.Tipo == "compuerta de regulación" and d.Metodo == "mariposa"
    commands.auto_calculate(doc, show=False)
    _, res = objects.RESULTS[net.Name]
    f = next(f for f in res.fittings.values() if f.kind == "adicional")
    assert f.k == pytest.approx(0.52) and "14-18 A" in f.source and f.dp > 0


class _FakeView:
    """Vista en planta: 1 píxel = 10 mm, mirando hacia -Z."""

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
        self.cbs.remove(cb)


def test_route_tool_draws_tee_riser_and_calculates():
    """Trazar conducto con eventos simulados: origen, tramo, montante, ramal desde el tramo y fin."""
    import FreeCAD as App
    from redaire.gui import objects, route_tool
    doc = App.newDocument("trazado")
    view = _FakeView()
    tool = route_tool.start(doc, view)
    tool.set_height(2800)

    def click(x, y):
        view.cbs[0]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (x, y)})

    def move(x, y):
        view.cbs[0]({"Type": "SoLocation2Event", "Position": (x, y)})

    click(0, 0)                         # origen (0, 0, 2800)
    move(600, 8)                        # casi en X: se alinea
    click(600, 8)                       # (6000, 0, 2800)
    tool.panel.rise.setValue(400)
    tool.on_key("D")                    # montante -400
    move(600, 300)
    for k in "3000":
        tool.on_key(k)
    tool.panel._length()                # 3000 mm hacia +Y
    assert tool.route.last == pytest.approx((6000, 3000, 2400))
    tool.on_key("ESCAPE")
    lines = [o for o in doc.Objects if o.Name.startswith("Conducto")]
    assert len(lines) == 3 and not [o for o in doc.Objects if o.Name.startswith("RedAire_Trazando")]
    nets = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Network"]
    assert len(nets) == 1 and view.cbs == []

    # segunda pasada: ramal que sale de mitad del primer tramo -> te
    tool = route_tool.start(doc, view)
    assert len(tool.route.existing) == 3
    click(300, 3)                       # en el interior del tramo (3000, 0, 2800)
    assert tool.route.starts[-1].kind == "en tramo"
    click(305, -250)                    # se alinea con Y: (3000, -2500, 2800)
    from FreeCAD import Vector
    objects.make_source(Vector(0, 0, 2800), doc)
    objects.make_terminal(Vector(6000, 3000, 2400), 400, doc)
    objects.make_terminal(Vector(3000, -2500, 2800), 400, doc)
    tool.finish()
    net = nets[0]
    _, res = objects.RESULTS[net.Name]
    assert len(res.segments) == 5       # el primer tramo partido en dos + montante + 2
    assert any(f.kind == "derivacion" for f in res.fittings.values())
    assert sum(f.kind == "codo" for f in res.fittings.values()) == 2


def test_place_tool_puts_diffusers_and_connects_them():
    """Colocar y conectar: dos difusores DF-RO en el techo, uno deshecho y otro manual conectado aparte."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import objects, place_tool
    doc = App.newDocument("colocar")
    o = doc.addObject("Part::Feature", "Principal")
    o.Shape = Part.LineSegment(Vector(0, 0, 2800), Vector(10000, 0, 2800)).toShape()
    objects.make_source(Vector(0, 0, 2800), doc)
    objects.make_terminal(Vector(10000, 0, 2800), 300, doc)
    view = _FakeView()
    tool = place_tool.start(doc, view)
    tool.panel.kind.setCurrentText("difusor")
    tool.panel.model.setCurrentText("KOOLAIR DF-RO")
    tool.panel.flow.setValue(250)
    tool.panel.height.setValue(2400)

    def click(x, y):
        view.cbs[0]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (x, y)})

    click(300, 200)                   # (3000, 2000) -> te en x=3000
    click(600, -150)                  # (6000, -1500)
    click(800, 100)
    tool.on_event({"Type": "SoKeyboardEvent", "Key": "BACKSPACE", "State": "DOWN"})   # deshace el tercero
    assert len(tool.placed) == 2
    term = tool.placed[0][0]
    lat = place_tool.lateral_for("KOOLAIR DF-RO", 250)          # medida que elegirá el cálculo (16)
    assert lat == {"half": 370 / 2 + 30, "z_off": 150, "top": 300, "d": 199}
    # llega en horizontal a la boca del plenum, mirando al conducto (de +Y hacia el difusor)
    assert tuple(term.Placement.Base) == pytest.approx((3000, 2000 - lat["half"], 2400 + 150))
    tool.on_event({"Type": "SoKeyboardEvent", "Key": "ESCAPE", "State": "DOWN"})
    assert view.cbs == []
    net = [x for x in doc.Objects if objects.proxy_type(x) == "RedAire_Network"][0]
    _, res = objects.RESULTS[net.Name]
    assert res.q_total == pytest.approx(800)
    assert sum(f.kind == "derivacion" for f in res.fittings.values()) >= 2
    assert all(t.model == "KOOLAIR DF-RO" for t in res.terminals.values() if t.q == 250)

    # terminal colocado fuera de la ruta y conectado después
    t = objects.make_terminal(Vector(8000, 1000, 2700), 200, doc)
    made, notes = place_tool.connect_terminal_obj(doc, t, place_tool.existing_lines(doc), drop=0.0)
    assert len(made) == 2 and tuple(t.Placement.Base) == pytest.approx((8000, 1000, 2700))

    # botón «Flexible a difusores»: lo pone y, pulsado otra vez, lo quita
    from redaire.gui import commands
    commands.COMMANDS["RedAire_Flex"].Activated()
    assert net.FlexibleDifusores and objects.RESULTS[net.Name][1].flex
    r = objects.RESULTS[net.Name][1]
    for x in r.flex:                        # más de 1,5 m solo si el tramo del difusor ya lo es, con aviso
        assert x["m"] <= 1.5 + 1e-6 or (len(x["tramos"]) == 1 and any(x["terminal"] in w and "1,5" in w
                                                                         for w in r.warnings))
    commands.COMMANDS["RedAire_Flex"].Activated()
    assert not net.FlexibleDifusores and not objects.RESULTS[net.Name][1].flex


def test_series_tool_grilles_and_diffusers_then_report(tmp_path):
    """Terminales en conducto: 4 rejillas laterales y 3 difusores en otro tramo; calcular e informe."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects, series_tool
    doc = App.newDocument("serie")
    main = doc.addObject("Part::Feature", "Principal")
    main.Shape = Part.LineSegment(Vector(0, 0, 3000), Vector(13000, 0, 3000)).toShape()
    objects.make_source(Vector(0, 0, 3000), doc)
    ducts = [(((0, 0, 3000), (13000, 0, 3000)), main)]
    made, notes = series_tool.apply(doc, ducts, "rejilla", "KOOLAIR 20-DH", 4, 450, "alterno",
                                    3000, 1000, 450, 1500, 2600)
    assert [t.Label for t in made] == ["R-01", "R-02", "R-03", "R-04"]
    assert all(t.Modelo == "KOOLAIR 20-DH" and t.Tipo == "rejilla" for t in made)
    cuellos = [o for o in doc.Objects if o.Label.startswith("Cuello")]
    assert len(cuellos) == 4
    net = commands.auto_calculate(doc, show=False)
    net.Forma, net.AlturaFija = "rectangular", 300.0
    net.VmaxTronco, net.VmaxRamal, net.FriccionObjetivo = 4.0, 3.0, 0.5
    path = commands.calculate_and_report(doc, str(tmp_path / "informe.html"), open_it=False)
    text = open(path, encoding="utf-8").read()
    assert "camino crítico primero" in text and "R-04" in text and "KOOLAIR 20-DH" in text
    _, res = objects.RESULTS[net.Name]
    assert sum("cuello de rejilla" in s.size_src for s in res.segments.values()) == 4
    # difusores en un segundo conducto, conectados a ESE conducto
    doc2 = App.newDocument("serie2")
    d = doc2.addObject("Part::Feature", "Principal")
    d.Shape = Part.LineSegment(Vector(0, 0, 3200), Vector(9000, 0, 3200)).toShape()
    objects.make_source(Vector(0, 0, 3200), doc2)
    made, notes = series_tool.apply(doc2, [(((0, 0, 3200), (9000, 0, 3200)), d)], "difusor",
                                    "KOOLAIR DF-RO", 3, 250, "ambos", 1500, 1500, 500, 2000, 2600)
    assert len(made) == 6 and all(t.Label.startswith("D-") for t in made)
    net2 = commands.auto_calculate(doc2, show=False)
    assert net2.Estado.startswith("CÁLCULO"), net2.Estado
    assert commands.calculate_and_report(doc2, str(tmp_path / "i2.html"), open_it=False)


def test_new_commands_have_shortcuts():
    from redaire.gui import commands
    accels = [c.GetResources().get("Accel") for c in commands.COMMANDS.values()]
    accels = [a for a in accels if a]
    assert len(accels) == len(set(accels)) and "R, R" in accels and "R, C" in accels


def test_supply_and_return_circuits_never_join():
    """Impulsión y retorno trazados en el mismo documento: cada uno a su red, sin unirse aunque se toquen."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import commands, objects, route_tool, series_tool
    doc = App.newDocument("circuitos")
    view = _FakeView()

    def click(x, y):
        view.cbs[0]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (x, y)})

    tool = route_tool.start(doc, view)
    tool.panel.circuit.setCurrentIndex(tool.panel.circuit.findData("impulsion"))
    tool.set_height(3000)
    click(0, 0)
    click(1200, 0)                       # impulsión (0,0)→(12000,0)
    tool.finish()
    tool = route_tool.start(doc, view)
    tool.panel.circuit.setCurrentIndex(tool.panel.circuit.findData("retorno"))
    assert tool.system == "retorno" and tool.route.existing == []      # no se engancha a impulsión
    tool.set_height(3000)
    click(600, 0)                        # arranca encima del conducto de impulsión...
    click(600, 800)                      # ...y no crea te: (6000,0)→(6000,8000)
    tool.finish()
    lines = [o for o in doc.Objects if o.Name.startswith("Conducto")]
    assert sorted(objects.line_system(o) for o in lines) == ["impulsion", "retorno"]
    objects.make_source(Vector(0, 0, 3000), doc)
    objects.make_source(Vector(6000, 8000, 3000), doc)
    main = next(o for o in lines if objects.line_system(o) == "impulsion")
    ret = next(o for o in lines if objects.line_system(o) == "retorno")
    series_tool.apply(doc, [(((0, 0, 3000), (12000, 0, 3000)), main)], "rejilla", "KOOLAIR 20-DH",
                      3, 400, "izquierda", 2000, 1000, 450, 0, 0)
    made, _ = series_tool.apply(doc, [(((6000, 8000, 3000), (6000, 0, 3000)), ret)], "rejilla",
                                "KOOLAIR 22-5", 2, 400, "izquierda", 2000, 1500, 450, 0, 0)
    cuellos = [o for o in doc.Objects if o.Label.startswith("Cuello")]
    assert sorted({objects.line_system(o) for o in cuellos}) == ["impulsion", "retorno"]
    commands.auto_calculate(doc, show=False)
    nets = {n.TipoRed: n for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"}
    assert set(nets) == {"impulsion", "retorno"}
    for tipo, n in nets.items():
        _, res = objects.RESULTS[n.Name]
        assert len(res.terminals) == (3 if tipo == "impulsion" else 2)
        assert not any("no está sobre la ruta" in w for w in res.warnings)
    # cada red solo tiene sus propias líneas
    assert set(nets["retorno"].Lineas) & set(nets["impulsion"].Lineas) == set()


def test_models_filtered_by_circuit():
    from redaire.gui import objects
    sup = objects.models_for_system("impulsion")
    ret = objects.models_for_system("retorno")
    assert "KOOLAIR 20-DH" in sup and "KOOLAIR 20-DH" not in ret
    assert "KOOLAIR 22-5" in ret and "KOOLAIR 22-5" not in sup
    assert "manual" in sup and "manual" in ret


def test_old_auto_network_takes_new_lines_of_its_type():
    """Documento antiguo (red automática sin circuito): lo que se traza de su tipo se une a ella."""
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects
    doc = _route_doc()                                  # líneas de Draft, sin circuito
    for p in [(8000, 0, 2800), (4000, 3000, 2800)]:
        objects.make_terminal(Vector(*p), 400, doc)
    net = commands.auto_calculate(doc, show=False)
    assert net.SistemaLineas == "" and net.TipoRed == "impulsion"
    o = doc.addObject("Part::Feature", "Conducto")
    o.Shape = Part.LineSegment(Vector(8000, 0, 2800), Vector(8000, 2000, 2800)).toShape()
    objects.tag_line(o, "impulsion")
    commands.auto_calculate(doc, show=False)
    nets = [n for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"]
    assert len(nets) == 1 and o in objects.auto_lines(doc, net)
    r = doc.addObject("Part::Feature", "Conducto")
    r.Shape = Part.LineSegment(Vector(0, 5000, 2800), Vector(3000, 5000, 2800)).toShape()
    objects.tag_line(r, "retorno")
    objects.make_terminal(Vector(3000, 5000, 2800), 300, doc)
    commands.auto_calculate(doc, show=False)
    nets = [n for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"]
    assert sorted(n.TipoRed for n in nets) == ["impulsion", "retorno"]


def test_floors_dxf_templates_and_network_floor(tmp_path):
    """Plantas con plantilla DXF: no son ejes, la red toma el nombre de su planta, panel."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, floors, objects
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from test_dxf import ent, make
    path = tmp_path / "planta.dxf"
    path.write_text(make(ent("LINE", (8, "MUROS"), (10, 0), (20, 0), (11, 20), (21, 0))
                         + ent("LINE", (8, "MOBILIARIO"), (10, 1), (20, 1), (11, 2), (21, 2)), units=6))
    doc = App.newDocument("plantas")
    sot = floors.make_floor(doc, "Sótano 1", -3500, 3000, 2600)
    p1 = floors.make_floor(doc, "Planta 1", 0, 2800, 2600)
    d, tpl = floors.import_dxf(sot, str(path), "auto", ["MUROS"])
    assert d.scale_to_mm == 1000 and floors.is_template(tpl) and tpl in sot.Group
    assert sot.Capas == ["MUROS"] and floors.template_of(sot) is tpl
    floors.reload(sot)                                   # rehace la plantilla, no la duplica
    assert sum(floors.is_template(o) for o in doc.Objects) == 1
    assert floors.activate(p1) == (2800, 2600)
    assert floors.floor_for_z(doc, -500).Label == "Sótano 1" and floors.floor_for_z(doc, 2800) is p1
    # un circuito dibujado en el sótano: la plantilla no entra como eje y la red se llama «Sótano 1»
    o = doc.addObject("Part::Feature", "Conducto")
    o.Shape = Part.LineSegment(Vector(0, 0, -500), Vector(8000, 0, -500)).toShape()
    objects.tag_line(o, "extraccion")
    objects.make_terminal(Vector(8000, 0, -500), 1500, doc)
    assert tpl not in objects.auto_lines(doc)
    net = commands.auto_calculate(doc, show=False)
    assert net.Planta == "Sótano 1" and net.TipoRed == "extraccion"
    # panel
    panel = floors.FloorsPanel(doc)
    assert panel.table.rowCount() == 2 and panel.table.item(0, 0).text() == "Sótano 1"
    from redaire.gui.qt import QtWidgets as QW
    old_exec = getattr(QW.QDialog, "exec", None)
    QW.QDialog.exec = lambda self: 1                      # «Nueva planta»: se acepta lo propuesto
    try:
        nf = panel.add()
    finally:
        QW.QDialog.exec = old_exec
    assert len(floors.floors(doc)) == 3 and nf.Label == "Sótano 2"
    assert nf.Cota == -3500 - floors.FORJADO - floors.LIBRE_DEFECTO      # debajo del sótano 1
    assert panel.do_import(nf, str(path)) is not None
    assert "líneas" in panel.status.text()
    # panel fijo (como EasyDuct): aplicar no lo cierra; doble clic activa la planta y la marca
    from redaire.gui.qt import QtWidgets
    floors._DOCK = None
    dk = floors.start(doc)
    dock = floors._DOCK[0]
    assert isinstance(dock, QtWidgets.QDockWidget) and dock.windowTitle() == "RedAire · Plantas"
    assert dk.accept() and floors._DOCK[0] is dock
    dk.table.setCurrentCell(1, 0)                   # (fila 0: el sótano 2 recién añadido)
    dk.activate_selected()
    old_active = floors._active_label
    floors._active_label = lambda: "Sótano 1"       # (FreeCAD falso: sin parámetros de usuario)
    dk.refresh()
    assert dk.table.item(1, 0).text().startswith("▶ ") and dk.table.item(1, 0).font().bold()
    dk._apply_table()
    assert floors.floors(doc)[1].Label == "Sótano 1"            # la marca no entra en el nombre
    floors._active_label = old_active
    assert floors.start(doc) is dk                              # se reutiliza, no se duplica
    dk.set_doc(None)
    assert dk.table.rowCount() == 0
    floors._DOCK = None


def test_riser_between_floors_one_network():
    """Montante hasta otra planta con el panel y conexión al conducto de abajo: una sola red."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import commands, floors, objects, route_tool
    doc = App.newDocument("dos_plantas")
    pb = floors.make_floor(doc, "Planta baja", 0, 3000, 2600)
    p1 = floors.make_floor(doc, "Planta 1", 3500, 3000, 2600)
    view = _FakeView()

    def click(x, y):
        view.cbs[0]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (x, y)})

    floors.activate(pb)
    tool = route_tool.start(doc, view)
    tool.to_floor(pb)
    click(0, 0)
    click(1000, 0)                                  # PB: (0,0)→(10000,0) a 3000
    tool.finish()
    tool = route_tool.start(doc, view)
    assert tool.panel.floor.count() == 2
    tool.to_floor(p1)
    click(500, 600)                                 # P1 a 6500: (5000,6000)
    click(500, 300)
    tool.panel.floor.setCurrentIndex(0)
    tool.to_floor(pb)                               # montante hasta la PB
    assert tool.route.last == pytest.approx((5000, 3000, 3000))
    click(500, 2)                                   # al tronco de la PB: te
    tool.finish()
    objects.make_source(Vector(0, 0, 3000), doc)
    objects.make_terminal(Vector(10000, 0, 3000), 400, doc)
    objects.make_terminal(Vector(5000, 6000, 6500), 400, doc)
    net = commands.auto_calculate(doc, show=False)
    nets = [n for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"]
    assert len(nets) == 1 and net.Estado.startswith("CÁLCULO"), net.Estado
    _, res = objects.RESULTS[net.Name]
    assert len(res.terminals) == 2 and any(f.kind == "derivacion" for f in res.fittings.values())
    assert net.Planta == ""                         # la red ocupa dos plantas
    assert "Dibujar conducto" in doc.undo and "Calcular" not in doc.undo[:-1], doc.undo


def test_workshop_command_files(demo, tmp_path):
    from redaire.gui import commands
    doc, _ = demo
    h, c = commands.workshop_files(doc, str(tmp_path), open_it=False)
    assert os.path.exists(h) and os.path.exists(c) and "despiece" in os.path.basename(h)


def test_floor_template_align_scale_rotate_move(tmp_path):
    """Alinear plantas por un punto común, escalar por dos puntos, girar y mover (con clics simulados)."""
    import math
    import FreeCAD as App
    from redaire.gui import floors
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from test_dxf import ent, make
    # dos plantas del mismo edificio dibujadas con coordenadas distintas; la de arriba a escala 1:2
    a = tmp_path / "pb.dxf"
    a.write_text(make(ent("LINE", (8, "M"), (10, 100), (20, 50), (11, 120), (21, 50)), units=6))
    b = tmp_path / "p1.dxf"
    b.write_text(make(ent("LINE", (8, "M"), (10, 7), (20, 3), (11, 17), (21, 3)), units=6))
    doc = App.newDocument("alinear")
    pb = floors.make_floor(doc, "PB", 0)
    p1 = floors.make_floor(doc, "P1", 3500)
    floors.import_dxf(pb, str(a))
    floors.import_dxf(p1, str(b))
    # origen: el arranque del muro de cada planta va a 0,0
    floors.set_origin(pb, (100000, 50000))
    floors.set_origin(p1, (7000, 3000))
    assert (pb.OrigenX, pb.OrigenY) == pytest.approx((100000, 50000))
    # P1 mide 10 m y tiene que medir 20 m: escala por dos puntos (ahora en 0,0 y 10000,0)
    floors.scale_by_points(p1, (0, 0), (10000, 0), 20000)
    assert p1.Escala == pytest.approx(2.0)
    end = floors.model_to_dxf(p1, (20000, 0))
    assert end == pytest.approx((17000, 3000))             # el final del muro cae en 20 m
    # girar: una línea a 90° se lleva al eje X
    floors.align_by_points(pb, (0, 0), (0, 1000))
    assert pb.Giro == pytest.approx(270.0)
    assert floors.model_to_dxf(pb, (1000, 0)) == pytest.approx((100000, 51000))
    # mover 500 en X
    floors.move_by_points(pb, (0, 0), (500, 0))
    assert pb.DesplazamientoX == pytest.approx(500)
    # con el panel y clics en una vista simulada (1 px = 10 mm)
    panel = floors.FloorsPanel(doc, _FakeView())
    panel.table.setCurrentCell(1, 0)
    pick = panel.pick_move()
    pick.on_event({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (0, 0)})
    pick.on_event({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (100, 0)})
    assert p1.DesplazamientoX == pytest.approx(1000) and "escala" in panel.status.text()
    assert math.isclose(panel.k.value(), 2.0)


def test_labels_command(demo, tmp_path):
    from redaire.gui import commands
    doc, _ = demo
    out = commands.plan_labels(doc, str(tmp_path), open_it=False)
    assert out and all(os.path.exists(p) and p.endswith(".dxf") for p in out)
    g = doc.getObject(commands.LABELS_GROUP)
    assert g is not None and g.Group
    n = len(g.Group)
    commands.plan_labels(doc, str(tmp_path), open_it=False)            # se rehacen, no se duplican
    assert len(doc.getObject(commands.LABELS_GROUP).Group) == n


def test_toolbars_iconos():
    """Cada comando de las barras existe y tiene su propio icono SVG, sin repetir."""
    from redaire.gui import commands, toolbars
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cmds = toolbars.all_commands()
    icons = [commands.COMMANDS[c].ICON for c in cmds]
    assert len(set(icons)) == len(icons)
    for ic in icons:
        assert os.path.exists(os.path.join(root, "icons", ic)), ic
    assert set(cmds) <= set(commands.COMMANDS)
    acc = [getattr(c, "ACCEL", None) for c in commands.COMMANDS.values() if getattr(c, "ACCEL", None)]
    assert len(acc) == len(set(acc))


def test_magnet_tool_places_grilles():
    """Rejillas con imán: el ratón junto al lateral pone una rejilla con cuello; Esc calcula."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import magnet_tool, objects
    doc = App.newDocument("iman")
    main = doc.addObject("Part::Feature", "Principal")
    main.Shape = Part.LineSegment(Vector(0, 0, 3000), Vector(10000, 0, 3000)).toShape()
    objects.make_source(Vector(0, 0, 3000), doc)
    view = _FakeView()
    tool = magnet_tool.start(doc, view)
    assert tool.ducts and "provisional" in tool.ducts[0].name          # aún sin calcular
    tool.panel.model.setCurrentText("KOOLAIR 20-DH")
    tool.panel.flow.setValue(300)

    def ev(kind, x, y, **kw):
        view.cbs[0](dict({"Type": kind, "Position": (x, y)}, **kw))

    ev("SoLocation2Event", 300, 30)                  # (3000, 300): junto al lateral izquierdo
    assert tool.snap is not None and tool.snap.face == "lateral izquierda"
    ev("SoMouseButtonEvent", 300, 30, Button="BUTTON1", State="DOWN")
    ev("SoLocation2Event", 700, -30)
    assert tool.snap.face == "lateral derecha"
    ev("SoMouseButtonEvent", 700, -30, Button="BUTTON1", State="DOWN")
    ev("SoLocation2Event", 1010, 0)                  # más allá del final libre: frontal
    assert tool.snap.face == "frontal"
    ev("SoMouseButtonEvent", 1010, 0, Button="BUTTON1", State="DOWN")
    terms = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]
    assert len(terms) == 3 and all(t.Tipo == "rejilla" and t.Modelo == "KOOLAIR 20-DH" for t in terms)
    assert len([o for o in doc.Objects if o.Label.startswith("Cuello")]) == 2
    tool.undo()                                      # quita la frontal
    assert len([o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]) == 2
    view.cbs[0]({"Type": "SoKeyboardEvent", "State": "DOWN", "Key": "ESCAPE"})
    assert view.cbs == [] and not [o for o in doc.Objects if o.Name.startswith("RedAire_Iman")]
    nets = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Network"]
    _, res = objects.RESULTS[nets[0].Name]
    assert len(res.terminals) == 2
    # segunda vez: ya calculado, con las rejillas como obstáculos
    tool = magnet_tool.start(doc, view)
    assert not any("provisional" in d.name for d in tool.ducts)
    assert any(d.end_a.kind == "rejilla" or d.end_b.kind == "rejilla" for d in tool.ducts)
    tool.finish()



def test_magnet_tool_as_in_real_freecad():
    """Lo que salió con clics de verdad en FreeCAD real (2026-12-21): las letras y el Retroceso llegan solo al
    soltar la tecla (UP); el clic deja seleccionado lo pinchado; Esc cierra el panel (FreeCAD lo borra) antes
    de leer «Calcular al terminar». Con todo eso, T cambia la cara, Retroceso deshace y Esc calcula."""
    import FreeCAD as App
    import FreeCADGui as Gui
    import Part
    from FreeCAD import Vector
    from redaire.gui import magnet_tool, objects
    from redaire.gui.qt import QtWidgets
    doc = App.newDocument("iman_real")
    main = doc.addObject("Part::Feature", "Principal")
    main.Shape = Part.LineSegment(Vector(0, 0, 3000), Vector(10000, 0, 3000)).toShape()
    objects.make_source(Vector(0, 0, 3000), doc)
    view = _FakeView()
    tool = magnet_tool.start(doc, view)
    tool.panel.model.setCurrentText("KOOLAIR 20-DH")

    def ev(kind, x=0, y=0, **kw):
        view.cbs[0](dict({"Type": kind, "Position": (x, y)}, **kw))

    def key(k, states=("UP",)):
        for st in states:
            view.cbs[0]({"Type": "SoKeyboardEvent", "State": st, "Key": k})

    def n_terms():
        return len([o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"])

    ev("SoLocation2Event", 500, 0)                   # dentro del conducto (planta): abajo
    assert tool.snap.face == "abajo"
    key("t")                                         # solo UP, como en FreeCAD real
    ev("SoLocation2Event", 500, 0)
    assert tool.panel.inner.currentText() == "arriba" and tool.snap.face == "arriba"
    key("t", ("DOWN", "UP"))                         # pulsar y soltar: una sola vez
    assert tool.panel.inner.currentText() == "abajo"
    key("r")
    assert tool.panel.rot.isChecked()
    key("r")
    cleared = []                                     # el clic también selecciona en FreeCAD real: se limpia
    orig_clear = Gui.Selection.clearSelection
    Gui.Selection.clearSelection = lambda *a: cleared.append(1)
    try:
        ev("SoMouseButtonEvent", 300, 30, Button="BUTTON1", State="DOWN")
        ev("SoMouseButtonEvent", 300, 30, Button="BUTTON1", State="UP")
    finally:
        Gui.Selection.clearSelection = orig_clear
    assert n_terms() == 1 and cleared
    ev("SoLocation2Event", 700, -30)
    ev("SoMouseButtonEvent", 700, -30, Button="BUTTON1", State="DOWN")
    assert n_terms() == 2
    key("BACKSPACE")
    assert n_terms() == 1

    orig = Gui.Control.closeDialog

    def close_and_delete():                          # FreeCAD borra el panel al cerrarlo
        tool.panel.form.deleteLater()
        QtWidgets.QApplication.sendPostedEvents(None, 0)
        from PySide6 import QtCore
        QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    Gui.Control.closeDialog = close_and_delete
    try:
        key("ESCAPE", ("DOWN",))
    finally:
        Gui.Control.closeDialog = orig
    assert view.cbs == []
    nets = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Network"]
    assert nets and nets[0].Name in objects.RESULTS and nets[0].Estado.startswith("CÁLCULO")
    assert len(objects.RESULTS[nets[0].Name][1].terminals) == 1


def test_inspect_panel_and_marks(demo):
    """Consultar: pinchar un terminal y un punto de tramo da su ficha; las marcas se ponen y se quitan."""
    from redaire.gui import commands, inspect_tool, objects
    doc, net = demo
    panel = inspect_tool.start(doc)
    t = next(o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal")
    p = t.Placement.Base
    hit = panel.show_at((p.x, p.y, p.z), t)
    assert hit[1] == "term" and t.Label in panel.view.toHtml()
    _, res = objects.RESULTS[net.Name]
    s = next(iter(res.segments.values()))
    n_, _ = objects.RESULTS[net.Name][:2]
    a, b = n_.nodes[s.n_from].xyz, n_.nodes[s.n_to].xyz
    hit = panel.show_at(tuple((x + y) / 2 for x, y in zip(a, b)))
    assert hit[1] in ("seg", "fit")
    # documento cerrado con el panel abierto: la siguiente selección deja de escucharse, sin error
    import FreeCADGui as Gui
    removed = []

    class _Gone:
        def __getattr__(self, k):
            raise ReferenceError("Cannot access attribute of deleted object")
    keep = panel.doc
    panel.doc = _Gone()
    orig = Gui.Selection.removeObserver
    Gui.Selection.removeObserver = lambda o: removed.append(o)
    try:
        panel.addSelection("Otro", "X", "", (0, 0, 0))
    finally:
        Gui.Selection.removeObserver = orig
    assert removed == [panel]
    panel.doc = keep
    panel.accept()
    n = inspect_tool.show_marks(doc, True)
    marks = doc.getObject(inspect_tool.MARKS)
    assert (marks is not None) == (n > 0)
    commands.auto_calculate(doc, show=False)                 # se rehacen al recalcular
    assert (doc.getObject(inspect_tool.MARKS) is not None) == (n > 0)
    inspect_tool.show_marks(doc, False)
    assert doc.getObject(inspect_tool.MARKS) is None


def test_labels_keep_manual_moves(demo, tmp_path):
    """Una etiqueta movida a mano conserva su desplazamiento al rehacerlas; una ocultada sigue oculta."""
    from FreeCAD import Vector
    from redaire.gui import commands
    doc, _ = demo
    commands.plan_labels(doc, str(tmp_path), open_it=False)
    g = doc.getObject(commands.LABELS_GROUP)
    t = next(o for o in g.Group if getattr(o, "RedAireClave", ""))
    key = t.RedAireClave
    ann = hasattr(t, "LabelText")
    if ann:
        t.Position = t.Position + Vector(500, 0, 0)
    else:
        t.Placement.Base = t.Placement.Base + Vector(500, 0, 0)
    adj = commands.label_adjustments(doc)
    assert key in adj and adj[key][0][0] == 500
    commands.plan_labels(doc, str(tmp_path), open_it=False)
    t2 = next(o for o in doc.getObject(commands.LABELS_GROUP).Group if getattr(o, "RedAireClave", "") == key)
    pos = t2.Position if hasattr(t2, "LabelText") else t2.Placement.Base
    assert (pos - t2.RedAireAuto).x == 500


def test_fancoil_source():
    """Fancoil como origen de su red: botón propio, icono propio y comprobación de presión disponible."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects
    doc = App.newDocument("fc")
    ln = doc.addObject("Part::Feature", "L")
    ln.Shape = Part.LineSegment(Vector(0, 0, 2800), Vector(4000, 0, 2800)).toShape()
    fc = objects.make_fancoil(Vector(0, 0, 2800), doc)
    objects.make_terminal(Vector(4000, 0, 2800), 500, doc, kind="difusor")
    net = commands.auto_calculate(doc, show=False)
    _, res = objects.RESULTS[net.Name]
    assert fc.TipoEquipo == "fancoil" and fc.Nombre == "FC-01"
    assert res.fancoil.ok is None and any("PENDIENTE" in w for w in res.warnings)
    fc.CaudalesFancoil = [300.0, 450.0, 600.0]
    fc.PresionesFancoil = [10.0, 20.0, 400.0]
    commands.auto_calculate(doc, show=False)
    _, res = objects.RESULTS[net.Name]
    assert res.fancoil.ok and res.fancoil.speed == "V3"
    fc.CatalogoFancoil = "FWD04AF"                        # Daikin FWD-AF 4 tubos
    commands.auto_calculate(doc, show=False)
    _, res = objects.RESULTS[net.Name]
    assert res.fancoil.speed in ("baja", "alta") and "l/h" in res.fancoil.water
    assert fc.ModeloFancoil.startswith("Daikin FWD04")
    assert "RedAire_Fancoil" in commands.COMMANDS and commands.COMMANDS["RedAire_Fancoil"].ICON == "RedAire_Fancoil.svg"


def test_profiles():
    """Perfiles: aire enseña Trazado y Cálculo; agua y gas los ocultan; las comunes siempre."""
    from redaire.gui import commands, profiles, toolbars
    assert "RedAire · Trazado" in toolbars.visible("aire") and "RedAire · Trazado" in toolbars.hidden("agua")
    for k in toolbars.PROFILES:
        v = toolbars.visible(k)
        assert "RedAire · Edificio" in v and "RedAire · BIM" in v and "RedAire · Perfil" in v
    assert profiles.set_profile("gas", apply_now=False) == "gas"
    assert profiles.set_profile("xx", apply_now=False) == "aire"
    profiles.apply("agua")
    cmd = commands.COMMANDS["RedAire_Profile"]
    assert cmd.GetCommands() == ("RedAire_Profile_aire", "RedAire_Profile_agua", "RedAire_Profile_gas")
    commands.COMMANDS["RedAire_Profile_aire"].Activated()


def test_laminas_y_etiquetas_al_dia(demo, tmp_path):
    """Láminas PDF/DXF por planta; las etiquetas se ponen al día solas tras recalcular."""
    from redaire.gui import commands
    doc, net = demo
    out = commands.plan_sheets(doc, str(tmp_path), open_it=False)
    assert out and all(os.path.exists(p) and open(p, "rb").read(5) == b"%PDF-" for p in out)
    assert all(os.path.exists(p[:-4] + ".dxf") for p in out)
    obs = commands.LabelsObserver()
    obs.slotRecomputedDocument(doc)                       # sin etiquetas pedidas: no hace nada
    assert doc.getObject(commands.LABELS_GROUP) is None
    commands.plan_labels(doc, str(tmp_path), open_it=False)
    g = doc.getObject(commands.LABELS_GROUP)
    n = len(g.Group)
    from redaire.gui.objects import RESULTS
    RESULTS[net.Name][1].segments.popitem()               # como si el recálculo diera un tramo menos
    obs.slotRecomputedDocument(doc)
    assert len(doc.getObject(commands.LABELS_GROUP).Group) < n


def test_flechas_no_son_ejes(demo, tmp_path):
    """Las flechas de sentido del aire son Part::Feature con aristas: no deben tomarse como conducto."""
    from redaire.gui import commands, objects
    doc, net = demo
    commands.plan_labels(doc, str(tmp_path), open_it=False)
    fl = [o for o in doc.Objects if getattr(o, "Label", "").startswith("Flecha")]
    assert fl and not set(o.Name for o in fl) & set(o.Name for o in objects.auto_lines(doc))


def test_hoja_ayuda_atajos():
    """La hoja de ayuda (dentro de RedAire) lista todos los atajos de teclado de los comandos."""
    from redaire.gui import commands
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "HOJA_AYUDA.md"), encoding="utf-8") as f:
        txt = f.read()
    for name, c in commands.COMMANDS.items():
        acc = getattr(c, "ACCEL", "")
        if acc:
            assert f"| {acc} |" in txt, (name, acc)


def test_medida_fijada_en_la_linea():
    """Línea dibujada con alto fijado (candado): el cálculo respeta el alto y calcula el ancho."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects
    doc = App.newDocument("Cotas")
    o = doc.addObject("Part::Feature", "Conducto")
    o.Shape = Part.LineSegment(Vector(0, 0, 2800), Vector(6000, 0, 2800)).toShape()
    objects.tag_line(o, "impulsion")
    objects.set_line_size(o, "rectangular", 0.0, 250.0, 0.0)
    objects.make_source(Vector(0, 0, 2800), doc)
    objects.make_terminal(Vector(6000, 0, 2800), 1800, doc)
    net = commands.auto_calculate(doc, show=False)
    res = objects.RESULTS[net.Name][1]
    secs = [s.section for s in res.segments.values()]
    assert secs and all(s.shape == "rectangular" and s.b == 250 for s in secs)
    assert objects.line_size_rule(o) == {"forma": "rectangular", "ancho": 0.0, "alto": 250.0, "diametro": 0.0}
    objects.set_line_size(o, "auto", 0.0, 0.0, 0.0)
    assert objects.line_size_rule(o) is None


def test_organizador_plantas_sistemas_etiquetas_escenas():
    """Organizador como el IFC: planta → red → clase IFC; sistemas; etiquetas con ojo; escenas."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.core import organizer as org
    from redaire.gui import commands, floors, objects, organizer
    doc = App.newDocument("Organizador")
    p1 = floors.make_floor(doc, "Planta 1", 0.0)
    z = p1.Cota + p1.AlturaInstalacion
    for i, (a, b) in enumerate((((0, 0, z), (4000, 0, z)), ((4000, 0, z), (4000, 2000, z)))):
        o = doc.addObject("Part::Feature", f"L{i}")
        o.Shape = Part.LineSegment(Vector(*a), Vector(*b)).toShape()
        objects.tag_line(o, "impulsion")
    src = objects.make_source(Vector(0, 0, z), doc)
    t = objects.make_terminal(Vector(4000, 2000, z), 600, doc)
    t.Label = "R-01"
    net = commands.auto_calculate(doc, show=False)
    assert objects.FACE_MAP.get(net.Name)                       # caras de cada elemento guardadas
    pl = organizer.floors_tree(doc)
    assert pl[0].label == "Planta 1" and pl[0].children[0].kind == "red"
    groups = {g.info for g in pl[0].children[0].children}
    assert {"IfcFan", "IfcAirTerminal", "IfcDuctSegment"} <= groups
    tramo = next(g for g in pl[0].children[0].children if g.info == "IfcDuctSegment").children[0]
    assert tramo.sub and tramo.sub[0].startswith("Face") and "m/s" in tramo.info
    sy = organizer.systems_tree(doc)
    assert sy[0].label.lower().startswith("impuls") and "VENTILATION" in sy[0].info
    assert pl[0].find("R-01") and not pl[0].find("zzz")
    # etiquetas y ojo
    organizer.set_tags(t, ["Fase 1"])
    tg = organizer.tags_tree(doc)
    assert tg[0].label == "Fase 1" and tg[0].children[0].obj == t.Name
    # escenas
    sc = organizer.capture(doc, "P1 impulsión", "", "velocidad", True)
    organizer.save_scene(doc, sc)
    assert [s["nombre"] for s in organizer.scenes(doc)] == ["P1 impulsión"]
    organizer.restore(doc, organizer.scenes(doc)[0])
    organizer.delete_scene(doc, "P1 impulsión")
    assert organizer.scenes(doc) == []
    # panel
    panel = organizer.OrganizerPanel(doc)
    assert panel.trees["plantas"].topLevelItemCount() == 1
    panel.search.setText("R-01")
    assert panel.trees["plantas"].topLevelItemCount() == 1
    assert org.velocity_color(4.0, 5.0) == org.GREEN and org.velocity_color(4.5, 5.0) == org.AMBER
    assert org.velocity_color(5.5, 5.0) == org.RED and org.estado_color("COMPLETO NO VALIDADO") == org.AMBER
    # ficha e informe filtrado
    assert "Velocidad" in organizer.card(doc, tramo) and "m/s" in organizer.card(doc, tramo)
    red = pl[0].children[0]
    assert "Caudal total" in organizer.card(doc, red)
    term = next(g for g in red.children if g.info == "IfcAirTerminal").children[0]
    assert "ΔP terminal" in organizer.card(doc, term)
    import tempfile
    out = organizer.report(doc, tramo, os.path.join(tempfile.mkdtemp(), "t.csv"))
    txt = open(out, encoding="utf-8-sig").read()
    assert "TRAMOS" in txt and "TERMINALES" not in txt and ";" in txt   # solo el tramo elegido
    out = organizer.report(doc, pl[0], os.path.join(tempfile.mkdtemp(), "p.csv"))
    txt = open(out, encoding="utf-8-sig").read()
    assert "REDES" in txt and "TRAMOS" in txt and "R-01" in txt
    del src


def test_componentes_guardar_e_insertar(tmp_path, monkeypatch):
    """Componente: se guarda con sus medidas y etiquetas y se inserta en otra planta a su altura."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import components, floors, objects, organizer
    monkeypatch.setattr(components, "library_dir", lambda: str(tmp_path))
    doc = App.newDocument("Componentes")
    p1 = floors.make_floor(doc, "Planta 1", 0.0)
    p2 = floors.make_floor(doc, "Planta 2", 3500.0)
    z = 2800.0
    o = doc.addObject("Part::Feature", "Eje")
    o.Shape = Part.LineSegment(Vector(1000, 1000, z), Vector(4000, 1000, z)).toShape()
    objects.tag_line(o, "extraccion")
    objects.set_line_size(o, "rectangular", 0.0, 200.0, 0.0)
    t = objects.make_terminal(Vector(4000, 1000, z), 90, doc, kind="boca")
    t.Label = "B-01"
    organizer.set_tags(t, ["Baño tipo"])
    path = components.save(doc, [o, t], "Baño tipo")
    assert components.library() == [("Baño tipo", path)]
    data = components.load(path)
    assert data["objetos"][0]["aristas"][0][0] == [0.0, 0.0, 2800.0]      # referido al punto base
    made = components.insert(doc, data, 10000.0, 5000.0, p2.Cota)
    line = next(m for m in made if not objects.proxy_type(m))
    v = line.Shape.Vertexes[0].Point
    assert (round(v.x), round(v.y), round(v.z)) == (10000, 5000, 6300)     # misma altura sobre el suelo
    assert objects.line_size_rule(line)["alto"] == 200.0
    bt = next(m for m in made if objects.proxy_type(m) == "RedAire_Terminal")
    assert bt.Label == "B-02" and bt.Tipo == "boca" and organizer.tags_of(bt) == ["Baño tipo"]


def test_equilibrar_redes():
    """Equilibrar: apertura en la boca cercana, compuerta CR dibujada en su ramal y exceso dentro de tolerancia."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import balance_tool, commands, objects
    doc = App.newDocument("Equilibrar")
    z = 2800
    for i, (a, b) in enumerate((((0, 0, z), (3000, 0, z)), ((3000, 0, z), (3000, 1000, z)),
                                ((3000, 0, z), (28000, 0, z)))):
        o = doc.addObject("Part::Feature", f"L{i}")
        o.Shape = Part.LineSegment(Vector(*a), Vector(*b)).toShape()
        objects.tag_line(o, "extraccion")
    objects.make_source(Vector(0, 0, z), doc)
    for k, p in enumerate(((3000, 1000, z), (28000, 0, z)), 1):
        t = objects.make_terminal(Vector(*p), 150, doc, kind="boca")
        t.Label = f"B-0{k}"
        t.Modelo = "KOOLAIR KVE"
        t.Medida = "KVE-125"
    commands.auto_calculate(doc, show=False)
    out = balance_tool.run(doc)
    assert [d.Label for d in out["compuertas"]] == ["CR-B-01"] and out["aperturas"] == ["B-01"]
    assert next(o for o in doc.Objects if o.Label == "B-01").Apertura
    assert not out["pendientes"]
    assert balance_tool.run(doc)["compuertas"][0].Label == "CR-B-01"            # se rehace, no se duplica
    assert len([o for o in doc.Objects if getattr(o, balance_tool.AUTO_PROP, False)]) == 1


def test_plantas_desde_ifc_de_arquitectura(tmp_path):
    """openBIM: plantas (nombre, cota en mm aunque el IFC esté en m, GlobalId) y edificio de la arquitectura."""
    import pytest
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.api
    import FreeCAD as App
    from redaire.gui import floors, openbim
    f = ifcopenshell.file(schema="IFC4")
    proj = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="Obra 24 vv")
    ifcopenshell.api.run("unit.assign_unit", f, length={"is_metric": True, "raw": "METERS"})
    site = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcSite", name="Parcela")
    bld = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcBuilding", name="Bloque A")
    ifcopenshell.api.run("aggregate.assign_object", f, relating_object=proj, products=[site])
    ifcopenshell.api.run("aggregate.assign_object", f, relating_object=site, products=[bld])
    sts = []
    for name, z in (("Sótano -1", -3.2), ("Planta baja", 0.0), ("Planta 1", 3.5)):
        s = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcBuildingStorey", name=name)
        s.Elevation = z
        ifcopenshell.api.run("aggregate.assign_object", f, relating_object=bld, products=[s])
        sts.append(s)
    path = str(tmp_path / "arq.ifc")
    f.write(path)
    doc = App.newDocument("OpenBIM")
    floors.make_floor(doc, "Planta baja", 100.0)
    out = openbim.import_storeys(doc, path)
    assert out["creadas"] == ["Sótano -1", "Planta 1"] and out["actualizadas"] == ["Planta baja"]
    fl = {x.Label: x for x in floors.floors(doc)}
    assert abs(fl["Sótano -1"].Cota + 3200) < 1e-6 and abs(fl["Planta baja"].Cota) < 1e-6
    assert fl["Planta 1"].IfcGuidPlanta == sts[2].GlobalId
    ctx = openbim.export_context(doc)
    assert ctx["edificio"] == {"nombre": "Bloque A", "guid": bld.GlobalId} and ctx["proyecto"]["nombre"] == "Obra 24 vv"
    assert ctx["plantas"]["Planta 1"] == {"cota": 3500.0, "guid": sts[2].GlobalId}


def test_ambiente_garaje_barras_y_plantas(monkeypatch):
    """Garaje: barra «Garaje» visible y «Climatización» (fancoil, recuperador) oculta; las plantas creadas
    después de aplicar el ambiente traen su grupo «Garaje»."""
    import FreeCAD as App
    from redaire.gui import ambientes, commands, floors, toolbars
    assert "RedAire · Climatización" in toolbars.visible("aire")
    assert "RedAire · Garaje" in toolbars.hidden("aire")
    v = toolbars.visible("aire", "garaje")
    assert "RedAire · Garaje" in v and "RedAire · Climatización" not in v and "RedAire · Trazado garaje" in v
    assert "RedAire · Climatización" in toolbars.hidden("aire", "garaje")
    assert "RedAire · Trazado" in toolbars.hidden("aire", "garaje")         # sin «Ventilador/UTA»
    garaje = dict(toolbars.BY_AMBIENTE["garaje"])["RedAire · Trazado garaje"]
    assert "RedAire_Source" not in garaje and "RedAire_GarageExtractor" in garaje and "RedAire_GarageNatural" in garaje
    class _P:                                   # preferencias simuladas (el FreeCAD falso no tiene ParamGet)
        def SetString(self, *a):
            pass

        def GetString(self, k, d=""):
            return d
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    doc = App.newDocument("garaje_nuevo")
    assert not commands.COMMANDS["RedAire_GarageCheck"].IsActive()
    assert ambientes.apply(doc, "garaje") == "Ventilación de garajes"
    assert "Siguiente: crea las plantas" in ambientes.applied_message(doc, "garaje")
    f = floors.make_floor(doc, "Sótano 1", -3000.0)
    assert hasattr(f, "Plazas") and hasattr(f, "SuperficieUtil") and f.ControlHumo
    assert commands.COMMANDS["RedAire_GarageCheck"].IsActive()
    assert "Siguiente: datos del garaje" in ambientes.applied_message(doc, "garaje")
    f.Plazas = 0
    assert ambientes.apply_garage_rows(doc, {"Sótano 1": {"Plazas": 40, "SuperficieUtil": 1200.0,
                                                          "AlturaLibre": 2400.0}}) == 1
    assert ambientes.garage_rows(doc)["Sótano 1"]["Plazas"] == 40
    from redaire.gui import guide_panel
    st = guide_panel.state(doc)
    assert st["garaje_datos"]
    from redaire.core import guide
    assert guide.next_step(st, "garaje").key == "zona"


def test_inicio_que_vas_a_hacer(monkeypatch):
    """Al empezar sin documento se pregunta; al elegir garaje se crea el documento con su ambiente."""
    import FreeCAD as App
    from redaire.gui import ambientes, start

    class _P:
        def __getattr__(self, name):
            return lambda k, d=None: d
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    assert start.needs_ask(None)
    doc = start.start(None, "garaje")
    assert ambientes.current(doc) == "garaje" and not start.needs_ask(doc)
    d2 = App.newDocument("Vacio")
    assert start.needs_ask(d2)
    start.start(d2, start.LIBRE)
    assert ambientes.current(d2) == "libre" and not start.needs_ask(d2)
    dlg = start.StartDialog()                      # 1.ª pregunta: el uso; 2.ª, el proyecto de ese uso
    names = [b.text() for b in dlg.box.findChildren(QtWidgets.QPushButton)]
    for uso in ("Garaje", "Oficinas", "Gimnasio", "Colegio", "Viviendas", "Residencias"):
        assert uso in names
    from redaire.core import usos
    dlg._pick_uso(next(u for u in usos.USOS if u.key == "viviendas"))
    assert dlg.choice is None
    names = [b.text() for b in dlg.box.findChildren(QtWidgets.QPushButton) if b.parent() is not None]
    assert any(n.startswith("Ventilación de cada vivienda") for n in names) and "← Volver" in names
    dlg._pick_uso(next(u for u in usos.USOS if u.key == "gimnasio"))
    assert dlg.choice == "clima_gimnasio"
    doc = start.start(None, "clima_colegio")
    assert ambientes.current(doc) == "clima_colegio"
    assert "IDA 2" in ambientes.applied_message(doc, "clima_colegio")


def test_route_tool_guided_branch_and_steps_panel():
    """Modo guiado: frase del paso, ramal que solo empieza sobre un conducto, ventilador enganchable y panel Pasos."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import commands, guide_panel, objects, route_tool
    doc = App.newDocument("guiado")
    App.ActiveDocument = doc
    view = _FakeView()
    assert guide_panel.state(doc)["equipos"] == 0
    panel = guide_panel.start()
    assert "Plantas" in panel.buttons[0].text() and "(si hay)" in panel.buttons[0].text()   # opcional, el 1.º
    assert "➜" in panel.buttons[1].text() and "ventilador" in panel.help.text()
    objects.make_source(Vector(0, 0, 2800), doc)
    tool = route_tool.start(doc, view)
    assert "ORIGEN" in tool.panel.step.text()

    def click(x, y):
        view.cbs[0]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (x, y)})

    def move(x, y):
        view.cbs[0]({"Type": "SoLocation2Event", "Position": (x, y)})

    move(2, 1)
    assert "boca del equipo" in tool.panel.step.text()
    click(2, 1)                                   # engancha al punto del ventilador
    assert tool.route.points[0] == pytest.approx((0, 0, 2800))
    assert "SIGUIENTE" in tool.panel.step.text()
    click(800, 5)
    assert "TERMINAR" in tool.panel.step.text()
    tool.finish()
    panel.refresh(doc)
    assert "✓" in panel.buttons[1].text() and "✓" in panel.buttons[3].text()
    assert "rejillas" in panel.help.text().lower()

    # ramal: un clic en vacío no pone punto; sobre el conducto, sí (te)
    commands.COMMANDS["RedAire_Branch"]                  # el botón existe
    tool = route_tool.start(doc, view, mode="ramal")
    click(400, 300)
    assert tool.route.points == [] and "pincha encima" in tool.panel.status.text()
    click(400, 2)
    assert tool.route.starts[0].kind == "en tramo"
    click(402, 300)
    tool.finish()
    lines = [o for o in doc.Objects if o.Name.startswith("Conducto")]
    assert len(lines) == 2
    App.ActiveDocument = None


def test_place_and_magnet_guided():
    """Modo guiado al colocar: distancia al conducto con línea provisional, y un clic en rojo dice por qué."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import magnet_tool, objects, place_tool
    doc = App.newDocument("guia_terminales")
    o = doc.addObject("Part::Feature", "Principal")
    o.Shape = Part.LineSegment(Vector(0, 0, 2800), Vector(10000, 0, 2800)).toShape()
    objects.make_source(Vector(0, 0, 2800), doc)
    view = _FakeView()
    tool = place_tool.start(doc, view)
    assert "Pincha en la planta" in tool.panel.step.text()
    view.cbs[0]({"Type": "SoLocation2Event", "Position": (300, 150)})      # (3000, 1500): a 1,5 m
    assert "1.50 m" in tool.panel.step.text()
    tmp = doc.getObject("RedAire_Conectando")
    assert tmp is not None and tmp.RedAireClave == "provisional"
    assert tmp not in [x for _, x in place_tool.existing_lines(doc)]
    view.cbs[0]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (300, 150)})
    assert "TERMINAR" in tool.panel.step.text()
    tool.finish()
    assert doc.getObject("RedAire_Conectando") is None

    tool = magnet_tool.start(doc, view)
    tool.panel.model.setCurrentText("KOOLAIR 20-DH")

    def ev(kind, x, y, **kw):
        view.cbs[0](dict({"Type": kind, "Position": (x, y)}, **kw))

    assert "Acerca el ratón" in tool.panel.step.text()
    ev("SoLocation2Event", 150, 20)
    assert tool.snap.status in ("ok", "aviso") and tool.panel.step.text().split(" ")[0] in ("VERDE", "ÁMBAR")
    ev("SoMouseButtonEvent", 150, 20, Button="BUTTON1", State="DOWN")
    import dataclasses                               # rojo (el imán suele correrla a un hueco libre)
    rojo = dataclasses.replace(tool.snap, status="mal", reasons=["se solapa con otra rejilla"])
    tool.compute = lambda pos: rojo
    n = len(tool.placed)
    ev("SoLocation2Event", 150, 20)
    assert "ROJO" in tool.panel.step.text() and "se solapa" in tool.panel.step.text()
    ev("SoMouseButtonEvent", 150, 20, Button="BUTTON1", State="DOWN")
    assert "No se ha puesto" in tool.panel.step.text() and len(tool.placed) == n
    tool.finish()
    # botón «Terminar y calcular la red»: recalcula aunque no se haya puesto nada
    objects.RESULTS.clear()
    tool = place_tool.start(doc, view)
    tool.finish(force_calc=True)
    assert any(objects.proxy_type(x) == "RedAire_Network" and x.Name in objects.RESULTS for x in doc.Objects)


def test_garaje_extractor_impulsor_y_admision_natural(monkeypatch, tmp_path):
    """Garaje: extractor e impulsor con su nombre y circuito; rejillas de admisión natural con su
    superficie útil en la comprobación CTE y en el BC3 (RA3)."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.core import bc3
    from redaire.core import garage as gar
    from redaire.gui import ambientes, floors, guide_panel, objects
    from redaire.core import guide
    params = {}

    class _P:
        def SetString(self, k, v):
            params[k] = v

        def GetString(self, k, d=""):
            return params.get(k, d)
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    doc = App.newDocument("garaje_equipos")
    ambientes.apply(doc, "garaje")
    f = floors.make_floor(doc, "Sótano 1", -3000.0)
    f.Plazas, f.SuperficieUtil = 10, 300.0
    ex = objects.make_source(Vector(0, 0, -500), doc, "extractor")
    assert ex.Label.startswith("Extractor") and ex.FuncionGaraje == "extractor" and params["Circuito"] == "extraccion"
    im = objects.make_source(Vector(5000, 0, -500), doc, "impulsor")
    assert im.Label.startswith("Impulsor") and params["Circuito"] == "admision"
    st = guide_panel.state(doc)
    assert st["equipos"] == 1 and st["admision"] == 1
    from redaire.gui import commands
    cmds = [x.command for x in guide.steps_for("garaje")]
    assert cmds[:6] == ["RedAire_GarageSetup", "RedAire_ReadPlan", "RedAire_CountParking", "RedAire_GarageArea",
                        "RedAire_Structure", "RedAire_GarageExtractor"]
    for c in ("RedAire_GarageCO", "RedAire_FanPanel", "RedAire_FirePanel", "RedAire_Silencer",
              "RedAire_FanAccessories", "RedAire_GarageCheck", "RedAire_AllDocs", "RedAire_ExportBC3"):
        assert c in cmds and c in commands.COMMANDS
    commands.apply_fan_setup(ex, "S&P CHGT", "400ºC/2h", "apoyado en el suelo")
    assert ex.Ubicacion == "inmerso en la zona de riesgo"           # por defecto: le alcanzan los humos
    commands.apply_fan_setup(im, "S&P CVHT", "-", "colgado del techo", "fuera de la zona de riesgo")
    assert im.Ubicacion == "fuera de la zona de riesgo"
    assert ex.Catalogo == "S&P CHGT" and ex.Montaje == "apoyado en el suelo"
    assert all("UTA" not in s.title for s in guide.steps_for("garaje"))
    rn = objects.make_natural_opening(Vector(1000, 1000, -500), doc)
    assert rn.ModeloRejilla == "KOOLAIR 210-TA" and rn.Proxy.area(rn) is None      # sin medida: PENDIENTE
    rn.ModeloRejilla = "manual"
    rn.Ancho, rn.Alto = 1000.0, 500.0
    assert rn.Proxy.area(rn) is None                       # manual sin % de área libre: PENDIENTE, nunca un 0
    rn.AreaLibrePct = 60.0
    assert abs(rn.Proxy.area(rn) - 0.30) < 1e-9
    rn.ModeloRejilla = "KOOLAIR 210-TA"
    others = [objects.make_natural_opening(Vector(9000 * i, 8000, -500), doc) for i in (1, 2)]
    nat = ambientes.natural_openings(doc)
    assert len(nat["Sótano 1"]) == 3
    out = ambientes.distribute_garage(doc)
    n, each, qa = out["Sótano 1 · admisión natural"]
    assert n == 3 and qa == 1200.0 and each == 1440.0      # aportación: 10 × 120 l/s = 4320 m³/h / 3
    for o in [rn] + others:
        assert o.Medida and o.Caudal == 1440.0
        doc.recompute()
    from redaire.core.terminals import louver_area, select
    sel = select("KOOLAIR 210-TA", 1440.0)
    assert rn.Medida == sel.size and 1440 / 3600 / louver_area(sel.size) <= 2.5
    rep = ambientes.check_garage(doc)[0]
    huecos = next(c for c in rep.checks if c.item.startswith("Huecos de admisión natural"))
    assert "3 rejillas" in huecos.actual and huecos.ok is True      # 3 × Af ≥ 4 × 1.200 cm²
    ab = next(c for c in rep.checks if c.item == "Aberturas de admisión (natural)")
    assert ab.ok is True and ab.actual == "3"                        # 300 m² → 3 aberturas
    for i in range(2):
        objects.make_co_detector(Vector(3000 + 9000 * i, 4000, -3000 + 1700), doc)
    objects.make_co_detector(Vector(100, 100, -3000 + 1700), doc, central=True)
    f.OrdenanzaMadrid = True
    assert not ambientes.check_garage(doc)[0].une                   # UNE 100166 opcional, desactivada
    f.ComprobarUNE100166 = True
    rep = ambientes.check_garage(doc)[0]
    assert rep.une
    co = {c.item: c for c in rep.checks}
    assert co["Detectores de CO por superficie"].actual == "2" and co["Detectores de CO por superficie"].ok is True
    assert co["Altura de los detectores de CO"].ok is True and "50 ppm" in co["Detección de CO"].required
    assert bc3.co_item(True).summary == "Central de detección de CO"
    it210 = bc3.natural_grille_item(0, 0, "KOOLAIR 210-TA", 0, rn.Medida)
    assert "KOOLAIR 210-TA" in it210.text and it210.chapter == "RA3"
    it = bc3.natural_grille_item(1000, 500, "Modelo X", 60)
    parts = bc3.build_partidas([], equipment=[(it, "Admisión natural")])
    assert list(parts) == ["RA3"] and parts["RA3"][0].code == "RA3.001"
    assert gar.natural_area(1000, 500, 0) is None


def test_silenciador_sp_sil(demo):
    """Silenciador S&P SIL junto al ventilador: ΔP de la ficha al caudal del tramo y partida BC3."""
    from FreeCAD import Vector
    from redaire.gui import commands, objects, panels
    doc, net = demo
    src = [o for o in doc.Objects if getattr(o, "Proxy", None) and o.Proxy.Type == "RedAire_Source"][0]
    _, res0 = objects.RESULTS[net.Name]
    seg = sorted(res0.segments.values(), key=lambda s: -s.q)[0]
    p = Vector(*seg.mid) if hasattr(seg, "mid") else Vector(*src.Placement.Base) + Vector(500, 0, 0)
    o = objects.make_silencer(p, doc, "S&P SIL-CZ")
    assert o.Silenciador == "S&P SIL-CZ" and o.SilDiametro == "auto" and o.SilLongitud == "1,5·D"
    commands.auto_calculate(doc, show=False)
    _, res = objects.RESULTS[net.Name]
    fits = [f for f in res.fittings.values() if f.kind == "adicional" and "SIL-CZ" in (f.detail or "")]
    assert fits and fits[0].dp and fits[0].dp > 0
    labels = [it.text for it, _ in panels.bc3_equipment([net])]
    assert any("Silenciador circular S&P SIL-CZ" in t for t in labels)
    assert "RedAire_Silencer" in commands.COMMANDS


def test_accesorios_extractor_y_cuadro_de_mando(tmp_path):
    """Extractor de garaje CHGT: diálogo de accesorios (persiana PER-CR por la boca libre) y cuadro de mando."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects, panels
    doc = App.newDocument("garaje_acc")
    o = doc.addObject("Part::Feature", "L")
    o.Shape = Part.LineSegment(Vector(0, 0, 2500), Vector(20000, 0, 2500)).toShape()
    t = objects.make_terminal(Vector(20000, 0, 2500), 20000, doc)
    t.PerdidaPropia = 30.0
    src = objects.make_source(Vector(0, 0, 2500), doc, "extractor")
    src.Catalogo = "S&P CHGT"
    src.TemperaturaHumos = "400ºC/2h"
    net = objects.make_network([o], doc)
    net.TipoRed = "extraccion"
    commands.auto_calculate(doc, show=False)
    src.ModeloVentilador = objects.RESULTS[net.Name][1].fan_selection.model
    doc.recompute()
    rows, opts, cur = commands.fan_accessory_rows(src)
    assert "persiana" in opts and rows
    assert all("PER-CR" not in r[1] for r in rows)         # la persiana va por la boca libre
    commands.apply_fan_accessories(src, {}, "persiana")
    assert any(a.startswith("PER-CR") for a in src.AccesoriosMontaje)
    assert objects.make_fan_panel(Vector(1000, 1000, 1500), doc).Modelo == "DEMARO"
    eq = panels.bc3_equipment([net])
    texts = [getattr(it, "text", "") for it, _ in eq]
    assert any(t.startswith("Cuadro eléctrico de mando y protección DEMARO") and "1 ventilador" in t and "SI 3-8" in t for t in texts)
    assert any("PER-CR" in str(getattr(it, "code", "")) + str(getattr(it, "text", "")) for it, _ in eq)
    assert src.Montaje == "colgado del techo"
    assert any(t.startswith("Kit de suspensión a forjado del ventilador S&P CHGT") and "sin tacos" in t
               for t in texts)
    objects.make_fan_panel(Vector(0, 5000, 1500), doc, "bomberos")
    src.Montaje = "apoyado en el suelo"
    texts = [getattr(it, "text", "") for it, _ in panels.bc3_equipment([net])]
    assert any(t.startswith("Cuadro de mando para bomberos") and "SI 3-8" in t for t in texts)
    assert sum(t.startswith("Cuadro eléctrico de mando") for t in texts) == 1
    assert any(t.startswith("Bancada para el ventilador") for t in texts)


def test_pieza_especial_a_mano():
    """Extractor en el suelo, montante y pieza especial elegida a mano en el codo de arriba."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects
    doc = App.newDocument("sala")
    o1 = doc.addObject("Part::Feature", "L1")
    o1.Shape = Part.LineSegment(Vector(0, 0, 300), Vector(0, 0, 3000)).toShape()
    o2 = doc.addObject("Part::Feature", "L2")
    o2.Shape = Part.LineSegment(Vector(0, 0, 3000), Vector(8000, 0, 3000)).toShape()
    objects.make_terminal(Vector(8000, 0, 3000), 3000, doc)
    objects.make_source(Vector(0, 0, 300), doc, "extractor")
    net = objects.make_network([o1, o2], doc)
    net.TipoRed = "extraccion"
    pe = objects.make_fitting_choice(Vector(120, 0, 2900), doc, "K manual")
    pe.K = 0.9
    pe.Descripcion = "Codo con directrices"
    commands.auto_calculate(doc, show=False)
    _, res = objects.RESULTS[net.Name]
    codo = [f for f in res.fittings.values() if f.kind == "codo"][0]
    assert codo.k == pytest.approx(0.9) and "Codo con directrices" in codo.detail
    assert "RedAire_FittingChoice" in commands.COMMANDS


def test_dialogos_guiados_de_garaje(monkeypatch):
    """Cuadro de datos del garaje y cuadro del extractor: se construyen y aplican lo elegido."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import ambientes, commands, floors, objects
    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self: 1, raising=False)
    monkeypatch.setattr(QtWidgets.QDialog, "exec_", lambda self: 1, raising=False)
    doc = App.newDocument("garaje_dlg")
    floors.make_floor(doc, "Sótano 1", -3000.0)
    out = ambientes.setup_dialog(doc)
    assert "Sótano 1" in out and out["Sótano 1"]["ControlHumo"] is True
    ex = objects.make_source(Vector(0, 0, -500), doc, "extractor")
    ex2 = objects.make_source(Vector(9000, 0, -500), doc, "extractor")
    imp = objects.make_source(Vector(0, 9000, -500), doc, "impulsor")
    ex3 = objects.make_source(Vector(0, 5000, -500), doc, "extractor")
    monkeypatch.setattr(commands.App, "GuiUp", True, raising=False)
    monkeypatch.setattr(doc, "recompute", lambda: None, raising=False)
    assert commands.fan_setup_dialog(ex)
    assert "CHGT" in ex.Catalogo and ex.TemperaturaHumos == "300ºC/2h" and ex.Montaje == "colgado del techo"
    assert ex.RepetirAjuste                              # «igual para los siguientes», marcado por defecto
    monkeypatch.setattr(commands, "fan_setup_dialog", lambda s: pytest.fail("no debe volver a preguntar"))
    assert commands.fan_setup(ex2)
    assert (ex2.Catalogo, ex2.TemperaturaHumos, ex2.Montaje) == (ex.Catalogo, ex.TemperaturaHumos, ex.Montaje)
    asked = []
    monkeypatch.setattr(commands, "fan_setup_dialog", lambda s: asked.append(s.Label) or True)
    commands.fan_setup(imp)                              # otra función: sí pregunta
    ex.RepetirAjuste = ex2.RepetirAjuste = False
    commands.fan_setup(ex3)
    assert len(asked) == 2                               # desmarcado: vuelve a preguntar


def test_iman_en_extraccion_solo_modelos_de_extraccion():
    """Rejillas con imán junto a un conducto de extracción: solo salen modelos de retorno/extracción."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, magnet_tool, objects
    doc = App.newDocument("iman_ext")
    main = doc.addObject("Part::Feature", "Principal")
    main.Shape = Part.LineSegment(Vector(0, 0, 3000), Vector(10000, 0, 3000)).toShape()
    objects.make_terminal(Vector(10000, 0, 3000), 2000, doc)
    objects.make_source(Vector(0, 0, 3000), doc, "extractor")
    net = objects.make_network([main], doc)
    net.TipoRed = "extraccion"
    commands.auto_calculate(doc, show=False)
    tool = magnet_tool.start(doc, _FakeView())
    items = [tool.panel.model.itemText(i) for i in range(tool.panel.model.count())]
    assert tool.panel.sign is False
    assert "KOOLAIR 20-45-H" in items and "KOOLAIR 22-5" in items
    assert "KOOLAIR 20-DH" not in items and "KOOLAIR 21-DVC" not in items
    assert tool.panel.model.currentText() != "manual"
    tool.finish()


def test_garaje_separacion_y_zonas_voronoi():
    """Garaje: aviso de separación entre rejillas de extracción y zonas de Voronoi dibujadas por planta."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import ambientes, commands, floors, objects
    doc = App.newDocument("garaje_vor")
    ambientes.set_current(doc, "garaje")
    floors.make_floor(doc, "Sótano 1", -3000.0)
    objects.make_terminal(Vector(0, 0, -500), 1000, doc)
    objects.make_terminal(Vector(9000, 0, -500), 1000, doc)
    assert "✓" in ambientes.spacing_hint(doc, (5000, 0, -500))
    assert "más de 10 m" in ambientes.spacing_hint(doc, (25000, 0, -500))
    out = ambientes.zones(doc)
    assert len(out["Sótano 1"]) == 2
    vor = [o for o in doc.Objects if o.Name.startswith("Voronoi_")]
    assert len(vor) == 1 and vor[0].RedAirePlantilla
    ambientes.zones(doc)                                 # se rehace, no se duplica
    assert len([o for o in doc.Objects if o.Name.startswith("Voronoi_")]) == 1
    assert "100 m²" in ambientes.zones_text(out)
    assert "RedAire_GarageZones" in commands.COMMANDS


def test_zona_de_garaje_por_clics():
    """Zona de garaje: 4 esquinas y Enter; su área va a la superficie útil y recorta las zonas de extracción."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import ambientes, commands, floors, guide_panel, objects, zone_tool
    doc = App.newDocument("garaje_zona")
    ambientes.set_current(doc, "garaje")
    f = floors.make_floor(doc, "Sótano 1", -3000.0)
    ambientes.ensure_garage_props(f)
    view = _FakeView()
    tool = zone_tool.ZoneTool(doc, f, view)
    assert "esquinas" in tool.panel.step.text()

    def click(x, y):
        view.cbs[0]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (x, y)})
    for x, y in ((0, 0), (2000, 0), (2000, 1000), (0, 1000)):     # 20 x 10 m
        click(x, y)
    assert "200.0 m²" in tool.panel.step.text()
    view.cbs[0]({"Type": "SoKeyboardEvent", "State": "DOWN", "Key": "RETURN"})
    z = tool.result
    assert z is not None and abs(z.Area - 200.0) < 0.01 and abs(f.SuperficieUtil - 200.0) < 0.01
    assert view.cbs == []
    assert guide_panel.state(doc)["zonas_garaje"] == 1
    objects.make_terminal(Vector(5000, 5000, -500), 1000, doc)
    objects.make_terminal(Vector(15000, 5000, -500), 1000, doc)
    out = ambientes.zones(doc)
    assert [round(a) for _, a, _ in out["Sótano 1"]] == [100, 100]
    assert "RedAire_GarageArea" in commands.COMMANDS
    nets_lines = objects.auto_lines(doc)
    assert z not in nets_lines


def test_vigas_y_pilares_y_aviso_al_trazar():
    """Vigas y pilares dibujados por clics; el trazado avisa al cruzarlos e Interferencias los ve."""
    import FreeCAD as App
    from redaire.gui import floors, guide_panel, objects, route_tool, structure_tool
    doc = App.newDocument("estructura")
    f = floors.make_floor(doc, "Planta 1", 0.0)
    floors.make_floor(doc, "Planta 2", 3500.0)
    view = _FakeView()
    tool = structure_tool.StructTool(doc, f, view, "viga")
    assert "INICIO" in tool.panel.step.text()
    tool.panel.width.setValue(400)
    tool.panel.depth.setValue(600)

    def click(x, y):
        view.cbs[-1]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (x, y)})
    click(500, -500)
    assert "FINAL" in tool.panel.step.text()
    click(500, 500)                                         # viga en x = 5000, de y -5000 a 5000
    tool.panel.mode.setCurrentText("pilar")
    click(1000, 0)                                          # pilar en (10000, 0)
    view.cbs[-1]({"Type": "SoKeyboardEvent", "State": "DOWN", "Key": "RETURN"})
    els = structure_tool.elements(doc)
    assert [e.kind for e in els] == ["viga", "pilar"] and els[0].z0 == 2900.0 and els[0].z1 == 3500.0
    assert guide_panel.state(doc)["estructura"] == 2
    assert not [o for o in objects.auto_lines(doc) if objects.proxy_type(o) == "RedAire_Structure"]
    rt = route_tool.RouteTool(doc, view)
    rt.route.z = 2600.0
    rt.route.points.append((0.0, 0.0, 2600.0))
    assert "cabe con alto ≤ 500" in rt.structure_hint((8000.0, 0.0, 2600.0))
    assert "pilar" in rt.structure_hint((12000.0, 0.0, 2600.0))
    from redaire.core.route import Snap
    rt.route.z = 3000.0
    rt.route.points[:] = [(0.0, 0.0, 3000.0), (8000.0, 0.0, 3000.0)]
    rt.route.starts[:] = [Snap(p, "libre") for p in rt.route.points]
    assert rt.jump_beams() == 1 and len(rt.route.points) == 6
    assert min(p[2] for p in rt.route.points) == 2900.0 - 50 - 150
    rt.finish(close=False) if hasattr(rt, "finish") else None
    from redaire.gui import clash_tool
    items, _, _ = clash_tool._architecture(doc)
    assert {i.kind for i in items} == {"viga", "pilar"}


def test_bim_estructura_y_garaje():
    """Vigas y pilares desde objetos BIM (IfcType Beam/Column) y elementos de garaje en el modelo BIM."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import bim, floors, objects, structure_tool

    class _V:
        def __init__(self, x, y, z):
            self.Point = Vector(x, y, z)

    class _BB:
        def __init__(self, z0, z1):
            self.ZMin, self.ZMax = z0, z1

    class _Sh:
        def __init__(self, pts, z0, z1):
            self.Vertexes = [_V(x, y, z) for x, y in pts for z in (z0, z1)]
            self.BoundBox = _BB(z0, z1)

        def isNull(self):
            return False

    doc = App.newDocument("bim_estr")
    floors.make_floor(doc, "Sótano 1", -3000.0)
    floors.make_floor(doc, "Planta baja", 0.0)
    v = doc.addObject("Part::Feature", "IfcBeam")
    v.IfcType = "Beam"
    v.Shape = _Sh([(0, -200), (8000, -200), (8000, 200), (0, 200)], -600.0, 0.0)
    c = doc.addObject("Part::Feature", "IfcColumn")
    c.IfcType = "Column"
    c.Shape = _Sh([(-200, -200), (200, -200), (200, 200), (-200, 200)], -3000.0, 0.0)
    assert len(structure_tool.bim_members(doc)) == 2
    assert structure_tool.from_bim(doc) == 2
    assert structure_tool.from_bim(doc) == 2                    # se pone al día, no duplica
    els = structure_tool.elements(doc)
    assert sorted(e.kind for e in els) == ["pilar", "viga"]
    viga = next(e for e in els if e.kind == "viga")
    assert viga.z0 == -600.0 and viga.z1 == 0.0
    assert structure_tool.elements(doc, with_bim=False) == []
    objects.make_co_detector(Vector(1000, 1000, -1300), doc)
    objects.make_fan_panel(Vector(2000, 1000, -1500), doc, "bomberos")
    sil = objects.make_silencer(Vector(500, 0, -500), doc)
    sil.SilDiametro = "630"
    info = bim.make_bim(doc)
    comps = bim.bim_components(doc)
    types = sorted(x.IfcType for x in comps)
    assert types == ["Duct Silencer", "Electric Distribution Board", "Sensor"]
    assert info["elementos"] == 3
    det = next(x for x in comps if x.IfcType == "Sensor")
    assert "COSENSOR" in det.IfcProperties["TipoPredefinido"]
    bim.make_bim(doc)
    assert len(bim.bim_components(doc)) == 3


def test_pantalon_se_dibuja_con_dos_conductos():
    from redaire.core import solve
    from redaire.gui import objects
    from test_structure import _red_bajo_altura_libre
    net = _red_bajo_altura_libre(4000)
    res = solve(net)
    sol = dict((k, s) for k, s in objects.element_solids(net, res) if k[0] == "seg")
    assert ("seg", "T3") in sol                                  # el tramo en pantalón se dibuja


def test_deteccion_co_no2_madrid():
    """Madrid: detectores de CO + NO₂ repartidos en la zona de garaje (malla 14,1 m), central, paneles de alarma,
    cableado en el BC3 y comprobaciones de NO₂, cobertura, central y paneles."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.core import bc3
    from redaire.gui import ambientes, floors, objects, panels
    from redaire.gui.zone_tool import make_zone
    doc = App.newDocument("garaje_co")
    ambientes.set_current(doc, "garaje")
    f = floors.make_floor(doc, "Sótano 1", -3000.0)
    f.Plazas, f.SuperficieUtil = 40, 1500.0
    ambientes.ensure_garage_props(f)
    f.Municipio = "Madrid"
    make_zone([(0, 0), (50000, 0), (50000, 30000), (0, 30000)], f, doc)
    assert "CO + NO₂" in ambientes.co_status(doc, f) and "≥ 8" in ambientes.co_status(doc, f)
    n = ambientes.auto_detectors(doc, f)
    assert n == 12 and ambientes.auto_detectors(doc, f) == 0           # la segunda vez no repite
    dets = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_CODetector"]
    assert all(o.Gases == "CO + NO2" and o.Label.startswith("DCN") for o in dets)
    assert all(abs(o.Placement.Base.z - (-3000 + 1700)) < 1e-6 for o in dets)
    objects.make_co_detector(Vector(100, 100, -1500), doc, element="central")
    objects.make_co_detector(Vector(200, 15000, -800), doc, element="panel de alarma")
    rep = ambientes.check_garage(doc)[0]
    ch = {c.item: c for c in rep.checks}
    assert ch["Detectores de NO₂"].ok is True and ch["Detectores de NO₂"].actual == "12"
    assert ch["Cobertura de los detectores"].ok is True
    assert ch["Central de detección"].ok is True and ch["Paneles de alarma «Atmósfera peligrosa»"].actual == "1"
    assert ch["Detectores de CO por superficie"].ok is True and "50 ppm" in ch["Detección de CO"].required
    cab = ambientes.co_cable_m(doc)
    assert cab["Sótano 1"] > 100
    equip = panels.garage_equipment(doc)
    kinds = [it.kind for it, _ in equip]
    assert kinds.count("detector CO+NO2") == 12 and "central CO" in kinds and "panel alarma CO" in kinds
    cable = next(it for it, _ in equip if it.kind == "cable CO")
    assert cable.unit == "ml" and abs(cable.qty - round(cab["Sótano 1"], 1)) < 1e-9
    parts = bc3.build_partidas([], equipment=equip)
    assert any(p.unit == "ml" and "Cableado" in p.summary for ps in parts.values() for p in ps)
    from redaire.gui import guide_panel                  # con un panel de alarma, el panel Pasos no falla
    st = guide_panel.state(doc)
    assert st["co_paneles"] == 1 and st["co_central"] == 1 and st["co_detectores"] == 12


def test_cobertura_detectores_voronoi():
    """Voronoi de los detectores recortado a la zona de garaje: rojo donde algún punto queda a más de 11 m."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import ambientes, floors, objects
    from redaire.gui.zone_tool import make_zone
    doc = App.newDocument("garaje_cob")
    ambientes.set_current(doc, "garaje")
    f = floors.make_floor(doc, "Sótano 1", -3000.0)
    ambientes.ensure_garage_props(f)
    make_zone([(0, 0), (40000, 0), (40000, 20000), (0, 20000)], f, doc)
    objects.make_co_detector(Vector(5000, 5000, -1300), doc)        # uno solo en una esquina: huecos
    out = ambientes.detection_zones(doc)
    (name, area, far), = out["Sótano 1"]
    assert abs(area - 800) < 1 and far > 11 and doc.getObject("DeteccionHuecos_" + f.Name) is not None
    assert "con huecos" in ambientes.detection_zones_text(out)
    for o in [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_CODetector"]:
        doc.removeObject(o.Name)
    ambientes.auto_detectors(doc, f)
    out = ambientes.detection_zones(doc)
    assert all(d <= 11 for _, _, d in out["Sótano 1"]) and "todo cubierto" in ambientes.detection_zones_text(out)
    assert doc.getObject("DeteccionHuecos_" + f.Name) is None and doc.getObject("DeteccionBien_" + f.Name)


def test_cfd_barrido_del_garaje(tmp_path, monkeypatch):
    """CFD: RedAire monta el caso de OpenFOAM con la zona, los pilares, las rejillas (área efectiva, dirección,
    alcance) y la admisión natural; sin OpenFOAM lo dice; el resultado se pinta por colores en la planta."""
    import os
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.core import cfd_case as cc
    from redaire.gui import ambientes, cfd, commands, floors, objects
    from redaire.gui.structure_tool import make_element
    from redaire.gui.zone_tool import make_zone
    doc = App.newDocument("garaje_cfd")
    ambientes.set_current(doc, "garaje")
    f = floors.make_floor(doc, "Sótano 1", -3000.0)
    ambientes.ensure_garage_props(f)
    make_zone([(0, 0), (30000, 0), (30000, 20000), (0, 20000)], f, doc)
    o = doc.addObject("Part::Feature", "L")
    o.Shape = Part.LineSegment(Vector(2000, 10000, -700), Vector(28000, 10000, -700)).toShape()
    for x in (8000, 16000, 24000):
        objects.make_terminal(Vector(x, 10000, -700), 1500, doc)
    objects.make_terminal(Vector(28000, 10000, -700), 1500, doc)
    objects.make_source(Vector(2000, 10000, -700), doc, "extractor")
    net = objects.make_network([o], doc)
    net.TipoRed = "extraccion"
    commands.auto_calculate(doc, show=False)
    rn = objects.make_natural_opening(Vector(0, 5000, -1500), doc)
    rn.Ancho, rn.Alto = 1000.0, 600.0
    make_element("pilar", [(14800, 4800), (15200, 4800), (15200, 5200), (14800, 5200)], f, doc)
    inp = cfd.build_input(doc, f)
    assert len(inp.zones) == 1 and inp.height == 3000.0 and len(inp.grilles) >= 3 and len(inp.openings) == 1
    assert len(inp.obstacles) == 1
    assert all(g.kind == "extraccion" and g.q > 0 for g in inp.grilles)
    monkeypatch.setattr(cfd, "case_dir", lambda d, fl: str(tmp_path / "caso"))
    case, info, throws = cfd.prepare(doc, f)
    for p in ("Allrun", "system/blockMeshDict", "system/snappyHexMeshDict", "0/U", "constant/triSurface/garaje.stl"):
        assert os.path.exists(os.path.join(case, p)), p
    u = open(os.path.join(case, "0", "U")).read()
    assert "flowRateOutletVelocity" in u and "pressureInletOutletVelocity" in u
    from redaire.gui import cfd_panel, foam
    monkeypatch.setattr(foam, "find", lambda: None)
    assert cfd.runner(case) is None and "No encuentro OpenFOAM" in cfd.launch(doc, f, case)
    assert cfd.LAST[f.Name][0] == case
    dlg = cfd_panel.open_panel(doc, f, case, info, throws)            # cuadro guiado: paso 1, instalar
    assert "Paso 1 de 4" in dlg.guide.text() and not dlg.btn_run.isEnabled()
    assert "No hay OpenFOAM" in dlg.foam_lbl.text()
    monkeypatch.setattr(foam, "find", lambda: foam.Foam("path", label="OpenFOAM del sistema"))
    dlg.refresh()
    assert "Paso 2 de 4" in dlg.guide.text() and dlg.btn_run.isEnabled() and not dlg.btn_install.isVisible()
    dlg.tick_run(cc.Progress("Calculando el aire (simpleFoam)", 0.5, 700, {"p": 0.01}))
    assert dlg.bar.value() == 500 and "iteración 700" in dlg.stage.text() and "p 1.0e-02" in dlg.stage.text()
    dlg.finished("resumen", True)
    dlg.close()
    res = cc.Result([(500, 500, 0.02), (1500, 500, 0.15), (2500, 500, 0.6)], 1.0, 3.0, 0.26, iterations=300, converged=True)
    cfd.draw(doc, f, res)
    for pre in ("CFD_quieto_", "CFD_lento_", "CFD_bien_"):
        assert doc.getObject(pre + f.Name) is not None
    assert "33 %" in cfd.summary(f.Label, res) and "RedAire_GarageCFD" in commands.COMMANDS
    assert "Libro Blanco" in cfd.summary(f.Label, res) and "≤ 3 m/s" in cfd.summary(f.Label, res)
    fast = cc.Result(res.points, 1.0, 3.0, 0.26, fast_m2=4.0, v_max=4.2)
    assert "más de 3 m/s en 4 m²" in cfd.summary(f.Label, fast)
    # flechas, cortes y líneas de corriente con un campo de prueba (aire a 1 m/s en x)
    cells, vel = [], []
    for i in range(20):
        for j in range(8):
            for k in range(6):
                cells.append(((i + 0.5) * 0.5, (j + 0.5) * 0.5, -3.0 + (k + 0.5) * 0.5))
                vel.append((1.0 if i < 10 else 0.05, 0.0, 0.0))
    n = cfd.draw_extras(doc, f, case, cc.Grid(cells, vel))
    assert n["flechas"] == 10 and n["líneas"] >= 1 and n["corte longitudinal"] == 120
    g = doc.getObject("CFD_" + f.Name)
    assert g is not None and doc.getObject("CFD_flechas_" + f.Name) in g.Group
    assert doc.getObject("CFD_lineas_2_" + f.Name) is not None and doc.getObject("CFD_corteX_0_" + f.Name)


def test_boton_interrogacion_ayuda_sin_salir():
    """«?»: ficha de cada herramienta, buscador, señalar un botón y «?» en los cuadros y en Pasos."""
    from redaire.core import helpdoc
    from PySide6 import QtCore, QtGui
    from redaire.gui import commands, toolbars, whatsthis
    for name in commands.COMMANDS:
        md = whatsthis.card_md(name)
        assert md.startswith("## ") and "### Qué hace" in md, name
    for name in ("RedAire_GarageCO", "RedAire_GarageCFD", "RedAire_GarageCheck", "RedAire_Structure",
                 "RedAire_GarageExtractor", "RedAire_GarageDistribute", "RedAire_FirePanel"):
        assert name in commands.COMMANDS and helpdoc.norms(name)[0], name
    assert "RedAire_WhatsThis" in toolbars.COMMON_TOP[0][1] and "RedAire_WhatsThis" in toolbars.all_commands()
    md = whatsthis.card_md("RedAire_GarageCO")
    assert "OCAS" in md and "Criterio RedAire" in md and "Barra «Garaje»" in md
    d = whatsthis.show("RedAire_GarageCFD")
    assert "Barrido del aire" in d.view.toPlainText()
    d.search.setText("detector")
    names = [d.tree.topLevelItem(i).child(j).data(0, QtCore.Qt.UserRole)
             for i in range(d.tree.topLevelItemCount()) for j in range(d.tree.topLevelItem(i).childCount())]
    assert "RedAire_GarageCO" in names and "RedAire_Route" not in names
    # señalar: el próximo clic sobre un botón de RedAire abre su ficha en vez de ejecutarlo
    act = QtGui.QAction("Dibujar conducto") if hasattr(QtGui, "QAction") else QtWidgets.QAction("Dibujar conducto")
    act.setObjectName("RedAire_Route")
    tb = QtWidgets.QToolButton()
    tb.setDefaultAction(act)
    whatsthis.start_pick()
    assert whatsthis.STATE["picker"] is not None
    ev = QtGui.QMouseEvent(QtCore.QEvent.MouseButtonPress, QtCore.QPointF(2, 2), QtCore.QPointF(2, 2),
                           QtCore.Qt.LeftButton, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    assert whatsthis.STATE["picker"].eventFilter(tb, ev) is True
    assert whatsthis.STATE["picker"] is None and d.current == "RedAire_Route"
    btn = QtWidgets.QPushButton("paso")
    btn.redaire_command = "RedAire_GarageSetup"
    whatsthis.start_pick()
    assert whatsthis.STATE["picker"].eventFilter(btn, ev) is True and d.current == "RedAire_GarageSetup"
    whatsthis.start_pick()
    esc = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier)
    assert whatsthis.STATE["picker"].eventFilter(btn, esc) is True and whatsthis.STATE["picker"] is None
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok)
    whatsthis.add_help(bb, "RedAire_Floors").click()
    assert d.current == "RedAire_Floors"
    from redaire.gui import route_tool
    assert route_tool.RoutePanel.getStandardButtons(None) & QtWidgets.QDialogButtonBox.Help
    d.close()


def test_montante_entre_plantas_guiado(monkeypatch):
    """Montante: cuadro (circuito, plantas y cotas), clic enganchado al conducto y red recalculada con él."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, floors, guide_panel, objects, riser_tool
    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self: 1, raising=False)
    monkeypatch.setattr(QtWidgets.QDialog, "exec_", lambda self: 1, raising=False)
    doc = App.newDocument("montante")
    s1 = floors.make_floor(doc, "Sótano 1", -3000.0)
    pb = floors.make_floor(doc, "Planta baja", 0.0)
    z = s1.Cota + s1.AlturaInstalacion
    o = doc.addObject("Part::Feature", "L")
    o.Shape = Part.LineSegment(Vector(0, 0, z), Vector(10000, 0, z)).toShape()
    objects.tag_line(o, "admision")
    for x in (3000, 6000, 9000):
        objects.make_terminal(Vector(x, 0, z), 500, doc)
    objects.make_source(Vector(0, 0, z), doc, "impulsor")
    net = objects.make_network([o], doc)
    net.TipoRed = "admision"
    opts = riser_tool.dialog(doc, floors.floors(doc), "Sótano 1", "admision")
    assert opts["circuit"] == "admision" and opts["floor0"] is s1 and opts["floor1"] is pb
    m, txt = riser_tool.make(doc, opts, (9800, 150))
    assert m in net.Lineas and getattr(m, objects.CIRCUIT_PROP) == "admision"
    assert "enganchado al final" in txt and "Planta baja" in txt
    commands.auto_calculate(doc, show=False)
    model, _res = objects.RESULTS[net.Name]
    top = pb.Cota + pb.AlturaInstalacion
    assert any(abs(n.xyz[2] - top) < 1 and abs(n.xyz[0] - 10000) < 1 for n in model.nodes.values())
    st = guide_panel.state(doc)
    assert st["montantes"] == 1
    from redaire.core import guide
    assert guide.done_steps(st)["montante"]
    assert any(s.command == "RedAire_Riser" for s in guide.STEPS_GARAJE)
    assert riser_tool.default_circuit(doc) in ("extraccion", "admision", "impulsion")


def test_guia_sin_seleccion_previa_y_siguiente_paso():
    """Herramientas que pedían seleccionar antes: ahora piden el clic; tras calcular, la barra dice qué toca."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects, route_pick
    L = [((0, 0, 2800), (10000, 0, 2800)), ((10000, 0, 2800), (10000, 6000, 2800))]
    assert route_pick.snap_click((5000, 200, 0), L) == (5000, 0, 2800)
    assert route_pick.snap_click((9850, 150, 0), L) == (10000, 0, 2800)            # cerca del codo: el vértice
    assert route_pick.snap_click((3000, 150, 0), L, endpoint=True) == (0, 0, 2800)
    assert route_pick.snap_click((5000, 3000, 0), L) is None
    doc = App.newDocument("guia_hint")
    o = doc.addObject("Part::Feature", "L")
    o.Shape = Part.LineSegment(Vector(0, 0, 2800), Vector(10000, 0, 2800)).toShape()
    objects.make_source(Vector(0, 0, 2800), doc)
    commands.auto_calculate(doc, show=False)
    assert commands.next_hint(doc).startswith("Siguiente paso: Pon rejillas")


def test_garaje_sin_fancoil_ni_climatizacion():
    """En un garaje no sale nada de climatización: ni barra, ni menú, ni «?», ni se puede pulsar."""
    import FreeCAD as App
    from redaire.gui import ambientes, commands, toolbars, whatsthis
    off = toolbars.hidden_commands("aire", "garaje")
    assert {"RedAire_Fancoil", "RedAire_Diffuser", "RedAire_Recovery", "RedAire_Flex"} <= set(off)
    assert "RedAire_Fancoil" not in toolbars.hidden_commands("aire", "")
    doc = App.newDocument("garaje_sin_fancoil")
    App.ActiveDocument = doc
    assert commands.COMMANDS["RedAire_Fancoil"].IsActive()
    ambientes.set_current(doc, "garaje")
    for c in ("RedAire_Fancoil", "RedAire_Diffuser", "RedAire_Recovery", "RedAire_Flex"):
        assert not commands.COMMANDS[c].IsActive(), c
    d = whatsthis.AskDialog()
    names = [d.tree.topLevelItem(i).child(j).data(0, 256)
             for i in range(d.tree.topLevelItemCount()) for j in range(d.tree.topLevelItem(i).childCount())]
    assert "RedAire_Fancoil" not in names and "RedAire_GarageCO" in names
    d.close()
    App.ActiveDocument = None


def test_copy_tool_guided_to_other_floor():
    """Copiar red guiado: pincha un conducto (coge su red con rejillas y ventilador), punto base, destino en otra
    planta con giro; queda una red aparte calculada."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import commands, copy_tool, floors, objects
    doc = App.newDocument("copiar_red")
    floors.make_floor(doc, "Planta baja", 0, 3000, 2600)
    floors.make_floor(doc, "Planta 1", 3500, 3000, 2600)
    import Part
    for i, (a, b) in enumerate([((0, 0, 2800), (8000, 0, 2800)), ((4000, 0, 2800), (4000, 3000, 2800))]):
        o = doc.addObject("Part::Feature", f"Linea{i}")
        o.Shape = Part.LineSegment(Vector(*a), Vector(*b)).toShape()
    objects.make_source(Vector(0, 0, 2800), doc)
    objects.make_terminal(Vector(8000, 0, 2800), 400, doc)
    objects.make_terminal(Vector(4000, 3000, 2800), 400, doc)
    assert commands.auto_calculate(doc, show=False).Estado.startswith("CÁLCULO")
    view = _FakeView()
    tool = copy_tool.CopyTool(doc, view)

    def ev(x, y, kind="SoMouseButtonEvent"):
        view.cbs[-1]({"Type": kind, "Button": "BUTTON1", "State": "DOWN", "Position": (x, y)})

    assert tool.stage() == "elegir" and "Paso 1" in tool.panel.step.text()
    ev(200, 300)                                     # lejos de todo: sigue en el paso 1
    assert tool.stage() == "elegir" and "no hay conducto" in tool.panel.step.text()
    ev(200, 2)                                       # pincha el tronco
    assert tool.stage() == "base"
    lines, items = tool.lines_items()
    assert len(lines) == 2 and len(items) == 3
    tool.panel.floor.setCurrentIndex(2)              # Planta 1
    tool.panel.angle.setCurrentIndex(1)              # 90°
    assert "Planta 1" in tool.panel.step.text()
    ev(0, 0)                                         # punto base: boca del ventilador
    assert tool.stage() == "destino"
    ev(2000, 0, "SoLocation2Event")                  # vista previa
    assert tool.preview is not None
    ev(2000, 0)                                      # destino
    assert tool.result and tool.preview is None and not view.cbs
    news = [o for o in tool.result if objects.proxy_type(o) == "RedAire_Terminal"]
    pts = sorted((round(o.Placement.Base.x), round(o.Placement.Base.y), round(o.Placement.Base.z)) for o in news)
    assert pts == [(17000, 4000, 6300), (20000, 8000, 6300)]
    nets = [n for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"]
    assert len(nets) == 2 and all(n.Estado.startswith("CÁLCULO") for n in nets), [n.Estado for n in nets]
    assert "Copiada en Planta 1" in tool.panel.step.text()
    assert doc.undo[-1] == "Copiar red" and not doc.HasPendingTransaction    # copia + cálculo: un solo Ctrl+Z


def test_copy_tool_back_and_escape():
    from redaire.gui import copy_tool
    doc = _route_doc()
    view = _FakeView()
    tool = copy_tool.CopyTool(doc, view)
    view.cbs[-1]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN", "Position": (300, 0)})
    assert tool.stage() == "base"
    view.cbs[-1]({"Type": "SoKeyboardEvent", "State": "DOWN", "Key": "BACKSPACE"})
    assert tool.stage() == "elegir"
    view.cbs[-1]({"Type": "SoKeyboardEvent", "State": "DOWN", "Key": "ESCAPE"})
    assert not view.cbs and "cancelada" in tool.panel.step.text()


def test_undo_steps_nest_and_every_button_is_one_step():
    """Deshacer: cada operación es un paso, con su cálculo dentro; los botones se envuelven solos."""
    import FreeCAD as App
    from redaire.gui import commands, objects
    doc = _route_doc()
    objects.begin(doc, "Botón", lazy=True)               # el botón solo reserva el paso
    assert not doc.HasPendingTransaction
    with objects.undo_step(doc, "Dentro"):
        assert doc.HasPendingTransaction
        commands.auto_calculate(doc, show=False)         # el cálculo se suma al paso
    assert doc.HasPendingTransaction
    objects.end(doc)
    assert doc.undo == ["Botón"]
    commands.auto_calculate(doc, show=False)             # solo: su propio paso
    assert doc.undo == ["Botón", "Calcular"]
    with pytest.raises(RuntimeError):
        with objects.undo_step(doc, "Falla"):
            raise RuntimeError("x")
    assert doc.undo == ["Botón", "Calcular"] and not doc.HasPendingTransaction
    for name, cmd in commands.COMMANDS.items():
        if not isinstance(cmd, commands._Cmd):
            continue
        assert getattr(type(cmd).Activated, "_undo", False), name
    App.ActiveDocument = doc
    commands.COMMANDS["RedAire_Calculate"].Activated()
    assert doc.undo[-1] == commands.COMMANDS["RedAire_Calculate"].MENU


def test_lock_tool_alto_bloqueado_y_liberar():
    """Bloquear el alto de un tramo (como EasyDuct): el ancho lo calcula RedAire; Liberar vuelve al automático."""
    from FreeCAD import Vector
    from redaire.core.section import lock_text, parse_lock
    from redaire.gui import lock_tool, objects
    assert parse_lock("500x?") == ("", 500.0, None) and parse_lock("?x300") == ("", None, 300.0)
    assert parse_lock("400x200")[0] == "rectangular" and lock_text("?x300") == "alto 300 bloqueado"
    doc = _route_doc()
    objects.make_source(Vector(0, 0, 2800), doc)
    for p in [(8000, 0, 2800), (4000, 3000, 2800)]:
        objects.make_terminal(Vector(*p), 600, doc)
    view = _FakeView()
    tool = lock_tool.start(doc, view)
    click = lambda x, y: view.cbs[-1]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN",  # noqa
                                      "Position": (x, y)})
    assert "Paso 1" in tool.panel.step.text() and not tool.panel.apply.isEnabled()
    click(200, 2)                                    # tronco antes de la te
    assert len(tool.picks) == 1 and "Paso 2" in tool.panel.step.text()
    click(200, 2)                                    # el mismo: no se repite
    assert len(tool.picks) == 1 and tool.mark is not None
    tool.panel.vals["alto"].setValue(150)
    tool.panel.locks["alto"].setChecked(True)
    assert tool.apply() == "?x150"
    s = lock_tool.current(doc, tool.picks[0])
    assert s.section.b == 150 and s.lock == "alto" and s.section.a > 150
    assert "alto bloqueado" in tool.panel.picked.text() and "Alto 150 bloqueado" in tool.panel.step.text()
    assert doc.undo[-1] == "Bloquear medida"
    tool.apply(free=True)
    s = lock_tool.current(doc, tool.picks[0])
    assert not s.locked and s.lock == ""
    view.cbs[-1]({"Type": "SoKeyboardEvent", "State": "DOWN", "Key": "ESCAPE"})
    assert not view.cbs and tool.mark is None


def test_dxf_y_ifc_con_todo_lo_del_garaje(tmp_path):
    """DXF guiado con zona, estructura, detección y cuadros (capas RA_*, marcas cortas y leyenda); el cuadro del IFC
    cuenta lo que va."""
    from FreeCAD import Vector
    from redaire.gui import commands, export_dialog, floors, objects, structure_tool, zone_tool
    doc = _route_doc()
    f = floors.make_floor(doc, "Sotano 1", 0, 2800, 2600)
    objects.make_source(Vector(0, 0, 2800), doc)
    for p in [(8000, 0, 2800), (4000, 3000, 2800)]:
        objects.make_terminal(Vector(*p), 600, doc)
    zone_tool.make_zone([(-1000, -2000), (10000, -2000), (10000, 5000), (-1000, 5000)], f, doc)
    structure_tool.make_element("pilar", [(2000, 1000), (2300, 1000), (2300, 1300), (2000, 1300)], f, doc)
    det = objects.make_co_detector(Vector(3000, 2000, 1600), doc, gases="CO+NO2")
    objects.make_fan_panel(Vector(-500, 4000, 1500), doc, kind="bomberos")
    commands.auto_calculate(doc, show=False)
    dlg = export_dialog.DxfDialog(doc)
    assert dlg.layers["RA_DETECCION"].isChecked() and not dlg.layers["RA_CFD"].isChecked()
    assert "(1)" in dlg.layers["RA_ESTRUCTURA"].text()
    ch = dlg.choice()
    out = commands.plan_labels(doc, str(tmp_path), open_it=False, layers=ch["layers"], only_floors=ch["only_floors"])
    txt = open(out[0], encoding="cp1252").read()
    for layer in ("RA_ZONA_GARAJE", "RA_ESTRUCTURA", "RA_DETECCION", "RA_ELECTRICO", "RA_CONDUCTOS"):
        assert f"\n{layer}\n" in txt, layer
    assert det.Label in txt and "Cuadro de bomberos" in txt and "GARAJE, EQUIPOS Y ACCESORIOS" in txt
    out2 = commands.plan_labels(doc, str(tmp_path), open_it=False, layers=["RA_ZONA_GARAJE"])
    txt2 = open(out2[0], encoding="cp1252").read()
    assert "\nRA_DETECCION\n" not in txt2 and "\nRA_ZONA_GARAJE\n" in txt2
    rows = dict(export_dialog.ifc_counts(doc))
    assert rows["Zonas de garaje → IfcSpace"] == 1 and rows["Vigas y pilares dibujados en RedAire"] == 1
    assert rows["Detectores CO / NO₂"] == 1 and rows["Tramos de conducto"] >= 2
    dlg2 = export_dialog.IfcDialog(doc)
    assert dlg2.table.rowCount() == len(rows) and dlg2.opts["spaces"].isChecked()


def test_avisos_con_ayuda_y_pasos_nuevos():
    from redaire.core import guide
    from redaire.gui import whatsthis
    from redaire.gui.qt import QtWidgets
    box = QtWidgets.QMessageBox()
    b = whatsthis.add_box_help(box, "RedAire_Balance")
    assert b.redaire_command == "RedAire_Balance" and b.text() == "? Ayuda"
    keys = [s.key for s in guide.STEPS]
    assert {"equilibrar", "sectorizacion", "interferencias", "planos", "ifc"} <= set(keys)
    assert {"sectorizacion", "planos", "ifc"} <= {s.key for s in guide.STEPS_GARAJE}
    assert guide.done_steps({"ifc": True})["ifc"]


def test_asistente_de_plantas_cotas_altura_libre_y_dxf(monkeypatch, tmp_path):
    """Asistente: nº de sótanos → cotas y alturas libres (o «no la sé», estimada) → DXF de cada uno a su cota."""
    import FreeCAD as App
    from redaire.core import plantas as pc
    from PySide6 import QtCore
    from redaire.gui import ambientes, floor_wizard, floors
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from test_dxf import ent, make
    path = tmp_path / "s2.dxf"
    path.write_text(make(ent("LINE", (8, "MUROS"), (10, 0), (20, 0), (11, 20), (21, 0)), units=6))
    # núcleo: propuestas y estimación
    rows = pc.plan(2)
    assert [(r.nombre, r.cota) for r in rows] == [("Sótano 2", -5600), ("Sótano 1", -2800)]
    est = pc.estimate([pc.Planta("S2", -6200, 0, "", True), pc.Planta("S1", -3000, 0, "", True)], 300, above=0)
    assert [r.libre for r in est] == [2900, 2700]
    assert any("estimada" in w for w in pc.check(est))
    assert any("2200" in w for w in pc.check([pc.Planta("S1", -3000, 2100)]))
    # cuadro de 3 pasos
    doc = App.newDocument("asistente")
    ambientes.set_current(doc, "garaje")
    w = floor_wizard.FloorWizard(doc)
    w.n_sot.setValue(2)
    w.unknown.setChecked(False)
    w.go_next()
    assert w.page == 1 and w.table.rowCount() == 2 and w.table.item(0, 0).text() == "Sótano 1"
    w.table.item(0, 1).setText("-3000")              # cota real de la sección
    w.table.item(1, 1).setText("-6200")
    w.table.item(1, 3).setCheckState(QtCore.Qt.Checked)   # sótano 2: «no la sé»
    w.go_next()
    assert w.page == 2
    s2 = next(r for r in w.rows if r.nombre == "Sótano 2")
    assert s2.estimada and s2.libre == 2900         # −3000 − (−6200) − 300
    w.choose(s2, 1, str(path))
    zs = []
    real_poly = floors.Part.makePolygon
    monkeypatch.setattr(floors.Part, "makePolygon", lambda pts: (zs.extend(p.z for p in pts), real_poly(pts))[1])
    msgs = floor_wizard.apply_plan(doc, w.rows, "auto")
    fl = floors.floors(doc)
    assert [f.Label for f in fl] == ["Sótano 2", "Sótano 1"] and fl[0].Cota == -6200
    assert floor_wizard.is_estimated(fl[0]) and not floor_wizard.is_estimated(fl[1])
    tpl = floors.template_of(fl[0])
    assert tpl is not None and any("cota -6200" in m for m in msgs)
    assert zs and all(abs(z + 6200) < 1e-6 for z in zs)                     # plano a la cota de su planta
    # el eje de conductos se ajusta a la altura libre (2,50 m < 2,80 por defecto)
    assert fl[1].AlturaInstalacion <= 2500 - floors.MARGEN_TECHO
    # Comprobar CTE: altura libre estimada → PENDIENTE
    chk = ambientes._floor_height_check(fl[0], 2900)
    assert chk.ok is None and "estimada" in chk.actual
    assert ambientes._floor_height_check(fl[1], 2500).ok is True
    # cambiar la cota en la tabla del panel mueve el plano con ella
    panel = floors.FloorsPanel(doc)
    assert panel.table.horizontalHeaderItem(2).text() == "Altura libre (mm)"
    zs.clear()
    panel.table.item(0, 1).setText("-6500")
    panel._apply_table()
    assert fl[0].Cota == -6500 and floors.template_of(fl[0]) is not None
    assert zs and all(abs(z + 6500) < 1e-6 for z in zs)                     # el plano se rehace a la nueva cota
    # todo el asistente es un solo paso de deshacer
    assert any("Asistente de plantas" in str(u) for u in getattr(doc, "undo", []))


def test_anadir_planta_y_cargar_dxf_guiados(monkeypatch, tmp_path):
    """Añadir planta pregunta dónde (sótano), cota y altura libre; cargar DXF pregunta la planta y su cota."""
    import FreeCAD as App
    from redaire.gui import floors
    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self: 1, raising=False)
    monkeypatch.setattr(QtWidgets.QDialog, "exec_", lambda self: 1, raising=False)
    doc = App.newDocument("guiado")
    s1 = floors.make_floor(doc, "Sótano 1", -3000)
    opts = floors.new_floor_dialog(doc)
    assert opts["below"] and opts["name"] == "Sótano 2"
    assert opts["cota"] == -3000 - floors.FORJADO - opts["libre"]
    pick = floors.import_floor_dialog(floors.floors(doc), s1)
    assert pick == (s1, -3000)


def test_texto_y_cotas_en_el_plano(tmp_path):
    """Texto libre y cotas (como EasyDuct), guiados: en la vista, en el DXF de la planta y en la lámina."""
    import FreeCAD as App
    from redaire.core import annot, dxf_out, sheet
    from redaire.gui import annot_tool, floors
    # núcleo: medida, desfase y cota legible
    assert annot.fmt(5230) == "5,23" and annot.fmt(5230, "mm") == "5230" and annot.fmt(5230, "cm") == "523"
    assert annot.offset_for((0, 0), (1000, 0), (500, 400)) == 400
    lines, txs = annot.geometry(annot.Note("cota", 0, p1=(1000, 0), p2=(0, 0), offset=-400), 150)
    assert len(lines) == 5 and txs[0][1] == "1,00" and txs[0][3] == 0.0        # de derecha a izquierda: legible
    doc = App.newDocument("anotaciones")
    s1 = floors.make_floor(doc, "Sótano 1", -3000)
    view = _FakeView()
    click = lambda x, y: view.cbs[-1]({"Type": "SoMouseButtonEvent", "Button": "BUTTON1", "State": "DOWN",  # noqa
                                      "Position": (x, y)})
    # texto: sin texto pide escribirlo; luego cada clic pone uno
    tt = annot_tool.start_text(doc, view)
    assert "Paso 1" in tt.panel.step.text()
    click(100, 100)
    assert "Falta el texto" in tt.panel.step.text() and not tt.placed
    tt.panel.text.setPlainText("Sala de ventiladores\nVer detalle 3")
    assert "Paso 2" in tt.panel.step.text()
    tt.panel.size.setCurrentText("grande")
    click(100, 100)
    assert len(tt.placed) == 1 and tt.placed[0].Punto.z == s1.Cota + 10.0
    tt.finish()
    assert not view.cbs
    # medir y acotar: 2 clics = distancia; el tercero, la cota
    dt = annot_tool.start_dim(doc, view)
    assert "Paso 1 de 3" in dt.panel.step.text()
    click(0, 0)
    click(523, 0)
    assert "5,23 m" in dt.panel.result.text() and "Paso 3" in dt.panel.step.text()
    click(200, 50)
    assert len(dt.made) == 1 and dt.made[0].Label == "Cota 5,23 m" and dt.made[0].Desfase == 500
    dt.panel.only.setChecked(True)                    # solo medir: no deja cota
    click(0, 0)
    click(0, 300)
    assert len(dt.made) == 1 and "3,00 m" in dt.panel.result.text() and not dt.pts
    dt.finish()
    notes = annot_tool.collect(doc)
    assert sorted(n.kind for n in notes) == ["cota", "texto"]
    assert any("Texto en el plano" in str(u) for u in doc.undo) and any("Cota" == str(u) for u in doc.undo)
    # DXF de la planta (sin redes: solo anotaciones) con sus capas
    from redaire.gui import commands
    out = commands.plan_labels(doc, folder=str(tmp_path), open_it=False, texts=False, recalc=False)
    txt = open(out[0], encoding="cp1252").read()
    assert "RA_TEXTOS" in txt and "RA_COTAS" in txt and "Sala de ventiladores" in txt and "5,23" in txt
    # lámina: textos y cotas en papel
    sh = sheet.build(lambda hm: [], {"obra": "x"}, notes=notes)
    assert any(p.layer == "RA_COTAS" and p.kind == "text" and p.text == "5,23" for p in sh.prims)
    assert any(p.layer == "RA_TEXTOS" and p.text == "Ver detalle 3" for p in sh.prims)
    path = dxf_out.write(str(tmp_path / "solo.dxf"), [], notes=notes)
    assert "RA_COTAS" in open(path, encoding="cp1252").read()


def test_biblioteca_propia_guiada(monkeypatch, tmp_path):
    """Biblioteca propia: el editor dice qué falta, pega la tabla de Excel, comprueba y guarda; lo guardado sale en
    los desplegables; ventilador partiendo de uno de serie; exportar e importar."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.core import equipment, terminals, userlib
    from redaire.gui import library, objects
    monkeypatch.setenv(userlib.ENV, str(tmp_path / "bib"))
    userlib.reload()
    try:
        doc = App.newDocument("biblioteca")
        t = objects.make_terminal(Vector(0, 0, 0), 300, doc)          # ya dibujada antes de crear la rejilla
        # rejilla nueva: pasos guiados
        ed = library.GrilleEditor()
        assert "Paso 1 de 3" in ed.step.text() and not ed.bb.button(QtWidgets.QDialogButtonBox.Ok).isEnabled()
        ed.name.setText("Mi rejilla RX")
        assert "Paso 2 de 3" in ed.step.text()
        assert ed.paste("Medida\tAk (cm²)\tqmin\tqmax\tdP\n400x150\t300\t200\t600\t20\t\t35\t6\n"
                        "500x200\t520\t300\t1.000\t18") == 2                   # con cabecera y miles «1.000»
        assert ed.rows()[1]["qmax"] == 1000 and "Paso 3 de 3" in ed.step.text()
        assert ed.bb.button(QtWidgets.QDialogButtonBox.Ok).isEnabled() and "sin LwA" in ed.checks.text()
        ed.table.setItem(0, 1, QtWidgets.QTableWidgetItem("90000"))            # Ak que no cabe
        assert "no cabe" in ed.checks.text() and not ed.bb.button(QtWidgets.QDialogButtonBox.Ok).isEnabled()
        ed.table.setItem(0, 1, QtWidgets.QTableWidgetItem("300"))
        assert ed.save() == "Mi rejilla RX" and "Mi rejilla RX" in terminals.models()
        # sale en el desplegable de un terminal ya dibujado
        assert "Mi rejilla RX" not in t.getEnumerationsOfProperty("Modelo")
        assert library.refresh_documents([doc]) >= 1
        assert "Mi rejilla RX" in t.getEnumerationsOfProperty("Modelo")
        # otra nueva con el mismo nombre avisa de que sustituirá a la tuya
        dup = library.GrilleEditor()
        dup.name.setText("Mi rejilla RX")
        assert any("SUSTITUIRÁ" in w for w in dup.errors()[1])
        # partir de una de serie: se copia su tabla con otro nombre
        cp = library.GrilleEditor(None, terminals.catalogs()["KOOLAIR 20-DH"], copy_of="KOOLAIR 20-DH")
        assert cp.name.text() == "KOOLAIR 20-DH (propia)" and len(cp.rows()) >= 5
        # ventilador nuevo con dos curvas pegadas, en m³/s y mmca
        fe = library.FanEditor()
        assert "Paso 1 de 3" in fe.step.text()
        fe.family.setCurrentText("Sodeca CJBD")
        fe.model.setText("CJBD-3535 1,1kW")
        assert "Paso 2 de 3" in fe.step.text()
        fe.qu.setCurrentText("m³/s")
        fe.pu.setCurrentText("mmca")
        fe.select_curve(0)
        assert fe.paste("0\t50\n1,0\t40\n2,0\t0") == 3
        assert fe.curves["50 Hz"][1] == [3600.0, 40 * 9.80665]
        fe.pu.setCurrentText("Pa")                    # cambiar la unidad relee las cifras escritas
        assert fe.curves["50 Hz"][1] == [3600.0, 40.0]
        fe.pu.setCurrentText("mmca")
        fe.add_curve("Baja")
        fe.paste("0\t20\n0,5\t16\n1,0\t0")
        fe.kw.setValue(1.1)
        fe.temp.setCurrentText("400ºC/2h")
        assert "Paso 3 de 3" in fe.step.text() and fe.bb.button(QtWidgets.QDialogButtonBox.Ok).isEnabled()
        assert set(fe.preview.curves) == {"50 Hz", "Baja"}
        assert fe.save() == ("Sodeca CJBD", "CJBD-3535 1,1kW")
        fs = equipment.check_fan("Sodeca CJBD", "auto", "auto", 1800, 150, "400ºC/2h")
        assert fs.status == "CUMPLE" and fs.setting == "Baja"
        # partir de uno de serie: mismo nombre (su curva sustituirá a la de serie)
        name = "CHAT/4-630-N 3kW (400ºC/2h)"
        fc = library.FanEditor(None, "S&P CHAT", name, equipment.families()["S&P CHAT"]["models"][name], copy_of=True)
        assert fc.model.text() == name and "SUSTITUIRÁ" in fc.checks.text() and "25 Hz" in fc.curves
        # el cuadro principal: listas, exportar e importar
        dlg = library.LibraryDialog()
        assert dlg.glist.count() == 1 and dlg.flist.count() == 1 and "Tienes 1" in dlg.step.text()
        dlg.glist.setCurrentRow(0)
        out = dlg.export("rejillas", str(tmp_path / "rx.json"))
        userlib.delete("rejillas", "Mi rejilla RX")
        dlg.refresh()
        assert dlg.glist.count() == 0 and "Aún no tienes" in dlg.step.text()
        done, bad = dlg.import_files([out, str(tmp_path / "no_existe.json")])
        assert done == ["Mi rejilla RX"] and len(bad) == 1 and dlg.glist.count() == 1
    finally:
        userlib.reload()


def test_temporary_tool_marks_are_not_duct_axes():
    """La marca rosa de «Conducto EI» (y las de otras herramientas) no es eje: calcular con ella puesta no crea una
    red vacía «RedConductos» (lo encontró el recorrido de clics reales del garaje)."""
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects
    doc = _route_doc()
    for p in [(8000, 0, 2800), (4000, 3000, 2800)]:
        objects.make_terminal(Vector(*p), 400, doc)
    commands.auto_calculate(doc, show=False)
    before = [n.Name for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"]
    for name in objects.TEMP_MARKS:
        m = doc.addObject("Part::Feature", name)
        m.Shape = Part.LineSegment(Vector(0, 9000, 2800), Vector(3000, 9000, 2800)).toShape()
    commands.auto_calculate(doc, show=False)
    after = [n.Name for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"]
    assert after == before
    assert not [o for o in objects.auto_lines(doc) if o.Name.startswith(objects.TEMP_MARKS)]


def test_toda_la_documentacion_de_una_vez(demo, tmp_path, monkeypatch):
    """«Toda la documentación»: informe, BC3 y DXF en la carpeta sin un cuadro por documento; lo que falla (aquí el
    IFC, sin exportador en el FreeCAD simulado) se dice en el resumen y lo demás sale igual."""
    from redaire.gui import all_docs, guide_panel
    doc = demo[0] if isinstance(demo, tuple) else demo
    monkeypatch.setattr(guide_panel, "_MARKS", {})
    out = all_docs.export_all(doc, str(tmp_path))
    assert out["informe"][0].endswith("_informe.html") and os.path.exists(out["informe"][0])
    assert out["bc3"][0].endswith(".bc3") and os.path.exists(out["bc3"][0])
    assert out["dxf"][0] and all(os.path.exists(p) for p in out["dxf"][0])
    txt = all_docs.summary(out)
    assert "✓ Informe de cálculo" in txt and "✓ Mediciones BC3" in txt
    all_docs.mark_done(doc, out)
    assert {"informe", "bc3", "planos"} <= guide_panel._MARKS[doc.Name]


def test_climatizacion_fibra_por_defecto():
    """Juancar: en climatización (oficinas, gimnasios, colegios…) lo común es el conducto de fibra: las redes nuevas
    de los ambientes clima_* nacen CLIMAVER; en garaje, sin aislar."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import ambientes, objects
    for key, want in (("clima_oficinas", "climaver"), ("garaje", "sin_aislar")):
        doc = App.newDocument(key)
        ambientes.set_current(doc, key)
        o = doc.addObject("Part::Feature", "L")
        o.Shape = Part.LineSegment(Vector(0, 0, 2600), Vector(5000, 0, 2600)).toShape()
        net = objects.make_network([o], doc)
        assert net.TipoConducto == want
        assert net.Forma == "rectangular"           # Juancar: en garaje (y en fibra) los conductos son rectangulares


def test_ventiladores_en_paralelo(tmp_path):
    """Dos cajas iguales en paralelo (EnParalelo = 2, como las salas-plenum con «E-1 (x2)»): cada una se
    selecciona a Q/2 y el BC3 cuenta 2 ud."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.gui import commands, objects, panels
    doc = App.newDocument("paralelo")
    o = doc.addObject("Part::Feature", "L")
    o.Shape = Part.LineSegment(Vector(0, 0, 2500), Vector(20000, 0, 2500)).toShape()
    t = objects.make_terminal(Vector(20000, 0, 2500), 20000, doc)
    t.PerdidaPropia = 30.0
    src = objects.make_source(Vector(0, 0, 2500), doc)
    src.Catalogo = "S&P CHGT"
    src.TemperaturaHumos = "400ºC/2h"
    net = objects.make_network([o], doc)
    net.TipoRed = "extraccion"
    commands.auto_calculate(doc, show=False)
    uno = objects.RESULTS[net.Name][1].fan_selection
    src.EnParalelo = 2
    commands.auto_calculate(doc, show=False)
    fs = objects.RESULTS[net.Name][1].fan_selection
    assert fs is not None and fs.q == pytest.approx(uno.q / 2, rel=1e-6) and fs.qty == 2.0
    path = panels.export_bc3_dialog([net], path=str(tmp_path / "p.bc3"))
    text = open(path, encoding="cp1252").read()
    assert "Ventilador S&P CHGT" in text and "RA5.001\\1\\2\\" in text      # 2 ud del ventilador
