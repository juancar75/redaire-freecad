# SPDX-License-Identifier: GPL-3.0-or-later
"""Compuertas cortafuegos de catálogo: KOOLAIR FDR-3G (circular) y FDS-3G (rectangular). Sin FreeCAD.

La compuerta toma la medida del conducto donde va (Ø o W×H nominal) y su ΔP sale de la ficha al caudal del tramo:

* FDR-3G: ΔP = k·Q^n, recta de cada diagrama de pérdida de carga del catálogo (digitalizada; DN 355 sin diagrama,
  interpolada entre 315 y 400). Si el Ø del conducto no es un DN del catálogo se toma el DN inmediato superior.
* FDS-3G: ζ = a·(W·H/((W−tw)·(H−th)) − 1) sobre la velocidad de paso Q/(W·H), ajustado a la tabla de selección de
  la ficha (error ≤ 2 Pa en sus 69 puntos).
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from typing import Optional

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs", "compuertas",
                    "koolair_fd_3g.json")
_CAT: dict = {}


def catalog() -> dict:
    if not _CAT:
        with open(PATH, encoding="utf-8") as f:
            _CAT.update(json.load(f))
    return _CAT


@dataclass
class Damper:
    label: str                      # «KOOLAIR FDR-3G DN 200» / «KOOLAIR FDS-3G 400x200»
    dp: Optional[float]             # Pa (None si no hay modelo)
    v: float                        # m/s de paso
    source: str
    warning: str = ""


def fdr_sizes():
    return sorted(int(d) for d in catalog()["fdr_3g"]["sizes"])


def select(shape: str, a: float, b: float, q_m3h: float) -> Damper:
    """Compuerta para un conducto circular (a = Ø) o rectangular (a × b, mm) con q m³/h."""
    cat = catalog()
    vmax = cat["v_max"]
    if shape == "circular":
        dns = fdr_sizes()
        dn = next((d for d in dns if d >= a - 0.5), None)
        if dn is None:
            return Damper(f"KOOLAIR FDR-3G (Ø{a:.0f} fuera de catálogo)", None, 0.0, cat["source"],
                          f"Ø{a:.0f} mayor que el DN {dns[-1]} del catálogo FDR-3G")
        m = cat["fdr_3g"]["sizes"][str(dn)]
        dp = m["k"] * q_m3h ** m["n"]
        v = q_m3h / 3600 / (math.pi * (dn / 1000) ** 2 / 4)
        src = f"{cat['source']}: {cat['fdr_3g']['note']}"
        w = "" if abs(dn - a) < 0.5 else f"Ø{a:.0f} no es un DN del catálogo: compuerta DN {dn} con reducciones"
        if m.get("interpolada"):
            w = (w + "; " if w else "") + "DN 355 sin diagrama en el catálogo: ΔP interpolada (VERIFICAR)"
        if v > vmax:
            w = (w + "; " if w else "") + f"{v:.1f} m/s > {vmax:g} m/s admisibles"
        return Damper(f"KOOLAIR FDR-3G DN {dn}", dp, v, src, w)
    fds = cat["fds_3g"]
    W, H = (a, b) if a >= b else (b, a)
    (w0, w1), (h0, h1) = fds["w"], fds["h"]
    if not (w0 <= W <= w1 and h0 <= H <= h1):
        return Damper(f"KOOLAIR FDS-3G ({a:.0f}x{b:.0f} fuera de catálogo)", None, 0.0, cat["source"],
                      f"{a:.0f}x{b:.0f} fuera del catálogo FDS-3G ({w0}-{w1} × {h0}-{h1} mm): varias compuertas o "
                      "consulta a KOOLAIR")
    # la lama gira sobre el lado largo: H es el lado corto (el que bloquea la lama)
    zeta = fds["a"] * (W * H / ((W - fds["tw"]) * (H - fds["th"])) - 1)
    v = q_m3h / 3600 / (W * H / 1e6)
    dp = zeta * 0.6 * v * v
    w = f"{v:.1f} m/s > {vmax:g} m/s admisibles" if v > vmax else ""
    return Damper(f"KOOLAIR FDS-3G {a:.0f}x{b:.0f}", dp, v, f"{cat['source']}: {fds['note']}", w)
