# SPDX-License-Identifier: GPL-3.0-or-later
"""Alinear solas las plantas (core/alinear.py) con planos inventados."""
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from redaire.core import alinear as al  # noqa: E402
from redaire.core import dxf  # noqa: E402

from planos_sinteticos import PILARES  # noqa: E402


def rect(x, y, a, b):
    return [(x, y), (x + a, y), (x + a, y + b), (x, y + b), (x, y)]


def plano(pilares=PILARES, lado=400.0, ascensor=(18000, 8000), capa="PILARES", muros=True):
    """Planta con sus pilares, el ascensor con su aspa y su rótulo, una escalera y la fachada."""
    d = dxf.Drawing()
    for x, y in pilares:
        d.add(capa, rect(x - lado / 2, y - lado / 2, lado, lado))
    if ascensor:
        x, y = ascensor
        d.add("NUCLEO", rect(x, y, 1600, 1800))
        d.add("NUCLEO", [(x, y), (x + 1600, y + 1800)])
        d.add("NUCLEO", [(x + 1600, y), (x, y + 1800)])
        d.texts.append(dxf.Text("ROTULOS", "ASCENSOR", (x + 800, y + 900), 200))
    for k in range(9):
        d.add("NUCLEO", [(23000 + 280 * k, 8000), (23000 + 280 * k, 9100)])
    if muros:
        d.add("MUROS", rect(-300, -300, 40600, 20600))
    return d


def mueve(d, escala=1.0, giro=0.0, dx=0.0, dy=0.0):
    c = al.Colocacion(escala, giro, dx, dy)
    e = dxf.Drawing()
    e.layers = {n: [[c.aplica(p) for p in pl] for pl in pls] for n, pls in d.layers.items()}
    e.texts = [dxf.Text(t.layer, t.text, c.aplica(t.pos), t.height * escala) for t in d.texts]
    return e


def error(c, escala, giro, dx, dy):
    """Lo que se separa la colocación hallada de deshacer el movimiento conocido (mm)."""
    m = al.Colocacion(escala, giro, dx, dy)
    return max(math.dist(c.aplica(m.aplica(p)), p) for p in PILARES)


def test_reconoce_pilares_ascensor_y_escalera():
    r = al.rasgos(plano())
    assert len(r.pilares) == 32 and r.pilares[0].a == pytest.approx(400)
    assert sorted(n.tipo for n in r.nucleos) == ["ascensor", "escalera"]
    asc = next(n for n in r.nucleos if n.tipo == "ascensor")
    assert asc.caja == pytest.approx((18000, 8000, 19600, 9800)) and "ASCENSOR" in asc.porque
    assert r.resumen() == "32 pilares, 1 ascensor y 1 escalera"


def test_hueco_sin_rotulo_se_dice_lo_que_es():
    d = plano()
    d.texts.clear()
    assert sorted(n.tipo for n in al.rasgos(d).nucleos) == ["escalera", "hueco"]       # no se inventa que sea ascensor


def test_pilares_de_lineas_sueltas():
    d = dxf.Drawing()
    for x, y in PILARES:
        pl = rect(x, y, 300, 500)
        for a, b in zip(pl, pl[1:]):
            d.add("S-COLS", [a, b])
    r = al.rasgos(d)
    assert len(r.pilares) == 32 and (r.pilares[0].a, r.pilares[0].b) == pytest.approx((300, 500))


def test_mismas_coordenadas_ya_cuadra():
    p = al.alinear(al.rasgos(plano()), al.rasgos(plano(lado=300)))          # arriba, pilares más finos
    assert p.estado == "igual" and p.mueve == pytest.approx(0, abs=0.01) and p.opciones[0].bien == 32


@pytest.mark.parametrize("t", [(1, 0, 52.0, -38.0), (1, 0, 95000.0, 1200.0), (1, 90, -4000.0, 700.0), (1, 180, 0.0, 0.0),
                               (1, 33.3, 123456.0, -9876.0), (0.001, -7.25, 45.0, 12.0), (0.1, 0, 300.0, 0.0)])
def test_desplazado_girado_y_en_otras_unidades(t):
    p = al.alinear(al.rasgos(plano()), al.rasgos(mueve(plano(PILARES[:-6]), *t)))
    assert p.estado == "clara", p.texto
    assert error(p.opciones[0], *t) < 1.0
    assert p.opciones[0].nucleos == 2 and p.opciones[0].sep_asc < 1.0


def test_pilares_que_cambian_de_medida_por_un_lado_no_estropean_el_ajuste():
    d = plano(PILARES[8:])
    for x, y in PILARES[:8]:                                                # estos crecen 200 mm hacia un lado
        d.add("PILARES", rect(x - 200, y - 200, 600, 400))
    p = al.alinear(al.rasgos(plano()), al.rasgos(mueve(d, 1, 0, 500, 300)))
    c = p.opciones[0]
    assert p.estado == "clara" and error(c, 1, 0, 500, 300) < 1.0
    assert (c.pares, c.bien) == (32, 24) and c.maximo == pytest.approx(100, abs=1)


def test_los_ascensores_no_dicen_lo_mismo_que_los_pilares():
    """Pasa en obra: el plano trae la estructura movida respecto a la arquitectura. No se decide en silencio."""
    otro = plano([(x + 140, y - 40) for x, y in PILARES])
    p = al.alinear(al.rasgos(plano()), al.rasgos(otro))
    assert p.estado == "dudosa" and "ascensor" in p.texto and "146 mm" in p.texto
    por_pilar, por_ascensor = p.opciones
    assert (por_pilar.dx, por_pilar.dy) == pytest.approx((-140, 40)) and por_ascensor.con == "ascensores"
    assert (por_ascensor.dx, por_ascensor.dy) == pytest.approx((0, 0), abs=0.01)


def test_cuadricula_regular_con_menos_pilares_es_dudosa():
    """Un plano con parte de una cuadrícula regular casa igual en varios sitios: se pregunta."""
    todo = [(x * 5000, y * 5000) for x in range(8) for y in range(4)]
    a = al.rasgos(plano(todo, ascensor=None, muros=False))
    b = plano([(x * 5000, y * 5000) for x in range(4) for y in range(4)], ascensor=None, muros=False)
    b.layers.pop("NUCLEO")
    a.nucleos.clear()
    p = al.alinear(a, al.rasgos(b))
    assert p.estado == "dudosa" and len(p.opciones) > 1 and "más de una" in p.texto
    # un punto lo resuelve: el pilar (0, 0) del plano es el (15000, 0) de la referencia, pinchado con 300 mm de error
    c = al.con_punto(a, al.rasgos(b), al.Colocacion(), (0, 0), (15250, -160))
    assert (c.dx, c.dy) == pytest.approx((15000, 0), abs=0.01) and c.bien == 16


def test_sin_nada_en_comun():
    vacio = dxf.Drawing()
    vacio.add("0", [(0, 0), (1000, 0)])
    p = al.alinear(al.rasgos(plano()), al.rasgos(vacio))
    assert p.estado == "sin_datos" and not p.opciones
    c = al.con_punto(al.rasgos(plano()), al.rasgos(vacio), al.Colocacion(), (0, 0), (700, 300))
    assert (c.dx, c.dy) == (700, 300)                                         # el punto, tal cual


def test_sin_pilares_usa_las_esquinas_de_los_muros():
    def casa(dx=0, dy=0):
        d = dxf.Drawing()
        for x, y, a, b in ((0, 0, 9100, 7300), (9250, 0, 4100, 5200), (0, 7450, 6200, 3900), (6350, 7450, 2900, 3900)):
            d.add("TABIQUES", [(px + dx, py + dy) for px, py in rect(x, y, a, b)])
        return d
    p = al.alinear(al.rasgos(casa()), al.rasgos(casa(31000, -4000)))
    assert p.estado == "clara" and p.opciones[0].con == "esquinas de muros"
    assert (p.opciones[0].dx, p.opciones[0].dy) == pytest.approx((-31000, 4000), abs=0.01)


def test_tres_plantas_se_encadenan_por_las_vecinas():
    """La de arriba no comparte pilares con la de abajo, pero sí con la de en medio."""
    abajo, medio, arriba = PILARES[:16], PILARES[8:24], PILARES[16:]
    L = [al.rasgos(mueve(plano(p, ascensor=None, muros=False), 1, 0, dx, 0))
         for p, dx in ((abajo, 0), (medio, 50000), (arriba, -70000))]
    for r in L:
        r.nucleos.clear()
        r.esquinas.clear()
    out = al.alinear_todas(L, [al.Colocacion()] * 3, 0)
    assert [p.estado for p in out] == ["referencia", "clara", "clara"]
    assert out[1].opciones[0].dx == pytest.approx(-50000, abs=0.01) and out[2].opciones[0].dx == pytest.approx(70000, abs=0.01)


def test_referencia_propuesta():
    r = [al.rasgos(plano(PILARES[:n])) for n in (10, 32, 20)]
    assert al.elige_base(r) == 1 and al.elige_base(r, [0]) == 0                # manda la que ya tiene cosas dibujadas
