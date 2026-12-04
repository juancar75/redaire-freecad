# SPDX-License-Identifier: GPL-3.0-or-later
"""Equilibrado de la red: cuánto hay que estrangular cada ramal que no es el crítico para que todos los
terminales den su caudal de proyecto con la presión del ventilador.

Por terminal, el exceso de presión que tiene su ramal (``imbalance`` = ΔP del camino crítico − ΔP de su
camino) se quita así:

1. **Apertura del terminal**, si su catálogo trae las curvas de regulación («aperturas», p. ej. el núcleo de
   las bocas KOOLAIR KVE): la apertura más cerrada cuyo ΔP extra no pasa del exceso. Su LwA sale de la misma
   curva (se avisa si supera el límite del terminal).
2. **Compuerta de regulación** en el tramo que llega al terminal, con lo que quede: mariposa (SMACNA 1990,
   tabla 14-18 A circular / B rectangular), ángulo que da C = resto / Pv del tramo, interpolado en la tabla.
   Si ni a 60° (último dato de la tabla) llega, se avisa: hay que revisar el trazado o poner un diafragma.

Tolerancia (criterio RedAire, VERIFICAR): un ramal está equilibrado si su exceso no pasa del 5 % del ΔP del
camino crítico ni de 2 Pa como mínimo; el caudal varía con la raíz de la presión, así que eso supone ~2,5 %
de caudal. No hay norma que fije esta tolerancia: la UNE-EN 12599 da las tolerancias de medida en la puesta en
marcha, no del cálculo.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

TOL_FRACTION = 0.05          # del ΔP crítico (criterio RedAire)
TOL_MIN_PA = 2.0
DAMPER_METHOD = "mariposa"


@dataclass
class BalanceItem:
    terminal: str                       # rótulo del terminal
    terminal_id: str
    excess: float                       # Pa que sobran en su ramal
    opening: str = ""                   # apertura elegida del terminal ('' = sin curvas en su catálogo)
    opening_dp: float = 0.0             # Pa que quita esa apertura (sobre la abierta)
    opening_lwa: Optional[float] = None
    segment: str = ""                   # tramo con la compuerta
    damper_angle: Optional[float] = None
    damper_k: Optional[float] = None
    damper_dp: float = 0.0              # Pa que quita la compuerta
    residual: float = 0.0               # Pa que quedan sin quitar
    notes: List[str] = field(default_factory=list)
    source: str = ""

    @property
    def action(self) -> str:
        parts = []
        if self.opening:
            parts.append(f"apertura {self.opening} (−{self.opening_dp:.1f} Pa)")
        if self.damper_angle is not None:
            parts.append(f"compuerta en {self.segment} a {self.damper_angle:.0f}° (−{self.damper_dp:.1f} Pa)")
        return "; ".join(parts) or "sin regulación"


@dataclass
class Balance:
    tolerance: float
    items: List[BalanceItem]
    ok: List[str]                       # terminales ya equilibrados (dentro de tolerancia)

    @property
    def dampers(self) -> List[BalanceItem]:
        return [i for i in self.items if i.damper_angle is not None]

    @property
    def unresolved(self) -> List[BalanceItem]:
        return [i for i in self.items if i.residual > self.tolerance]


def _interp_log(pts: List[Tuple[float, float, float]], q: float) -> Optional[Tuple[float, float]]:
    """(ΔP, LwA) de una curva de apertura [[Q, ΔP, LwA]...] a caudal q (ΔP log-log, como core/terminals).
    None fuera de la curva (sin extrapolar)."""
    pts = sorted(pts)
    if not pts or q < pts[0][0] * 0.9999 or q > pts[-1][0] * 1.0001:
        return None
    for i in range(1, len(pts)):
        if q <= pts[i][0]:
            (q0, d0, l0), (q1, d1, l1) = pts[i - 1], pts[i]
            t = math.log(q / q0) / math.log(q1 / q0) if q1 != q0 else 0.0
            return math.exp(math.log(d0) + t * (math.log(d1) - math.log(d0))), l0 + t * (l1 - l0)
    return pts[-1][1], pts[-1][2]


def openings(model: str, size: str, q: float) -> Dict[str, Tuple[float, float]]:
    """{apertura: (ΔP, LwA)} del terminal a caudal q, de las curvas de su catálogo ({} si no las trae)."""
    from . import terminals as tcat
    cat = tcat.catalogs().get(model) or {}
    for g in cat.get("groups", []):
        if size and size.replace(" ", "").lower() in [s.lower() for s in g.get("sizes", [])]:
            out = {}
            for name, pts in (g.get("aperturas") or {}).items():
                v = _interp_log(pts, q)
                if v is not None:
                    out[name] = v
            return out
    return {}


def damper_angle(k_needed: float, shape: str) -> Tuple[Optional[float], Optional[float], str]:
    """Ángulo de una mariposa que da el coeficiente pedido (SMACNA 14-18 A/B, interpolando en la tabla).
    Devuelve (ángulo, C, nota); ángulo None si la tabla no llega."""
    from .smacna_fittings import DAMPER_ANGLE, DAMPER_BUTTERFLY_RECT, DAMPER_BUTTERFLY_ROUND
    if shape not in ("circular", "rectangular"):
        return None, None, "la tabla 14-18 no da mariposa en conducto oval"
    ks = DAMPER_BUTTERFLY_ROUND if shape == "circular" else DAMPER_BUTTERFLY_RECT
    tab = "14-18 A" if shape == "circular" else "14-18 B"
    if k_needed <= ks[0]:
        return 0.0, ks[0], f"SMACNA 1990 tabla {tab}: basta con la compuerta abierta"
    if k_needed > ks[-1]:
        return None, ks[-1], (f"SMACNA 1990 tabla {tab}: haría falta C = {k_needed:.0f} y la tabla llega a "
                              f"{ks[-1]:g} a {DAMPER_ANGLE[-1]}°: revisa el trazado o pon un diafragma")
    for i in range(1, len(ks)):
        if k_needed <= ks[i]:
            a0, a1, k0, k1 = DAMPER_ANGLE[i - 1], DAMPER_ANGLE[i], ks[i - 1], ks[i]
            t = math.log(k_needed / k0) / math.log(k1 / k0)           # C crece de forma exponencial con el ángulo
            return a0 + t * (a1 - a0), k_needed, f"SMACNA 1990 tabla {tab}, interpolado"
    return None, None, ""


def balance(res, air_temp: float = 20.0, tol: Optional[float] = None) -> Optional[Balance]:
    """Equilibrado de una red calculada (None si falta el camino crítico)."""
    from .friction import dynamic_pressure
    if res.dp_critical is None:
        return None
    tol = max(TOL_MIN_PA, TOL_FRACTION * res.dp_critical) if tol is None else tol
    items, ok = [], []
    for tid, t in res.terminals.items():
        if t.critical or t.imbalance is None:
            continue
        name = t.name or tid
        if t.imbalance <= tol:
            ok.append(name)
            continue
        it = BalanceItem(name, tid, t.imbalance)
        left = t.imbalance
        if t.model != "manual" and t.dp_terminal is not None:
            ops = openings(t.model, t.size, t.q)
            if ops:
                full = max(ops.values(), key=lambda v: -v[0])          # la más abierta = la de menos ΔP
                cand = [(n, dp - full[0], lw) for n, (dp, lw) in ops.items() if dp - full[0] <= left + tol]
                if cand:
                    n, extra, lw = max(cand, key=lambda c: c[1])
                    if extra > 0.05:
                        it.opening, it.opening_dp, it.opening_lwa = n, extra, lw
                        left -= extra
                        it.source = "curvas de regulación del catálogo del terminal"
        if left > tol:
            sid = t.route[-1] if t.route else ""
            sr = res.segments.get(sid)
            if sr is None or sr.section is None or not sr.v:
                it.notes.append("sin tramo calculado para la compuerta")
            else:
                pv = dynamic_pressure(sr.v, air_temp)
                ang, k, note = damper_angle(left / pv, sr.section.shape)
                it.segment = sid
                if ang is None:
                    it.notes.append(note)
                else:
                    it.damper_angle, it.damper_k = ang, k
                    it.damper_dp = k * pv
                    left -= it.damper_dp
                    it.source = (it.source + "; " if it.source else "") + note
        it.residual = max(left, 0.0)
        items.append(it)
    return Balance(tol, items, ok)
