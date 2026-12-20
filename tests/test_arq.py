# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconocer el plano de arquitectura (core/arq.py y textos/bloques de core/dxf.py) con planos inventados."""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import planos_sinteticos as P  # noqa: E402
from redaire.core import arq, dxf  # noqa: E402


def test_textos_mtext_y_bloques():
    d = dxf.parse(P.vivienda())
    txt = {t.text for t in d.texts}
    assert {"DORMITORIO 1", "S=17,89 m²", "COCINA Su: 17,34 m2", "SALÓN-COMEDOR"} <= txt
    assert dxf.clean_mtext(r"{\fArial|b1;BAÑO}\PS=4,10 m\U+00B2") == "BAÑO S=4,10 m²"
    g = dxf.parse(P.garaje())
    coches = [b for b in g.inserts if b.name == "COCHE_TURISMO"]
    assert len(coches) == 6 and coches[0].size == pytest.approx((4400, 1800))
    assert g.count > 0 and "TEXT" not in g.skipped


def test_capas_por_nombre_y_por_contenido():
    assert arq.role_by_name("A-WALL") == "muros" and arq.role_by_name("TABIQUERIA") == "muros"
    assert arq.role_by_name("CARPINTERIA") == "ventanas"           # CAR no es coche
    assert arq.role_by_name("A-DOOR") == "puertas" and arq.role_by_name("S-COLS") == "estructura"
    assert arq.role_by_name("A-ANNO-DIMS") == "cotas" and arq.role_by_name("A-AREA-IDEN") == "textos"
    assert arq.role_by_name("SUPUTIL") == "superficies" and arq.role_by_name("C-PRKG") is None
    assert arq.name_says("APA_Plazas_Coche - General-12-S02_USOS Y SUPERFICIES", ("coches", "plazas"))
    assert not arq.name_says("APA_AnchoCalle_v02", ("coches", "plazas"))
    d = dxf.parse(P.garaje().replace("PLAZAS", "C-PRKG"))
    g = {x.layer: x for x in arq.classify_layers(d)}
    assert g["C-PRKG"].role == "plazas" and "rayas" in g["C-PRKG"].why
    mem = arq.classify_layers(d, {"C-PRKG": "otros"})
    assert next(x for x in mem if x.layer == "C-PRKG").why == "elegido por ti en otro plano"


def test_pinchar_dentro_de_locales_con_puertas_y_pilar():
    d = dxf.parse(P.vivienda())
    roles = arq.roles_dict(arq.classify_layers(d))
    layers, how = arq.boundary_layers(d, roles)
    assert set(layers) == {"A-MUROS", "A-PUERTAS", "S-COLS"} and "A-ROTULOS" not in how
    pls = [pl for n in layers for pl in d.layers[n]]
    dorm = arq.region_at(pls, (1500, 2000))
    # 4,75 × 3,75 m + el hueco de la puerta del tabique (0,10 × 0,80): la puerta se cierra por su hoja
    assert dorm.area_m2 == pytest.approx(4.75 * 3.75 + 0.08, abs=0.01) and dorm.doors_closed == 2
    salon = arq.region_at(pls, (6500, 6000))
    assert salon.area_m2 == pytest.approx(4.65 * 7.5, abs=0.01)
    assert len(salon.holes) == 1 and salon.holes_m2 == pytest.approx(0.09, abs=1e-3)
    assert salon.net_m2 == pytest.approx(salon.area_m2 - 0.09)
    assert arq.region_at(pls, (-500, -500)) is None                  # fuera del edificio


def test_puerta_sin_hoja_se_cierra_por_los_dos_radios():
    sq = [[(0, 0), (3000, 0), (3000, 1000)], [(3000, 1800), (3000, 3000), (0, 3000), (0, 0)]]
    arc = [(3000 + 800 * math.cos(math.pi / 2 * k / 9), 1000 + 800 * math.sin(math.pi / 2 * k / 9))
           for k in range(10)]                                       # arco de 90° sin hoja dibujada
    r = arq.region_at(sq + [arc], (1500, 1500))
    assert r is not None and r.area_m2 < 9.0 + 0.6


def test_contar_plazas_por_tres_vias():
    d = dxf.parse(P.garaje())
    roles = arq.roles_dict(arq.classify_layers(d))
    pc = arq.count_parking(d, roles)
    assert len(pc.blocks) == 6 and len(pc.rects) == 4 and len(pc.plazas) == 24 and len(pc.motos) == 1
    assert len(pc.numbers) == 10 and "rayas" in pc.summary()
    # solo dentro de una zona (la fila de abajo)
    zona = [(0, 0), (40000, 0), (40000, 6000), (0, 6000)]
    assert len(arq.count_parking(d, roles, [zona]).plazas) == 10


def test_plazas_cerradas_con_lineas_sueltas_y_pasillo_entre_plazas():
    """Plano tipo Revit: cada plaza son 4 líneas sueltas (el lado cortado por el número) y entre dos plazas
    sueltas hay un pasillo de 2,5 m que NO es una plaza."""
    segs = []

    def plaza(x):
        segs.extend([[(x, 0), (x + 2400, 0)], [(x, 5000), (x + 2400, 5000)], [(x, 0), (x, 2000)],
                     [(x, 2450), (x, 5000)], [(x + 2400, 0), (x + 2400, 5000)]])
    for x in (0, 2400, 4800, 9800):                                  # 3 seguidas, pasillo, 1 suelta
        plaza(x)
    d = dxf.Drawing(layers={"PLAZAS": segs})
    pc = arq.count_parking(d, {"PLAZAS": "plazas"})
    assert len(pc.plazas) == 4


def test_rotulos_de_locales_y_superficie_escrita():
    assert arq.room_kind("DORMITORIO PPAL.") == "dormitorio_principal"
    assert arq.room_kind("Dorm. 2") == "dormitorio" and arq.room_kind("HAB 3") == "dormitorio"
    assert arq.room_kind("SALÓN-COMEDOR") == "estar" and arq.room_kind("COCINA-COMEDOR") == "cocina_comedor"
    assert arq.room_kind("BAÑO 2") == "bano" and arq.room_kind("ASEO") == "aseo" and arq.room_kind("W.C.") is None
    assert arq.room_kind("TERRAZA") == "" and arq.room_kind("1200x350") is None
    assert arq.area_in("S=12,35 m²") == 12.35 and arq.area_in("Su: 7.5") == 7.5 and arq.area_in("1200x350") is None
    d = dxf.parse(P.vivienda())
    lbs = arq.room_labels(d, arq.roles_dict(arq.classify_layers(d)))
    kinds = {lb.kind: lb.area_written for lb in lbs}
    assert kinds == {"dormitorio": 17.89, "cocina": 17.34, "estar": None}
    assert arq.dwelling_names(d) == ["1ºA"]
