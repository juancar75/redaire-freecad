# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambientes previstos de RedGas (sin FreeCAD). Son una propuesta: ninguno tiene herramientas todavía.

Un ambiente deja de estar «en preparación» cuando se pone ``listo=True`` con sus herramientas y sus pruebas.
"""
from redaire.core.bancos import Ambiente

AMBIENTES = (
    Ambiente("viviendas", "Edificio de viviendas",
             "Acometida interior, instalación común e instalaciones individuales", "RD 919/2006, ITC-ICG 07 y UNE 60670"),
    Ambiente("locales", "Locales",
             "Cocinas y otros usos no domésticos", "RD 919/2006, ITC-ICG 07 y UNE 60670"),
    Ambiente("calderas", "Salas de calderas",
             "Línea de gas de la sala", "RITE y UNE 60601"),
)
