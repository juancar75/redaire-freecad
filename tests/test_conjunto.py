# SPDX-License-Identifier: GPL-3.0-or-later
"""Plano conjunto: arquitectura en gris y las instalaciones de todos los bancos encima (core/conjunto.py y gui/conjunto.py)."""
import math
import os
import re
import sys
import types
import zlib

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import conjunto as cj, dxf, pdf_out  # noqa: E402


def sis(clave="a:imp", color=(0.15, 0.4, 0.9), **k):
    return cj.Sistema(clave, "Impulsión", "RedAire", color, "RA_" + clave[2:].upper(), **k)


def capas_dxf(ruta):
    """{capa: color} de la tabla LAYER."""
    s = open(ruta, encoding="cp1252").read().replace("\r", "").split("\n")
    return {s[i + 3]: int(s[i + 7]) for i in range(len(s) - 7) if s[i] == "0" and s[i + 1] == "LAYER" and s[i + 2] == "2"}


ARQ = cj.Arquitectura({"Muros exteriores": [[(0, 0), (12000, 0), (12000, 8000), (0, 8000), (0, 0)]], "muros-exteriores": [[(0, 4000), (12000, 4000)]]},
                      [cj.TextoArq("Salón", 3000, 2000, 250, 0)])


def test_colores_distintos_y_el_elegido_manda():
    ss = [sis("a:1"), sis("a:2"), sis("a:3", (0.9, 0.1, 0.1)), sis("a:4", (0.12, 0.42, 0.88))]
    cj.reparte_colores(ss, {"a:4": (0.15, 0.40, 0.90)})
    assert ss[3].color == (0.15, 0.40, 0.90)                     # el que eligió el técnico no se cambia; los demás se apartan
    for i, a in enumerate(ss):
        assert all(math.dist(a.color, b.color) >= cj.PARECIDO for b in ss[i + 1:])
    assert ss[2].color == (0.9, 0.1, 0.1)


def test_color_de_autocad():
    assert cj.aci((1, 0, 0)) == 10 and cj.aci((0, 0, 1)) == 170 and cj.aci((0.62,) * 3) == 253


def test_lamina_a_escala_con_gris_y_color(tmp_path):
    s = sis(lineas=[[(1000, 1000), (9000, 1000)]], rotulos=[cj.Rotulo("400x250", 5000, 1000)], flechas=[((3000, 1000), (1, 0))])
    h = cj.lamina(ARQ, [s], tono="claro")
    assert h.scale <= 100 and not h.notes
    linea = next(p for p in h.prims if p.layer == "RA_IMP" and p.kind == "line")
    assert math.dist(*linea.pts) == pytest.approx(8000 / h.scale)
    assert h.estilos["RA_ARQ"][1] == (0.76,) * 3 and h.estilos["RA_IMP"][1] == s.color
    orden = [p.layer for p in h.prims]
    assert max(i for i, c in enumerate(orden) if c == "RA_ARQ") < orden.index("RA_IMP")      # la arquitectura, debajo
    ruta = pdf_out.write(h, str(tmp_path / "x.pdf"))
    raw = open(ruta, "rb").read()
    txt = b"".join(zlib.decompress(m) for m in re.findall(rb"stream\n(.*?)\nendstream", raw, re.S))
    assert b"0.760 0.760 0.760 RG" in txt and b"0.150 0.400 0.900 RG" in txt and b"400x250" in txt


def test_escala_fija_que_no_cabe_avisa():
    s = sis(lineas=[[(0, 0), (60000, 0)]])
    h = cj.lamina(cj.Arquitectura(), [s], papel="A3", escala=50)
    assert h.scale == 50 and "no cabe todo" in h.notes[0]


def test_rotulos_que_se_pisan_se_apartan_y_los_que_no_caben_se_cuentan():
    s = sis(lineas=[[(0, 0), (9000, 0)]], rotulos=[cj.Rotulo("400x250", 5000, 0) for _ in range(40)])
    puestos, fuera = cj.coloca_rotulos([s], 250)
    assert 5 < len(puestos) < 40 and fuera == 40 - len(puestos)
    for i, (_, _, a) in enumerate(puestos):
        assert not any(cj._se_pisan(a, b) for _, _, b in puestos[i + 1:])
    assert f"{fuera} rótulo(s)" in " ".join(cj.lamina(cj.Arquitectura(), [s], escala=100).notes)


def test_dxf_en_las_coordenadas_del_plano(tmp_path):
    s = sis(lineas=[[(1000, 1000), (9000, 1000)]], rotulos=[cj.Rotulo("400x250", 5000, 1000)])
    kw = dict(origin=(500000.0, 700000.0), scale=2.0, angle_deg=90.0, offset=(100.0, 0.0))
    ruta = cj.escribe_dxf(str(tmp_path / "x.dxf"), ARQ, [s], lambda q: dxf.unplace_point(q, **kw), 2.0, 90.0, 50, "oscuro")
    c = capas_dxf(ruta)
    arq = [n for n in c if n.startswith("ARQ_")]
    assert len(arq) == 3 and {c[n] for n in arq} == {252}         # dos capas que solo cambian en un signo, y los textos
    assert c["RA_IMP"] == c["RA_IMP_TXT"] == cj.aci(s.color)
    d = dxf.read(ruta)                                            # lo lee el propio lector, en mm
    a, b = d.layers["RA_IMP"][0]
    assert a == pytest.approx(dxf.unplace_point((1000, 1000), **kw), abs=0.01) and math.dist(a, b) == pytest.approx(4000)
    t = next(t for t in d.texts if t.text == "400x250")
    assert t.height == pytest.approx(2.5 * 50 / 2) and t.angle == pytest.approx(-90)
    assert {"Salón", "LEYENDA", "Impulsión"} <= {t.text for t in d.texts}


def test_el_lector_de_dxf_da_el_giro_de_los_textos():
    from test_dxf import ent, make
    d = dxf.parse(make(ent("TEXT", (8, "T"), (10, 0), (20, 0), (40, 200), (1, "PASILLO"), (50, 90)), units=4))
    assert d.texts[0].angle == pytest.approx(90)


# ------------------------------------------------------------------ con FreeCAD simulado
pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))
from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture()
def proyecto(tmp_path, monkeypatch):
    from redaire.gui import bancos, conjunto, floors
    from redaire.gui.demo import build_demo
    from test_dxf import ent, make
    monkeypatch.setattr(conjunto, "colores_elegidos", dict)
    doc = build_demo()
    f = floors.make_floor(doc, "Planta baja")
    plano = tmp_path / "plano.dxf"
    plano.write_text(make(ent("LINE", (8, "MUROS"), (10, -2000), (20, -2000), (11, 20000), (21, -2000))
                          + ent("LINE", (8, "MOBILIARIO"), (10, 0), (20, 0), (11, 1000), (21, 0))
                          + ent("TEXT", (8, "MUROS"), (10, 0), (20, 0), (40, 250), (1, "OFICINA")), units=4))
    floors.import_plan(f, str(plano), layers=["MUROS"])
    tubo = doc.addObject("Part::Feature", "Tubo")
    bancos.marcar(tubo, "RedAgua")
    return doc, f, plano


def agua(monkeypatch, hace):
    m = types.ModuleType("redagua.gui.conjunto")
    m.sistemas = hace
    monkeypatch.setitem(sys.modules, "redagua.gui.conjunto", m)
    if "redagua.gui" not in sys.modules:
        p = types.ModuleType("redagua.gui")
        p.__path__ = []
        monkeypatch.setitem(sys.modules, "redagua.gui", p)


def test_aire_y_agua_en_el_mismo_plano(proyecto, tmp_path, monkeypatch):
    from redaire.gui import conjunto
    doc, f, plano = proyecto
    antes = plano.read_bytes()
    agua(monkeypatch, lambda d, planta_de: {planta_de(0.0): [cj.Sistema("RedAgua:ida", "Ida", "RedAgua", (0.8, 0.1, 0.1), "RG_IDA", [[(0, 0), (5000, 0)]])]})
    rec = conjunto.recoge(doc)
    claves = [s.clave for s in rec[0]["Planta baja"]]
    assert "RedAire:impulsion" in claves and claves[-1] == "RedAgua:ida"
    rutas, avisos = conjunto.exporta(doc, str(tmp_path), rec)
    assert [r.rsplit(".", 1)[1] for r in rutas] == ["dxf", "pdf"] and all(os.path.getsize(r) > 500 for r in rutas)
    c = capas_dxf(rutas[0])
    assert {"ARQ_MUROS", "RA_IMPULSION", "RG_IDA"} <= set(c) and "ARQ_MOBILIARIO" not in c     # solo las capas que se ven
    assert c["ARQ_MUROS"] == 253 and any(t.text == "OFICINA" for t in dxf.read(rutas[0]).texts)
    assert plano.read_bytes() == antes
    solo, _ = conjunto.exporta(doc, str(tmp_path / "b"), rec, claves={"RedAgua:ida"}, formatos=["dxf"])
    assert "RA_IMPULSION" not in capas_dxf(solo[0])


def test_si_falla_el_otro_banco_se_dice(proyecto, monkeypatch):
    from redaire.gui import conjunto
    doc, *_ = proyecto

    def rompe(d, p):
        raise ValueError("sin colector")
    agua(monkeypatch, rompe)
    assert any("un solo color: sin colector" in a for a in conjunto.recoge(doc)[1])


def test_sin_el_archivo_usa_la_plantilla_o_lo_dice(proyecto, tmp_path):
    from redaire.gui import conjunto, floors
    doc, f, plano = proyecto
    plano.unlink()
    a = conjunto.arquitectura(f)
    assert a.avisos and ("plantilla del modelo" in a.avisos[0] or "sin plano" in a.avisos[0])
    vacia = floors.make_floor(doc, "Planta 1", 3000.0)
    assert "sin plano de arquitectura" in conjunto.arquitectura(vacia).avisos[0]


def test_cuadro(proyecto, monkeypatch, tmp_path):
    from redaire.gui import conjunto
    doc, *_ = proyecto
    d = conjunto.Cuadro(doc, conjunto.recoge(doc))
    e = d.eleccion()
    assert e["plantas"] == ["Planta baja"] and "RedAire:impulsion" in e["claves"] and e["tono"] in cj.TONOS and e["formatos"] == ["dxf", "pdf"]
    guardado = {}
    monkeypatch.setattr(conjunto, "guarda_color", guardado.__setitem__)
    from PySide6 import QtGui
    monkeypatch.setattr(QtWidgets.QColorDialog, "getColor", staticmethod(lambda *a, **k: QtGui.QColor(10, 200, 30)))
    d.cambia_color("RedAire:impulsion")
    s = next(s for s in d.por_planta["Planta baja"] if s.clave == "RedAire:impulsion")
    assert s.color[1] == pytest.approx(200 / 255, abs=0.01) and "RedAire:impulsion" in guardado
