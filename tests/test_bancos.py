# SPDX-License-Identifier: GPL-3.0-or-later
"""Bancos hermanos RedAgua y RedGas: estructura, textos y que el instalador los lleve."""
import os

import pytest

import redagua
import redgas
from redaire.core.bancos import ambiente_de, resumen_html

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.parametrize("b", [redagua, redgas])
def test_estructura(b):
    assert os.path.isfile(b.ICONO)
    assert all(a.nombre and a.descripcion and a.normas and not a.listo for a in b.AMBIENTES)
    assert "En preparación" in resumen_html(b.NOMBRE, b.DESCRIPCION, b.AMBIENTES)


def test_los_ambientes_con_botones_dicen_que_estan_en_pruebas():
    """Juancar (2027-01-01) publicó el suelo radiante con esa marca, hasta que se haga una vivienda real; el PCI, igual."""
    assert [a.rotulo for a in redagua.AMBIENTES if a.en_pruebas] == ["Suelo radiante (en pruebas)", "PCI (en pruebas)"]
    assert "En pruebas" in resumen_html(redagua.NOMBRE, redagua.DESCRIPCION, redagua.AMBIENTES)
    src = open(os.path.join(ROOT, "redagua", "gui", "suelo.py"), encoding="utf-8").read()
    assert "Bomba de calor y red general (en pruebas)" in src and "Fancoils para refrescar (en pruebas)" in src


def test_ambientes():
    """Juancar (2026-12-25): RedAgua, «clima, fontanería, PCI»; RedGas, «refrigeración, combustible»."""
    assert [a.clave for a in redgas.AMBIENTES] == ["refrigeracion", "combustible"]
    assert [a.clave for a in redagua.AMBIENTES] == ["suelo_radiante", "clima", "fontaneria", "pci"]
    assert ambiente_de({"RedAgua.ambiente": "pci"}, "RedAgua", redagua.AMBIENTES).nombre == "PCI"
    assert ambiente_de({"RedAgua.ambiente": "otro"}, "RedAgua", redagua.AMBIENTES) is None
    assert ambiente_de(None, "RedAgua", redagua.AMBIENTES) is None


def test_salen_en_el_desplegable_y_en_el_instalador():
    ini = open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read()
    yml = open(os.path.join(ROOT, ".github", "workflows", "instalador.yml"), encoding="utf-8").read()
    for n in ("RedAire", "RedAgua", "RedGas"):
        assert f"\nGui.addWorkbench({n}Workbench())" in ini or (n == "RedGas" and not redgas.VISIBLE)
        assert f" {n.lower()} " in yml
