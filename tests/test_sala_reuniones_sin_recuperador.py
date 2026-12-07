# SPDX-License-Identifier: GPL-3.0-or-later
"""Sala de reuniones de zonas comunes SIN recuperador, como la haría el técnico siguiendo Pasos: local por clics →
datos (personas y «Recuperador» sin marcar) → extractor → impulsor (el paso del recuperador lo pregunta) →
conducto desde la boca de cada uno (el trazado toma el circuito de la boca, no el último usado) → rejillas de
impulsión (KOOLAIR 20-DH de partida) y de extracción dentro → comprobación: impulsión y extracción con el mismo caudal."""
import os
import sys

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from test_zonas_de_principio_a_fin import _GuiDoc, _View, _click, _dialogs, _enter, _move  # noqa: E402


def test_sala_de_reuniones_con_impulsor_y_extractor(monkeypatch, tmp_path):
    import FreeCAD as App
    import FreeCADGui as Gui
    from redaire.core import guide, locales as L, plantas
    from redaire.gui import (commands, floor_wizard, floors, guide_panel, objects, place_tool, route_tool, start,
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
    said = []
    _dialogs(monkeypatch, tmp_path, said)
    view = _View()
    monkeypatch.setattr(Gui, "ActiveDocument", _GuiDoc(view), raising=False)
    monkeypatch.setattr(zonas, "setup_dialog", lambda doc, focus=None: None)
    monkeypatch.setattr(guide_panel, "_MARKS", {})          # las marcas de Pasos no pasan a otras pruebas

    def todo():
        d = guide.done_steps(guide_panel.state(doc))
        return [s.key for s in guide.steps_for("zonas_comunes") if not s.optional and not d.get(s.key)]

    doc = start.start(None, "zonas_comunes")
    App.ActiveDocument = doc
    floor_wizard.apply_plan(doc, plantas.plan(0, 1, baja=True, libre=2700.0))
    floors.activate(floors.floors(doc)[0])

    # 1. La sala por clics y sus datos: 12 personas, sin recuperador (lo que trae un local nuevo)
    tool = zonas.start(doc, view)
    for x, y in [(0, 0), (8000, 0), (8000, 6000), (0, 6000)]:
        _click(view, x / 10, y / 10)
    _enter(view)
    sala = tool.result
    zonas.apply_rows(doc, {sala.Name: {"Tipo": L.TYPES["reuniones"][0], "Personas": 12, "Altura": 2.7}})
    assert sala.Label == "Sala de reuniones Planta baja" and not sala.ConRecuperador
    assert zonas.fan_pair(sala) and not zonas.uses_recovery(sala)
    q = 12 * 12.5 * 3.6
    row = zonas.summary_row(zonas.room_data(sala))
    assert f"{q:.0f} m³/h impulsión y extracción" in row[1] and row[2] == "impulsor y extractor"
    assert "impulsor y extractor" in zonas.next_hint(doc)
    assert todo()[0] == "equipo", todo()

    # sin personas, la ocupación del DB-SI se avisa como ESTIMADA
    rd = zonas.room_data(sala)
    rd.people = 0
    assert "ESTIMADA" in zonas.summary_row(rd)[1]

    # 2. Extractor: el cuadro pregunta el local y qué se coloca (le falta el extractor)
    commands.COMMANDS["RedAire_Source"].Activated()
    _click(view, 900, 100)
    ex, = zonas.fans_of(doc, sala, "extractor")
    assert ex.Label == "EX-" + sala.Label and todo()[0] == "recuperador", todo()

    # 3. El paso del recuperador, en una sala sin recuperador, coloca el impulsor
    commands.COMMANDS["RedAire_Recovery"].Activated()
    _click(view, 900, 500)
    im, = zonas.fans_of(doc, sala, "impulsor")
    assert im.Label == "IM-" + sala.Label
    assert not [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Recovery"]
    assert guide.done_steps(guide_panel.state(doc))["recuperador"], todo()

    # 4. Conductos: aunque el último circuito usado sea otro, el trazado toma el de la boca donde se pincha
    def route(pts):
        t = route_tool.start(doc, view)
        _move(view, pts[0][0] / 10, pts[0][1] / 10)
        for x, y in pts:
            _click(view, x / 10, y / 10)
        sys_ = t.system
        t.finish()
        return sys_
    params["Circuito"] = "extraccion"
    assert route([(9000, 5000), (4000, 5000)]) == "impulsion"
    assert route([(9000, 1000), (4000, 1000)]) == "extraccion"
    assert guide.done_steps(guide_panel.state(doc))["conducto"]

    # 5. Rejilla de impulsión y rejilla de extracción dentro de la sala
    def place(system, x, y):
        t = place_tool.start(doc, view)
        t.panel.circuit.setCurrentIndex(t.panel.circuit.findData(system))
        _move(view, x / 10, y / 10)
        _click(view, x / 10, y / 10)
        t.finish()
    place("impulsion", 4000, 5000)
    place("extraccion", 4000, 1000)
    d = guide.done_steps(guide_panel.state(doc))
    assert d["terminales"] and d["admision"], todo()
    kinds = {o.Modelo: o.Tipo for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"}
    assert kinds == {"KOOLAIR 22-5": "rejilla", "KOOLAIR 20-DH": "rejilla"}, kinds   # rejillas de partida     # la sala no lleva rejillas de aporte en el muro

    # 6. Comprobación: reparte el mismo caudal en la impulsión y en la extracción
    checks = zonas.run_check(doc)
    by = {i[0]: (i[1], i[2]) for i in checks[0].items}
    assert by["Extracción"][0] == "CUMPLE", by
    assert by["Impulsión (impulsor)"][0] == "CUMPLE", by
    assert by["Recuperador de calor"][0] == "NOTA" and "no obliga" in by["Recuperador de calor"][1]
    assert "Admisión de aire" not in by
    nets = {n.TipoRed: n for n in commands._networks(doc)}
    assert set(nets) == {"impulsion", "extraccion"}, list(nets)
    assert not any(n.Estado.startswith(("ERROR", "PENDIENTE")) for n in nets.values()), [n.Estado for n in nets.values()]


def test_sala_sin_recuperador_por_encima_de_028_no_cumple():
    """Con más de 0,28 m³/s expulsados el RITE obliga a recuperar: sin recuperador, NO CUMPLE y lo dice."""
    from redaire.core import locales as L
    r = L.Room("Sala", "reuniones", area=48.0, height=2.7, people=25, recovery=False)
    nd = L.requirement(r)
    assert nd.q_m3h == pytest.approx(1125.0) and not nd.recovery
    c = L.check("Sala", r, 1125.0, 0.0, n_ext=2, q_sup=1125.0, n_sup=2)
    st = {i[0]: i[1] for i in c.items}
    assert st["Recuperador de calor"] == "NO CUMPLE" and c.status == "NO CUMPLE"
    r.recovery = True
    st = {i[0]: i[1] for i in L.check("Sala", r, 1125.0, 0.0, n_ext=2, q_sup=1125.0, n_sup=2).items}
    assert st["Recuperador de calor"] == "NOTA" and st["Impulsión (recuperador)"] == "CUMPLE"
