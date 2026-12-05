# SPDX-License-Identifier: GPL-3.0-or-later
"""Colores por tipo de elemento (vista de FreeCAD, modelo BIM e IFC).

Los colores se pueden cambiar en la configuración (clave ``colores``, RGB de 0 a 1). Categorías:

- conducto: tramos y piezas (codos, reducciones, tes)
- difusor: difusores (tipo «difusor» o catálogo «difusor rotacional»)
- rejilla: rejillas y bocas (también las de conducto 21-SVC/21-DVC)
- toma: tomas exteriores y persianas (210-TA)
- compuerta: compuertas (IfcDamper)
- equipo: ventilador y recuperador
- aislamiento: aislamiento de conductos (IfcCovering INSULATION)
"""
from __future__ import annotations

from typing import Dict, Optional, Tuple

RGB = Tuple[float, float, float]

DEFAULT_COLORS: Dict[str, RGB] = {
    "conducto": (0.72, 0.75, 0.78),      # chapa galvanizada
    "difusor": (0.95, 0.55, 0.15),       # naranja
    "rejilla": (0.18, 0.52, 0.85),       # azul
    "toma": (0.30, 0.62, 0.32),          # verde
    "compuerta": (0.85, 0.20, 0.20),     # rojo
    "equipo": (0.32, 0.36, 0.58),        # azul oscuro
    "aislamiento": (0.93, 0.84, 0.45),   # amarillo claro
    "flexible": (0.93, 0.92, 0.86),      # aluminio claro del flexible (anillos de la espiral en el 3D)
    "registro": (0.55, 0.25, 0.70),      # morado: registros de inspección y limpieza (UNE-EN 12097)
}
NAMES = {"conducto": "Conductos", "difusor": "Difusores", "rejilla": "Rejillas", "toma": "Tomas exteriores",
         "compuerta": "Compuertas", "equipo": "Equipos", "aislamiento": "Aislamiento",
         "flexible": "Conducto flexible", "registro": "Registros de limpieza"}


def palette(cfg: Optional[dict] = None) -> Dict[str, RGB]:
    """Colores por categoría: los de la configuración sobre los de por defecto."""
    out = dict(DEFAULT_COLORS)
    for k, v in ((cfg or {}).get("colores") or {}).items():
        if k in out and len(v) == 3:
            out[k] = tuple(float(c) for c in v)
    return out


def terminal_category(kind: str = "", model: str = "") -> str:
    """Categoría de un terminal por su tipo y su catálogo."""
    from .terminals import catalogs
    cat = catalogs().get(model, {}) if model and model != "manual" else {}
    if cat.get("kind") == "louver" or kind == "toma exterior":
        return "toma"
    if cat.get("type") == "difusor rotacional" or (not cat and kind == "difusor"):
        return "difusor"
    if cat.get("type", "").startswith("difusor"):
        return "difusor"
    return "rejilla"


def element_category(key: tuple, net=None, res=None) -> str:
    """Categoría de un elemento de la red por su clave ('seg'|'fit'|'term', id)."""
    if key[0] == "seg" and res is not None:
        s = getattr(res, "segments", {}).get(key[1])
        if s is not None and getattr(s, "material", "") == "flexible":
            return "flexible"
    if key[0] == "term" and net is not None and key[1] in net.terminals:
        t = net.terminals[key[1]]
        return terminal_category(t.kind, t.model)
    if key[0] == "term":
        return "rejilla"
    if key[0] in ("fan", "rec"):
        return "equipo"
    if key[0] == "ins":
        return "aislamiento"
    if key[0] == "reg":
        return "registro"
    return "conducto"


def ifc_category(ifc_class: str, predefined: str = "", tipo: str = "", modelo: str = "") -> str:
    """Categoría de un producto IFC exportado por RedAire."""
    if ifc_class == "IfcAirTerminal":
        if tipo or modelo:
            return terminal_category(tipo, modelo)
        return {"DIFFUSER": "difusor", "LOUVRE": "toma"}.get(predefined, "rejilla")
    if ifc_class == "IfcDamper":
        return "compuerta"
    if ifc_class in ("IfcFan", "IfcAirToAirHeatRecovery", "IfcUnitaryEquipment", "IfcSensor", "IfcController",
                     "IfcElectricDistributionBoard", "IfcDuctSilencer", "IfcAlarm"):
        return "equipo"
    if ifc_class == "IfcCovering":
        return "aislamiento"
    if ifc_class == "IfcDuctFitting" and predefined == "USERDEFINED":
        return "registro"
    if ifc_class == "IfcDuctSegment" and predefined == "FLEXIBLESEGMENT":
        return "flexible"
    return "conducto"
