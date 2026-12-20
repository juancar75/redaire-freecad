# SPDX-License-Identifier: GPL-3.0-or-later
"""Suelo en pendiente bajo los conductos: solo aviso de altura libre (Juancar, 2026-12-19)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core.slope import FloorSlope, floor_under  # noqa: E402

RAMPA = FloorSlope("Rampa", [(4000, -3000), (10000, -3000), (10000, 3000), (4000, 3000)],
                   (4000, 0, 0.0), (10000, 0, 600.0))          # sube 0,60 m en 6 m: 10 %


def test_plano_de_la_pendiente():
    assert abs(RAMPA.percent - 10.0) < 1e-9
    assert abs(RAMPA.z_at(7000, 2000) - 300.0) < 1e-9          # horizontal en perpendicular
    assert RAMPA.z_at(12000, 0) == 600.0                        # no extrapola más allá del punto alto


def test_suelo_mas_alto_bajo_el_tramo():
    z, s = floor_under((0, 0, 2450), (3000, 0, 2450), 0.0, [RAMPA])
    assert z == 0.0 and s is None                               # fuera de la zona: cota de la planta
    z, s = floor_under((0, 0, 2450), (12000, 0, 2450), 0.0, [RAMPA])
    assert s is RAMPA and 590.0 <= z <= 600.0


def test_el_calculo_avisa_y_no_cambia_el_conducto():
    from redaire.core import Network, solve
    from redaire.core.model import Settings

    def red(slopes):
        net = Network.from_lines([((0, 0, 2800), (12000, 0, 2800))], Settings(shape="rectangular", circuit_name="EXT"))
        net.set_source((0, 0, 2800))
        net.add_terminal((12000, 0, 2800), 3000, 20)
        net.floors_clear = [(0.0, 2200.0)]
        net.slopes = slopes
        return solve(net)

    plano, rampa = red([]), red([RAMPA])
    assert not any("libres" in w for w in plano.warnings)
    avisos = [w for w in rampa.warnings if "libres" in w]
    assert avisos and "«Rampa»" in avisos[0] and "10.0 %" in avisos[0] and "DB-SUA 2" in avisos[0]
    sec = lambda r: [(x.section.a, x.section.b) for x in r.segments.values()]  # noqa: E731
    assert sec(plano) == sec(rampa)                             # solo avisa


def test_la_pendiente_de_otra_planta_no_cuenta():
    arriba = FloorSlope("Rampa S-1", RAMPA.poly, (4000, 0, -3000.0), (10000, 0, -2400.0))
    z, s = floor_under((0, 0, -3200), (12000, 0, -3200), -6000.0, [arriba])   # conducto del S-2
    assert z == -6000.0 and s is None
