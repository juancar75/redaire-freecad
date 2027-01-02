# SPDX-License-Identifier: GPL-3.0-or-later
"""Fancoils para refrescar: cargas, elección, aislamiento, trazado, puertos, medición, planos, memoria e IFC."""
import copy
import math

import pytest

import planos_sinteticos as ps
import suelo_ayuda as ayuda
from redagua.core import fancoil as fn
from redagua.core import fancoil_calculo as fc
from redagua.core import fancoil_plano as fp
from redagua.core import generador as gn
from redagua.core import memoria as me
from redagua.core import suelo_auto as auto
from redagua.core import suelo_inventario as iv
from redagua.core import suelo_medicion as med
from redagua.core import suelo_plano as plano
from redagua.core import suelo_trazado as tz
from test_generador import SITIO

PANA = fc.catalogos()["Panasonic"]
ESPERA = {"Dormitorio 1": "P-FMM15", "Dormitorio 2": "P-FMM10", "Dormitorio 3": "P-FMM10", "Dormitorio 4": "P-FMM10", "Salón": "P-FMM40", "Cocina": "P-FMM20", "Despacho": "P-FMM10", "Gimnasio": "P-FMM20"}


def _cargas(d):
    r = d / "verano.csv"
    r.write_text(ps.CARGAS_VERANO, encoding="utf-8")
    return fc.lee_cargas(str(r))


@pytest.fixture(scope="module")
def datos(tmp_path_factory):
    d = tmp_path_factory.mktemp("f")
    arq, p = ayuda.propuesta(ps.casa_grande(), ps.CARGAS_CASA, d / "cargas.csv")
    vs = ayuda.inventarios(auto.ajusta(p, med.catalogo("Uponor")))
    cs, sim = _cargas(d)
    f = {"id": "Fan", "salas": [{"sala": c.sala, "total_W": c.total_W, "sensible_W": c.sensible_W, "hora": c.hora} for c in cs], "simultanea_W": sim, "fuente_cargas": "verano.csv"}
    return [x for pls in arq.layers.values() for x in pls], vs, f


@pytest.fixture(scope="module")
def casa(datos):
    arq, vs, f = datos
    vs = copy.deepcopy(vs)
    return (arq, vs, *fn.con_fancoils(SITIO, vs, f))


# ------------------------------------------------------------------ cálculo
def test_lee_las_cargas_de_verano(tmp_path):
    cs, sim = _cargas(tmp_path)
    assert len(cs) == 8 and sim == 7457 and (cs[4].sala, cs[4].total_W, cs[4].sensible_W, cs[4].hora) == ("Salón", 2260, 1970, "17:00")
    r = tmp_path / "kw.csv"
    r.write_text("Sala;Refrigeración kW\nSalón;2,26\nTotal;2,26\n", encoding="utf-8")
    cs, sim = fc.lee_cargas(str(r))
    assert [(c.sala, c.total_W, c.sensible_W) for c in cs] == [("Salón", pytest.approx(2260), None)] and sim is None
    for txt in ("Sala;Calefacción W\nSalón;900\n", "Sala;Refrigeración A W;Refrigeración B W\nSalón;1;2\n"):
        r.write_text(txt, encoding="utf-8")
        with pytest.raises(tz.Duda):
            fc.lee_cargas(str(r))


def test_elige_el_mas_pequeno_que_llega():
    m, v = fc.elige(PANA, fc.CargaFrio("Salón", 2260, 1970))
    assert m["modelo"] == "P-FMM40" and 1 < v <= 1.25
    t, s = fc.capacidad(m, v)
    assert t >= 2260 - 1 and s >= 1970 - 1 and min(t - 2260, s - 1970) < 1
    # la misma carga: en un dormitorio no se pasa de la velocidad media, y sale uno mayor
    assert fc.elige(PANA, fc.CargaFrio("Estudio", 1000, 800))[0]["modelo"] == "P-FMM15" and fc.elige(PANA, fc.CargaFrio("Dormitorio", 1000, 800))[0]["modelo"] == "P-FMM20"
    assert fc.elige(PANA, fc.CargaFrio("Salón", 9000, 5000)) == (PANA["modelos"][-1], None)
    assert fc.elige(PANA, fc.CargaFrio("Salón", 2260, 1970), modelo="P-FMM20")[1] is None      # lo manda el técnico, y se sabe que no llega
    with pytest.raises(tz.Duda, match="conductos"):
        fc.elige(PANA, fc.CargaFrio("Salón", 1), "conductos")


def test_aislante_rite_y_condensacion():
    assert fc.rocio(25, 1.0) == pytest.approx(25, abs=1e-6) and fc.rocio(27, 0.85) == pytest.approx(24.3, abs=0.1)
    for d, fuera, rite in ((25, False, 20), (32, False, 20), (40, False, 30), (40, True, 50), (32, True, 40)):
        x = fc.aislante_frio(d, fuera)
        assert x["rite_mm"] == rite and x["pone_mm"] >= max(rite, x["condensa_mm"]) and x["superficie_C"] > x["rocio_C"]
    # justo en el mínimo no condensa, y medio milímetro antes sí
    x, a = fc.aislante_frio(32), fc.DEFAULTS
    t = [fc.t_superficie(32, x["condensa_mm"] - k, a["t_ida_frio"], a["t_aire"], a["emisividad"], a["lambda_aislante"]) for k in (0, 0.5)]
    assert t[0] > x["rocio_C"] >= t[1]
    assert fc.aislante_frio(32, a={"hr_aire": 0.7})["manda"] == "RITE" and fc.aislante_frio(32, a={"emisividad": 0.05})["condensa_mm"] > 1.8 * x["condensa_mm"]


def test_bomba_de_calor_en_frio():
    assert fc.frio_maquina(PANA, "WH-WXG16ME8", 7457)["modo"] == "eficiencia"
    assert fc.frio_maquina(PANA, "WH-WXG16ME8", 12000)["modo"] == "confort" and fc.frio_maquina(PANA, "WH-WXG16ME8", 20000)["modo"] == ""
    assert fc.frio_maquina(PANA, "Otra", 1) == {}


# ------------------------------------------------------------------ trazado
def test_ocho_fancoils_con_su_modelo(casa):
    _, vs, g, x = casa
    assert {u["q"].sala: u["m"]["modelo"] for u in x.calculo["us"]} == ESPERA
    assert [u["c"] for u in x.calculo["us"]] == [f"FC{i}" for i in range(1, 9)]
    assert iv.revisa([*vs, g, x]) == []
    falta = {q for q, _ in iv.sin_conectar([x])}
    assert falta == {f"FC{i}.E" for i in range(1, 9)} | {f"DF{i}.B" for i in range(1, 9)} | {"VF1.S"}
    assert {u["q"].sala: u["st"].desagua for u in x.calculo["us"] if u["q"].sala in ("Dormitorio 1", "Dormitorio 4", "Salón", "Gimnasio")} == {"Dormitorio 1": "Baño 1", "Dormitorio 4": "Baño 2", "Salón": "Cocina", "Gimnasio": ""}


def test_cada_fancoil_esta_en_su_sala_y_el_agua_baja(casa):
    _, vs, _, x = casa
    for u in x.calculo["us"]:
        p = x.pieza(u["c"])
        assert p.zona == u["z"].codigo and all(tz.dentro(((q[0] + c[0]) / 2, (q[1] + c[1]) / 2), u["z"].contorno) for q, c in zip(p.geo["planta"], p.geo["planta"][2:]))
        z = [q[2] for q in x.pieza(f"DF{u['n']}").geo["eje"]]
        assert z == sorted(z, reverse=True) and z[0] > z[-1] + 1000


def test_los_caudales_se_suman(casa):
    _, _, _, x = casa
    por = {t.codigo: t for t in x.tramos}
    q = sum(u["l_h"] for u in x.calculo["us"])
    assert por["CF1.I01"].l_h == por["CF1.R01"].l_h == pytest.approx(q)
    for te in x.de("te"):
        if te.codigo == "TEF1.00":
            continue
        entra = sum(t.l_h for t in x.tramos if t.a.startswith(te.codigo + "."))
        assert entra == pytest.approx(sum(t.l_h for t in x.tramos if t.de.startswith(te.codigo + ".")))
    c = x.calculo
    assert c["salto"] == pytest.approx(sum(u["total_W"] for u in c["us"]) / 1.163 / q)
    assert c["dp_kPa"] * 10 == pytest.approx(max(c["caminos"].values()) + c["dp_comun_mbar"]) and c["dp_kPa"] < c["disponible_kPa"]
    assert all(t.v_ms <= 1.0 and 0 < t.r_mbar_m <= 4.0 for t in x.tramos)


def test_la_bomba_de_calor_les_hace_sitio(casa, datos):
    _, vs, g, x = casa
    solo = gn.generador(SITIO, copy.deepcopy(datos[1]))
    assert {p.codigo for p in solo.piezas if p.clase not in ("codo", "adaptador")} == {p.codigo for p in g.piezas if p.clase not in ("codo", "adaptador")}
    assert g.calculo["volumen"]["total"] == pytest.approx(solo.calculo["volumen"]["total"] + x.calculo["agua_l"], abs=0.5)
    por = {q.codigo: q.conecta for p in [*g.piezas, *x.piezas] for q in p.puertos}
    for a, b in (("VC1.B", "VF1.A"), ("VF1.B", "TG1.I02.A"), ("TEF1.00.B", "VC2.A")):
        assert (por[a], por[b]) == (b, a)
    # donde pasa agua fría, el aislamiento es al menos el del frío
    for p in g.de("aislante"):
        if p.datos["Tramo"] in ("TG1.I01", "TG1.R01"):
            assert p.datos["Grueso_mm"] >= fc.aislante_frio(40, p.tipo.endswith("-ext"))["pone_mm"]


def test_cambiar_salas_modelo_y_tabique(datos):
    _, vs, f = datos
    vs = copy.deepcopy(vs)
    ts = fn.tabiques(SITIO, vs)
    assert {t for t, _ in ts["Dormitorio 3"]} == {"Junto a Baño 2", "Junto a Dormitorio 2"}
    s = [dict(q) for q in f["salas"] if q["sala"] in ("Dormitorio 3", "Salón")]
    s[0].update(modelo="P-FMM20", pared=dict(ts["Dormitorio 3"])["Junto a Dormitorio 2"])
    _, x = fn.con_fancoils(SITIO, vs, {**f, "salas": s, "simultanea_W": 0})
    u = x.calculo["us"][0]
    assert len(x.calculo["us"]) == 2 and u["m"]["modelo"] == "P-FMM20" and not u["st"].desagua and u["st"].junto == "Dormitorio 2"
    assert any("no tiene un desagüe" in a for a in x.avisos) and any("falta la carga simultánea" in a for a in x.avisos)
    vs = copy.deepcopy(datos[1])
    g, uno = fn.con_fancoils(SITIO, vs, {**f, "salas": s[1:]})                                 # con uno solo no hay más te que la del retorno del suelo
    assert [p.codigo for p in uno.de("te")] == ["TEF1.00"] and iv.revisa([*vs, g, uno]) == []
    for mal, dice in (({"tipo": "conductos"}, "todavía no"), ({"salas": []}, "Falta la carga"), ({"salas": [{"sala": "Bodega", "total_W": 500}]}, "Bodega"), ({"salas": [{"sala": "Salón", "total_W": 500, "modelo": "X"}]}, "«X»")):
        with pytest.raises(tz.Duda, match=dice):
            fn.con_fancoils(SITIO, vs, {**f, **mal})


def test_sin_dato_pendiente_nunca_cero(datos):
    _, vs, f = datos
    _, x = fn.con_fancoils(SITIO, copy.deepcopy(vs), {**f, "salas": [{"sala": "Salón", "total_W": 1500}]})
    d = x.pieza("FC1").datos
    assert d["Carga_sensible_W"] == d["Hora_de_la_carga"] == "PENDIENTE" and x.pieza("VF1").datos["DP_kPa"] == "PENDIENTE"
    assert any("falta su carga sensible" in a for a in x.avisos) and next(m for m in x.memoria if m.codigo == "MC31").filas[0].veredicto == me.PENDIENTE


# ------------------------------------------------------------------ medición, planos, memoria e IFC
def test_medicion_y_bc3(casa):
    _, vs, g, x = casa
    for m in x.materiales:
        assert m.medicion == pytest.approx(sum(p.medicion for p in x.piezas if p.tipo == m.tipo), abs=5e-3)
    assert sum(m.medicion for m in x.materiales if m.tipo.startswith("fancoil|")) == 8
    con_kit = sum(u["lado"] == "izquierda" for u in x.calculo["us"])
    assert sum(m.medicion for m in x.materiales if m.tipo.startswith("valvula_fancoil|")) == con_kit > 0
    t = med.bc3([(v.codigo, v.materiales, v.rollos, "") for v in (*vs, g, x)])
    assert "~C|SR3#||Fancoils|" in t and "FC5 " in t
    precio = [f.split("|")[4] for f in t.splitlines() if f.startswith("~C|")]
    assert set(precio) == {"0"}                          # precios, nunca


def test_planos_y_dxf(casa, tmp_path):
    arq, vs, g, x = casa
    for n, h in fp.laminas(x, g, vs, arq, {"obra": "Casa"}):
        txt = " ".join(p.text for p in h.prims if p.kind == "text")
        assert all(u["c"] in txt for u in x.calculo["us"]) and "VF1" in txt
        for p in h.prims:
            assert all(-1 < a < h.width + 1 and -1 < b < h.height + 1 for a, b in p.pts)
        assert len(plano.escribe_lamina(h, str(tmp_path / n))) == 2
    r = plano.escribe_dxf(vs, str(tmp_path / "s.dxf"), encima=lambda d, M, k: fp.en_dxf(d, x, M, k), mas_tablas=fp.tablas_dxf(x))
    t = open(r, encoding="cp1252", errors="replace").read()
    assert "RG-CF1-FANCOILS" in t and "FC8" in t and "SIRVE_A" in t


def test_memoria_con_los_codigos_del_plano(casa):
    _, vs, g, x = casa
    ms = {m.codigo: m for m in me.calculos(vs, [g, x])}
    assert set(ms) >= {f"MC{i}" for i in range(31, 38)}
    cods = {p.codigo for i in (*vs, g, x) for p in i.piezas}
    for m in x.memoria:
        assert m.norma and m.apartado and m.metodo and all(f.codigo in cods and f.exige for f in m.filas)
    assert ms["MC31"].cuenta() == {me.CUMPLE: 8} and set(ms["MC35"].cuenta()) == {me.CUMPLE} and ms["MC34"].cuenta() == {me.PENDIENTE: 8}


def test_ifc(casa, tmp_path):
    ifc = pytest.importorskip("ifcopenshell")
    import ifcopenshell.util.element as ue
    from redagua import ifc_suelo
    _, vs, g, x = casa
    r = str(tmp_path / "f.ifc")
    ifc_suelo.escribir(r, vs, {}, [g, x])
    assert ifc_suelo.comprobar(r, [*vs, g, x]) == []
    f = ifc.open(r)
    por = {e.Tag: e for e in f.by_type("IfcElement")}
    fc5 = por["FC5"]
    assert fc5.is_a("IfcUnitaryEquipment") and fc5.ObjectType == "Fancoil" and ue.get_container(fc5).LongName == "Salón"
    assert ue.get_psets(ue.get_container(fc5))["RedAgua_Refrigeracion"]["Fancoil"] == "FC5"
    s = {q.Name: q for q in f.by_type("IfcDistributionSystem")}
    assert s["CF1 · Circuito de fancoils"].PredefinedType == "CHILLEDWATER" and s["Condensados"].PredefinedType == "DRAINAGE"
    assert por["VF1"].PredefinedType == "DIVERTING" and ue.get_psets(por["DF1"])["RedAgua_MC36"]["Veredicto"] == "DATO"
    largo = sum(p.medicion for p in x.de("tuberia"))
    assert math.isclose(ue.get_psets(s["CF1 · Circuito de fancoils"])["RedAgua_Circuito"]["Longitud_total_m"], largo, abs_tol=0.01)


def test_tuberias_en_las_paredes_de_sector(casa):
    """Las de la bomba de calor y los fancoils salen con su Ø y su aislamiento, y se cruzan con una pared EI."""
    from redagua.core import tuberias
    from redaire.core import fire
    _arq, _vs, gen, x = casa
    ls = tuberias.lineas([gen, x])
    assert len(ls) == sum(p.tipo.split("|")[0] in ("tuberia", "desague") for v in (gen, x) for p in v.piezas) > 20
    assert all(len(p) > 1 and d > 0 for _n, p, d in ls)
    t = next(p for p in x.piezas if p.tipo.startswith("tuberia|"))
    a = next(p for p in x.piezas if p.tipo.startswith("aislante|") and p.datos["Tramo"] == t.codigo)
    d = next(d for n, _p, d in ls if n.startswith(t.codigo + " "))
    assert d == pytest.approx(float(t.datos["Seccion"][1:].split(" ")[0].replace(",", ".")) + 2 * a.datos["Grueso_mm"])
    (x0, y0, z), (x1, y1, _) = max(zip(t.geo["eje"], t.geo["eje"][1:]), key=lambda s: abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1]))[:2]
    mx, my, nx, ny = (x0 + x1) / 2, (y0 + y1) / 2, y0 - y1, x1 - x0
    pared = [("pared", [(mx - nx, my - ny), (mx + nx, my + ny)], z - 1000, z + 1000, "EI 120")]
    c = next(c for c in fire.pipe_crossings(ls, pared, []) if c.pipe.startswith(t.codigo + " "))
    assert c.rating == "EI 120" and c.exenta == (c.area_cm2 <= 50)
