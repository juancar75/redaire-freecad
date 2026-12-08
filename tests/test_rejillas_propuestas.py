# SPDX-License-Identifier: GPL-3.0-or-later
"""Rejillas a lo largo del conducto (propuesta automática) y reparto del caudal entre redes de una planta."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import grille_layout as gl  # noqa: E402

ZONE = [(0, 0), (40000, 0), (40000, 25000), (0, 25000)]
BOX = (-1000, -1000, 41000, 26000)


def test_numero_de_rejillas_por_superficie_separacion_y_voronoi():
    """Ejemplo: garaje de 40 × 25 m (1.000 m²), un conducto por el centro de 36 m.
    1 cada 100 m² → 10; < 10 m en 36 m → 4; con 4·q (4.800 l/s, máx. 2.200 m³/h por rejilla) → 8.
    Repartidas a partes iguales de superficie, ninguna zona de Voronoi pasa de 100 m²."""
    run = [(2000, 12500, 2800), (38000, 12500, 2800)]
    reg = gl.run_region(run, [], BOX, [ZONE])
    assert gl.region_area_m2(reg) == pytest.approx(1000.0)
    lay = gl.propose(run, 4800, gl.region_area_m2(reg), reg, BOX,
                     fits=lambda q: "600x200" if q <= 2200 else None)
    assert lay.reasons["area"] == 10 and lay.reasons["sep"] == 4 and lay.reasons["4q"] == 8
    assert lay.n >= 10 and lay.max_zone <= 100.0 + 1e-6
    assert all(b - a < 10000 for a, b in zip(lay.stations, lay.stations[1:]))
    assert lay.q_each == pytest.approx(4800 * 3.6 / lay.n) and lay.size == "600x200"
    fijo = gl.propose(run, 4800, 1000.0, reg, BOX, n=5)              # el técnico pone 5: se avisa
    assert fijo.n == 5 and any("hacen falta" in t for t in fijo.notes) and fijo.max_zone > 100


def test_dos_conductos_se_reparten_la_zona():
    """Dos conductos paralelos (y = 6 y 19 m): cada uno sirve la parte de la zona más cercana a él."""
    a = [(2000, 6000, 2800), (38000, 6000, 2800)]
    b = [(2000, 19000, 2800), (38000, 19000, 2800)]
    areas = gl.network_areas({"R1": [a], "R2": [b]}, BOX, [ZONE])
    assert areas["R1"] == pytest.approx(40 * 12.5, rel=0.02) and areas["R2"] == pytest.approx(40 * 12.5, rel=0.02)
    reg = gl.run_region(a, [b], BOX, [ZONE])
    assert gl.region_area_m2(reg) == pytest.approx(500, rel=0.02)
    assert gl.propose(a, 2400, 500, reg, BOX).n >= 5


def test_recorrido_por_codos_hasta_la_te():
    segs = [((0, 0, 0), (10000, 0, 0)), ((10000, 0, 0), (10000, 8000, 0)),       # codo
            ((10000, 8000, 0), (15000, 8000, 0)), ((10000, 8000, 0), (10000, 12000, 0)),   # te
            ((0, 0, 0), (0, 0, -3000))]                                          # montante
    assert gl.chain(segs, 0) == [0, 1]
    pts = gl.ordered_points(segs, [0, 1])
    assert gl.plan_length(pts) == pytest.approx(18000)
    p, i, s = gl.point_at(pts, 12000)
    assert i == 1 and p[1] == pytest.approx(2000)


# ---------------------------------------------------------------------- con FreeCAD simulado
def _garage(two=True):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import FreeCAD as App
    import Part
    from FreeCAD import Vector as V
    from redaire.gui import ambientes, floors, objects, zone_tool
    params = {}

    class _P:
        def SetString(self, k, v):
            params[k] = v

        def GetString(self, k, d=""):
            return params.get(k, d)

        def GetBool(self, k, d=False):
            return params.get(k, d)

        def SetBool(self, k, v):
            params[k] = v

        def GetFloat(self, k, d=0.0):
            return params.get(k, d)

        def SetFloat(self, k, v):
            params[k] = v

        def GetInt(self, k, d=0):
            return params.get(k, d)

        def SetInt(self, k, v):
            params[k] = v
    if not hasattr(App, "ParamGet"):
        App.ParamGet = lambda path: _P()
    doc = App.newDocument("rejillas_propuestas")
    f = floors.make_floor(doc, "Sótano 1", -3600.0, 2960, 2960)
    ambientes.apply(doc, "garaje")
    f.Plazas, f.AlturaLibre = 30, 3260.0
    z = -3600.0 + 2960.0
    zone_tool.make_zone([(0, 0), (40000, 0), (40000, 25000), (0, 25000)], f, doc)
    nets = []
    for r, y in enumerate((5000.0, 18000.0) if two else (12500.0,)):
        o = doc.addObject("Part::Feature", f"EjeR{r + 1}")
        o.Shape = Part.LineSegment(V(1500, y, z), V(39000, y, z)).toShape()
        objects.tag_line(o, "extraccion")
        net = objects.make_network([o], doc)
        net.TipoRed, net.Label, net.Forma = "extraccion", f"R{r + 1}", "rectangular"
        objects.make_source(V(1500, y, z), doc).Label = f"EX-0{r + 1}"
        nets.append(net)
    return doc, f, nets, z


def test_reparto_entre_redes_automatico_y_manual():
    """Dos redes en la planta, una a 5 m del borde y otra a 18 m: en automático la de y = 18 m sirve más
    superficie (de 11,5 a 25 m: 13,5 m de 25) y lleva más caudal; en manual, el que pone el técnico."""
    doc, f, nets, z = _garage()
    from FreeCAD import Vector as V
    from redaire.gui import ambientes, commands, objects
    for r, y in enumerate((5000.0, 18000.0)):
        for k in range(6):
            t = objects.make_terminal(V(4000 + k * 6000.0, y, z), 300, doc)
            t.Tipo, t.Label = "rejilla", f"R{r + 1}-{k + 1}"
    commands.auto_calculate(doc, show=False)
    q = 30 * 150.0                                                    # l/s, control de humo
    rows = ambientes.split_rows(doc)
    assert len(rows) == 1 and rows[0][2] == pytest.approx(q)
    auto = {lab: a for lab, a, _cur in rows[0][3]}
    assert auto["R2"] > auto["R1"] and auto["R1"] + auto["R2"] == pytest.approx(q * 3.6)
    assert auto["R1"] / (q * 3.6) == pytest.approx(11.5 / 25, rel=0.03)
    out = ambientes.distribute_garage(doc)
    assert out["Sótano 1 · R1"][0] == 6 and out["Sótano 1 · R2"][1] > out["Sótano 1 · R1"][1]
    t1 = next(o for o in doc.Objects if getattr(o, "Label", "") == "R1-1")
    assert t1.Caudal == pytest.approx(-(-auto["R1"] / 6 // 10) * 10)
    f.RepartoRedes = "manual"
    out = ambientes.distribute_garage(doc, {"R1": 9000.0, "R2": 7200.0})
    assert out["Sótano 1 · R1"][1] == 1500.0 and out["Sótano 1 · R2"][1] == 1200.0
    assert nets[0].CaudalRed == 9000.0


def test_boton_rejillas_a_lo_largo_del_conducto(monkeypatch):
    doc, f, nets, z = _garage(two=False)
    from FreeCAD import Vector as V
    from redaire.gui import commands, grille_layout_tool as glt, objects
    from redaire.core import guide
    commands.auto_calculate(doc, show=False)
    assert "RedAire_GrilleLayout" in commands.COMMANDS
    assert any(s.command == "RedAire_GrilleLayout" for s in guide.steps_for("garaje"))
    tool = glt.Tool(doc, V(20000, 12500, z))
    lay = tool.layout
    assert lay.n >= 10 and lay.max_zone <= 100.0 + 1e-6 and "1 cada 100 m²" in tool.panel.info.text()
    assert tool.prop.q_duct == pytest.approx(30 * 150.0, rel=0.01)
    # conducto por el centro: en automático, dos enfrentadas en cada punto, con la mitad de caudal
    assert tool.panel.face.currentText().startswith("automática")
    assert all(len(f) == 2 for f in lay.faces) and "a los dos lados" in tool.panel.info.text()
    tool.panel.face.setCurrentText("laterales, alternas")
    tool.panel.auto.setChecked(False)
    tool.panel.n.setValue(12)
    assert tool.layout.n == 12 and tool.layout.count == 12
    tool.finish(apply=True)
    grilles = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]
    assert len(grilles) == 12 and len(tool.made) == 12
    assert all(g.Caudal == pytest.approx(-(-30 * 150.0 * 3.6 / 12 // 10) * 10) for g in grilles)
    assert not [o for o in doc.Objects if o.Name.startswith("RedAire_PropuestaRejillas")]


def test_enfrentadas_en_la_misma_te():
    doc, f, nets, z = _garage(two=False)
    from FreeCAD import Vector as V
    from redaire.gui import commands, grille_layout_tool as glt, objects
    commands.auto_calculate(doc, show=False)
    tool = glt.Tool(doc, V(20000, 12500, z))
    tool.panel.auto.setChecked(False)
    tool.panel.n.setValue(8)
    tool.finish(apply=True)
    grilles = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]
    assert len(grilles) == 16
    ys = sorted(round(g.Placement.Base.y) for g in grilles)
    assert ys[0] < 12500 < ys[-1] and len({round(g.Placement.Base.x) for g in grilles}) == 8   # pares
    assert all(g.Caudal == pytest.approx(-(-30 * 150.0 * 3.6 / 16 // 10) * 10) for g in grilles)


def test_cara_automatica_muro_pilar_y_viga():
    """Conducto a 1,2 m del muro de abajo (y = 0): todo hacia arriba (lado abierto). Un pilar delante de una
    rejilla del lado abierto: esa va abajo del conducto... o al otro lado si está libre; aquí el otro es el muro."""
    from redaire.core import structure as stc
    zone = [(0, 0), (40000, 0), (40000, 25000), (0, 25000)]
    run = [(2000, 1200, 2800), (38000, 1200, 2800)]
    reg = gl.run_region(run, [], BOX, [zone])
    lay = gl.propose(run, 2000, gl.region_area_m2(reg), reg, BOX, n=4)
    gl.assign_faces(lay, run, "automática", reg, BOX, [zone], [], half_w=200)
    assert lay.faces == [(gl.LEFT,)] * 4                          # izquierda (hacia +y) = lado abierto
    assert all("da a muro" in w for w in lay.why)
    x0 = lay.points[1][0]
    pil = stc.Element("pilar", "P1", stc.column_footprint((x0, 1200 + 900), 400), 0, 3000)
    viga = stc.Element("viga", "V1", stc.beam_footprint((lay.points[2][0] - 2000, 1900),
                                                         (lay.points[2][0] + 2000, 1900), 300), 2600, 3000)
    gl.assign_faces(lay, run, "automática", reg, BOX, [zone], [pil, viga], half_w=200)
    assert lay.faces[1] == (gl.DOWN,) and "pilar P1" in lay.why[1]
    assert lay.faces[2] == (gl.DOWN,) and "canto de viga V1" in lay.why[2]
    alta = stc.Element("viga", "V2", viga.poly, 3000, 3200)            # por encima de la rejilla: no tapa
    gl.assign_faces(lay, run, "automática", reg, BOX, [zone], [alta], half_w=200)
    assert lay.faces[2] == (gl.LEFT,)
    gl.assign_faces(lay, run, "lateral derecha", reg, BOX, [zone], [], half_w=200)   # a mano: avisa
    assert all(w.startswith("✗") for w in lay.why) and any("muro" in n for n in lay.notes)


def test_iman_avisa_si_la_rejilla_da_a_un_muro():
    doc, f, nets, z = _garage(two=False)
    from redaire.gui import grille_layout_tool as glt
    assert "muro" in glt.facing_hint(doc, (20000, 500, z), (0, -1, 0))
    assert glt.facing_hint(doc, (20000, 12500, z), (0, -1, 0)) == ""
    assert glt.facing_hint(doc, (20000, 500, z), (0, 0, -1)) == ""        # mirando abajo: no aplica
