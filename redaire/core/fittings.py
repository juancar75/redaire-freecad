# SPDX-License-Identifier: GPL-3.0-or-later
"""Accesorios (piezas especiales) y librerías de coeficientes.

Una librería recibe un `Fitting` y devuelve (K, fuente). Si no tiene dato
devuelve (None, motivo) y el cálculo queda PENDIENTE: nunca se suma 0 en silencio.

K siempre referido a la presión dinámica con velocidad REAL del tramo de salida.

- `GenericLibrary`: coeficientes de partida de `data.DEFAULTS["fittings"]`.
  Marcados como "genérico": el resultado sale como NO VALIDADO.
- Las librerías SMACNA/Idelchik de la herramienta AIRTUB se enchufan aquí
  implementando el mismo método `k()`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from .data import interp


@dataclass
class Fitting:
    """Pieza especial detectada por el solver (codo, reducción, derivación o pérdida adicional).

    La pérdida se carga en `seg_out` y se calcula con la presión dinámica de la velocidad de
    salida: dp = k * Pv(v_out). Si k es None la pieza queda PENDIENTE.
    """
    id: str
    kind: str                 # codo | reduccion | derivacion
    node: str
    seg_in: Optional[str]     # tramo de entrada (aguas arriba)
    seg_out: str              # tramo de salida: el que "carga" la pérdida
    shape: str
    angle: float = 0.0        # grados de cambio de dirección
    path: str = ""            # derivacion: "recto" | "ramal"
    q_in: float = 0.0
    q_out: float = 0.0
    v_in: float = 0.0         # velocidad real entrada (m/s)
    v_out: float = 0.0        # velocidad real salida (m/s)
    size_in: str = ""
    size_out: str = ""
    detail: str = ""          # p.ej. R/D y nº de gajos
    rd: Optional[float] = None
    gores: Optional[int] = None
    shape_in: str = ""
    a_in: float = 0.0         # m2 sección real de entrada
    a_out: float = 0.0        # m2 sección real de salida
    bend_w: float = 0.0       # mm lado en el plano del codo (W de SMACNA)
    bend_h: float = 0.0       # mm lado perpendicular (H de SMACNA)
    subtype: str = ""         # adicional: "genérica" o tipo de compuerta (model.DAMPER_TYPES)
    length: Optional[float] = None   # adicional/compuerta: largo de catálogo (mm) o None
    a_branch: float = 0.0     # derivación de paso recto: m2 del ramal del mismo nudo (14-13A)
    branch_angle: float = 0.0  # derivación de paso recto: ángulo de ese ramal (grados)
    # resultados
    k: Optional[float] = None
    source: str = ""
    dp: Optional[float] = None


class GenericLibrary:
    """Coeficientes K genéricos de `fittings` en la configuración (orientativos: marcan VERIFICAR)."""
    name = "genérico"

    def __init__(self, cfg: dict):
        self.c = cfg["fittings"]

    def k(self, f: Fitting) -> Tuple[Optional[float], str]:
        """K (referido a la velocidad de salida) y texto de fuente de la pieza `f`."""
        c = self.c
        if f.kind == "codo":
            base = c.get(f"codo_{f.shape}_90")
            if base is None:
                return None, f"sin coeficiente para codo {f.shape}"
            return base * interp(c["angle_factor"], f.angle), "genérico (VERIFICAR)"
        if f.kind == "derivacion":
            key = "derivacion_recto" if f.path == "recto" else "derivacion_ramal"
            return c[key], "genérico (VERIFICAR)"
        if f.kind == "reduccion":
            return c["reduccion"], "genérico (VERIFICAR)"
        return None, f"tipo de accesorio desconocido: {f.kind}"


class StrictLibrary(GenericLibrary):
    """Sin valores genéricos: todo lo que no venga de fuente queda PENDIENTE."""
    name = "estricta"

    def k(self, f: Fitting):
        """Siempre PENDIENTE: obliga a usar una librería con fuente."""
        return None, "PENDIENTE: sin coeficiente con fuente (cargar librería SMACNA)"
