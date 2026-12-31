# SPDX-License-Identifier: GPL-3.0-or-later
"""Bomba de calor, ACS y red general hasta los colectores: potencia, diámetros, pérdida, vaso, puertos, medición, planos e IFC."""
import copy
import math
import re

import pytest

import planos_sinteticos as ps
import suelo_ayuda as ayuda
from redagua.core import generador as gn
from redagua.core import generador_calculo as gc
from redagua.core import generador_plano as gp
from redagua.core import suelo_auto as auto
from redagua.core import suelo_inventario as iv
from redagua.core import suelo_medicion as med
from redagua.core import suelo_plano as plano
from redagua.core import suelo_trazado as tz

SITIO = dict(id="Gen", planta="Baja", pos_int=(21900., 6499.6, 0.), sentido_int=(-1., 0.), pos_ext=(22650., 5200., 0.), sentido_ext=(1., 0.),
             sala=[(0, 6100), (22000, 6100), (22000, 7600), (0, 7600)], nombre_sala="Pasillo")
PANA, UPO = gc.generadores()["Panasonic"], gc.redes()["Uponor"]


@pytest.fixture(scope="module")
def casa(tmp_path_factory):
    d, p = ayuda.propuesta(ps.casa_grande(), ps.CARGAS_CASA, tmp_path_factory.mktemp("g") / "cargas.csv")
    vs = ayuda.inventarios(auto.ajusta(p, med.catalogo("Uponor")))
    return [x for pls in d.layers.values() for x in pls], vs, gn.generador(SITIO, vs)


def _p(casa, cod):
    return casa[2].pieza(cod)


# ------------------------------------------------------------------ cálculo
def test_acs_segun_el_cte():
    a = gc.acs(4)
    assert (a["personas"], a["l_dia"]) == (5, 140)
    solo_agua = 140 * 1.163 * (60 - gc.DEFAULTS["t_fria"]) / 1000
    assert solo_agua < a["kWh_dia"] < solo_agua + 3       # y lo que pierde el depósito


def test_la_maquina_puede_con_el_dia_entero():
    assert gc.elige(PANA, 14400, 9.1)[0]["ref"] == "WH-WXG16ME8"
    assert gc.elige(PANA, 11000, 9.1)[0]["ref"] == "WH-WXG12ME8"
    m, filas = gc.elige(PANA, 40000, 9.1)
    assert m["ref"] == "WH-WXG16ME8" and not any(f["basta"] for f in filas)
    for m in PANA["maquinas"]:                            # las dos se pueden dibujar
        assert len(m["medidas_mm"]) == 3 and m["pagina"]


def test_diametro_perdida_y_bomba():
    for q in (300, 1000, 1766):
        d = gc.diametro(UPO, q, 42)
        t = UPO["tubos"][d]
        assert gc.mbar_m(t, q, 42, UPO["factor_60C"]) <= 4 and gc.velocidad(t, q) <= 1
    assert gc.altura_bomba(PANA, 1500) > gc.altura_bomba(PANA, 2500) and gc.altura_bomba(PANA, 1e5) is None


def test_vaso_y_dilatacion_une_100155():
    assert gc.dilatacion(70) == pytest.approx((-1.75 + 0.064 * 70 + 0.0036 * 4900) / 1000)
    with pytest.raises(ValueError):
        gc.dilatacion(20)
    assert gc.vaso(100, 42, PANA)["anadir_l"] == 0 < gc.vaso(215, 42, PANA)["anadir_l"]


# ------------------------------------------------------------------ trazado e identificación
def test_todo_identificado_y_los_colectores_conectados(casa):
    _, vs, g = casa
    assert iv.revisa(vs + [g]) == []
    cods = [p.codigo for v in vs + [g] for p in v.piezas]
    assert len(cods) == len(set(cods))
    for v in vs:
        q = {q.codigo: q for q in v.pieza(v.codigo).puertos}
        assert q[v.codigo + ".IG"].conecta.startswith("TG1.I") and q[v.codigo + ".RG"].conecta.startswith("TG1.R")
    fuera = {e for _, e in iv.sin_conectar([g])}
    assert fuera and all(any(x in e for x in ("fontanería", "eléctrico", "desagüe")) for e in fuera)


def test_caudales_metros_y_perdida(casa):
    _, vs, g = casa
    f = {x[0]: dict(zip(gn.CAB_TRAMOS, x)) for x in gn.filas_tramos(g)}
    assert len(f) == len(g.tramos) and g.calculo["dp_kPa"] < g.calculo["disponible_kPa"]
    q = {t.codigo: t.l_h for t in g.tramos}
    total = sum(v.resultado.caudal_kg_h for v in vs)
    assert q["TG1.I01"] == pytest.approx(total, rel=0.02) and q["TG1.I04"] + q["TG1.I05"] == pytest.approx(total, rel=0.02)
    for t in g.tramos:                                    # lo medido es lo dibujado
        assert t.metros > 0 and g.pieza(t.codigo).medicion == pytest.approx(t.metros, abs=0.011)


def test_repetir_no_cambia_nada_y_avisa_de_lo_que_falta(casa):
    _, vs, g = casa
    otra = gn.generador(SITIO, vs)
    assert [(p.codigo, p.medicion) for p in otra.piezas] == [(p.codigo, p.medicion) for p in g.piezas]
    txt = " ".join(g.avisos)
    assert "PROPUESTA" in txt and "Volumen mínimo de agua" in txt and "PENDIENTE" in txt and "R290" in txt
    chica = gn.generador({**SITIO, "maquina": "WH-WXG12ME8"}, vs)
    assert "WH-WXG12ME8" in chica.pieza("BC1").tipo and any("no llega" in a for a in chica.avisos)


def test_retorno_de_acs(casa):
    """CTE DB-HS 4: con 15 m o más de tubo hasta un grifo, retorno con su bomba; y cuenta en la potencia."""
    _, vs, g = casa
    r, lejos = g.calculo["retorno_acs"], dict(g.calculo["acs_lejos"])
    assert set(lejos) == {"Baño 1", "Cocina"} and all(m >= 15 for m in lejos.values()) and lejos["Baño 1"] > 20
    assert gc.d_int(UPO["tubos"][r["d"]]) >= 16 and r["l_h"] == 250 and r["caida_C"] < 3
    assert g.calculo["acs"]["kWh_dia"] == pytest.approx(gc.acs(4)["kWh_dia"] + r["kWh_dia"])
    # el agua da la vuelta entera: del depósito a la última te, a la bomba y otra vez al depósito
    q = {x.codigo: x.conecta for p in g.piezas for x in p.puertos}
    p, vistos, pasa = "UI1.AC", [], {"TE1.94.A": "TE1.94.C", "TE1.91.C": "TE1.91.B"}
    while p != "UI1.AF" and len(vistos) < 60:
        p = q[p]
        vistos.append(p.rsplit(".", 1)[0])
        p = p if p == "UI1.AF" else pasa.get(p, p[:-1] + ("B" if p.endswith("A") else "?"))
    assert p == "UI1.AF" and vistos.index("BR1") < vistos.index("RT2") < vistos.index("TE1.91")
    assert {x.nota.split(", ")[1] for t in g.de("te") for x in t.puertos if "fontanería, " in x.nota} == {"Baño 1", "Baño 2", "Cocina"}
    assert g.pieza("BR1").medicion == 1 and "circulador|acs" in {m.tipo for m in g.materiales}
    corto = gn.generador({**SITIO, "acs_retorno_m": 50.0}, vs)                       # cerca: ni retorno ni bomba
    assert corto.calculo["retorno_acs"] is None and not [p for p in corto.piezas if p.codigo == "BR1"] and iv.revisa(vs + [corto]) == []
    gn.generador(SITIO, vs)


def test_exterior_mal_puesta(casa):
    with pytest.raises(tz.Duda):
        gn.generador({**SITIO, "sentido_ext": (0., 1.)}, copy.deepcopy(casa[1]))


# ------------------------------------------------------------------ medición, planos e IFC
def test_medicion_y_bc3_con_capitulo_y_sin_precios(casa):
    _, vs, g = casa
    b = med.bc3([(v.codigo, v.materiales, v.rollos, "") for v in vs + [g]])
    assert "~C|SR1#" in b and "~C|SR2#" in b and "WH-WXG16ME8" in b and "Bomba de calor, ACS y red general" in b
    assert "€" not in b
    por = {}
    for p in g.piezas:
        por[p.tipo] = por.get(p.tipo, 0) + p.medicion
    for t in ("tuberia|32", "tuberia|40"):
        ref = [m for m in g.materiales if m.tipo == t]
        assert len(ref) == 1 and ref[0].medicion == pytest.approx(por[t], abs=0.05)


def test_laminas_y_dxf(casa, tmp_path):
    arq, vs, g = casa
    hs = dict(gp.laminas(g, vs, arq, {}))
    assert set(hs) == {"red_general", "bomba_de_calor_detalle", "esquema_de_principio"}
    for n, h in hs.items():
        assert all(r for r in plano.escribe_lamina(h, str(tmp_path / n)))
    s = plano.escribe_dxf(vs, str(tmp_path / "x.dxf"), encima=lambda d, M, k: gp.en_dxf(d, g, M, k), mas_tablas=gp.tablas_dxf(g))
    txt = open(s, encoding="cp1252", errors="replace").read()
    for t in g.tramos:
        assert t.codigo in txt
    assert "RG-BC1-IDA" in txt and "WH-WXG16ME8" in txt


def test_ifc_cuadra(casa, tmp_path):
    pytest.importorskip("ifcopenshell")
    from redagua import ifc_suelo
    _, vs, g = casa
    r = str(tmp_path / "g.ifc")
    ifc_suelo.escribir(r, vs, {}, [g])
    assert ifc_suelo.comprobar(r, vs + [g]) == []


def test_ningun_precio_en_los_catalogos():
    import json
    for c in (PANA, UPO):
        t = json.dumps(c, ensure_ascii=False).lower()
        assert not re.search(r"\d\s*€|pvp|\"precio", t)
    assert math.isfinite(gc.litros_m(UPO["tubos"]["32"]))
