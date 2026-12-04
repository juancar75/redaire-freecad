# SPDX-License-Identifier: GPL-3.0-or-later
"""Compuertas: pérdida de catálogo en el cálculo, pieza en línea en 3D, IfcDamper, puertos y BC3."""
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import Network, load_config, solve  # noqa: E402
from redaire.core.bc3 import build_partidas  # noqa: E402
from redaire.core.bim import network_elements  # noqa: E402
from redaire.core.geom3d import plan  # noqa: E402
from redaire.core.model import Settings  # noqa: E402
from redaire.core.ports import plan_ports  # noqa: E402


def _net(kind="compuerta cortafuegos", length=None, dp=25.0, corner=False):
    end = (6000, 3000, 0) if corner else (6000, 0, 0)
    st = Settings(shape="circular", circuit_name="UTA-01")
    net = Network.from_lines([((0, 0, 0), (3000, 0, 0)), ((3000, 0, 0), end)], st)
    net.set_source((0, 0, 0))
    net.add_terminal(end, 600, 20)
    net.add_extra_loss((3000, 0, 0), dp, "CF-1", kind, length)
    return net, solve(net), st


def test_damper_loss_enters_calculation():
    _, res0, _ = _net(kind="genérica", dp=0.0)
    _, res, _ = _net(dp=25.0)
    assert res.fan_dp_required == pytest.approx(res0.fan_dp_required + 25.0)


def test_cortafuegos_sin_dp_de_catalogo_es_pendiente():
    _, res, _ = _net(dp=0.0)
    assert res.dp_critical is None and "INCOMPLETO" in res.status
    assert any("sin ΔP de catálogo" in w for w in res.warnings)


def test_damper_drawn_inline_and_trims_ducts():
    net, res, _ = _net(length=300)
    pl = plan(net, res, load_config())
    d = [f for f in pl.fittings if f.kind == "compuerta"]
    assert len(d) == 1 and d[0].subtype == "compuerta cortafuegos" and d[0].note == ""
    assert math.dist(d[0].start, d[0].end) == pytest.approx(300)
    t1, t2 = pl.segments["T1"], pl.segments["T2"]
    assert t1.end == pytest.approx(d[0].start) and t2.start == pytest.approx(d[0].end)


def test_damper_without_length_uses_representative_and_says_so():
    net, res, _ = _net()
    d = next(f for f in plan(net, res, load_config()).fittings if f.kind == "compuerta")
    assert math.dist(d.start, d.end) == pytest.approx(200) and "representativo" in d.note


def test_damper_on_elbow_is_not_drawn():
    net, res, _ = _net(corner=True)
    pl = plan(net, res, load_config())
    assert not [f for f in pl.fittings if f.kind == "compuerta"]
    assert any("Compuerta" in n for n in pl.notes)


def test_damper_bim_ports_and_bc3():
    net, res, st = _net(kind="compuerta de regulación", length=250)
    pl = plan(net, res, load_config())
    els = network_elements(net, res, pl, st)
    dam = [e for e in els if e.ifc_type == "Damper"]
    assert len(dam) == 1 and dam[0].predefined == "BALANCINGDAMPER"
    assert dam[0].props["DP_Pa"][1] == pytest.approx(25.0)
    pp = plan_ports(net, res, pl, st, has_fan=False)
    k = dam[0].key
    assert (("seg", "T1"), "b", k, "a") in pp.links and (k, "b", ("seg", "T2"), "a") in pp.links
    ch = build_partidas(res, st)
    assert "RA6" in ch and ch["RA6"][0].total == 1.0 and "regulación" in ch["RA6"][0].summary.lower()


def test_generic_loss_is_not_a_damper():
    net, res, st = _net(kind="genérica")
    pl = plan(net, res, load_config())
    assert not [f for f in pl.fittings if f.kind == "compuerta"]
    assert "RA6" not in build_partidas(res, st)


def test_unknown_kind_rejected():
    with pytest.raises(ValueError):
        _net(kind="compuerta de chocolate")


# ---------------------------------------------------------------- SMACNA 1990 Tabla 14-18
def _rect(method, angle, blades=None, kind="compuerta de regulación"):
    st = Settings(shape="rectangular", fixed_height=300)
    net = Network.from_lines([((0, 0, 0), (3000, 0, 0)), ((3000, 0, 0), (6000, 0, 0))], st)
    net.set_source((0, 0, 0))
    net.add_terminal((6000, 0, 0), 1500, 20)
    net.add_extra_loss((3000, 0, 0), 0.0, "CR-1", kind, None, method, angle, blades)
    return net, solve(net)


def test_table_14_18_values():
    from redaire.core.smacna_fittings import damper_k
    assert damper_k("mariposa", "circular", 0)[0] == pytest.approx(0.20)       # 14-18 A
    assert damper_k("mariposa", "circular", 60)[0] == pytest.approx(108)
    assert damper_k("mariposa", "rectangular", 30)[0] == pytest.approx(3.3)    # 14-18 B
    assert damper_k("mariposa perfil aerodinámico", "rectangular", 40)[0] == pytest.approx(9.4)  # G
    assert damper_k("lamas paralelas", "rectangular", 50, 600, 300, 4)[0] == pytest.approx(10.0)  # E, L/R 1,33
    # F: L/R = 3·400/(2·700) = 0,857 a 20° -> entre 2,4 (0,8) y 2,7 (1,0)
    k, src = damper_k("lamas opuestas", "rectangular", 20, 400, 300, 3)
    assert k == pytest.approx(2.4 + (0.857142857 - 0.8) / 0.2 * 0.3) and "14-18 F" in src
    assert damper_k("lamas opuestas", "rectangular", 0)[0] == pytest.approx(0.52)   # abierta, sin lamas
    assert damper_k("lamas opuestas", "rectangular", 30)[0] is None                 # falta nº de lamas
    assert damper_k("lamas opuestas", "circular", 0)[0] is None
    assert "FUERA DE RANGO" in damper_k("mariposa", "circular", 70)[1]


def test_damper_dp_from_table_uses_inlet_velocity_pressure():
    from redaire.core.friction import dynamic_pressure
    net, res = _rect("lamas opuestas", 20, 3)
    f = next(f for f in res.fittings.values() if f.kind == "adicional")
    seg = res.segments[f.seg_out]
    w, h = seg.section.a, seg.section.b
    from redaire.core.smacna_fittings import damper_k
    k = damper_k("lamas opuestas", "rectangular", 20, w, h, 3)[0]
    assert f.k == pytest.approx(k) and "14-18 F" in f.source
    assert f.dp == pytest.approx(k * dynamic_pressure(seg.v, net.settings.air_temp))


def test_damper_table_missing_blades_is_pending():
    _, res = _rect("lamas paralelas", 30, None)
    f = next(f for f in res.fittings.values() if f.kind == "adicional")
    assert f.dp is None and "PENDIENTE" in f.source and "INCOMPLETO" in res.status


def test_fire_damper_cannot_use_table():
    with pytest.raises(ValueError):
        _rect("mariposa", 0, kind="compuerta cortafuegos")
