# SPDX-License-Identifier: GPL-3.0-or-later
"""RedAire, RedAgua y RedGas sobre el mismo proyecto (FreeCAD simulado): de quién es cada objeto y qué se bloquea."""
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
def proyecto():
    from redaire.gui import bancos, floors
    from redaire.gui.demo import build_demo
    doc = build_demo()
    planta = floors.make_floor(doc, "Planta baja")
    tubo = doc.addObject("Part::Feature", "Tubo")
    bancos.marcar(tubo, "RedAgua")
    return doc, planta, tubo


def test_dueno_de_cada_objeto(proyecto):
    from redaire.gui import bancos
    doc, planta, tubo = proyecto
    red = next(o for o in doc.Objects if bancos.proxy_type(o) == "RedAire_Network")
    assert bancos.banco_de(red) == "RedAire" and bancos.banco_de(tubo) == "RedAgua"
    assert bancos.banco_de(planta) == ""                                  # base común
    assert bancos.ajenos([red, tubo, planta], "RedAgua") == [red]
    assert bancos.ajenos([red, tubo, planta], "RedAire") == [tubo]
    assert bancos.ajenos([red, tubo, planta], "RedGas") == [red, tubo]
    assert bancos.ajenos([red, tubo, planta], "") == []                   # otro banco de FreeCAD: no se bloquea


def test_candado_quita_de_la_seleccion_lo_ajeno(proyecto, monkeypatch):
    import FreeCADGui as Gui
    from redaire.gui import bancos
    doc, planta, tubo = proyecto
    red = next(o for o in doc.Objects if bancos.proxy_type(o) == "RedAire_Network")
    sel = [red, tubo, planta]
    monkeypatch.setattr(type(Gui.Selection), "getSelection", lambda self: list(sel))
    monkeypatch.setattr(type(Gui.Selection), "removeSelection", lambda self, o: sel.remove(o), raising=False)
    monkeypatch.setattr(bancos, "activo", lambda: "RedAgua")
    bancos.Candado().filtrar()
    assert sel == [tubo, planta]


def test_botones_de_los_bancos(monkeypatch):
    import FreeCADGui as Gui
    import redagua
    from redaire.gui import bancos
    hechos = {}
    monkeypatch.setattr(Gui, "addCommand", hechos.__setitem__, raising=False)
    names = bancos.register(redagua)
    assert names == ["RedAgua_Inicio", "RedAgua_Plantas", "RedAgua_Conjunto", "RedAgua_Actualizar"] and list(hechos) == names
    for c in hechos.values():
        assert os.path.isfile(c.GetResources()["Pixmap"])


def test_elegir_ambiente(proyecto, monkeypatch):
    import FreeCAD as App
    import redagua
    from redaire.gui import bancos
    doc, _, _ = proyecto
    monkeypatch.setattr(App, "ActiveDocument", doc, raising=False)
    assert bancos.ambiente(redagua) is None

    def pulsa(self):
        self.findChild(QtWidgets.QPushButton, "RedAgua_pci").click()
        return 1
    monkeypatch.setattr(bancos.InicioDialog, "exec", pulsa)
    assert bancos.inicio(redagua) == "pci"
    assert bancos.ambiente(redagua).nombre == "PCI"
