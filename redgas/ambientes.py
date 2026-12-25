# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambientes de RedGas, elegidos por Juancar (2026-12-25): refrigeración y combustible. Sin FreeCAD.

Ninguno tiene herramientas todavía: al ponerlas, con sus pruebas, su ambiente pasa a ``listo=True``.
"""
from redaire.core.bancos import Ambiente

AMBIENTES = (
    Ambiente("refrigeracion", "Refrigeración",
             "Líneas frigoríficas de los equipos de climatización",
             "Reglamento de instalaciones frigoríficas (RD 552/2019) y RITE"),
    Ambiente("combustible", "Combustible",
             "Instalaciones receptoras de gas natural y GLP", "RD 919/2006, ITC-ICG 07 y UNE 60670"),
)
