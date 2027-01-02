# SPDX-License-Identifier: GPL-3.0-or-later
"""Clasificación GuBIMClass v1.2 de las piezas de RedAgua, con los títulos de ``redaire/core/gubimclass.py``. Sin FreeCAD ni Qt.

Cada pieza lleva un código y, si la tabla no tiene una entrada exacta para ella, una nota con el criterio: el IFC no da por exacto lo que no lo es. Las salas
y los puertos no se clasifican: GuBIMClass es de elementos.
"""
from __future__ import annotations

from typing import Dict, Sequence, Tuple

from . import suelo_inventario as iv

SUELO, LINEAS, VALVULAS, SECUNDARIO, MANDO = "50.30.50.30", "50.30.30.20", "50.30.20.60", "50.30.20", "50.30.60"
CANAL_SAN, VALV_SAN, DISP_SAN, DEPOSITO = "50.10.20.30", "50.10.20.10", "50.10.20.20", "50.10.10.30"
EXACTA = "Entrada exacta"
_PARTE = "sin entrada propia: va con el sistema del que es parte, el suelo radiante"
_GRUPO = "sin entrada propia: se usa la del grupo"
#: clase de pieza → código y criterio ("" si la entrada es exacta)
FIJAS: Dict[str, Tuple[str, str]] = {
    iv.TUBO: (SUELO, ""), iv.PANEL: (SUELO, _PARTE), iv.BANDA: (SUELO, _PARTE), iv.MORTERO: (SUELO, _PARTE), iv.JUNTA: (SUELO, _PARTE), iv.CURVA: (SUELO, _PARTE), iv.FUNDA: (SUELO, _PARTE),
    iv.RACOR: (SUELO, _PARTE), iv.COLECTOR: (SUELO, _PARTE), iv.ARMARIO: (SUELO, _PARTE), iv.MARCO: (SUELO, _PARTE),
    "valvula": (VALVULAS, ""), "caudalimetro": (VALVULAS, ""), iv.LLAVES: (VALVULAS, ""), "tres_vias": (VALVULAS, ""),
    iv.TERMOSTATO: (MANDO, _GRUPO), iv.CAJA: (MANDO, _GRUPO), iv.MODULO: (MANDO, _GRUPO), iv.CABEZAL: (MANDO, _GRUPO),
    "bomba": ("50.30.10.20", ""), "interior": ("50.30.10.30", ""), "deposito": (DEPOSITO, ""),
    "filtro": (SECUNDARIO, _GRUPO), "resistencia": (SECUNDARIO, _GRUPO), "bandeja": (SECUNDARIO, _GRUPO),
    "llenado": (VALVULAS, "grupo de llenado: sin entrada propia, va con las válvulas de climatización"),
    "fancoil": ("50.30.10.30", ""), "valvula_fancoil": (VALVULAS, ""), "valvula_cambio": (VALVULAS, ""), "actuador": (MANDO, _GRUPO), "mando": (MANDO, _GRUPO),
    "desague": ("50.20.20.30", "desagüe de condensados: sin entrada propia, va con las aguas grises, a donde vierte"),
    "soporte": ("50.100.10.10", ""), "pasamuros": ("50.100.10", _GRUPO)}
#: clase → lo que es en la red de calefacción y en la de agua sanitaria
SEGUN_RED: Dict[str, Tuple[Tuple[str, str], Tuple[str, str]]] = {
    **{k: ((LINEAS, ""), (CANAL_SAN, "")) for k in ("tuberia", "codo", "te", "adaptador")},
    "aislante": ((LINEAS, "aislamiento: el código de su tubo"), (CANAL_SAN, "aislamiento: el código de su tubo")),
    **{k: ((VALVULAS, ""), (VALV_SAN, "")) for k in ("llave", "retencion", "reductora", "purgador", "seguridad", "anticongelante", "diferencial")},
    "circulador": (("50.30.20.10", ""), (DISP_SAN, "bomba de recirculación: no es un grupo de presión, va como dispositivo de fontanería")),
    "vaso": ((SECUNDARIO, _GRUPO), (DEPOSITO, "vaso de expansión: sin entrada propia, va con los depósitos"))}


def codigo(p: iv.Pieza, piezas: Sequence[iv.Pieza] = ()) -> Tuple[str, str]:
    """(código, criterio) de una pieza; ("", "") si su clase no está. ``piezas``: las de su inventario, para saber la red de lo que va en un tramo."""
    t = next((q for q in piezas if q.codigo == p.datos.get("Tramo")), None)
    redes = {x.red for q in (p, t) if q is not None for x in q.puertos}
    if p.clase == iv.CABLE:
        return ("50.60.30.60", "") if "Eléctrica" in redes else ("50.30.60.10", "")
    if p.clase in FIJAS:
        return FIJAS[p.clase]
    if p.clase in SEGUN_RED:
        return SEGUN_RED[p.clase][bool(redes & {"ACS", "Agua fría"})]
    return "", ""
