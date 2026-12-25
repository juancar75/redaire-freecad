# SPDX-License-Identifier: GPL-3.0-or-later
"""RedGas: redes de tuberías de gas. Banco hermano de RedAire en el mismo complemento.

De momento solo está la estructura: el banco sale en el desplegable de FreeCAD y pregunta el ambiente (refrigeración o combustible).
Lo suyo irá en ``redgas/core`` (cálculo, sin FreeCAD ni Qt) y ``redgas/gui``. Lo común (plantas, planos
DXF/DWG/PDF, IFC, BC3, actualizador) se toma de ``redaire``, sin copiarlo.
"""
import os

from .ambientes import AMBIENTES

__all__ = ["AMBIENTES", "DESCRIPCION", "ICONO", "NOMBRE"]

NOMBRE = "RedGas"
DESCRIPCION = "Redes de tuberías de gas"
ICONO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons", "RedGas.svg")
