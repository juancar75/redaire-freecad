# SPDX-License-Identifier: GPL-3.0-or-later
"""Tablas INVENTADAS con la forma de las de la UNE 23500, para las pruebas del PCI. Ni son las de la norma ni valen para calcular."""

INVENTADAS = {"leq_120": {"40": [1, .5, 2, .25], "65": [2, 1, 4, .5]}, "factor_c": {"100": .7, "120": 1}, "toma_sin_placa_mm": {"65": 200, "80": 300},
              "toma_con_placa_mm": 100, "toma_fondo_mm": {"65": 90}, "npsh_temperatura_m": {"20": .2, "40": .8}}
