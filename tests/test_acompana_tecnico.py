# SPDX-License-Identifier: GPL-3.0-or-later
"""Repaso «Acompaña siempre al técnico» (0.166.0): toda herramienta pregunta lo que necesita, tiene su paso en
Pasos y no supone nada en silencio."""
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

# botones que no son de un paso: ayuda, perfil, ambiente, bibliotecas, consultas y retoques de una red ya dibujada
_GENERAL = {"RedAire_WhatsThis", "RedAire_Start", "RedAire_Profile", "RedAire_CheatSheet", "RedAire_Assistant",
            "RedAire_Ambiente", "RedAire_Guide", "RedAire_Organizer", "RedAire_Components", "RedAire_Library",
            "RedAire_Calculate", "RedAire_Results", "RedAire_Warnings", "RedAire_BIM"}


@pytest.mark.parametrize("amb", ["zonas_comunes", "clima_oficinas", "clima_residencias", "clima_viviendas",
                                 "ventilacion_viviendas"])
def test_cada_boton_de_las_barras_del_ambiente_tiene_su_paso(amb):
    """En los ambientes con barras propias, lo que se ve en las barras sale en Pasos."""
    from redaire.core import guide
    from redaire.gui import toolbars as tb
    steps = {s.command for s in guide.steps_for(amb)}
    falta = [c for c in tb.toolbar_commands("aire", amb) if c not in steps and c not in _GENERAL]
    assert not falta, falta


def test_garaje_impulsor_y_laminas_tienen_paso():
    from redaire.core import guide
    cmds = [s.command for s in guide.steps_for("garaje")]
    assert "RedAire_GarageImpulsor" in cmds and "RedAire_Sheet" in cmds
    keys = [s.key for s in guide.steps_for("garaje")]
    assert keys.index("impulsor") == keys.index("admision") + 1


def test_pasos_nuevos_se_marcan_hechos():
    from redaire.core import guide
    d = guide.done_steps({"impulsores": 1, "fancoils": 2, "recuperadores": 1, "laminas": True})
    assert d["impulsor"] and d["fancoil"] and d["recuperador_equipo"] and d["laminas"]
    d = guide.done_steps({})
    assert not (d["impulsor"] or d["fancoil"] or d["recuperador_equipo"] or d["laminas"])
    for amb in ("", "garaje", "zonas_comunes", "clima_oficinas", "ventilacion_viviendas"):
        for s in guide.steps_for(amb):
            assert s.key in d, (amb, s.key)            # todo paso tiene su «hecho»
        assert len({s.key for s in guide.steps_for(amb)}) == len(guide.steps_for(amb)), amb   # sin repetir


def _param_planta(monkeypatch, floors):
    """El FreeCAD simulado no guarda parámetros: la planta activa, en un diccionario."""
    store = {"p": ""}
    monkeypatch.setattr(floors, "_active_label", lambda: store["p"])
    monkeypatch.setattr(floors, "_set_active_label", lambda n: store.update(p=n))
    monkeypatch.setattr(floors, "activate", lambda f: store.update(p=f.Label))


def test_planta_de_trabajo_se_pregunta_si_no_esta_clara(monkeypatch):
    """La planta activa de otro documento no vale: con varias plantas se pregunta (antes cogía la primera)."""
    import FreeCAD as App
    from redaire.gui import floors
    doc = App.newDocument("dos_plantas_pregunta")
    floors.make_floor(doc, "Sótano 1", -3000.0)
    floors.make_floor(doc, "Sótano 2", -6000.0)
    _param_planta(monkeypatch, floors)
    floors._set_active_label("Planta de otro archivo")
    monkeypatch.setattr(App, "GuiUp", True, raising=False)
    asked = []

    def ask(parent, title, text, items, *a, **k):
        asked.append(items)
        return items[1], True
    monkeypatch.setattr(QtWidgets.QInputDialog, "getItem", staticmethod(ask))
    f = floors.work_floor(doc, what="prueba")
    assert asked and f.Label == "Sótano 1"                  # de abajo arriba: Sótano 2, Sótano 1
    assert floors._active_label() == "Sótano 1"           # queda activa: no se vuelve a preguntar
    assert floors.work_floor(doc).Label == "Sótano 1" and len(asked) == 1
    # cancelar: None (la herramienta no sigue)
    floors._set_active_label("otra")
    monkeypatch.setattr(QtWidgets.QInputDialog, "getItem", staticmethod(lambda *a, **k: ("", False)))
    assert floors.work_floor(doc) is None
    # sin preguntar (en mitad de un clic): la primera, y lo dice
    assert floors.work_floor(doc, ask=False).Label == "Sótano 2"


def test_una_sola_planta_no_pregunta(monkeypatch):
    import FreeCAD as App
    from redaire.gui import floors
    doc = App.newDocument("una_planta")
    floors.make_floor(doc, "Baja", 0.0)
    _param_planta(monkeypatch, floors)
    floors._set_active_label("otra")
    monkeypatch.setattr(App, "GuiUp", True, raising=False)
    monkeypatch.setattr(QtWidgets.QInputDialog, "getItem",
                        staticmethod(lambda *a, **k: pytest.fail("no debe preguntar")))
    assert floors.work_floor(doc).Label == "Baja"


def test_ventilador_o_uta_pregunta_equipo_fabricante_y_montaje(monkeypatch):
    """Fuera del garaje y de zonas comunes, el ventilador ya no queda como «UTA» sin catálogo y sin preguntar."""
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import commands, objects
    doc = App.newDocument("uta_pregunta")
    s = objects.make_source(Vector(0, 0, 2500), doc)
    monkeypatch.setattr(commands.App, "GuiUp", True, raising=False)
    monkeypatch.setattr(doc, "recompute", lambda: None, raising=False)
    seen = {}

    def run(self, *a):
        combos = self.findChildren(QtWidgets.QComboBox)
        seen["items"] = [[c.itemText(i) for i in range(c.count())] for c in combos]
        combos[0].setEditText("VE-01")
        combos[1].setCurrentIndex(combos[1].findText("S&P TD-SILENT"))
        combos[2].setCurrentIndex(1)
        self.findChildren(QtWidgets.QDoubleSpinBox)[0].setValue(120)
        seen["help"] = [b.text() for b in self.findChildren(QtWidgets.QPushButton) if b.text() == "?"]
        return 1
    monkeypatch.setattr(QtWidgets.QDialog, "exec", run, raising=False)
    monkeypatch.setattr(QtWidgets.QDialog, "exec_", run, raising=False)
    assert commands.source_setup_dialog(s)
    assert s.Nombre == "VE-01" and s.Label == "VE-01" and s.Catalogo == "S&P TD-SILENT"
    assert s.Montaje == objects.MOUNTINGS[1] and s.PerdidasInternas == 120
    assert "Casals BOX-RLF" in seen["items"][1]           # multifabricante: el técnico elige
    assert seen["help"] == ["?"]                            # su «?» en el cuadro


def test_equipo_propuesto_segun_ambiente():
    from redaire.gui import commands
    assert commands.source_kinds("clima_oficinas")[0] == "UTA"
    assert commands.source_kinds("ventilacion_viviendas")[0] == "Extractor"
    assert commands.source_kinds("")[0] == "Ventilador"


def test_terminales_en_conducto_pide_el_clic(monkeypatch):
    """Sin conducto seleccionado ya no dice «selecciona primero»: pide el clic y abre el panel con ese tramo."""
    import FreeCAD as App
    import FreeCADGui as Gui
    from redaire.gui import route_pick, series_tool
    from redaire.gui.route_tool import existing_lines
    doc = App.newDocument("serie_clic")
    monkeypatch.setattr(App, "ActiveDocument", doc, raising=False)
    from redaire.gui import objects
    import Part
    ln = doc.addObject("Part::Feature", "Line")
    ln.Shape = Part.makePolygon([App.Vector(0, 0, 2500), App.Vector(6000, 0, 2500)])
    monkeypatch.setattr(objects, "auto_lines", lambda d: [ln], raising=False)
    assert existing_lines(doc)
    monkeypatch.setattr(series_tool, "selected_ducts", lambda: [])
    asked = {}
    monkeypatch.setattr(route_pick, "pick", lambda prompt, done, endpoint=False: asked.update(p=prompt, d=done))
    shown = []
    monkeypatch.setattr(Gui.Control, "showDialog", lambda panel: shown.append(panel), raising=False)
    assert series_tool.start() is None and "pincha el conducto" in asked["p"]
    asked["d"](App.Vector(3000, 0, 2500))
    assert shown and shown[0].ducts[0][1] is ln


def test_duct_at_elige_el_tramo_del_clic():
    from redaire.gui.series_tool import duct_at
    a, b = ((0, 0, 0), (1000, 0, 0)), ((1000, 0, 0), (1000, 1000, 0))
    lines = [(a, "A"), (b, "B")]
    assert duct_at(lines, (500, 0, 0))[0][1] == "A"
    assert duct_at(lines, (1000, 400, 0))[0][1] == "B"
    assert duct_at(lines, (500, 500, 0)) == []
