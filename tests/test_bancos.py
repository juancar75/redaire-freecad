# SPDX-License-Identifier: GPL-3.0-or-later
"""Bancos hermanos RedAgua y RedGas: estructura, textos y que el instalador los lleve."""
import os

import pytest

import redagua
import redgas
from redaire.core.bancos import resumen_html

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.parametrize("b", [redagua, redgas])
def test_estructura(b):
    assert os.path.isfile(b.ICONO)
    claves = [a.clave for a in b.AMBIENTES]
    assert claves and len(set(claves)) == len(claves)
    assert all(a.nombre and a.descripcion and a.normas and not a.listo for a in b.AMBIENTES)
    txt = resumen_html(b.NOMBRE, b.DESCRIPCION, b.AMBIENTES)
    assert txt.count("(en preparación)") == len(claves) and "Todavía no tiene herramientas" in txt


def test_salen_en_el_desplegable_y_en_el_instalador():
    ini = open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read()
    yml = open(os.path.join(ROOT, ".github", "workflows", "instalador.yml"), encoding="utf-8").read()
    for n in ("RedAire", "RedAgua", "RedGas"):
        assert f"Gui.addWorkbench({n}Workbench())" in ini
        assert f" {n.lower()} " in yml
