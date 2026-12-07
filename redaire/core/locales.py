# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventilación de zonas comunes de edificios de viviendas: el caudal que exige cada local técnico y de dónde sale.

Sin FreeCAD. El criterio principal de cada local es el CTE (solo valores y apartados de las normas):

* **DB-HS 3, 1.1**: en edificios de viviendas la sección se aplica a los almacenes de residuos, los trasteros (y
  sus zonas comunes) y los aparcamientos; para el resto de locales se cumple la exigencia si se observa el RITE,
  y además rige su reglamento propio (centro de transformación, cuadros, telecomunicaciones, PCI). Las salas de calderas no son de este ambiente.
* **DB-SI SI 1, 2 (tabla 2.1)**: clasifica el local como de riesgo especial bajo, medio o alto; la tabla 2.2 da
  la resistencia de paredes y techos (EI 90/120/180) y puertas, y el apartado 2 pide que la ventilación que exige
  su reglamentación se resuelva de forma compatible con la compartimentación. **SI 1, 3**: donde un conducto
  atraviesa esas paredes, compuerta cortafuegos automática EI t (i↔o) o conducto EI t (i↔o), con t la del
  elemento atravesado (salvo pasos de 50 cm² o menos).
* **DB-HR**: el recinto con el extractor es un recinto de instalaciones: aislamiento DnT,A ≥ 55 dBA con los
  recintos protegidos colindantes (2.1.1) y potencia acústica de los equipos tal que se cumplan los niveles de
  inmisión del RD 1367/2007 en los recintos vecinos (3.3.3.1); se calcula con el botón «Ruido».

Por tipo de local:

* **Almacén de residuos (basuras)**: 10 l/s por m² útil (CTE DB-HS 3, tabla 2.2). Natural, híbrida o mecánica
  (3.1.2); en híbrida o mecánica la admisión comunica directamente con el exterior y los conductos de extracción
  no se comparten con locales de otro uso (3.1.2). Expulsión en cubierta, a 3 m de tomas, ventanas y zonas de
  uso habitual (3.2.1.4).
* **Trasteros y sus zonas comunes**: 0,7 l/s por m² útil (HS 3, tabla 2.2). 3.1.3: natural con aberturas mixtas
  en la zona común y ningún punto a más de 15 m de la más próxima; híbrida o mecánica con la extracción en la zona
  común, admisión de cada trastero al exterior y aberturas de paso separadas 1,5 m en vertical.
* **Centro de transformación**: el calor de los transformadores (pérdidas en vacío P0 + en carga Pk) sale del
  Reglamento (UE) 548/2014, anexo I, tablas I.1 (en líquido) e I.2 (secos), fase 2 (desde el 1-7-2021) o fase 1;
  entre potencias, interpolación lineal (lo que dice el reglamento). Forzada: Q = P / (ρ·cp·ΔT). Natural: área de
  cada rejilla Sr = P / (0,24·K·√(h·ΔT³)) (m², P en kW; expresión de los fabricantes de envolventes, K 0,35-0,40).
  ITC-RAT 14 apdo. 4.4 y el proyecto tipo de la compañía distribuidora (i-DE, UFD o e-distribución): VERIFICAR.
* **CGBT, cuadros y cuarto de contadores**: por el calor que disipan los cuadros (W, de su fabricante): Q = P/(ρ·cp·ΔT).
  La ITC-BT-16 (2.2.1) solo pide «ventilación suficiente»: sin calor conocido, 2 renovaciones/hora (criterio
  RedAire, VERIFICAR con la compañía).
* **RITI / RITS / RITU** (telecomunicaciones): 2 renovaciones/hora (RD 346/2011, anexo IV: VERIFICAR el apartado).
* **Sala de bombas contra incendios**: UNE 23500:2021, 6.4.5 y 6.4.7 (6.5.3 en bombas verticales): sala entre
  4 °C (motor eléctrico) o 10 °C (diésel) y 40 °C; ventilación calculada según el fabricante del motor. Se calcula
  con el calor que disipa (W) y, en diésel, el aire de combustión y de refrigeración del radiador (m³/h).
* **Grupo electrógeno**: aire del radiador (el que mueve su ventilador) + aire de combustión, de la ficha del
  fabricante (m³/h); con radiador fuera de la sala, el calor que irradian motor y alternador (W) a ΔT 10 K. La
  salida del aire del radiador va conducida al exterior y los gases de escape por su propia chimenea (no se mezclan
  con la ventilación). Riesgo especial bajo «en todo caso» (DB-SI tabla 2.1).
* **Sala de reuniones (comunitaria) y gimnasio**: aire exterior por ocupación, RITE IT 1.1.4.2.2 y tabla 1.4.2.1
  (método A): sala de reuniones IDA 2, 12,5 l/s·persona; gimnasio IDA 3, 8 l/s·persona. Sin ocupación del
  proyecto, la de evacuación del DB-SI (SI 3 tabla 2.1: salón de uso múltiple 1 m²/persona; gimnasio con
  aparatos 5 m²/persona). Impulsión y extracción mecánicas equilibradas, con recuperador de calor o con impulsor y
  extractor (lo elige el técnico en «Datos de los locales»). El recuperador es obligatorio si se expulsan más de
  0,28 m³/s (RITE IT 1.2.4.5.2 según el RD 178/2021), con eficiencia térmica ≥ 73 % (Reglamento (UE) 1253/2014,
  unidades bidireccionales no residenciales); sin recuperador por encima de ese caudal, la comprobación da NO CUMPLE.
* **Grupo de presión de agua fría**: el CTE DB-HS 4 no fija la ventilación del cuarto: calor de los motores
  (W, de la ficha; sin él, 10 % de la potencia eléctrica de las bombas, criterio RedAire) con ΔT 10 K, y como
  mínimo 2 renovaciones/hora (criterio RedAire).
* **Sala técnica de ACS** (alimentada con agua: intercambiadores, acumuladores y bombas; sin combustión ni
  refrigerante): sala de máquinas si la potencia térmica nominal pasa de 70 kW (RITE IT 1.3.4.1.2); calor que
  disipan acumuladores, intercambiadores y bombas con ΔT 10 K, mínimo 2 renovaciones/hora (criterio RedAire).
* **Genérico**: renovaciones/hora, l/s por m² o calor a disipar.

Aberturas de admisión de aire exterior: área efectiva ≥ 4·q cm² (q en l/s, HS 3 tabla 4.1); en los locales sin
caudal de la tabla 2.2 se usa el mismo criterio (≈ 2,5 m/s de paso, criterio RedAire).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

RHO = 1.20
CP = 1005.0

SRC_T22 = "CTE DB-HS 3, tabla 2.2"
SRC_T41 = "CTE DB-HS 3, tabla 4.1 (admisión ≥ 4·q cm²)"
SRC_RES = "CTE DB-HS 3, 3.1.2 (almacén de residuos) y 3.2.1.4 (expulsión en cubierta a 3 m)"
SRC_TRA = "CTE DB-HS 3, 3.1.3 (trasteros: extracción en la zona común, paso separado 1,5 m, natural a ≤ 15 m)"
SRC_HS31 = ("CTE DB-HS 3, 1.1: fuera de su tabla 2.2; se cumple observando el RITE, además del reglamento propio "
            "del local")
SRC_SI = "CTE DB-SI, SI 1, tablas 2.1 y 2.2"
SRC_SI3 = "CTE DB-SI, SI 1, 3 (paso de instalaciones: compuerta EI t (i↔o) o conducto EI t (i↔o))"
SRC_HR = ("CTE DB-HR, 2.1.1 (DnT,A ≥ 55 dBA con recintos protegidos colindantes) y 3.3.3.1 (inmisión del "
          "RD 1367/2007)")
SRC_548 = "Reglamento (UE) 548/2014, anexo I, tablas I.1 (en líquido) e I.2 (secos)"
SRC_RAT = "ITC-RAT 14, apdo. 4.4, y proyecto tipo de la compañía distribuidora (VERIFICAR)"
SRC_CT_NAT = "Sr = P/(0,24·K·√(h·ΔT³)): expresión de los fabricantes de envolventes de CT (K 0,35-0,40)"
SRC_BT16 = "ITC-BT-16, 2.2.1 («ventilación suficiente»)"
SRC_ICT = "RD 346/2011 (ICT), anexo IV: 2 renovaciones/hora (VERIFICAR el apartado)"
SRC_23500 = "UNE 23500:2021, 6.4.5 y 6.4.7: sala de 4 °C (eléctrico) o 10 °C (diésel) a 40 °C, según el fabricante del motor"
SRC_FAB = "datos del fabricante del equipo (aire de refrigeración y de combustión)"
SRC_HEAT = "Q = P/(ρ·cp·ΔT), ρ = 1,2 kg/m³, cp = 1005 J/(kg·K)"
SRC_IDA = "RITE IT 1.1.4.2.2 (categoría IDA) y 1.1.4.2.3, tabla 1.4.2.1 (método A, l/s por persona)"
SRC_OCC = "CTE DB-SI, SI 3, tabla 2.1 (densidad de ocupación)"
SRC_REC = ("RITE IT 1.2.4.5.2.1 y 2 (recuperación de calor desde 0,28 m³/s expulsados; unidad conforme al diseño "
           "ecológico) y Reglamento (UE) 1253/2014 (eficiencia térmica ≥ 73 %, ≥ 68 % con batería de doble circuito)")
SRC_HS4 = "CTE DB-HS 4: no fija la ventilación del cuarto del grupo de presión (criterio RedAire: calor y 2 ren/h)"
SRC_SM = "RITE IT 1.3.4.1.2.1: sala de máquinas si la potencia es mayor de 70 kW"
SRC_SM_VENT = ("RITE IT 1.3.4.1.2.7: ventilación de salas de máquinas (natural directa 5 cm²/kW; por conducto "
               "7,5 cm²/kW vertical o 10 cm²/kW horizontal, en dos aberturas; forzada ≥ 1,8·PN + 10·A m³/h)")

#: tipo → (nombre, criterio por defecto, ΔT por defecto o None, fuente principal)
TYPES: Dict[str, tuple] = {
    "basuras": ("Almacén de residuos (basuras)", "l/s·m²", None, SRC_T22),
    "trasteros": ("Trasteros y su zona común", "l/s·m²", None, SRC_T22),
    "ct": ("Centro de transformación", "trafo", 15.0, SRC_548),
    "cgbt": ("CGBT / cuadros eléctricos", "calor", 10.0, SRC_BT16),
    "contadores": ("Cuarto de contadores", "ren/h", None, SRC_BT16),
    "riti": ("RITI / RITS / RITU (telecomunicaciones)", "ren/h", None, SRC_ICT),
    "bombas": ("Sala de bombas contra incendios", "calor", 5.0, SRC_23500),
    "grupo": ("Grupo electrógeno", "fabricante", 10.0, SRC_FAB),
    "reuniones": ("Sala de reuniones (comunitaria)", "ocupacion", None, SRC_IDA),
    "gimnasio": ("Gimnasio", "ocupacion", None, SRC_IDA),
    "presion_af": ("Grupo de presión de agua fría", "calor", 10.0, SRC_HS4),
    "acs": ("Sala técnica de ACS", "calor", 10.0, SRC_SM),
    "escalera_protegida": ("Escalera protegida (humo, DB-SI)", "humo", None,
                           "CTE DB-SI, anejo SI A (protección frente al humo)"),
    "vestibulo": ("Vestíbulo de independencia (humo, DB-SI)", "humo", None,
                  "CTE DB-SI, anejo SI A (protección frente al humo)"),
    "generico": ("Otro local", "ren/h", None, "criterio del proyectista"),
}
RATE_LS_M2 = {"basuras": 10.0, "trasteros": 0.7}       # HS 3 tabla 2.2
RECOVERY_Q = 0.28 * 3600.0                             # m³/h: RITE IT 1.2.4.5.2 (RD 178/2021)
ACH = {"contadores": 2.0, "riti": 2.0, "generico": 2.0, "presion_af": 2.0, "acs": 2.0}
#: locales por ocupación: tipo → (IDA, l/s por persona, m²/persona del DB-SI, uso del DB-SI)
OCCUPANCY = {"reuniones": (2, 12.5, 1.0, "salón de uso múltiple"),
             "gimnasio": (3, 8.0, 5.0, "zonas de público en gimnasios con aparatos")}
RECOVERY_KINDS = tuple(OCCUPANCY)
MOTOR_LOSS = 0.10          # fracción de la potencia eléctrica de las bombas que se queda en la sala (criterio RedAire)
SALA_MAQ_KW = 70.0

# Reglamento (UE) 548/2014: kVA → (Pk fase 1, P0 fase 1, Pk fase 2, P0 fase 2) en W
TRAFO_LIQUID = {
    25: (900, 70, 600, 63), 50: (1100, 90, 750, 81), 100: (1750, 145, 1250, 130), 160: (2350, 210, 1750, 189),
    250: (3250, 300, 2350, 270), 315: (3900, 360, 2800, 324), 400: (4600, 430, 3250, 387),
    500: (5500, 510, 3900, 459), 630: (6500, 600, 4600, 540), 800: (8400, 650, 6000, 585),
    1000: (10500, 770, 7600, 693), 1250: (11000, 950, 9500, 855), 1600: (14000, 1200, 12000, 1080),
    2000: (18000, 1450, 15000, 1305), 2500: (22000, 1750, 18500, 1575), 3150: (27500, 2200, 23000, 1980),
}
TRAFO_DRY = {
    50: (1700, 200, 1500, 180), 100: (2050, 280, 1800, 252), 160: (2900, 400, 2600, 360),
    250: (3800, 520, 3400, 468), 400: (5500, 750, 4500, 675), 630: (7600, 1100, 7100, 990),
    800: (8000, 1300, 8000, 1170), 1000: (9000, 1550, 9000, 1395), 1250: (11000, 1800, 11000, 1620),
    1600: (13000, 2200, 13000, 1980), 2000: (16000, 2600, 16000, 2340), 2500: (19000, 3100, 19000, 2790),
    3150: (22000, 3800, 22000, 3420),
}
#: proyecto tipo de la compañía distribuidora para el CT en edificio de otros usos (solo apartados y valores)
COMPANIES = ["", "i-DE", "UFD", "e-distribución"]
CT_COMPANY = {
    "i-DE": ("i-DE MT 2.11.03 (ed. 8, mayo 2019), 6.1.4: ventilación natural; S = P/(0,24·Cr·√(H·t³)) por rejilla, "
             "Cr 0,4, t 15 °C, P = pérdidas asignadas del trafo (NI 72.30.00) + las del cuadro de BT; rejilla de "
             "entrada en la puerta del trafo y de salida encima; 6.1.2.1: sin ventanas a menos de 1,5 m de la "
             "proyección vertical de las rejillas en fachada", True),
    "e-distribución": ("e-distribución: ITC-RAT 14 apdo. 4.4, preferentemente ventilación natural; con forzada, "
                       "estudio específico (FYZ30000, apdo. 18); CT interior FYZ10000: VERIFICAR", False),
    "UFD": ("UFD (Naturgy): proyecto tipo de CT en edificio no localizado: VERIFICAR con la compañía", False),
}
CT_K = 0.40
CT_H = 2.0          # m entre rejillas, por defecto (VERIFICAR con el plano)


def trafo_losses(kva: float, kind: str = "aceite", tier: int = 2):
    """(P0 W, Pk W, fuente) máximas del Reglamento 548/2014; interpolación lineal entre potencias."""
    tab = TRAFO_DRY if kind == "seco" else TRAFO_LIQUID
    ks = sorted(tab)
    i0, i1 = (0, 1) if tier == 1 else (2, 3)
    kva = min(max(kva, ks[0]), ks[-1])
    for a, b in zip(ks, ks[1:]):
        if a <= kva <= b:
            t = (kva - a) / (b - a)
            pk = tab[a][i0] + t * (tab[b][i0] - tab[a][i0])
            p0 = tab[a][i1] + t * (tab[b][i1] - tab[a][i1])
            break
    tbl = "I.2 (secos)" if kind == "seco" else "I.1 (en líquido)"
    return p0, pk, f"Reglamento (UE) 548/2014, tabla {tbl}, fase {tier}: P0 {p0:.0f} W, Pk {pk:.0f} W a {kva:g} kVA"


def heat_flow_m3h(p_w: float, dt: float) -> float:
    """Caudal (m³/h) que se lleva p_w vatios calentando el aire dt kelvin."""
    return p_w / (RHO * CP * dt) * 3600 if dt > 0 else 0.0


def ct_natural_area(p_kw: float, h: float = CT_H, dt: float = 15.0, k: float = CT_K) -> float:
    """Área (m²) de cada rejilla de un CT con ventilación natural."""
    return p_kw / (0.24 * k * math.sqrt(h * dt ** 3)) if h > 0 and dt > 0 else float("inf")


@dataclass
class Room:
    """Datos de un local (lo que el técnico rellena; el área sale de su contorno)."""
    name: str
    kind: str = "generico"
    area: float = 0.0                 # m² útiles
    height: float = 0.0               # m (volumen = área · altura)
    natural: bool = False             # ventilación natural (sin extractor)
    ach: float = 0.0                  # ren/h (0 = la del tipo)
    rate: float = 0.0                 # l/s·m² (0 = la del tipo)
    heat_w: float = 0.0               # W a disipar (CGBT, bombas, genérico)
    dt: float = 0.0                   # K de calentamiento admisible (0 = el del tipo)
    kva: float = 0.0                  # CT: potencia de cada transformador
    n_trafos: int = 1
    trafo_kind: str = "aceite"        # aceite | seco
    tier: int = 2
    h_grilles: float = CT_H           # CT natural: distancia vertical entre rejillas (m)
    company: str = ""                 # CT: i-DE | UFD | e-distribución
    losses_kw: float = 0.0            # CT: pérdidas totales de la compañía (kW); 0 = las del Reglamento 548/2014
    k_grille: float = CT_K
    air_m3h: float = 0.0              # grupo: aire del radiador; bomba diésel: aire de refrigeración (m³/h)
    comb_m3h: float = 0.0             # grupo: aire de combustión del motor (m³/h)
    people: int = 0                   # reuniones, gimnasio: ocupación (0 = la del DB-SI)
    recovery: bool = True             # reuniones, gimnasio: con recuperador (False = impulsor y extractor)
    power_kw: float = 0.0             # grupo de presión: potencia eléctrica de las bombas; ACS: potencia térmica
    # guía de ventilación del Ayto. de Madrid (2026): escaleras protegidas y trasteros (core/zonas_hs3.py)
    smoke_mode: str = ""              # escalera / vestíbulo: ventanas | conductos | presión diferencial
    window_m2: float = 0.0            # escalera: superficie útil de ventanas o huecos al exterior en la planta
    vol_m3: float = 0.0               # escalera: volumen de escalera + vestíbulo de la planta (0 = área × altura)
    duct_cm2: float = 0.0             # escalera: sección útil de cada conducto
    duct_ratio: float = 0.0           # escalera: lado mayor / lado menor del conducto (0 = circular o sin dato)
    vent_trasteros: str = ""          # trasteros: a través de la zona común | independiente
    sep_paso_mm: float = 0.0          # trasteros: separación vertical entre las aberturas de paso (mm)

    def smoke_volume(self) -> float:
        """Volumen (m³) para la escalera protegida: el escrito o área × altura."""
        return self.vol_m3 or self.area * self.height


@dataclass
class Need:
    """Lo que exige el local."""
    q_m3h: Optional[float] = None     # caudal de extracción mecánica exigido
    adm_cm2: Optional[float] = None   # área efectiva de admisión exigida (cm²)
    grille_m2: Optional[float] = None  # CT natural: área de cada rejilla (entrada y salida)
    heat_w: Optional[float] = None
    how: str = ""                     # cómo sale, en una línea
    sources: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    cte: str = ""                     # criterio principal del CTE para este local
    fire: Optional["FireRisk"] = None
    supply_m3h: Optional[float] = None  # impulsión mecánica (recuperador o impulsor): igual a la extracción
    recovery: bool = True             # la impulsión y la extracción van por un recuperador
    people: int = 0

    @property
    def status(self) -> str:
        return "PENDIENTE" if self.q_m3h is None and self.grille_m2 is None else "OK"


@dataclass
class FireRisk:
    """Clasificación del local según el CTE DB-SI, SI 1, tabla 2.1, y lo que exige su tabla 2.2."""
    level: str                        # "" (no es de riesgo especial) | bajo | medio | alto | PENDIENTE
    why: str
    walls: str = ""                   # EI de paredes y techos (tabla 2.2)
    doors: str = ""
    vestibule: bool = False
    ei_min: int = 0                   # minutos del EI de las paredes: la compuerta o el conducto que las cruza

    @property
    def special(self) -> bool:
        return self.level in ("bajo", "medio", "alto")


#: DB-SI tabla 2.2: nivel → (EI paredes y techos, puertas, vestíbulo de independencia)
SI_T22 = {"bajo": (90, "EI2 45-C5", False), "medio": (120, "2 × EI2 30-C5", True),
          "alto": (180, "2 × EI2 45-C5", True)}


def _by(x: float, limits, unit: str, what: str):
    """Nivel según umbrales (bajo_desde, medio_desde, alto_desde) con «mayor que»."""
    lo, mid, hi = limits
    if x > hi:
        return "alto", f"{what} {x:g} {unit} > {hi:g}"
    if x > mid:
        return "medio", f"{what} {x:g} {unit}: {mid:g} < · ≤ {hi:g}"
    if x > lo:
        return "bajo", f"{what} {x:g} {unit}: {lo:g} < · ≤ {mid:g}"
    return "", f"{what} {x:g} {unit} ≤ {lo:g}: no es local de riesgo especial"


def fire_risk(r: Room) -> FireRisk:
    """Riesgo especial del local según el CTE DB-SI, SI 1, tabla 2.1 (edificio de viviendas)."""
    k = r.kind
    if k == "basuras":
        if r.area <= 0:
            return FireRisk("PENDIENTE", "falta la superficie del almacén")
        lv, why = _by(r.area, (5, 15, 30), "m²", "almacén de residuos de")
    elif k == "trasteros":
        if r.area <= 0:
            return FireRisk("PENDIENTE", "falta la superficie de los trasteros")
        lv, why = _by(r.area, (50, 100, 500), "m²", "trasteros de")
    elif k == "ct":
        if r.trafo_kind == "seco":
            lv, why = "bajo", "centro de transformación con aparatos secos o punto de inflamación > 300 °C: en todo caso"
        elif r.kva <= 0:
            return FireRisk("PENDIENTE", "falta la potencia del transformador")
        else:
            tot = r.kva * max(r.n_trafos, 1)
            a = _by(tot, (0, 2520, 4000), "kVA", "potencia total")
            b = _by(r.kva, (0, 630, 1000), "kVA", "por transformador")
            order = ["bajo", "medio", "alto"]
            lv = max(a[0] or "bajo", b[0] or "bajo", key=order.index)
            why = f"centro de transformación en aceite (punto de inflamación ≤ 300 °C): {a[1]}; {b[1]}"
    elif k in ("cgbt", "contadores"):
        lv, why = "bajo", "local de contadores de electricidad y de cuadros generales de distribución: en todo caso"
    elif k == "grupo":
        lv, why = "bajo", "grupo electrógeno: en todo caso"
    elif k == "riti":
        lv, why = "", "los recintos de telecomunicaciones no figuran en la tabla 2.1"
    elif k == "bombas":
        lv, why = "", "la sala de bombas no figura en la tabla 2.1 (su sector y protección: UNE 23500)"
    elif k == "acs":
        if r.power_kw <= 0:
            return FireRisk("PENDIENTE", "falta la potencia térmica de la producción de ACS (kW)")
        if r.power_kw > SALA_MAQ_KW:
            lv, why = "bajo", (f"sala de máquinas de instalaciones térmicas ({r.power_kw:g} kW > 70, RITE): "
                               "«en todo caso» (VERIFICAR la fila con producción solo de ACS)")
        else:
            lv, why = "", f"{r.power_kw:g} kW ≤ 70: no es sala de máquinas (RITE IT 1.3.4.1.2) ni riesgo especial"
    elif k in ("reuniones", "gimnasio", "presion_af"):
        lv, why = "", "no figura en la tabla 2.1"
    elif k in ("escalera_protegida", "vestibulo"):
        lv, why = "", "recinto protegido de evacuación (no es local de riesgo especial)"
    else:
        lv, why = "", "sin clasificar: compruébalo con la tabla 2.1 (p. ej. salas de climatización: en todo caso)"
    f = FireRisk(lv, why)
    if lv in SI_T22:
        ei, f.doors, f.vestibule = SI_T22[lv]
        f.walls, f.ei_min = f"EI {ei}", ei
    return f


def requirement(r: Room) -> Need:
    """Caudal (o área de rejilla) que exige el local ``r`` y de dónde sale."""
    n = Need()
    name, crit, dt0, src = TYPES.get(r.kind, TYPES["generico"])
    if r.kind == "basuras":
        n.cte = "CTE DB-HS 3: tabla 2.2 (10 l/s·m²), 3.1.2 y 3.2.1.4"
    elif r.kind == "trasteros":
        n.cte = "CTE DB-HS 3: tabla 2.2 (0,7 l/s·m²) y 3.1.3"
    else:
        n.cte = SRC_HS31
    n.fire = fire_risk(r)
    if r.kind in ("escalera_protegida", "vestibulo"):      # sin caudal: protección frente al humo (DB-SI)
        from .zonas_hs3 import SRC_ESC, smoke_need_text, smoke_section_cm2
        n.cte = SRC_ESC
        n.how = smoke_need_text(r.smoke_mode, r.smoke_volume())
        if r.smoke_mode == "conductos" and r.smoke_volume() > 0:
            n.adm_cm2 = smoke_section_cm2(r.smoke_volume())
        n.sources.append(SRC_ESC)
        return n
    if n.fire.special:
        n.notes.append(f"Riesgo especial {n.fire.level} ({SRC_SI}): paredes y techos {n.fire.walls}, puertas "
                       f"{n.fire.doors}; cada conducto que las cruce lleva compuerta cortafuegos EI {n.fire.ei_min} "
                       f"(i↔o) o es EI {n.fire.ei_min} (i↔o) (SI 1, 3); la ventilación se resuelve compatible con "
                       "esa compartimentación")
    dt = r.dt or dt0 or 10.0
    vol = r.area * r.height
    if r.kind in RATE_LS_M2 or (r.kind == "generico" and r.rate > 0):
        rate = r.rate or RATE_LS_M2.get(r.kind, 0.0)
        if r.area <= 0:
            n.notes.append("Falta el área del local: dibuja su contorno")
            return n
        qls = rate * r.area
        n.q_m3h = qls * 3.6
        n.how = f"{rate:g} l/s·m² × {r.area:.1f} m² = {qls:.0f} l/s"
        n.sources.append(SRC_T22 if r.kind in RATE_LS_M2 else "criterio del proyectista")
        if r.kind == "basuras":
            n.sources.append(SRC_RES)
            n.notes.append("Conducto de extracción exclusivo del almacén (3.1.2) y expulsión en cubierta a 3 m de "
                           "tomas, ventanas y terrazas (3.2.1.4)")
        if r.kind == "trasteros":
            n.sources.append(SRC_TRA)
            n.notes.append("Extracción en la zona común y aberturas de paso de cada trastero separadas 1,5 m en "
                           "vertical; en natural, ningún punto a más de 15 m de la abertura mixta (3.1.3)")
    elif r.kind in OCCUPANCY:
        ida, lsp, m2p, use = OCCUPANCY[r.kind]
        if r.people > 0:
            pers, occ = r.people, f"{r.people} personas (dato del proyecto)"
        elif r.area > 0:
            pers = max(1, math.ceil(r.area / m2p - 1e-9))
            occ = f"{pers} personas ({r.area:.1f} m² / {m2p:g} m²/persona, {use})"
            n.sources.append(SRC_OCC)
            n.notes.append("Ocupación de evacuación del DB-SI (la máxima): si el proyecto fija otra, escríbela en "
                           "«Personas»")
        else:
            n.notes.append("Falta el área del local o su ocupación (personas)")
            return n
        n.people = pers
        n.q_m3h = n.supply_m3h = pers * lsp * 3.6
        n.how = f"IDA {ida}: {lsp:g} l/s·persona × {occ} = {pers * lsp:.0f} l/s"
        n.sources.insert(0, SRC_IDA)
        n.cte = "CTE DB-HS 3, 1.1: fuera de su tabla 2.2; RITE IT 1.1.4.2 (calidad del aire interior)"
        n.recovery = r.recovery
        if r.recovery and n.q_m3h > RECOVERY_Q:
            n.notes.append(f"Expulsa {n.q_m3h:.0f} m³/h > 1008 m³/h (0,28 m³/s): recuperador de calor obligatorio "
                           "(RITE IT 1.2.4.5.2) con eficiencia térmica ≥ 73 % (Reglamento (UE) 1253/2014)")
        elif r.recovery:
            n.notes.append(f"Expulsa {n.q_m3h:.0f} m³/h ≤ 1008 m³/h: el RITE no obliga a recuperar; con recuperador, "
                           "eficiencia térmica ≥ 73 % (Reglamento (UE) 1253/2014)")
        elif n.q_m3h > RECOVERY_Q:
            n.notes.append(f"Sin recuperador: expulsa {n.q_m3h:.0f} m³/h > 1008 m³/h (0,28 m³/s) y el RITE obliga a "
                           "recuperar el calor (IT 1.2.4.5.2): baja la ocupación o pon recuperador")
        else:
            n.notes.append(f"Sin recuperador: expulsa {n.q_m3h:.0f} m³/h ≤ 1008 m³/h (0,28 m³/s), el RITE no obliga "
                           "a recuperar el calor (IT 1.2.4.5.2)")
        n.sources.append(SRC_REC)
        n.notes.append(("Impulsión y extracción mecánicas equilibradas (recuperador)" if r.recovery else
                        "Impulsión y extracción mecánicas equilibradas (impulsor y extractor)")
                       + "; filtros según IT 1.1.4.2.4 (ODA del emplazamiento e IDA del local)")
        return n
    elif r.kind == "presion_af" and r.heat_w <= 0 and r.power_kw > 0:
        heat = r.power_kw * 1000.0 * MOTOR_LOSS
        q_heat = heat_flow_m3h(heat, dt)
        q_ach = ACH["presion_af"] * vol
        n.heat_w = heat
        n.q_m3h = max(q_heat, q_ach)
        n.how = (f"bombas {r.power_kw:g} kW × {MOTOR_LOSS:.0%} de pérdidas = {heat:.0f} W a ΔT {dt:g} K = "
                 f"{q_heat:.0f} m³/h" + (f"; mínimo 2 ren/h × {vol:.1f} m³ = {q_ach:.0f} m³/h" if q_ach > q_heat else ""))
        n.sources += [SRC_HS4, SRC_HEAT]
        n.notes.append("Calor estimado con el 10 % de la potencia de las bombas (criterio RedAire): pon el calor de "
                       "la ficha en «Calor (W)» si lo tienes")
    elif r.kind == "ct":
        if r.kva <= 0:
            n.notes.append("Falta la potencia del transformador (kVA)")
            return n
        p0, pk, s = trafo_losses(r.kva, r.trafo_kind, r.tier)
        p = (p0 + pk) * max(r.n_trafos, 1)
        if r.losses_kw > 0:                                # pérdidas que da la norma de la compañía (y cuadro BT)
            p, s = r.losses_kw * 1000.0, f"pérdidas de la compañía: {r.losses_kw:g} kW (dato del proyecto)"
        n.heat_w = p
        n.sources += [s, SRC_RAT]
        comp = CT_COMPANY.get(r.company)
        if comp:
            n.sources.append(comp[0])
            if comp[1] and not r.natural:
                n.notes.append(f"{r.company} pide ventilación natural en el CT en edificio: marca «Natural»")
        if r.natural:
            a = ct_natural_area(p / 1000, r.h_grilles, dt, r.k_grille)
            n.grille_m2 = a
            n.how = (f"{max(r.n_trafos, 1)} × {r.kva:g} kVA {r.trafo_kind}: {p / 1000:.2f} kW → rejilla de entrada y "
                     f"de salida de {a:.2f} m² libres cada una (h {r.h_grilles:g} m, ΔT {dt:g} K, K {r.k_grille:g})")
            n.sources.append(SRC_CT_NAT)
            n.notes.append("Entrada abajo y salida arriba, en lados opuestos si se puede; la salida puede ser hasta "
                           "un 10 % mayor que la entrada")
            return n
        n.q_m3h = heat_flow_m3h(p, dt)
        n.how = (f"{max(r.n_trafos, 1)} × {r.kva:g} kVA {r.trafo_kind}: P0 + Pk = {p:.0f} W, ΔT {dt:g} K → "
                 f"{n.q_m3h:.0f} m³/h")
        n.sources.append(SRC_HEAT)
    elif crit == "calor" or (r.kind == "generico" and r.heat_w > 0):
        extra = r.air_m3h if r.kind == "bombas" else 0.0
        if r.heat_w <= 0 and extra <= 0 and r.kind in ("presion_af", "acs") and vol > 0:
            n.q_m3h = ACH[r.kind] * vol
            n.how = f"sin calor de los equipos: 2 ren/h × {vol:.1f} m³ (criterio RedAire)"
            n.sources.append(src)
            n.notes.append("Pon el calor que disipan los equipos (W, de su ficha)"
                           + (" o la potencia de las bombas (kW)" if r.kind == "presion_af" else ""))
        elif r.heat_w <= 0 and extra <= 0:
            if r.kind == "cgbt" and vol > 0:
                n.q_m3h = 2.0 * vol
                n.how = f"sin calor de los cuadros: 2 ren/h × {vol:.1f} m³ (criterio RedAire, VERIFICAR)"
                n.sources.append(SRC_BT16)
                n.notes.append("Pon el calor que disipan los cuadros (W, de su fabricante) para calcularlo bien")
                return n
            n.notes.append("Falta el calor a disipar (W) del fabricante" + (" y el aire de combustión" if extra == 0
                                                                           and r.kind != "cgbt" else ""))
            return n
        q_heat = heat_flow_m3h(r.heat_w, dt)
        n.heat_w = r.heat_w
        n.q_m3h = q_heat + extra
        n.how = (f"{r.heat_w:.0f} W con ΔT {dt:g} K = {q_heat:.0f} m³/h"
                 + (f" + aire de combustión/refrigeración {extra:.0f} m³/h" if extra > 0 else ""))
        n.sources += [src, SRC_HEAT]
        if r.kind in ("presion_af", "acs") and ACH[r.kind] * vol > n.q_m3h:
            n.q_m3h = ACH[r.kind] * vol
            n.how += f"; mínimo 2 ren/h × {vol:.1f} m³ = {n.q_m3h:.0f} m³/h (criterio RedAire)"
        if r.kind == "bombas":
            n.notes.append("ΔT = 40 °C (máximo de la sala) − temperatura exterior de proyecto en verano: VERIFICAR; "
                           "con motor diésel suma el aire de combustión y del radiador")
    elif r.kind == "grupo":
        cool = r.air_m3h if r.air_m3h > 0 else (heat_flow_m3h(r.heat_w, dt) if r.heat_w > 0 else 0.0)
        if cool <= 0 or r.comb_m3h <= 0:
            n.notes.append("Faltan datos de la ficha del grupo: " + " y ".join(
                x for x, ok in (("aire del radiador (m³/h) o calor irradiado (W)", cool > 0),
                                ("aire de combustión (m³/h)", r.comb_m3h > 0)) if not ok))
            return n
        n.q_m3h = cool + r.comb_m3h
        n.heat_w = r.heat_w or None
        n.how = ((f"radiador {r.air_m3h:.0f} m³/h" if r.air_m3h > 0 else
                  f"calor irradiado {r.heat_w:.0f} W a ΔT {dt:g} K = {cool:.0f} m³/h")
                 + f" + combustión {r.comb_m3h:.0f} m³/h = {n.q_m3h:.0f} m³/h de entrada de aire")
        n.sources.append(SRC_FAB)
        n.notes.append("Grupo: el aire del radiador sale conducido al exterior por su propio hueco (marco con lona y "
                       "rejilla, sección de la ficha) y los gases de escape por su chimenea, aparte de la "
                       "ventilación; la entrada de aire, abajo y en el lado opuesto al radiador")
    else:                                                  # renovaciones por hora
        ach = r.ach or ACH.get(r.kind, 2.0)
        if vol <= 0:
            n.notes.append("Falta el volumen del local: dibuja su contorno y pon su altura")
            return n
        n.q_m3h = ach * vol
        n.how = f"{ach:g} ren/h × {vol:.1f} m³ = {n.q_m3h:.0f} m³/h"
        n.sources.append(src)
    if r.kind == "acs":
        if r.power_kw > SALA_MAQ_KW:
            n.notes.append(f"Sala de máquinas ({SRC_SM}): orificios de ventilación a ≥ 50 cm de huecos practicables y "
                           "rejillas de otros locales, protegidos (IT 1.3.4.1.2.7, 1.5)")
            n.sources.append(SRC_SM_VENT)
            q_rite = 1.8 * r.power_kw + 10.0 * r.area
            if not r.natural and n.q_m3h is not None and q_rite > n.q_m3h:
                n.q_m3h = q_rite
                n.how += (f"; mínimo de sala de máquinas 1,8·PN + 10·A = 1,8 × {r.power_kw:g} + 10 × {r.area:.1f} = "
                          f"{q_rite:.0f} m³/h (RITE IT 1.3.4.1.2.7, 4.1)")
        else:
            n.notes.append("Potencia ≤ 70 kW o sin dato: no es sala de máquinas del RITE")
    if n.q_m3h is not None:
        n.adm_cm2 = 4.0 * n.q_m3h / 3.6
        n.sources.append(SRC_T41)
        if r.natural and r.kind != "ct":
            n.notes.append("Ventilación natural: aberturas mixtas de 8·q cm² en dos lados opuestos o admisión y "
                           "extracción al exterior separadas 1,5 m en vertical (HS 3, 3.1.2 y tabla 4.1)")
            n.adm_cm2 = 8.0 * n.q_m3h / 3.6
    return n


@dataclass
class Check:
    """Comprobación de un local con lo dibujado."""
    room: str
    kind: str
    need: Need
    q_ext: float = 0.0                # m³/h de las rejillas o bocas de extracción del local
    adm_cm2: float = 0.0              # cm² efectivos de las rejillas de admisión del local
    items: List[tuple] = field(default_factory=list)    # (qué, CUMPLE/NO CUMPLE/PENDIENTE, detalle, fuente)
    need_area: float = 0.0            # superficie útil usada (m²)

    @property
    def status(self) -> str:
        st = [i[1] for i in self.items if i[1] != "NOTA"]
        if "NO CUMPLE" in st:
            return "NO CUMPLE"
        return "PENDIENTE" if "PENDIENTE" in st or not st else "CUMPLE"


def _fire_noise(c: Check, crossings: Optional[int], dampers: int, has_fan: bool) -> None:
    """Partidas del DB-SI (compartimentación) y del DB-HR (ruido del equipo) del local."""
    f = c.need.fire
    if f is not None and f.special:
        if crossings is None:
            c.items.append(("Paso de conductos por paredes EI", "NOTA",
                            f"riesgo especial {f.level}: cada conducto que cruce las paredes {f.walls} lleva compuerta "
                            f"cortafuegos EI {f.ei_min} (i↔o) o es EI {f.ei_min} (i↔o)", SRC_SI3))
        elif crossings > dampers:
            c.items.append(("Paso de conductos por paredes EI", "NO CUMPLE",
                            f"{crossings} paso(s) por las paredes {f.walls} y {dampers} compuerta(s) EI {f.ei_min}",
                            SRC_SI3))
        else:
            c.items.append(("Paso de conductos por paredes EI", "CUMPLE",
                            f"{crossings} paso(s) con compuerta EI {f.ei_min} (i↔o)", SRC_SI3))
    elif f is not None and f.level == "PENDIENTE":
        c.items.append(("Riesgo especial (DB-SI)", "PENDIENTE", f.why, SRC_SI))
    if has_fan:
        c.items.append(("Ruido del extractor", "NOTA",
                        "el recinto donde va el extractor es recinto de instalaciones: DnT,A ≥ 55 dBA con los "
                        "recintos protegidos colindantes y nivel de inmisión en los vecinos; compruébalo con «Ruido»", SRC_HR))


def check(name: str, r: Room, q_ext: float, adm_cm2: float, shared_duct: bool = False,
          n_ext: int = 0, n_adm: int = 0, crossings: Optional[int] = None, dampers: int = 0,
          has_fan: bool = False, q_sup: float = 0.0, n_sup: int = 0) -> Check:
    """Compara lo exigido con lo dibujado: caudal de extracción, área de admisión, en basuras el conducto propio, y
    la compartimentación (DB-SI) y el ruido (DB-HR). Las partidas «NOTA» informan y no cambian el resultado."""
    nd = requirement(r)
    c = Check(name, r.kind, nd, q_ext, adm_cm2, need_area=r.area)
    c.items.append(("Criterio principal", "NOTA", nd.cte, "CTE"))
    f = nd.fire
    if f is not None and f.level != "PENDIENTE":
        c.items.append(("Riesgo especial (DB-SI)", "NOTA",
                        f"{f.why}" + (f" → {f.level}: paredes y techos {f.walls}, puertas {f.doors}"
                                      + (", vestíbulo de independencia" if f.vestibule else "") if f.special else ""),
                        SRC_SI))
    if r.kind in ("escalera_protegida", "vestibulo"):      # partidas de humo: gui/zonas.py (zonas_hs3.smoke)
        return c
    if nd.grille_m2 is not None:                           # CT natural: dos rejillas
        have = adm_cm2 / 1e4
        ok = n_adm >= 1 and have >= nd.grille_m2 - 1e-9
        c.items.append(("Rejillas de ventilación natural", "CUMPLE" if ok else ("PENDIENTE" if n_adm == 0 else "NO CUMPLE"),
                        f"{have:.2f} m² frente a {nd.grille_m2:.2f} m² exigidos" if n_adm else
                        f"pon las rejillas de entrada y salida ({nd.grille_m2:.2f} m² libres cada una)", nd.sources[-1]))
        _fire_noise(c, crossings, dampers, False)
        return c
    if nd.q_m3h is None:
        c.items.append(("Caudal exigido", "PENDIENTE", "; ".join(nd.notes) or "faltan datos",
                        nd.sources[0] if nd.sources else ""))
        _fire_noise(c, crossings, dampers, has_fan)
        return c
    if not r.natural:
        if n_ext == 0:
            c.items.append(("Extracción", "PENDIENTE", f"pon rejillas o bocas de extracción ({nd.q_m3h:.0f} m³/h)",
                            nd.sources[0]))
        else:
            ok = q_ext >= nd.q_m3h * 0.999
            c.items.append(("Extracción", "CUMPLE" if ok else "NO CUMPLE",
                            f"{q_ext:.0f} m³/h frente a {nd.q_m3h:.0f} m³/h ({nd.how})", nd.sources[0]))
    if nd.supply_m3h is not None:                          # recuperador o impulsor: impulsión mecánica
        what = "Impulsión (recuperador)" if nd.recovery else "Impulsión (impulsor)"
        if n_sup == 0:
            c.items.append((what, "PENDIENTE",
                            f"pon las rejillas o difusores de impulsión ({nd.supply_m3h:.0f} m³/h)", SRC_IDA))
        else:
            ok = q_sup >= nd.supply_m3h * 0.999
            c.items.append((what, "CUMPLE" if ok else "NO CUMPLE",
                            f"{q_sup:.0f} m³/h frente a {nd.supply_m3h:.0f} m³/h ({nd.how})", SRC_IDA))
        rec_note = next(x for x in nd.notes if "recuper" in x)
        must = nd.q_m3h > RECOVERY_Q
        c.items.append(("Recuperador de calor", "NO CUMPLE" if must and not nd.recovery else "NOTA", rec_note,
                        SRC_REC))
    elif n_adm == 0:
        c.items.append(("Admisión de aire", "PENDIENTE",
                        f"pon rejillas de aporte con {nd.adm_cm2:.0f} cm² efectivos", SRC_T41))
    else:
        ok = adm_cm2 >= nd.adm_cm2 * 0.999
        c.items.append(("Admisión de aire", "CUMPLE" if ok else "NO CUMPLE",
                        f"{adm_cm2:.0f} cm² frente a {nd.adm_cm2:.0f} cm²", SRC_T41))
    if r.kind == "basuras" and not r.natural:
        c.items.append(("Conducto de extracción exclusivo", "NO CUMPLE" if shared_duct else "CUMPLE",
                        "la red del almacén da servicio a otros locales" if shared_duct else
                        "la red solo da servicio al almacén", "CTE DB-HS 3, 3.1.2"))
    _fire_noise(c, crossings, dampers, has_fan and not r.natural)
    return c


def contour_warnings(pts) -> List[str]:
    """Avisos del contorno dibujado [(x, y)] en mm: lados que se cruzan, local diminuto o muy estrecho."""
    out: List[str] = []
    n = len(pts)
    if n < 3:
        return ["Faltan esquinas: hacen falta al menos 3"]

    def cross(a, b, c, d):
        def o(p, q, r):
            return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if cross(pts[i], pts[(i + 1) % n], pts[j], pts[(j + 1) % n]):
                out.append(f"El contorno se cruza (lados {i + 1} y {j + 1}): el área no vale; repasa las esquinas")
                break
        if out:
            break
    area = abs(sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))) / 2e6
    per = sum(math.hypot(pts[(i + 1) % n][0] - pts[i][0], pts[(i + 1) % n][1] - pts[i][1]) for i in range(n)) / 1e3
    if area < 1.0:
        out.append(f"Local de {area:.2f} m²: ¿está dibujado en mm sobre el DXF a escala?")
    elif per > 0 and area / per < 0.25:
        out.append(f"Local muy estrecho ({area:.1f} m² con {per:.1f} m de perímetro): ¿has seguido la cara de "
                   "un solo muro?")
    return out


def quick_flows(area_m2: float) -> str:
    """Caudal orientativo mientras se dibuja (antes de elegir el tipo)."""
    return (f"basuras {RATE_LS_M2['basuras'] * area_m2 * 3.6:.0f} m³/h · trasteros "
            f"{RATE_LS_M2['trasteros'] * area_m2 * 3.6:.0f} m³/h (HS 3 tabla 2.2)")


# ------------------------------------------------------------------ rejillas de ventilación natural superior e inferior
#: KOOLAIR serie V, V60: rejilla intumescente EI 120 para hueco de muro (o puerta) de un local de riesgo especial
V60 = "KOOLAIR V60 (intumescente EI 120)"
V60_FREE = 0.60                     # «área libre aproximada del 60 %» (catálogo KOOLAIR serie V, CES-V-0421-00)
V60_STEP, V60_MIN, V60_MAX = 50, 100, 600
V60_GAP = 200                       # mm entre rejillas contiguas (catálogo: «separación de 200 mm»)
V60_EI = 120
SRC_V60 = ("KOOLAIR, catálogo serie V (CES-V-0421-00): V60 EI 120 (V40 EI 60, V50 EI 90), L y H de 100 a 600 mm "
           "en pasos de 50, área libre aproximada del 60 %, 200 mm entre rejillas, ensayo EN 1364-5")


def v60_select(need_cm2: float):
    """(n.º de rejillas, L, H, área libre de cada una en cm²) de la V60 más pequeña que da ``need_cm2`` (si no
    cabe en una de 600x600, varias iguales). L ≥ H y lo más cuadrada posible a igual área."""
    if need_cm2 <= 0:
        return None
    sizes = [(L, H) for L in range(V60_MIN, V60_MAX + 1, V60_STEP) for H in range(V60_MIN, L + 1, V60_STEP)]
    sizes.sort(key=lambda s: (s[0] * s[1], s[0] - s[1]))
    n = 1
    while True:
        each = need_cm2 / n
        for L, H in sizes:
            ak = V60_FREE * L * H / 100.0
            if ak >= each - 1e-9:
                return n, L, H, ak
        n += 1


#: rejillas para ventilar un local por su muro: V60 (pared interior EI), 210-TA (toma en fachada), 25-H (rejilla
#: exterior de lamas a 45°, opción -MI con malla antiinsectos)
TA210, H25, H25MI = "KOOLAIR 210-TA", "KOOLAIR 25-H", "KOOLAIR 25-H-MI"
WALL_GRILLES = (V60, TA210, H25, H25MI)


def h25_sizes(model: str = H25):
    """[(medida, Ak cm²)] de la KOOLAIR 25-H: área efectiva Ak = Q/Vk de su tabla de selección (media de sus 3
    puntos), de menor a mayor."""
    from .terminals import catalogs
    out = []
    for g in catalogs()[model]["groups"]:
        ak = sum(q / 3600 / v for q, v in zip(g["q"], g["vk"])) / len(g["q"]) * 1e4
        out += [(s, ak) for s in g["sizes"]]
    return sorted(out, key=lambda x: (x[1], x[0]))


def ta210_sizes():
    """[(medida, Af cm²)] de la KOOLAIR 210-TA (área frontal de su ficha), de menor a mayor."""
    from .terminals import catalogs, louver_area
    c = catalogs()[TA210]
    out = [(f"{L}x{H}", louver_area(f"{L}x{H}") * 1e4) for L in c["L"] for H in c["H"] if H <= L]
    return sorted(out, key=lambda x: (x[1], x[0]))


def grille_select(model: str, need_cm2: float):
    """(n.º, medida «LxH», cm² de cada una) de la rejilla ``model`` más pequeña que da ``need_cm2`` (varias iguales si
    no cabe en la mayor). None si need ≤ 0."""
    if need_cm2 <= 0:
        return None
    if model == V60:
        n, L_, H_, ak = v60_select(need_cm2)
        return n, f"{L_}x{H_}", ak
    sizes = h25_sizes(model) if model in (H25, H25MI) else ta210_sizes()
    n = 1
    while True:
        for s, a in sizes:
            if a >= need_cm2 / n - 1e-9:
                return n, s, a
        n += 1


def natural_openings_need(r: Room):
    """Ventilación natural del local por dos huecos, inferior (entrada) y superior (salida): (cm² de cada uno,
    cómo sale, fuente). None si el local no es natural o faltan datos."""
    if r.kind in ("escalera_protegida", "vestibulo"):              # rejillas = sección del conducto (DB-SI)
        if r.smoke_mode != "conductos" or r.smoke_volume() <= 0:
            return None
        from .zonas_hs3 import SRC_ESC, smoke_section_cm2
        s = smoke_section_cm2(r.smoke_volume())
        return (s, f"rejillas con la sección del conducto: 50 cm²/m³ × {r.smoke_volume():.1f} m³ = {s:.0f} cm²; "
                "entrada con su parte alta a < 1 m, salida enfrentada con su parte baja a > 1,80 m", SRC_ESC)
    if not r.natural:
        return None
    nd = requirement(r)
    if nd.grille_m2 is not None:                                    # CT: fórmula de las envolventes
        return nd.grille_m2 * 1e4, f"Sr = P/(0,24·K·√(h·ΔT³)) = {nd.grille_m2:.3f} m² libres en cada una", SRC_CT_NAT
    if nd.q_m3h is None:
        return None
    qls = nd.q_m3h / 3.6
    if r.kind == "acs" and r.power_kw > SALA_MAQ_KW:
        a = 5.0 * r.power_kw
        return (max(a / 2.0, 4.0 * qls), f"sala de máquinas: 5 cm²/kW × {r.power_kw:g} kW = {a:.0f} cm² en total, "
                "repartidos abajo y arriba en paredes opuestas (no menos de 4·q en cada una)", SRC_SM_VENT)
    if r.kind in RATE_LS_M2:
        return (4.0 * qls, f"admisión abajo y extracción arriba separadas ≥ 1,5 m: 4·q = 4 × {qls:.0f} l/s cada una",
                "CTE DB-HS 3, 3.1.2 / 3.1.3 y tabla 4.1")
    return (4.0 * qls, f"4·q = 4 × {qls:.0f} l/s en cada hueco (criterio de la tabla 4.1 del HS 3, VERIFICAR con el "
            "reglamento del local)", "CTE DB-HS 3, tabla 4.1 (por analogía; criterio RedAire)")


def natural_grilles_text(r: Room) -> str:
    """«inferior y superior: V60 LxH (Ak cm²)» para el cuadro y el informe; "" si no aplica."""
    nn = natural_openings_need(r)
    if nn is None:
        return ""
    need, _how, _src = nn
    n, L, H, ak = v60_select(need)
    txt = f"inferior y superior: {n} × V60 {L}x{H} ({ak:.0f} cm² libres c/u; exigido {need:.0f} cm²)"
    if n > 1:
        txt += f", a {V60_GAP} mm entre ellas"
    f = fire_risk(r)
    if f.special and f.ei_min > V60_EI:
        txt += f"; la pared pide EI {f.ei_min} y la V60 es EI 120: no vale, ventila con compuerta cortafuegos"
    return txt


def wall_thickness(a, b, inside, click, segments, min_mm: float = 40.0, max_mm: float = 400.0) -> Optional[float]:
    """Espesor del muro del lado a-b del local (cara interior): la línea del DXF paralela a ese lado, por fuera
    (lejos de ``inside``) y a menos de ``max_mm``, que pasa a la altura del clic. ``segments`` = [((x, y), (x, y))]
    en mm. None si no hay ninguna (la rejilla se queda en la cara interior)."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(ux, uy)
    if ln <= 0:
        return None
    ux, uy = ux / ln, uy / ln
    nx, ny = -uy, ux
    if (inside[0] - a[0]) * nx + (inside[1] - a[1]) * ny > 0:      # normal hacia fuera del local
        nx, ny = -nx, -ny
    tc = (click[0] - a[0]) * ux + (click[1] - a[1]) * uy
    best = None
    for p, q in segments:
        dx, dy = q[0] - p[0], q[1] - p[1]
        sl = math.hypot(dx, dy)
        if sl < 50.0 or abs(dx / sl * uy - dy / sl * ux) > 0.05:      # no paralela (±3°)
            continue
        d1 = (p[0] - a[0]) * nx + (p[1] - a[1]) * ny
        d2 = (q[0] - a[0]) * nx + (q[1] - a[1]) * ny
        if abs(d1 - d2) > 10.0 or not (min_mm <= (d1 + d2) / 2 <= max_mm):
            continue
        t1 = (p[0] - a[0]) * ux + (p[1] - a[1]) * uy
        t2 = (q[0] - a[0]) * ux + (q[1] - a[1]) * uy
        if min(t1, t2) - 50.0 <= tc <= max(t1, t2) + 50.0:
            d = (d1 + d2) / 2
            best = d if best is None or d < best else best
    return best


def v60_need(r: Room) -> Dict[str, float]:
    """cm² que tiene que dar cada hueco con V60: natural → inferior y superior; con extractor → solo la admisión
    abajo (4·q, tabla 4.1). {} si faltan datos."""
    nn = natural_openings_need(r)
    if nn is not None:
        return {"inferior": nn[0], "superior": nn[0]}
    if r.natural:
        return {}
    nd = requirement(r)
    return {"inferior": nd.adm_cm2} if nd.adm_cm2 else {}


# ------------------------------------------------------------------ extractor propuesto para un local
FAN_ORDER = {
    "ct": ["S&P IRB", "S&P IRT", "S&P CHAT"],
    "grupo": ["S&P CHAT", "S&P CHGT"],
}
FAN_ORDER_DEFAULT = ["S&P TD-SILENT ECOWATT", "S&P TD EVO ECOWATT", "S&P CVAB ECOWATT", "S&P IRB", "S&P CHAT"]
FAN_DP_GUESS = 150.0     # Pa: presión supuesta antes de dibujar la red, solo para proponer la serie (criterio RedAire)


def suggest_fan(kind: str, q_m3h: float):
    """(serie, modelo, texto) del extractor que RedAire propone para el local: la primera serie de su lista que
    tiene un modelo que da q a FAN_DP_GUESS Pa. El modelo definitivo lo elige el cálculo con la red dibujada."""
    from . import equipment as eq
    fams = eq.fan_families("ventilador")
    order = [f for f in FAN_ORDER.get(kind, FAN_ORDER_DEFAULT) if f in fams]
    for fam in order:
        fs = eq.check_fan(fam, None, None, max(q_m3h, 1.0), FAN_DP_GUESS)
        if fs.status == "CUMPLE":
            return fam, fs.model, (f"{fam}: {fs.model} da {q_m3h:.0f} m³/h a {FAN_DP_GUESS:.0f} Pa supuestos "
                                   "(criterio RedAire, antes de dibujar la red); con la red calculada RedAire elige "
                                   "el modelo que cumple")
    fam = order[-1] if order else (fams[0] if fams else "")
    return fam, None, f"Ninguna serie propuesta da {q_m3h:.0f} m³/h a {FAN_DP_GUESS:.0f} Pa: elige otra"

