# SPDX-License-Identifier: GPL-3.0-or-later
"""Clasificación GuBIMClass v1.2 (GuBIMCat) de los elementos que RedAire lleva al IFC.

Fuente: tabla oficial de GuBIMCat, https://github.com/GuBIMCat/GuBIMClass, «GuBIMClass v.1.2_ES»
(código y título de cada entrada). Solo se copian los códigos que usan RedAire y RedAgua.

GuBIMClass clasifica elementos constructivos por su función: los espacios (IfcSpace) no tienen entrada.
Criterios de RedAire donde la tabla no tiene entrada exacta (marcados «criterio» abajo):
- Detectores de CO y NO2 del garaje → 50.40.50.20 «Detector de gases» (la única entrada de detección de gases;
  50.30.60.20 es de CO2).
- Central de detección de CO → 50.30.60 «Dispositivos de maniobra y control» (de instalaciones térmicas y de
  ventilación; no hay entrada de centrales de gases).
- Panel de alarma «Atmósfera peligrosa» → 50.80.50 «Elementos de aviso y alarma».
- Aislamiento y registros de un conducto → el código del conducto.
"""
from __future__ import annotations

from typing import Dict, Optional

NAME = "GuBIMClass"
EDITION = "1.2"
SOURCE = "GuBIMCat"
LOCATION = "https://github.com/GuBIMCat/GuBIMClass"

TITLES: Dict[str, str] = {
    "20.20.10.10": "Pilares",
    "20.20.20.20": "Jácenas",
    "50.30.10.30": "Unidades interiores de instalaciones térmicas",
    "50.30.10.80": "Ventiladores",
    "50.30.10.90": "Recuperadores",
    "50.30.20.20": "Silenciadores",
    "50.30.20.30": "Compuertas",
    "50.30.40.10": "Aportación de aire primario",
    "50.30.40.20": "Extracción de aire primario",
    "50.30.40.30": "Impulsión de aire tratado",
    "50.30.40.40": "Retorno de aire tratado",
    "50.30.40.50": "Extracción de humos",
    "50.30.50.20": "Difusores",
    "50.30.50.50": "Rejillas",
    "50.30.60": "Dispositivos de maniobra y control",
    "50.30.60.20": "Detectores de CO2",
    "50.40.50.20": "Detector de gases",
    "50.50.30.20": "Cuadros de mando para contra incendios",
    "50.60.20.20": "Cuadros de mando eléctrico",
    "50.80.50": "Elementos de aviso y alarma",
    # agua (redagua/core/clasificacion.py)
    "50.10.10.30": "Depósitos, acumuladores y calentadores",
    "50.10.20.10": "Válvulas e instrumentos de medida y control de flujo de fontanería",
    "50.10.20.20": "Dispositivos de fontanería",
    "50.10.20.30": "Canalizaciones de agua sanitaria",
    "50.20.20.30": "Canalizaciones de aguas grises",
    "50.30.10.20": "Unidades exteriores de instalaciones térmicas",
    "50.30.20": "Equipos secundarios de instalaciones térmicas",
    "50.30.20.10": "Equipos de bombeo de instalaciones térmicas",
    "50.30.20.60": "Válvulas e instrumentos de medida y control de flujo de climatización",
    "50.30.30.20": "Líneas hidráulicas",
    "50.30.50.30": "Suelo radiante",
    "50.30.60.10": "Cableado / BUS de climatización",
    "50.60.30.60": "Cableado eléctrico",
    "50.100.10": "Elementos comunes de instalaciones",
    "50.100.10.10": "Elementos de apoyo",
}

# Tipo de red (propiedad TipoRed) -> conducto
DUCTS = {"Admisión": "50.30.40.10", "Extracción": "50.30.40.20", "Expulsión": "50.30.40.20",
         "Impulsión": "50.30.40.30", "Retorno": "50.30.40.40"}

_DUCT_CLASSES = ("IfcDuctSegment", "IfcDuctFitting", "IfcCovering")


def code(ifc_class: str, predefined: Optional[str], props: Dict[str, object], smoke: bool = False) -> Optional[str]:
    """Código GuBIMClass de un elemento, o None si no tiene (espacios, puertos...).

    ``props``: propiedades del Pset RedAire_Calculo. ``smoke``: el circuito del elemento extrae humos (su
    ventilador tiene clase de humos F300/F400), y entonces sus conductos van a «Extracción de humos»."""
    pre = (predefined or "").upper()
    text = " ".join(str(props.get(k, "")) for k in ("Descripcion", "Elemento", "Tipo")).lower()
    if ifc_class in _DUCT_CLASSES:
        red = str(props.get("TipoRed", ""))
        if red not in DUCTS:
            return None
        if smoke and DUCTS[red] == "50.30.40.20":
            return "50.30.40.50"
        return DUCTS[red]
    if ifc_class == "IfcFan":
        return "50.30.10.80"
    if ifc_class == "IfcAirToAirHeatRecovery":
        return "50.30.10.90"
    if ifc_class in ("IfcUnitaryEquipment", "IfcFanCoil"):
        return "50.30.10.30"
    if ifc_class == "IfcDuctSilencer":
        return "50.30.20.20"
    if ifc_class == "IfcDamper":
        return "50.30.20.30"
    if ifc_class == "IfcAirTerminal":
        return "50.30.50.20" if pre == "DIFFUSER" else "50.30.50.50"
    if ifc_class == "IfcSensor":
        return "50.30.60.20" if pre == "CO2SENSOR" else "50.40.50.20"           # criterio para CO y NO2
    if ifc_class == "IfcController":
        return "50.30.60"                                                       # criterio
    if ifc_class == "IfcAlarm":
        return "50.80.50"                                                       # criterio
    if ifc_class == "IfcElectricDistributionBoard":
        return "50.50.30.20" if "bombero" in text else "50.60.20.20"
    if ifc_class == "IfcBeam":
        return "20.20.20.20"
    if ifc_class == "IfcColumn":
        return "20.20.10.10"
    return None


def is_smoke_fan(props: Dict[str, object]) -> bool:
    """Ventilador de extracción de humos: tiene clase de humos (p. ej. «300ºC/2h»)."""
    v = str(props.get("ClaseHumos", "") or "").strip().lower()
    return bool(v) and v not in ("no", "-", "ninguna", "sin clase", "pendiente")
