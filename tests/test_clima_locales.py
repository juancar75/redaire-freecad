# SPDX-License-Identifier: GPL-3.0-or-later
"""Caudal de los locales climatizados: ocupación (DB-SI), aire exterior (RITE, IDA) y reparto en difusores."""
from redaire.core import clima_locales as C
from redaire.core import guide


def test_oficina_de_100_m2():
    r = C.caudal_local("clima_oficinas", 100)
    assert r.personas == 10 and r.estimada                     # SI 3 tabla 2.1: 10 m²/persona
    assert r.aire_exterior_m3h == 450.0 and r.q_m3h == 450.0    # IDA 2: 12,5 l/s·p × 10 = 125 l/s
    assert any("RITE" in s for s in r.sources) and any("DB-SI" in s for s in r.sources)


def test_personas_del_proyecto_y_carga_mayor():
    r = C.caudal_local("clima_oficinas", 100, personas=4)
    assert r.personas == 4 and not r.estimada and r.q_m3h == 180.0
    assert C.caudal_local("clima_oficinas", 100, carga_m3h=900).q_m3h == 900.0


def test_gimnasio_ida3():
    r = C.caudal_local("clima_gimnasio", 50, personas=10)
    assert r.aire_exterior_m3h == 288.0                         # IDA 3: 8 l/s·p


def test_viviendas_solo_carga():
    r = C.caudal_local("clima_viviendas", 50, carga_m3h=300)
    assert r.aire_exterior_m3h == 0 and r.q_m3h == 300 and r.notes


def test_reparto_por_difusor():
    assert C.por_difusor(450, 4) == 120.0


def test_pasos_de_climatizacion():
    keys = [s.key for s in guide.STEPS_CLIMA]
    assert keys.index("plantas") < keys.index("locales_clima") < keys.index("equipo")
    assert keys.index("terminales") < keys.index("flexible") < keys.index("caudal_locales") < keys.index("calcular")
    hechos = guide.done_steps({"locales_clima": 2, "redes": 1, "redes_flex": 1})
    assert hechos["locales_clima"] and hechos["flexible"] and not hechos["caudal_locales"]
    assert guide.done_steps({"locales_clima": 2, "caudal_locales": True})["caudal_locales"]
