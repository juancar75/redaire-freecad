# SPDX-License-Identifier: GPL-3.0-or-later
"""Tipo de conducto y aislamiento: RITE IT 1.2.4.2.2, peso para soportes, BC3 y despiece."""
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from redaire.core import insulation as ins  # noqa: E402
from redaire.core import load_config, solve  # noqa: E402
from test_core import _rect_side_grilles  # noqa: E402


def test_rite_minimum_thickness():
    assert ins.rite_min_mm("interior")[0] == 30 and ins.rite_min_mm("exterior")[0] == 50
    e, note = ins.rite_min_mm("interior", 0.036)                         # plana: 30·0,036/0,040
    assert e == pytest.approx(27.0) and "IT 1.2.4.2.1.2" in note
    e, _ = ins.rite_min_mm("interior", 0.036, 200)                       # cilíndrica
    d = 100 * (math.exp(0.9 * math.log(260 / 200)) - 1)
    assert e == pytest.approx(round(d, 1))
    assert ins.rite_min_mm("interior", power_kw=100)[0] is None


def _net(**kw):
    net = _rect_side_grilles()
    for k, v in kw.items():
        setattr(net.settings, k, v)
    return net


def test_rite_warnings():
    res = solve(_net())
    assert any("tiene que ir aislada" in w for w in res.warnings)
    res = solve(_net(treated_air=False))
    assert not any("RITE" in w for w in res.warnings)
    res = solve(_net(duct_type="aislado_exterior", insulation_mm=20))
    assert any("no llega al mínimo" in w for w in res.warnings)
    res = solve(_net(duct_type="aislado_exterior"))                      # 0 = mínimo RITE
    assert not any("RITE" in w for w in res.warnings)
    assert all(s.insulation_mm == 30 for s in res.segments.values() if s.section)


def test_insulation_weight_goes_to_supports():
    bare = solve(_net(treated_air=False))
    wrapped = solve(_net(duct_type="aislado_exterior", insulation_mm=50, insulation_material="lana_mineral_panel"))
    seg = next(s for s in bare.segments.values() if s.hangers and s.section.shape == "rectangular")
    seg2 = wrapped.segments[seg.id]
    assert seg2.hanger_info["load_kg"] > seg.hanger_info["load_kg"]
    w = ins.weights(seg.section, 0.7, "aislado_exterior", 50, "lana_mineral_panel")
    a, b = seg.section.a / 1000, seg.section.b / 1000
    assert w["insulation"] == pytest.approx(((a + 0.1) * (b + 0.1) - a * b) * 70)
    dw = ins.weights(seg.section, 0.7, "doble_pared", 50, "lana_mineral_manta")
    assert dw["outer_sheet"] > 0


def test_insulation_in_bc3_and_workshop():
    from redaire.core import bc3, workshop
    res = solve(_net(duct_type="aislado_exterior"))
    from redaire.core.une92315 import ext_perimeter_m
    m2 = sum(s.insulation_m2 for s in res.segments.values())
    assert m2 == pytest.approx(sum(ext_perimeter_m(s.section, s.insulation_mm) * s.length
                                   for s in res.segments.values() if s.section))
    m2 += sum(ln.m2 for ln in res.ins_lines)
    text = bc3.to_bc3(res, "x", res.settings)
    assert "RA7#" in text and "Aislamiento de conducto" in text and "RITE IT 1.2.4.2.2" in text
    ws = workshop.build([(res, "R")], load_config())
    row = next(r for r in ws.materials if r[0] == "Aislamiento")
    assert row[2] == pytest.approx(round(m2, 2))


def test_interior_lining_free_section():
    bare = solve(_net(treated_air=False))
    lined = solve(_net(duct_type="aislado_interior", insulation_mm=20, insulation_material="espuma_elastomerica"))
    for sid, s in lined.segments.items():
        if not s.section or s.section.shape != "rectangular":
            continue
        f = s.flow_section
        assert (f.a, f.b) == (s.section.a - 40, s.section.b - 40)
        assert s.v == pytest.approx(f.velocity(s.q))
        assert s.section.area_m2 >= bare.segments[sid].section.area_m2


def test_insulation_bim_covering():
    from redaire.core.bim import network_elements
    from redaire.core.geom3d import plan
    net = _net(duct_type="aislado_exterior", insulation_mm=40)
    res = solve(net)
    els = network_elements(net, res, plan(net, res, load_config()), net.settings)
    cov = [e for e in els if e.ifc_type == "Covering"]
    assert cov and all(e.predefined == "INSULATION" and e.key[0] == "ins" for e in cov)
    p = cov[0].props
    assert p["Cubre"][1] == cov[0].key[1] and p["Espesor_aislamiento_mm"][1] == 40
    assert p["Posicion"][1] == "exterior"
    out, inner = ins.shell_sections(res.segments[cov[0].key[1]].section, 40, "aislado_exterior")
    assert out.a == inner.a + 80
    assert ins.shell_sections(inner, 20, "aislado_interior")[1].a == inner.a - 40
    assert ins.shell_sections(inner, 0, "aislado_exterior") is None
