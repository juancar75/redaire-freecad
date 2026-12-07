# SPDX-License-Identifier: GPL-3.0-or-later
"""Zonas comunes: lo que la guía de ventilación del Ayuntamiento de Madrid (uso residencial, enero de 2026) pide
comprobar en almacenes de residuos, trasteros y escaleras protegidas o vestíbulos de independencia.

Sin FreeCAD. Fuentes (solo apartados y valores):

* **CTE DB-HS 3, 3.1.2.1** (residuos, natural): aberturas mixtas en al menos dos partes opuestas del cerramiento,
  ningún punto a más de 15 m de la más próxima; o admisión y extracción al exterior separadas 1,5 m en vertical.
  **3.1.2.2-2**: almacén compartimentado: extracción en el compartimento más contaminado, admisión en el otro y
  aberturas de paso.
* **HS 3, 3.1.3.1** (trasteros, natural): mixtas en la zona común en dos partes opuestas, ningún punto a más de
  15 m; a través de la zona común, dos aberturas de paso en la partición de cada trastero separadas 1,5 m en
  vertical; independientes, admisión y extracción al exterior separadas 1,5 m. **3.1.3.2-5 y 6** (híbrida o
  mecánica): en la zona común ningún punto a más de 15 m de la abertura (de admisión o de extracción) más próxima;
  aberturas de paso de cada trastero separadas 1,5 m en vertical.
* **DB-SI, anejo SI A** (definición de escalera protegida, protección frente al humo), según la guía: ventilación
  natural con ventanas o huecos al exterior de ≥ 1 m² útiles en cada planta; o dos conductos independientes de
  entrada y de salida de aire con 50 cm² de sección útil por m³ de recinto en cada planta (volumen de escalera y
  vestíbulo de una planta, la de más volumen), rectangulares con lados en relación ≤ 4, rejillas con la sección
  útil del conducto, las de entrada con su parte superior a < 1 m del suelo y las de salida enfrentadas con su parte
  inferior a > 1,80 m; o presión diferencial según la UNE-EN 12101-6 (fuera de RedAire).

Criterio RedAire (se dice en el informe): las distancias de 15 m se miden en línea recta en planta
(``core/cobertura``); la separación vertical de 1,5 m es entre bordes (superior de la de abajo, inferior de la de
arriba).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence

from . import cobertura

SRC_RES_NAT = "CTE DB-HS 3, 3.1.2.1 (almacén de residuos, ventilación natural)"
SRC_RES_COMP = "CTE DB-HS 3, 3.1.2.2-2 (almacén compartimentado)"
SRC_TRA_NAT = "CTE DB-HS 3, 3.1.3.1 (trasteros, ventilación natural)"
SRC_TRA_MEC = "CTE DB-HS 3, 3.1.3.2-5 y 6 (trasteros, ventilación híbrida o mecánica)"
SRC_ESC = ("CTE DB-SI, anejo SI A (escalera protegida: protección frente al humo), según la guía de ventilación del "
           "Ayto. de Madrid (enero de 2026)")
DIST_MAX_M = 15.0
SEP_MM = 1500.0
ESC_VENTANA_M2 = 1.0           # m² útiles por planta
ESC_CM2_M3 = 50.0              # cm² por m³ de recinto
ESC_RELACION = 4.0             # lado mayor / lado menor
ESC_ENTRADA_MAX = 1000.0       # mm: parte superior de la rejilla de entrada
ESC_SALIDA_MIN = 1800.0        # mm: parte inferior de la rejilla de salida
SMOKE_KINDS = ("escalera_protegida", "vestibulo")
SMOKE_MODES = ("ventanas", "conductos", "presión diferencial")
VENT_TRASTEROS = ("a través de la zona común", "independiente de la zona común")


@dataclass
class Vent:
    """Rejilla o hueco de un local: posición (mm), centro en z sobre el suelo del local, alto (mm), posición
    (inferior, superior o mixta) y área útil (cm², None sin dato)."""
    name: str
    x: float
    y: float
    z: float
    alto: float
    pos: str
    ak_cm2: Optional[float] = None


def _gap(low: Sequence[Vent], high: Sequence[Vent]) -> float:
    """Separación vertical (mm) entre el borde superior más alto de las de abajo y el inferior más bajo de las de
    arriba."""
    return min(v.z - v.alto / 2 for v in high) - max(v.z + v.alto / 2 for v in low)


def _far(poly_mm, pts_mm):
    d, p = cobertura.farthest([(x / 1000.0, y / 1000.0) for x, y in poly_mm],
                              [(x / 1000.0, y / 1000.0) for x, y in pts_mm])
    return d, p


def residuos_trasteros(kind: str, natural: bool, poly_mm, vents: Sequence[Vent], ext_xy=(), sup_xy=(),
                       vent_trasteros: str = VENT_TRASTEROS[0], sep_paso_mm: float = 0.0) -> List[tuple]:
    """Partidas (qué, estado, detalle, fuente) de 3.1.2 y 3.1.3 con lo dibujado. ``vents``: rejillas en los muros
    del local (z sobre su suelo); ``ext_xy`` / ``sup_xy``: rejillas de extracción y de aporte en conducto (mm)."""
    out: List[tuple] = []
    A = out.append
    mix = [v for v in vents if v.pos == "mixta"]
    low = [v for v in vents if v.pos == "inferior"]
    high = [v for v in vents if v.pos == "superior"]
    if kind == "basuras":
        if natural:
            if mix:
                _mixed(mix, poly_mm, SRC_RES_NAT, A, "del almacén")
            if low and high:
                g = _gap(low, high)
                A(("Separación vertical admisión–extracción", "CUMPLE" if g >= SEP_MM - 1e-6 else "NO CUMPLE",
                   f"{g / 1000:.2f} m entre bordes (≥ 1,5 m)", SRC_RES_NAT + "-2"))
            if not mix and not (low and high):
                A(("Ventilación natural del almacén", "PENDIENTE", "mixtas en dos partes opuestas, o admisión "
                   "abajo y extracción arriba separadas 1,5 m: pon las rejillas («Rejillas en el muro»)",
                   SRC_RES_NAT))
        A(("Almacén compartimentado", "NOTA", "si lo está, extracción en el compartimento más contaminado, "
           "admisión en el otro y aberturas de paso entre ellos", SRC_RES_COMP))
        return out
    if kind != "trasteros":
        return out
    through = vent_trasteros != VENT_TRASTEROS[1]
    if natural:
        if mix:
            _mixed(mix, poly_mm, SRC_TRA_NAT, A, "de la zona común")
        elif through:
            A(("Aberturas mixtas en la zona común", "PENDIENTE", "en dos partes opuestas, ningún punto a más de 15 m: "
               "pon las rejillas y cambia su Posición a «mixta»", SRC_TRA_NAT + "-1"))
        if not through:
            if low and high:
                g = _gap(low, high)
                A(("Separación vertical admisión–extracción de los trasteros", "CUMPLE" if g >= SEP_MM - 1e-6
                   else "NO CUMPLE", f"{g / 1000:.2f} m entre bordes (≥ 1,5 m)", SRC_TRA_NAT + "-3"))
            else:
                A(("Admisión y extracción de cada trastero", "PENDIENTE", "al exterior, separadas 1,5 m en vertical",
                   SRC_TRA_NAT + "-3"))
    else:
        pts = list(ext_xy) + list(sup_xy) + [(v.x, v.y) for v in vents]
        if pts and poly_mm and len(poly_mm) >= 3:
            d, p = _far(poly_mm, pts)
            A(("Distancia a la abertura más próxima (zona común)", "CUMPLE" if d <= DIST_MAX_M + 1e-9 else "NO CUMPLE",
               f"máx. {d:.1f} m (≤ 15 m); {cobertura.NOTA_RECTA}", SRC_TRA_MEC))
        else:
            A(("Distancia a la abertura más próxima (zona común)", "PENDIENTE",
               "pon las rejillas de admisión y extracción (ningún punto a más de 15 m)", SRC_TRA_MEC))
    if through or not natural:
        src = SRC_TRA_NAT + "-2" if natural else SRC_TRA_MEC
        A(("Aberturas de paso de cada trastero", "PENDIENTE" if not sep_paso_mm else
           ("CUMPLE" if sep_paso_mm >= SEP_MM - 1e-6 else "NO CUMPLE"),
           (f"separadas {sep_paso_mm / 1000:.2f} m en vertical (≥ 1,5 m)" if sep_paso_mm else
            "dos por trastero, separadas 1,5 m en vertical: pon la separación en «Datos de los locales»"), src))
    return out


def _mixed(mix, poly_mm, src, A, where: str) -> None:
    """Mixtas: al menos dos (partes opuestas) y ningún punto a más de 15 m."""
    A((f"Aberturas mixtas {where}", "CUMPLE" if len(mix) >= 2 else "NO CUMPLE",
       f"{len(mix)} (al menos 2, en partes opuestas del cerramiento: míralo en el plano)", src + "-1"))
    if poly_mm and len(poly_mm) >= 3:
        d, _p = _far(poly_mm, [(v.x, v.y) for v in mix])
        A(("Distancia a la abertura mixta más próxima", "CUMPLE" if d <= DIST_MAX_M + 1e-9 else "NO CUMPLE",
           f"máx. {d:.1f} m (≤ 15 m); {cobertura.NOTA_RECTA}", src + "-1"))


def smoke_section_cm2(vol_m3: float) -> float:
    """Sección útil de cada conducto (y de cada rejilla) de una escalera protegida: 50 cm² por m³."""
    return ESC_CM2_M3 * vol_m3


def smoke_need_text(mode: str, vol_m3: float) -> str:
    """Lo que pide la protección frente al humo, en una línea (cuadro de datos y aviso en vivo)."""
    if mode == "ventanas":
        return "ventanas o huecos al exterior de ≥ 1 m² útiles en cada planta"
    if mode == "conductos":
        if vol_m3 <= 0:
            return "conductos de entrada y salida de 50 cm²/m³: falta el volumen (área y altura)"
        s = smoke_section_cm2(vol_m3)
        return (f"2 conductos (entrada y salida) de ≥ {s:.0f} cm² ({vol_m3:.1f} m³ × 50), lados ≤ 4:1; rejillas de "
                f"{s:.0f} cm², entrada con su parte alta a < 1 m y salida enfrentada con su parte baja a > 1,80 m")
    return "presión diferencial (UNE-EN 12101-6): sistema aparte, fuera de RedAire"


def smoke(mode: str, vol_m3: float, window_m2: float = 0.0, duct_cm2: float = 0.0, ratio: float = 0.0,
          vents: Sequence[Vent] = ()) -> List[tuple]:
    """Partidas de la protección frente al humo de una escalera protegida o vestíbulo de independencia."""
    out: List[tuple] = []
    A = out.append
    if mode not in SMOKE_MODES:
        A(("Protección frente al humo", "PENDIENTE", "elige ventanas, conductos o presión diferencial", SRC_ESC))
        return out
    if mode == "ventanas":
        A(("Ventanas o huecos al exterior", "PENDIENTE" if window_m2 <= 0 else
           ("CUMPLE" if window_m2 >= ESC_VENTANA_M2 - 1e-9 else "NO CUMPLE"),
           f"{window_m2:g} m² útiles en la planta (≥ 1 m²)" if window_m2 > 0 else
           "pon la superficie útil de ventilación de la planta en «Datos de los locales»", SRC_ESC))
        return out
    if mode == "presión diferencial":
        A(("Presión diferencial", "PENDIENTE", "UNE-EN 12101-6:2005: proyecto del sistema aparte (RedAire no lo "
           "calcula)", SRC_ESC))
        return out
    if vol_m3 <= 0:
        A(("Sección de los conductos", "PENDIENTE", "falta el volumen de la escalera (área y altura, o volumen)",
           SRC_ESC))
        return out
    s = smoke_section_cm2(vol_m3)
    A(("Sección útil de cada conducto (entrada y salida)", "PENDIENTE" if duct_cm2 <= 0 else
       ("CUMPLE" if duct_cm2 >= s - 1e-6 else "NO CUMPLE"),
       f"{duct_cm2:.0f} cm² frente a {s:.0f} cm² (50 cm²/m³ × {vol_m3:.1f} m³)" if duct_cm2 > 0 else
       f"≥ {s:.0f} cm² (50 cm²/m³ × {vol_m3:.1f} m³): ponla en «Datos de los locales»", SRC_ESC))
    if ratio > 0:
        A(("Relación de lados del conducto", "CUMPLE" if ratio <= ESC_RELACION + 1e-9 else "NO CUMPLE",
           f"{ratio:g} (≤ 4)", SRC_ESC))
    low = [v for v in vents if v.pos == "inferior"]
    high = [v for v in vents if v.pos == "superior"]
    for what, grp, ok_pos, req in (("entrada", low, lambda v: v.z + v.alto / 2 < ESC_ENTRADA_MAX, "parte superior "
                                    "a < 1 m del suelo"),
                                   ("salida", high, lambda v: v.z - v.alto / 2 > ESC_SALIDA_MIN, "parte inferior a "
                                    "> 1,80 m del suelo")):
        if not grp:
            A((f"Rejilla de {what}", "PENDIENTE", f"pon la rejilla de {what} ({req}) con «Rejillas en el muro»",
               SRC_ESC))
            continue
        bad = [v.name for v in grp if not ok_pos(v)]
        A((f"Altura de la rejilla de {what}", "NO CUMPLE" if bad else "CUMPLE",
           (req + ": no cumple " + ", ".join(bad)) if bad else req, SRC_ESC))
        miss = [v.name for v in grp if v.ak_cm2 is None]
        have = sum(v.ak_cm2 or 0 for v in grp)
        A((f"Sección útil de la rejilla de {what}", "PENDIENTE" if miss else
           ("CUMPLE" if have >= s - 1e-6 else "NO CUMPLE"), f"{have:.0f} cm² frente a {s:.0f} cm² (la del conducto)",
           SRC_ESC))
    if low and high:
        A(("Rejillas de salida enfrentadas a las de entrada", "NOTA", "compruébalo en el plano", SRC_ESC))
    return out
