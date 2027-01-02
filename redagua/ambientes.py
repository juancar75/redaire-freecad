# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambientes de RedAgua, elegidos por Juancar (2026-12-25): clima, fontanería y PCI; suelo radiante
(2026-12-31). Sin FreeCAD.

Suelo radiante (con su bomba de calor y los fancoils) está «en pruebas» hasta que se haga con él una vivienda real. Cada ambiente pasa a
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
             "Tuberías de protección contra incendios", "CTE DB-SI 4 y RIPCI (RD 513/2017)"),
)
