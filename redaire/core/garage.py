# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente «Ventilación de garajes»: exigencias del CTE para aparcamientos con ventilación mecánica y su
comprobación sobre las redes dibujadas.

Fuentes (textos oficiales de codigotecnico.org; página = la impresa al pie del PDF, VERIFICAR la edición):
  - DB-HS, HS 3, tabla 2.2 «Caudales de ventilación mínimos en locales no habitables» (pág. 64-65 del PDF):
    aparcamientos y garajes 120 l/s por plaza; trasteros y sus zonas comunes 0,7 l/s por m² útil.
  - DB-HS, HS 3, apdo. 3.1.4.2 «Medios de ventilación mecánica» (pág. 67-68 del PDF):
      1 uso exclusivo del aparcamiento (salvo trasteros en él);
      2 por depresión: extracción mecánica, o admisión y extracción mecánica;
      3 a) una abertura de admisión y otra de extracción por cada 100 m² útiles;
        b) separación entre aberturas de extracción más próximas menor que 10 m;
      4 al menos 2/3 de las aberturas de extracción a 0,5 m o menos del techo;
      5 aparcamientos compartimentados con ventilación conjunta: admisión en cada compartimento;
      6 con 15 o más plazas, en cada planta al menos dos redes de conductos de extracción con su aspirador;
      7 más de 5 plazas o de 100 m² útiles: detección de CO en cada planta, que active los aspiradores a
        50 ppm si hay trabajadores y a 100 ppm si no.
  - DB-SI, SI 3, apdo. 8 «Control del humo de incendio» (págs. 30-31): en aparcamientos no abiertos sirve la
    ventilación del HS 3 si a) extrae 150 l/plaza·s con aportación máxima de 120 l/plaza·s y se activa
    automáticamente por detección; en plantas de más de 4 m de altura, compuertas automáticas E300 60 en las
    aberturas de extracción más cercanas al suelo; b) ventiladores F300 60; c) conductos E300 60 en un único
    sector y EI 60 los que atraviesen elementos separadores de sectores.

Otros criterios de caudal que se comparan en los planos (como en planos reales de
garajes): se calculan y se muestran; el que manda es el «criterio elegido» de la planta.
  - «OCAS» 7 renovaciones/hora del volumen (superficie útil × altura), como en planos de garajes de Madrid.
    OJO: la OCAS vigente (Ordenanza de Calidad del Aire y Sostenibilidad, BOCM 16-04-2021) NO lo exige a
    garajes: su art. 21.2.a pide 7 ren/h a los talleres de reparación de vehículos; para garajes, el art. 18.3
    remite al CTE. Se mantiene solo como criterio comparativo (nunca por defecto).
  - OCAS 2021 para garajes: art. 18.2 CO < 50 ppm en todo punto; art. 19.4 detectores de CO «al menos uno por
    cada 200 m² de superficie del local o fracción», a 1,5-2 m de altura; art. 20 salidas de aire a zona
    pública transitable a ≥ 2,5 m de altura y 15 m de huecos, o por rejilla a la calzada con v ≤ 4 m/s.
  - REBT: 15 m³/h por m² de superficie. Viene del Acta del GTREBT de la Comunidad de Madrid de 12-02-2004,
    punto 5 c) (continúa el punto 11 del acta de 28-11-2003): con ventilación forzada «suficientemente asegurada»
    (≥ 15 m³/h·m², repartida en al menos dos tomas o ventiladores por planta que actúan sobre los mismos
    conductos) el volumen peligroso (Clase I, Zona 2, ITC-BT-29) se reduce a 0,60 m sobre el suelo. Natural:
    solo garajes a nivel de calle o semisótano con ≥ 2 aberturas opuestas de ≥ 0,5 % de la superficie.
Admisión natural: área efectiva mínima de las aberturas de admisión = la mayor de 4·qv y 4·qva cm², con
caudales en l/s (CTE DB-HS, HS 3, tabla 4.1 «Área efectiva de las aberturas de ventilación de un local»;
edición y página VERIFICAR). Sin admisión mecánica entra por ellas todo lo extraído (qva por equilibrado),
así que q = el mayor de qv (120 l/s·plaza) y la extracción exigida (150 l/s·plaza con control de humo). 4 cm² por l/s es lo mismo que 2,5 m/s de paso (0,001 m³/s / 0,0004 m²), el criterio de los
planos de garajes.

Lo que el modelo no sabe (plazas, superficie útil, altura libre, trabajadores, si hay control de humo) lo
pone el usuario en cada planta; si falta, la comprobación queda PENDIENTE, nunca se supone.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

SRC_T22 = "CTE DB-HS, HS 3, tabla 2.2 (pág. 64-65 del PDF)"
SRC_3142 = "CTE DB-HS, HS 3, apdo. 3.1.4.2 (pág. 67-68 del PDF)"
SRC_SI3 = "CTE DB-SI, SI 3, apdo. 8 (págs. 30-31)"
Q_PLAZA = 120.0            # l/s por plaza (HS 3 tabla 2.2)
Q_TRASTERO = 0.7           # l/s por m² útil de trasteros (HS 3 tabla 2.2)
Q_HUMO_EXT = 150.0         # l/s por plaza, extracción con control de humo (SI 3-8 a)
Q_HUMO_ADM_MAX = 120.0     # l/s por plaza, aportación máxima (SI 3-8 a)
AREA_POR_ABERTURA = 100.0  # m² útiles por abertura de admisión y de extracción (HS 3 3.1.4.2-3a)
SEP_MAX = 10000.0          # mm, separación entre aberturas de extracción más próximas, menor que (3.1.4.2-3b)
TECHO_MAX = 500.0          # mm, 2/3 de las aberturas de extracción a ≤ 0,5 m del techo (3.1.4.2-4)
PLAZAS_DOS_REDES = 15      # 3.1.4.2-6
CO_PLAZAS, CO_AREA = 5, 100.0   # 3.1.4.2-7: más de 5 plazas o de 100 m²
ALTURA_COMPUERTAS = 4000.0      # mm, SI 3-8 a: plantas de más de 4 m
SRC_OCAS = ("7 ren/h de planos de garajes de Madrid; la OCAS 2021 no lo exige a garajes (art. 21.2.a: "
            "talleres; art. 18.3: garajes según CTE) ni las NN.UU. del PGOUM tras la MPG 00/343 (BOCM "
            "27-11-2023, art. 7.5.15: ventilación según CTE). Solo comparativo")
SRC_OCAS_CO = "Ordenanza de Calidad del Aire y Sostenibilidad de Madrid (BOCM 16-04-2021), art. 19.4 y 18.2"
CO_AREA_DETECTOR = 200.0   # m² por detector de CO o fracción (OCAS art. 19.4; UNE 100166 según CYPE, VERIFICAR)
CO_H_MIN, CO_H_MAX = 1500.0, 2000.0    # mm sobre el suelo (OCAS art. 19.4)
SRC_REBT = ("Acta GTREBT Comunidad de Madrid 12-02-2004, punto 5 c) (REBT ITC-BT-29): ventilación forzada "
            "«suficientemente asegurada» ≥ 15 m³/h·m², en ≥ 2 tomas por planta; volumen peligroso hasta 0,60 m")
SRC_T41 = ("CTE DB-HS, HS 3, apdo. 4.1 y tabla 4.1 (págs. 70-71): área efectiva de las aberturas de cada "
           "local, la mayor de 4·qv y 4·qve (extracción) o 4·qva (admisión)")
SRC_ADM_NAT = ("CTE DB-HS, HS 3, apdo. 4.1 y tabla 4.1 (págs. 70-71): aberturas de admisión, área efectiva "
               "4·qv o 4·qva cm² (q en l/s; = 2,5 m/s)")
REN_OCAS = 7.0             # renovaciones por hora
Q_REBT = 15.0              # m³/h por m²
CM2_POR_LS = 4.0           # cm² de área efectiva por l/s (HS 3 tabla 4.1: 4·qv)
V_ADM_NAT = 1e-3 / (CM2_POR_LS * 1e-4)  # = 2,5 m/s: 0,001 m³/s por cada 0,0004 m² (4 cm²)
#: caudal q de la admisión natural (4·q cm²): «aportación» = qv del HS 3 (120 l/s·plaza, que es también la
#: aportación máxima del SI 3-8 a; criterio de los planos de referencia); «extracción» = todo lo extraído
#: (150 l/s·plaza con control de humo), por equilibrado (qva de la tabla 4.1)
ADM_NATURAL = ("aportación", "extracción")
CRITERIOS = ("auto", "máximo", "CTE DB-HS", "CTE DB-SI", "OCAS", "REBT", "UNE 100166")


def ls_to_m3h(q: float) -> float:
    return q * 3.6


@dataclass
class FloorData:
    """Datos de una planta de garaje (los pone el usuario)."""
    name: str
    plazas: Optional[int] = None
    area_m2: Optional[float] = None            # superficie útil
    trasteros_m2: float = 0.0
    altura_libre: Optional[float] = None       # mm, suelo a techo
    trabajadores: bool = False
    control_humo: bool = True                  # la ventilación sirve también de control de humo (SI 3-8)
    compartimentos: int = 1
    criterio: str = "auto"                     # CRITERIOS: auto = CTE DB-SI con control de humo, si no CTE DB-HS
    huecos_adm_m2: Optional[float] = None      # superficie útil de huecos de admisión natural (m²)
    detectores_co: Optional[List[float]] = None   # alturas (mm sobre el suelo) de los detectores de CO dibujados
    madrid: bool = False                       # aplicar la OCAS de Madrid (CO a 50 ppm siempre)
    acustico: bool = False                     # UNE 100166 6.2/6.5: aislamiento acústico garantizado
    rociadores: bool = False                   # UNE 100166 6.8: con rociadores, extractores F300
    adm_natural: str = "aportación"            # ADM_NATURAL: caudal con el que se dimensiona la admisión natural
    # detección de gases (core/gas_detection.py)
    municipio: str = ""                        # gas_detection.MUNICIPIOS; "" = el de *madrid*
    no2: Optional[bool] = None                 # detectores de NO₂: None = según el municipio
    detectores_gas: Optional[List[Tuple[float, float, str]]] = None   # (x m, y m, gases) de los detectores
    zonas: Optional[List[List[Tuple[float, float]]]] = None           # contornos de la planta (m)
    paneles_alarma: int = 0                    # paneles óptico-acústicos dibujados en la planta
    centrales: int = 0                         # centrales de detección del garaje (todas las plantas)
    # guía de ventilación del Ayto. de Madrid (2026): ventilación natural (HS 3 3.1.4.1) y robotizados
    ventilacion: str = "mecánica"              # garage_natural.VENTILACION
    abierto: Optional[bool] = None             # natural: aparcamiento abierto (DB-SI anejo A), lo dice el técnico
    robotizado: bool = False                   # aparcamiento robotizado (SI 5-2.2, ordenanza de 2011)
    cuadros_bomberos: int = 0                  # cuadros de bomberos dibujados (robotizados: cuadro de mandos)


@dataclass
class Criterion:
    key: str                                   # CTE DB-HS | CTE DB-SI | OCAS | REBT
    q_ls: Optional[float]                      # None = faltan datos
    formula: str
    source: str
    chosen: bool = False


def criteria(fd: FloorData) -> List[Criterion]:
    """Caudal de extracción de la planta por cada criterio, con el elegido marcado."""
    tr = fd.trasteros_m2 or 0.0
    plus = f" + 0,7 × {tr:g} m² de trasteros" if tr else ""
    out = []
    pl = fd.plazas
    out.append(Criterion("CTE DB-HS", None if pl is None else Q_PLAZA * pl + Q_TRASTERO * tr,
                         f"120 l/s·plaza × {pl if pl is not None else '?'}{plus}", SRC_T22))
    out.append(Criterion("CTE DB-SI", None if pl is None else Q_HUMO_EXT * pl + Q_TRASTERO * tr,
                         f"150 l/s·plaza × {pl if pl is not None else '?'}{plus} (control de humo)", SRC_SI3))
    vol = fd.area_m2 * fd.altura_libre / 1000.0 if fd.area_m2 and fd.altura_libre else None
    out.append(Criterion("OCAS", None if vol is None else REN_OCAS * vol / 3.6,
                         f"7 ren/h × {fd.area_m2 or '?'} m² × {(fd.altura_libre or 0) / 1000:.2f} m", SRC_OCAS))
    out.append(Criterion("REBT", None if fd.area_m2 is None else Q_REBT * fd.area_m2 / 3.6,
                         f"15 m³/h·m² × {fd.area_m2 or '?'} m²", SRC_REBT))
    # UNE 100166:2025 (voluntaria): el mayor de 175 l/s·plaza (4.2.2) y 10 ren/h (4.1.2); fuera de «máximo»
    cand = [q for q in ((UNE_Q_SALUBRIDAD * pl) if pl is not None else None,
                        (UNE_RPH_INCENDIO * vol / 3.6) if vol else None) if q is not None]
    out.append(Criterion("UNE 100166", max(cand) if cand else None,
                         f"máx. de 175 l/s·plaza × {pl if pl is not None else '?'} y 10 ren/h del volumen",
                         SRC_UNE + " 4.1.2, 4.2.2 y 4.3.2"))
    crit = fd.criterio if fd.criterio in CRITERIOS else "auto"
    if crit == "auto":
        crit = "CTE DB-SI" if fd.control_humo else "CTE DB-HS"
    if crit == "máximo":
        ok = [c for c in out if c.q_ls is not None and c.key != "UNE 100166"
              and (fd.control_humo or c.key != "CTE DB-SI")]
        pick = max(ok, key=lambda c: c.q_ls) if ok else None
    else:
        pick = next(c for c in out if c.key == crit)
    if pick is not None:
        pick.chosen = True
    return out


def admission_flow(fd: FloorData) -> Optional[float]:
    """Caudal de admisión (l/s): 120 l/s·plaza (HS 3), como en los planos."""
    return None if fd.plazas is None else Q_PLAZA * fd.plazas + Q_TRASTERO * (fd.trasteros_m2 or 0.0)


def natural_admission_flow(fd: FloorData) -> Optional[float]:
    """Caudal q (l/s) con el que se dimensionan las aberturas de admisión natural (4·q cm², HS 3 tabla 4.1).

    ``fd.adm_natural``:
      - «aportación» (por defecto): qv del HS 3 tabla 2.2 (120 l/s·plaza + 0,7 l/s·m² de trasteros), que
        coincide con la aportación máxima del SI 3-8 a). Es el criterio de los planos de referencia.
      - «extracción»: el mayor de qv y la extracción exigida (150 l/s·plaza con control de humo): todo lo
        extraído entra por las aberturas (qva por equilibrado, tabla 4.1).
    Ejemplo: 10 plazas con control de humo → aportación 1.200 l/s → 4 × 1.200 = 4.800 cm² = 0,48 m²;
    extracción 1.500 l/s → 6.000 cm² = 0,60 m²."""
    qv = admission_flow(fd)
    if fd.adm_natural != "extracción":
        return qv
    q_ext, _, _ = required_flow(fd)
    vals = [q for q in (qv, q_ext) if q is not None]
    return max(vals) if vals else None


def table41_factor(fd: FloorData, q_ext_ls: float) -> float:
    """Factor que pasa los caudales reales de las rejillas de extracción a los de la tabla 4.1 del HS 3.

    La tabla 4.1 es del HS 3: qv sale de la tabla 2.2 (120 l/s·plaza) y qve, por equilibrado, es la parte
    de qv de cada abertura. Si las rejillas están repartidas con 150 l/s·plaza (control de humo, SI 3-8,
    que no fija áreas), en funcionamiento HS 3 cada una lleva su caudal × qv / extracción total.
    Con ``adm_natural`` = «extracción» se usan los caudales reales (factor 1)."""
    qv = admission_flow(fd)
    if fd.adm_natural == "extracción" or qv is None or q_ext_ls <= 0:
        return 1.0
    return min(1.0, qv / q_ext_ls)


def min_natural_area(fd: FloorData) -> Optional[float]:
    """Área efectiva mínima de las aberturas de admisión natural (m²): 4·q cm² con q en l/s (HS 3 tabla 4.1),
    q = ``natural_admission_flow`` (= 2,5 m/s de paso)."""
    q = natural_admission_flow(fd)
    return None if q is None else CM2_POR_LS * q / 1e4


@dataclass
class Opening:
    """Abertura (terminal) de la red: posición, circuito y caudal (m³/h)."""
    name: str
    x: float
    y: float
    z: float
    system: str                                # extraccion | admision | impulsion...
    q: float = 0.0
    network: str = ""
    ak_cm2: Optional[float] = None             # área efectiva de la rejilla (catálogo); None = sin dato


@dataclass
class NaturalOpening:
    """Rejilla o hueco de admisión natural (sin conducto ni ventilador): posición y superficie útil.

    ``area_m2`` None = sin dato (falta el % de área libre de la ficha): la comprobación queda PENDIENTE."""
    name: str
    x: float
    y: float
    area_m2: Optional[float]
    z: float = 0.0                             # cota del centro (mm)
    alto: float = 0.0                          # alto de la rejilla (mm)
    funcion: str = "admisión"                  # garage_natural.FUNCIONES (ventilación natural de la planta)
    fachada: str = ""                          # garage_natural.FACHADAS


def natural_area(ancho_mm: float, alto_mm: float, libre_pct: float) -> Optional[float]:
    """Superficie útil (m²) de una rejilla de admisión natural: ancho × alto × % de área libre de la ficha
    del fabricante (100 % en un hueco sin rejilla). None si falta algún dato (nunca se supone)."""
    if not ancho_mm or not alto_mm or not libre_pct or ancho_mm <= 0 or alto_mm <= 0 or libre_pct <= 0:
        return None
    return ancho_mm * alto_mm / 1e6 * min(libre_pct, 100.0) / 100.0


@dataclass
class Fan:
    name: str
    network: str
    system: str
    q: float                                   # m³/h de la red
    model: str = ""
    fire: str = ""                             # clasificación de humos de la ficha («F400 120», «300ºC/2h»...)
    inmerso: Optional[bool] = None             # dentro de la zona de riesgo (le alcanzan los humos); None = sin dato
    outlet: object = None                      # core.garage_outlet.Outlet: salida del aire (OCAS art. 20)
    twin: bool = False                         # 2.º, 3.º… ventilador igual en paralelo: comparte la salida del 1.º


@dataclass
class Check:
    item: str
    required: str
    actual: str
    ok: Optional[bool]                         # None = PENDIENTE
    source: str
    note: str = ""

    @property
    def state(self) -> str:
        return {True: "CUMPLE", False: "NO CUMPLE", None: "PENDIENTE"}[self.ok]


@dataclass
class FloorReport:
    floor: FloorData
    q_ext_req_ls: Optional[float]
    q_adm_max_ls: Optional[float]
    checks: List[Check] = field(default_factory=list)
    une: List[Check] = field(default_factory=list)      # UNE 100166:2025 (voluntaria, aparte del CTE)

    @property
    def ok(self) -> Optional[bool]:
        if any(c.ok is False for c in self.checks):
            return False
        return None if any(c.ok is None for c in self.checks) else True


def required_flow(fd: FloorData) -> Tuple[Optional[float], Optional[float], str]:
    """(extracción mínima l/s, aportación máxima l/s o None, explicación) según el criterio elegido.

    Con control de humo la extracción nunca baja de la del SI 3 (150 l/s·plaza), elija lo que elija."""
    if fd.plazas is None:
        return None, None, "faltan las plazas"
    if fd.criterio not in ("", "auto"):
        cs = criteria(fd)
        pick = next((c for c in cs if c.chosen), None)
        if pick is None or pick.q_ls is None:
            return None, None, f"{fd.criterio}: faltan datos (superficie útil, altura libre)"
        q, why = pick.q_ls, f"{pick.key}: {pick.formula}"
        if fd.control_humo:
            si = next(c for c in cs if c.key == "CTE DB-SI")
            if si.q_ls > q:
                q, why = si.q_ls, f"CTE DB-SI (control de humo) por encima de {pick.key}: {si.formula}"
            return q, Q_HUMO_ADM_MAX * fd.plazas, why
        return q, None, why
    q_hs3 = Q_PLAZA * fd.plazas + Q_TRASTERO * (fd.trasteros_m2 or 0.0)
    if fd.control_humo:
        q = max(q_hs3, Q_HUMO_EXT * fd.plazas + Q_TRASTERO * (fd.trasteros_m2 or 0.0))
        return q, Q_HUMO_ADM_MAX * fd.plazas, (f"control de humo: 150 l/s·plaza × {fd.plazas}"
                                               + (f" + 0,7 × {fd.trasteros_m2:g} m² de trasteros" if fd.trasteros_m2 else ""))
    return q_hs3, None, f"120 l/s·plaza × {fd.plazas}" + (
        f" + 0,7 × {fd.trasteros_m2:g} m² de trasteros" if fd.trasteros_m2 else "")


def fire_rating_ok(text: str) -> Optional[bool]:
    """¿Cumple F300 60? por la clasificación de la ficha («F400 120», «F300 60», «400ºC/2h», «300°C/2h»...).
    None si no hay dato."""
    import re
    t = (text or "").upper().replace("º", "°")
    m = re.search(r"F\s?(\d{3})\s?[-/ ]?\s?(\d{2,3})", t)
    if m:
        temp, minutes = int(m.group(1)), int(m.group(2))
        return temp >= 300 and minutes >= 60
    m = re.search(r"(\d{3})\s?°?C\s?/\s?(\d(?:[.,]\d)?)\s?H", t)
    if m:
        temp, hours = int(m.group(1)), float(m.group(2).replace(",", "."))
        return temp >= 300 and hours * 60 >= 60
    return None


def check_floor(fd: FloorData, openings: Sequence[Opening], fans: Sequence[Fan],
                n_ext_networks: int, ceiling_z: Optional[float] = None,
                naturals: Sequence[NaturalOpening] = ()) -> FloorReport:
    """Comprueba una planta de garaje con sus aberturas (terminales), ventiladores y rejillas de
    admisión natural dibujadas (``naturals``)."""
    q_req, q_adm_max, why = required_flow(fd)
    rep = FloorReport(fd, q_req, q_adm_max)
    C = rep.checks.append
    if fd.ventilacion == "natural":            # HS 3 3.1.4.1: sin extractores ni rejillas en conducto
        from . import garage_natural as gn
        rep.q_ext_req_ls = rep.q_adm_max_ls = None
        rep.checks += gn.check(fd, [gn.NatOpening(n.name, n.x, n.y, n.z, n.alto, n.area_m2, n.funcion, n.fachada)
                                    for n in naturals], fd.zonas, fd.abierto)
        if fd.robotizado:
            C(Check("Ventilación de un aparcamiento robotizado", "mecánica (extracción de humo de 3 ren/h)",
                    "natural", False, gn.SRC_ROBOT_SI))
        return rep
    ext = [o for o in openings if o.system == "extraccion"]
    adm = [o for o in openings if o.system == "admision"]
    q_ext = sum(o.q for o in ext) / 3.6
    q_adm = sum(o.q for o in adm) / 3.6

    if q_req is None:
        C(Check("Caudal de extracción", "120 l/s·plaza (150 con control de humo)", f"{q_ext:.0f} l/s", None,
                SRC_T22, "pon las plazas de la planta"))
    else:
        C(Check("Caudal de extracción", f"≥ {q_req:.0f} l/s ({ls_to_m3h(q_req):.0f} m³/h): {why}",
                f"{q_ext:.0f} l/s ({q_ext * 3.6:.0f} m³/h)", q_ext >= q_req - 1e-6,
                SRC_SI3 if fd.control_humo else SRC_T22))
    if q_adm_max is not None and adm:
        C(Check("Aportación (admisión mecánica)", f"≤ {q_adm_max:.0f} l/s (120 l/s·plaza)", f"{q_adm:.0f} l/s",
                q_adm <= q_adm_max + 1e-6, SRC_SI3))
    if adm and q_adm > q_ext + 1e-6:
        C(Check("Depresión", "admisión < extracción", f"{q_adm:.0f} < {q_ext:.0f} l/s", False, SRC_3142 + " punto 2"))

    if fd.area_m2 is None:
        C(Check("Aberturas por superficie", "1 de admisión y 1 de extracción por cada 100 m² útiles", f"{len(ext)} de extracción",
                None, SRC_3142 + " punto 3a", "pon la superficie útil de la planta"))
    else:
        need = math.ceil(fd.area_m2 / AREA_POR_ABERTURA)
        C(Check("Aberturas de extracción", f"≥ {need} (1 por cada 100 m² de {fd.area_m2:g} m²)", str(len(ext)),
                len(ext) >= need, SRC_3142 + " punto 3a"))
        if adm:
            C(Check("Aberturas de admisión (mecánica)", f"≥ {need}", str(len(adm)), len(adm) >= need,
                    SRC_3142 + " punto 3a"))
        elif naturals:
            C(Check("Aberturas de admisión (natural)", f"≥ {need}", str(len(naturals)), len(naturals) >= need,
                    SRC_3142 + " punto 3a"))
        else:
            C(Check("Aberturas de admisión", f"≥ {need} (natural: no están en el modelo)", "—", None,
                    SRC_3142 + " punto 3a", "comprueba en el plano las aberturas de admisión natural"))
    if not adm:
        smin = min_natural_area(fd)
        if smin is not None:
            qa = natural_admission_flow(fd)
            req = (f"≥ 4·q = 4 × {qa:.0f} l/s = {smin * 1e4:.0f} cm² ({smin:.2f} m²), q = "
                   + ("caudal extraído" if fd.adm_natural == "extracción" else "qv HS 3 (aportación 120 l/s·plaza)"))
            if naturals:                       # rejillas dibujadas: suma de sus superficies útiles
                missing = [n.name for n in naturals if n.area_m2 is None]
                have = sum(n.area_m2 for n in naturals if n.area_m2 is not None)
                C(Check("Huecos de admisión natural (superficie útil)", req,
                        f"{have:.2f} m² en {len(naturals)} rejillas", None if missing else have >= smin - 1e-6,
                        SRC_ADM_NAT, ("falta el % de área libre de: " + ", ".join(missing)) if missing else ""))
            else:
                have = fd.huecos_adm_m2
                C(Check("Huecos de admisión natural (superficie útil)", req,
                        f"{have:.2f} m²" if have else "sin dato", None if not have else have >= smin - 1e-6,
                        SRC_ADM_NAT, "" if have else "dibuja las rejillas de admisión natural o pon la "
                        "superficie útil total de los huecos en la planta"))

    if ext:                                    # HS 3 tabla 4.1: aberturas de extracción 4·qv y 4·qve cm²
        k = table41_factor(fd, q_ext)
        modo = "caudales reales" if k == 1.0 else f"funcionamiento HS 3: caudal × {k:.2f}"
        sin = [o.name for o in ext if o.ak_cm2 is None]
        malas = [f"{o.name} {o.ak_cm2:.0f} < {4 * o.q / 3.6 * k:.0f}" for o in ext
                 if o.ak_cm2 is not None and o.ak_cm2 < 4 * o.q / 3.6 * k - 1e-6]
        C(Check("Área efectiva de cada rejilla de extracción", f"≥ 4·qve cm² ({modo})",
                "todas cumplen" if not malas and not sin else "; ".join(malas) or "—",
                False if malas else (None if sin else True), SRC_T41,
                ("sin área efectiva de catálogo: " + ", ".join(sin)) if sin else ""))
        qv = admission_flow(fd) if fd.adm_natural != "extracción" else q_ext
        if qv is not None and not sin:
            tot = sum(o.ak_cm2 for o in ext)
            C(Check("Área efectiva total de extracción", f"≥ 4·qv = 4 × {qv:.0f} l/s = {4 * qv:.0f} cm²",
                    f"{tot:.0f} cm²", tot >= 4 * qv - 1e-6, SRC_T41))

    if len(ext) >= 2:
        worst, who = 0.0, ""
        for o in ext:
            d = min(math.hypot(o.x - p.x, o.y - p.y) for p in ext if p is not o)
            if d > worst:
                worst, who = d, o.name
        C(Check("Separación entre aberturas de extracción más próximas", "< 10 m",
                f"máx. {worst / 1000:.2f} m ({who})", worst < SEP_MAX, SRC_3142 + " punto 3b"))

    if ext:
        if ceiling_z is None:
            C(Check("Aberturas de extracción cerca del techo", "≥ 2/3 a ≤ 0,5 m del techo", f"{len(ext)} aberturas",
                    None, SRC_3142 + " punto 4", "pon la altura libre de la planta"))
        else:
            near = [o for o in ext if ceiling_z - o.z <= TECHO_MAX + 1e-6]
            C(Check("Aberturas de extracción cerca del techo", "≥ 2/3 a ≤ 0,5 m del techo",
                    f"{len(near)} de {len(ext)}", len(near) * 3 >= 2 * len(ext), SRC_3142 + " punto 4"))

    if fd.plazas is not None:
        need_nets = 2 if fd.plazas >= PLAZAS_DOS_REDES else 1
        C(Check("Redes de conductos de extracción en la planta", f"≥ {need_nets}"
                + (" (15 o más plazas)" if need_nets == 2 else ""), str(n_ext_networks),
                n_ext_networks >= need_nets, SRC_3142 + " punto 6"))

    big = (fd.plazas or 0) > CO_PLAZAS or (fd.area_m2 or 0) > CO_AREA
    if fd.plazas is not None or fd.area_m2 is not None:
        from . import gas_detection as gd
        ppm = gd.rule(_municipio(fd), fd.trabajadores, fd.no2).co_ppm if (fd.municipio or fd.madrid) else \
            (50 if fd.trabajadores else 100)
        dets = fd.detectores_co or []
        C(Check("Detección de CO", (f"obligatoria en la planta; activa los extractores a {ppm} ppm"
                                    + (" (Madrid: CO < 50 ppm, OCAS art. 18.2)" if fd.madrid else "")) if big
                else "no obligatoria", f"{len(dets)} detectores dibujados" if dets else
                ("sin detectores dibujados" if big else "—"),
                (True if dets else None) if big else True, SRC_3142 + " punto 7"))
        if big and fd.area_m2:
            need = math.ceil(fd.area_m2 / CO_AREA_DETECTOR - 1e-9)
            C(Check("Detectores de CO por superficie", f"≥ {need} (1 por cada 200 m² o fracción)", str(len(dets)),
                    len(dets) >= need if dets else None, SRC_OCAS_CO,
                    "" if dets else "dibuja los detectores (barra Garaje → Detector de CO)"))
        if dets:
            bad = [h for h in dets if not (CO_H_MIN - 1e-6 <= h <= CO_H_MAX + 1e-6)]
            C(Check("Altura de los detectores de CO", "1,5 a 2 m sobre el suelo",
                    "todos" if not bad else ", ".join(f"{h / 1000:.2f} m" for h in bad), not bad, SRC_OCAS_CO))
        if big:
            _gas_checks(fd, C)

    if fd.robotizado:                          # SI 5-2.2 y ordenanza de robotizados de Madrid
        from . import garage_natural as gn
        floor_z = ceiling_z - fd.altura_libre if ceiling_z is not None and fd.altura_libre else None
        rep.checks += gn.robot_checks(fd, q_ext, [o.z for o in adm] + [n.z for n in naturals], floor_z,
                                      fd.cuadros_bomberos)
    _outlet_checks(fd, fans, C)

    if fd.control_humo:
        C(Check("Activación automática en incendio", "por instalación de detección", "a proyectar", None, SRC_SI3))
        for f in fans:
            if f.system == "extraccion" or f.system == "admision":
                ok = fire_rating_ok(f.fire or f.model)
                C(Check(f"Ventilador {f.name}", "F300 60", f.fire or f.model or "sin modelo", ok, SRC_SI3 + " b)",
                        "" if ok is not None else "pon su clasificación de humos de la ficha"))
        if fd.altura_libre is not None and fd.altura_libre > ALTURA_COMPUERTAS:
            C(Check("Compuertas E300 60", "en las aberturas de extracción más cercanas al suelo (planta > 4 m)",
                    "a revisar", None, SRC_SI3 + " a)"))
        C(Check("Conductos", "E300 60 en un sector; EI 60 si atraviesan elementos de sectorización",
                "según material del proyecto", None, SRC_SI3 + " c)"))
    return rep


def _outlet_checks(fd: FloorData, fans: Sequence[Fan], C) -> None:
    """Salida del aire de cada extractor (OCAS art. 20 en Madrid; HS 3 3.2.1.4 en los demás)."""
    from . import garage_outlet as go
    madrid = _municipio(fd) == "Madrid"
    for f in fans:
        if f.system != "extraccion" or f.twin:
            continue
        o = f.outlet if f.outlet is not None else go.Outlet(f.name)
        o.q_m3h = o.q_m3h or f.q
        for c in go.check(o, madrid):
            C(c)


def _municipio(fd: FloorData) -> str:
    """Municipio de la planta (ficheros anteriores: la casilla OrdenanzaMadrid)."""
    if fd.municipio and fd.municipio != "otro":
        return fd.municipio
    return "Madrid" if fd.madrid else (fd.municipio or "otro")


def _gas_checks(fd: FloorData, C) -> None:
    """Detección de gases según el municipio (core/gas_detection.py): NO₂, cobertura de 10 m, central y paneles."""
    from . import gas_detection as gd
    r = gd.rule(_municipio(fd), fd.trabajadores, fd.no2)
    need = gd.detectors_needed(fd.area_m2)
    pts = fd.detectores_gas
    if r.no2:
        n2 = None if pts is None else sum(1 for p in pts if "NO2" in p[2])
        C(Check("Detectores de NO₂", f"≥ {need}, de CO + NO₂ (1 cada 200 m², a 1,5-2 m)",
                "—" if n2 is None else str(n2), None if not n2 else n2 >= need, r.source,
                "" if n2 else "pon detectores de CO + NO₂ (botón Detección de CO/NO₂)"))
    if r.coverage and pts and fd.zonas:
        bad = tot = 0.0
        for z in fd.zonas:
            b, t = gd.coverage(z, [p[:2] for p in pts])
            bad, tot = bad + b, tot + t
        C(Check("Cobertura de los detectores", "ningún punto a más de 10 m (+10 %) de un detector",
                f"{bad:.0f} m² sin cubrir de {tot:.0f} m²", bad <= 0.0, gd.SRC_UNE + " (4.23, 1)",
                "" if bad <= 0 else "añade detectores o usa «Repartir detectores en la zona»"))
    elif r.coverage and pts:
        C(Check("Cobertura de los detectores", "ningún punto a más de 10 m (+10 %) de un detector",
                "sin zona de garaje", None, gd.SRC_UNE, "dibuja la zona de garaje para comprobarla"))
    C(Check("Central de detección", "1 en el garaje, en sitio vigilado, con baterías 3 h + 30 min en alarma"
            if r.panels else "1 en el garaje (activa la ventilación)", f"{fd.centrales}",
            fd.centrales >= 1 if fd.centrales or pts else None, gd.SRC_UNE if r.panels else gd.SRC_HS3))
    if r.panels:
        C(Check("Paneles de alarma «Atmósfera peligrosa»", "en cada entrada, 1 cada 50 m de circulación y ≥ 1 "
                "por planta (alarma CO 100 / NO₂ 5 ppm)", str(fd.paneles_alarma),
                None if not fd.paneles_alarma else (fd.paneles_alarma >= 1 and None), gd.SRC_UNE + " (4.24)",
                "revisa en el plano las entradas y el recorrido" if fd.paneles_alarma else
                "pon los paneles (botón Detección de CO/NO₂)"))


def distribute(q_total_ls: float, n: int) -> float:
    """Caudal por abertura (m³/h) repartiendo por igual el caudal exigido."""
    return ls_to_m3h(q_total_ls) / n if n else 0.0


# ------------------------------------------------------------------ UNE 100166:2025 (norma voluntaria)
# Criterios de la UNE 100166:2025 «Climatización. Ventilación de aparcamientos» (CTN-UNE 100, sept. 2025).
# Solo se citan apartados y valores; el texto de la norma no se copia (derechos de UNE). No es obligatoria:
# sus comprobaciones van aparte de las del CTE y no cambian su CUMPLE / NO CUMPLE.
SRC_UNE = "UNE 100166:2025"
UNE_Q_SALUBRIDAD = 175.0      # l/s·plaza (apdo. 4.2.2)
UNE_RPH_INCENDIO = 10.0       # renovaciones/h del volumen de la planta o sector (apdo. 4.1.2)
UNE_APORTE_MAX = 0.80         # aportación mecánica ≤ 80 % de la extracción (apdo. 5.3, punto 8)
UNE_FALLO_FAN = 0.50          # con un extractor parado, ≥ 50 % del caudal (apdo. 5.3, punto 9)
UNE_EXT_CM2 = 4.0             # aberturas de extracción en conductos: área efectiva ≥ 4·q cm² (6.3; 2,5 m/s)
UNE_APORTE_CM2 = 4.0          # aberturas de aportación mecánica ≥ 4·q cm² (6.6; 2,5 m/s)
UNE_NATURAL_CM2 = 8.0         # aberturas de admisión natural ≥ 8·q cm² (6.7; 1,25 m/s)
UNE_V_DUCTO = 4.0             # m/s en conductos de extracción y aportación (6.2 y 6.5)
UNE_V_EXT_ACUST = 10.0        # m/s en extracción si se garantiza el aislamiento acústico (6.2)
UNE_V_APO_ACUST = 8.0         # m/s en aportación si se garantiza el aislamiento acústico (6.5)
UNE_ASPECT = 4.0              # proporción máxima de la sección (6.2 y 6.5)
UNE_DET_AREA = 200.0          # m² por detector de CO y NO2 (4.2.3)


@dataclass
class DuctInfo:
    """Datos de una red calculada para la UNE: circuito, velocidad y proporción máximas de sus tramos."""
    network: str
    system: str
    v_max: float
    aspect_max: float


def check_une100166(fd: FloorData, openings: Sequence[Opening], fans: Sequence[Fan],
                    ducts: Sequence[DuctInfo] = (), naturals: Sequence[NaturalOpening] = (),
                    ceiling_z: Optional[float] = None, acoustic: bool = False,
                    sprinklers: bool = False) -> List[Check]:
    """Comprobaciones de la UNE 100166:2025 de una planta de garaje con ventilación mecánica por conductos."""
    out: List[Check] = []
    C = out.append
    ext = [o for o in openings if o.system == "extraccion"]
    adm = [o for o in openings if o.system == "admision"]
    q_ext = sum(o.q for o in ext) / 3.6
    q_adm = sum(o.q for o in adm) / 3.6
    S = SRC_UNE

    # caudal máximo de diseño: el mayor de salubridad (4.2.2) e incendio (4.1.2); mínimo = la mitad (5.3)
    q_sal = UNE_Q_SALUBRIDAD * fd.plazas if fd.plazas is not None else None
    vol = fd.area_m2 * fd.altura_libre / 1000.0 if fd.area_m2 and fd.altura_libre else None
    q_inc = UNE_RPH_INCENDIO * vol / 3.6 if vol else None
    if q_sal is None and q_inc is None:
        C(Check("Caudal de extracción (UNE)", "máx. de 175 l/s·plaza y 10 ren/h", f"{q_ext:.0f} l/s", None,
                S + " 4.1.2, 4.2.2 y 4.3.2", "pon plazas, superficie útil y altura libre"))
    else:
        cand = [(q, t) for q, t in ((q_sal, "175 l/s·plaza"), (q_inc, "10 ren/h")) if q is not None]
        q_req, why = max(cand)
        C(Check("Caudal de extracción, nivel máximo (UNE)", f"≥ {q_req:.0f} l/s ({ls_to_m3h(q_req):.0f} m³/h): {why}",
                f"{q_ext:.0f} l/s", q_ext >= q_req - 1e-6 if ext else None, S + " 4.1.2, 4.2.2 y 4.3.2",
                "nivel mínimo = la mitad (5.3); en la evacuación ≤ 10 ren/h y ≤ 0,5 m/s en sección (4.1.2)"))
    if adm:
        C(Check("Aportación mecánica (UNE)", f"≤ 80 % de la extracción ({0.8 * q_ext:.0f} l/s)", f"{q_adm:.0f} l/s",
                q_adm <= UNE_APORTE_MAX * q_ext + 1e-6, S + " 5.3 punto 8"))
    ext_fans = [f for f in fans if f.system == "extraccion"]
    if ext_fans:
        tot = sum(f.q for f in ext_fans)
        worst = min(tot - f.q for f in ext_fans) if len(ext_fans) > 1 else 0.0
        C(Check("Extractores (UNE)", "≥ 2; con uno parado, ≥ 50 % del caudal", f"{len(ext_fans)} extractores",
                len(ext_fans) >= 2 and worst >= UNE_FALLO_FAN * tot - 1e-6, S + " 5.3 punto 9",
                "en paralelo, con compuertas antirretorno"))
        cls = "F300" if sprinklers else "F400 90"
        for f in ext_fans:
            ok = _une_fire_ok(f.fire or f.model, sprinklers)
            C(Check(f"Extractor {f.name} (UNE)", cls + (" (hay rociadores)" if sprinklers else ""),
                    f.fire or f.model or "sin modelo", ok, S + " 6.8"))
    for f in [f for f in fans if f.system == "admision"]:
        cls = "F300" if sprinklers else "F400 90"
        if f.inmerso is False:
            C(Check(f"Impulsor {f.name} (UNE)", "fuera de la zona de riesgo: sin clase de humos exigida",
                    "fuera de la zona de riesgo", True, S + " 6.9"))
        else:
            C(Check(f"Impulsor {f.name} (UNE)", cls + " (inmerso en la zona de riesgo)"
                    + (" (hay rociadores)" if sprinklers else ""), f.fire or f.model or "sin modelo",
                    _une_fire_ok(f.fire or f.model, sprinklers), S + " 6.9",
                    "" if f.inmerso else "indica si va inmerso en la zona de riesgo (Ubicacion)"))
    if ext and ceiling_z is not None:
        far = [o.name for o in ext if ceiling_z - o.z > TECHO_MAX + 1e-6]
        C(Check("Aberturas de extracción a ≤ 0,5 m del techo (todas) (UNE)", "todas", 
                "todas" if not far else "lejos: " + ", ".join(far[:6]), not far, S + " 5.3.1"))
    if (adm or naturals) and ceiling_z is not None and fd.altura_libre:
        mid = ceiling_z - fd.altura_libre / 2.0
        high = [o.name for o in adm if o.z > mid + 1e-6]
        C(Check("Aberturas de admisión en la mitad inferior (UNE)", f"z ≤ {mid / 1000:.2f} m",
                "todas" if not high else ", ".join(high[:6]), not high if adm else None, S + " 5.3.1",
                "" if adm else "comprueba la altura de las rejillas de admisión natural en el plano"))
    if ext:
        sin = [o.name for o in ext if o.ak_cm2 is None]
        tot = sum(o.ak_cm2 for o in ext if o.ak_cm2 is not None)
        C(Check("Área efectiva de aberturas de extracción (UNE)", f"≥ 4·q = {UNE_EXT_CM2 * q_ext:.0f} cm² (2,5 m/s)",
                f"{tot:.0f} cm²", None if sin else tot >= UNE_EXT_CM2 * q_ext - 1e-6, S + " 6.3",
                ("sin área efectiva de catálogo: " + ", ".join(sin[:6])) if sin else "rejillas UNE-EN 12101-7"))
    if adm:
        sin = [o.name for o in adm if o.ak_cm2 is None]
        tot = sum(o.ak_cm2 for o in adm if o.ak_cm2 is not None)
        C(Check("Área efectiva de aberturas de aportación (UNE)", f"≥ 4·q = {UNE_APORTE_CM2 * q_adm:.0f} cm²",
                f"{tot:.0f} cm²", None if sin else tot >= UNE_APORTE_CM2 * q_adm - 1e-6, S + " 6.6"))
    if naturals and ext:
        q_nat = max(q_ext - q_adm, 0.0)            # por equilibrado entra lo que no aporta la red mecánica
        miss = [n.name for n in naturals if n.area_m2 is None]
        have = sum(n.area_m2 for n in naturals if n.area_m2 is not None) * 1e4
        C(Check("Área efectiva de admisión natural (UNE)", f"≥ 8·q = 8 × {q_nat:.0f} l/s = {UNE_NATURAL_CM2 * q_nat:.0f} cm² "
                "(1,25 m/s)", f"{have:.0f} cm²", None if miss else have >= UNE_NATURAL_CM2 * q_nat - 1e-6, S + " 6.7",
                "rampa como admisión: abierta o puerta calada con 8·q (6.7)"))
    for d in ducts:
        if d.system not in ("extraccion", "admision"):
            continue
        hi = UNE_V_EXT_ACUST if d.system == "extraccion" else UNE_V_APO_ACUST
        lim = hi if acoustic else UNE_V_DUCTO
        C(Check(f"Velocidad en conductos {d.network} (UNE)", f"≤ {lim:g} m/s"
                + (" (aislamiento acústico garantizado)" if acoustic else f" ({hi:g} m/s si se garantiza el aislamiento "
                   "acústico con los locales colindantes)"), f"{d.v_max:.1f} m/s", d.v_max <= lim + 1e-6,
                S + (" 6.2" if d.system == "extraccion" else " 6.5")))
        if d.aspect_max > 0:
            C(Check(f"Proporción de sección {d.network} (UNE)", "≤ 4:1", f"{d.aspect_max:.1f}:1",
                    d.aspect_max <= UNE_ASPECT + 1e-6, S + (" 6.2" if d.system == "extraccion" else " 6.5")))
    if fd.area_m2:
        need = math.ceil(fd.area_m2 / UNE_DET_AREA - 1e-9)
        dets = fd.detectores_co or []
        C(Check("Detectores de CO y NO2 (UNE)", f"≥ {need} (1 cada 200 m²), a 1,5-2 m; ningún punto a más de 10 m "
                "de un detector", f"{len(dets)} dibujados", (len(dets) >= need) if dets else None, S + " 4.2.3",
                "la cobertura de 10 m (+10 %) se comprueba en el plano; alarma CO 100 / NO2 5 ppm con paneles en "
                "accesos y 1 cada 50 m de circulación (4.2.4)"))
    C(Check("Bocas de expulsión (UNE)", "en cubierta, a ≥ 3 m de tomas, aberturas de admisión, puertas, ventanas "
            "y zonas con personas", "a revisar en el plano", None, S + " 6.12"))
    return out


def _une_fire_ok(text: str, sprinklers: bool) -> Optional[bool]:
    """F400 90 (o F300 con rociadores) por la clasificación de la ficha; None si no hay dato."""
    import re
    t = (text or "").upper().replace("º", "°")
    m = re.search(r"F\s?(\d{3})\s?[-/ ]?\s?(\d{2,3})", t)
    if m:
        temp, minutes = int(m.group(1)), int(m.group(2))
    else:
        m = re.search(r"(\d{3})\s?°?C\s?/\s?(\d(?:[.,]\d)?)\s?H", t)
        if not m:
            return None
        temp, minutes = int(m.group(1)), float(m.group(2).replace(",", ".")) * 60
    if sprinklers:
        return temp >= 300
    return temp >= 400 and minutes >= 90


# ------------------------------------------------------------------ separación y zonas de extracción
SRC_UNE_SEP = "UNE 100166:2025, apdo. 5.3 (misma regla: separación < 10 m)"
CELL_MAX_M2 = 100.0        # zona de influencia de una abertura: 1 por cada 100 m² (3.1.4.2-3a) — criterio RedAire


def nearest_spacing(p, others) -> Tuple[Optional[float], str]:
    """(distancia en planta en mm, nombre) de la abertura de extracción más cercana a p; (None, "") si no hay.
    ``others``: [(nombre, (x, y, z))]."""
    best, who = None, ""
    for name, q in others:
        d = math.hypot(p[0] - q[0], p[1] - q[1])
        if d < 1.0:
            continue
        if best is None or d < best:
            best, who = d, name
    return best, who


def spacing_hint(p, others) -> str:
    """Frase del modo guiado al colocar una rejilla de extracción de garaje (CTE HS 3 3.1.4.2-3 b)."""
    d, who = nearest_spacing(p, others)
    if d is None:
        return "Garaje: primera rejilla de extracción de la planta (la siguiente, a menos de 10 m)."
    ok = d < SEP_MAX
    return (f"Garaje: a {d / 1000:.2f} m de {who} " + ("✓" if ok else "✗ ¡más de 10 m!")
            + " (separación entre aberturas de extracción más próximas < 10 m, CTE DB-HS HS 3 3.1.4.2-3 b).")


def _clip(poly, a, b, c):
    """Recorta el polígono convexo ``poly`` con el semiplano a·x + b·y ≤ c (Sutherland-Hodgman)."""
    out = []
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        fp, fq = a * p[0] + b * p[1] - c, a * q[0] + b * q[1] - c
        if fp <= 0:
            out.append(p)
        if (fp < 0 < fq) or (fq < 0 < fp):
            t = fp / (fp - fq)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def polygon_area(poly) -> float:
    """Área (unidades²) del polígono."""
    return abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                   for i in range(len(poly)))) / 2.0


def voronoi_cells(points, box):
    """Celda de Voronoi de cada punto (x, y) dentro del rectángulo ``box`` = (xmin, ymin, xmax, ymax): la zona
    de la planta más cercana a cada abertura de extracción. O(n²), suficiente para una planta de garaje."""
    x0, y0, x1, y1 = box
    cells = []
    for i, p in enumerate(points):
        poly = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for j, q in enumerate(points):
            if i == j or (abs(p[0] - q[0]) < 1e-9 and abs(p[1] - q[1]) < 1e-9):
                continue
            a, b = q[0] - p[0], q[1] - p[1]             # más cerca de p que de q: (q-p)·x ≤ (|q|²-|p|²)/2
            c = (q[0] ** 2 + q[1] ** 2 - p[0] ** 2 - p[1] ** 2) / 2.0
            poly = _clip(poly, a, b, c)
            if not poly:
                break
        cells.append(poly)
    return cells


def clip_by_convex(subject, convex):
    """Parte del polígono ``subject`` (puede ser cóncavo) dentro del polígono convexo ``convex``
    (Sutherland-Hodgman con el convexo de recortador: el área sale bien aunque queden aristas degeneradas)."""
    if len(convex) < 3 or len(subject) < 3:
        return []
    sign = 1.0 if sum(convex[i][0] * convex[(i + 1) % len(convex)][1] - convex[(i + 1) % len(convex)][0]
                      * convex[i][1] for i in range(len(convex))) > 0 else -1.0
    out = list(subject)
    for i in range(len(convex)):
        p, q = convex[i], convex[(i + 1) % len(convex)]
        # dentro = a la izquierda de p→q (antihorario): -(q-p)×(x-p) ≤ 0
        a, b = sign * (q[1] - p[1]), -sign * (q[0] - p[0])
        out = _clip(out, a, b, a * p[0] + b * p[1])
        if not out:
            return []
    return out


def zone_cells(points, box, zones=()):
    """Zona de cada abertura: su celda de Voronoi en ``box`` y, con ``zones`` (contornos de la zona de garaje),
    recortada a ellos. Devuelve por abertura la lista de polígonos."""
    out = []
    for cell in voronoi_cells(points, box):
        if not zones:
            out.append([cell] if cell else [])
            continue
        out.append([c for c in (clip_by_convex(z, cell) for z in zones) if len(c) >= 3])
    return out


def zone_report(points, names, box, zones=()) -> List[Tuple[str, float, float]]:
    """[(nombre, área m², distancia máx. de su zona a la abertura en m)] con las celdas de Voronoi en mm
    (recortadas a las zonas de garaje si se dan)."""
    out = []
    for name, p, polys in zip(names, points, zone_cells(points, box, zones)):
        area = sum(polygon_area(c) for c in polys) / 1e6
        far = max((math.hypot(v[0] - p[0], v[1] - p[1]) for c in polys for v in c), default=0.0) / 1000.0
        out.append((name, area, far))
    return out


def zone_hint(n_points: int, area_m2: float = 0.0) -> str:
    """Frase del recuadro amarillo de *Zona de garaje* según los puntos pinchados."""
    if n_points == 0:
        return ("1 · Pincha las esquinas del garaje (la zona de aparcamiento y circulación), siguiendo el contorno "
                "del DXF.\nO cierra y selecciona antes una polilínea cerrada del DXF y vuelve a pulsar el botón.")
    if n_points < 3:
        return f"2 · Sigue por el contorno: llevas {n_points} esquina(s); hacen falta al menos 3."
    return (f"3 · {n_points} esquinas, {area_m2:.1f} m². Sigue pinchando o TERMINA: Enter, o clic en la "
            "primera esquina. El área pasa a la superficie útil de la planta.")
