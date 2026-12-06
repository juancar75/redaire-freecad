# SPDX-License-Identifier: GPL-3.0-or-later
"""Nivel de presión sonora en un local y en un punto exterior, y sus límites legales.

Sin FreeCAD. Fórmulas clásicas (sin norma con derechos):

* **Local** (campo directo + reverberado, teoría de Sabine): por banda
  Lp = Lw + 10·lg( Q/(4·π·r²) + 4/R ),  R = A/(1 − ᾱ),  A = 0,161·V/T,  ᾱ = A/S,
  con Q la directividad de la boca (2 en el techo, 4 en el encuentro techo-pared), r la distancia al oyente
  y T el tiempo de reverberación del local. S se estima del área y la altura del local.
* **Exterior** (divergencia geométrica, ISO 9613-2: A_div = 20·lg r + 11): Lp = Lw − 20·lg r − 11 + D_c,
  con D_c = 3 dB en el suelo o en una cubierta (semiespacio), 6 dB en una fachada y 9 dB en un rincón.
  No se descuentan la absorción del aire, el suelo ni las pantallas (del lado de la seguridad).

Límites: Real Decreto 1367/2007 (Ley del Ruido), al que remite el CTE DB-HR para el ruido de las
instalaciones: anexo III, tabla B1 (actividades, al exterior, por tipo de área acústica) y tabla B2 (ruido
transmitido a locales colindantes); anexo II, tabla B (objetivos de calidad en el interior, todas las fuentes).
Los valores LK llevan correcciones por tonos, impulsos y bajas frecuencias (anexo IV) que aquí no se aplican:
el margen se da sin ellas (VERIFICAR con la medición).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .fan_sound import A_WEIGHT, BANDS, total

SRC_RD = "RD 1367/2007"
PERIODS = ("dia", "tarde", "noche")
PERIOD_LABELS = {"dia": "día (7-19 h)", "tarde": "tarde (19-23 h)", "noche": "noche (23-7 h)"}

#: anexo III, tabla B1: área acústica → (LK,d, LK,e, LK,n) dBA
EXTERIOR_B1: Dict[str, Tuple[int, int, int]] = {
    "e: sanitario, docente y cultural": (50, 50, 40),
    "a: residencial": (55, 55, 45),
    "d: terciario": (60, 60, 50),
    "c: recreativo y de espectáculos": (63, 63, 53),
    "b: industrial": (65, 65, 55),
}
#: anexo III, tabla B2: (uso, recinto) → (LK,d, LK,e, LK,n) dBA
COLINDANTE_B2: Dict[str, Tuple[int, int, int]] = {
    "Residencial: zonas de estancia": (40, 40, 30),
    "Residencial: dormitorios": (35, 35, 25),
    "Administrativo: despachos profesionales": (35, 35, 35),
    "Administrativo: oficinas": (40, 40, 40),
    "Sanitario: zonas de estancia": (40, 40, 30),
    "Sanitario: dormitorios": (35, 25, 25),
    "Educativo o cultural: aulas": (35, 35, 35),
    "Educativo o cultural: salas de lectura": (30, 30, 30),
}
#: anexo II, tabla B: objetivos de calidad acústica en el interior (todas las fuentes)
INTERIOR_B: Dict[str, Tuple[int, int, int]] = {
    "Vivienda: estancias": (45, 45, 35),
    "Vivienda: dormitorios": (40, 40, 30),
    "Hospitalario: zonas de estancia": (45, 45, 35),
    "Hospitalario: dormitorios": (40, 40, 30),
    "Educativo o cultural: aulas": (40, 40, 40),
    "Educativo o cultural: salas de lectura": (35, 35, 35),
}
TABLE_SRC = {"exterior": f"{SRC_RD}, anexo III, tabla B1",
             "colindante": f"{SRC_RD}, anexo III, tabla B2",
             "interior": f"{SRC_RD}, anexo II, tabla B"}
TABLES = {"exterior": EXTERIOR_B1, "colindante": COLINDANTE_B2, "interior": INTERIOR_B}

#: directividad D_c (dB) al exterior según dónde está la boca
EXTERIOR_PLACES = {"suelo o cubierta": 3.0, "fachada": 6.0, "rincón": 9.0, "en el aire": 0.0}
#: directividad Q en un local según dónde está la boca
ROOM_PLACES = {"techo o pared": 2.0, "encuentro techo-pared": 4.0, "rincón": 8.0, "en el aire": 1.0}
#: VDI 2081-1:2022, ecuación (46) y tabla 15 (solo valores): directividad Q de una boca según la frecuencia, su
#: área y su posición (1 en el aire, 2 en una superficie, 3 en una arista, 4 en un rincón), en su eje (0°)
SRC_Q = "VDI 2081-1:2022, ecuación (46) y tabla 15 (eje de la boca, 0°)"
VDI_Q = {1: (0.73, 7.62, 158.51, 1.29), 2: (1.70, 7.88, 121.19, 1.28),
         3: (3.90, 8.28, 133.97, 1.27), 4: (7.28, 9.42, 298.46, 0.37)}
ROOM_POSITION = {"en el aire": 1, "techo o pared": 2, "encuentro techo-pared": 3, "rincón": 4}


def directivity_q(place: str, outlet_m2: float) -> List[float]:
    """Q por banda (63-8000 Hz) de una boca de ``outlet_m2`` en ``place``: Q = B2 + (B1 − B2)/(1 + (f·√S/x0)^p)."""
    b1, b2, x0, pw = VDI_Q[ROOM_POSITION.get(place, 2)]
    root = math.sqrt(max(outlet_m2, 1e-4))
    return [b2 + (b1 - b2) / (1 + (f * root / x0) ** pw) for f in BANDS]


#: tiempo de reverberación por defecto (s): criterio RedAire, local amueblado (VERIFICAR)
T_DEFAULT = 0.6


#: UNE-EN 12354-6:2004, tabla B.1: coeficientes de absorción típicos (mínimos), 125-4000 Hz (solo valores)
SRC_ABS = "UNE-EN 12354-6:2004, 4.3-4.4 y tablas B.1, C.1 y 1"
MATERIALS: Dict[str, Tuple[float, ...]] = {
    "Hormigón, ladrillo guarnecido o yeso": (0.01, 0.01, 0.01, 0.02, 0.02, 0.03),
    "Ladrillo visto sin guarnecer": (0.02, 0.02, 0.03, 0.04, 0.05, 0.07),
    "Pavimento reflectante (PVC, parquet pegado)": (0.02, 0.03, 0.04, 0.05, 0.05, 0.06),
    "Pavimento absorbente ≤ 5 mm (moqueta fina)": (0.02, 0.03, 0.06, 0.15, 0.30, 0.40),
    "Pavimento absorbente ≥ 10 mm (moqueta gruesa)": (0.04, 0.08, 0.15, 0.30, 0.45, 0.55),
    "Suelo de madera sobre rastreles": (0.12, 0.10, 0.06, 0.05, 0.05, 0.06),
    "Ventanas, fachada acristalada": (0.12, 0.08, 0.05, 0.04, 0.03, 0.02),
    "Puertas de madera": (0.14, 0.10, 0.08, 0.08, 0.08, 0.08),
}
#: material con el α de la ficha del fabricante (falso techo acústico, panel…), igual en todas las bandas
OWN_ALPHA = "Falso techo o panel acústico (α de la ficha)"
#: tabla C.1: una persona sentada en un grupo (1 cada 6 m²), mínimo típico, m²
PERSON_SEATED = (0.12, 0.45, 0.80, 0.90, 0.95, 1.00)
#: tabla 1: atenuación en el aire, 20 °C y 50-70 % de humedad, 10⁻³ Np/m (125-4000 Hz)
AIR_M = (0.1, 0.3, 0.6, 1.0, 1.7, 4.1)


def _six_to_eight(v: Sequence[float]) -> List[float]:
    """125-4000 Hz → 63-8000 Hz (63 = 125 y 8000 = 4000, criterio RedAire: la norma calcula de 125 a 4000)."""
    return [v[0]] + list(v) + [v[-1]]


def absorption(area_m2: float, height_m: float, floor: str, walls: str, ceiling: str,
               own_alpha: float = 0.0, people: int = 0) -> List[float]:
    """Área de absorción equivalente A por banda (63-8000 Hz), m²: superficies (tabla B.1 o α de la ficha),
    personas (tabla C.1) y aire (tabla 1; despreciable en locales pequeños pero se suma igual)."""
    side = math.sqrt(max(area_m2, 0.01))
    s_walls = 4 * side * height_m
    v = area_m2 * height_m

    def alpha(name):
        if name == OWN_ALPHA:
            return (float(own_alpha),) * 6
        return MATERIALS.get(name, MATERIALS["Hormigón, ladrillo guarnecido o yeso"])

    a6 = []
    for i in range(6):
        a = area_m2 * alpha(floor)[i] + area_m2 * alpha(ceiling)[i] + s_walls * alpha(walls)[i]
        a += people * PERSON_SEATED[i] + 4 * AIR_M[i] * 1e-3 * v
        a6.append(a)
    return _six_to_eight(a6)


def reverberation(area_m2: float, height_m: float, a_bands: Sequence[float]) -> List[float]:
    """T por banda (s), fórmula 5 con 55,3/c₀ = 0,16."""
    v = area_m2 * height_m
    return [0.16 * v / max(a, 0.01) for a in a_bands]


def limit(kind: str, use: str, period: str) -> Tuple[Optional[float], str]:
    """(dBA, fuente) del límite para el tipo de comprobación, uso y periodo."""
    row = TABLES.get(kind, {}).get(use)
    if row is None or period not in PERIODS:
        return None, ""
    return float(row[PERIODS.index(period)]), f"{TABLE_SRC[kind]}: {use}, {PERIOD_LABELS[period]}"


def surface(area_m2: float, height_m: float) -> float:
    """Superficie interior de un local de planta cuadrada equivalente (m²)."""
    side = math.sqrt(max(area_m2, 0.01))
    return 2 * area_m2 + 4 * side * height_m


def room_constant(area_m2: float, height_m: float, t60: float = T_DEFAULT) -> float:
    """Constante del local R (m²)."""
    v = area_m2 * height_m
    s = surface(area_m2, height_m)
    a = 0.161 * v / max(t60, 0.05)
    alpha = min(a / s, 0.99)
    return a / (1 - alpha)


@dataclass
class Source:
    """Fuente sonora: Lw por banda (sin ponderar), distancia al punto (m), directividad y nombre."""
    name: str
    lw: List[float]
    r: float
    directivity: object = 2.0      # Q en un local (número o lista por banda); D_c (dB) al exterior
    note: str = ""


@dataclass
class Level:
    """Resultado en un punto."""
    lp: List[float]                       # Lp por banda (sin ponderar)
    lpa: float                            # total ponderado A
    parts: List[Tuple[str, float]] = field(default_factory=list)   # (fuente, su LpA)
    limit: Optional[float] = None
    limit_src: str = ""
    notes: List[str] = field(default_factory=list)

    @property
    def margin(self) -> Optional[float]:
        return None if self.limit is None or not self.parts else self.limit - self.lpa

    @property
    def status(self) -> str:
        if self.limit is None or not self.parts:          # sin fuentes con datos no se puede decir que cumpla
            return "PENDIENTE"
        return "CUMPLE" if self.lpa <= self.limit + 1e-9 else "NO CUMPLE"

    def need(self) -> Optional[float]:
        """dB que hay que quitar para cumplir (0 si cumple)."""
        m = self.margin
        return None if m is None else max(0.0, -m)


def _sum_bands(rows: Sequence[Sequence[float]]) -> List[float]:
    return [total([r[i] for r in rows]) for i in range(len(BANDS))]


def lpa(lp: Sequence[float]) -> float:
    return total([v + a for v, a in zip(lp, A_WEIGHT)])


def in_room(sources: Sequence[Source], area_m2: float, height_m: float, t60: float = T_DEFAULT,
            a_bands: Optional[Sequence[float]] = None) -> Level:
    """Nivel en un punto de un local con varias bocas. Con ``a_bands`` (absorción por banda, UNE-EN 12354-6)
    la constante del local va por bandas; si no, sale del tiempo de reverberación ``t60``."""
    s_tot = surface(area_m2, height_m)
    if a_bands:
        rcs = [a / (1 - min(a / s_tot, 0.99)) for a in a_bands]
    else:
        rcs = [room_constant(area_m2, height_m, t60)] * len(BANDS)
    rc = rcs[BANDS.index(1000)]
    rows, parts = [], []
    for s in sources:
        r = max(s.r, 0.5)
        qs = s.directivity if isinstance(s.directivity, (list, tuple)) else [s.directivity] * len(BANDS)
        lp = [v + 10 * math.log10(q / (4 * math.pi * r * r) + 4 / rcb) for v, q, rcb in zip(s.lw, qs, rcs)]
        rows.append(lp)
        parts.append((s.name, lpa(lp)))
    lp = _sum_bands(rows) if rows else [0.0] * len(BANDS)
    out = Level(lp, lpa(lp) if rows else 0.0, parts)
    if a_bands:
        t = reverberation(area_m2, height_m, a_bands)
        tm = (t[BANDS.index(500)] + t[BANDS.index(1000)]) / 2
        out.notes.append(f"Local de {area_m2:.0f} m² × {height_m:.2f} m: absorción por bandas ({SRC_ABS}), "
                         f"T(500-1000 Hz) = {tm:.2f} s, R(1 kHz) = {rc:.0f} m²")
    else:
        out.notes.append(f"Local de {area_m2:.0f} m² × {height_m:.2f} m, T = {t60:.1f} s: R = {rc:.0f} m² (Sabine)")
    return out


def outdoor(sources: Sequence[Source]) -> Level:
    """Nivel en un punto exterior (sin absorción del aire, suelo ni pantallas)."""
    rows, parts = [], []
    for s in sources:
        r = max(s.r, 1.0)
        k = -20 * math.log10(r) - 11 + s.directivity
        lp = [v + k for v in s.lw]
        rows.append(lp)
        parts.append((s.name, lpa(lp)))
    lp = _sum_bands(rows) if rows else [0.0] * len(BANDS)
    out = Level(lp, lpa(lp) if rows else 0.0, parts)
    out.notes.append("Divergencia geométrica (ISO 9613-2), sin absorción del aire, del suelo ni pantallas")
    return out


def check(level: Level, kind: str, use: str, period: str) -> Level:
    """Pone el límite y anota las correcciones que no se aplican."""
    level.limit, level.limit_src = limit(kind, use, period)
    if level.limit is not None:
        level.notes.append("Sin correcciones por tonos, impulsos o bajas frecuencias (RD 1367/2007, anexo IV): "
                           "VERIFICAR con la medición")
    return level


def attenuate(lw: Sequence[float], il: Dict[int, float]) -> List[float]:
    """Lw por banda menos la pérdida por inserción de un silenciador (dB por Hz; a 63 Hz, la de 125 Hz × 0,5,
    criterio RedAire del lado de la seguridad porque la ficha no la da)."""
    out = []
    for hz, v in zip(BANDS, lw):
        d = il.get(hz)
        if d is None and hz == 63:
            d = 0.5 * il.get(125, 0.0)
        out.append(v - (d or 0.0))
    return out


def suggest_silencer(sources: Sequence[Source], idx: int, q: float, evaluate, dn_min: int = 0):
    """Primer silenciador S&P (menor Ø ≥ dn_min y menor L/D) que, puesto en la fuente ``idx``, hace cumplir.

    ``evaluate(sources) -> Level`` recalcula el punto. Devuelve (SilencerSel, Level) o (None, None)."""
    from . import silencers as sil
    best = None
    for fam in sil.families():
        for dn in sil.sizes(fam):
            if dn < dn_min:
                continue
            for ld in sil.catalog()["families"][fam]["lengths_ld"]:
                try:
                    sel = sil.select(fam, q, dn=dn, ld=ld)
                except Exception:
                    sel = None
                if sel is None or sel.dp is None:
                    continue
                trial = list(sources)
                s = trial[idx]
                trial[idx] = Source(s.name + " + silenciador", attenuate(s.lw, sel.attenuation), s.r,
                                    s.directivity, s.note)
                lev = evaluate(trial)
                if lev.status == "CUMPLE":
                    key = (sel.length, sel.dp)
                    if best is None or key < best[0]:
                        best = (key, sel, lev)
                    break
    return (best[1], best[2]) if best else (None, None)
