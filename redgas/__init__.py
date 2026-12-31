# SPDX-License-Identifier: GPL-3.0-or-later
"""RedGas: redes de tuberías de gas. Banco hermano de RedAire en el mismo complemento.

Está apartado (``VISIBLE``): no sale en el desplegable. Solo tiene la estructura: el banco pregunta el ambiente (refrigeración o combustible).
Lo suyo irá en ``redgas/core`` (cálculo, sin FreeCAD ni Qt) y ``redgas/gui``. Lo común (plantas, planos
DXF/DWG/PDF, IFC, BC3, actualizador) se toma de ``redaire``, sin copiarlo.
"""
import os

from .ambientes import AMBIENTES

__all__ = ["AMBIENTES", "DESCRIPCION", "ICONO", "NOMBRE", "VISIBLE"]

#: apartado el 2026-12-31 (Juancar: «no creo que lo vaya a utilizar»): no sale en el desplegable. True lo recupera.
VISIBLE = False

NOMBRE = "RedGas"
DESCRIPCION = "Redes de tuberías de gas"
ICONO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons", "RedGas.svg")
