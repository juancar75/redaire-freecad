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
  - REBT: 15 m³/h por m² de superficie (garaje con ventilación forzada que no se clasifica como local con
    riesgo de incendio o explosión, ITC-BT-29). Apartado y página VERIFICAR.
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
            "talleres; art. 18.3: garajes según CTE). Solo comparativo")
SRC_OCAS_CO = "Ordenanza de Calidad del Aire y Sostenibilidad de Madrid (BOCM 16-04-2021), art. 19.4 y 18.2"
CO_AREA_DETECTOR = 200.0   # m² por detector de CO o fracción (OCAS art. 19.4; UNE 100166 según CYPE, VERIFICAR)
CO_H_MIN, CO_H_MAX = 1500.0, 2000.0    # mm sobre el suelo (OCAS art. 19.4)
SRC_REBT = "REBT ITC-BT-29, 15 m³/h·m² (apartado y página VERIFICAR)"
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
CRITERIOS = ("auto", "máximo", "CTE DB-HS", "CTE DB-SI", "OCAS", "REBT")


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
    adm_natural: str = "aportación"            # ADM_NATURAL: caudal con el que se dimensiona la admisión natural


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
    crit = fd.criterio if fd.criterio in CRITERIOS else "auto"
    if crit == "auto":
        crit = "CTE DB-SI" if fd.control_humo else "CTE DB-HS"
    if crit == "máximo":
        ok = [c for c in out if c.q_ls is not None and (fd.control_humo or c.key != "CTE DB-SI")]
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
        ppm = 50 if (fd.trabajadores or fd.madrid) else 100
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


def distribute(q_total_ls: float, n: int) -> float:
    """Caudal por abertura (m³/h) repartiendo por igual el caudal exigido."""
    return ls_to_m3h(q_total_ls) / n if n else 0.0
