# SPDX-License-Identifier: GPL-3.0-or-later
"""Secciones de conducto: área, perímetro y diámetro equivalente.

Criterio de fricción (el mismo que la herramienta AIRTUB, SMACNA §5.9.4):
la pérdida por fricción de un conducto no circular se calcula con su diámetro
equivalente De y la velocidad ficticia V_eq = Q / (pi·De²/4). Los accesorios
usan la velocidad REAL Q / Área.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    """Sección de conducto. Circular: a = Ø. Rectangular: a x b. Oval: a = eje mayor, b = menor."""
    shape: str          # circular | rectangular | oval
    a: float            # mm: diámetro (circular) o ancho / eje mayor
    b: float = 0.0      # mm: alto / eje menor (0 en circular)

    # ------------------------------------------------------------ geometría
    @property
    def area_m2(self) -> float:
        """Área interior (m²)."""
        a, b = self.a / 1000, self.b / 1000
        if self.shape == "circular":
            return math.pi * a * a / 4
        if self.shape == "rectangular":
            return a * b
        # oval plano: rectángulo (a-b)·b + círculo de diámetro b
        return (a - b) * b + math.pi * b * b / 4

    @property
    def perimeter_m(self) -> float:
        """Perímetro (m): base de la medición de chapa."""
        a, b = self.a / 1000, self.b / 1000
        if self.shape == "circular":
            return math.pi * a
        if self.shape == "rectangular":
            return 2 * (a + b)
        return 2 * (a - b) + math.pi * b

    @property
    def de_mm(self) -> float:
        """Diámetro equivalente a igualdad de caudal y fricción."""
        if self.shape == "circular":
            return self.a
        if self.shape == "rectangular":
            # Huebscher (ASHRAE/SMACNA): De = 1.30 (ab)^0.625 / (a+b)^0.25
            a, b = self.a, self.b
            return 1.30 * (a * b) ** 0.625 / (a + b) ** 0.25
        # Heyt & Diaz (ASHRAE/SMACNA, oval plano): De = 1.55 A^0.625 / P^0.25
        A = self.area_m2 * 1e6        # mm2
        P = self.perimeter_m * 1e3    # mm
        return 1.55 * A ** 0.625 / P ** 0.25

    @property
    def major_mm(self) -> float:
        """Lado o eje mayor (mm): entra en las tablas de espesores."""
        return max(self.a, self.b)

    def label(self) -> str:
        """Texto de la medida: 'Ø315', '400x200' o '600 oval 250'."""
        if self.shape == "circular":
            return f"Ø{self.a:.0f}"
        sep = "x" if self.shape == "rectangular" else " oval "
        return f"{self.a:.0f}{sep}{self.b:.0f}"

    def velocity(self, q_m3h: float) -> float:
        """Velocidad real (m/s) = Q / área. Se usa en accesorios y límites de velocidad."""
        return q_m3h / 3600 / self.area_m2

    def velocity_eq(self, q_m3h: float) -> float:
        """Velocidad ficticia (m/s) en el diámetro equivalente. Solo para la fricción."""
        de = self.de_mm / 1000
        return q_m3h / 3600 / (math.pi * de * de / 4)


def parse_label(label: str):
    """'Ø315' -> ('circular', 315, 0); '400x200' -> rectangular; '600 oval 250' -> oval."""
    t = label.strip().lower().replace("ø", "").replace("Ø", "").replace(",", ".")
    try:
        if "oval" in t:
            a, b = t.split("oval")
            return "oval", float(a), float(b)
        for sep in ("x", "×", "*"):
            if sep in t:
                a, b = t.split(sep)
                return "rectangular", float(a), float(b)
        return "circular", float(t), 0.0
    except ValueError:
        raise ValueError(f"Medida no válida: '{label}' (usa Ø315, 400x200 o 600 oval 250)") from None
