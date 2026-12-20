# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que pide la guía de comprobación de ventilación del Ayto. de Madrid (enero de 2026) y RedAire no comprobaba:
garaje natural (HS 3 3.1.4.1), robotizados, salida del aire (OCAS art. 20), residuos y trasteros a 15 m, escaleras
protegidas (DB-SI anejo A) y boca de expulsión híbrida (HS 3 3.2.1.5). Ejemplos resueltos a mano."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import cobertura, garage as g, garage_natural as gn, garage_outlet as go  # noqa: E402
from redaire.core import guide, locales as L, riser, zonas_hs3 as zh  # noqa: E402


def by(checks):
    return {c.item: c for c in checks}


# ------------------------------------------------------------------ cobertura
def test_punto_mas_lejano():
    # cuadrado de 10 × 10 m con una abertura en una esquina: la esquina opuesta, a 10·√2 = 14,14 m
    d, p = cobertura.farthest([(0, 0), (10, 0), (10, 10), (0, 10)], [(0, 0)])
    assert d == pytest.approx(14.142, abs=0.01) and p == (10, 10)
    assert cobertura.farthest([(0, 0), (1, 0)], [(0, 0)]) == (None, None)


# ------------------------------------------------------------------ garaje con ventilación natural
def test_garaje_pequeno_admision_y_extraccion():
    # 4 plazas, 90 m²: qv = 4 × 120 = 480 l/s; admisión y extracción 4·qv = 1.920 cm² cada una
    fd = g.FloorData("S1", 4, 90.0, altura_libre=2600.0, ventilacion="natural", abierto=True,
                     zonas=[[(0, 0), (10, 0), (10, 9), (0, 9)]])
    nat = [g.NaturalOpening("N1", 0, 4000, 0.20, z=300, alto=300, funcion="admisión", fachada="A"),
           g.NaturalOpening("N2", 0, 4000, 0.20, z=2300, alto=300, funcion="extracción", fachada="A")]
    c = by(g.check_floor(fd, [], [], 0, 2600, nat).checks)
    # bordes: 300 + 150 = 450 abajo; 2300 − 150 = 2150 arriba → 1,70 m ≥ 1,5 m
    assert c["Separación vertical admisión–extracción"].ok and "1.70" in c["Separación vertical admisión–extracción"].actual
    assert c["Área de admisión"].ok and "1920" in c["Área de admisión"].required
    assert c["Mismo cerramiento"].ok and c["Control de humo (DB-SI)"].ok
    assert "Caudal de extracción" not in c                       # natural: sin extractores
    nat[1].z = 2000                                              # 1850 − 450 = 1,40 m < 1,5 m
    assert by(g.check_floor(fd, [], [], 0, 2600, nat).checks)["Separación vertical admisión–extracción"].ok is False


def test_garaje_grande_mixtas_25_y_30_m():
    # 40 plazas, 1.000 m² (40 × 25 m): qv = 4.800 l/s → 8·qv = 38.400 cm² en cada fachada
    fd = g.FloorData("S1", 40, 1000.0, altura_libre=2600.0, ventilacion="natural",
                     zonas=[[(0, 0), (40, 0), (40, 25), (0, 25)]])
    nat = [g.NaturalOpening("A1", 0, 12500, 4.0, funcion="mixta", fachada="A"),
           g.NaturalOpening("B1", 40000, 12500, 4.0, funcion="mixta", fachada="B (opuesta a A)")]
    c = by(g.check_floor(fd, [], [], 0, 2600, nat).checks)
    assert c["Área de las mixtas de la fachada A"].ok                       # 40.000 ≥ 38.400 cm²
    # A y B a 40 m > 30 m y sin equidistante: NO CUMPLE; el punto (20, 0) está a √(20² + 12,5²) = 23,6 m
    assert c["Abertura equidistante"].ok is False
    assert c["Distancia a la abertura mixta más próxima"].ok
    assert c["Control de humo (DB-SI)"].ok is None                          # sin decir si es abierto
    nat.append(g.NaturalOpening("E1", 20500, 25000, 4.0, funcion="mixta", fachada="equidistante"))
    # |20,5 − 19,5| = 1 m ≤ 5 % de 40 m = 2 m → vale
    assert by(g.check_floor(fd, [], [], 0, 2600, nat).checks)["Abertura equidistante"].ok
    assert gn.equidistant_ok((0, 0), (40, 0), (22.1, 5)) is False           # 22,6 − 18,6 = 4 m > 2 m


def test_garaje_grande_sin_mixtas_no_cumple():
    fd = g.FloorData("S1", 20, 500.0, ventilacion="natural", abierto=False)
    nat = [g.NaturalOpening("N1", 0, 0, 1.0, funcion="admisión", fachada="A")]
    c = by(g.check_floor(fd, [], [], 0, None, nat).checks)
    assert c["Aberturas de admisión y extracción sin mixtas"].ok is False
    assert c["Control de humo (DB-SI)"].ok is False                         # no es abierto


# ------------------------------------------------------------------ robotizado y salida del aire
def test_robotizado_y_salida_a_calzada():
    # 1.000 m² × 2,6 m = 2.600 m³: 3 ren/h = 2.167 l/s; 1 ren/h = 722 l/s
    fd = g.FloorData("S1", 40, 1000.0, altura_libre=2600.0, municipio="Madrid", robotizado=True,
                     cuadros_bomberos=1)
    fan = g.Fan("V1", "R1", "extraccion", 7200.0,
                outlet=go.Outlet("V1", "calzada", bajo_rasante=True, rejilla_m2=0.4))
    ops = [g.Opening("r", 0, 0, 2400, "extraccion", 7200.0), g.Opening("a", 0, 0, 400, "admision", 6000.0)]
    c = by(g.check_floor(fd, ops, [fan], 1, 2600).checks)
    assert c["Extracción de humo (robotizado)"].ok is False                 # 2.000 l/s < 2.167 l/s
    assert c["Ventilación permanente (robotizado)"].ok
    assert c["Inmisión por la parte inferior (robotizado)"].ok             # 400 < 1.300 mm
    assert c["Cuadro de mandos para bomberos (robotizado)"].ok is None     # dibujado: mirar dónde
    # 7.200 m³/h / 3.600 / 0,4 m² = 5 m/s > 4 m/s; la mínima es 7.200 / 3.600 / 4 = 0,5 m²
    assert c["V1: velocidad de salida por la rejilla"].ok is False
    assert go.min_grille_m2(7200.0) == pytest.approx(0.5)


def test_salida_en_cubierta_y_zona_pisable():
    o = go.Outlet("V1", "cubierta", sobre_edificios_m=1.2, dist_hueco_m=5.0, obst_h_m=2.0, obst_d_m=3.0,
                  sobre_obst_m=0.5)
    c = by(go.check(o))
    assert c["V1: altura sobre los edificios"].ok and c["V1: distancia a tomas, ventanas y zonas con personas"].ok
    assert c["V1: obstáculo en la cubierta"].ok is False                    # 3 m < 2 × 2 = 4 m y solo 0,5 m encima
    o.obst_d_m = 4.0
    assert by(go.check(o))["V1: obstáculo en la cubierta"].ok
    p = go.Outlet("V2", "zona pisable", altura_m=2.5, dist_hueco_m=14.0, vertical=True, proteccion=True)
    assert by(go.check(p))["V2: distancia al hueco receptor"].ok is False   # 14 < 15 m
    assert by(go.check(p, madrid=False))["Salida del aire de V2"].ok is False  # fuera de Madrid: a cubierta
    assert by(go.check(go.Outlet("V3")))["Salida del aire de V3"].ok is None
    assert go.hint(go.Outlet("V3")).startswith("Falta")


# ------------------------------------------------------------------ residuos, trasteros y escaleras
def test_residuos_natural_mixtas_y_separacion():
    poly = [(0, 0), (20000, 0), (20000, 4000), (0, 4000)]
    v = [zh.Vent("M1", 0, 2000, 1500, 400, "mixta", 500.0)]
    it = {i[0]: i for i in zh.residuos_trasteros("basuras", True, poly, v)}
    assert it["Aberturas mixtas del almacén"][1] == "NO CUMPLE"               # una sola
    assert it["Distancia a la abertura mixta más próxima"][1] == "NO CUMPLE"  # (20, 0)–(0, 2): 20,1 m > 15 m
    v.append(zh.Vent("M2", 20000, 2000, 1500, 400, "mixta", 500.0))
    it = {i[0]: i for i in zh.residuos_trasteros("basuras", True, poly, v)}
    assert it["Aberturas mixtas del almacén"][1] == "CUMPLE" and it["Distancia a la abertura mixta más próxima"][1] == "CUMPLE"


def test_residuos_separacion_a_mano():
    # inferior centro 300, alto 200 → borde superior 400; superior centro 2.000, alto 200 → borde inferior 1.900
    v = [zh.Vent("I", 0, 0, 300, 200, "inferior"), zh.Vent("S", 0, 0, 2000, 200, "superior")]
    it = {i[0]: i for i in zh.residuos_trasteros("basuras", True, [(0, 0), (1, 0), (1, 1)], v)}
    assert it["Separación vertical admisión–extracción"][1] == "CUMPLE"       # 1,50 m
    v[1].z = 1800                                                            # 1,30 m
    it = {i[0]: i for i in zh.residuos_trasteros("basuras", True, [(0, 0), (1, 0), (1, 1)], v)}
    assert it["Separación vertical admisión–extracción"][1] == "NO CUMPLE"


def test_trasteros_mecanicos_15_m_y_paso():
    poly = [(0, 0), (40000, 0), (40000, 3000), (0, 3000)]
    it = {i[0]: i for i in zh.residuos_trasteros("trasteros", False, poly, [], ext_xy=[(10000, 1500)],
                                                 sup_xy=[(30000, 1500)], sep_paso_mm=1600)}
    # puntos más lejanos: (0, 0) o (40, 3) a √(10² + 1,5²) = 10,1 m ≤ 15
    assert it["Distancia a la abertura más próxima (zona común)"][1] == "CUMPLE"
    assert it["Aberturas de paso de cada trastero"][1] == "CUMPLE"
    it = {i[0]: i for i in zh.residuos_trasteros("trasteros", False, poly, [], ext_xy=[(5000, 1500)])}
    assert it["Distancia a la abertura más próxima (zona común)"][1] == "NO CUMPLE"   # (40, 0): 35 m
    assert it["Aberturas de paso de cada trastero"][1] == "PENDIENTE"


def test_escalera_protegida():
    # 12 m² × 3 m = 36 m³ → 50 × 36 = 1.800 cm² por conducto y por rejilla
    r = L.Room("E", "escalera_protegida", area=12.0, height=3.0, smoke_mode="conductos", duct_cm2=2000.0,
               duct_ratio=5.0)
    nd = L.requirement(r)
    assert nd.adm_cm2 == pytest.approx(1800.0) and nd.fire.level == ""
    assert L.natural_openings_need(r)[0] == pytest.approx(1800.0)
    vents = [zh.Vent("I", 0, 0, 400, 400, "inferior", 1900.0), zh.Vent("S", 0, 0, 2400, 400, "superior", 1700.0)]
    it = {i[0]: i for i in zh.smoke("conductos", r.smoke_volume(), duct_cm2=2000.0, ratio=5.0, vents=vents)}
    assert it["Sección útil de cada conducto (entrada y salida)"][1] == "CUMPLE"
    assert it["Relación de lados del conducto"][1] == "NO CUMPLE"            # 5 > 4
    assert it["Altura de la rejilla de entrada"][1] == "CUMPLE"              # 400 + 200 = 600 < 1.000
    assert it["Altura de la rejilla de salida"][1] == "CUMPLE"               # 2.400 − 200 = 2.200 > 1.800
    assert it["Sección útil de la rejilla de salida"][1] == "NO CUMPLE"      # 1.700 < 1.800
    assert {i[0]: i for i in zh.smoke("ventanas", 36.0, window_m2=0.8)}["Ventanas o huecos al exterior"][1] == "NO CUMPLE"
    assert zh.smoke("presión diferencial", 36.0)[0][1] == "PENDIENTE"
    c = L.check("E", r, 0.0, 0.0)
    assert [i[1] for i in c.items if i[1] != "NOTA"] == []                  # sus partidas las pone gui/zonas.py


# ------------------------------------------------------------------ boca de expulsión
def test_boca_hibrida_y_mecanica():
    assert riser.required_up(False, False)[0] is None                       # mecánica: el HS 3 no fija altura
    # híbrida: obstáculo de 1,5 m a 1 m → 1,3 × 1,5 = 1,95 m; de 2,5 m a 6 m → 2,5 m
    need, why = riser.required_up(True, False, [(1.5, 1.0), (2.5, 6.0), (9.0, 12.0)])
    assert need == pytest.approx(2500.0) and len(why) == 3
    assert riser.required_up(True, True)[0] == pytest.approx(2000.0)
    rows = [("P0", 0.0, 2700.0)]
    p = riser.roof_plan(rows, 1000.0, 300.0, hybrid=True, obstacles=[(1.5, 1.0)], up_mm=1500.0)
    assert p.ok is False and p.need_up == pytest.approx(1950.0) and "NO CUMPLE" in p.notes[0]
    p = riser.roof_plan(rows, 1000.0, 300.0)
    assert p.ok and p.z_top - p.z_roof == pytest.approx(1000.0) and "no fija" in p.notes[0]


# ------------------------------------------------------------------ Pasos
def test_pasos_garaje_salida_y_natural():
    st = {"garaje_datos": True, "zonas_garaje": 1, "equipos": 2, "lineas": 4, "terminales": 8, "admision": 4,
          "co_detectores": 5, "co_central": 1, "cuadro_mando": 1, "extractores": 2, "salidas": 1}
    assert guide.next_step(st, "garaje").key == "salida"
    st["salidas"] = 2
    assert guide.next_step(st, "garaje").key == "calcular"
    nat = {"garaje_datos": True, "zonas_garaje": 1, "admision": 4, "garaje_natural": True}
    assert guide.next_step(nat, "garaje").key == "revisar"
