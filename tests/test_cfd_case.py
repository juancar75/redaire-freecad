# SPDX-License-Identifier: GPL-3.0-or-later
"""Caso de OpenFOAM del barrido del garaje (core/cfd_case.py). El cálculo real solo con REDAIRE_FOAM=1 y OpenFOAM."""
import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import cfd_case as c  # noqa: E402


def _inp():
    inp = c.CfdInput("S1", [[(0, 0), (30000, 0), (30000, 20000), (0, 20000)]], -3000.0, 3000.0)
    inp.obstacles = [c.Prism("P1", [(14800, 4800), (15200, 4800), (15200, 5200), (14800, 5200)], -3000, 0),
                     c.Prism("V1", [(20000, 0), (20300, 0), (20300, 20000), (20000, 20000)], -500, 0)]
    inp.grilles = [c.Grille("R1", "extraccion", (5000, 5000, -700), (0, -1, 0), 400, 200, 2000),
                   c.Grille("R 2", "extraccion", (25000, 15000, -700), (0, 1, 0), 400, 200, 2000),
                   c.Grille("I1", "impulsion", (25000, 3000, -900), (-1, 0, 0), 300, 150, 1000, vk=6.2, throw=12)]
    inp.openings = [c.Opening("N1", (0, 10000, -2000), 1000, 1000)]
    return inp


def test_escribe_el_caso(tmp_path):
    inp = _inp()
    info = c.write_case(inp, str(tmp_path))
    assert info["grilles"] == 3 and info["q_ext"] == 4000 and not info["warnings"]
    for p in ("Allrun", "system/controlDict", "system/blockMeshDict", "system/snappyHexMeshDict",
              "system/fvSchemes", "system/fvSolution", "0/U", "0/p", "0/k", "0/epsilon", "0/nut",
              "constant/triSurface/garaje.stl", "constant/triSurface/obstaculos.stl",
              "constant/triSurface/ext_R_2.stl", "redaire_muestreo.txt", "redaire.foam"):
        assert (tmp_path / p).exists(), p
    u = (tmp_path / "0" / "U").read_text()
    assert "ext_R1" in u and "flowRateOutletVelocity" in u and "imp_I1" in u and "flowRateInletVelocity" in u
    assert "volumetricFlowRate constant 0.555556" in u                     # 2000 m³/h
    snappy = (tmp_path / "system" / "snappyHexMeshDict").read_text()
    assert "mode distance" in snappy and "locationInMesh" in snappy
    lvl = c.grille_level(500, 400, 200)
    assert f"level ({lvl} {lvl})" in snappy and c.obstacle_level(500, 300) == 3


def test_stl_cerrado_y_rejilla():
    f = c.prism_facets([(0, 0), (1, 0), (1, 1), (0, 1)], 0, 1)
    assert len(f) == 12
    face, rest = c.box_facets((0, 0, 0), (0, -1, 0), 0.4, 0.2, 0.3)
    assert len(face) == 2 and len(rest) == 10
    ele = c._ear_triangles(c._ccw([(0, 0), (6, 0), (6, 2), (2, 2), (2, 5), (0, 5)]))
    assert len(ele) == 4                                                     # polígono en L: n − 2 triángulos


def test_alcance_de_rejillas():
    inp = _inp()
    (name, x, free, msg), = c.throw_check(inp.grilles, inp.zones, inp.obstacles)
    assert name == "I1" and x == 12 and abs(free - 25.0) < 0.3 and "no llega" in msg
    inp.grilles[2].throw = 30
    assert "llega al muro" in c.throw_check(inp.grilles, inp.zones, inp.obstacles)[0][3]


@pytest.mark.skipif(os.environ.get("REDAIRE_FOAM") != "1" or not shutil.which("simpleFoam"),
                    reason="cálculo real con OpenFOAM: REDAIRE_FOAM=1")
def test_calculo_real_openfoam(tmp_path):
    inp = _inp()
    inp.iterations = 200
    c.write_case(inp, str(tmp_path))
    out = subprocess.run(["sh", "Allrun"], cwd=tmp_path, capture_output=True, text=True, timeout=1800)
    assert "REDAIRE_FIN" in out.stdout
    r = c.read_result(str(tmp_path))
    assert r is not None and r.total_m2 > 500 and 0 < r.v_mean < 2 and r.iterations == 200
