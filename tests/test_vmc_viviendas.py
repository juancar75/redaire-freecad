# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente «Ventilación de viviendas» (VMC individual, HS 3) de principio a fin, siguiendo Pasos: plantas → locales
de la vivienda por clics → datos → extractor → conducto → bocas en los húmedos → repartir → comprobar HS 3."""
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
from redaire.core import viviendas as V  # noqa: E402


def test_vmc_vivienda_de_principio_a_fin(monkeypatch, tmp_path):
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.core import guide, plantas
    from redaire.gui import (ambientes, bim, commands, floor_wizard, floors, guide_panel, objects, place_tool,
                             plan_extras, riser_tool, route_tool, start, toolbars, viviendas)
    params = {}

    class _P:
        def __getattr__(self, name):
            if name.startswith("Get"):
                return lambda k, d=None: params.get(k, d)
            if name.startswith("Set"):
                return lambda k, v: params.__setitem__(k, v)
            return lambda *a, **k: None
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    kinds = iter(["dormitorio_principal", "estar", "cocina", "bano"])
    monkeypatch.setattr(viviendas, "ask_kind", lambda parent=None, area=0.0: next(kinds))

    def todo():
        d = guide.done_steps(guide_panel.state(doc))
        return [s.key for s in guide.steps_for("ventilacion_viviendas") if not s.optional and not d.get(s.key)]

    assert ambientes.AMBIENTES["ventilacion_viviendas"][2]               # ya se puede elegir
    doc = start.start(None, "ventilacion_viviendas")
    App.ActiveDocument = doc
    assert params.get("Circuito") == "extraccion" and params.get("Seccion") == "circular"
    assert "Local de vivienda" in ambientes.applied_message(doc, "ventilacion_viviendas")
    bar = toolbars.toolbar_commands("aire", "ventilacion_viviendas")
    assert {"RedAire_DwRoom", "RedAire_DwSetup", "RedAire_DwDistribute", "RedAire_DwCheck",
            "RedAire_RoofRiser"} <= set(bar)
    assert commands.COMMANDS["RedAire_DwRoom"].IsActive() and commands.COMMANDS["RedAire_RoofRiser"].IsActive()
    assert todo()[0] == "viviendas"

    floor_wizard.apply_plan(doc, plantas.plan(1, 0, baja=False, libre=2600.0))
    f = floors.floors(doc)[0]
    z = float(f.Cota) + 2400.0

    # cuatro locales de la vivienda A (1 dormitorio) por clics: dormitorio, salón, cocina, baño
    view = _View()
    boxes = [((0, 0), (300, 0), (300, 300), (0, 300)), ((300, 0), (700, 0), (700, 300), (300, 300)),
             ((0, 300), (300, 300), (300, 500), (0, 500)), ((300, 300), (500, 300), (500, 500), (300, 500))]
    for b in boxes:
        cls = viviendas._tool_class()
        cls.dwelling, cls.dorm = "A", 1
        tool = cls(doc, f, view)
        for x, y in b:
            _click(view, x, y)
        assert "Vivienda A" in tool.panel.step.text()
        _enter(view)
    rs = viviendas.rooms(doc, "A")
    assert len(rs) == 4 and [viviendas.kind_of(o) for o in rs] == ["dormitorio_principal", "estar", "cocina", "bano"]
    # tabla 2.1 (1 dormitorio): secos 8 + 6 = 14; húmedos máx(12, 2·6) = 12 → 14 l/s, 7 + 7 de extracción
    assert [o.CaudalAdmision for o in rs[:2]] == [8, 6] and [o.CaudalExtraccion for o in rs[2:]] == [7, 7]
    assert rs[2].AreaExtraccion == 28 and rs[0].AreaPaso == 70 and "BE 30" in rs[2].Abertura
    # bocas 2 × BE 30 = 60 m³/h; aireadores EA M 30 + EA M 22 = 52 < 60: sube el del salón a EA M 30 (60)
    assert "EA M 30" in rs[0].Abertura and "EA M 30" in rs[1].Abertura
    assert todo()[0] == "viviendas_datos"
    viviendas.apply_data(doc, {"viviendas": {"A": dict(dorm=1, bocas="S&P ALIZE BAR", aireadores=viviendas.AIR_LABELS[1],
                                                       place="habitable")}, "locales": {}})
    assert "BARP 30" in rs[2].Abertura and "EA ISO 30" in rs[0].Abertura
    guide_panel.mark(doc, "viviendas_datos")
    assert todo()[0] == "equipo"

    # extractor, conducto por cocina y baño, una boca en cada uno
    objects.make_source(Vector(6000, 4000, z), doc)
    tool = route_tool.start(doc, view)
    _move(view, 600, 400)
    _click(view, 600, 400)
    _click(view, 100, 400)
    tool.finish()
    for x in (150, 400):
        tool = place_tool.start(doc, view)
        _move(view, x, 410)
        _click(view, x, 410)
        tool.finish()
    txt = ambientes.spacing_hint(doc, (1500, 4000, z))
    assert rs[2].Label in txt and "200 mm" in txt
    assert "seco" in ambientes.spacing_hint(doc, (1500, 1500, z))
    out = viviendas.distribute(doc)
    assert out[rs[2].Label][0] == 1 and out[rs[2].Label][1] == pytest.approx(30)   # BARP 30: 30 m³/h
    assert out[rs[3].Label][0] == 1

    # condiciones de obra sin indicar (aireador, ventanas, campana): PENDIENTE, nada se supone
    (v, d, st, rows, ducts, status, warns), = viviendas.check_all(doc)
    assert status == "PENDIENTE" and any("1,80 m" in w for w in warns) and any("3.1.1-3" in w for w in warns)
    # aireador a 1,50 m y salón con ventana pequeña: NO CUMPLE (3.1.1-1 e y 4.4)
    viviendas.apply_data(doc, {"viviendas": {"A": dict(dorm=1, bocas="S&P ALIZE BAR", aireadores=viviendas.AIR_LABELS[1],
                                                       place="habitable", campana=V.KITCHEN_DUCT[3])},
                               "locales": {}, "obra": {rs[0].Name: dict(h=1500, win=1.0),
                                                       rs[1].Name: dict(h=2100, win=0.2),
                                                       rs[2].Name: dict(win=0.5, comp=V.COMPART[2]),
                                                       rs[3].Name: dict(win=0)}})
    (v, d, st, rows, ducts, status, warns), = viviendas.check_all(doc)
    assert status == "NO CUMPLE"
    assert any("1500 mm" in w for w in warns) and any("4.4" in w for w in warns)
    assert any("compartimento del inodoro" in w for w in warns) and any("sin válvula" in w for w in warns)
    viviendas.apply_data(doc, {"viviendas": {"A": dict(dorm=1, bocas="S&P ALIZE BAR", aireadores=viviendas.AIR_LABELS[1],
                                                       place="habitable", campana=V.KITCHEN_DUCT[2])},
                               "locales": {}, "obra": {rs[0].Name: dict(h=2100, win=1.0),
                                                       rs[1].Name: dict(h=2100, win=1.5),
                                                       rs[2].Name: dict(win=0.5, comp=V.COMPART[1])}})
    (v, d, st, rows, ducts, status, warns), = viviendas.check_all(doc)
    assert v == "A" and d.q_cocina == 50 and ducts and all(r[4] for r in ducts)     # Ø ≥ 2,5·q cm²
    assert status == "CUMPLE", warns
    txt = viviendas.report_html(doc, viviendas.check_all(doc), str(tmp_path / "hs3.html"))
    assert open(tmp_path / "hs3.html", encoding="utf-8").read() == txt
    assert "tabla 2.1" in txt and "4.2.2" in txt and "50 l/s" in txt and "3.1.1-1 e)" in txt and "Condiciones de obra" in txt

    # higrorregulable Aldes (DIT 556R/18), zona D: 1 habitación y 1 baño → cocina C12 (10-20), baño B13 (11-36)
    viviendas.apply_data(doc, {"viviendas": {"A": dict(dorm=1, bocas="S&P ALIZE BAR", aireadores=viviendas.AIR_LABELS[1],
                                                       place="habitable", sistema="Aldes higrorregulable (DIT 556R/18)",
                                                       zona="sin elegir")}, "locales": {}})
    (_v, _d, _st, _rows, _ducts, status, warns), = viviendas.check_all(doc)
    assert status == "PENDIENTE" and any("zona climática" in w for w in warns)
    viviendas.set_settings(doc, "A", zona="D")
    viviendas.recompute_dwelling(doc, "A")
    assert "C12" in rs[2].Abertura and "B13" in rs[3].Abertura and "2 × entrada EH" in rs[1].Abertura
    out = viviendas.distribute(doc)
    assert out[rs[2].Label][2] == 20 and out[rs[3].Label][2] == 36        # caudal máximo de cada boca
    (_v, _d, _st, _rows, _ducts, status, warns), = viviendas.check_all(doc)
    assert status == "CUMPLE", warns
    txt = viviendas.report_html(doc, viviendas.check_all(doc))
    assert "DIT 556R/18" in txt and "80-160 Pa" in txt

    # vertical a cubierta desde un húmedo, plano DXF e IFC
    assert any("vivienda A" in t for t, _r, _f in riser_tool.origins(doc))
    ex = plan_extras.collect(doc)
    assert any(e.kind == "local_vivienda" and "Vivienda A" in (e.data or "") for e in ex)
    from redaire.gui import export_dialog
    assert ("Locales de vivienda → IfcSpace", 4) in export_dialog.ifc_counts(doc)
    assert hasattr(bim, "_space_shape")


def test_cocina_comedor_y_sin_humedos_avisa():
    from redaire.core import viviendas as V
    d = V.dwelling("B", [V.Local("Coc-com", "cocina_comedor"), V.Local("D", "dormitorio_principal")])
    lr = d.locales[0]
    assert lr.q_adm and lr.q_ext and lr.paso_cm2 == 0          # zona seca y húmeda en el mismo local
    d = V.dwelling("C", [V.Local("D", "dormitorio_principal")])
    assert d.warnings
