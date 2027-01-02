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
from redagua.core import suelo_juntas as jun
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
        for z in (z for z in v.zonas if z.circuitos):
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
        for z in (z for z in v.zonas if z.circuitos):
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
    sin = med.materiales(med.Obra("C1", 1, [("C1.01", 50.0)], [("Sala", 10.0, 13.0)]), None)[0]
    funda = next(m for m in sin if m.concepto.startswith("Funda"))
    assert not funda.medicion and "plano de juntas" in funda.nota                      # la pide la norma y no se calla


def test_planos_y_dxf_con_todo_identificado(casa, vs, tmp_path):
    for h in (plano.lamina(vs, casa[1]), plano.lamina_panel(vs, casa[1]), plano.esquema(vs[0]), plano.lamina_juntas(vs, casa[1]), plano.detalle(vs[0])):
        pdf, lam = plano.escribe_lamina(h, str(tmp_path / "s"))
        assert open(pdf, "rb").read(5) == b"%PDF-"
    textos = {t for h in (plano.lamina(vs, casa[1]),) for p in h.prims for t in [p.text] if t}
    assert all(any(p.codigo in t for t in textos) for v in vs for k in (iv.TUBO, iv.TERMOSTATO) for p in v.de(k))
    ruta = plano.escribe_dxf(vs, str(tmp_path / "e.dxf"), lambda q: (q[0] + 1000, q[1]))
    crudo = open(ruta, "rb").read()
    txt = crudo.decode("cp1252")
    for v in vs:
        for k in (iv.TUBO, iv.TERMOSTATO, iv.CAJA, iv.MODULO, iv.CABLE, iv.PANEL, iv.BANDA, iv.MORTERO, iv.JUNTA, iv.FUNDA, iv.CURVA, iv.ARMARIO, iv.MARCO, iv.LLAVES):
            assert all(p.codigo in txt for p in v.de(k)), k
    assert "ATTRIB" in txt and {"RG-ZONAS", "RG-PANEL"} <= set(re.findall(r"RG-[A-Z]+", txt))
    p = vs[0].de(iv.TUBO)[0].geo["partes"][1][0].a
    xs = [q[0] for c, pls in dxf.parse(crudo).layers.items() if c.startswith("RG-C1") for pl in pls for q in pl]
    assert min(abs(x - p[0] - 1000) for x in xs) < 2                                    # en el sitio del plano de arquitectura


# ------------------------------------------------------------------ accesorios
def test_juntas_en_los_huecos_de_paso_y_en_las_losas_grandes(vs):
    js = [p for v in vs for p in v.de(iv.JUNTA)]
    puertas = [p for p in js if p.datos["Motivo"] == jun.PUERTA]
    assert len(puertas) == 10 and all(p.medicion == 0.8 and "PROPUESTA" in p.datos["Estado"] for p in puertas)
    assert sorted(p.sala for p in js if p.datos["Motivo"] == jun.TAMANO) == ["Pasillo", "Pasillo", "Salón"]       # 54 m² y 22 m de largo
    espirales = [[t.a[:2] for t in p.geo["partes"][1] + p.geo["partes"][2]] for v in vs for p in v.de(iv.TUBO)]
    for p in js:                                                                       # ninguna cruza una espiral (UNE-EN 1264-4)
        assert not any(tz._corta(a, b, p.geo["a"], p.geo["b"]) for e in espirales for a, b in zip(e, e[1:])), p.codigo
    assert any("propuesta" in a for a in vs[0].avisos)


def test_una_funda_por_tubo_y_cruce(vs):
    for v in vs:
        for c in v.de(iv.TUBO):
            fs = [p for p in v.de(iv.FUNDA) if p.datos["Circuito"] == c.codigo]
            assert len(fs) >= 2 and len(fs) % 2 == 0                                    # ida y retorno, por lo menos al entrar en la sala
            assert all(sum(t.largo for t in p.geo["solidos"][0][1]) == pytest.approx(300, abs=1) for p in fs)
    assert jun.cruces([tz.Tramo((0, 0, 0), (1000, 0, 0))], [((300, -1), (300, 1)), ((400, -1), (400, 1)), ((900, -1), (900, 1))]) == [350, 900]


def test_banda_sin_los_huecos_con_junta(vs):
    for v in vs:
        for z in v.zonas:
            b = v.pieza("BP" + z.codigo[1:])
            huecos = sum(p.medicion for w in vs for p in w.de(iv.JUNTA) if p.datos["Motivo"] == jun.PUERTA and z.sala in p.nombre)
            assert b.medicion == pytest.approx(tz.largo(z.contorno + z.contorno[:1]) / 1000 - huecos, abs=0.02), z.sala


def test_curva_guia_armario_y_llaves(casa, vs):
    for v in vs:
        assert len(v.de(iv.CURVA)) == 2 * len(v.de(iv.TUBO))
        ar, ma = v.de(iv.ARMARIO)[0], v.de(iv.MARCO)[0]
        assert (ar.datos["Referencia"], ma.datos["Referencia"], ar.datos["Ancho_mm"]) == ("1093498", "1093541", 700)     # 9 salidas
        assert v.de(iv.LLAVES)[0].datos["Referencia"] == "1059132"
        for c in v.de(iv.TUBO):                                                        # sin esquinas vivas ni codos: curvas
            for q in c.geo["partes"]:
                for a, b in zip(q, q[1:]):
                    assert a.radio or b.radio
    o = ayuda.inventarios(casa[0], "Orkli")[0]                                          # sin dato del fabricante: PENDIENTE, no inventado
    assert o.de(iv.ARMARIO)[0].datos["Referencia"] == med.PENDIENTE and not o.de(iv.CURVA) and not o.de(iv.LLAVES)


def test_panel_mas_barato_que_cumple_o_el_que_se_elija():
    for r, ref, tubo in ((0.75, "1063322", "1087303"), (1.25, "1087307", "1087303"), (1.5, "1092658", "1087303")):
        c = med.catalogo("Uponor", r_min=r)
        assert (c["panel"]["ref"], c["tubo"]["rollos"]["640"]) == (ref, tubo) and "aviso_panel" not in c
        assert c["tubo"]["perdida"] and c["tubo"]["radio_min_mm"] == 80
    c = med.catalogo("Uponor", "Panel Nubos PLUS IB de 24 mm, 1450 x 850 mm", 1.25)     # manda el técnico, y se le avisa
    assert (c["panel"]["ref"], c["tubo"]["rollos"]["640"]) == ("1135103", "1062046") and "0,75" in c["aviso_panel"]
    assert "aviso_panel" in med.catalogo("Uponor", r_min=2.0)
    assert med.paneles("Orkli") == [med.MAS_BARATO] and med.catalogo("Orkli")["panel"]["ref"] == "ARIMA24"
    assert [a for a, _ in med.no_lleva(c)] == ["Codos", "Grapas", "Cinta de unión", "Film de polietileno"]


def test_sin_puertas_conocidas_se_avisa():
    c = [(0, 0), (4000, 0), (4000, 3000), (0, 3000)]
    assert jun.por_tamano(c) == ([], False)
    segs, falta = jun.por_tamano([(0, 0), (20000, 0), (20000, 1500), (0, 1500)])
    assert len(segs) == 2 and not falta
    assert jun.por_tamano([(0, 0), (9000, 0), (9000, 5000), (0, 5000)], [[(100, 100), (8900, 4900)]])[1]             # la espiral ocupa todo: no se parte


def test_lo_pequeno_va_en_el_descompuesto_y_no_dos_veces(vs):
    txt = med.bc3([(v.codigo, v.materiales, v.rollos, "") for v in vs])
    con = dict(re.findall(r"~C\|([^|#]+)\|[^|]*\|([^|]*)\|", txt))
    partidas = {con[c]: c for c in con if c.startswith("SR1.")}
    assert not [n for n in partidas if "Aditivo" in n or "compresión" in n or "Curvatubos" in n or "Protector" in n or "Marco" in n]
    desc = {c: d for c, d in re.findall(r"~D\|(SR1\.\d+)\|([^|]*)\|", txt)}
    dentro = {con[k]: float(r) for k, _, r in re.findall(r"(SRM\.\d+)\\(1)\\([\d.]+)", desc[partidas["Mortero"]])}
    assert next(r for n, r in dentro.items() if "1038297" in n) == pytest.approx(2.15, abs=0.001)
    tubo = desc[next(c for n, c in partidas.items() if n.startswith("Klett Comfort"))]
    assert len(re.findall(r"SRM", tubo)) == 4                                           # tubo, racor, curva guía y funda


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


def test_ifc_del_agua_en_las_coordenadas_de_la_arquitectura(vs, tmp_path):
    """Con un IFC de arquitectura como plano, cada pieza cae donde le toca en ese archivo y todo lo demás sigue cuadrando."""
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.util.placement as up
    from redagua.ifc_suelo import comprobar, escribir
    from redaire.core import georef
    m = georef.Marco(sitio=georef.Pose(26, 440000e3, 4474000e3, 650e3), norte=[0.6, 0.8],
                     emplazamiento={"nombre": "Parcela", "guid": "1rawmEvm1ETBQKfhcctk4s"})
    antes, despues = str(tmp_path / "a.ifc"), str(tmp_path / "b.ifc")
    escribir(antes, vs, CTX)
    n = escribir(despues, vs, {**CTX, "coordenadas": {"pose": vars(m.sitio), "marco": m.a_dict()}, "frase_coordenadas": "Coordenadas: x"})
    assert n["coordenadas"] == "Coordenadas: x" and not comprobar(despues, vs)
    a, b = ifcopenshell.open(antes), ifcopenshell.open(despues)
    sitio, = b.by_type("IfcSite")
    assert sitio.GlobalId == "1rawmEvm1ETBQKfhcctk4s" and georef.marco_de(b).norte == [0.6, 0.8]
    mover = up.get_local_placement(sitio.ObjectPlacement)
    piezas = [p for p in a.by_type("IfcProduct") if p.ObjectPlacement and not p.is_a("IfcSite")]
    assert len(piezas) > 50
    for p in piezas:
        q = b.by_guid(p.GlobalId).ObjectPlacement
        assert up.get_local_placement(q) == pytest.approx(mover @ up.get_local_placement(p.ObjectPlacement), abs=1e-4), p
