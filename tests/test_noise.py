# SPDX-License-Identifier: GPL-3.0-or-later
"""Ruido: potencia sonora de los ventiladores (fichas EasyVent), nivel al exterior y en un local, límites del
RD 1367/2007 y silenciador propuesto."""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import fan_sound as fs  # noqa: E402
from redaire.core import noise as nz  # noqa: E402


def test_espectro_de_la_ficha_en_su_punto():
    s = fs.from_catalog("S&P CHAT", "CHAT/4-630-N 3kW (400ºC/2h)", "50 Hz", 11282, 359)
    assert s.status == "FICHA"
    assert s.lwa["descarga"] == [62, 73, 73, 78, 84, 83, 77, 70]
    assert s.total_a("aspiracion") == pytest.approx(86, abs=0.6)     # total de la ficha: 86 dB(A)
    assert s.total_a("descarga") == pytest.approx(88, abs=0.6)
    assert s.total_a("radiado") == pytest.approx(71, abs=0.6)


def test_ficha_con_solo_aspiracion_y_semejanza():
    s = fs.from_catalog("S&P CHGT", "CHGT/4-710-5 (400ºC/2h)", "18°", 8937 * 2, 279)
    assert s.status == "ESTIMADO" and s.lwa["descarga"] == s.lwa["aspiracion"]
    assert s.lwa["aspiracion"][4] == pytest.approx(84 + 10 * math.log10(2), abs=0.05)
    assert any("descarga igual" in n for n in s.notes)


def test_modelo_sin_ficha_se_estima_con_la_serie():
    s = fs.from_catalog("S&P CHGT", "CHGT/4-630-6 (300ºC/2h - 400ºC/2h)", "20°", 6000, 250)
    assert s.status == "ESTIMADO" and len(s.lwa["descarga"]) == 8
    # nivel específico medio de las 4 fichas CHGT de 4 polos (≈ 34 dB)
    assert fs.specific_level(s.total_a("descarga"), 6000, 250) == pytest.approx(34.4, abs=0.6)


def test_serie_sin_datos_acusticos_lo_pide():
    s = fs.from_catalog("Casals BOX-RLF", "cualquiera", None, 5000, 300)
    assert s.status == "PENDIENTE" and not s.lwa and "EspectroLwA" in s.notes[0]
    own = fs.from_user([60, 70, 75, 78, 80, 78, 72, 65])
    assert own.status == "PROPIO" and own.lwa["descarga"][4] == 80
    assert fs.from_user([1, 2, 3]) is None


def test_ponderacion_a_ida_y_vuelta():
    lwa = [62, 73, 73, 78, 84, 83, 77, 70]
    assert fs.to_lwa(fs.to_lw(lwa)) == pytest.approx(lwa)


def test_limites_rd_1367():
    assert nz.limit("exterior", "a: residencial", "noche")[0] == 45
    assert nz.limit("exterior", "b: industrial", "dia")[0] == 65
    assert nz.limit("colindante", "Residencial: dormitorios", "noche")[0] == 25
    assert nz.limit("colindante", "Sanitario: dormitorios", "tarde")[0] == 25
    assert nz.limit("interior", "Vivienda: estancias", "dia")[0] == 45
    assert "anexo III, tabla B1" in nz.limit("exterior", "a: residencial", "noche")[1]
    assert nz.limit("exterior", "no existe", "noche")[0] is None


def test_exterior_divergencia_y_fachada():
    lw = [80.0] * 8
    one = nz.outdoor([nz.Source("a", lw, 10.0, 0.0)])
    assert one.lp[0] == pytest.approx(80 - 20 - 11)
    two = nz.outdoor([nz.Source("a", lw, 10.0, 6.0)])
    assert two.lpa - one.lpa == pytest.approx(6.0)
    lev = nz.check(two, "exterior", "a: residencial", "noche")
    assert lev.status == "NO CUMPLE" and lev.need() == pytest.approx(lev.lpa - 45)


def test_local_campo_directo_y_reverberado():
    lw = [-99.0] * 8
    lw[4] = 40.0                                       # 40 dB a 1 kHz
    lev = nz.in_room([nz.Source("d", lw, 2.0, 2.0)], 20.0, 2.7, 0.6)
    rc = nz.room_constant(20.0, 2.7, 0.6)
    assert lev.lpa == pytest.approx(40 + 10 * math.log10(2 / (4 * math.pi * 4) + 4 / rc), abs=0.01)
    # dos bocas iguales: +3 dB
    lev2 = nz.in_room([nz.Source("d", lw, 2.0, 2.0)] * 2, 20.0, 2.7, 0.6)
    assert lev2.lpa - lev.lpa == pytest.approx(3.01, abs=0.01)


def test_silenciador_propuesto_hace_cumplir():
    s = fs.from_catalog("S&P CHAT", "CHAT/4-630-N 3kW (400ºC/2h)", "50 Hz", 11282, 359)
    src = [nz.Source("descarga", s.lw("descarga"), 15.0, 6.0)]
    ev = lambda x: nz.check(nz.outdoor(x), "exterior", "a: residencial", "noche")  # noqa: E731
    assert ev(src).status == "NO CUMPLE"
    sel, lev = nz.suggest_silencer(src, 0, 11282, ev)
    assert sel is not None and lev.status == "CUMPLE" and sel.dp is not None
    att = nz.attenuate([80.0] * 8, sel.attenuation)
    assert att[0] == pytest.approx(80 - 0.5 * sel.attenuation[125])


def test_reflexion_final_une_en_12354_5():
    from redaire.core import duct_noise as dn
    d = dn.end_reflection(0.25 * 0.25, 2 * math.pi)
    assert all(a > b for a, b in zip(d, d[1:]))           # baja con la frecuencia
    assert d[0] > 10 and d[-1] < 0.05
    k = 2 * math.pi * 125 / dn.C0
    assert d[1] == pytest.approx(10 * math.log10(1 + 2 * math.pi / (4 * k * k * 0.0625)))
    # boca en el centro del recinto (4π): más reflexión que en una pared
    assert dn.end_reflection(0.0625, 4 * math.pi)[1] > d[1]
    assert dn.fan_side("impulsion") == "descarga" and dn.fan_side("extraccion") == "aspiracion"


def test_absorcion_y_reverberacion_une_en_12354_6():
    a = nz.absorption(20.0, 2.7, "Pavimento reflectante (PVC, parquet pegado)",
                      "Hormigón, ladrillo guarnecido o yeso", "Hormigón, ladrillo guarnecido o yeso")
    assert len(a) == 8
    # 1 kHz: 20·0,05 + 20·0,02 + paredes 4·√20·2,7·0,02 + aire 4·1,0e-3·54
    assert a[4] == pytest.approx(20 * 0.05 + 20 * 0.02 + 4 * math.sqrt(20) * 2.7 * 0.02 + 4e-3 * 54, rel=1e-6)
    t = nz.reverberation(20.0, 2.7, a)
    assert t[4] > 3                                           # local desnudo: muy reverberante
    a2 = nz.absorption(20.0, 2.7, "Pavimento reflectante (PVC, parquet pegado)",
                       "Hormigón, ladrillo guarnecido o yeso", nz.OWN_ALPHA, own_alpha=0.7, people=3)
    assert nz.reverberation(20.0, 2.7, a2)[4] < 0.6
    lw = [-99.0] * 8
    lw[4] = 40.0
    hard = nz.in_room([nz.Source("d", lw, 2.0, 2.0)], 20.0, 2.7, a_bands=a)
    soft = nz.in_room([nz.Source("d", lw, 2.0, 2.0)], 20.0, 2.7, a_bands=a2)
    assert hard.lpa > soft.lpa + 3 and "UNE-EN 12354-6" in soft.notes[0]


def test_codos_ufc():
    from redaire.core import duct_noise as dn
    assert dn.ELBOW_UNLINED == (1.0, 2.0, 3.0, 3.0, 3.0, 3.0, 3.0, 3.0) and "7-6" in dn.SRC_ELBOW


def test_directividad_vdi_2081():
    q = nz.directivity_q("techo o pared", 0.09)
    assert q[0] == pytest.approx(7.88 + (1.70 - 7.88) / (1 + (63 * 0.3 / 121.19) ** 1.28), rel=1e-9)
    assert all(a < b for a, b in zip(q, q[1:])) and 1.7 < q[0] < q[-1] < 7.88
    lw = [-99.0] * 8
    lw[4] = 40.0
    near = nz.in_room([nz.Source("d", lw, 1.0, q)], 20.0, 2.7)
    flat = nz.in_room([nz.Source("d", lw, 1.0, 2.0)], 20.0, 2.7)
    assert near.lpa > flat.lpa                 # a 1 kHz la boca ya es directiva: más nivel en su eje
