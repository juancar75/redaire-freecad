# SPDX-License-Identifier: GPL-3.0-or-later
"""Memoria de cálculo: que esté todo, que no diga que cumple lo que no cumple y que el IFC diga lo mismo."""
import copy
import csv

import pytest

import planos_sinteticos as ps
import suelo_ayuda as ayuda
from redagua.core import generador as gn
from redagua.core import memoria as me
from redagua.core import suelo_auto as auto
from redagua.core import suelo_inventario as iv
from redagua.core import suelo_medicion as med
from redaire.core import pdf_out, pdf_vec
from test_generador import SITIO


@pytest.fixture(scope="module")
def casa(tmp_path_factory):
    _, p = ayuda.propuesta(ps.casa_grande(), ps.CARGAS_CASA, tmp_path_factory.mktemp("m") / "cargas.csv")
    vs = ayuda.inventarios(auto.ajusta(p, med.catalogo("Uponor")))
    g = gn.generador(SITIO, vs)
    return vs, g, me.calculos(vs, [g])


def _fila(ms, m, c):
    return next(f for x in ms if x.codigo == m for f in x.filas if f.codigo == c)


def test_cada_calculo_dice_de_donde_sale(casa):
    _, _, ms = casa
    assert len({m.codigo for m in ms}) == len(ms) == 21
    for m in ms:
        assert m.norma and m.apartado and m.metodo and m.filas, m.codigo
        for f in m.filas:
            assert f.exige and f.veredicto in me.COLOR, (m.codigo, f.codigo)
            claves = [me.clave(d) for d in [*f.datos, *f.resultado]]
            assert len(set(claves)) == len(claves) and all(k.isascii() for k in claves), claves


def test_los_codigos_son_los_del_plano_y_no_falta_ningun_circuito_ni_tramo(casa):
    vs, g, ms = casa
    hay = {p.codigo for v in [*vs, g] for p in v.piezas}
    dichos = {c for c, _, _ in me.por_pieza(ms)}
    assert dichos <= hay
    for m in ("MC01", "MC02", "MC04", "MC05", "MC06", "MC07"):
        assert [f.codigo for x in ms if x.codigo == m for f in x.filas] == [p.codigo for v in vs for p in v.de(iv.TUBO)]
    assert {p.codigo for p in g.piezas if p.clase in ("tuberia", "aislante", "vaso", "deposito", "bomba", "seguridad", "interior")} <= dichos
    assert {p.codigo for v in vs for p in v.piezas if p.tipo in ("caudalimetro", iv.JUNTA)} <= dichos


def test_los_veredictos_salen_del_calculo(casa):
    vs, g, ms = casa
    for v in vs:
        for p in v.de(iv.TUBO):
            c = p.rel["calculo"]
            assert (_fila(ms, "MC01", p.codigo).veredicto == me.CUMPLE) == (not c.falta_W)
            assert (_fila(ms, "MC04", p.codigo).veredicto == me.CUMPLE) == (c.dp_mbar <= 250)
    assert _fila(ms, "MC20", "VS1").veredicto == me.PENDIENTE == _fila(ms, "MC17", "TE1.94").veredicto
    # con otra sonda el depósito no cumple, con una bomba sin altura tampoco, y se dice
    mal = copy.copy(g)
    mal.calculo = {**g.calculo, "deposito": {**g.calculo["deposito"], "cumple": False, "margen_kWh": -1.0}, "disponible_kPa": 5.0}
    ms2 = me.calculos(vs, [mal])
    assert _fila(ms2, "MC12", "DA1").veredicto == me.NO == _fila(ms2, "MC15", "C1").veredicto


def test_otro_modulo_anade_los_suyos(casa):
    vs, _, _ = casa
    v = copy.copy(vs[0])
    v.memoria = [me.Calculo("MC31", "Otro", "Norma", "1", "Así", [], [me.Fila("C1", [], [], "Nada", me.DATO)])]
    assert me.calculos([v])[-1].codigo == "MC31"
    v.memoria = [me.Calculo("MC01", "Otro", "Norma", "1", "Así")]
    with pytest.raises(ValueError, match="repetido"):
        me.calculos([v])


def test_pdf_y_csv(casa, tmp_path):
    _, g, ms = casa
    hs = me.hojas(ms, {"obra": "Casa"}, g.avisos)
    for h in hs:
        for p in h.prims:
            assert all(0 < x < h.width and 0 < y < h.height for x, y in p.pts)
    r = pdf_out.write(hs, str(tmp_path / "m.pdf"), "Memoria")
    assert pdf_vec.page_count(r) == len(hs) > 5
    with open(me.escribe_csv(ms, str(tmp_path / "m.csv")), encoding="utf-8-sig") as fh:
        fs = list(csv.reader(fh, delimiter=";"))
    assert len(fs) == 1 + sum(len(m.filas) for m in ms) and tuple(fs[0]) == me.CAB


def test_el_ifc_lleva_cada_calculo(casa, tmp_path):
    ifc = pytest.importorskip("ifcopenshell")
    import ifcopenshell.util.element as ue
    from redagua import ifc_suelo
    vs, g, ms = casa
    r = str(tmp_path / "m.ifc")
    ifc_suelo.escribir(r, vs, {"memoria": "memoria_de_calculo.pdf"}, [g])
    assert ifc_suelo.comprobar(r, [*vs, g]) == []
    f = ifc.open(r)
    por = {e.Tag: e for e in f.by_type("IfcElement")}
    for c, m, x in me.por_pieza(ms):
        q = ue.get_psets(por[c])["RedAgua_" + m.codigo]
        assert (q["Norma"], q["Apartado"], q["Veredicto"], q["Exigencia"]) == (m.norma, m.apartado, x.veredicto, x.exige)
    assert f.by_type("IfcDocumentInformation")[0].Location == "memoria_de_calculo.pdf"
    # si un cálculo del IFC no es el de ahora, se avisa
    p = next(p for p in f.by_type("IfcPropertySet") if p.Name == "RedAgua_MC19")
    next(x for x in p.HasProperties if x.Name == "Veredicto").NominalValue = f.create_entity("IfcLabel", "NO CUMPLE")
    f.write(r)
    assert any("MC19" in x for x in ifc_suelo.comprobar(r, [*vs, g]))


def test_cada_pieza_lleva_su_gubimclass(casa, tmp_path):
    from redagua.core import clasificacion as gub
    from redaire.core import gubimclass as gbc
    vs, g, _ = casa
    cod = {p.codigo: gub.codigo(p, v.piezas) for v in [*vs, g] for p in v.piezas}
    assert all(c in gbc.TITLES for c, _ in cod.values()), [k for k, c in cod.items() if not c[0]]
    for k, c in {"C1.01": "50.30.50.30", "BC1": "50.30.10.20", "UI1": "50.30.10.30", "DA1": "50.10.10.30", "TG1.I01": "50.30.30.20", "TG1.C01": "50.10.20.30", "AI1.C01": "50.10.20.30",
                 "VC1": "50.30.20.60", "VC6": "50.10.20.10", "BA1": "50.30.20.10", "WB1": "50.30.60.10", "WB4": "50.60.30.60", "GL1": "50.30.20.60"}.items():
        assert cod[k][0] == c, k
    assert not cod["BC1"][1] and cod["VE2"][1] and cod["BR1"][1]     # lo que no tiene entrada exacta lo dice
    ifc = pytest.importorskip("ifcopenshell")
    from redagua import ifc_suelo
    r = str(tmp_path / "c.ifc")
    ifc_suelo.escribir(r, vs, {}, [g])
    f = ifc.open(r)
    c, = f.by_type("IfcClassification")
    assert (c.Name, c.Edition) == ("GuBIMClass", "1.2")
    assert sum(len(x.RelatedObjects) for x in f.by_type("IfcRelAssociatesClassification")) == len(f.by_type("IfcElement")) == len(cod)
    x = f.by_type("IfcRelAssociatesClassification")[0]
    x.RelatedObjects = x.RelatedObjects[1:]
    f.write(r)
    assert any("GuBIMClass" in a for a in ifc_suelo.comprobar(r, [*vs, g]))
