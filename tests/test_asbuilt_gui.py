# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente «As-built de garaje» (gui/asbuilt_tool.py) con FreeCAD simulado y un núcleo de mentira: el núcleo de
verdad (core/asbuilt.py) tiene sus propias pruebas; aquí, la interfaz: capas guardadas en la planta, red de RedAire
con medidas bloqueadas y rejillas con su caudal, alinear, medición y Pasos."""
import os
import sys
import types
from collections import Counter

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))

from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from test_arq_gui import _doc, params  # noqa: E402,F401
import planos_sinteticos as P  # noqa: E402

T = types.SimpleNamespace


def fake_core(escala=1.0):
    """Lo que devuelve core.asbuilt (campos acordados): un tronco de extracción en L con dos rejillas."""
    ab = T(tramos=[T(id="T1", sistema="extraccion", eje=[(0, 0), (10000, 0)], ancho_mm=950, alto_mm=350,
                     caudal_m3h=10740.0, etiqueta="1", conecta=([], ["T2"])),
                   T(id="T2", sistema="extraccion", eje=[(10000, 0), (10000, 8000)], ancho_mm=600, alto_mm=0,
                     caudal_m3h=None, etiqueta="", conecta=(["T1"], []))],
           rejillas=[T(id="R1", sistema="extraccion", pos=(5000, 0), medida="1000x300", caudal_m3h=1193.32,
                       nombre="RR-03", tramo="T1"),
                     T(id="R2", sistema="extraccion", pos=(10000, 6000), medida="", caudal_m3h=None, nombre="RR-04",
                       tramo="T2")],
           equipos=[], escala=escala, avisos=["etiqueta suelta en (3, 4)"])
    m = {"m2_rect": 26.0, "ml_circ": 8.0, "rejillas": Counter({("1000x300", "extraccion"): 1, ("", "extraccion"): 1}),
         "avisos": ["T2 sin caudal"]}
    calls = {}

    def read(d, roles, window=None, **kw):
        calls["read"] = (roles, window, kw)
        return ab
    return types.SimpleNamespace(guess_layers=lambda d: {"extraccion": ["CONDUCTOS_DE_EXTRACCION"],
                                                         "etiquetas": ["ETIQUETAS"]},
                                 read=read, measure=lambda a: m, calls=calls)


@pytest.fixture
def asb(params, tmp_path, monkeypatch):
    from redaire.gui import ambientes, asbuilt_tool
    doc, f = _doc("garaje", "garaje.dxf", tmp_path, P.garaje())
    ambientes.apply(doc, "asbuilt_garaje")
    fc = fake_core()
    monkeypatch.setattr(asbuilt_tool, "core", lambda: fc)
    msgs = []
    monkeypatch.setattr(asbuilt_tool, "_msg", lambda t, x, c, w=False: msgs.append(x))
    return doc, f, fc, msgs


def test_ambiente_barras_y_pasos(asb):
    from redaire.core import guide
    from redaire.gui import ambientes, commands, guide_panel, toolbars
    doc, f, fc, msgs = asb
    assert ambientes.current(doc) == "asbuilt_garaje" and ambientes.is_garage(doc)
    assert hasattr(f, "Plazas")                               # la planta lleva los datos del garaje
    for c in ("RedAire_AsBuiltLayers", "RedAire_AsBuiltBuild", "RedAire_AsBuiltAlign", "RedAire_AsBuiltMeasure",
              "RedAire_GarageCheck", "RedAire_GarageCFD", "RedAire_GarageSetup"):
        assert commands.COMMANDS[c].IsActive(), c
    bars = [c for _, cs in toolbars.BY_AMBIENTE["asbuilt_garaje"] for c in cs]
    assert "RedAire_GarageCFD" in bars and "RedAire_GarageCheck" in bars and "RedAire_LockSize" in bars
    keys = [s.key for s in guide.steps_for("asbuilt_garaje")]
    assert keys.index("asbuilt_capas") < keys.index("asbuilt_red") < keys.index("equipo") < keys.index("calcular") \
        < keys.index("revisar") and "cfd" in keys
    st = guide_panel.state(doc)
    assert guide.next_step(st, "asbuilt_garaje").key == "datos"


def test_capas_reconstruir_alinear_y_medir(asb, monkeypatch):
    from redaire.core import guide
    from redaire.gui import asbuilt_tool as A, guide_panel, objects
    doc, f, fc, msgs = asb
    msg = A.save_layers(doc, f, {"extraccion": ["CONDUCTOS_DE_EXTRACCION"], "etiquetas": ["ETIQUETAS"]},
                        (-1000.0, -1000.0, 50000.0, 30000.0), 3100.0)
    assert "Reconstruir" in msg and A.saved_layers(f)["extraccion"] == ["CONDUCTOS_DE_EXTRACCION"]
    assert A.saved_window(f) == (-1000.0, -1000.0, 50000.0, 30000.0) and f.AlturaInstalacion == 3100.0
    assert A.floors_ready(doc) == [f]
    assert guide_panel.state(doc)["asbuilt_capas"]
    monkeypatch.setattr(A, "ask_scale", lambda floor, ab, parent=None: 1.0)
    lines, avisos = A.build(doc)
    assert fc.calls["read"][1] == (-1000.0, -1000.0, 50000.0, 30000.0)
    assert lines == [f"{f.Label}: 2 tramo(s) y 2 rejilla(s)"]
    assert any("RR-04" in a and "sin caudal" in a for a in avisos) and any("etiqueta suelta" in a for a in avisos)
    tramos = [o for o in doc.Objects if A.is_asbuilt(o) == "tramo"]
    assert len(tramos) == 2 and all(objects.line_system(o) == "extraccion" for o in tramos)
    t1 = next(o for o in tramos if o.RedAireAsBuiltId == "T1")
    assert objects.line_size_rule(t1) == {"forma": "rectangular", "ancho": 950.0, "alto": 350.0, "diametro": 0.0}
    t2 = next(o for o in tramos if o.RedAireAsBuiltId == "T2")
    assert objects.line_size_rule(t2)["forma"] == "circular" and objects.line_size_rule(t2)["diametro"] == 600.0
    zs = {round(v.Point.z) for v in t1.Shape.Vertexes}
    assert zs == {round(f.Cota + 3100.0)}
    rej = [o for o in doc.Objects if A.is_asbuilt(o) == "rejilla"]
    assert sorted(o.Caudal for o in rej) == [0.0, 1193.32] and {o.RedAireAsBuiltNombre for o in rej} == {"RR-03", "RR-04"}
    assert guide.done_steps(guide_panel.state(doc))["asbuilt_red"]
    A.build(doc)                                           # otra vez: rehace, no duplica
    assert len([o for o in doc.Objects if A.is_asbuilt(o) == "tramo"]) == 2
    # alinear: todo lo reconstruido se mueve junto
    before = t1.Shape.BoundBox.XMin if hasattr(t1.Shape, "BoundBox") else None
    t1 = next(o for o in doc.Objects if A.is_asbuilt(o) == "tramo")
    n = A.move_all(doc, A.movable(doc), (0, 0), (100000, 0))
    assert n >= 4 and t1.Placement.Base.x == pytest.approx(100000)
    del before
    # medición
    rows = A.measure_rows(doc)
    txt = A.measure_text(rows)
    assert "26.00 m² de chapa" in txt and "8.00 m de conducto circular" in txt and "1 × 1000x300" in txt
    assert "⚠ T2 sin caudal" in txt
    csv = A.measure_csv(rows)
    assert "Chapa de conducto rectangular (UNE 100716);m2;26,00" in csv and "Rejilla 1000x300 · extraccion;ud;1" in csv


def test_escala_y_sin_capas(asb, monkeypatch):
    from redaire.gui import asbuilt_tool as A
    doc, f, fc, msgs = asb
    assert A.build(doc) is None and "Capas de la instalación" in msgs[-1]
    A.save_layers(doc, f, {"extraccion": ["X"]}, None, None)
    ab = fc.read(None, {})
    ab.escala = 2.0
    asked = []
    monkeypatch.setattr(QtWidgets.QInputDialog, "getDouble",
                        staticmethod(lambda *a, **k: (asked.append(a[2]), (2.0, True))[1]))
    assert A.ask_scale(f, ab) == 2.0 and "×2" in asked[0]
    # a escala ×2, la red se dibuja a tamaño real: 10 m de tramo siguen siendo 10 m en el modelo
    to = A.placer(f, ab)
    (x0, y0), (x1, y1) = to(0, 0), to(10000, 0)
    assert abs(x1 - x0) == pytest.approx(10000) and y1 == pytest.approx(y0)
    (bx, by), = __import__("redaire.gui.arq_tool", fromlist=["to_model"]).to_model(f, [(0, 0)])
    assert (x0, y0) == pytest.approx((bx, by))


def test_trozos_sin_unir():
    from types import SimpleNamespace as N
    from redaire.gui import asbuilt_tool as T
    tr = [N(id="T1", sistema="extraccion", conecta=([], ["T2"])), N(id="T2", sistema="extraccion", conecta=(["T1"], [])),
          N(id="T3", sistema="extraccion", conecta=([], [])), N(id="T4", sistema="impulsion", conecta=([], []))]
    rj = [N(sistema="extraccion", tramo="T1", caudal_m3h=1000.0), N(sistema="extraccion", tramo="T2", caudal_m3h=500.0),
          N(sistema="extraccion", tramo="T3", caudal_m3h=700.0)]
    ab = N(tramos=tr, rejillas=rj)
    ps = T.pieces(ab, "extraccion")
    assert [(p[0], p[1], p[2]) for p in ps] == [(["T1", "T2"], 2, 1500.0), (["T3"], 1, 700.0)]
    txt = T.pieces_text(ab)
    assert len(txt) == 1 and "2 trozos" in txt[0] and "1500 m³/h" in txt[0]


def test_rejilla_abajo_en_la_chapa():
    from types import SimpleNamespace as N
    from redaire.core import termgeo
    sec = N(shape="rectangular", a=600.0, b=250.0)
    g = termgeo._bottom_grille("R1", "1000x300", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), sec)
    assert g is not None and g.mount == "abajo"
    zs = [p.origin[2] for p in g.prims]
    # por fuera de la cara de abajo (alto 250): la cara vista 30 mm por debajo y la trasera sobre la chapa
    assert all(abs(z - (-125.0 - termgeo.REPR_FONDO)) < 1e-6 for z in zs)
    assert all(p.params[2] == -termgeo.REPR_FONDO for p in g.prims[:4])


def _te_frontal(shape):
    from redaire.core import geom3d
    from redaire.core.data import load_config
    from redaire.core.model import Network, Settings
    st = Settings()
    st.shape = shape
    net = Network.from_lines([((0, 5000, 0), (0, 0, 0)), ((0, 0, 0), (-4000, 0, 0)), ((0, 0, 0), (4000, 0, 0))], st)
    net.add_terminal((-4000, 0, 0), 1000.0)
    net.add_terminal((4000, 0, 0), 1000.0)
    net.set_source((0, 5000, 0))
    from redaire.core.solver import solve
    res = solve(net)
    return net, res, geom3d.plan(net, res, load_config())


def test_te_sin_paso_recto_cubre_los_ramales():
    """Circular: tronco que llega de frente y se abre a izquierda y derecha: el cuerpo de la te cubre la boca
    entera de los ramales (antes acababa en su eje y dejaba un hueco)."""
    net, res, g = _te_frontal("circular")
    body = next(f for f in g.fittings if f.kind == "derivacion")
    half_branch = max(s.section.a for sid, s in res.segments.items()
                      if abs(net.nodes[s.n_to].xyz[1]) < 1 and abs(net.nodes[s.n_from].xyz[1]) < 1) / 2
    assert min(body.start[1], body.end[1]) <= -half_branch + 1e-6


def test_bifurcacion_rectangular_con_codos_une():
    """Rectangular: cada ramal sale del tronco con un codo de 90° (UNE 100716 3.9), sin caja; el tronco acaba en
    el plano de entrada de los codos y cada ramal empieza a la salida de su codo."""
    from redaire.core.geom3d import elbow_end
    net, res, g = _te_frontal("rectangular")
    body = next(f for f in g.fittings if f.kind == "derivacion")
    assert len(body.branch_elbows) == 2
    assert abs(body.start[1] - body.end[1]) < 1e-6           # sin cuerpo recto: todo son codos
    for e in body.branch_elbows:
        assert abs(e.angle_deg - 90) < 1e-6
        end = elbow_end(e)
        assert abs(end[1]) < 1e-6                             # sale en el eje de los ramales
    starts = sorted(abs(pt[0]) for _, pt in body.branch_starts)
    ends = sorted(abs(elbow_end(e)[0]) for e in body.branch_elbows)
    assert all(abs(a - b) < 1e-6 for a, b in zip(starts, ends))


def test_bifurcacion_doble_se_mide_como_dos_codos():
    """UNE 100716 3.10 (fig. 9): tronco que se abre a los dos lados = dos codos de 90°, sin tramo de tronco."""
    import math
    from redaire.core.une_en1506 import rect_elbow_center_radius_mm
    net, res, _ = _te_frontal("rectangular")
    b = [p for p in res.une.pieces if p.kind == "bifurcacion doble"]
    assert len(b) == 1 and "3.10" in b[0].note
    exp = 0.0
    for f in res.fittings.values():
        if f.kind == "derivacion" and f.path == "ramal":
            br = res.segments[f.seg_out].section
            rc = rect_elbow_center_radius_mm(br.a, 1.0) / 1000
            exp += br.perimeter_m * (math.pi / 2 * (rc + br.a / 2000) + 0.024)
    assert b[0].s_formula == pytest.approx(exp)
