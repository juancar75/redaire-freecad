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


def _box_field(ux=1.0):
    """Celdas de 0,5 m en una caja de 10 × 4 × 3 m con el aire a ux m/s en x (y un pilar sin celdas)."""
    cc_, vel = [], []
    for i in range(20):
        for j in range(8):
            for k in range(6):
                if i == 10 and j == 4:
                    continue                                    # pilar: sin aire
                cc_.append(((i + 0.5) * 0.5, (j + 0.5) * 0.5, (k + 0.5) * 0.5))
                vel.append((ux, 0.0, 0.0))
    return cc_, vel


def test_rejilla_de_velocidad_flechas_cortes_y_lineas(tmp_path):
    g = c.Grid(*_box_field())
    assert g.at((3.0, 1.0, 1.7)) == pytest.approx((1.0, 0.0, 0.0))
    assert g.at((5.2, 2.2, 1.7)) is None and g.at((12.0, 1.0, 1.0)) is None   # pilar y fuera de la caja
    a = c.arrows(g, 1.7)
    assert len(a) == 10 and all(abs(x[2] - 1.0) < 1e-9 for x in a)
    assert len(g.plane(1, 1.2)) == 20 * 6 and len(g.plane(0, 5.2)) == 7 * 6   # el pilar no sale en el corte
    lines = c.streamlines(g, [(0.3, 0.6, 1.7)])
    assert len(lines) == 1 and lines[0][-1][0][0] > 9.0 and lines[0][0][0][0] < 0.6
    (tmp_path / "redaire_semillas.txt").write_text("# x\nimpulsion 0.0 2.0 1.5 1 0 0\nnatural 10.0 2.0 1.0 1 0 0\n")
    s = c.seeds(str(tmp_path), g, 1.7)
    assert any(abs(p[0] - 0.6) < 1e-9 for p in s) and any(abs(p[0] - 9.4) < 1e-9 for p in s)


def test_avance_del_calculo(tmp_path):
    inp = _inp()
    c.write_case(inp, str(tmp_path))
    assert "redaire_semillas" in " ".join(os.listdir(tmp_path))
    assert "impulsion 25.0000 3.0000 -0.9000 -1" in (tmp_path / "redaire_semillas.txt").read_text()
    assert c.progress(str(tmp_path)).stage == "Arrancando OpenFOAM"
    (tmp_path / "log.blockMesh").write_text("ok")
    (tmp_path / "log.snappyHexMesh").write_text("Snapping\n")
    assert c.progress(str(tmp_path)).fraction > 0.05
    (tmp_path / "log.simpleFoam").write_text(
        "Time = 1\nsmoothSolver:  Solving for Ux, Initial residual = 1, Final residual = 0.1\n"
        "Time = 750\nsmoothSolver:  Solving for Ux, Initial residual = 0.002, Final residual = 1e-5\n"
        "GAMG:  Solving for p, Initial residual = 0.01, Final residual = 1e-4\n")
    pr = c.progress(str(tmp_path))
    assert pr.iteration == 750 and pr.residuals == {"Ux": 0.002, "p": 0.01} and 0.5 < pr.fraction < 0.7
    (tmp_path / "log.simpleFoam").write_text("Time = 3\n--> FOAM FATAL ERROR: \nmalla rota\n\n")
    assert "malla rota" in c.progress(str(tmp_path)).error
    (tmp_path / "log.Allrun").write_text("REDAIRE_FIN\n")
    assert c.progress(str(tmp_path)).done
