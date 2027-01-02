# SPDX-License-Identifier: GPL-3.0-or-later
"""PCI con BIE: límites de norma, tubería y datos que hacen falta. Un solo sitio: si cambia la norma, se cambia aquí. Sin FreeCAD.

Fuentes:

* **RIPCI**: RD 513/2017, anexo I, sección 1.ª, apartado 5, redacción vigente desde el 10 de abril de 2025 (RD 164/2025).
* **UNE 23500:2021** (abastecimiento de agua). Sus tablas no van en el código: se leen de ``catalogs/pci/une_23500.json`` o, si no está, de
  ``pci/une_23500.json`` en la biblioteca del técnico (:func:`tablas`). Sin ellas no hay cálculo, y se dice.
* **Tubo de acero EN 10255**, serie media: exterior y espesor nominales. El interior se calcula (exterior menos dos espesores).
"""
from __future__ import annotations

import json
import math
import os
from typing import Dict, List, Optional, Tuple

RIPCI = "RIPCI, anexo I, 1.ª"
RIPCI_53, RIPCI_54 = RIPCI + ", 5.3", RIPCI + ", 5.4 (RD 164/2025)"
UNE = "UNE 23500:2021"

#: tipo de BIE (mm) → caudal mínimo (l/min), presión mínima en la entrada (bar), factor K mínimo y manguera más larga (m)
BIE = {25: {"q_min": 85.0, "p_min": 4.0, "K": 42.0, "manguera_max": 30.0},
       45: {"q_min": 160.0, "p_min": 3.5, "K": 85.0, "manguera_max": 20.0}}
P_MAX_BAR, MINUTOS, SIMULTANEAS = 9.0, 60.0, 2
SALIDA_MAX_M, SEPARACION_MAX_M, CHORRO_M, ALTURA_MAX_M = 5.0, 50.0, 5.0, 1.5
#: a partir de estos m² construidos el aparcamiento lleva BIE (CTE DB-SI, SI 4, tabla 1.1)
M2_APARCAMIENTO = 500.0

MCA_POR_BAR = 10.197                         # UNE 23500:2021, 6.4.2
EXTRA_SIN_LLENADO = 1.30                     # 4.2.3.3
Q_LIMITE_64 = 250.0                          # l/min: hasta aquí y solo con BIE de 25, apartado 6.4; lo demás, 6.5
DN_ASPIRACION_CARGA, DN_ASPIRACION_NEGATIVA = 65, 80           # 6.4.8.1 y 6.4.8.2
DN_IMPULSION = 50                            # 6.4.9.1
V_ASPIRACION, NPSH_MIN = 1.8, 5.0            # 6.5.3.2.1
HORAS_LLENADO = 36.0                         # 4.2.3

#: criterios propios, configurables por proyecto. HIPÓTESIS: ninguno es exigencia de norma
DEFAULTS = {"C": 100.0,                      # Hazen-Williams del acero, conservador
            "v_red": 2.5,                    # m/s recomendados en la red
            "q_margen": 1.4,                 # veces el caudal mínimo que dará una BIE, para elegir el diámetro de partida
            "v_calculo": 2.0,                # m/s para elegirlo
            "dn_ramal": 40, "dn_principal": 65,
            "bajo_techo": 150.0,             # mm del techo al eje del tubo
            "altura_bie": 1500.0}            # mm del suelo a la válvula

CUMPLE, NO_CUMPLE, REVISAR, PENDIENTE, DATO = "CUMPLE", "NO CUMPLE", "REVISAR", "PENDIENTE", "DATO"

#: EN 10255, serie media: DN → (exterior, espesor) en mm
EN10255_M = {25: (33.7, 3.2), 32: (42.4, 3.2), 40: (48.3, 3.2), 50: (60.3, 3.6), 65: (76.1, 3.6), 80: (88.9, 4.0), 100: (114.3, 4.5),
             125: (139.7, 5.0), 150: (165.1, 5.0)}


class Duda(Exception):
    """Algo que tiene que decir o corregir el técnico. El texto se le enseña tal cual."""


# ------------------------------------------------------------------ tablas de la UNE 23500
CATALOGOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs", "pci")
TABLAS = {"leq_120": "longitudes equivalentes de los accesorios con C = 120 (anexo E): DN → codo de 90°, codo de 45°, te por el ramal y compuerta, en m",
          "factor_c": "factor de esas longitudes para otro C (anexo E)",
          "toma_sin_placa_mm": "agua sobre la toma del depósito sin placa antivórtice (tabla 1): DN → mm",
          "toma_con_placa_mm": "agua sobre la toma con placa antivórtice, en mm",
          "toma_fondo_mm": "de la toma al fondo del depósito (tabla 1): DN → mm",
          "npsh_temperatura_m": "reducción del NPSH por la temperatura del agua (tabla 10): °C → m"}
_tablas: Dict[str, dict] = {}


def rutas_tablas() -> List[str]:
    """Dónde se buscan las tablas: con el programa y en la biblioteca del técnico."""
    from redaire.core import userlib
    b = userlib.base_dir()
    return [os.path.join(CATALOGOS, "une_23500.json")] + ([os.path.join(b, "pci", "une_23500.json")] if b else [])


def tablas(ruta: str = "") -> dict:
    """Tablas de la UNE 23500 con los números como claves. Lanza :class:`Duda` si no están o les falta algo."""
    r = ruta or next((x for x in rutas_tablas() if os.path.exists(x)), "")
    if not r:
        raise Duda("Faltan los valores de la UNE 23500:2021 que usa el cálculo: " + "; ".join(TABLAS.values()) + ". Cópialos de tu ejemplar en «"
                   + rutas_tablas()[-1] + "».")
    if r not in _tablas:
        with open(r, encoding="utf-8") as fh:
            d = json.load(fh)
        falta = [t for k, t in TABLAS.items() if not d.get(k)]
        if falta:
            raise Duda(f"En «{r}» falta: " + "; ".join(falta) + ".")
        _tablas[r] = {k: {float(a): b for a, b in d[k].items()} if isinstance(d[k], dict) else float(d[k]) for k in TABLAS}
    return _tablas[r]


# ------------------------------------------------------------------ tubería
def interior_mm(dn: int) -> float:
    """Diámetro interior del tubo EN 10255."""
    if dn not in EN10255_M:
        raise Duda(f"El DN{dn} no está en la tabla del tubo EN 10255. Hay: " + ", ".join(f"DN{d}" for d in EN10255_M) + ".")
    ext, esp = EN10255_M[dn]
    return ext - 2 * esp


def dn_siguiente(dn: int) -> Optional[int]:
    """El diámetro comercial que va después; None si no hay más."""
    return next((d for d in sorted(EN10255_M) if d > dn), None)


def factor_c(C: float) -> float:
    """Factor de las longitudes equivalentes para un C distinto de 120, interpolado."""
    t = sorted(tablas()["factor_c"].items())
    if C <= t[0][0]:
        return t[0][1]
    for (a, fa), (b, fb) in zip(t, t[1:]):
        if C <= b:
            return fa + (fb - fa) * (C - a) / (b - a)
    return t[-1][1]


def _leq(dn: int) -> Tuple[float, ...]:
    t = tablas()["leq_120"]
    return tuple(t[dn] if dn in t else t[min((d for d in t if d >= dn), default=max(t))])         # si no está, el mayor siguiente


def leq_codo(dn: int, giro: float, C: float) -> float:
    """Codo de cualquier ángulo (m): se interpola entre 0°, 45° y 90°."""
    c90, c45 = _leq(dn)[:2]
    g = min(abs(giro), 180.0)
    return (c45 * g / 45 if g <= 45 else c45 + (c90 - c45) * (g - 45) / 45) * factor_c(C)


def leq_te(dn: int, C: float) -> float:
    """Te con salida por el ramal (m)."""
    return _leq(dn)[2] * factor_c(C)


def leq_compuerta(dn: int, C: float) -> float:
    """Válvula de compuerta abierta (m)."""
    return _leq(dn)[3] * factor_c(C)


def perdida_mca(L: float, q_lmin: float, d_mm: float, C: float) -> float:
    """Pérdida de carga de Hazen-Williams (UNE 23500:2021, fórmula 7)."""
    return 6.05e5 * 10.2 * L * q_lmin ** 1.85 / (C ** 1.85 * d_mm ** 4.87)


def velocidad(q_lmin: float, d_mm: float) -> float:
    """m/s."""
    return 21.22 * q_lmin / d_mm ** 2


def dn_para(q_lmin: float, v_max: float, minimo: int) -> int:
    """El menor diámetro, no menor que ``minimo``, con el que no se pasa de ``v_max``."""
    return next((d for d in sorted(EN10255_M) if d >= minimo and velocidad(q_lmin, interior_mm(d)) <= v_max), max(EN10255_M))


def giro(u, v) -> float:
    """Grados que gira el agua entre dos direcciones que SALEN del mismo nudo. 0: sigue recto."""
    nu, nv = math.hypot(*u), math.hypot(*v)
    if not nu or not nv:
        return 0.0
    return 180.0 - math.degrees(math.acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(u, v)) / nu / nv))))


# ------------------------------------------------------------------ datos del cuarto de bombas
#: clave, rótulo, tipo (num, ent, sino), valor de partida (None: hay que decirlo) y ayuda
CAMPOS = (
    ("C", "Coeficiente C del tubo", "num", DEFAULTS["C"], "Hazen-Williams. HIPÓTESIS conservadora: 100"),
    ("simultaneas", "BIE abiertas a la vez", "ent", SIMULTANEAS, "RIPCI: las dos más desfavorables"),
    ("eje_m", "Altura del eje de la bomba (m)", "num", None, "Sobre el suelo del cuarto"),
    ("impulsion_dn", "Colector de impulsión (DN)", "ent", None, "De la ficha del grupo"),
    ("impulsion_leq_m", "Válvulas de la impulsión (m equivalentes)", "num", None, "Retención y corte entre la bomba y la red, en metros de tubo de ese DN"),
    ("npshr_nominal_m", "NPSH de la bomba al caudal nominal (m)", "num", None, "De la ficha"),
    ("npshr_140_m", "NPSH de la bomba al 140 % (m)", "num", None, "De la ficha"),
    ("dep_numero", "Depósitos iguales, unidos entre sí", "ent", 1, ""),
    ("dep_superficie_m2", "Superficie interior de cada uno (m²)", "num", None, "Si es redondo, 0,785 × diámetro²"),
    ("dep_nivel_m", "Nivel normal del agua (m)", "num", None, "Del fondo a donde corta el flotador"),
    ("dep_base_m", "Altura de la base del depósito (m)", "num", 0.0, "Del fondo del depósito al suelo del cuarto"),
    ("toma_dn", "Toma del depósito (DN)", "ent", None, ""),
    ("toma_recta", "Toma horizontal recta", "sino", None, "No: con codo hacia abajo"),
    ("placa", "Placa antivórtice en la toma", "sino", None, ""),
    ("llenado_auto", "Llenado automático", "sino", None, "Flotador o electroválvula. Sin él, un 30 % más de agua"),
    ("llenado_lmin", "Caudal de llenado (l/min)", "num", None, ""),
    ("en_carga", "Aspiración en carga", "sino", None, "No: la bomba está por encima del agua y lleva válvula de pie"),
    ("asp_dn", "Aspiración (DN)", "ent", None, ""),
    ("asp_longitud_m", "Longitud de la aspiración (m)", "num", None, ""),
    ("asp_codos", "Codos de 90° en la aspiración", "ent", None, ""),
    ("asp_valvulas", "Válvulas de compuerta en la aspiración", "ent", None, ""),
    ("altitud_m", "Altitud de la obra (m)", "num", None, "Sobre el nivel del mar"),
    ("temperatura_c", "Temperatura máxima del agua (°C)", "num", None, ""),
)
ROTULO = {c[0]: c[1] for c in CAMPOS}


def datos_vacios() -> dict:
    """Los datos del cuarto de bombas con lo que tiene valor de partida."""
    return {c[0]: c[3] for c in CAMPOS}


def grupos() -> List[dict]:
    """Grupos de presión de los catálogos, de menos a más altura: [{fabricante, modelo, kw, q_nominal, curva [[m³/h, m]…], fuente}]."""
    out = []
    for n in sorted(os.listdir(CATALOGOS)):
        if n.startswith("grupos_") and n.endswith(".json"):
            with open(os.path.join(CATALOGOS, n), encoding="utf-8") as fh:
                d = json.load(fh)
            out += [{"fabricante": d["fabricante"], "fuente": d["fuente"], "q_nominal": d["q_nominal_m3h"], **m} for m in d["modelos"]]
    return sorted(out, key=lambda g: (g["fabricante"], g["curva"][0][1]))


def altura_bomba(curva, q: float) -> Optional[float]:
    """Altura de la curva (m) al caudal ``q`` (m³/h); None si no llega."""
    return next((ha + (hb - ha) * (q - a) / (b - a) for (a, ha), (b, hb) in zip(curva, curva[1:]) if a <= q <= b), None)
