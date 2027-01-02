# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambientes de RedAgua, elegidos por Juancar (2026-12-25): clima, fontanería y PCI; suelo radiante
(2026-12-31). Sin FreeCAD.

Suelo radiante (con su bomba de calor y los fancoils) y PCI (de momento, solo las BIE) están «en pruebas» hasta que se haga con ellos una obra
real desde FreeCAD. Cada ambiente pasa a
``listo=True`` cuando está probado y su cálculo, cotejado con la norma.
"""
from redaire.core.bancos import Ambiente

AMBIENTES = (
    Ambiente("suelo_radiante", "Suelo radiante",
             "Espirales, colectores, bomba de calor y fancoils para refrescar", "UNE-EN 1264 y RITE", en_pruebas=True),
    Ambiente("clima", "Clima",
             "Tuberías de agua fría y caliente de climatización", "RITE"),
    Ambiente("fontaneria", "Fontanería",
             "Suministro de agua fría y agua caliente sanitaria", "CTE DB-HS 4 y RITE"),
    Ambiente("pci", "PCI",
             "BIE: colocación, tubería, grupo de presión y cálculo", "CTE DB-SI 4, RIPCI (RD 513/2017) y UNE 23500", en_pruebas=True),
)
