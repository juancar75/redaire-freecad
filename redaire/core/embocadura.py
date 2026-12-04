# SPDX-License-Identifier: GPL-3.0-or-later
"""Embocadura de rejilla: pieza entre la cara del conducto y una rejilla (o persiana) de otra medida.

Cuando una rejilla de pared o una toma exterior va al final de un conducto y su L×H no coincide
con la cara del conducto (más pequeña, más grande o de otra proporción), hace falta una
**embocadura**: una transformación piramidal de chapa desde la cara del conducto hasta el marco
de la rejilla. RedAire la calcula (ΔP con la tabla SMACNA de transiciones, la misma de las
reducciones), la mide (UNE 100716, como reducción), la dibuja (3D, con su aislamiento) y la exporta
(IFC, IfcDuctFitting TRANSITION).

Criterios RedAire (no los fija ninguna norma):

* **Orientación**: la rejilla va con su L en el ancho del conducto; se gira 90° solo si así no
  cabe y girada sí (la misma regla que el dibujo).
* **Largo**: el necesario para que cada lado se abra o se cierre con un ángulo total
  ``θ`` (el de las reducciones de la librería, 30° por defecto), y nunca menos de ``MIN_MM``.
* **Sin embocadura** si la cara y la rejilla coinciden (±``TOL_MM``), p. ej. el cuello de una
  rejilla lateral, que ya se hace a la medida de la rejilla.
"""
import math
from typing import Optional, Tuple

MIN_MM = 100.0      # largo mínimo de la embocadura (mm), criterio
TOL_MM = 5.0        # diferencia de medida que no necesita embocadura (mm)
TYPES = ("rejilla", "toma exterior")   # tipos de catálogo que van de frente al final del conducto


def oriented(face_a: float, face_b: float, L: float, H: float) -> Tuple[float, float, bool]:
    """(ancho, alto, girada) de la rejilla puesta en la cara a×b del conducto."""
    if L > face_a + 1e-6 and L <= face_b + 1e-6 and H <= face_a + 1e-6:
        return H, L, True
    return L, H, False


def face_dims(section) -> Tuple[float, float]:
    """Ancho y alto de la cara del conducto (circular: Ø×Ø)."""
    b = section.b if section.shape != "circular" else section.a
    return float(section.a), float(b or section.a)


def needed(section, L: float, H: float) -> Optional[Tuple[float, float]]:
    """Medida (ancho, alto) de la boca de la rejilla si hace falta embocadura; None si no."""
    a, b = face_dims(section)
    w, h, _ = oriented(a, b, L, H)
    if section.shape == "rectangular" and abs(a - w) <= TOL_MM and abs(b - h) <= TOL_MM:
        return None
    return w, h


def length_mm(section, w: float, h: float, theta_deg: float = 30.0) -> float:
    """Largo de la embocadura: cada lado con medio ángulo θ/2, y al menos MIN_MM."""
    a, b = face_dims(section)
    d = max(abs(a - w), abs(b - h)) / 2
    t = math.tan(math.radians(max(5.0, min(theta_deg, 90.0)) / 2))
    return max(MIN_MM, d / t)
