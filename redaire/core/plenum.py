# SPDX-License-Identifier: GPL-3.0-or-later
"""Sala-plenum: el ventilador aspira de la sala (aspiración no conectada) y el conducto del garaje descarga en ella.
Sin FreeCAD.

**Cálculo** (cambia el resultado de la red: CHANGELOG 0.166.0): la red sigue dibujada hasta el ventilador, pero los
tramos dentro de la sala son aire de la sala, no conducto:
  - sin rozamiento ni piezas (codos, reducciones) dentro de la sala, y fuera de la medición (BC3, IFC, DXF);
  - en el muro, la **descarga a la sala**: se pierde toda la presión dinámica del conducto que llega, ζ = 1
    (``SRC_EXIT``, la misma que la salida libre de una boca de expulsión).

**Norma** (CTE DB-SI SI 3-8, ``SRC_NORMA``): el ventilador queda dentro de los humos (F300 60 inmerso). La sala
hace de conducto de humos: E300 60 si está dentro del sector del garaje; EI 60 si linda con otro sector (lectura de
RedAire del punto c: ningún texto habla de salas-plenum, VERIFICAR con el técnico municipal).

**Comprobaciones de fabricante y de RedAire** (nunca en rojo; solo aviso o dato):
  - **holgura delante de la boca** de aspiración ≥ 1 diámetro (AMCA, ``SRC_AMCA``; Aerovent, ``SRC_AEROVENT``); por
    debajo, la curva de efecto de sistema de la AMCA 201 (figura «Fans and Plenum») que toca: 0,75 D → V-W,
    0,5 D → U, 0,4 D → T, 0,3 D → S; con menos de 0,5 D el ASHRAE habla de pérdida «sustancial» (``SRC_ASHRAE``);
  - **chorro enfrentado**: la boca dentro del cono de ±45° del chorro de entrada (Aerovent: el aire debe llegar a la
    boca con un ángulo de 45° como mucho y repartido);
  - **velocidades** (criterios de RedAire editables): conducto de entrada ≤ 100 % de la velocidad en la boca y aire
    en la sala ≤ 25 %. Velocidad en la sala v = Q / S con S la **sección libre mínima** (ancho libre × altura libre,
    descontando ventilador y obstáculos) en 7 cortes entre el hueco y la boca: perpendiculares al chorro de entrada
    en la primera mitad y a la boca en la segunda (el aire gira hacia ella). La ΔP de la sala, ½ρv², es dato.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

Pt = Tuple[float, float]
V3 = Tuple[float, float, float]

RHO = 1.2
ENTRY_N = 1.5                 # criterio de diseño elegido por Juancar (2026-12-19): v entrada ≤ v boca / n (ver SRC_N)
JET_K = 6.0                   # constante de la zona 3 de un chorro libre (ASHRAE, ver SRC_JET)
ROOM_PCT = 25.0               # criterio RedAire (Juancar): aire en la sala ≤ 25 % de la velocidad en la boca
CLEAR_D = 1.0                 # diámetros libres delante de la boca (AMCA, Aerovent)
FACING_DEG = 45.0             # Aerovent: aire hacia la boca con ≤ 45°
N_CUTS = 7
AMCA_CURVES = ((0.75, "V-W"), (0.5, "U"), (0.4, "T"), (0.3, "S"))
SRC_NORMA = ("CTE DB-SI (2025), SI 3, apartado 8, punto 2 b) y c) (página: VERIFICAR): ventiladores F300 60; "
             "conductos E300 60 en un único sector y EI 60 si atraviesan otros")
SRC_EXIT = "descarga a un recinto: se pierde la presión dinámica, ζ = 1 (ASHRAE Fundamentals, cap. 21)"
SRC_AMCA = ("AMCA, «Don't ignore system effect» (ACHR News): con ≥ 1 diámetro de pared a boca no hay efecto de "
            "sistema; AMCA Publication 201, figura «Fans and Plenum» (0,75 D V-W, 0,5 D U, 0,4 D T, 0,3 D S), "
            "resumida por Twin City Fan «Fan System Effects»")
SRC_AEROVENT = ("Aerovent, «Plenum Fan Application Guidelines» FE-3500: 1 diámetro libre delante de la boca y aire "
                "que llega con un ángulo de 45° como mucho")
SRC_ASHRAE = "ASHRAE Handbook HVAC Systems and Equipment (2020), cap. 21 «Fans», apartado 9 (menos de 0,5 D: sustancial)"
SRC_JET = ("ASHRAE Handbook Fundamentals (2017), cap. 20 «Space Air Diffusion», ec. 4 y tabla 1: velocidad en el eje "
           "del chorro en la zona 3, Vx/V0 = K·√A0/x, K = 6,0 para chorro libre (la boca de un conducto que descarga "
           "en una sala se toma como chorro libre: HIPÓTESIS)")
SRC_N = ("criterio de diseño RedAire (Juancar, 2026-12-19, «n que sirva de criterio de diseño»): ningún documento "
         "fija n; Juancar eligió n = 1,5: la descarga a la sala pierde 1/n² = 44 % de la presión dinámica de la boca; el chorro "
         "solo decae con √n, así que n no basta si apunta a la boca (ver la fila del chorro)")
SRC_CRIT = "criterio RedAire (Juancar, 2026-12-08), editable en la sala: no es norma"


def dyn(v: float) -> float:
    return 0.5 * RHO * v * v


@dataclass
class Mouth:
    """Boca de aspiración del ventilador: centro (mm), normal hacia la sala y diámetro (mm)."""
    name: str
    center: V3
    normal: V3
    d: float


@dataclass
class Entry:
    """Descarga del conducto en la sala: punto del muro (mm), dirección del chorro (hacia dentro), área y caudal."""
    name: str
    center: V3
    normal: V3
    area_m2: float
    q: float                                    # m³/h
    size: str = ""


@dataclass
class Box:
    """Obstáculo: polígono en planta entre dos cotas (ventilador, bancada, pilar, viga)."""
    poly: List[Pt]
    z0: float
    z1: float


@dataclass
class Row:
    status: str                                 # ok | aviso | dato
    text: str


@dataclass
class PlenumCheck:
    rows: List[Row] = field(default_factory=list)
    v_entry: float = 0.0
    v_mouth: float = 0.0
    v_room: float = 0.0
    s_min_m2: float = 0.0
    dp_exit: float = 0.0
    dp_room: float = 0.0
    clear_mm: Optional[float] = None
    curve: str = ""
    facing: bool = False
    n: float = 0.0                 # v boca / v entrada
    v_jet: Optional[float] = None  # m/s del chorro al llegar a la boca (si apunta a ella)
    n_jet: Optional[float] = None  # n que haría falta para que llegue con ≤ room_pct de la v de la boca

    @property
    def status(self) -> str:
        return "aviso" if any(r.status == "aviso" for r in self.rows) else "ok"


# ------------------------------------------------------------------ geometría
def _line_poly(p: Pt, d: Pt, poly: Sequence[Pt]) -> List[float]:
    """Parámetros t de los cortes de la recta p + t·d con los lados del polígono, ordenados."""
    ts = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ex, ey = b[0] - a[0], b[1] - a[1]
        den = d[0] * ey - d[1] * ex
        if abs(den) < 1e-12:
            continue
        t = ((a[0] - p[0]) * ey - (a[1] - p[1]) * ex) / den
        u = ((a[0] - p[0]) * d[1] - (a[1] - p[1]) * d[0]) / den
        if -1e-9 <= u <= 1 + 1e-9:
            ts.append(t)
    return sorted(ts)


def _chord(p: Pt, d: Pt, poly: Sequence[Pt]) -> Tuple[float, float]:
    """(t0, t1) del tramo de la recta p + t·d dentro del polígono que contiene p (t0 ≤ 0 ≤ t1)."""
    ts = _line_poly(p, d, poly)
    lo = max((t for t in ts if t <= 1e-9), default=0.0)
    hi = min((t for t in ts if t >= -1e-9 and t > lo + 1e-9), default=0.0)
    return lo, hi


def free_section(poly, z0: float, h: float, p: Pt, d: Pt, boxes: Sequence[Box] = ()) -> float:
    """m² libres del corte de la sala por p, perpendicular a d (unitario en planta): ancho × alto menos lo que
    tapan los obstáculos en ese corte."""
    perp = (-d[1], d[0])
    t0, t1 = _chord(p, perp, poly)
    area = (t1 - t0) * h
    for bx in boxes:
        ts = _line_poly(p, perp, bx.poly)
        if len(ts) < 2:
            continue
        a, b = max(ts[0], t0), min(ts[-1], t1)
        hz = max(0.0, min(bx.z1, z0 + h) - max(bx.z0, z0))
        if b > a and hz > 0:
            area -= (b - a) * hz
    return max(area, 0.0) / 1e6


def clearance(poly, z0: float, h: float, m: Mouth, boxes: Sequence[Box] = ()) -> Optional[float]:
    """mm libres delante de la boca, en la dirección de su normal, hasta el muro, el suelo, el techo o un obstáculo."""
    nx, ny, nz = m.normal
    hl = math.hypot(nx, ny)
    best = None
    if hl > 1e-6:
        d = (nx / hl, ny / hl)
        p = (m.center[0] + d[0] * 1.0, m.center[1] + d[1] * 1.0)
        ts = [t for t in _line_poly(p, d, poly) if t > 0]
        for bx in boxes:
            if bx.z0 - 1 <= m.center[2] <= bx.z1 + 1:
                ts += [t for t in _line_poly(p, d, bx.poly) if t > 0]
        if ts:
            best = min(ts) + 1.0
    if abs(nz) > 1e-6:
        dz = (z0 + h - m.center[2]) / nz if nz > 0 else (z0 - m.center[2]) / nz
        best = dz if best is None else min(best, dz)
    return best


def curve_for(ratio: float) -> str:
    """Curva de efecto de sistema de la AMCA 201 («Fans and Plenum») para holgura/diámetro."""
    if ratio >= CLEAR_D:
        return ""
    for r, c in AMCA_CURVES:
        if ratio >= r:
            return c
    return "S o peor (fuera de la figura)"


def _angle(u: V3, v: V3) -> float:
    nu, nv = math.sqrt(sum(c * c for c in u)), math.sqrt(sum(c * c for c in v))
    if nu < 1e-9 or nv < 1e-9:
        return 180.0
    c = max(-1.0, min(1.0, sum(a * b for a, b in zip(u, v)) / (nu * nv)))
    return math.degrees(math.acos(c))


def check(poly, z0: float, h: float, entry: Entry, mouth: Mouth, boxes: Sequence[Box] = (),
          entry_n: float = ENTRY_N, room_pct: float = ROOM_PCT, sector: str = "",
          entry_pct: Optional[float] = None, mouths: int = 1) -> PlenumCheck:
    """Comprobaciones de la sala-plenum (ver el docstring del módulo)."""
    c = PlenumCheck()
    if entry_pct:                                   # forma antigua (PctEntrada): n = 100 / %
        entry_n = 100.0 / entry_pct
    entry_n = max(1.0, float(entry_n or ENTRY_N))
    q = entry.q / 3600.0
    a_m = math.pi * (mouth.d / 2000.0) ** 2
    mouths = max(1, int(mouths or 1))             # n ventiladores iguales en paralelo: cada boca aspira Q/n
    c.v_mouth = q / mouths / a_m if a_m > 0 else 0.0
    c.v_entry = q / entry.area_m2 if entry.area_m2 > 0 else 0.0
    c.dp_exit = dyn(c.v_entry)
    # cortes entre el hueco y la boca
    # cortes perpendiculares al chorro de entrada en la primera mitad y a la boca en la segunda (el aire gira)
    p0, p1 = entry.center[:2], mouth.center[:2]

    def unit(v):
        n = math.hypot(v[0], v[1])
        return (v[0] / n, v[1] / n) if n > 1e-9 else None
    d_in = unit(entry.normal) or unit((p1[0] - p0[0], p1[1] - p0[1])) or (1.0, 0.0)
    d_out = unit((-mouth.normal[0], -mouth.normal[1])) or d_in
    cuts = []
    for i in range(N_CUTS):
        t = (i + 0.5) / N_CUTS
        p = (p0[0] + t * (p1[0] - p0[0]), p0[1] + t * (p1[1] - p0[1]))
        cuts.append(free_section(poly, z0, h, p, d_in if t < 0.5 else d_out, boxes))
    c.s_min_m2 = min((s for s in cuts if s > 0), default=0.0)
    c.v_room = q / c.s_min_m2 if c.s_min_m2 > 0 else 0.0
    c.dp_room = dyn(c.v_room)
    f = lambda x: f"{x:.1f}".replace(".", ",")  # noqa: E731
    # norma
    c.rows.append(Row("dato", "Ventilador dentro de los humos: F300 60 inmerso (" + SRC_NORMA + ")"))
    sec = (sector or "").strip()
    if sec and sec[:2].upper() == "EI":
        c.rows.append(Row("dato", f"La sala es sector {sec}: muros, techo y puerta de la sala-plenum EI 60 o más "
                                  "(lectura RedAire del SI 3-8 c, VERIFICAR)"))
    else:
        c.rows.append(Row("dato", "Sala dentro del sector del garaje: sala-plenum E300 60 (SI 3-8 c); la puerta "
                                  "forma parte del plenum: cerrada"))
    c.rows.append(Row("dato", f"Descarga a la sala: {f(c.v_entry)} m/s en {entry.size or 'el conducto'}, ζ = 1 → "
                              f"{f(c.dp_exit)} Pa, sumados al ventilador ({SRC_EXIT})"))
    # velocidades (criterio)
    lim_e = c.v_mouth / entry_n
    c.n = c.v_mouth / c.v_entry if c.v_entry > 0 else 99.0
    c.rows.append(Row("aviso" if c.v_entry > lim_e + 1e-9 else "ok",
                      f"Conducto de entrada {f(c.v_entry)} m/s: {f(c.n)} veces menos que los {f(c.v_mouth)} m/s de "
                      f"la boca Ø{mouth.d:.0f}{f' (cada una de las {mouths} en paralelo)' if mouths > 1 else ''}; con n ≥ {str(round(entry_n, 2)).rstrip("0").rstrip(".").replace(".", ",")}, ≤ {f(lim_e)} m/s; la descarga pierde el "
                      f"{100.0 / max(c.n, 1e-9) ** 2:.0f} % de la presión dinámica de la boca ({SRC_N})"))
    lim_r = room_pct / 100.0 * c.v_mouth
    c.rows.append(Row("aviso" if c.v_room > lim_r + 1e-9 else "ok",
                      f"Aire en la sala {f(c.v_room)} m/s (Q / sección libre mínima {c.s_min_m2:.2f} m²) frente a "
                      f"{f(lim_r)} m/s ({room_pct:g} %; {SRC_CRIT}); ΔP de la sala {f(c.dp_room)} Pa, dato"
                      .replace(".", ",", 1)))
    # holgura delante de la boca
    c.clear_mm = clearance(poly, z0, h, mouth, boxes)
    if c.clear_mm is not None:
        ratio = c.clear_mm / mouth.d if mouth.d else 99.0
        c.curve = curve_for(ratio)
        if c.curve:
            extra = "; con menos de 0,5 D, pérdida sustancial (" + SRC_ASHRAE + ")" if ratio < 0.5 else ""
            c.rows.append(Row("aviso", f"Delante de la boca quedan {c.clear_mm:.0f} mm = {ratio:.2f} D (< 1 D): "
                                       f"efecto de sistema, curva {c.curve} de la AMCA 201; ΔP PENDIENTE de la "
                                       f"curva{extra} ({SRC_AMCA})".replace(".", ",", 1)))
        else:
            c.rows.append(Row("ok", f"Delante de la boca quedan {c.clear_mm:.0f} mm = {ratio:.2f} D (≥ 1 D, "
                                    f"{SRC_AEROVENT})".replace(".", ",", 1)))
    # chorro enfrentado
    to_mouth = tuple(mouth.center[i] - entry.center[i] for i in range(3))
    c.facing = _angle(entry.normal, to_mouth) <= FACING_DEG and \
        _angle(mouth.normal, tuple(-x for x in to_mouth)) <= 90.0
    if c.facing:
        x = math.dist(entry.center, mouth.center) / 1000.0
        jet = ""
        if x > 1e-6 and entry.area_m2 > 0 and c.v_mouth > 0:
            c.v_jet = min(c.v_entry, JET_K * c.v_entry * math.sqrt(entry.area_m2) / x)
            fr = room_pct / 100.0
            c.n_jet = JET_K ** 2 * q / (fr * fr * x * x * c.v_mouth)   # chorro de toda la entrada
            jet = (f" A {f(x)} m el chorro aún llega a {f(c.v_jet)} m/s; para que llegue con ≤ {room_pct:g} % de la "
                   f"velocidad de la boca haría falta n ≥ {c.n_jet:.0f} ({SRC_JET})")
        c.rows.append(Row("aviso", "El chorro del conducto de entrada apunta a la boca del ventilador: el aire le "
                                   "llega desigual (efecto de sistema). Desvía el hueco o pon un deflector "
                                   f"({SRC_AEROVENT}).{jet}"))
    return c


# ------------------------------------------------------------------ cálculo de la red
def apply(plen: dict, segs: dict, fits: dict, children: dict, warnings: List[str], air_temp: float = 20.0) -> None:
    """Dentro del solver, antes de sumar las pérdidas: tramos de la sala sin rozamiento ni piezas y descarga ζ = 1 en
    el muro. ``plen`` = {"segs": {id de tramo}, "label": nombre de la sala}."""
    from .fittings import Fitting
    from .friction import dynamic_pressure
    inside = set(plen.get("segs") or ())
    label = plen.get("label", "sala")
    if not inside:
        return
    for sid in inside:
        sr = segs.get(sid)
        if sr is None:
            continue
        sr.dp_friction = 0.0
        sr.plenum = label
    for f in fits.values():
        if f.seg_out in inside:
            f.k, f.dp = 0.0, 0.0
            f.detail = f"dentro de la {label} (plenum): el aire va por la sala, sin pieza"
            f.source = "sala-plenum (core/plenum.py)"
    n_exit = 0
    for sid in inside:
        sr = segs.get(sid)
        if sr is None:
            continue
        for out in children.get(sr.n_to, []):
            o = segs.get(out)
            if out in inside or o is None or o.section is None:
                continue
            fid = f"A{len(fits) + 1}"
            dp = dynamic_pressure(o.v, air_temp)
            fits[fid] = Fitting(fid, "adicional", sr.n_to, sid, out, o.section.shape, q_in=o.q, q_out=o.q, v_in=o.v,
                                v_out=o.v, size_in=o.section.label(), size_out=o.section.label(),
                                detail=f"descarga a la {label} (plenum), ζ = 1", k=1.0, source=SRC_EXIT, dp=dp,
                                subtype="descarga a sala-plenum")
            o.fittings.append(fid)
            n_exit += 1
    if not n_exit:
        warnings.append(f"{label} (plenum): ningún conducto descarga en la sala; ¿está bien dibujado el muro?")


def apply_body(body: dict, segs: dict, fits: dict) -> None:
    """Tramos que cruzan la caja del ventilador (de la aspiración a la descarga, donde arranca la vertical): el
    aire va por el ventilador, sin rozamiento ni piezas, ni dibujo ni medición. La pieza a la salida (el codo que
    sube) sí cuenta."""
    inside = set(body.get("segs") or ())
    label = body.get("label", "caja del ventilador")
    for sid in inside:
        sr = segs.get(sid)
        if sr is not None:
            sr.dp_friction = 0.0
            sr.plenum = label
    for f in fits.values():
        if f.seg_out in inside:
            f.k, f.dp = 0.0, 0.0
            f.detail = f"dentro de la {label}: el aire va por el ventilador, sin pieza"
            f.source = "caja del ventilador (gui/objects.fan_discharge)"


def strip_measure(res) -> None:
    """Fuera de la medición (BC3) lo que va dentro de la sala-plenum: no es conducto."""
    inside = {sid for sid, sr in res.segments.items() if getattr(sr, "plenum", "")}
    if not inside:
        return
    for sid in inside:
        sr = res.segments[sid]
        for a in ("sheet_m2", "climaver_m2", "panel_m2", "insulation_m2"):
            if hasattr(sr, a):
                setattr(sr, a, 0.0)
        if hasattr(sr, "hangers"):
            sr.hangers = 0

    def mine(ref):
        if ref in inside:
            return True
        f = res.fittings.get(ref)
        return f is not None and f.seg_out in inside and f.subtype != "descarga a sala-plenum"
    if getattr(res, "une", None) is not None:
        res.une.pieces = [p for p in res.une.pieces if not mine(p.ref)]
    if getattr(res, "ins_lines", None):
        res.ins_lines = [ln for ln in res.ins_lines if ln.seg not in inside]
    if getattr(res, "registros", None):
        res.registros = [r for r in res.registros if getattr(r, "seg", None) not in inside]


# ------------------------------------------------------------------ CFD de la sala (el mismo caso que el garaje)
CFD_CELL_MM = 200.0           # celda de fondo en la sala (criterio RedAire: la sala es pequeña)
CFD_ITER = 1500


def cfd_input(poly, z0: float, h: float, entries: Sequence[Entry], mouths: Sequence[Mouth],
              boxes: Sequence[Box] = (), name: str = "Sala"):
    """Caso de OpenFOAM de la sala (core/cfd_case.py): la descarga de cada conducto entra con su caudal y la boca
    de cada ventilador saca el suyo (boca circular como cuadrado de la misma área); ventilador y obstáculos sólidos."""
    from . import cfd_case as cc
    inp = cc.CfdInput(name, [list(poly)], z0, h, cell=CFD_CELL_MM, iterations=CFD_ITER)
    for b in boxes:
        inp.obstacles.append(cc.Prism("obstaculo", list(b.poly), b.z0, b.z1))
    for i, e in enumerate(entries, 1):
        side = math.sqrt(e.area_m2) * 1000.0
        inp.grilles.append(cc.Grille(f"Entrada{i}", "impulsion", e.center, e.normal, side, side, e.q))
    q_tot = sum(e.q for e in entries)
    for i, m in enumerate(mouths, 1):
        side = math.sqrt(math.pi / 4.0) * m.d
        inp.grilles.append(cc.Grille(f"Boca{i}", "extraccion", m.center, m.normal, side, side, q_tot / len(mouths)))
    return inp


@dataclass
class CfdSummary:
    v_median: float               # m/s en la sala (mediana de las celdas)
    v_p90: float
    v_front: Optional[float]      # m/s a 1 D delante de la boca (media)
    text: str = ""


def cfd_summary(case_dir: str, mouths: Sequence[Mouth]) -> Optional[CfdSummary]:
    from . import cfd_case as cc
    f = cc.read_field(case_dir)
    if f is None:
        return None
    cc_, vel = f
    sp = sorted(math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2) for u in vel)
    med, p90 = sp[len(sp) // 2], sp[int(len(sp) * 0.9)]
    front = []
    for m in mouths:
        c = [m.center[i] / 1000.0 + m.normal[i] * m.d / 1000.0 for i in range(3)]
        r = m.d / 2000.0
        for p, u in zip(cc_, vel):
            if math.dist(p, c) <= r:
                front.append(math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2))
    vf = sum(front) / len(front) if front else None
    g = lambda x: f"{x:.1f}".replace(".", ",")  # noqa: E731
    txt = (f"CFD de la sala: mediana {g(med)} m/s, el 90 % por debajo de {g(p90)} m/s"
           + (f"; a 1 D delante de la boca, {g(vf)} m/s" if vf is not None else "") + ".")
    return CfdSummary(med, p90, vf, txt)


def render_png(case_dir: str, path: str, poly, z0: float, h: float, entries: Sequence[Entry],
               mouths: Sequence[Mouth], title: str = "", vmax: Optional[float] = None) -> Optional[str]:
    """Imagen del resultado: planta a la altura de la entrada, planta a la de la boca y corte por la boca, con el
    módulo de la velocidad y líneas de corriente. Devuelve la ruta o None (sin resultado o sin matplotlib)."""
    from . import cfd_case as cc
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.collections import PolyCollection
    except Exception:
        return None
    f = cc.read_field(case_dir)
    if f is None:
        return None
    step = CFD_CELL_MM / 1000.0                     # la celda de fondo: así no quedan huecos
    grid = cc.Grid(*f, step=step)
    v_mouth = max((sum(e.q for e in entries) / 3600.0 / len(mouths)) / (math.pi * (m.d / 2000.0) ** 2)
                  for m in mouths) if mouths else 10.0
    vmax = vmax or round(max(2.0, 0.6 * v_mouth))
    cmap = plt.get_cmap("turbo")
    xs = [p[0] / 1000.0 for p in poly]
    ys = [p[1] / 1000.0 for p in poly]
    m0 = mouths[0] if mouths else None
    e0 = entries[0] if entries else None
    views = []
    if e0 is not None:
        views.append(("plan", e0.center[2] / 1000.0, f"Planta a la altura de la entrada ({e0.center[2] / 1000:.1f} m)"))
    if m0 is not None and (e0 is None or abs(m0.center[2] - e0.center[2]) >= CFD_CELL_MM):
        views.append(("plan", m0.center[2] / 1000.0, f"Planta a la altura de la boca ({m0.center[2] / 1000:.1f} m)"))
    elif m0 is not None:
        views[0] = ("plan", views[0][1], f"Planta a la altura de la entrada y la boca ({e0.center[2] / 1000:.1f} m)")
        horiz = abs(m0.normal[0]) >= abs(m0.normal[1])
        views.append(("y" if horiz else "x", (m0.center[1] if horiz else m0.center[0]) / 1000.0,
                      "Corte por la boca del ventilador"))
    fig, axs = plt.subplots(1, len(views), figsize=(6.3 * len(views), 5.6), squeeze=False)
    for ax, (kind, val, ttl) in zip(axs[0], views):
        axis = {"plan": 2, "y": 1, "x": 0}[kind]
        ia, ib = {2: (0, 1), 1: (0, 2), 0: (1, 2)}[axis]
        cells = max((grid.plane(axis, val + k * step) for k in (-0.5, 0.0, 0.5)), key=len)   # cubos enteros
        s = step / 2
        polys = [[(c[ia] - s, c[ib] - s), (c[ia] + s, c[ib] - s), (c[ia] + s, c[ib] + s), (c[ia] - s, c[ib] + s)]
                 for c, _v in cells]
        pc = PolyCollection(polys, array=[min(v, vmax) for _c, v in cells], cmap=cmap, edgecolors="none")
        pc.set_clim(0, vmax)
        ax.add_collection(pc)
        # líneas de corriente desde una malla del plano (se quedan en 3D; se dibujan proyectadas)
        starts = [c for k, (c, _v) in enumerate(cells) if k % 9 == 0]
        for line in cc.streamlines(grid, starts, h=step, max_len=20.0, limit=120):
            pts = [p for p, _v in line if abs(p[axis] - val) <= 3 * step]
            if len(pts) >= 2:
                ax.plot([p[ia] for p in pts], [p[ib] for p in pts], color="white", lw=0.6, alpha=0.8)
        if axis == 2:
            ax.plot(xs + [xs[0]], ys + [ys[0]], color="k", lw=1.5)
        else:
            lo_, hi_ = (min(xs), max(xs)) if axis == 1 else (min(ys), max(ys))
            ax.plot([lo_, hi_, hi_, lo_, lo_], [z0 / 1000, z0 / 1000, (z0 + h) / 1000, (z0 + h) / 1000, z0 / 1000],
                    color="k", lw=1.5)
        for e in entries:
            ax.plot(e.center[ia] / 1000.0, e.center[ib] / 1000.0, marker="s", ms=9, color="#ff00aa")
        for m in mouths:
            ax.plot(m.center[ia] / 1000.0, m.center[ib] / 1000.0, marker="o", ms=9, color="lime")
        ax.set_title(ttl, fontsize=10)
        ax.set_aspect("equal")
        ax.autoscale_view()
        ax.set_xlabel("xyz"[ia] + " (m)")
        ax.set_ylabel("xyz"[ib] + " (m)")
    cb = fig.colorbar(pc, ax=list(axs[0]), shrink=0.85, pad=0.015)
    cb.set_label("velocidad (m/s)")
    fig.suptitle(title or "RedAire · CFD de la sala-plenum (OpenFOAM simpleFoam k-ε)", fontsize=12)
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return path
