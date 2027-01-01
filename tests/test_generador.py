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
    assert gc.elige(PANA, 14400, gc.acs(4))[0]["ref"] == "WH-WXG16ME8"
    assert gc.elige(PANA, 10000, gc.acs(4))[0]["ref"] == "WH-WXG12ME8"
    m, filas = gc.elige(PANA, 40000, gc.acs(4))
    assert m["ref"] == "WH-WXG16ME8" and not any(f["basta"] for f in filas)
    for m in PANA["maquinas"]:                            # las dos se pueden dibujar
        assert len(m["medidas_mm"]) == 3 and m["pagina"]


def test_deposito_de_acs_une_en_12831_3():
    """Energías hechas a mano con las fórmulas de la norma; y el sentido de cada dato."""
    d = gc.deposito_acs(185, 16, 75, gc.acs(4))
    k = 185 * 0.96 * 1.163 / 1000
    assert d["lleno_kWh"] == pytest.approx(k * 50) and d["arranca_kWh"] == pytest.approx(k * 25) and d["minimo_kWh"] == pytest.approx(k * 0.75 * 32)
    assert gc.acs(4)["kWh_deposito"] == pytest.approx(0.11 * 200 ** 0.5 * 40 / 45)

    def m(litros=185, kw=16, ret=6.5, **a):
        return gc.deposito_acs(litros, kw, 75, gc.acs(4, a), ret, a)
    assert m(sonda=0.3)["margen_kWh"] > 1 > m()["margen_kWh"] and not m(sonda=0.6)["cumple"] and not m(t_acs=52.0)["cumple"]
    assert m()["h_dia"] > m(ret=0)["h_dia"] and m(kw=12)["h_dia"] > m()["h_dia"]
    # en régimen, lo que mete la máquina es lo que sale: agua, depósito y retorno
    assert 1.2 < m()["h_dia"] < 4 and gc.sonda_mas_alta(185, 16, 75, gc.acs(4), 6.5) in (0.45, 0.5)
    assert not gc.deposito_acs(185, 1, 75, gc.acs(6), 20)["cumple"]                  # una máquina ridícula no llega, y termina


def test_caudal_del_acs_une_149201():
    assert gc.caudal_instalado("Baño 1", ["Lavabo", " ducha"]) == (pytest.approx(0.165), ("lavabo", "ducha"))
    assert gc.caudal_instalado("Cocina")[0] == pytest.approx(0.2)
    with pytest.raises(ValueError):
        gc.caudal_instalado("Baño", ["jacuzzi"])
    assert gc.caudal_calculo(0.73) == pytest.approx(0.682 * 0.73 ** 0.45 - 0.14) and gc.caudal_calculo(0) == 0
    assert all(gc.caudal_calculo(q) <= q for q in (0.03, 0.1, 0.5, 2))
    t = UPO["tubos"]["25"]                                # la fórmula de la norma y la tabla de Uponor, de acuerdo
    for q in (1000, 1700):
        assert gc.mbar_m_formula(t, q, 60) == pytest.approx(gc.mbar_m(t, q, 60, UPO["factor_60C"]), rel=0.15)
    assert gc.diametro_acs(UPO, 0.45) == "25" and gc.diametro_acs(UPO, 0.8) == "32"
    assert gc.retorno_acs(UPO, "32", 20, 20, l_h_ida=3600)["l_h"] == 360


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
    # UNE-EN 12828, a mano: 216 l, de ellos 12 a 75 °C; de 1 a 2,8 bar
    v, rho = gc.vaso(216, 42, PANA, maquina_l=12), lambda t: gc.calc.agua(t)[0]
    ex = 204 * (1 - rho(42) / rho(10)) + 12 * (1 - rho(75) / rho(10))
    f = 3.8 / 1.8
    assert v["en_12828_l"] == pytest.approx(ex * f / (1 - 0.2 * f)) and v["en_12828_l"] < 10
    assert v["en_12828_max_l"] == pytest.approx((216 * (1 - rho(75) / rho(10)) + 3) * f) and v["trae_l"] + v["anadir_l"] >= v["en_12828_max_l"]
    assert gc.vaso_12828(1000, 20, 1.0, 1.1) > 400        # casi sin margen de presión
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
    assert g.calculo["horas_acs"] > 1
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


def test_la_resistencia_no_se_queda_sin_valvula_de_seguridad(casa):
    """UNE-EN 12828: de UI1 a BC1 hay un camino sin llaves."""
    g = casa[2]
    q = {x.codigo: x.conecta for p in g.piezas for x in p.puertos}
    assert q["UI1.RB"] == "TG1.R01.A" and q["TG1.R01.B"] == "VA2.A" and q["VA2.B"] == "BC1.R"
    assert not [p for p in g.piezas if p.codigo == "VC4"] and "VS1" in " ".join(g.avisos)


def test_agua_caliente_dimensionada(casa):
    _, vs, g = casa
    c, q = g.calculo, {t.codigo[4:]: t.l_h for t in g.tramos}
    assert q["C02"] == pytest.approx(c["tubo_acs"]["l_s"] * 3600) and q["C02"] > q["C03"] > q["C04"] > q["H01"] > 0 and q["F04"] == q["C02"]
    assert 0.5 <= c["tubo_acs"]["v_ms"] <= 2 and c["tubo_acs"]["kPa_final"] > 100
    txt = " ".join(g.avisos)
    assert "AparatosACS" in txt and "UNE-EN 12831-3" in txt and "sonda" in txt
    otra = gn.generador({**SITIO, "sonda": 0.3, "aparatos": {"Baño 1": ["ducha"], "baño 2": ["lavabo", "ducha"], "Cocina": ["fregadero"]}}, vs)
    assert otra.calculo["tubo_acs"]["l_s_instalado"] == pytest.approx(0.365) and "AparatosACS" not in " ".join(otra.avisos)
    gordo = gn.generador({**SITIO, "d_acs": "32"}, vs)    # con otro diámetro, todo sigue unido
    assert iv.revisa(vs + [gordo]) == []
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
