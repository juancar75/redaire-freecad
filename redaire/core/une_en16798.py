# SPDX-License-Identifier: GPL-3.0-or-later
"""UNE-EN 16798-3:2025 (ventilación de edificios no residenciales): lo que usa RedAire.

- **Potencia específica del ventilador** (9.5.1, fórmula 1, pág. 42): P_SFP = P / q_v en W/(m³/s),
  con P la potencia eléctrica absorbida y q_v el caudal del ventilador. Categorías de la tabla 16
  (pág. 43, límite superior de cada una) y suplementos de la tabla 17 (pág. 44) para componentes
  especiales, que desplazan los límites (9.5.2.2).
- **Equilibrado de caudales** (9.4, tabla 15, pág. 42): categorías AB 1 a AB 5 según la relación entre
  caudal de extracción e impulsión de la zona (sin viento ni tiro). En la edición UNE de dic. 2025 las
  filas de la tabla están corridas (la fila AB 3 lleva dos intervalos y AB 5 va vacía): se toma el orden
  natural AB 1 ≥ 1,15; AB 2 [1,05, 1,15); AB 3 [0,95, 1,05); AB 4 [0,85, 0,95); AB 5 < 0,85 (VERIFICAR
  la errata con la EN).
- **Estanquidad de la distribución** (9.8.6, tabla 23, pág. 55): clases ATC 1 a ATC 7 con
  f_máx = c · p_t^0,65 · 10⁻³ m³/(s·m²); por defecto (anexo B.4.5, pág. 66, informativo) mínima ATC 4 y
  recomendada ATC 3. La NOTA de la tabla 23 da 0,675 como valor por defecto si no se mide: es 10 veces
  el de ATC 6 y parece errata (VERIFICAR); no se usa.

Los valores son los de la norma; el texto de la norma no se reproduce aquí.
"""
from __future__ import annotations

from typing import Dict, Optional, Tuple

SRC = "UNE-EN 16798-3:2025"

# Tabla 23 (pág. 55): clase -> c de f_máx = c · p_t^0,65 · 10⁻³ m³/(s·m²); ATC 7 sin clasificar
ATC = {"ATC 1": 0.00033, "ATC 2": 0.001, "ATC 3": 0.003, "ATC 4": 0.009, "ATC 5": 0.027, "ATC 6": 0.0675}
ATC_MIN, ATC_REC = "ATC 4", "ATC 3"     # B.4.5 (pág. 66, informativo)
# mismos coeficientes que las clases A/B/C/D de UNE-EN 1507 tabla 1 y UNE-EN 12237 tabla 2
ATC_OF_CLASS = {"A": "ATC 5", "B": "ATC 4", "C": "ATC 3", "D": "ATC 2"}


# Tabla 16: categoría -> límite superior de P_SFP en W/(m³/s); SFP 7 es "más de 4500"
SFP_LIMITS = [("SFP 0", 300.0), ("SFP 1", 500.0), ("SFP 2", 750.0), ("SFP 3", 1250.0),
              ("SFP 4", 2000.0), ("SFP 5", 3000.0), ("SFP 6", 4500.0)]

# Tabla 17: suplementos de P_SFP (W/(m³/s)) por componentes adicionales
SFP_EXTRAS: Dict[str, float] = {
    "etapa de filtro mecánico complementaria": 300.0,
    "filtro HEPA (EN 1822-1)": 1000.0,
    "filtro EPA (EN 1822-1)": 500.0,        # «EHPA» en el texto UNE: errata de EPA
    "filtro de gas": 300.0,
    "recuperación de calor H2 o superior (EN 13053:2019)": 300.0,
}


def sfp(q_m3h: float, power_w: float) -> Optional[float]:
    """P_SFP en W/(m³/s) (fórmula 1): potencia absorbida / caudal."""
    if not q_m3h or power_w is None:
        return None
    return power_w / (q_m3h / 3600.0)


def sfp_category(p_sfp: Optional[float], extra: float = 0.0) -> str:
    """Categoría SFP de la tabla 16 (con el suplemento de la tabla 17 sumado a los límites)."""
    if p_sfp is None:
        return "PENDIENTE"
    for name, lim in SFP_LIMITS:
        if p_sfp <= lim + extra:
            return name
    return "SFP 7"


def sfp_from_pressure(q_m3h: float, dp_pa: float, eta_total: float) -> Optional[float]:
    """P_SFP = Δp / η_tot (fórmula 1), con η_tot el rendimiento global (ventilador, motor, control)."""
    if not eta_total or dp_pa is None:
        return None
    return dp_pa / eta_total


def balance_category(q_supply: float, q_exhaust: float) -> Tuple[str, Optional[float]]:
    """Categoría de equilibrado AB de la tabla 15 y la relación q_extracción / q_impulsión."""
    if not q_supply or not q_exhaust:
        return "PENDIENTE", None
    r = q_exhaust / q_supply
    if r >= 1.15:
        cat = "AB 1"
    elif r >= 1.05:
        cat = "AB 2"
    elif r >= 0.95:
        cat = "AB 3"
    elif r >= 0.85:
        cat = "AB 4"
    else:
        cat = "AB 5"
    return cat, r


def leakage_m3h(area_m2: float, p_pa: float, cls: str) -> Optional[float]:
    """Fuga máxima de la clase ``cls`` (tabla 23) para una superficie de conducto y una presión."""
    c = ATC.get(cls)
    if c is None or not area_m2:
        return None
    return c * abs(p_pa) ** 0.65 * 1e-3 * area_m2 * 3600.0


BALANCE_TEXT = {"AB 1": "depresión fuerte (extracción ≥ 1,15 · impulsión)",
                "AB 2": "depresión (1,05–1,15)", "AB 3": "equilibrado (0,95–1,05)",
                "AB 4": "sobrepresión (0,85–0,95)", "AB 5": "sobrepresión fuerte (extracción < 0,85 · impulsión)"}
