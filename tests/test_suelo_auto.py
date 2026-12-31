# SPDX-License-Identifier: GPL-3.0-or-later
"""Del plano y las cargas a la propuesta de suelo radiante y sus planos (redagua/core/suelo_auto.py y suelo_plano.py)."""
import zipfile

import pytest

import planos_sinteticos as ps
from redagua.core import suelo_auto as auto
from redagua.core import suelo_calculo as calc
from redagua.core import suelo_plano as plano
from redagua.core import suelo_trazado as tz
from redaire.core import arq, dxf


def leidas():
    d = dxf.parse(ps.piso_suelo().encode())
    return auto.leer(d, arq.roles_dict(arq.classify_layers(d)))


@pytest.fixture(scope="module")
def propuesta(tmp_path_factory):
    f = tmp_path_factory.mktemp("c") / "cargas.csv"
    f.write_text(ps.CARGAS_PISO, encoding="utf-8")
    s = leidas()
    return auto.casa(s, auto.lee_cargas(str(f))), auto.propon(s, 75.0)


def test_lee_salas_muebles_y_puertas():
    s = {x.nombre: x for x in leidas()}
    assert len(s) == 10 and s["COCINA"].muebles and s["BAÑO 1"].muebles
    assert not s["SALON-COMEDOR"].muebles                 # el sofá se mueve: debajo sí va tubo
    assert all(s[n].puertas for n in ("COCINA", "DORMITORIO 1", "BAÑO 2"))


def test_propone_sin_preguntar_de_mas(propuesta):
    dudas, p = propuesta
    assert not dudas and not p.dudas and p.colector
    con = {s.nombre for s in p.salas if s.con_suelo}
    assert len(con) == 8 and not con & {"PASILLO", "TERRAZA"}
    assert all(s.paso in (75, 150, 225) for s in p.salas if s.con_suelo)
    assert any("PASILLO" in a and "circuito" in a for a in p.avisos)


def test_pregunta_la_carga_que_falta_y_el_cero_contesta():
    s = leidas()
    for x in s:
        x.carga_W = 500.0 if x.nombre != "DESPACHO" else None
    assert any("DESPACHO" in d for d in auto.propon(s).dudas)
    next(x for x in s if x.nombre == "DESPACHO").carga_W = 0.0
    assert not any("DESPACHO" in d for d in auto.propon(s).dudas)


def test_sin_cargas_no_inventa():
    p = auto.propon(leidas())
    assert p.colector is None and p.dudas


@pytest.mark.parametrize("txt, w", [("Sala;Calefacción (W)\nSalón;1.250\n", 1250), ("Sala;Calefacción (kW)\nSalón;1,25\n", 1250),
                                    ("Local;Refrigeración W;Calefacción W\nSalón;2000;1250\nTotal;2000;1250\n", 1250)])
def test_cargas_en_csv(tmp_path, txt, w):
    f = tmp_path / "c.csv"
    f.write_text(txt, encoding="utf-8")
    cs = auto.lee_cargas(str(f))
    assert [(c.nombre, c.W) for c in cs] == [("Salón", w)]


def test_cargas_en_excel(tmp_path):
    f = tmp_path / "c.xlsx"
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("xl/sharedStrings.xml", f"<sst {ns}><si><t>Sala</t></si><si><t>Calefacción W</t></si><si><t>Cocina</t></si></sst>")
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s">'
                   '<v>1</v></c></row><row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>620</v></c></row></sheetData></worksheet>')
    assert [(c.nombre, c.W) for c in auto.lee_cargas(str(f))] == [("Cocina", 620)]


def test_planos(tmp_path):
    e = tz.circuitos([(0, 0), (4000, 0), (4000, 3000), (0, 3000)], (2000, 0), 150).espirales[0]
    p = [(x, y, 0.0) for x, y in e.puntos]
    r = calc.calcular([calc.Circuito("C1 · Sala", 11, 0, 150, 0, 70, 600)])
    m = len(p) // 2
    d = plano.Dibujo("Colector 1", [(0, 0), (500, 0), (500, 100), (0, 100)],
                     [{"numero": 1, "sala": "Sala", "partes": [[], tz.curvado(p[:m + 1], 80), tz.curvado(p[m:], 80), []],
                       "centro": (2000, 1500)}], [], r)
    h = plano.lamina([d], [[(0, 0), (4000, 0), (4000, 3000), (0, 3000), (0, 0)]])
    assert h.scale <= 50
    pdf, lam = plano.escribe_lamina(h, str(tmp_path / "s"))
    assert open(pdf, "rb").read(5) == b"%PDF-" and dxf.parse(open(lam, "rb").read()).layers["RG_IDA"]
    enc = plano.escribe_dxf([d], str(tmp_path / "e.dxf"), lambda q: (q[0] + 1000, q[1]))
    capas = dxf.parse(open(enc, "rb").read()).layers
    xs = [q[0] for pl in capas["RG_IDA"] + capas["RG_RETORNO"] for q in pl]
    assert min(xs) == pytest.approx(1100, abs=2) and 4700 < max(xs) <= 4901
