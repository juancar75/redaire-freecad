# SPDX-License-Identifier: GPL-3.0-or-later
"""Todo identificado: cada circuito, termostato y puerto, con su zona y su colector, igual en plano, DXF, medición, BC3 e IFC."""
import copy
import re

import pytest

import planos_sinteticos as ps
import suelo_ayuda as ayuda
from redagua.core import suelo_auto as auto
from redagua.core import suelo_calculo as calc
from redagua.core import suelo_inventario as iv
from redagua.core import suelo_medicion as med
from redagua.core import suelo_plano as plano
from redagua.core import suelo_regulacion as reg
from redagua.core import suelo_trazado as tz
from redaire.core import dxf


@pytest.fixture(scope="module")
def casa(tmp_path_factory):
    """(propuesta, líneas del plano, inventarios) de la vivienda grande: dos colectores."""
    d, p = ayuda.propuesta(ps.casa_grande(), ps.CARGAS_CASA, tmp_path_factory.mktemp("c") / "cargas.csv")
    p = auto.ajusta(p, med.catalogo("Uponor"))
    return p, [x for pls in d.layers.values() for x in pls], ayuda.inventarios(p)


@pytest.fixture(scope="module")
def vs(casa):
    return casa[2]


def test_cada_circuito_sabe_su_zona_y_su_colector(vs):
    assert [v.codigo for v in vs] == ["C1", "C2"] and iv.revisa(vs) == []
    tubos = [p for v in vs for p in v.de(iv.TUBO)]
    assert len({p.codigo for p in tubos}) == len(tubos) == 18
    salon = next(z for v in vs for z in v.zonas if z.sala == "Salón")
    suyos = [p for p in tubos if p.codigo in salon.circuitos]
    assert [p.datos["Parte"] for p in suyos] == ["1/5", "2/5", "3/5", "4/5", "5/5"]
    assert all(p.zona == salon.codigo and p.codigo.startswith(p.colector + ".") and salon.sala in p.nombre for p in suyos)
    assert salon.termostato and len(salon.cabezales) == 5


def test_mas_circuitos_por_criterio_del_fabricante_y_no_de_la_norma(casa, vs):
    a = next(x for x in casa[0].avisos if "Uponor diseña" in x)
    assert "5 circuitos en vez de 4" in a and "no de la norma" in a
    cs = [c for v in vs for c in v.resultado.circuitos]
    assert max(c.dp_mbar for c in cs) <= calc.dp_diseno(med.catalogo("Uponor")) == 250
    c = copy.copy(cs[0])
    c.dp_mbar = 288.0
    assert "criterio de diseño del fabricante" in calc.sobre_diseno([c], med.catalogo("Uponor"))[0]
    assert calc.sobre_diseno([c], med.catalogo("Orkli")) == [] and auto.ajusta(casa[0], med.catalogo("Orkli")) is casa[0]


def test_bornes_y_modulo_de_la_caja(vs):
    cat = med.catalogo("Uponor")
    base = cat["caja"]["bornes"]
    assert reg.reparte_bornes([(1, 1), (2, 5), (3, 2)], base) == {1: ["03"], 2: ["01a", "01b", "02a", "02b", "04"], 3: ["05", "06"]}
    assert reg.reparte_bornes([(i, 1) for i in range(1, 8)], base) is None            # un canal doble no se parte entre dos salas
    assert not reg.con_modulo([(1, 4), (2, 2), (3, 1)], cat["caja"], cat["modulo"])
    assert reg.con_modulo([(1, 5), (2, 4)], cat["caja"], cat["modulo"])
    for v in vs:
        m, n = v.de(iv.MODULO)[0], v.codigo[1:]
        assert m.codigo == "MX" + n and m.datos["Referencia"] == "1093134" and m.medicion == 1
        q = {p.codigo: p for x in v.piezas for p in x.puertos}
        assert q[f"CX{n}.M"].conecta == f"MX{n}.E" and sum(bool(p.conecta) for p in m.puertos) == 2
        for z in v.zonas:
            assert [q[b].conecta for b in z.bornes] == [a + "/X" for a in z.cabezales]
        assert any("lleva el módulo" in a for a in v.avisos) and not any("hace falta otra caja" in a for a in v.avisos)
        assert any(x.tipo == iv.MODULO and x.referencia == "1093134" for x in v.materiales)


def test_una_sola_impulsion_para_los_dos_colectores(vs):
    a, b = (v.resultado for v in vs)
    assert a.impulsion == b.impulsion and a.manda == b.manda                            # la fija el que más pide


def test_la_perdida_sale_de_las_tablas_del_fabricante(vs):
    cat = med.catalogo("Uponor")
    k = calc.del_catalogo(cat)
    assert calc.perdida_de_curva(k["curva_tubo"], 100, 45) == pytest.approx(0.95)
    assert calc.perdida_de_curva(k["curva_tubo"], 10, 45) is None                      # fuera de la gráfica
    for m in (60, 100, 200, 300):                                                      # contraste con Colebrook, 12 mm interiores
        assert calc.perdida_de_curva(k["curva_tubo"], m, 45) == pytest.approx(calc.perdida_mbar(m, 1, 12, 45)[0], rel=0.06)
    r = vs[0].resultado
    c = max(r.circuitos, key=lambda x: x.dp_total_mbar)
    q = c.caudal_kg_h / 1000
    assert c.dp_colector_mbar == pytest.approx(1000 * ((q / 1.1) ** 2 + (q / 2.5) ** 2))
    assert c.ajuste_mbar == 0 and r.dp_mbar == c.dp_total_mbar and "Uponor" in r.fuente_dp and r.con_colector
    assert "no incluye" in calc.calcular([calc.Circuito("x", 10, 0, 150, 0, 70, 500)]).aviso_dp


def test_colector_con_las_medidas_del_fabricante(vs):
    q = {x.codigo: x.pos for x in vs[0].pieza("C1").puertos}
    assert q["C1.RG"][2] - q["C1.IG"][2] == pytest.approx(225)                         # el retorno va arriba en el Vario M
    assert "fabricante" in vs[0].pieza("C1").datos["Medidas"]


def test_puertos_unidos_y_libres(casa, vs):
    c = vs[0].pieza("C1")
    q = {x.codigo: x for x in c.puertos}
    assert q["C1.I01"].conecta == "C1.01/I" and q["C1.R01"].conecta == "C1.01/R"
    assert (q["C1.I01"].sentido, q["C1.R01"].sentido) == (iv.SALIDA, iv.ENTRADA)       # el agua sale por la ida y vuelve por el retorno
    assert not [x for x in q.values() if x.estado == iv.LIBRE]
    con = ayuda.inventarios(casa[0], reserva=1)[0]
    n = con.pieza("C1").datos["Salidas"]
    libres = {k for k, e in iv.sin_conectar([con]) if e == iv.LIBRE}
    assert {f"C1.I{n:02d}", f"C1.R{n:02d}"} <= libres and any("Puertos libres" in a for a in con.avisos)


def test_revisa_ve_un_puerto_mal_unido(vs):
    malo = copy.deepcopy(vs[0])
    malo.pieza("C1").puertos[0].conecta = "C1.99/I"
    malo.piezas.append(malo.piezas[-1])
    f = iv.revisa([malo])
    assert any("C1.99/I" in x for x in f) and any("repetido" in x for x in f)


def test_termostatos_y_cable(casa, vs):
    for v in vs:
        for z in v.zonas:
            t, w = v.pieza(z.termostato), v.pieza(z.cable)
            lado = min(tz._dist_seg(t.geo["pos"][:2], a, b) for a, b in tz._lados(z.contorno))
            assert lado < 1 and not any(tz.dentro(t.geo["pos"][:2], m) for m in z.muebles)
            assert w.medicion == pytest.approx(tz.largo(w.geo["ruta"]) / 1000, abs=0.006)
            assert w.puertos[1].conecta == f"CX{v.codigo[1:]}.T{z.n:02d}"
    radio = ayuda.inventarios(casa[0], conexion=reg.RADIO)[0]
    assert not radio.de(iv.CABLE) and radio.de(iv.TERMOSTATO) and iv.revisa([radio]) == []


def test_avisa_si_no_cabe_en_la_caja():
    caja = {"canales": 6, "cabezales": 8, "cabezales_canal": None}
    assert reg.avisos([("CX1.01", "Salón", 4)], caja) == []
    a = reg.avisos([(f"CX1.{i:02d}", "Sala", 2) for i in range(1, 8)], caja)
    assert "7 canales" in a[0] and "14 cabezales" in a[1]
    assert "su módulo" in reg.avisos([("CX1.01", "Salón", 15)], caja, {"canales": 6, "cabezales": 6})[0]
    assert "compruébalo con el fabricante" in reg.avisos([("CX1.01", "Salón", 4)], {})[0]


def test_medicion_y_bc3_suman_lo_mismo_que_las_piezas(vs, tmp_path):
    obras = [(v.codigo, v.materiales, v.rollos, "prueba") for v in vs]
    txt = med.bc3(obras)
    for tipo in iv.CONCEPTOS:
        q = sum(p.medicion for v in vs for p in v.de(tipo))
        m = [m for v in vs for m in v.materiales if m.tipo == tipo]
        assert sum(x.medicion for x in m) == pytest.approx(q, abs=1e-6), tipo
    cods = dict(re.findall(r"~C\|(SR1\.\d+)\|[^|]*\|([^|]*)\|", txt))
    total = {cods[c]: float(q) for c, q in re.findall(r"~M\|SR1#\\(SR1\.\d+)\|\|([\d.]+)\|", txt)}
    assert total["Panel aislante" if "Panel aislante" in total else next(m.concepto for m in vs[0].materiales if m.tipo == iv.PANEL)] == \
        pytest.approx(sum(z.area_m2 for v in vs for z in v.zonas), abs=0.005)
    ruta = tmp_path / "m.csv"
    med.escribe_csv(obras, str(ruta))
    csv = ruta.read_text(encoding="utf-8-sig")
    assert all(p.codigo in csv for v in vs for p in v.piezas if p.medicion)


def test_el_criterio_de_medir_se_dice_y_no_se_atribuye_a_la_une(vs):
    for v in vs:
        for m in v.materiales:
            assert not m.medicion or med.criterio(m.tipo).startswith("Criterio propio"), m.concepto
    txt = med.bc3([(v.codigo, v.materiales, v.rollos, "") for v in vs])
    assert txt.count("Criterio propio") == len(re.findall(r"~T\|", txt))
    funda = next(m for m in vs[0].materiales if m.concepto.startswith("Funda"))
    assert not funda.medicion and "plano de juntas" in funda.nota                      # la pide la norma y no se calla


def test_planos_y_dxf_con_todo_identificado(casa, vs, tmp_path):
    for h in (plano.lamina(vs, casa[1]), plano.lamina_panel(vs, casa[1]), plano.esquema(vs[0])):
        pdf, lam = plano.escribe_lamina(h, str(tmp_path / "s"))
        assert open(pdf, "rb").read(5) == b"%PDF-"
    textos = {t for h in (plano.lamina(vs, casa[1]),) for p in h.prims for t in [p.text] if t}
    assert all(any(p.codigo in t for t in textos) for v in vs for k in (iv.TUBO, iv.TERMOSTATO) for p in v.de(k))
    ruta = plano.escribe_dxf(vs, str(tmp_path / "e.dxf"), lambda q: (q[0] + 1000, q[1]))
    crudo = open(ruta, "rb").read()
    txt = crudo.decode("cp1252")
    for v in vs:
        for k in (iv.TUBO, iv.TERMOSTATO, iv.CAJA, iv.MODULO, iv.CABLE, iv.PANEL, iv.BANDA, iv.MORTERO):
            assert all(p.codigo in txt for p in v.de(k)), k
    assert "ATTRIB" in txt and {"RG-ZONAS", "RG-PANEL"} <= set(re.findall(r"RG-[A-Z]+", txt))
    p = vs[0].de(iv.TUBO)[0].geo["partes"][1][0].a
    xs = [q[0] for c, pls in dxf.parse(crudo).layers.items() if c.startswith("RG-C1") for pl in pls for q in pl]
    assert min(abs(x - p[0] - 1000) for x in xs) < 2                                    # en el sitio del plano de arquitectura


# ------------------------------------------------------------------ IFC
CTX = {"doc": "D", "plantas": {"Baja": {"cota": 3000.0, "guid": None}}}


def test_ifc_refleja_todo(vs, tmp_path):
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.util.element as ue
    from redagua.ifc_suelo import comprobar, escribir
    ruta = str(tmp_path / "s.ifc")
    escribir(ruta, vs, CTX)
    assert comprobar(ruta, vs) == []
    f = ifcopenshell.open(ruta)
    por = {e.Tag: e for e in f.by_type("IfcElement")}
    for v in vs:
        for p in v.de(iv.TUBO):
            s, k = ue.get_psets(por[p.codigo]), p.rel["calculo"]
            assert s["RedAgua_Identificacion"]["Zona"] == p.zona and s["RedAgua_Medicion"]["Medicion"] == p.medicion
            assert s["RedAgua_Circuito"]["DP_critico_kPa"] == pytest.approx(k.dp_total_mbar / 10, abs=0.006)
            assert s["RedAgua_Calculo"]["DP_tramo_kPa"] == pytest.approx(k.dp_mbar / 10, abs=0.006)
            assert ue.get_container(por[p.codigo]) or ue.get_aggregate(por[p.codigo])
    q = next(x for x in f.by_type("IfcElementQuantity") if x.Name == "RedAgua_Medicion")
    assert q.MethodOfMeasurement.startswith("Criterio propio")
    guids = {x.GlobalId for x in f.by_type("IfcElement")}
    escribir(ruta, vs, CTX)
    assert {x.GlobalId for x in ifcopenshell.open(ruta).by_type("IfcElement")} == guids        # se puede volver a exportar


def test_comprobar_ve_lo_que_falta_y_lo_que_no_cuadra(vs, tmp_path):
    ifcopenshell = pytest.importorskip("ifcopenshell")
    from redagua.ifc_suelo import comprobar, escribir
    ruta = str(tmp_path / "s.ifc")
    escribir(ruta, vs, CTX)
    f = ifcopenshell.open(ruta)
    tubo = next(e for e in f.by_type("IfcElement") if e.Tag == "C1.01")
    q = next(x for r in tubo.IsDefinedBy for x in [r.RelatingPropertyDefinition] if x.Name == "RedAgua_Medicion")
    q.Quantities[0].LengthValue += 1.0
    f.remove(next(e for e in f.by_type("IfcElement") if e.Tag == "T1.01"))
    f.write(ruta)
    fallos = comprobar(ruta, vs)
    assert any(x.startswith("C1.01: el IFC dice") for x in fallos) and any("Falta en el IFC T1.01" in x for x in fallos)
