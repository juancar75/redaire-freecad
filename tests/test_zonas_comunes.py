# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente «Ventilación de zonas comunes» de principio a fin, como un técnico siguiendo Pasos: plantas → local
por clics (con los m² en vivo) → datos → extractor TD → conducto → rejilla → admisión natural → repartir →
informe y comprobación CTE; y el CT como local de riesgo especial que pide compuerta EI."""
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

from test_garaje_de_principio_a_fin import _View, _click, _enter, _move  # noqa: E402


def test_zonas_comunes_de_principio_a_fin(monkeypatch, tmp_path):
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.core import guide, plantas
    from redaire.gui import (ambientes, commands, fire_tool, floor_wizard, floors, guide_panel, objects,
                             place_tool, route_tool, start, toolbars, zonas)
    params = {}

    class _P:
        def __getattr__(self, name):
            if name.startswith("Get"):
                return lambda k, d=None: params.get(k, d)
            if name.startswith("Set"):
                return lambda k, v: params.__setitem__(k, v)
            return lambda *a, **k: None
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    opened = []
    monkeypatch.setattr(zonas, "setup_dialog", lambda doc, focus=None: opened.append(focus))

    def todo():
        d = guide.done_steps(guide_panel.state(doc))
        return [s.key for s in guide.steps_for("zonas_comunes") if not s.optional and not d.get(s.key)]

    doc = start.start(None, "zonas_comunes")
    App.ActiveDocument = doc
    assert ambientes.current(doc) == "zonas_comunes" and params.get("Circuito") == "extraccion"
    assert params.get("Seccion") == "circular"                       # bocas circulares de TD, CAB y CVAB
    vis = toolbars.visible_commands("aire", "zonas_comunes")
    assert {"RedAire_Room", "RedAire_RoomSetup", "RedAire_RoomVent", "RedAire_RoomCheck"} <= set(vis)
    assert "RedAire_Fancoil" not in vis and commands.COMMANDS["RedAire_Room"].IsActive()
    assert "R, 9" in "Siguiente: dibuja cada local (R, 9)" and "Local (R, 9)" in ambientes.applied_message(doc, "zonas_comunes")
    assert todo()[0] == "locales"

    floor_wizard.apply_plan(doc, plantas.plan(1, 0, baja=False, libre=2900.0))
    f = floors.floors(doc)[0]
    z_duct = float(f.Cota) + 2400.0

    # local por clics: 4 x 3 m; el recuadro da los m² y el caudal orientativo mientras se dibuja
    view = _View()
    tool = zonas._tool_class()(doc, f, view)
    for x, y in ((0, 0), (400, 0), (400, 300), (0, 300)):
        _click(view, x, y)
    assert "12.0 m²" in tool.panel.step.text() and "basuras 432 m³/h" in tool.panel.step.text()
    _enter(view)
    room = zonas.rooms(doc)[0]
    assert room.Area == pytest.approx(12.0) and opened == [room]       # al cerrar, su cuadro de datos
    assert room.Altura == pytest.approx(2.9)
    assert todo()[0] == "locales_datos"
    zonas.apply_rows(doc, {room.Name: {"Tipo": "basuras"}})
    assert room.CaudalExigido == pytest.approx(432) and room.RiesgoEspecial.startswith("bajo")
    assert todo()[0] == "equipo"

    # extractor TD EVO, conducto que entra en el local y una rejilla dentro
    ex = objects.make_source(Vector(6000, 1500, z_duct), doc)
    if "S&P TD EVO ECOWATT" in (ex.getEnumerationsOfProperty("Catalogo") or []):
        ex.Catalogo = "S&P TD EVO ECOWATT"
    tool = route_tool.start(doc, view)
    _move(view, 600, 150)
    _click(view, 600, 150)
    _click(view, 100, 150)
    tool.finish()
    tool = place_tool.start(doc, view)
    _move(view, 200, 160)
    _click(view, 200, 160)
    tool.finish()
    assert todo()[0] == "admision"
    objects.make_natural_opening(Vector(200, 2950, z_duct), doc)
    assert todo()[0] == "revisar"                                   # el informe reparte y calcula: un paso menos

    out = zonas.distribute(doc)
    (ne, each, nn, q), = out.values()
    assert ne == 1 and each == pytest.approx(440) and nn == 1 and q == pytest.approx(432)
    assert todo()[0] == "revisar"

    chk, = zonas.check_all(doc)
    st = {i[0]: i[1] for i in chk.items}
    assert st["Extracción"] == "CUMPLE", chk.items
    assert st["Conducto de extracción exclusivo"] == "CUMPLE"
    assert st["Paso de conductos por paredes EI"] == "NO CUMPLE"    # riesgo bajo: EI 90 y sin compuerta
    # «Compuertas cortafuegos» ve el local como sector y la pone; entonces cumple
    cs, _notes = fire_tool.find(doc)
    assert any("local" in c.element and c.rating == "EI 90" for c in cs)
    fire_tool.apply(doc, cs)
    commands.auto_calculate(doc, show=False)
    chk, = zonas.check_all(doc)
    st = {i[0]: i[1] for i in chk.items}
    assert st["Paso de conductos por paredes EI"] == "CUMPLE", chk.items
    path = zonas.report_html(doc, [chk], str(tmp_path / "zc.html"))
    txt = open(path, encoding="utf-8").read()
    assert "Resumen (para la memoria)" in txt and "tabla 2.2" in txt and "EI 90" in txt

    # superficie útil escrita a mano: manda sobre la del contorno y el informe lo dice
    zonas.apply_rows(doc, {room.Name: {"SuperficieUtil": 10.0}})
    assert room.CaudalExigido == pytest.approx(360)
    chk, = zonas.check_all(doc)
    assert any(i[0] == "Superficie" and "difieren" in i[2] for i in chk.items)

    # con extractor, la V60 es solo la admisión de abajo (4·q) y el local sigue siendo mecánico
    r_, made, _e = zonas.make_v60_pair(doc, 0, 1500, [])
    assert r_ is room and len(made) == 1 and made[0].Posicion == "inferior" and not room.VentilacionNatural
    assert "solo la admisión abajo" in zonas.v60_message(room, made, None)


def test_todos_naturales_saltan_la_red():
    from redaire.core import guide
    st = {"locales": 2, "locales_datos": True, "admision": 2, "todos_naturales": True}
    d = guide.done_steps(st)
    todo = [s.key for s in guide.steps_for("zonas_comunes") if not s.optional and not d.get(s.key)]
    assert todo[0] == "revisar", todo


def test_contorno_mal_dibujado_avisa():
    from redaire.core import locales as L
    assert any("cruza" in w for w in L.contour_warnings([(0, 0), (4000, 3000), (4000, 0), (0, 3000)]))
    assert not L.contour_warnings([(0, 0), (4000, 0), (4000, 3000), (0, 3000)])
    assert any("estrecho" in w for w in L.contour_warnings([(0, 0), (20000, 0), (20000, 150), (0, 150)]))
    assert any("1 m²" in w or "escala" in w for w in L.contour_warnings([(0, 0), (40, 0), (40, 30)]))


def test_conducto_circular_y_extractor_td(monkeypatch):
    """En zonas comunes el conducto sale circular (bocas de TD, CAB y CVAB) y el TD EVO se elige solo."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import commands, objects, route_tool, start
    params = {}

    class _P:
        def __getattr__(self, name):
            if name.startswith("Get"):
                return lambda k, d=None: params.get(k, d)
            if name.startswith("Set"):
                return lambda k, v: params.__setitem__(k, v)
            return lambda *a, **k: None
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    doc = start.start(None, "zonas_comunes")
    App.ActiveDocument = doc
    ex = objects.make_source(Vector(6000, 1500, 2400), doc)
    ex.Catalogo = "S&P TD EVO ECOWATT"
    view = _View()
    tool = route_tool.start(doc, view)
    _move(view, 600, 150)
    _click(view, 600, 150)
    _click(view, 100, 150)
    tool.finish()
    from redaire.gui import place_tool
    tool = place_tool.start(doc, view)
    _move(view, 200, 160)
    _click(view, 200, 160)
    tool.finish()
    commands.auto_calculate(doc, show=False)
    net = commands._networks(doc)[0]
    _n, res = objects.RESULTS[net.Name]
    shapes = {s.section.shape for s in res.segments.values() if s.section is not None}
    assert shapes == {"circular"}, shapes
    assert res.fan_selection is not None and res.fan_selection.family == "S&P TD EVO ECOWATT"


def test_v60_inferior_y_superior_en_el_ct():
    """CT de 630 kVA en aceite con ventilación natural: V60 abajo y arriba con su medida por la fórmula de las
    envolventes; cumple si el área libre (60 % de la nominal) llega; partida BC3 propia."""
    import FreeCAD as App
    from redaire.core import bc3, locales as L
    from redaire.gui import floors, zonas
    assert L.v60_select(480) == (1, 400, 200, 480.0)          # la de menor área nominal que llega
    assert L.v60_select(3000)[0] == 2                            # más de 600x600 (2160 cm²): dos rejillas
    doc = App.newDocument("ct_v60")
    f = floors.make_floor(doc, "Baja", 0.0)
    r = zonas.make_room([(0, 0), (4000, 0), (4000, 3000), (0, 3000)], f, doc, "ct")
    zonas.apply_rows(doc, {r.Name: {"PotenciaTrafoKVA": 160.0, "Altura": 3.0}})
    # clic junto al muro: va al lado del contorno, centrada en el muro de 250 mm que dibuja el DXF (cara exterior)
    dxf = [((4250, -500), (4250, 3500)), ((3000, 1000), (3000, 1200))]   # la 2.ª es otra cosa, dentro del local
    room, made, e = zonas.make_v60_pair(doc, 3800, 1500, dxf)
    assert e == pytest.approx(250)
    assert all(abs(o.Placement.Base.x - 4125) < 1e-6 and abs(float(o.Giro) - 90) < 1e-6 for o in made)
    assert "Centradas en el muro de 250 mm" in zonas.v60_message(room, made, e)
    assert "No encuentro la cara exterior" in zonas.v60_message(room, made, None)
    assert room is r and r.VentilacionNatural and len(made) == 2
    need = L.natural_openings_need(zonas.room_data(r))[0]
    assert {o.Posicion for o in made} == {"inferior", "superior"}
    for o in made:
        assert o.Medida and o.Proxy.area(o) * 1e4 >= need / 1 - 1e-6 or L.v60_select(need)[0] > 1
    chk, = zonas.check_all(doc)
    st = {i[0]: i[1] for i in chk.items}
    if L.v60_select(need)[0] == 1:
        assert st["Ventilación natural inferior"] == "CUMPLE" and st["Ventilación natural superior"] == "CUMPLE"
    assert st.get("Rejillas intumescentes") == "CUMPLE", chk.items              # CT en aceite < 630 kVA: bajo, EI 90
    it = bc3.natural_grille_item(0, 0, L.V60, 0, made[0].Medida)
    assert "EI 120" in it.text and "V60" in it.summary
    assert "V60" in L.natural_grilles_text(zonas.room_data(r))


def test_gimnasio_con_recuperador_en_zonas_comunes(monkeypatch):
    import FreeCAD as App
    monkeypatch.setattr(App, "ParamGet", lambda path: type("P", (), {"__getattr__": lambda s, n: (
        lambda *a, **k: (a[1] if len(a) > 1 else None))})(), raising=False)

    from redaire.core import guide
    from redaire.gui import guide_panel, objects, start, toolbars, zonas
    doc = start.start(None, "zonas_comunes")
    App.ActiveDocument = doc
    assert "RedAire_Recovery" in toolbars.visible_commands("aire", "zonas_comunes")
    gym = zonas.make_room([(0, 0), (10000, 0), (10000, 10100), (0, 10100)],
                          doc=doc, kind="gimnasio")
    assert hasattr(gym, "Personas") and gym.Tipo == "Gimnasio"
    gym.Altura = 3.0
    zonas.apply_rows(doc, {gym.Name: {"Personas": 30, "ConRecuperador": True}})
    assert gym.CaudalExigido == round(30 * 8 * 3.6)
    row = zonas.summary_row(zonas.room_data(gym))
    assert "impulsión y extracción (30 pers.)" in row[1] and row[2] == "recuperador"
    assert "recuperador" in zonas.next_hint(doc)
    d = guide.done_steps(guide_panel.state(doc))
    assert d["recuperador"] is False                  # hay un gimnasio y todavía no hay recuperador
    # el botón pregunta el local y lo pone donde dice el técnico (no en el origen sin avisar)
    (r, _f), = zonas.recovery_rooms(doc)
    assert r is gym and "864 m³/h" in zonas.recovery_hint(doc, gym) and "no es obligatoria" in \
        zonas.recovery_hint(doc, gym)
    from redaire.gui import commands
    said = []
    monkeypatch.setattr(commands, "_warn", lambda m, c="": said.append(m))
    commands.CmdRecovery().create(doc, App.Vector(5000, 5000, 2500), gym)
    rec = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Recovery"][0]
    assert rec.Local == gym.Label and rec.Placement.Base.x == 5000
    assert said and "para " + gym.Label in said[0] and "Siguiente" in said[0]
    assert guide.done_steps(guide_panel.state(doc))["recuperador"] is True


def test_rejillas_de_fachada_210ta_y_25h_en_un_local():
    """Basuras natural: 25-H (exterior, opción malla -MI) abajo y arriba con la medida de los cm² exigidos (Ak de
    su tabla); en un local de riesgo especial el informe recuerda que no son intumescentes. 210-TA igual."""
    import FreeCAD as App
    from redaire.core import locales as L
    from redaire.gui import floors, zonas
    doc = App.newDocument("fachada")
    f = floors.make_floor(doc, "Baja", 0.0)
    r = zonas.make_room([(0, 0), (3000, 0), (3000, 2000), (0, 2000)], f, doc, "basuras")
    zonas.apply_rows(doc, {r.Name: {"Altura": 2.8}})
    room, made, _e = zonas.make_v60_pair(doc, 2950, 1000, [], model=L.H25)
    assert room is r and [o.Label for o in made] == ["25H-I", "25H-S"] and r.VentilacionNatural
    need = L.natural_openings_need(zonas.room_data(r))[0]
    for o in made:
        assert o.ModeloRejilla == L.H25 and o.Proxy.area(o) * 1e4 >= need - 1e-6
    n, size, ak = L.grille_select(L.H25, need)
    assert made[0].Medida == size and n == 1
    chk, = zonas.check_all(doc)
    st = {i[0]: i[1] for i in chk.items}
    assert st["Ventilación natural inferior"] == "CUMPLE" and st["Ventilación natural superior"] == "CUMPLE"
    assert st["Rejillas de fachada"] == "NOTA"                      # 6 m² de basuras: riesgo bajo, pared EI 90
    # 210-TA: área frontal del catálogo
    assert L.grille_select(L.TA210, 3000)[1] == "1250x400"


def test_25h_con_malla_antiinsectos():
    from redaire.core import locales as L
    from redaire.core import terminals as tcat
    a = dict(L.h25_sizes(L.H25))["400x300"]
    b = dict(L.h25_sizes(L.H25MI))["400x300"]
    assert b == pytest.approx(a / 1.17 ** 0.5, rel=0.01)                        # área efectiva −7,5 %
    s, m = tcat.select(L.H25, 400, "400x300"), tcat.select(L.H25MI, 400, "400x300")
    assert m.dp == pytest.approx(s.dp * 1.17, rel=0.02) and "Greenheck" in tcat.catalogs()[L.H25MI]["source"]


def test_vertical_hasta_cubierta_guiada(monkeypatch, tmp_path):
    import FreeCAD as App
    import Part
    from redaire.core import guide, plantas
    from redaire.gui import floor_wizard, floors, guide_panel, objects, riser_tool, start, zonas
    monkeypatch.setattr(App, "ParamGet", lambda path: type("P", (), {"__getattr__": lambda s, n: (
        lambda *a, **k: (a[1] if len(a) > 1 else None))})(), raising=False)
    doc = start.start(None, "zonas_comunes")
    App.ActiveDocument = doc
    floor_wizard.apply_plan(doc, plantas.plan(1, 2, baja=True, libre=2500.0))
    fls = floors.floors(doc)
    sot = fls[0]
    assert len(fls) == 4
    h = float(sot.AlturaInstalacion)
    z = float(sot.Cota) + h
    ln = doc.addObject("Part::Feature", "Linea")
    ln.Shape = Part.LineSegment(App.Vector(0, 0, z), App.Vector(3000, 0, z)).toShape()
    objects.tag_line(ln, "extraccion")
    hint = riser_tool.roof_hint(doc, sot, h)
    assert "Cruza 4 forjado(s)" in hint and "Cubierta" in hint
    # una toma dibujada en cubierta a 2 m de la boca: avisa (HS 3, 3.2.1.4)
    top = fls[-1]
    zr = float(top.Cota) + floors.altura_libre(top) + plantas.FORJADO
    toma = objects.make_natural_opening(App.Vector(3000, 2000, zr + 500), doc)
    toma.Label = "TA-cubierta"
    o, p, txt = riser_tool.make_roof(doc, sot, h, (2900, 100))
    v = o.Shape.Vertexes
    assert (v[0].Point.x, v[0].Point.y) == pytest.approx((3000, 0))          # enganchada al final del conducto
    assert v[0].Point.z == pytest.approx(z) and v[-1].Point.z == pytest.approx(zr + 1000)
    assert o.Forjados.split(", ")[-1] == "Cubierta" and "TA-cubierta" in txt and "3.2.1.4" in txt
    assert guide.done_steps(guide_panel.state(doc))["vertical"]
    path = zonas.report_html(doc, [], str(tmp_path / "v.html"))
    assert "Verticales hasta cubierta" in open(path, encoding="utf-8").read()
    # cubierta transitable: boca a 2 m
    _o2, p2, _t2 = riser_tool.make_roof(doc, sot, h, (9000, 9000), walkable=True)
    assert p2.z_top - p2.z_roof == pytest.approx(2000)


def test_vertical_pregunta_origen_y_destino_con_plano_de_cubierta(monkeypatch):
    """La vertical sale de un local o planta que elige el técnico y llega a la cubierta de su plano (o a otra
    planta); sin plano de cubierta la cota es estimada y se avisa."""
    import FreeCAD as App
    import Part
    from redaire.core import plantas
    from redaire.gui import floor_wizard, floors, objects, plan_extras, riser_tool, start, zonas
    monkeypatch.setattr(App, "ParamGet", lambda path: type("P", (), {"__getattr__": lambda s, n: (
        lambda *a, **k: (a[1] if len(a) > 1 else None))})(), raising=False)
    doc = start.start(None, "zonas_comunes")
    App.ActiveDocument = doc
    floor_wizard.apply_plan(doc, plantas.plan(1, 2, baja=True, libre=2500.0))
    sot = floors.floors(doc)[0]
    room = zonas.make_room([(0, -1000), (4000, -1000), (4000, 1000), (0, 1000)], sot, doc, "basuras")
    org = riser_tool.origins(doc)
    assert org[0][1] is room and org[0][2] is sot and any(r is None for _t, r, _f in org)
    d = riser_tool.destinations(doc, sot)
    assert d[0][1] == "estimated" and [k for _t, k, _f in d].count("floor") == 3
    assert "ESTIMADA" in riser_tool.roof_hint(doc, sot, 2000.0)
    # el técnico añade la cubierta con su plano: la cota es la suya y ya no se ofrece la estimada
    roof = floors.make_floor(doc, "Cubierta", 12000.0)
    floors.mark_roof(roof)
    assert floors.is_roof(roof) and riser_tool.roof_floor(doc) is roof
    d = riser_tool.destinations(doc, sot)
    assert d[0][1] == "roof" and "estimated" not in [k for _t, k, _f in d]
    assert "ESTIMADA" not in riser_tool.roof_hint(doc, sot, 2000.0)
    h = float(sot.AlturaInstalacion)
    z = float(sot.Cota) + h
    ln = doc.addObject("Part::Feature", "Linea")
    ln.Shape = Part.LineSegment(App.Vector(0, 0, z), App.Vector(3000, 0, z)).toShape()
    objects.tag_line(ln, "extraccion")
    # boca a 6 m de la vertical en el plano de cubierta: sale, corre sobre la cubierta y sube a la boca
    o, p, txt = riser_tool.make_roof(doc, sot, h, (2900, 0), xy_top=(3000, 6000), dest="roof", origin=room.Label)
    v = [x.Point for x in o.Shape.Vertexes]
    assert p.z_roof == pytest.approx(12000.0) and not o.CubiertaEstimada and o.Origen == room.Label
    assert len(v) == 4 and v[1].z == pytest.approx(12500.0) and (v[-1].x, v[-1].y, v[-1].z) == pytest.approx(
        (3000, 6000, 13000))
    assert "corre 6.0 m" in txt and "Cubierta" not in o.Forjados.split(", ")[:-1]
    ex = [e for e in plan_extras.collect(doc) if e.kind == "boca"]
    assert ex and ex[0].z == pytest.approx(12000.0) and ex[0].at == pytest.approx((3000, 6000))


def test_zonas_comunes_solo_ensena_lo_que_sigue_pasos():
    """En zonas comunes las barras llevan lo que pide Pasos; lo poco usado sigue en el menú RedAire."""
    from redaire.core import guide
    from redaire.gui import toolbars
    bar = toolbars.toolbar_commands("aire", "zonas_comunes")
    assert len(bar) <= 36                          # 0.192.0: + plano conjunto
    assert all(s.command in bar for s in guide.STEPS_ZONAS)
    menu = toolbars.visible_commands("aire", "zonas_comunes")
    assert {"RedAire_Riser", "RedAire_Balance", "RedAire_Workshop"} <= set(menu) - set(bar)
    assert not {"RedAire_GarageCFD", "RedAire_Fancoil", "RedAire_Diffuser"} & set(menu)


def test_rejilla_de_muro_en_el_local_de_su_planta(monkeypatch):
    """Trasteros de dos sótanos, uno encima del otro: la rejilla de muro va al local de la planta activa."""
    import FreeCAD as App
    monkeypatch.setattr(App, "ParamGet", lambda path: type("P", (), {"__getattr__": lambda s, n: (
        lambda *a, **k: (a[1] if len(a) > 1 else None))})(), raising=False)
    from redaire.core import plantas
    from redaire.gui import ambientes, floor_wizard, floors, zonas
    doc = App.newDocument("trasteros_apilados")
    ambientes.apply(doc, "zonas_comunes")
    floor_wizard.apply_plan(doc, plantas.plan(2, 0, baja=True, libre=2700.0))
    s2, s1 = floors.floors(doc)[:2]
    sq = [(0, 0), (4000, 0), (4000, 3000), (0, 3000)]
    r2 = zonas.make_room(sq, s2, doc, "trasteros")
    r1 = zonas.make_room(sq, s1, doc, "trasteros")
    z1 = float(s1.Cota) + float(s1.AlturaInstalacion)
    assert zonas.room_at(doc, 0, 1500, z=z1) is r1
    assert zonas.room_at(doc, 0, 1500, z=float(s2.Cota) + 1000.0) is r2
    room, made, _e = zonas.make_v60_pair(doc, 0, 1500, [], z=z1)
    assert room is r1 and all(float(s1.Cota) < o.Placement.Base.z < float(s1.Cota) + 2700.0 for o in made)
    # al colocar rejillas, el recuadro dice en qué local está el ratón y su caudal exigido
    from redaire.gui import ambientes as am
    txt = am.spacing_hint(doc, (2000, 1500, z1))
    assert r1.Label in txt and "exige" in txt and "reparte" in txt
    assert "Fuera de los locales" in am.spacing_hint(doc, (9000, 9000, z1))


def test_climatizacion_y_ventilacion_solo_ensenan_lo_que_aplica():
    """Climatización y ventilación de viviendas: en las barras, lo de Pasos y sus equipos; lo poco usado en el menú;
    lo que no aplica (fancoil, difusores, flexible y pérdidas térmicas en ventilación), en ninguna parte."""
    from redaire.core import guide
    from redaire.gui import toolbars
    for amb in ("clima_oficinas", "clima_residencias", "clima_viviendas", "ventilacion_viviendas"):
        bar = toolbars.toolbar_commands("aire", amb)
        menu = toolbars.visible_commands("aire", amb)
        assert len(bar) <= 39, (amb, len(bar))     # 0.180.0: + local climatizado, flexible y caudal por local; 0.192.0: + plano conjunto
        assert all(s.command in bar for s in guide.steps_for(amb)), amb
        assert {"RedAire_Recovery", "RedAire_Source", "RedAire_Place"} <= set(bar)
        assert {"RedAire_Workshop", "RedAire_LockSize", "RedAire_Query"} <= set(menu) - set(bar)
        assert not {"RedAire_GarageCFD", "RedAire_Room"} & set(menu)
    clima = toolbars.toolbar_commands("aire", "clima_oficinas")
    assert {"RedAire_Fancoil", "RedAire_Thermal", "RedAire_Simulate"} <= set(clima)
    vent = toolbars.visible_commands("aire", "ventilacion_viviendas")
    assert not {"RedAire_Fancoil", "RedAire_Diffuser", "RedAire_Flex", "RedAire_Thermal"} & set(vent)
    assert "termico" not in [s.key for s in guide.steps_for("ventilacion_viviendas")]
    assert len(toolbars.toolbar_commands("aire", "")) > 50          # red de aire general: todo, como siempre
    names = [n for n, _ in toolbars.GROUPS]
    assert len(names) == len(set(names))
