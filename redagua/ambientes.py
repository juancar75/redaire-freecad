# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambientes de RedAgua, elegidos por Juancar (2026-12-25): clima, fontanería y PCI. Sin FreeCAD.

Ninguno tiene herramientas todavía: al ponerlas, con sus pruebas, su ambiente pasa a ``listo=True``.
"""
from redaire.core.bancos import Ambiente

AMBIENTES = (
    Ambiente("clima", "Clima",
             "Tuberías de agua fría y caliente de climatización", "RITE"),
    Ambiente("fontaneria", "Fontanería",
             "Suministro de agua fría y agua caliente sanitaria", "CTE DB-HS 4 y RITE"),
    Ambiente("pci", "PCI",
             "Tuberías de protección contra incendios", "CTE DB-SI 4 y RIPCI (RD 513/2017)"),
)
