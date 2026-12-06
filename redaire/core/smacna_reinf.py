# SPDX-License-Identifier: GPL-3.0-or-later
"""Conducto rectangular con refuerzo: espesor mínimo y clase de refuerzo por lado mayor, clase de presión y
separación de refuerzos (SMACNA HVAC Duct Construction Standards, Metal and Flexible, 2.ª ed. 1995, tablas 1-3M a 1-9M).

Solo valores (no el texto del libro). Cada celda: (letra del refuerzo, espesor mm, alternativa con tirante, tirante
obligatorio). Erratas del libro corregidas al pasarlas (p. ej. «D-20» = calibre 20 = 1,00 mm; «F-1.13» = 1,31 mm).
Se usa cuando la tabla de conducto sin refuerzo (2-47M) no da espesor: RedAire toma la columna de la separación
de las uniones (cada pieza), y si esa columna no está diseñada, una más corta con refuerzo intermedio.
"""
from __future__ import annotations

from typing import Optional, Tuple

SRC = "SMACNA HVAC Duct Construction Standards (2.ª ed. 1995)"
SPACINGS = (3.0, 2.4, 1.8, 1.5, 1.2, 0.9, 0.75, 0.6)        # m, columnas 3 a 10
TABLES = {125: "1-3M", 250: "1-4M", 500: "1-5M", 750: "1-6M", 1000: "1-7M", 1500: "1-8M", 2500: "1-9M"}

# clase (Pa) -> [(lado mayor hasta, mm; espesor sin refuerzo o None; [celda por separación o None])]
T = {
    125: [
        (250, 0.55, [None, None, None, None, None, None, None, None]),
        (300, 0.55, [None, None, None, None, None, None, None, None]),
        (350, 0.55, [None, None, None, None, None, None, None, None]),
        (400, 0.55, [None, None, None, None, None, None, None, None]),
        (450, 0.55, [None, None, None, None, None, None, None, None]),
        (500, 0.70, [("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("A", 0.55, "", False), ("A", 0.55, "", False)]),
        (550, 0.85, [("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("A", 0.55, "", False)]),
        (600, 0.85, [("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (650, 1.00, [("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (700, 1.31, [("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (750, 1.31, [("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (900, 1.61, [("D", 0.85, "", False), ("D", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.55, "", False)]),
        (1000, None, [("E", 1.00, "", False), ("E", 0.70, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (1200, None, [("E", 1.00, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (1300, None, [("F", 1.31, "", False), ("F", 1.00, "", False), ("E", 0.85, "", False), ("E", 0.55, "", False), ("E", 0.55, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False)]),
        (1500, None, [("G", 1.31, "", False), ("F", 1.00, "", False), ("F", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False)]),
        (1800, None, [("H", 1.61, "", False), ("H", 1.31, "", False), ("F", 1.00, "", False), ("F", 0.85, "", False), ("F", 0.70, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False)]),
        (2100, None, [None, ("I", 1.61, "G", False), ("H", 1.31, "G", False), ("H", 0.85, "G", False), ("G", 0.70, "", False), ("F", 0.70, "", False), ("F", 0.70, "", False), ("F", 0.70, "", False)]),
        (2400, None, [None, ("I", 1.61, "G", False), ("I", 1.31, "G", False), ("H", 1.00, "G", False), ("H", 0.85, "G", False), ("G", 0.85, "", False), ("F", 0.85, "", False), ("F", 0.85, "", False)]),
        (2700, None, [None, None, None, ("I", 1.31, "G", False), ("I", 1.31, "G", False), ("H", 1.31, "G", False), ("H", 1.31, "G", False), ("G", 1.31, "", False)]),
        (3000, None, [None, None, None, None, None, ("H", 1.31, "G", False), ("H", 1.31, "G", False), ("H", 1.31, "G", False)]),
    ],
    250: [
        (250, 0.55, [None, None, None, None, None, None, None, None]),
        (300, 0.55, [None, None, None, None, None, None, None, None]),
        (350, 0.70, [("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("A", 0.55, "", False), ("A", 0.55, "", False), ("A", 0.55, "", False)]),
        (400, 0.85, [("B", 0.70, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("A", 0.55, "", False)]),
        (450, 0.85, [("B", 0.70, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (500, 1.00, [("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (550, 1.31, [("C", 0.70, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (600, 1.31, [("C", 0.70, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (650, 1.31, [("D", 0.85, "", False), ("D", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.55, "", False)]),
        (700, 1.61, [("D", 0.85, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (750, 1.61, [("E", 0.85, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (900, None, [("E", 1.00, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (1000, None, [("F", 1.31, "", False), ("F", 1.00, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False)]),
        (1200, None, [("G", 1.61, "", False), ("G", 1.31, "", False), ("F", 1.00, "", False), ("F", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False)]),
        (1300, None, [("H", 1.61, "", False), ("H", 1.31, "", False), ("G", 1.00, "", False), ("F", 0.85, "", False), ("F", 0.70, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False)]),
        (1500, None, [None, ("H", 1.31, "", False), ("G", 1.00, "", False), ("G", 0.85, "", False), ("F", 0.70, "", False), ("F", 0.70, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False)]),
        (1800, None, [None, None, ("H", 1.31, "G", False), ("H", 1.31, "G", False), ("H", 0.85, "G", False), ("F", 0.70, "", False), ("F", 0.70, "", False), ("F", 0.70, "", False)]),
        (2100, None, [None, None, ("I", 1.61, "G", False), ("I", 1.31, "G", False), ("I", 1.00, "G", False), ("H", 0.85, "G", False), ("H", 0.85, "G", False), ("G", 0.85, "", False)]),
        (2400, None, [None, None, None, ("I", 1.61, "H", False), ("I", 1.31, "H", False), ("I", 1.00, "G", False), ("H", 1.00, "G", False), ("H", 0.85, "G", False)]),
        (2700, None, [None, None, None, None, ("I", 1.31, "H", False), ("I", 1.31, "G", False), ("I", 1.31, "G", False), ("I", 1.31, "G", False)]),
        (3000, None, [None, None, None, None, None, ("I", 1.31, "H", False), ("I", 1.31, "H", False), ("I", 1.31, "G", False)]),
    ],
    500: [
        (250, 0.55, [None, None, None, None, None, None, None, None]),
        (300, 0.70, [None, ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (350, 0.85, [None, ("B", 0.70, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (400, 1.00, [("C", 0.85, "", False), ("C", 0.70, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.70, "", False), ("B", 0.55, "", False), ("B", 0.70, "", False)]),
        (450, 1.00, [("C", 0.85, "", False), ("C", 0.70, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.70, "", False)]),
        (500, 1.31, [("C", 1.00, "", False), ("C", 0.85, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (550, 1.61, [("D", 1.00, "", False), ("D", 0.85, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (600, 1.61, [("E", 1.00, "", False), ("E", 0.85, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (650, None, [("E", 1.00, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (700, None, [("F", 1.31, "", False), ("E", 1.00, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (750, None, [("F", 1.31, "", False), ("F", 1.00, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False)]),
        (900, None, [("G", 1.61, "", False), ("G", 1.31, "", False), ("F", 1.00, "", False), ("F", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False)]),
        (1000, None, [None, ("H", 1.61, "", False), ("G", 1.31, "", False), ("G", 1.00, "", False), ("F", 0.70, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False), ("E", 0.55, "", False)]),
        (1200, None, [None, ("I", 1.61, "", False), ("H", 1.31, "", False), ("H", 1.00, "", False), ("G", 0.85, "", False), ("F", 0.70, "", False), ("F", 0.70, "", False), ("E", 0.70, "", False)]),
        (1300, None, [None, None, ("I", 1.61, "G", False), ("H", 1.31, "G", False), ("H", 1.00, "G", False), ("G", 0.70, "", False), ("F", 0.70, "", False), ("F", 0.70, "", False)]),
        (1500, None, [None, None, ("I", 1.61, "G", False), ("H", 1.31, "G", False), ("H", 1.31, "G", False), ("G", 0.85, "", False), ("G", 0.70, "", False), ("F", 0.70, "", False)]),
        (1800, None, [None, None, None, ("I", 1.61, "H", False), ("I", 1.31, "G", False), ("H", 0.85, "G", False), ("H", 0.85, "G", False), ("H", 0.70, "", False)]),
        (2100, None, [None, None, None, None, ("J", 1.31, "G", False), ("I", 1.00, "G", False), ("I", 0.85, "G", False), ("I", 0.85, "G", False)]),
        (2400, None, [None, None, None, None, ("J", 1.31, "I", False), ("I", 1.31, "H", False), ("I", 1.00, "H", False), ("J", 1.00, "H", False)]),
        (2700, None, [None, None, None, None, None, ("K", 1.31, "H", False), ("J", 1.31, "H", False), ("I", 1.31, "H", False)]),
        (3000, None, [None, None, None, None, None, None, ("K", 1.31, "I", False), ("J", 1.31, "I", False)]),
    ],
    750: [
        (250, 0.70, [None, ("A", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (300, 0.85, [None, ("B", 0.70, "", False), ("B", 0.70, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (350, 1.00, [None, ("C", 0.85, "", False), ("C", 0.70, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (400, 1.31, [None, ("C", 0.85, "", False), ("C", 0.70, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (450, 1.31, [None, ("D", 0.85, "", False), ("D", 0.70, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (500, 1.61, [("D", 1.31, "", False), ("D", 1.00, "", False), ("D", 0.85, "", False), ("D", 0.70, "", False), ("D", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (550, 1.61, [("E", 1.31, "", False), ("E", 1.00, "", False), ("E", 0.85, "", False), ("D", 0.70, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (600, 1.61, [("E", 1.31, "", False), ("E", 1.31, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False)]),
        (650, None, [("F", 1.31, "", False), ("F", 1.31, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False)]),
        (700, None, [("F", 1.61, "", False), ("F", 1.31, "", False), ("F", 1.00, "", False), ("F", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False)]),
        (750, None, [("G", 1.61, "", False), ("G", 1.31, "", False), ("F", 1.00, "", False), ("F", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False)]),
        (900, None, [None, ("H", 1.61, "", False), ("H", 1.31, "G", False), ("G", 1.00, "", False), ("F", 0.85, "", False), ("F", 0.70, "", False), ("E", 0.55, "", False), ("E", 0.55, "", False)]),
        (1000, None, [None, None, ("H", 1.31, "G", False), ("H", 1.00, "G", False), ("G", 0.85, "", False), ("F", 0.70, "", False), ("F", 0.70, "", False), ("E", 0.55, "", False)]),
        (1200, None, [None, None, ("I", 1.61, "G", False), ("I", 1.31, "G", False), ("H", 1.00, "G", False), ("G", 0.85, "", False), ("G", 0.70, "", False), ("F", 0.70, "", False)]),
        (1300, None, [None, None, None, ("I", 1.31, "G", False), ("I", 1.31, "G", False), ("H", 0.85, "G", False), ("G", 0.70, "", False), ("G", 0.70, "", False)]),
        (1500, None, [None, None, None, ("I", 1.61, "H", False), ("I", 1.31, "G", False), ("H", 1.00, "G", False), ("H", 0.85, "G", False), ("G", 0.70, "", False)]),
        (1800, None, [None, None, None, None, ("J", 1.61, "H", False), ("I", 1.00, "G", False), ("I", 0.85, "G", False), ("I", 0.70, "G", False)]),
        (2100, None, [None, None, None, None, None, ("J", 1.31, "H", False), ("I", 1.00, "H", False), ("I", 0.85, "G", False)]),
        (2400, None, [None, None, None, None, None, ("K", 1.31, "I", False), ("J", 1.31, "I", False), ("I", 1.00, "H", False)]),
        (2700, None, [None, None, None, None, None, None, ("L", 1.31, "I", False), ("K", 1.31, "H", False)]),
        (3000, None, [None, None, None, None, None, None, ("L", 1.31, "I", False), ("L", 1.31, "I", False)]),
    ],
    1000: [
        (200, 0.70, [None, None, ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (250, 0.85, [None, None, ("B", 0.70, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (300, 1.00, [("B", 0.85, "", False), ("B", 0.85, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (350, 1.31, [("C", 1.00, "", False), ("C", 0.85, "", False), ("C", 0.85, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (400, 1.31, [("C", 1.31, "", False), ("D", 1.00, "", False), ("D", 0.85, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (450, 1.61, [("D", 1.31, "", False), ("D", 1.00, "", False), ("D", 0.85, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (500, None, [("E", 1.31, "", False), ("E", 1.00, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (550, None, [("E", 1.31, "", False), ("E", 1.31, "", False), ("E", 1.00, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False)]),
        (600, None, [("F", 1.31, "", False), ("F", 1.31, "", False), ("F", 1.00, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False)]),
        (650, None, [("G", 1.31, "", False), ("G", 1.31, "", False), ("F", 1.00, "", False), ("F", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False)]),
        (700, None, [("H", 1.61, "", False), ("G", 1.31, "", False), ("F", 1.00, "", False), ("F", 0.85, "", False), ("F", 0.70, "", False), ("E", 0.55, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False)]),
        (750, None, [("H", 1.61, "", False), ("G", 1.31, "", False), ("G", 1.31, "", False), ("G", 0.85, "", False), ("F", 0.70, "", False), ("E", 0.55, "", False), ("E", 0.55, "", False), ("E", 0.55, "", False)]),
        (900, None, [None, None, ("H", 1.31, "G", False), ("H", 1.00, "", False), ("G", 0.85, "", False), ("F", 0.70, "", False), ("F", 0.55, "", False), ("E", 0.55, "", False)]),
        (1000, None, [None, None, ("I", 1.61, "G", False), ("I", 1.31, "G", False), ("H", 1.00, "G", False), ("G", 0.85, "", False), ("G", 0.70, "", False), ("F", 0.55, "", False)]),
        (1200, None, [None, None, None, ("I", 1.31, "G", False), ("I", 1.31, "G", False), ("H", 0.85, "G", False), ("H", 0.70, "G", False), ("G", 0.70, "", False)]),
        (1300, None, [None, None, None, ("I", 1.61, "H", False), ("I", 1.31, "G", False), ("I", 1.00, "G", False), ("H", 0.85, "G", False), ("H", 0.70, "G", False)]),
        (1500, None, [None, None, None, ("J", 1.61, "I", False), ("I", 1.61, "H", False), ("I", 1.00, "G", False), ("I", 0.85, "G", False), ("H", 0.70, "G", False)]),
        (1800, None, [None, None, None, None, None, ("J", 1.31, "H", False), ("I", 1.00, "H", False), ("I", 0.85, "G", False)]),
        (2100, None, [None, None, None, None, None, ("K", 1.61, "I", False), ("J", 1.31, "I", False), ("I", 1.00, "H", False)]),
        (2400, None, [None, None, None, None, None, None, ("K", 1.31, "I", False), ("J", 1.00, "I", False)]),
        (2700, None, [None, None, None, None, None, None, ("L", 1.31, "I", False), ("L", 1.31, "I", False)]),
        (3000, None, [None, None, None, None, None, None, ("L", 1.61, "J", False), ("L", 1.61, "J", False)]),
    ],
    1500: [
        (200, 0.70, [None, None, None, ("C", 0.55, "", False), ("C", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (250, 1.00, [None, None, ("B", 0.85, "", False), ("C", 0.70, "", False), ("C", 0.70, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False), ("B", 0.55, "", False)]),
        (300, 1.31, [("C", 1.00, "", False), ("C", 1.00, "", False), ("C", 0.85, "", False), ("C", 0.70, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (350, 1.31, [("C", 1.00, "", False), ("C", 1.00, "", False), ("D", 1.00, "", False), ("D", 0.85, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (400, 1.61, [("D", 1.31, "", False), ("D", 1.31, "", False), ("D", 1.00, "", False), ("D", 0.85, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (450, None, [("E", 1.31, "", False), ("E", 1.31, "", False), ("E", 1.00, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False)]),
        (500, None, [("F", 1.61, "", False), ("F", 1.31, "", False), ("F", 1.00, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("D", 0.55, "", False)]),
        (550, None, [("F", 1.61, "", False), ("F", 1.31, "", False), ("F", 1.00, "", False), ("F", 0.85, "", False), ("F", 0.70, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False), ("D", 0.55, "", False)]),
        (600, None, [None, ("G", 1.31, "", False), ("G", 1.00, "", False), ("F", 0.85, "", False), ("F", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False)]),
        (650, None, [None, ("H", 1.61, "G", False), ("G", 1.31, "", False), ("G", 1.00, "", False), ("F", 0.85, "", False), ("F", 0.70, "", False), ("E", 0.70, "", False), ("E", 0.55, "", False)]),
        (700, None, [None, ("H", 1.61, "G", False), ("H", 1.31, "G", False), ("H", 1.00, "G", False), ("G", 0.85, "", False), ("F", 0.70, "", False), ("F", 0.70, "", False), ("E", 0.70, "", False)]),
        (750, None, [None, None, ("H", 1.31, "G", False), ("H", 1.31, "G", False), ("G", 0.85, "", False), ("F", 0.70, "", False), ("F", 0.70, "", False), ("E", 0.70, "", False)]),
        (900, None, [None, None, ("I", 1.61, "H", False), ("I", 1.31, "H", False), ("H", 1.00, "G", False), ("H", 0.85, "G", False), ("G", 0.70, "", False), ("F", 0.70, "", False)]),
        (1000, None, [None, None, None, ("I", 1.61, "H", False), ("I", 1.31, "G", False), ("H", 1.00, "G", False), ("H", 0.85, "G", False), ("G", 0.85, "", False)]),
        (1200, None, [None, None, None, None, ("I", 1.31, "H", False), ("I", 1.31, "H", False), ("I", 0.85, "G", False), ("H", 0.85, "G", False)]),
        (1300, None, [None, None, None, None, ("J", 1.61, "H", False), ("I", 1.31, "H", False), ("I", 1.00, "G", False), ("I", 0.85, "G", False)]),
        (1500, None, [None, None, None, None, None, ("J", 1.31, "H", False), ("I", 1.00, "H", False), ("I", 0.85, "G", False)]),
        (1800, None, [None, None, None, None, None, ("K", 1.61, "I", False), ("J", 1.31, "I", False), ("J", 1.00, "H", False)]),
        (2100, None, [None, None, None, None, None, None, ("L", 1.61, "J", False), ("K", 1.31, "I", False)]),
        (2400, None, [None, None, None, None, None, None, ("I", 1.61, "", True), ("L", 1.31, "J", False)]),
        (2700, None, [None, None, None, None, None, None, ("J", 1.61, "", True), ("L", 1.31, "", False)]),
        (3000, None, [None, None, None, None, None, None, ("J", 1.61, "", True), ("K", 1.31, "", True)]),
    ],
    2500: [
        (200, 0.85, [None, None, None, ("C", 0.70, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (250, 1.31, [None, None, ("C", 1.00, "", False), ("C", 0.85, "", False), ("C", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (300, 1.61, [None, ("C", 1.31, "", False), ("D", 1.00, "", False), ("D", 0.85, "", False), ("D", 0.70, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False), ("C", 0.55, "", False)]),
        (350, None, [None, ("D", 1.31, "", False), ("E", 1.31, "", False), ("E", 1.00, "", False), ("D", 0.85, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False), ("C", 0.55, "", False)]),
        (400, None, [None, ("E", 1.61, "", False), ("E", 1.31, "", False), ("E", 1.00, "", False), ("E", 0.85, "", False), ("E", 0.70, "", False), ("D", 0.70, "", False), ("D", 0.55, "", False)]),
        (450, None, [None, ("F", 1.61, "", False), ("F", 1.31, "", False), ("F", 1.00, "", False), ("F", 1.00, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False), ("D", 0.55, "", False)]),
        (500, None, [None, ("G", 1.61, "", False), ("G", 1.31, "", False), ("G", 1.31, "", False), ("F", 1.00, "", False), ("F", 0.85, "", False), ("E", 0.70, "", False), ("E", 0.70, "", False)]),
        (550, None, [None, None, ("H", 1.31, "G", False), ("G", 1.31, "", False), ("G", 1.00, "", False), ("F", 0.85, "", False), ("F", 0.70, "", False), ("E", 0.70, "", False)]),
        (600, None, [None, None, ("H", 1.31, "G", False), ("H", 1.31, "G", False), ("H", 1.00, "G", False), ("G", 0.85, "", False), ("F", 0.70, "", False), ("F", 0.70, "", False)]),
        (650, None, [None, None, ("I", 1.61, "G", False), ("H", 1.31, "G", False), ("H", 1.00, "G", False), ("G", 0.85, "", False), ("F", 0.70, "", False), ("F", 0.70, "", False)]),
        (700, None, [None, None, ("I", 1.61, "G", False), ("I", 1.31, "G", False), ("H", 1.31, "G", False), ("H", 0.85, "G", False), ("G", 0.70, "", False), ("F", 0.70, "", False)]),
        (750, None, [None, None, None, ("I", 1.61, "G", False), ("I", 1.31, "G", False), ("H", 0.85, "G", False), ("H", 0.70, "G", False), ("G", 0.70, "", False)]),
        (900, None, [None, None, None, ("J", 1.61, "H", False), ("I", 1.31, "H", False), ("I", 1.00, "G", False), ("H", 0.85, "G", False), ("H", 0.70, "G", False)]),
        (1000, None, [None, None, None, None, ("J", 1.61, "I", False), ("I", 1.31, "G", False), ("I", 1.00, "H", False), ("I", 0.85, "G", False)]),
        (1200, None, [None, None, None, None, None, ("J", 1.31, "I", False), ("I", 1.31, "H", False), ("I", 0.85, "H", False)]),
        (1300, None, [None, None, None, None, None, ("K", 1.61, "I", False), ("J", 1.31, "H", False), ("I", 1.00, "H", False)]),
        (1500, None, [None, None, None, None, None, ("L", 1.61, "I", False), ("K", 1.31, "I", False), ("J", 1.00, "I", False)]),
        (1800, None, [None, None, None, None, None, None, ("L", 1.61, "I", False), ("L", 1.00, "I", False)]),
        (2100, None, [None, None, None, None, None, None, None, ("L", 1.61, "J", False)]),
        (2400, None, [None, None, None, None, None, None, None, ("L", 1.61, "J", True)]),
        (2700, None, [None, None, None, None, None, None, None, ("L", 1.61, "", True)]),
        (3000, None, [None, None, None, None, None, None, None, ("L", 1.61, "", True)]),
    ],
}


def reinforced(major_mm: float, pclass: float, joint_spacing_m: float) -> Tuple[Optional[float], str, str]:
    """(espesor mm, clase de refuerzo, texto con la fuente) del lado mayor ``major_mm`` en la clase ``pclass``
    (Pa, la tabla de esa clase o la siguiente) con uniones cada ``joint_spacing_m``. (None, "", motivo) si la
    tabla no lo cubre."""
    cls = next((c for c in sorted(T) if abs(pclass) <= c + 1e-6), None)
    if cls is None:
        return None, "", f"VERIFICAR: {abs(pclass):.0f} Pa fuera de {SRC}"
    row = next((r for r in T[cls] if major_mm <= r[0] + 1e-6), None)
    if row is None:
        return None, "", f"VERIFICAR: lado {major_mm:.0f} mm fuera de la tabla {TABLES[cls]} ({SRC})"
    # la columna de la separación de las uniones (la menor separación de tabla que la cubre), o más corta
    start = max((i for i, s in enumerate(SPACINGS) if s + 1e-6 >= joint_spacing_m), default=0)
    for i in range(start, len(SPACINGS)):
        c = row[2][i]
        if c is None:
            continue
        code, t, alt, tie = c
        sp = f"{SPACINGS[i]:g}".replace(".", ",")
        where = (f"en las uniones (cada ≤ {sp} m)" if i == start else
                 f"en las uniones y con refuerzos intermedios, separación ≤ {sp} m")
        how = f"refuerzo clase {code}" + (" con tirantes" if tie else "") + \
              (f" (o {alt} con tirante)" if alt else "") + " " + where
        return t, code, f"{SRC} tabla {TABLES[cls]} ({cls} Pa): {how}"
    return None, "", f"VERIFICAR: sin construcción en la tabla {TABLES[cls]} ({SRC}) para {major_mm:.0f} mm"
