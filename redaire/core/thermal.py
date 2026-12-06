# SPDX-License-Identifier: GPL-3.0-or-later
"""Pérdidas térmicas por el conducto: temperatura del aire en cada boca y calor que se pierde por el camino.

Sin FreeCAD. Con la red ya calculada (medidas, caudales, aislamiento de cada tramo):

* Cada tramo es una pared con tres resistencias en serie por metro de conducto: convección interior, aislante
  y superficie exterior (convección + radiación). Circular: fórmula cilíndrica; rectangular: pared plana con el
  perímetro medio (2a + 2b + 4e), como la Guía técnica de diseño y cálculo del aislamiento térmico del IDAE.
  La chapa no cuenta (resistencia despreciable).
* Convección interior: Dittus-Boelter, Nu = 0,023·Re^0,8·Pr^0,4, con el diámetro hidráulico (aire a 20 °C).
* Superficie exterior en interiores: convección natural h = 1,74·ΔT^(1/3) (IDAE) más radiación ε·σ·(T⁴); al
  exterior, 25 W/m²K (Rse = 0,04 m²K/W, la del CTE DA DB-HE/1). Emisividades: aluminio 0,05, chapa
  galvanizada 0,25 (valores habituales: VERIFICAR con la ficha).
* A lo largo del tramo el aire se acerca a la temperatura del ambiente de forma exponencial:
  T_sal = T_amb + (T_ent − T_amb)·exp(−U'·L / (ṁ·cp)).
* Impulsión: la temperatura baja (o sube) desde el ventilador hacia cada boca. Retorno y extracción: cada boca
  aspira a la temperatura del local y en cada unión se mezclan los caudales.
* RITE IT 1.2.4.2.1.1: pérdidas térmicas globales de las conducciones ≤ 4 % de la potencia que transportan.
  IT 1.2.4.2.2, más de 70 kW: justificar que no se pierde más que con los espesores mínimos; aquí se calcula
  también la red con el mínimo RITE (30 mm interior, 50 mm exterior, λ 0,040) para compararlas.
* Condensación: si la superficie exterior queda por debajo del punto de rocío del ambiente (Magnus).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import insulation as ins

RHO = 1.20           # kg/m³
CP = 1005.0          # J/(kg·K)
NU_AIR = 1.51e-5     # m²/s a 20 °C
K_AIR = 0.0257       # W/(m·K)
PR_AIR = 0.71
SIGMA = 5.67e-8
H_EXTERIOR = 25.0    # W/m²K: Rse = 0,04 (CTE DA DB-HE/1)
EMISSIVITY = {"sin_aislar": 0.25, "aislado_exterior": 0.05, "doble_pared": 0.25, "aislado_interior": 0.25,
              "climaver": 0.05}
RITE_LOSS = 0.04
SRC_RITE = "RITE IT 1.2.4.2.1.1 (≤ 4 % de la potencia transportada) e IT 1.2.4.2.2"
SRC_METHOD = ("Guía técnica de diseño y cálculo del aislamiento térmico (IDAE): pared plana con perímetro medio; "
              "Dittus-Boelter en el interior")
LIMIT_KW = ins.RITE_MAX_KW


def dew_point(t: float, rh: float) -> float:
    """Punto de rocío (°C), Magnus (a = 17,62; b = 243,12 °C)."""
    rh = min(max(rh, 1.0), 100.0)
    g = math.log(rh / 100) + 17.62 * t / (243.12 + t)
    return 243.12 * g / (17.62 - g)


def h_inside(sec, q_m3h: float) -> float:
    """Coeficiente de convección interior (W/m²K) con el diámetro hidráulico de la sección."""
    a = sec.one_area_m2
    p = sec.one_perimeter_m
    if a <= 0 or p <= 0 or q_m3h <= 0:
        return 5.0
    dh = 4 * a / p
    v = sec.q_one(q_m3h) / 3600 / a
    re = max(v * dh / NU_AIR, 2300.0)
    return 0.023 * re ** 0.8 * PR_AIR ** 0.4 * K_AIR / dh


@dataclass
class Wall:
    """Lo que hace falta de la pared de un tramo para sus pérdidas."""
    e_mm: float                 # espesor de aislante
    lam: float                  # W/(m·K)
    eps: float                  # emisividad de la cara exterior
    inner_free: bool = False    # aislado por dentro: el aire pasa por la sección libre


def wall_of(st, seg) -> Wall:
    """Aislamiento del tramo según el tipo de conducto de la red."""
    dt = getattr(st, "duct_type", "sin_aislar") or "sin_aislar"
    eps = EMISSIVITY.get(dt, 0.25)
    if dt == "climaver":
        from . import climaver as cv
        pr = cv.product(getattr(st, "climaver", "neto"))
        return Wall(pr["e"], pr["lambda"], eps, inner_free=False)
    if dt == "sin_aislar":
        return Wall(0.0, ins.LAMBDA_REF, eps)
    lam = ins.MATERIALS.get(getattr(st, "insulation_material", ""), {}).get("lambda", ins.LAMBDA_REF)
    return Wall(float(seg.insulation_mm or 0.0), lam, eps, inner_free=(dt == "aislado_interior"))


def rite_wall(st, seg) -> Wall:
    """La misma pared con el aislamiento mínimo RITE (λ 0,040), para comparar (IT 1.2.4.2.2)."""
    e = ins.MIN_EXTERIOR_MM if getattr(st, "location", "interior") == "exterior" else ins.MIN_INTERIOR_MM
    return Wall(e, ins.LAMBDA_REF, 0.05)


def _perims(sec, w: Wall):
    """(perímetro interior bañado por el aire, perímetro exterior) en m de UN conducto, y si es circular."""
    e = w.e_mm / 1000
    circ = sec.shape == "circular"
    p = sec.one_perimeter_m
    if w.inner_free:
        pi_ = (p - math.pi * 2 * e) if circ else (p - 8 * e)
        return max(pi_, 0.05), p, circ
    po = (p + math.pi * 2 * e) if circ else (p + 8 * e)
    return p, po, circ


def ua_per_m(sec, q_m3h: float, w: Wall, t_air: float, t_amb: float, outdoor: bool) -> tuple:
    """(U' en W/(m·K) de UN conducto, temperatura de la superficie exterior °C)."""
    hi = h_inside(sec, q_m3h)
    pi_, po, circ = _perims(sec, w)
    if w.e_mm > 0:
        if circ:
            r_ins = math.log(po / pi_) / (2 * math.pi * w.lam)
        else:
            r_ins = (w.e_mm / 1000) / (w.lam * (pi_ + po) / 2)
    else:
        r_ins = 0.0
    ts = t_amb + 0.5 * (t_air - t_amb)
    he = H_EXTERIOR
    for _ in range(40):
        if not outdoor:
            ta, tsk = t_amb + 273.15, ts + 273.15
            he = 1.74 * abs(ts - t_amb) ** (1 / 3) + w.eps * SIGMA * (ta * ta + tsk * tsk) * (ta + tsk)
            he = max(he, 0.5)
        r = 1 / (hi * pi_) + r_ins + 1 / (he * po)
        qpm = (t_air - t_amb) / r
        new = t_amb + qpm / (he * po)
        if abs(new - ts) < 1e-4:
            ts = new
            break
        ts = 0.5 * (ts + new)
    return 1 / r, ts


@dataclass
class SegHeat:
    id: str
    t_in: float
    t_out: float
    w: float                 # W perdidos (+) o ganados (−) respecto al aire de dentro
    t_surface: float
    condensa: bool = False


@dataclass
class TermHeat:
    id: str
    name: str
    q: float
    t: float                 # temperatura del aire en la boca
    capacity_loss: float     # fracción de la potencia de esa boca que se pierde por el camino


@dataclass
class Thermal:
    system: str
    t_supply: float
    t_amb: float
    t_room: float
    rh: float
    segments: Dict[str, SegHeat] = field(default_factory=dict)
    terminals: List[TermHeat] = field(default_factory=list)
    loss_w: float = 0.0
    loss_rite_w: Optional[float] = None
    t_fan: Optional[float] = None    # retorno y extracción: temperatura a la que llega el aire al equipo
    power_w: float = 0.0
    notes: List[str] = field(default_factory=list)

    @property
    def ratio(self) -> Optional[float]:
        return self.loss_w / self.power_w if self.power_w > 0 else None

    @property
    def condensation(self) -> List[str]:
        return [s.id for s in self.segments.values() if s.condensa]

    @property
    def status(self) -> str:
        if self.ratio is None:
            return "PENDIENTE"
        bad = self.ratio > RITE_LOSS + 1e-9 or self.condensation
        if self.power_w / 1000 > LIMIT_KW and self.loss_rite_w is not None and self.loss_w > self.loss_rite_w * 1.0001:
            bad = True
        return "NO CUMPLE" if bad else "CUMPLE"


def _tree(res):
    kids: Dict[str, List[str]] = {}
    for sid, s in res.segments.items():
        kids.setdefault(s.n_from, []).append(sid)
    term_at: Dict[str, List] = {}
    for t in res.terminals.values():
        term_at.setdefault(t.node, []).append(t)
    return kids, term_at


def _run(net, res, t_supply, t_amb, t_room, rh, wall_fn, outdoor):
    """{tramo: SegHeat}, {terminal: T}. Impulsión: del ventilador a las bocas; si no, de las bocas al ventilador."""
    st = net.settings
    supply = st.system in ("impulsion",)
    kids, term_at = _tree(res)
    td = dew_point(t_amb, rh)
    segs: Dict[str, SegHeat] = {}
    t_term: Dict[str, float] = {}
    t_fan = t_supply

    def through(sid: str, t_in: float) -> float:
        s = res.segments[sid]
        if s.section is None or s.q <= 0 or s.length <= 0:
            segs[sid] = SegHeat(sid, t_in, t_in, 0.0, t_amb)
            return t_in
        w = wall_fn(st, s)
        n = max(getattr(s.section, "n", 1), 1)
        ua, ts = ua_per_m(s.section, s.q, w, t_in, t_amb, outdoor)
        mcp = RHO * CP * s.q / 3600
        t_out = t_amb + (t_in - t_amb) * math.exp(-ua * n * s.length / mcp)
        ua2, ts2 = ua_per_m(s.section, s.q, w, (t_in + t_out) / 2, t_amb, outdoor)  # con la temperatura media
        t_out = t_amb + (t_in - t_amb) * math.exp(-ua2 * n * s.length / mcp)
        segs[sid] = SegHeat(sid, t_in, t_out, mcp * (t_in - t_out), ts2,
                            condensa=ts2 < td - 1e-6)
        return t_out

    if supply:
        def down(node: str, t: float):
            for tr in term_at.get(node, []):
                t_term[tr.id] = t
            for sid in kids.get(node, []):
                down(res.segments[sid].n_to, through(sid, t))
        down(net.source.node, t_supply)
    else:
        def up(node: str) -> tuple:
            """(caudal, temperatura mezclada) que sale del nodo hacia el ventilador."""
            flows = []
            for tr in term_at.get(node, []):
                t_term[tr.id] = t_room
                flows.append((tr.q, t_room))
            for sid in kids.get(node, []):
                q, t = up(res.segments[sid].n_to)
                flows.append((res.segments[sid].q or q, through(sid, t)))
            q = sum(f[0] for f in flows)
            return q, (sum(f[0] * f[1] for f in flows) / q if q > 0 else t_room)
        t_fan = up(net.source.node)[1]
    return segs, t_term, t_fan


def thermal(net, res, t_supply: float, t_amb: float, t_room: float, rh: float = 50.0) -> Thermal:
    """Pérdidas térmicas de la red calculada ``res``. Impulsión: ``t_supply`` a la salida del ventilador."""
    st = net.settings
    out = Thermal(st.system, t_supply, t_amb, t_room, rh)
    if net.source is None or not res.segments:
        out.notes.append("La red no tiene ventilador o tramos calculados: calcula la red primero")
        return out
    if any(s.section is None for s in res.segments.values()):
        out.notes.append("Hay tramos sin medida: se cuentan sin pérdidas")
    outdoor = getattr(st, "location", "interior") == "exterior"
    segs, t_term, out.t_fan = _run(net, res, t_supply, t_amb, t_room, rh, wall_of, outdoor)
    out.segments = segs
    out.loss_w = sum(abs(s.w) for s in segs.values())
    supply = st.system == "impulsion"
    out.power_w = RHO * CP * res.q_total / 3600 * abs((t_supply if supply else t_room) - (t_room if supply else t_supply))
    if supply:
        for t in sorted(res.terminals.values(), key=lambda t: t.name):
            tt = t_term.get(t.id, t_supply)
            full = t_room - t_supply
            out.terminals.append(TermHeat(t.id, t.name, t.q, tt, (tt - t_supply) / full if abs(full) > 1e-9 else 0.0))
        if out.power_w <= 0:
            out.notes.append("La temperatura de impulsión es la del local: no hay potencia que transportar")
    else:
        out.notes.append(f"Retorno o extracción: cada boca aspira a {t_room:.1f} °C (el local) y el aire llega al "
                         f"equipo a {out.t_fan:.1f} °C")
        if out.power_w <= 0:
            out.notes.append("Pon la temperatura del aire tratado del equipo distinta de la del local para "
                             "comparar con el 4 %")
    rsegs, _t, _f = _run(net, res, t_supply, t_amb, t_room, rh, rite_wall, outdoor)
    out.loss_rite_w = sum(abs(s.w) for s in rsegs.values())
    r = out.ratio
    if r is not None and r > RITE_LOSS:
        out.notes.append(f"Se pierde el {r:.1%} de la potencia (RITE: ≤ 4 %): más aislamiento o menos recorrido "
                         "por zonas no climatizadas")
    if out.power_w / 1000 > LIMIT_KW and out.loss_w > (out.loss_rite_w or 0) * 1.0001:
        out.notes.append(f"Más de {LIMIT_KW:g} kW: pierde más que con el aislamiento mínimo RITE "
                         f"({out.loss_rite_w:.0f} W): sube el espesor (IT 1.2.4.2.2)")
    if out.condensation:
        out.notes.append(f"{len(out.condensation)} tramos con la superficie por debajo del punto de rocío del ambiente "
                         f"({dew_point(t_amb, rh):.1f} °C): condensan; aíslalos o sube el espesor")
    return out
