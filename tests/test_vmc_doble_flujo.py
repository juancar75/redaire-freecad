# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco «RedAire VMC» (doble flujo con recuperación de calor): vivienda y recintos, siguiendo sus Pasos, sin tocar
el banco RedAire."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import vmc as M  # noqa: E402


# ------------------------------------------------------------------ core (sin FreeCAD)
def test_funcion_de_cada_recinto_en_el_doble_flujo():
    assert M.funcion("dormitorio_principal") == "Impulsión" and M.funcion("estar") == "Impulsión"
    assert M.funcion("bano") == "Extracción" and M.funcion("cocina") == "Extracción"
    assert M.funcion("cocina_comedor") == "Impulsión y extracción"
    assert M.funcion("paso") == "Paso (sin boca)"
    assert set(M.KINDS) == set(__import__("redaire.core.viviendas", fromlist=["KINDS"]).KINDS)   # mismos tipos


def test_definicion_y_avisos():
    rs = [M.Recinto("Dormitorio A", "dormitorio_principal", 12.0, 2500), M.Recinto("Dormitorio A (2)", "dormitorio",
                                                                                     9.0, 2500),
          M.Recinto("Salón A", "estar", 25.0, 2500), M.Recinto("Cocina A", "cocina", 8.0, 2500),
          M.Recinto("Baño A", "bano", 4.5, 2500), M.Recinto("Pasillo A", "paso", 6.0, 2500)]
    d = M.definicion("A", rs)
    assert d.completa and d.dorm == 2 and d.superficie == 64.5
    assert d.impulsion == ["Dormitorio A", "Dormitorio A (2)", "Salón A"]
    assert d.extraccion == ["Cocina A", "Baño A"] and d.paso == ["Pasillo A"]
    assert "6 recintos" in M.resumen(d) and "64,5 m²" in M.resumen(d)
    assert rs[0].volumen == 30.0
    # sin húmedos, sin altura, dormitorios fijados que no cuadran, nombres repetidos
    d = M.definicion("A", [M.Recinto("X", "dormitorio", 10, 0), M.Recinto("X", "estar", 20, 2500)], 3)
    txt = " | ".join(d.avisos)
    assert not d.completa
    for part in ("ningún recinto húmedo", "altura libre de: X", "fijado 3", "principal", "repetidos: X"):
        assert part in txt, part
    assert M.definicion("A", []).avisos == ["Dibuja los recintos de la vivienda (botón «Recinto de la vivienda»)"]
    assert "di cuántos" in " ".join(M.definicion("A", [M.Recinto("S", "estar", 20, 2500),
                                                         M.Recinto("B", "bano", 4, 2500)]).avisos)


def test_caudales_hs3_a_mano():
    """Tabla 2.1, fila de 2 dormitorios (l/s): principal 8, resto 4, estar 8; húmedos total 24, por local 7.
    Secos 8 + 4 + 8 = 20 < húmedos máx(24, 2·7 = 14) = 24 → la vivienda mueve 24 l/s: los secos suben ×24/20 = 1,2
    (9,6 + 4,8 + 9,6) y los húmedos 7·24/14 = 12 cada uno. Paso: máx(70, 8·q) → 76,8 ≈ 77, 70, 77, 96, 96.
    Cocina: 50 l/s aparte."""
    rs = [M.Recinto("D1", "dormitorio_principal", 12, 2500), M.Recinto("D2", "dormitorio", 9, 2500),
          M.Recinto("S", "estar", 25, 2500), M.Recinto("C", "cocina", 8, 2500), M.Recinto("B", "bano", 4, 2500),
          M.Recinto("P", "paso", 6, 2500)]
    c = M.caudales("A", rs)
    assert c.dorm == 2 and c.q_secos == 20 and c.q_humedos_min == 24 and c.q_total == 24 and c.m3h == 86.4
    assert [r.q_imp for r in c.recintos] == [9.6, 4.8, 9.6, 0, 0, 0]
    assert [r.q_ext for r in c.recintos] == [0, 0, 0, 12.0, 12.0, 0]
    assert c.q_imp == c.q_ext == 24.0                                  # impulsa lo mismo que extrae
    assert [r.paso_cm2 for r in c.recintos] == [77, 70, 77, 96, 96, 0]
    assert c.q_cocina == 50 and any("recuperador" in f for f in c.fuentes)
    assert any("equilibrada" in f for f in c.fuentes) and any("tabla 2.1" in f for f in c.fuentes)
    assert "24 l/s (86,4 m³/h)" in M.resumen_caudales(c) and "cocina 50" in M.resumen_caudales(c)
    # 1 dormitorio: secos 8 + 6 = 14 ≥ húmedos máx(12, 2·6) = 12 → 14 l/s; extracción 6·14/12 = 7 y 7
    c = M.caudales("B", [M.Recinto("D", "dormitorio_principal", 10), M.Recinto("S", "estar", 20),
                         M.Recinto("C", "cocina", 6), M.Recinto("B", "bano", 4)])
    assert c.q_total == 14 and [r.q_imp for r in c.recintos[:2]] == [8, 6] and [r.q_ext for r in c.recintos[2:]] == [7, 7]
    # dormitorios fijados por el técnico (3): fila de 3 o más
    assert M.caudales("C", rs, 3).dorm == 3 and M.caudales("C", rs, 3).q_humedos_min == 33
    assert M.huella(rs, None) != M.huella(rs, 3)


def test_nombres_y_pasos():
    assert M.next_name(["A", "B"]) == "C"
    assert M.recinto_label("bano", "A", ["Baño A"]) == "Baño A (2)"
    assert M.recinto_label("estar", "B", []) == "Salón-comedor B"
    assert "Vivienda A · 3" in M.recinto_hint(4, "A", 12.5) and "12,5 m²" in M.recinto_hint(4, "A", 12.5)
    st = {"plantas": 0, "viviendas": 0, "recintos": 0, "sin_recintos": 0, "con_avisos": 0, "sin_caudales": 1}
    assert M.next_step(st).key == "plantas"
    st["plantas"] = 1
    assert M.next_step(st).key == "vivienda"
    st.update(viviendas=1, sin_recintos=1, con_avisos=1)
    assert M.next_step(st).key == "recintos"
    st.update(recintos=4, sin_recintos=0)
    assert M.next_step(st).key == "revisar"
    st["con_avisos"] = 0
    st["sin_caudales"] = 1
    assert M.next_step(st).key == "caudales"
    st["sin_caudales"] = 0
    assert M.next_step(st).key == "recuperador"
    st.update(sin_recuperador=0, sin_colectores=0, bocas_pendientes=0)
    assert all(M.done_steps(st).values())
    assert [s.command for s in M.STEPS] == ["RedAireVMC_Plantas", "RedAireVMC_Vivienda", "RedAireVMC_Recinto",
                                            "RedAireVMC_Datos", "RedAireVMC_Caudales", "RedAireVMC_Recuperador",
                                            "RedAireVMC_Colectores", "RedAireVMC_Bocas"]


# ------------------------------------------------------------------ interfaz (FreeCAD simulado)
@pytest.fixture
def gui(monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import FreeCAD as App
    params = {}

    class _P:
        def __getattr__(self, name):
            if name.startswith("Get"):
                return lambda k, d=None: params.get(k, d)
            if name.startswith("Set"):
                return lambda k, v: params.__setitem__(k, v)
            return lambda *a, **k: None
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    return params


def test_vivienda_de_principio_a_fin(gui, monkeypatch):
    import FreeCAD as App
    from redaire.core import plantas
    from redaire.gui import (commands, floor_wizard, floors, plan_extras, vmc, vmc_commands, vmc_pasos,
                             whatsthis)
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from test_garaje_de_principio_a_fin import _View, _click, _enter
    shown = []
    monkeypatch.setattr(whatsthis, "message", lambda parent, title, text, command="", warning=False:
                        shown.append(text))

    def todo(doc):
        st = vmc_pasos.state(doc)
        return M.next_step(st).key, M.done_steps(st)

    doc = App.newDocument("vmc")
    App.ActiveDocument = doc
    assert todo(doc)[0] == "plantas"
    # «Nueva vivienda» sin planta: lo dice y abre el asistente de plantas
    opened = []
    monkeypatch.setattr(vmc, "start_plantas", lambda d=None: opened.append(d))
    assert vmc.new_vivienda(doc) is None and opened == [doc] and "Primero la planta" in shown[-1]
    floor_wizard.apply_plan(doc, plantas.plan(0, 2, baja=True, libre=2500.0))
    f = floors.floors(doc)[1]
    assert todo(doc)[0] == "vivienda"
    # «Recinto» sin vivienda: lo dice
    assert vmc.start_recinto(doc) is None and "Antes crea la vivienda" in shown[-1]

    monkeypatch.setattr(vmc, "ask_new_vivienda", lambda d, parent=None: ("A", f, -1))
    viv = vmc.new_vivienda(doc)
    assert viv.Label == "A" and viv.Planta == f.Label and viv.Dormitorios == -1 and M.SISTEMA == viv.Sistema
    assert todo(doc)[0] == "recintos"

    # recintos por clics (1 px = 10 mm): dormitorio principal, salón, cocina, baño y pasillo
    kinds = iter([("dormitorio_principal", ""), ("estar", ""), ("cocina", ""), ("bano", ""), ("paso", "Distribuidor")])
    monkeypatch.setattr(vmc, "ask_recinto", lambda d, v, area=0.0, parent=None: next(kinds))
    view = _View()
    boxes = [((0, 0), (300, 0), (300, 400), (0, 400)), ((300, 0), (800, 0), (800, 400), (300, 400)),
             ((0, 400), (300, 400), (300, 600), (0, 600)), ((300, 400), (500, 400), (500, 600), (300, 600)),
             ((500, 400), (800, 400), (800, 600), (500, 600))]
    for b in boxes:
        tool = vmc.start_recinto(doc, view)
        for x, y in b:
            _click(view, x, y)
        assert "Vivienda A" in tool.panel.step.text()
        _enter(view)
    rs = vmc.recintos(doc, viv)
    assert [o.Label for o in rs] == ["Dormitorio principal A", "Salón-comedor A", "Cocina A", "Baño A", "Distribuidor"]
    assert [o.Funcion for o in rs] == ["Impulsión", "Impulsión", "Extracción", "Extracción", "Paso (sin boca)"]
    h = floors.altura_libre(f)                                             # la altura libre de su planta
    assert h > 0 and rs[0].Area == 12.0 and rs[0].AlturaLibre == h and rs[0].Volumen == round(12.0 * h / 1000, 2)
    assert abs(rs[0].Puntos[0].z - (float(f.Cota) + 5.0)) < 1e-6           # a la cota de su planta
    assert all(o in viv.Group for o in rs)
    assert viv.NumRecintos == 5 and viv.DormitoriosDibujados == 1 and viv.Superficie == 48.0
    assert todo(doc)[0] == "caudales" and todo(doc)[1]["revisar"]         # sin avisos: vivienda definida
    # caudales (1 dormitorio): secos 8 + 6 = 14 ≥ húmedos 12 → impulsión 8 y 6, extracción 7 y 7; cocina 50 aparte
    assert [o.CaudalImpulsion for o in rs] == [8, 6, 0, 0, 0] and [o.CaudalExtraccion for o in rs] == [0, 0, 7, 7, 0]
    assert viv.CaudalVivienda == 14 and viv.CaudalViviendaM3h == 50.4 and viv.CaudalCocina == 50
    assert rs[0].AreaPaso == 70 and "tabla 2.1 (1 dorm.)" in rs[0].CriterioCaudal
    monkeypatch.setattr(vmc, "_exec", lambda dlg: True)
    c = vmc.caudales_dialog(doc)
    assert c.q_total == 14 and vmc.caudales_revisados(viv) and todo(doc)[0] == "recuperador"
    assert all(v for k, v in todo(doc)[1].items() if k not in ("recuperador", "colectores", "bocas"))
    assert "14 l/s (50,4 m³/h)" in vmc.caudales_html(c) and "Campana de cocina" in vmc.caudales_html(c)

    # «Datos de la vivienda»: 2 dormitorios fijos (no cuadra) y altura PENDIENTE en el baño → avisos
    vmc.apply_data(doc, viv, 2, [(o, o.Label, vmc.kind_of(o), 0.0 if o.Label == "Baño A" else 2500.0) for o in rs])
    assert any("fijado 2" in a for a in viv.Avisos) and any("Baño A" in a for a in viv.Avisos)
    assert not todo(doc)[1]["revisar"] and not vmc.caudales_revisados(viv)   # cambian los caudales: a revisar
    assert viv.CaudalVivienda == 24                                         # fila de 2 dormitorios
    vmc.apply_data(doc, viv, -1, [(o, o.Label, vmc.kind_of(o), 2500.0) for o in rs])
    vmc.apply_data(doc, viv, -1, [(rs[1], "Estudio A", "dormitorio", 2500.0)])
    assert rs[1].Label == "Estudio A" and rs[1].Funcion == "Impulsión" and viv.DormitoriosDibujados == 2
    assert not viv.Avisos

    # una segunda vivienda: «Recinto» pregunta de cuál es
    monkeypatch.setattr(vmc, "ask_new_vivienda", lambda d, parent=None: ("B", f, 3))
    vb = vmc.new_vivienda(doc)
    asked = []
    monkeypatch.setattr(vmc, "ask_vivienda", lambda d, parent=None: asked.append(1) or vb)
    tool = vmc.start_recinto(doc, view)
    assert asked and tool.viv is vb
    tool.cancel()

    # DXF de la planta: los recintos en la capa de viviendas
    ex = [e for e in plan_extras.collect(doc) if e.kind == "local_vivienda"]
    assert len(ex) == 5 and any("Impulsión" in str(e.data) for e in ex)

    # los botones son del registro común (deshacer, «?») y solo salen en las barras de RedAire VMC
    from redaire.gui import toolbars
    for name in vmc_commands.COMMANDS:
        assert name in commands.COMMANDS
        assert name not in toolbars.all_commands()                       # RedAire no cambia
    assert {c for _n, cs in vmc_commands.TOOLBARS for c in cs} == set(vmc_commands.COMMANDS)
    assert any("imp 8 l/s" in str(e.data) for e in ex)                     # caudales en el DXF


def test_registro_sin_repetir(gui, monkeypatch):
    import FreeCADGui as Gui
    from redaire.gui import commands, vmc_commands
    added = []
    monkeypatch.setattr(Gui, "listCommands", lambda: ["RedAire_WhatsThis", "RedAireVMC_Pasos"], raising=False)
    monkeypatch.setattr(Gui, "addCommand", lambda n, c: added.append(n), raising=False)
    vmc_commands.register()
    assert added == ["RedAireVMC_Plantas", "RedAireVMC_Vivienda", "RedAireVMC_Recinto", "RedAireVMC_Datos",
                     "RedAireVMC_Caudales", "RedAireVMC_Recuperador", "RedAireVMC_Colectores", "RedAireVMC_Bocas"]
    added.clear()
    monkeypatch.setattr(Gui, "listCommands", lambda: list(vmc_commands.COMMANDS) + ["RedAire_WhatsThis"],
                        raising=False)
    monkeypatch.setattr(commands, "install_labels_observer", lambda: None)
    monkeypatch.setattr(commands, "install_ambiente_observer", lambda: None)
    commands.register()                                  # RedAire después: no repite los de RedAire VMC
    assert added and not set(added) & set(vmc_commands.COMMANDS) and "RedAire_WhatsThis" not in added


def test_panel_de_pasos(gui):
    import FreeCAD as App
    from redaire.gui import vmc_pasos
    App.ActiveDocument = None
    p = vmc_pasos.start()
    assert "Planta de la vivienda" in p.help.text() and p.buttons[0].text().startswith("➜")
    vmc_pasos.on_deactivate()
    assert not vmc_pasos._DOCK[0].isVisible()
    vmc_pasos.on_activate()
