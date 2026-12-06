# SPDX-License-Identifier: GPL-3.0-or-later
"""Simular la red con el ventilador real: dónde trabaja y qué caudal llega de verdad a cada rejilla.

Sin FreeCAD. El cálculo dimensiona con los caudales de proyecto; aquí se hace al revés, como en una puesta en
marcha: con las medidas ya fijadas, cada elemento es una resistencia cuadrática ΔP = R·Q² (R sale de su ΔP y su
caudal de proyecto), las ramas en paralelo reparten el caudal según 1/√R y el ventilador trabaja donde su curva
corta la de la red completa. Criterio RedAire (método clásico de redes en árbol, sin norma con derechos):

* Sin equilibrar: cada rejilla con su ΔP de catálogo; las ramas cortas se llevan más aire.
* Equilibrada: cada rejilla con el exceso de presión que le falta para igualar a la crítica (lo que pondría una
  compuerta o la regulación de la rejilla, «Equilibrar redes»): en proyecto salen los caudales de cálculo.
* La fricción se toma cuadrática (exponente 2 en vez de ≈ 1,9): error de 1-2 % en el reparto.
* Desviación de una rejilla de más del ±10 % sobre su caudal de proyecto: se marca (criterio RedAire, VERIFICAR
  con la tolerancia de la recepción que se pida).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

TOL = 0.10
EPS = 1e-12


@dataclass
class TermSim:
    id: str
    name: str
    q_design: float
    q: float

    @property
    def deviation(self) -> float:
        return (self.q / self.q_design - 1) if self.q_design else 0.0

    @property
    def ok(self) -> bool:
        return abs(self.deviation) <= TOL + 1e-9


@dataclass
class Simulation:
    balanced: bool
    q_fan: Optional[float] = None              # m³/h
    p_fan: Optional[float] = None              # Pa
    q_design: float = 0.0
    p_design: Optional[float] = None
    terminals: List[TermSim] = field(default_factory=list)
    segments: Dict[str, float] = field(default_factory=dict)    # caudal simulado por tramo
    notes: List[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if self.q_fan is None:
            return "PENDIENTE"
        return "CUMPLE" if all(t.ok for t in self.terminals) else "REVISAR"

    def worst(self) -> Optional[TermSim]:
        return max(self.terminals, key=lambda t: abs(t.deviation)) if self.terminals else None


def _r(dp: Optional[float], q: float) -> float:
    return max(dp or 0.0, 0.0) / (q * q) if q > 0 else 0.0


def _parallel(rs: Sequence[float]) -> float:
    """R equivalente de ramas en paralelo con ΔP = R·Q²."""
    g = 0.0
    for r in rs:
        if r <= EPS:
            return 0.0
        g += 1 / math.sqrt(r)
    return 1 / (g * g) if g > 0 else float("inf")


def operating_point(curve: Sequence[Tuple[float, float]], r_total: float) -> Optional[Tuple[float, float]]:
    """Corte de la curva del ventilador con ΔP = R·Q² (interpolación lineal en la curva)."""
    pts = sorted((float(q), float(p)) for q, p in curve)
    if len(pts) < 2 or r_total <= 0:
        return None
    g = lambda q, q0, p0, q1, p1: (p0 + (p1 - p0) * (q - q0) / (q1 - q0)) - r_total * q * q  # noqa: E731
    for (q0, p0), (q1, p1) in zip(pts, pts[1:]):
        if q1 <= q0:
            continue
        if g(q0, q0, p0, q1, p1) >= 0 >= g(q1, q0, p0, q1, p1):
            lo, hi = q0, q1
            for _ in range(80):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if g(mid, q0, p0, q1, p1) > 0 else (lo, mid)
            q = (lo + hi) / 2
            return q, r_total * q * q
    return None


def simulate(net, res, curve: Sequence[Tuple[float, float]], balanced: bool = False) -> Simulation:
    """Simulación de la red calculada ``res`` con la curva del ventilador (Q m³/h, p Pa)."""
    sim = Simulation(balanced, q_design=res.q_total, p_design=res.fan_dp_required)
    if not curve:
        sim.notes.append("Sin curva del ventilador: elige un modelo de catálogo o escribe su curva")
        return sim
    if res.fan_dp_required is None:
        sim.notes.append("La red está incompleta (piezas o rejillas PENDIENTES): no se puede simular")
        return sim
    root = net.source.node
    kids: Dict[str, List[str]] = {}
    for sid, s in res.segments.items():
        kids.setdefault(s.n_from, []).append(sid)
    term_at: Dict[str, List] = {}
    for t in res.terminals.values():
        term_at.setdefault(t.node, []).append(t)
    pending = [s.id for s in res.segments.values() if s.dp_fittings is None]
    if pending:
        sim.notes.append(f"{len(pending)} tramos con piezas PENDIENTES: cuentan solo con su fricción")

    r_seg = {sid: _r(s.dp_friction + (s.dp_fittings or 0.0), s.q) for sid, s in res.segments.items()}

    def r_term(t) -> float:
        dp = (t.dp_terminal or 0.0) + (t.imbalance or 0.0 if balanced else 0.0)
        return _r(dp, t.q)

    memo: Dict[str, float] = {}

    def r_node(n: str) -> float:
        if n not in memo:
            branches = [r_seg[sid] + r_node(res.segments[sid].n_to) for sid in kids.get(n, [])]
            branches += [r_term(t) for t in term_at.get(n, [])]
            memo[n] = _parallel(branches) if branches else float("inf")
        return memo[n]

    r_net = r_node(root)
    r_src = _r(net.source.extra_dp, res.q_total)
    op = operating_point(curve, r_net + r_src)
    if op is None:
        sim.notes.append("La curva del ventilador no corta la de la red: el ventilador no puede con ella "
                         "(o le sobra tanto que se sale de la curva dibujada)")
        return sim
    sim.q_fan, sim.p_fan = op

    def split(n: str, q: float):
        p = r_node(n) * q * q
        for sid in kids.get(n, []):
            rb = r_seg[sid] + r_node(res.segments[sid].n_to)
            qb = math.sqrt(p / rb) if rb > EPS else q
            sim.segments[sid] = qb
            split(res.segments[sid].n_to, qb)
        for t in term_at.get(n, []):
            rt = r_term(t)
            qt = math.sqrt(p / rt) if rt > EPS else q
            sim.terminals.append(TermSim(t.id, t.name, t.q, qt))

    split(root, sim.q_fan)
    sim.terminals.sort(key=lambda t: t.name)
    if not balanced and any(not t.ok for t in sim.terminals):
        sim.notes.append("Sin equilibrar hay rejillas fuera del ±10 %: «Equilibrar redes» pone las compuertas "
                         "que lo corrigen")
    dq = sim.q_fan / sim.q_design - 1 if sim.q_design else 0.0
    if abs(dq) > TOL:
        sim.notes.append(f"El ventilador da un {dq:+.0%} del caudal de proyecto: "
                         + ("baja su ajuste (ángulo, velocidad o variador) o elige un modelo menor"
                            if dq > 0 else "sube su ajuste o elige un modelo mayor"))
    return sim
