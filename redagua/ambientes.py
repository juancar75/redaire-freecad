# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambientes previstos de RedAgua (sin FreeCAD). Son una propuesta: ninguno tiene herramientas todavía.

Un ambiente deja de estar «en preparación» cuando se pone ``listo=True`` con sus herramientas y sus pruebas.
"""
from redaire.core.bancos import Ambiente

AMBIENTES = (
    Ambiente("climatizacion", "Agua de climatización",
             "Agua fría y caliente a 2 y 4 tubos: fancoils, climatizadoras y bombas", "RITE"),
    Ambiente("fontaneria", "Fontanería y ACS",
             "Agua fría, agua caliente sanitaria y retorno", "CTE DB-HS 4 y RITE"),
    Ambiente("saneamiento", "Saneamiento",
             "Residuales y pluviales: bajantes y colectores", "CTE DB-HS 5"),
)
