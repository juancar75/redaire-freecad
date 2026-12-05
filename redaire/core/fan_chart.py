# SPDX-License-Identifier: GPL-3.0-or-later
"""Curva del ventilador elegido con el punto de trabajo, para el informe (SVG, sin dependencias).

Dibuja las curvas del modelo del catálogo (cada ángulo, velocidad o rpm, en gris), la del ajuste elegido en
color, la curva de la red (Δp = Δp_trabajo · (Q/Q_trabajo)², discontinua) y el punto de trabajo: caudal de la red
y presión necesaria. Las curvas son las del catálogo del fabricante digitalizadas (ver ``source`` de cada
catálogo en catalogs/equipos)."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .equipment import families

Curve = List[Tuple[float, float]]


def model_curves(family: str, model: str, setting: Optional[str] = None) -> Dict[str, Curve]:
    """{ajuste: [(Q m³/h, p Pa)]} del modelo. En cajas por rpm, si el ajuste elegido no está dibujado, se añade
    escalado por semejanza (Q ∝ n, p ∝ n²) desde la curva dibujada más cercana, como en el cálculo."""
    cat = families().get(family)
    if not cat or model not in cat.get("models", {}):
        return {}
    md = cat["models"][model]
    if md.get("settings"):
        return {str(k): [tuple(p) for p in v] for k, v in md["settings"].items()}
    drawn = {float(k): v for k, v in md.get("rpm_curves", {}).items()} or \
        ({float(md["rpm_ref"]): md["curve"]} if md.get("curve") else {})
    out = {f"{k:.0f} rpm": [tuple(p) for p in v] for k, v in sorted(drawn.items())}
    if setting and setting.endswith("rpm") and setting not in out and drawn:
        n = float(setting.split()[0])
        n0 = min(drawn, key=lambda k: abs(k - n))
        out[setting] = [(q * n / n0, p * (n / n0) ** 2) for q, p in drawn[n0]]
    return out


def _nice(v: float) -> float:
    """Fondo de escala redondo (1, 2, 2,5 o 5 × 10ⁿ, en 5 divisiones)."""
    import math
    step = v / 5
    e = 10 ** math.floor(math.log10(step))
    for m in (1, 2, 2.5, 5, 10):
        if m * e >= step:
            return m * e * 5
    return v


def svg(family: str, model: str, setting: Optional[str], q: float, dp: Optional[float],
        w: int = 560, h: int = 340) -> str:
    """SVG con las curvas y el punto de trabajo ('' si no hay curvas del modelo)."""
    curves = model_curves(family, model, setting)
    if not curves:
        return ""
    qs = [x for c in curves.values() for x, _ in c] + [q]
    ps = [y for c in curves.values() for _, y in c] + [dp or 0.0]
    qmax, pmax = _nice(max(qs) * 1.05 or 1.0), _nice(max(ps) * 1.1 or 1.0)
    L, B, R, T = 56, 40, 26, 14
    X = lambda v: L + (w - L - R) * v / qmax          # noqa: E731
    Y = lambda v: h - B - (h - B - T) * v / pmax      # noqa: E731
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
           'font-family="sans-serif" font-size="11">',
           f'<rect x="{L}" y="{T}" width="{w - L - R}" height="{h - B - T}" fill="#fff" stroke="#999"/>']
    for k in range(6):                                   # rejilla y ejes
        qv, pv = qmax * k / 5, pmax * k / 5
        out.append(f'<line x1="{X(qv):.1f}" y1="{T}" x2="{X(qv):.1f}" y2="{h - B}" stroke="#eee"/>')
        out.append(f'<line x1="{L}" y1="{Y(pv):.1f}" x2="{w - R}" y2="{Y(pv):.1f}" stroke="#eee"/>')
        out.append(f'<text x="{X(qv):.1f}" y="{h - B + 14}" text-anchor="middle">{qv:.0f}</text>')
        out.append(f'<text x="{L - 4}" y="{Y(pv) + 4:.1f}" text-anchor="end">{pv:.0f}</text>')
    out.append(f'<text x="{(L + w - R) / 2:.0f}" y="{h - 6}" text-anchor="middle">Caudal (m³/h)</text>')
    out.append(f'<text x="12" y="{(T + h - B) / 2:.0f}" text-anchor="middle" '
               f'transform="rotate(-90 12 {(T + h - B) / 2:.0f})">Presión estática (Pa)</text>')
    for name, c in curves.items():
        sel = name == setting
        pts = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in c)
        out.append(f'<polyline points="{pts}" fill="none" stroke="{"#d96a00" if sel else "#9aa5b1"}" '
                   f'stroke-width="{2.5 if sel else 1}"/>')
        names = list(curves)
        if not (sel or name in (names[0], names[-1])):     # rótulo solo en la elegida y en las extremas
            continue
        x, y = c[0]
        out.append(f'<text x="{X(x) + 3:.1f}" y="{Y(y) - 3:.1f}" fill="{"#d96a00" if sel else "#777"}">'
                   f'{name}</text>')
    if dp and q > 0:                                     # curva de la red y punto de trabajo
        pts = " ".join(f"{X(q * t / 20):.1f},{Y(dp * (t / 20) ** 2):.1f}" for t in range(0, 25)
                       if dp * (t / 20) ** 2 <= pmax)
        out.append(f'<polyline points="{pts}" fill="none" stroke="#1667b8" stroke-dasharray="5 4"/>')
        out.append(f'<circle cx="{X(q):.1f}" cy="{Y(dp):.1f}" r="5" fill="#1667b8" stroke="#fff"/>')
        out.append(f'<text x="{X(q) + 8:.1f}" y="{Y(dp) + 4:.1f}" fill="#1667b8" font-weight="bold">'
                   f'{q:.0f} m³/h · {dp:.0f} Pa</text>')
    out.append("</svg>")
    return "\n".join(out)
