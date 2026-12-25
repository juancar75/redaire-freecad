# SPDX-License-Identifier: GPL-3.0-or-later
"""RedAgua: redes de tuberías de agua. Banco hermano de RedAire en el mismo complemento.

De momento solo está la estructura: el banco sale en el desplegable de FreeCAD y pregunta el ambiente (clima, fontanería o PCI).
Lo suyo irá en ``redagua/core`` (cálculo, sin FreeCAD ni Qt) y ``redagua/gui``. Lo común (plantas, planos
DXF/DWG/PDF, IFC, BC3, actualizador) se toma de ``redaire``, sin copiarlo.
"""
import os

from .ambientes import AMBIENTES

__all__ = ["AMBIENTES", "DESCRIPCION", "ICONO", "NOMBRE"]

NOMBRE = "RedAgua"
DESCRIPCION = "Redes de tuberías de agua"
ICONO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons", "RedAgua.svg")
