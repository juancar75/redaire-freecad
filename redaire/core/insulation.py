# SPDX-License-Identifier: GPL-3.0-or-later
"""Tipo de conducto (sin aislar, aislamiento exterior, pared doble, aislado por dentro) y aislamiento.

Qué cambia según el tipo
------------------------
* Peso por metro (soportes): chapa + aislamiento (espesor × densidad) + segunda chapa en pared doble.
* Medición: el aislamiento exterior se mide aparte en m² (superficie exterior del conducto,
  criterio RedAire); pared doble y aislado por dentro se valoran como conducto propio (tarifa por ml).
* RITE IT 1.2.4.2.2 (aire tratado en impulsión): espesor mínimo con conductividad de referencia
  0,040 W/(m·K) a 10 °C, solo hasta 70 kW de generación: 30 mm en interiores y 50 mm en
  exteriores; ramales finales < 5 m: 13 mm si hay impedimento físico demostrable; > 70 kW:
  justificar pérdidas. Con otra conductividad: ecuaciones de IT 1.2.4.2.1.2 (abajo).

Aislado por dentro: el aire pasa por la **sección libre** (nominal − 2·espesor, HIPÓTESIS: la
medida nominal es la de la chapa; VERIFICAR con el fabricante) y roza con el aislante (rugosidad
de ``materials`` en la configuración, VERIFICAR). El dimensionado elige la medida nominal cuya
sección libre cumple velocidad y fricción.
"""
from __future__ import annotations

import math
from typing import Optional, Tuple

DUCT_TYPES = {
    "sin_aislar": "Chapa sin aislar",
    "aislado_exterior": "Chapa + aislamiento exterior",
    "doble_pared": "Pared doble preaislado",
    "aislado_interior": "Aislado por dentro (espuma elastomérica)",
    "climaver": "Panel autoportante de lana de vidrio CLIMAVER",
}

#: Pared doble (chapa interior-chapa exterior, como la tarifa MetalAir) y unión de los preaislados
DOUBLE_WALL = {"galva_galva": "galvanizado-galvanizado", "inox_galva": "inox-galvanizado",
               "inox_inox": "inox-inox"}
UNIONS = {"manguitos": "unión con manguitos", "cierre_rapido": "unión con cierres rápidos"}

#: Aislantes. λ y densidad REPRESENTATIVOS (dependen del producto): VERIFICAR con la ficha.
MATERIALS = {
    "lana_mineral_manta": {"label": "Manta de lana mineral con aluminio", "lambda": 0.040, "density": 20.0},
    "espuma_elastomerica": {"label": "Espuma elastomérica", "lambda": 0.036, "density": 55.0},
    "lana_mineral_panel": {"label": "Panel de lana mineral", "lambda": 0.035, "density": 70.0},
}

RITE = "RITE IT 1.2.4.2.2"
LAMBDA_REF = 0.040
MIN_INTERIOR_MM = 30.0
MIN_EXTERIOR_MM = 50.0
MIN_SHORT_BRANCH_MM = 13.0
RITE_MAX_KW = 70.0


def rite_min_mm(location: str = "interior", lam: float = LAMBDA_REF, d_mm: Optional[float] = None,
                power_kw: Optional[float] = None) -> Tuple[Optional[float], str]:
    """Espesor mínimo RITE (mm) para un conducto de impulsión de aire tratado.

    Con λ ≠ 0,040 se corrige con IT 1.2.4.2.1.2: superficie plana d = d_ref·λ/λ_ref; cilíndrica
    d = D/2·[exp(λ/λ_ref·ln((D + 2·d_ref)/D)) − 1] (en el BOE las ecuaciones son imágenes:
    transcripción VERIFICAR). Devuelve (mm o None, fuente/nota).
    """
    if power_kw is not None and power_kw > RITE_MAX_KW:
        return None, f"{RITE}: más de {RITE_MAX_KW:g} kW: justificar que las pérdidas no superan las de los espesores mínimos"
    dref = MIN_EXTERIOR_MM if location == "exterior" else MIN_INTERIOR_MM
    if abs(lam - LAMBDA_REF) < 1e-9:
        return dref, f"{RITE}: {dref:g} mm en {location}es (λ 0,040)"
    if d_mm:                                     # conducto circular: ecuación cilíndrica
        d = d_mm / 2 * (math.exp(lam / LAMBDA_REF * math.log((d_mm + 2 * dref) / d_mm)) - 1)
        src = "cilíndrica"
    else:
        d = dref * lam / LAMBDA_REF
        src = "plana"
    return round(d, 1), f"{RITE} con IT 1.2.4.2.1.2 ({src}): {dref:g} mm a λ 0,040 → {d:.1f} mm a λ {lam:g}"


def insulation_mm(duct_type: str, thickness: float, location: str, material: str, sec) -> Tuple[float, str]:
    """Espesor de aislamiento del tramo: el puesto, o el mínimo RITE si es 0 (aislado ext./int.)."""
    if duct_type == "sin_aislar":
        return 0.0, ""
    if thickness and thickness > 0:
        return float(thickness), "elegido"
    lam = MATERIALS.get(material, {}).get("lambda", LAMBDA_REF)
    d = sec.a if (sec is not None and sec.shape == "circular") else None
    e, note = rite_min_mm(location, lam, d)
    return (e or 0.0), note


def weights(sec, sheet_mm: Optional[float], duct_type: str, e_mm: float, material: str,
            density_steel: float = 7850.0) -> dict:
    """Peso por metro de conducto: chapa, aislamiento y segunda chapa (pared doble). kg/m."""
    per = sec.perimeter_m
    out = {"sheet": None if sheet_mm is None else per * sheet_mm / 1000 * density_steel,
           "insulation": 0.0, "outer_sheet": 0.0}
    rho = MATERIALS.get(material, {}).get("density", 0.0)
    if e_mm > 0 and duct_type != "sin_aislar":
        if sec.shape == "circular":
            d = sec.a / 1000
            area = math.pi * ((d + 2 * e_mm / 1000) ** 2 - d ** 2) / 4
        else:
            a, b = sec.a / 1000, (sec.b or sec.a) / 1000
            e = e_mm / 1000
            area = (a + 2 * e) * (b + 2 * e) - a * b
        out["insulation"] = area * rho
        if duct_type == "doble_pared" and sheet_mm is not None:
            outer_per = (math.pi * (sec.a / 1000 + 2 * e_mm / 1000) if sec.shape == "circular"
                         else 2 * ((sec.a + (sec.b or sec.a)) / 1000 + 4 * e_mm / 1000))
            out["outer_sheet"] = outer_per * sheet_mm / 1000 * density_steel
    return out


#: material de la configuración (rugosidad) que da la cara interior de cada aislante
LINING_MATERIAL = {"espuma_elastomerica": "espuma_elastomerica", "lana_mineral_manta": "panel_lana_vidrio",
                   "lana_mineral_panel": "panel_lana_vidrio"}


def free_section(sec, e_mm: float):
    """Sección libre de un conducto aislado por dentro (None si no queda paso)."""
    from .section import Section
    if sec.shape == "circular":
        d = sec.a - 2 * e_mm
        return Section("circular", d) if d > 20 else None
    a, b = sec.a - 2 * e_mm, (sec.b or sec.a) - 2 * e_mm
    if a <= 20 or b <= 20:
        return None
    return Section(sec.shape, a, b)


def enlarged_section(sec, e_mm: float):
    """Sección exterior del aislamiento (la del conducto + 2·espesor)."""
    from .section import Section
    if sec.shape == "circular":
        return Section("circular", sec.a + 2 * e_mm)
    return Section(sec.shape, sec.a + 2 * e_mm, (sec.b or sec.a) + 2 * e_mm)


def shell_sections(sec, e_mm: float, duct_type: str):
    """(sección exterior, sección interior) de la capa de aislamiento para dibujarla y medirla.

    Exterior y pared doble: del conducto hacia fuera; aislado por dentro: del conducto a la
    sección libre. None si no hay aislamiento.
    """
    if duct_type == "sin_aislar" or e_mm <= 0:
        return None
    if duct_type == "aislado_interior":
        inner = free_section(sec, e_mm)
        return (sec, inner) if inner is not None else None
    return enlarged_section(sec, e_mm), sec


POSITION = {"aislado_exterior": "exterior", "doble_pared": "entre chapas", "aislado_interior": "interior"}
