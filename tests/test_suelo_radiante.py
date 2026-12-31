# SPDX-License-Identifier: GPL-3.0-or-later
"""Suelo radiante de RedAgua: trazado, pérdida de carga, rollos, materiales, BC3 e IFC. Sin FreeCAD."""
import math

import pytest

from redagua.core import suelo_calculo as calc
from redagua.core import suelo_medicion as med
from redagua.core import suelo_trazado as tz


def rect(a, b, c, d):
    return [(a, b), (c, b), (c, d), (a, d)]


SALA = rect(0, 0, 4000, 4000)


def test_la_espiral_mide_area_entre_paso():
    """En la parte cubierta, metros de tubo ≈ m² / paso."""
    t = tz.circuitos(SALA, (2000, 0), 200)
    e = t.espirales[0]
    assert len(t.espirales) == 1
    assert e.longitud_m == pytest.approx(e.area_m2 / 0.2, rel=0.12)


def test_la_espiral_no_se_cruza_ni_pisa_el_mueble():
    isla = rect(1600, 1800, 2600, 2400)
    p = tz.circuitos(SALA, (2000, 0), 150, [isla]).espirales[0].puntos
    lados = list(zip(p, p[1:]))
    assert not [1 for i, (a, b) in enumerate(lados) for c, d in lados[i + 2:] if tz._corta(a, b, c, d)]
    for a, b in lados:
        for k in range(11):
            q = (a[0] + (b[0] - a[0]) * k / 10, a[1] + (b[1] - a[1]) * k / 10)
            assert tz.dentro(q, SALA) and not tz.dentro(q, isla)


def test_puertos_del_colector():
    """Ida y retorno por circuito, dos generales, dos purgas y dos de llenado y vaciado."""
    ps = tz.puertos(7)
    assert len(ps) == 2 * 7 + 6 and len({p.clave for p in ps}) == len(ps)
    assert len({p.pos for p in ps}) == len(ps)


def test_conexiones_sin_cruces_y_una_salida_cada_una():
    salas = [((0, 1200, 4000, 5000), (3000, 1200)), ((4100, 1200, 8000, 5000), (5000, 1200)), ((0, -4000, 4000, 0), (3000, 0))]
    datos = [tz.Sala(rect(*r), e, tz.circuitos(rect(*r), e, 200).espirales) for r, e in salas]
    cs = tz.conectar(datos, (0, 600), (1, 0))
    assert len({c.salida for c in cs}) == 3 and not any(c.pasamuros for c in cs)
    tubos = [p for c in cs for p in (c.ida, c.retorno)]
    for i, p in enumerate(tubos):
        for q in tubos[i + 1:]:
            assert not [1 for a, b in zip(p, p[1:]) for c, d in zip(q, q[1:]) if tz._corta(a, b, c, d)]


def test_curvado():
    """Esquina de 90° con radio 80: dos rectas de 920 y un arco de π/2 · 80, y todo seguido."""
    ts = tz.curvado([(0, 0, 0), (1000, 0, 0), (1000, 1000, 0)], 80)
    assert [round(t.largo, 2) for t in ts] == [920, round(math.pi / 2 * 80, 2), 920]
    assert ts[1].angulo == pytest.approx(90) and ts[1].centro == pytest.approx((920, 80, 0))
    assert ts[1].medio == pytest.approx((920 + 80 * math.sin(math.pi / 4), 80 - 80 * math.cos(math.pi / 4), 0))
    assert all(a.b == pytest.approx(b.a) for a, b in zip(ts, ts[1:]))
    assert len(tz.curvado([(0, 0, 0), (1000, 0, 0), (1000, 1000, 0)], 5)) == 2       # radio menor que el mínimo: esquina viva


def test_perdida_laminar_a_mano():
    """Hagen-Poiseuille: Δp = 128 μ L Q / (π d⁴)."""
    rho, mu = calc.agua(35)
    q = 30 / 3600 / rho
    dp, dc, v, re = calc.perdida_mbar(30, 100, 12.4, 35)
    assert re < 2040 and dc == 0
    assert dp == pytest.approx(128 * mu * 100 * q / (math.pi * 0.0124 ** 4) / 100, rel=1e-6)


def test_perdida_turbulenta_cumple_colebrook():
    dp, _, v, re = calc.perdida_mbar(160, 90, 12.4, 35)
    f = dp * 100 / (90 / 0.0124 * calc.agua(35)[0] * v * v / 2)
    assert re > 4000
    assert 1 / math.sqrt(f) == pytest.approx(-2 * math.log10(0.0015 / 12.4 / 3.7 + 2.51 / (re * math.sqrt(f))), rel=1e-6)


def test_curvas_suman_sin_contar_dos_veces():
    """Rennels a mano para una curva de 90° de radio 80; su tramo no se cuenta también como recto."""
    d, r = 0.0124, 0.08
    recto, _, v, re = calc.perdida_mbar(160, 10, 12.4, 35)
    total, dc, _, _ = calc.perdida_mbar(160, 10, 12.4, 35, [(90, 80)])
    pv = calc.agua(35)[0] * v * v / 200
    f = recto / pv / 10 * d
    s = math.sin(math.pi / 4)
    k = f * math.pi / 2 * r / d + (0.10 + 2.4 * f) * s + 6.6 * f * (math.sqrt(s) + s) / (r / d) ** 2
    assert dc == pytest.approx(k * pv)
    assert total == pytest.approx(recto * (10 - math.pi / 2 * r) / 10 + dc)


def circuito(nombre="C1", **k):
    return calc.Circuito(**{**dict(nombre=nombre, area_m2=12, area_fachada_m2=0, paso_mm=200, paso_fachada_mm=0, longitud_m=70,
                                   carga_W=600), **k})


def test_balance_del_circuito():
    """El caudal lleva la potencia de la sala más la que se va hacia abajo, y el más desfavorable no se estrangula."""
    r = calc.calcular([circuito(), circuito("C2", carga_W=720)])
    c = r.circuitos[0]
    assert c.q * c.area_m2 == pytest.approx(600, rel=1e-3)
    assert c.caudal_kg_h / 3600 * 4190 * (r.impulsion - c.retorno) > 600
    assert min(x.ajuste_mbar for x in r.circuitos) == 0 and r.manda == "C2"


# UNE-EN 1264:2022. Las cuentas de comparación están hechas aparte, a mano, con las fórmulas de la norma.
def test_kh_con_el_tubo_de_referencia():
    """Tubo 20x2, 45 mm y sin acabado: los factores del espesor, el diámetro y la pared valen 1."""
    k = calc.kh(150, 0.0, {"d_ext": 20, "espesor": 2})
    assert k == pytest.approx(6.7 * (1 / 10.8 + 0.045) / (1 / 10.8 + 0.045 / 1.2) / 1.23)


def test_kh_con_tubo_de_16_y_pared_de_1_8():
    prod = (1 / 10.8 + 0.045) / (1 / 10.8 + 0.0375 + 0.10) * 1.156 ** -1 * 1.029 ** -1
    dentro = (math.log(16 / 12.4) - math.log(16 / 12)) / 0.7
    k = 1 / (1 / 6.7 + 1.1 / math.pi * prod * 0.15 * dentro) * prod
    assert calc.kh(150, 0.10) == pytest.approx(k)
    dentro += 1 / (200 * 0.0124) - 1 / (2200 * 0.012)
    assert calc.kh(150, 0.10, laminar=True) == pytest.approx(prod / (1 / 6.7 + 1.1 / math.pi * prod * 0.15 * dentro))


def test_curva_limite():
    """Ø20 cada 200 mm sin acabado: el límite cae donde la recta corta a la curva, y nunca pasa de 100 y 175 W/m²."""
    s = {"d_ext": 20, "espesor": 2}
    k = calc.kh(200, 0.0, s)
    dt = calc.salto_limite(200, k, 20, 29, s)
    assert k * dt == pytest.approx(63.1 * dt ** 0.123) and 85 < k * dt < 95
    for paso in (75, 150, 300):
        for r in (0, 0.1, 0.15):
            k = calc.kh(paso, r)
            assert k * calc.salto_limite(paso, k, 20, 29) <= 100.1
            assert k * calc.salto_limite(paso, k, 20, 35) <= 175.5
    assert calc.salto_limite(150, 4, 30, 29) == 0


def test_el_salto_cumple_las_formulas_9_y_11():
    r = calc.calcular([circuito(), circuito("C2", carga_W=720)])
    for c in r.circuitos:
        dv, dh = r.impulsion - 20, c.q / calc.kh(200, 0.10, laminar=c.laminar)
        assert r.impulsion - c.retorno == pytest.approx(3 * dh * (math.sqrt(1 + 4 * (dv - dh) / (3 * dh)) - 1), rel=5e-3)


def test_poco_caudal_va_en_laminar_y_pide_mas_agua():
    r = calc.calcular([circuito(area_m2=3, carga_W=120, longitud_m=20)])
    assert r.circuitos[0].laminar
    s = calc.salto_medio(r.impulsion, r.circuitos[0].retorno, 20)
    assert 40 == pytest.approx(calc.kh(200, 0.10, laminar=True) * s, rel=1e-3)


def test_fuera_de_la_norma_se_dice():
    with pytest.raises(ValueError, match="50 a 375"):
        calc.kh(400, 0.1)
    with pytest.raises(ValueError, match="mortero"):
        calc.kh(150, 0.1, {"mortero_m": 0.02})
    c = calc.calcular([circuito(r_acabado=0.2, mortero_m=0.026, debajo="Sin indicar")]).circuitos[0]
    assert len([a for a in c.avisos if "0,15" in a or "30 mm" in a or "debajo" in a]) == 3


def test_aislante_minimo():
    f = calc.aislante_min
    assert [f("Local calefactado", 20), f("Local sin calefactar o terreno", 10)] == [0.75, 1.25]
    assert [f("Exterior", t) for t in (3, 0, -1, -5, -6)] == [1.25, 1.25, 1.5, 1.5, 2.0]
    c = calc.calcular([circuito(debajo="Exterior", t_debajo=-3)]).circuitos[0]
    assert any("1,50" in a for a in c.avisos)


def test_sin_carga_no_se_inventa():
    with pytest.raises(ValueError, match="C1"):
        calc.calcular([circuito(carga_W=0)])


# ------------------------------------------------------------------ mediciones
def test_rollos_del_ejemplo():
    """Siete circuitos (574 m) en rollos de 120, 200 y 500: 620 m, y ninguno partido."""
    cs = [("C1", 82.2), ("C2", 55), ("C3", 71.4), ("C4", 77.6), ("C5", 103.9), ("C6", 92.5), ("C7", 91.8)]
    plan = med.rollos(cs, [120, 200, 500])
    assert sum(r.largo_m for r in plan) == 620 and len(plan) == 2
    assert sorted(n for r in plan for n, _ in r.cortes) == [n for n, _ in cs]
    assert all(r.sobrante_m >= 0 for r in plan)


def test_los_metros_totales_no_bastan():
    """Tres circuitos de 80 m son 240 m, pero de un rollo de 240 no salen con su punta."""
    assert [r.largo_m for r in med.rollos([("a", 80), ("b", 80), ("c", 80)], [240])] == [240, 240]
    assert [r.largo_m for r in med.rollos([("a", 80), ("b", 80), ("c", 80)], [240], 0)] == [240]


def test_rollos_con_muchos_circuitos_y_circuito_imposible():
    cs = [(f"C{i}", 60 + 3 * i) for i in range(20)]
    plan = med.rollos(cs, [120, 200, 500])
    assert sorted(n for r in plan for n, _ in r.cortes) == sorted(n for n, _ in cs) and all(r.sobrante_m >= 0 for r in plan)
    assert sum(r.largo_m for r in plan) < 1.15 * sum(m + 1 for _, m in cs)
    with pytest.raises(ValueError, match="C9"):
        med.rollos([("C9", 130)], [120])


OBRA = med.Obra("Colector 1", 2, [("C1 · Salón", 80.0), ("C2 · Baño", 50.0)], [("Salón", 20.0, 18.0), ("Baño", 5.0, 9.0)], 16.0,
                [150, 100])


def test_materiales_con_y_sin_fabricante():
    ms, plan = med.materiales(OBRA, med.catalogo("Orkli"))
    por = {m.referencia: m for m in ms}
    assert por["SRTBA16-200"].medicion == 130 and por["SRTBA16-200"].compra == "1 × rollo 200 m"
    assert por["SM1002S"].compra == "1 ud" and por["V-04226"].medicion == 4
    assert por["ARIMA24"].compra.startswith("22 paneles (2 cajas")          # 25 · 1,05 / 1,215 = 21,6
    assert "paso de 100 mm no encaja" in por["ARIMA24"].nota and "150 " not in por["ARIMA24"].nota
    ms, plan = med.materiales(OBRA, None)
    assert not plan and all(m.referencia in (med.PENDIENTE, "—") for m in ms)


def test_catalogos_con_fuente():
    for nombre, c in med.fabricantes().items():
        assert "http" in c["fuente"] and c["tubo"]["rollos"], nombre


def test_csv_y_bc3(tmp_path):
    ms, plan = med.materiales(OBRA, med.catalogo("Orkli"))
    ob = [("Colector 1", ms, plan, "x")]
    med.escribe_csv(ob, tmp_path / "m.csv")
    assert "SRTBA16-200" in (tmp_path / "m.csv").read_text(encoding="utf-8-sig")
    t = med.bc3(ob)
    t.encode("cp1252")
    tubo = next(x for x in t.split("\r\n") if x.startswith("~M|SR1#\\SR1.01"))
    assert "|130|" in tubo and tubo.count("\\1\\") == 2
    assert "Aditivo" not in t                              # sin medición, no va


# ------------------------------------------------------------------ IFC
def test_ifc_lleva_todos_los_datos(tmp_path):
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.util.element as ue
    from redagua.ifc_suelo import escribir
    e = tz.circuitos(SALA, (2000, 0), 200).espirales[0]
    p = [(x, y, -55.0) for x, y in e.puntos]
    partes = [tz.curvado([(0, 0, 600), (0, 0, -55), p[0]], 40), tz.curvado(p[:5], 80), tz.curvado(p[4:], 80),
              tz.curvado([p[-1], (50, 0, -55), (50, 0, 400)], 40)]
    r = calc.calcular([circuito(curvas=[(t.angulo, t.radio) for q in partes for t in q if t.radio])])
    puertos = {q.clave: (q.nombre, q.pos) for q in tz.puertos(2)}
    malla = ([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)], (0.5, 0.5, 0.5))
    g = {"id": "Col", "nombre": "Colector 1", "planta": "Baja", "mallas": [malla], "puertos": puertos, "resultado": r,
         "circuitos": [{"id": "Sala#0", "salida": 1, "sala": "Salón", "partes": partes, "calculo": r.circuitos[0], "diametro": 16.0,
                        "estado": "Correcto"}], "catalogo": None, "salidas": 2}
    ruta = str(tmp_path / "s.ifc")
    ctx = {"doc": "D", "plantas": {"Baja": {"cota": 3000.0, "guid": None}}}
    assert escribir(ruta, [g], ctx) == {"circuitos": 1, "colectores": 1}
    f = ifcopenshell.open(ruta)
    tubo, col = f.by_type("IfcPipeSegment")[0], f.by_type("IfcPipeFitting")[0]
    ps = ue.get_psets(tubo)
    c = r.circuitos[0]
    assert ps["RedAgua_Circuito"]["Caudal_total_l_h"] == pytest.approx(calc.caudal_l_h(r, c), abs=0.05)
    assert ps["RedAgua_Circuito"]["DP_critico_kPa"] == pytest.approx(c.dp_mbar / 10, abs=0.005)
    k = ps["RedAgua_Calculo"]
    assert k["DP_friccion_kPa"] + k["DP_accesorios_kPa"] == pytest.approx(k["DP_tramo_kPa"], abs=0.011)
    assert k["Paso_mm"] == 200 and k["DP_valvulas_colector_kPa"] == "PENDIENTE"
    assert ue.get_psets(col)["RedAgua_Calculo"]["Referencia"] == "PENDIENTE"
    assert ue.get_container(tubo).Name == "Baja" and ue.get_container(tubo).Elevation == 3000
    assert len(f.by_type("IfcRelConnectsPorts")) == 2 and len(f.by_type("IfcDistributionSystem")) == 2
    guids = {x.GlobalId for x in f.by_type("IfcElement")}
    escribir(ruta, [g], ctx)
    assert {x.GlobalId for x in ifcopenshell.open(ruta).by_type("IfcElement")} == guids        # se puede volver a exportar
