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


PANT_GAP = 100.0   # mm entre los conductos de un pantalón (criterio RedAire: sitio para cuelgues y montaje)


@dataclass(frozen=True)
class Section:
    """Sección de conducto. Circular: a = Ø. Rectangular: a x b. Oval: a = eje mayor, b = menor."""
    shape: str          # circular | rectangular | oval
    a: float            # mm: diámetro (circular) o ancho / eje mayor
    b: float = 0.0      # mm: alto / eje menor (0 en circular)
    n: int = 1          # conductos iguales en paralelo («pantalón»: se abre en n y se vuelve a unir)

    # ------------------------------------------------------------ geometría
    @property
    def area_m2(self) -> float:
        """Área interior (m²)."""
        return self.one_area_m2 * self.n

    @property
    def one_area_m2(self) -> float:
        """Área interior de UN conducto (m²); en pantalón, la de cada pierna."""
        a, b = self.a / 1000, self.b / 1000
        if self.shape == "circular":
            return math.pi * a * a / 4
        if self.shape == "rectangular":
            return a * b
        # oval plano: rectángulo (a-b)·b + círculo de diámetro b
        return (a - b) * b + math.pi * b * b / 4

    @property
    def perimeter_m(self) -> float:
        """Perímetro (m): base de la medición de chapa (en pantalón, la suma de los n conductos)."""
        return self.one_perimeter_m * self.n

    @property
    def one_perimeter_m(self) -> float:
        """Perímetro de UN conducto (m)."""
        a, b = self.a / 1000, self.b / 1000
        if self.shape == "circular":
            return math.pi * a
        if self.shape == "rectangular":
            return 2 * (a + b)
        return 2 * (a - b) + math.pi * b

    @property
    def de_mm(self) -> float:
        """Diámetro equivalente a igualdad de caudal y fricción (de UN conducto: en pantalón cada pierna
        lleva Q/n, ver :meth:`q_one`)."""
        if self.shape == "circular":
            return self.a
        if self.shape == "rectangular":
            # Huebscher (ASHRAE/SMACNA): De = 1.30 (ab)^0.625 / (a+b)^0.25
            a, b = self.a, self.b
            return 1.30 * (a * b) ** 0.625 / (a + b) ** 0.25
        # Heyt & Diaz (ASHRAE/SMACNA, oval plano): De = 1.55 A^0.625 / P^0.25
        A = self.one_area_m2 * 1e6        # mm2
        P = self.one_perimeter_m * 1e3    # mm
        return 1.55 * A ** 0.625 / P ** 0.25

    @property
    def major_mm(self) -> float:
        """Lado o eje mayor (mm): entra en las tablas de espesores."""
        return max(self.a, self.b)

    def label(self) -> str:
        """Texto de la medida: 'Ø315', '400x200', '600 oval 250' o, en pantalón, '2×(800x200)'."""
        if self.shape == "circular":
            one = f"Ø{self.a:.0f}"
        else:
            sep = "x" if self.shape == "rectangular" else " oval "
            one = f"{self.a:.0f}{sep}{self.b:.0f}"
        return f"{self.n}×({one})" if self.n > 1 else one

    def single(self) -> "Section":
        """Uno de los conductos del pantalón (la misma sección si no lo es)."""
        return Section(self.shape, self.a, self.b) if self.n > 1 else self

    def envelope(self) -> "Section":
        """Bulto del pantalón: los n conductos uno al lado del otro, separados PANT_GAP (para dibujar
        transiciones y ver si cabe); la misma sección si no es pantalón."""
        if self.n <= 1:
            return self
        if self.shape == "circular":
            return Section("oval", self.n * self.a + (self.n - 1) * PANT_GAP, self.a)
        return Section(self.shape, self.n * self.a + (self.n - 1) * PANT_GAP, self.b)

    def q_one(self, q_m3h: float) -> float:
        """Caudal por conducto (m³/h): Q/n."""
        return q_m3h / self.n

    def velocity(self, q_m3h: float) -> float:
        """Velocidad real (m/s) = Q / área. Se usa en accesorios y límites de velocidad."""
        return q_m3h / 3600 / self.area_m2

    def velocity_eq(self, q_m3h: float) -> float:
        """Velocidad ficticia (m/s) en el diámetro equivalente. Solo para la fricción."""
        de = self.de_mm / 1000
        return self.q_one(q_m3h) / 3600 / (math.pi * de * de / 4)


def parse_lock(label: str):
    """Medida bloqueada de un tramo, como en EasyDuct: '500x300' (las dos), '500x?' (solo el ancho), '?x300' (solo el
    alto) u 'Ø250'. Devuelve (forma, ancho o Ø, alto); None en la cota libre y forma '' si solo hay una cota."""
    t = label.strip().lower().replace("×", "x")
    if "?" in t and "x" in t:
        a, b = (p.strip() for p in t.split("x", 1))
        try:
            w = None if a == "?" else float(a.replace(",", "."))
            h = None if b == "?" else float(b.replace(",", "."))
        except ValueError:
            raise ValueError(f"Medida no válida: '{label}' (usa 500x?, ?x300, 400x200 o Ø315)") from None
        if w is None and h is None:
            raise ValueError("Bloquea al menos el ancho o el alto")
        return "", w, h
    return parse_label(label)


def lock_text(label: str) -> str:
    """Qué está bloqueado, en palabras: 'alto 300 bloqueado', 'ancho 500 bloqueado' o 'medida bloqueada'."""
    try:
        shape, a, b = parse_lock(label)
    except ValueError:
        return ""
    if shape:
        return "medida bloqueada"
    return f"ancho {a:.0f} bloqueado" if b is None else f"alto {b:.0f} bloqueado"


def parse_label(label: str):
    """'Ø315' -> ('circular', 315, 0); '400x200' -> rectangular; '600 oval 250' -> oval."""
    import re
    m = re.match(r"^\s*\d+\s*[×x*]\s*\((.*)\)\s*$", label)
    if m:                                    # pantalón '2×(800x200)': la medida de cada conducto
        label = m.group(1)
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
