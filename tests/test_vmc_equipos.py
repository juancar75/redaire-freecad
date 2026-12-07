# SPDX-License-Identifier: GPL-3.0-or-later
"""RedAire VMC, funcionalidad 4: recuperador, colectores y bocas de la vivienda de doble flujo (catálogo S&P)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import vmc as M  # noqa: E402
from redaire.core import vmc_equipos as E  # noqa: E402


# ------------------------------------------------------------------ core (sin FreeCAD)
def test_catalogo_sp_con_su_fuente():
    cat = E.catalogo("S&P")
    assert "DOMEO 210" in cat["source"] and "Accesorios de montaje" in cat["source"]
    fl = E.recuperador("DOMEO 210 FL 3V EU")
    assert (fl["q_max_100Pa_m3h"], fl["eficiencia_pct"], fl["potencia_w"]) == (210, 92, 100)
    assert fl["medidas_mm"] == {"ancho": 600, "fondo": 321, "alto": 808} and fl["conexion"] == "Ø125"
    e = E.recuperador("DOMEO 210 3V E")                   # hereda toberas y curvas de la FL (VERIFICAR)
    assert e["bocas"] == fl["bocas"] and e["curvas"] == fl["curvas"] and "VERIFICAR" in e["bocas_nota"]
    assert "VERIFICAR" in fl["curvas_nota"] and "VERIFICAR" in fl["cuello_nota"]
    # toberas del manual: 143,5 / 141 / 143,5 entre ejes, 78 entre filas
    b = fl["bocas"]
    xs = [b[k]["x"] for k in E.TOBERAS]
    assert [round(xs[i + 1] - xs[i], 1) for i in range(3)] == [143.5, 141.0, 143.5]
    assert b["extraccion"]["y"] - b["impulsion"]["y"] == 78.0
    # plénums sin pérdida de carga: PENDIENTE, no se inventa
    assert all(d["dp"].startswith("PENDIENTE") for d in E.colectores().values())
    assert E.salidas("PLENUM UNI IMP 8") == {"Ø80": 8} and E.salidas("PLENUM UNI EXT 6+1") == {"Ø80": 6, "Ø125": 1}
    assert E.bocas_catalogo()["BDOP 80"]["q_max_m3h"] == 60 and E.bocas_catalogo()["BDOP 125"]["q_min_m3h"] == 45


def test_recuperador_que_cubre_el_caudal():
    assert [o.cubre for o in E.opciones_recuperador(86.4)] == [True, True]
    assert [o.cubre for o in E.opciones_recuperador(205)] == [True, False]
    assert E.modelo_sugerido(205) == "DOMEO 210 FL 3V EU" and E.modelo_sugerido(300) is None
    assert "NO llega" in E.opciones_recuperador(205)[1].texto


def test_toberas_giradas_y_cota():
    t = E.toberas("DOMEO 210 FL 3V EU", (0, 0, 1000))
    assert t["impulsion"].base == (-214.0, -7.5, 1808.0) and t["impulsion"].punta[2] == 1853.0
    t90 = E.toberas("DOMEO 210 FL 3V EU", (0, 0, 0), 90)
    assert tuple(round(v, 3) for v in t90["impulsion"].base[:2]) == (7.5, -214.0)
    assert E.cota_recuperador(3000, 2500, "DOMEO 210 FL 3V EU") == 3000 + 2500 - 300 - 808


def test_bocas_por_caudal():
    assert E.boca_sugerida(28.8) == ("BDOP 80", [])
    assert E.boca_sugerida(100)[0] == "BDOP 125"
    m, av = E.boca_sugerida(10)
    assert m == "BDOP 80" and "por debajo" in av[0] and "VERIFICAR" in av[0]
    assert "dos bocas" in E.boca_sugerida(200)[1][0]
    # vivienda de 1 dormitorio: dormitorio 8, salón 6, cocina 7, baño 7 (l/s)
    rs = [M.Recinto("D", "dormitorio_principal", 12), M.Recinto("S", "estar", 20), M.Recinto("C", "cocina", 8),
          M.Recinto("B", "bano", 4), M.Recinto("P", "paso", 4)]
    need = E.bocas_necesarias(M.caudales("A", rs))
    assert [(n.recinto, n.lado, n.q_ls, n.sugerida, n.cocina, n.abertura_cm2) for n in need] == [
        ("D", "impulsion", 8, "BDOP 80", False, 32), ("S", "impulsion", 6, "BDOP 80", False, 24),
        ("C", "extraccion", 7, "BDOP 80", True, 28), ("B", "extraccion", 7, "BDOP 80", False, 28)]
    falta, av = E.comprobar_bocas(need, [E.BocaColocada("D", "impulsion", "BDOP 125")],
                                  "PLENUM UNI IMP 8", "PLENUM UNI EXT 6+1")
    assert [n.recinto for n in falta] == ["S", "C", "B"] and "no cubre 28,8 m³/h" in av[0]
    _, av = E.comprobar_bocas(need, [E.BocaColocada("P", "impulsion", "BDOP 80")])
    assert "sobra" in av[0]
    # más bocas que toberas
    many = need + [E.BocaNecesaria(f"B{i}", "bano", "extraccion", 7, "BDOP 80") for i in range(6)]
    assert "solo 6 toberas" in E.toberas_avisos(many, None, "PLENUM UNI EXT 6+1")[0]


# ------------------------------------------------------------------ interfaz (FreeCAD simulado)
@pytest.fixture
def viv(monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import FreeCAD as App
    from redaire.core import plantas
    from redaire.gui import floor_wizard, floors, vmc, whatsthis
    params = {}

    class _P:
        def __getattr__(self, name):
            if name.startswith("Get"):
                return lambda k, d=None: params.get(k, d)
            if name.startswith("Set"):
                return lambda k, v: params.__setitem__(k, v)
            return lambda *a, **k: None
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    shown = []
    monkeypatch.setattr(whatsthis, "message", lambda parent, title, text, command="", warning=False:
                        shown.append(text))
    doc = App.newDocument("vmc4")
    App.ActiveDocument = doc
    floor_wizard.apply_plan(doc, plantas.plan(0, 2, baja=True, libre=2500.0))
    f = floors.floors(doc)[1]
    v = vmc.make_vivienda(doc, "A", f)
    # 1 px = 10 mm: dormitorio, salón, cocina, baño, pasillo, y un cuarto técnico (lavadero)
    for kind, box in (("dormitorio_principal", (0, 0, 3000, 4000)), ("estar", (3000, 0, 8000, 4000)),
                      ("cocina", (0, 4000, 3000, 6000)), ("bano", (3000, 4000, 5000, 6000)),
                      ("paso", (5000, 4000, 8000, 6000)), ("lavadero", (8000, 0, 10000, 2000))):
        x0, y0, x1, y1 = box
        vmc.make_recinto([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], v, kind)
    v.shown = shown
    return v


def test_equipos_de_principio_a_fin(viv, monkeypatch):
    from redaire.gui import vmc, vmc_commands, vmc_equipos as Q, vmc_pasos
    from test_garaje_de_principio_a_fin import _View, _click, _enter
    doc = viv.Document

    def todo():
        return M.next_step(vmc_pasos.state(doc)).key

    # sin caudales aceptados no deja: lo dice
    assert Q.start_recuperador(doc, answers=("DOMEO 210 FL 3V EU", 0.0, 300.0)) is None
    assert "acepta sus caudales" in viv.shown[-1]
    viv.CaudalesRevisados = vmc.huella(viv)
    assert todo() == "recuperador"
    c = vmc.caudales(viv)                 # 1 dorm.: secos 8+6 = 14; húmedos 3 × 6 = 18 → manda 18
    assert c.q_total == 18 and c.m3h == 64.8

    # recuperador: primero en el dormitorio (avisa), luego se mueve al lavadero
    view = _View()
    tool = Q.start_recuperador(doc, view, answers=("DOMEO 210 3V E", 0.0, 300.0))
    assert "DOMEO 210 3V E" in tool.panel.step.text()
    _click(view, 100, 200)
    rec = Q.recuperador_de(viv)
    assert rec.Modelo == "DOMEO 210 3V E" and rec.Recinto == "Dormitorio principal A"
    assert "cuarto técnico" in Q.after_recuperador(rec, viv)
    from redaire.gui import floors
    f = vmc.floor_of(viv)
    assert abs(rec.Placement.Base.z - (float(f.Cota) + floors.altura_libre(f) - 300 - 808)) < 1e-6
    assert rec.CaudalVivienda == 64.8 and rec.Cubre.startswith("Sí")
    assert "Toma de aire nuevo del exterior: Ø125" in rec.Toberas
    Q.start_recuperador(doc, view, answers=("DOMEO 210 FL 3V EU", 90.0, 300.0))
    _click(view, 900, 100)
    assert len(Q._of(doc, Q.T_REC)) == 1 and rec.Recinto == "Lavadero A" and rec.Modelo == "DOMEO 210 FL 3V EU"
    assert "cuarto técnico" not in Q.after_recuperador(rec, viv) and rec in viv.Group
    assert todo() == "colectores"

    # colectores: dos clics, impulsión y extracción
    tool = Q.start_colectores(doc, view, answers=0.0)
    assert "IMPULSIÓN" in tool.panel.step.text()
    _click(view, 850, 150)
    assert "EXTRACCIÓN" in tool.panel.step.text()
    _click(view, 950, 150)
    cols = Q.colectores_de(viv)
    assert cols["impulsion"].Modelo == "PLENUM UNI IMP 8" and cols["extraccion"].Modelo == "PLENUM UNI EXT 6+1"
    assert cols["impulsion"].PerdidaCarga.startswith("PENDIENTE") and "8×Ø80" in cols["impulsion"].Salidas
    assert abs(cols["impulsion"].Placement.Base.z - (float(f.Cota) + floors.altura_libre(f) - 175)) < 1e-6
    assert todo() == "bocas"

    # bocas: 4 (dormitorio y salón impulsión; cocina y baño extracción); el pasillo no lleva
    need, falta, av = Q.estado_bocas(viv)
    assert [(n.recinto, n.lado) for n in falta] == [("Dormitorio principal A", "impulsion"),
                                                    ("Salón-comedor A", "impulsion"), ("Cocina A", "extraccion"),
                                                    ("Baño A", "extraccion"), ("Lavadero A", "extraccion")]
    tool = Q.start_bocas(doc, view, answers=falta)
    assert "Dormitorio principal A" in tool.panel.step.text()
    _click(view, 500, 100)                                   # en el salón: no vale, lo dice y espera
    assert "no está dentro de Dormitorio principal A" in tool.panel.step.text() and not Q.bocas_de(viv)
    for x, y in ((150, 200), (550, 200), (150, 500), (400, 500)):
        _click(view, x, y)
    _enter(view)                                             # deja el lavadero para luego
    bs = Q.bocas_de(viv)
    assert [(b.Recinto, b.Funcion, b.Modelo, b.Estado) for b in bs] == [
        ("Dormitorio principal A", "Impulsión", "BDOP 80", "CUMPLE"),
        ("Salón-comedor A", "Impulsión", "BDOP 80", "CUMPLE"),
        ("Cocina A", "Extracción", "BDOP 80", "CUMPLE"), ("Baño A", "Extracción", "BDOP 80", "CUMPLE")]
    q = {b.Recinto: b.Caudal for b in bs}
    assert abs(bs[0].Placement.Base.z - (float(f.Cota) + floors.altura_libre(f))) < 1e-6
    assert bs[0].AberturaMinima == round(4 * q["Dormitorio principal A"], 1) and "PENDIENTE" in bs[0].AreaLibre
    assert todo() == "bocas"
    tool = Q.start_bocas(doc, view, answers=Q.estado_bocas(viv)[1])
    _click(view, 900, 50)
    assert all(M.done_steps(vmc_pasos.state(doc)).values())

    # la boca con un modelo que no cubre: FUERA DE RANGO y aviso
    bs[0].Modelo = "BDOP 125"
    assert bs[0].Estado.startswith("FUERA DE RANGO") and "no cubre" in Q.estado_bocas(viv)[2][0]
    bs[0].Modelo = "BDOP 80"

    # si cambian los recintos, las bocas toman el caudal nuevo al volver a pulsar «Bocas»
    est = next(o for o in vmc.recintos(doc, viv) if o.Label == "Salón-comedor A")
    vmc.apply_data(doc, viv, -1, [(est, est.Label, "dormitorio", 2500.0)])
    viv.CaudalesRevisados = vmc.huella(viv)
    Q.start_bocas(doc, view, answers=[])
    new = {n.recinto: n.q_ls for n in E.bocas_necesarias(vmc.caudales(viv))}
    assert all(abs(b.Caudal - new[b.Recinto]) < 1e-9 for b in Q.bocas_de(viv))

    # botones del banco
    for n in ("RedAireVMC_Recuperador", "RedAireVMC_Colectores", "RedAireVMC_Bocas"):
        assert n in vmc_commands.COMMANDS
    assert ("RedAire VMC · Equipos", ["RedAireVMC_Recuperador", "RedAireVMC_Colectores",
                                      "RedAireVMC_Bocas"]) in vmc_commands.TOOLBARS


def test_cuadros(viv, monkeypatch):
    from redaire.gui import vmc, vmc_equipos as Q
    viv.CaudalesRevisados = vmc.huella(viv)
    monkeypatch.setattr(vmc, "_exec", lambda dlg: True)
    assert Q.ask_recuperador(viv) == ("DOMEO 210 FL 3V EU", 0.0, 300.0)
    assert Q.ask_colectores(viv) == 0.0
    falta = Q.ask_bocas(viv)
    assert len(falta) == 5
    html = Q.bocas_html(*Q.estado_bocas(viv))
    assert "BDOP 80" in html and "tabla 4.1" in html and "falta" in html
    monkeypatch.setattr(vmc, "_exec", lambda dlg: False)
    assert Q.ask_recuperador(viv) is None and Q.start_bocas(viv.Document) is None
