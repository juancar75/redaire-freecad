# SPDX-License-Identifier: GPL-3.0-or-later
"""«Sectores de incendio» (gui/sectores_tool.py) con FreeCAD simulado y un sótano inventado."""
import math

import pytest

pytest.importorskip("PySide6")
import test_arq_gui as A  # noqa: E402
from test_arq_gui import params  # noqa: E402,F401
import planos_sinteticos as P  # noqa: E402
from PySide6 import QtWidgets  # noqa: E402


def _abre(tmp_path, copia=False):
    from redaire.gui import sectores_tool as T
    doc, f = A._doc("garaje", "sotano.dxf", tmp_path, P.sotano_sectores(copia))
    for o in T.zonas_de(doc):
        doc.removeObject(o.Name)
    f.AlturaLibre = 2500.0
    return T, doc, f


def _uso(w, clave):
    w.setCurrentIndex(w.valores.index(clave))


def _fila(c, clave):
    """Fila del cuadro de la primera zona con ese uso."""
    return next(x for x in c.filas if x[0].uso == clave)


def _zona(T, doc, uso):
    z = [o for o in T.zonas_de(doc) if o.Uso == T.S.USOS[uso]]
    assert len(z) == 1, [o.Label for o in T.zonas_de(doc)]
    return z[0]


def test_propone_y_pregunta_lo_que_no_sabe(params, tmp_path):  # noqa: F811
    T, doc, f = _abre(tmp_path)
    lec = T.leer(doc, f)
    zs = {z.uso: z for z in T.evalua(lec)}
    assert {"aparcamiento", "trasteros", "vestibulo", "bombas", "extractores", ""} <= set(zs)
    assert zs["aparcamiento"].util_m2 == pytest.approx(800) and len(zs["trasteros"].salas) == 6
    assert lec.datos.bajo_rasante is True and lec.datos.altura_libre_m == 2.5
    assert zs["vestibulo"].util_m2 == pytest.approx(6) and any("confírmalo" in d for d in zs["vestibulo"].dudas)   # solo en MUROS
    for k in ("bombas", "extractores"):
        assert zs[k].clase == "duda" and not zs[k].ei and "dentro del sector" in zs[k].dudas[0]
    assert any("sin rótulo" in d for d in zs[""].dudas)


def test_cuadro_decide_crea_y_se_acuerda(params, tmp_path):  # noqa: F811
    T, doc, f = _abre(tmp_path)
    lec = T.leer(doc, f)
    c = T.Cuadro(doc, lec)
    _uso(c.uso, "vivienda")
    c.evac.setValue(15.0)
    sin = [x for x in c.filas if not x[0].uso]
    for x in sin:                                    # escalera sin rótulo y cuarto sin rótulo
        _uso(x[1], "escalera" if x[0].salas and lec.salas[x[0].salas[0] - 1].bruta == pytest.approx(20) else "grupo")
    _uso(_fila(c, "bombas")[3], (False, 120))
    _uso(_fila(c, "extractores")[3], (True, 0))
    for x in c.filas:
        x[5].setChecked(True)
    txt = T.crear(doc, lec)
    assert T.S.AVISO in txt and "ForjadoSectoriza" in txt
    g, b, e = (_zona(T, doc, k) for k in ("aparcamiento", "bombas", "extractores"))
    assert g.Clase == "sector" and g.Resistencia == "EI 120" and g.SuperficieUtil == pytest.approx(816) and g.Confirmado
    assert b.Clase == "aparte" and b.Resistencia == "EI 120" and not b.Dudas
    assert e.Clase == "nada" and not e.Resistencia and "dentro de la zona" in e.Motivo
    assert "especialmente protegida" in _zona(T, doc, "escalera").Motivo
    assert not any("confírmalo" in d for o in T.zonas_de(doc) for d in o.Dudas)
    pared = [(w, w[4]) for w in T.sector_walls(doc)]
    assert any("Sala de bombas" in w[0] and r == "EI 120" for w, r in pared)
    assert not any("extractores" in w[0] for w, _r in pared)                 # va dentro del garaje: sin pared EI
    # se vuelve a abrir: nada se pierde y los objetos son los mismos (mismo GlobalId en el IFC)
    antes = {o.Name: o.Label for o in T.zonas_de(doc)}
    l2 = T.leer(doc, f)
    assert {z.uso for z in l2.zonas} == {z.uso for z in lec.zonas}
    c2 = T.Cuadro(doc, l2)
    assert c2.uso.currentText() == "Residencial Vivienda" and _fila(c2, "bombas")[0].ei_tecnico == 120
    assert all(x[5].isChecked() for x in c2.filas)
    T.crear(doc, l2)
    assert {o.Name: o.Label for o in T.zonas_de(doc)} == antes


def test_puerta_a_algo_sin_reconocer_se_pregunta(params, tmp_path, monkeypatch):  # noqa: F811
    T, doc, f = _abre(tmp_path)
    monkeypatch.setattr(T.S, "recupera", lambda *a: [])                     # el vestíbulo no se cierra en los muros
    lec = T.leer(doc, f)
    c = T.Cuadro(doc, lec)
    assert len(c.sin) == 2 and c.pt.rowCount() == 2
    g = next(z for z in T.evalua(lec) if z.uso == "aparcamiento")
    assert any("¿es un vestíbulo" in d for d in g.dudas)
    for w in c.detras:
        _uso(w, "vestibulo")
    g = next(z for z in T.evalua(lec) if z.uso == "aparcamiento")
    assert not any("no reconozco" in d for d in g.dudas)
    T.crear(doc, lec)
    assert all(p.dice == "vestibulo" for p in T.leer(doc, f).puertas if p.sala)


def test_dos_dibujos_en_el_plano(params, tmp_path):  # noqa: F811
    T, doc, f = _abre(tmp_path, copia=True)
    visto = []

    def elige(ops):
        visto.append(ops)
        return max(range(len(ops)), key=lambda i: ops[i][0])                # el de la derecha
    lec = T.leer(doc, f, elige)
    assert lec.dibujos == 2 and len(visto[0]) == 2 and min(s.caja[0] for s in lec.salas) >= 99000
    T.crear(doc, lec)
    l2 = T.leer(doc, f, lambda ops: pytest.fail("ya se había elegido"))
    assert min(s.caja[0] for s in l2.salas) >= 99000
    with pytest.raises(T.Duda):
        for o in T.zonas_de(doc):
            doc.removeObject(o.Name)
        T.leer(doc, f, lambda ops: None)


def test_boton_pasos_dxf_ifc_y_cruces(params, tmp_path):  # noqa: F811
    from redaire.core import guide
    from redaire.gui import bim, commands, fire_tool, guide_panel, plan_extras
    T, doc, f = _abre(tmp_path)
    assert not guide.done_steps(guide_panel.state(doc))["sectores"]
    commands.COMMANDS["RedAire_FireSectors"].Activated()                     # acepta lo propuesto
    zs = T.zonas_de(doc)
    assert zs and guide.done_steps(guide_panel.state(doc))["sectores"]
    assert not [o for o in doc.Objects if o.Name.startswith("Tmp")]
    ex = [e for e in plan_extras.collect(doc) if e.kind == "sector"]
    assert ex and all(e.layer == "RA_SECTORES" and e.at and e.mark for e in ex) and any("EI 120" in e.mark for e in ex)
    d = T.datos_ifc(_zona(T, doc, "aparcamiento"))
    assert d["FireRating"] == "EI 120" and d["ClaseIncendio"] == "sector" and d["Estado"].startswith("Propuesta")
    assert d["SectorIncendio"] == "Aparcamiento"
    hechos = {"elementos": 0, "avisos": []}
    bim._garage_bim(doc, hechos)
    assert hechos["elementos"] >= len(zs) and not hechos["avisos"]
    # un conducto que entra del garaje a la sala de bombas y otro que no sale del garaje
    notas = []
    walls, slabs = fire_tool.find_walls(doc, notas)
    z = float(f.Cota) + 2000.0
    cs = fire_tool.fire.sin_repetir(fire_tool.fire.crossings(
        [("A", ("r", "a"), (30000, 8000, z), (42000, 8000, z), "rectangular", 400, 300, "400x300"),
         ("B", ("r", "b"), (1000, 8000, z), (30000, 8000, z), "rectangular", 400, 300, "400x300")], walls, slabs))
    assert [c.duct for c in cs] == ["A"] and cs[0].rating == "EI 120" and cs[0].point[0] == pytest.approx(40200, abs=250)
    assert any("no deja reconocer" in n for n in notas)


def test_tuberias_en_los_sectores():
    from redaire.core import fire
    w = [("pared", [(0, 0), (0, 10)], 0, 3000, "EI 120"), ("pared", [(200, 0), (200, 10)], 0, 3000, "EI 120")]
    w = [(n, [(x, -5000) if y == 0 else (x, 5000) for x, y in pl], a, b, r) for n, pl, a, b, r in w]
    cs = fire.pipe_crossings([("gorda", [(-1000, 0, 100), (1000, 0, 100)], 90.0), ("fina", [(-1000, 0, 100), (1000, 0, 100)], 16.0)],
                             w, [])
    assert [(c.pipe, c.exenta) for c in cs] == [("gorda", False), ("fina", True)]       # las dos caras del muro, un paso
    assert cs[0].area_cm2 == pytest.approx(math.pi * 4.5 ** 2)


def test_la_rueda_no_cambia_un_uso(params, tmp_path):  # noqa: F811
    T, doc, f = _abre(tmp_path)
    c = T.Cuadro(doc, T.leer(doc, f))
    assert isinstance(c.tab.cellWidget(0, 1), QtWidgets.QComboBox) and c.tab.cellWidget(0, 1).wheelEvent.__name__ == "<lambda>"


def test_unidades_mal_puestas_se_dicen(params, tmp_path):  # noqa: F811
    from redaire.gui import floors
    T, doc, f = _abre(tmp_path)
    (tmp_path / "chico.dxf").write_text(P.make(P.poly("MUROS", [(0, 0), (40, 0), (40, 20), (0, 20)])))
    floors.load_plan(f, str(tmp_path / "chico.dxf"), "mm")
    with pytest.raises(T.Duda, match="unidades"):
        T.leer(doc, f)
