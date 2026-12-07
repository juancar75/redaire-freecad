# SPDX-License-Identifier: GPL-3.0-or-later
"""Silenciadores circulares de catálogo (S&P SIL-CZ y SIL-CZO, Casals SIL-C y SIL-CN): pérdida de carga y atenuación.

Datos: todos los ``redaire/catalogs/silenciadores/*.json`` (cada familia lleva su ``source``).
- ΔP S&P: la ficha da 3 puntos (caudal, Pa) por diámetro y longitud (``dp_by_ld``: L = Ø×1 y Ø×2; Ø×1,5 es la
  media, HIPÓTESIS); entre ellos se interpola en log-log (ley potencial); por debajo del primero, ΔP ∝ Q²
  (EXTRAPOLADO); por encima del último, fuera de catálogo (None). El SIL-CZ no tiene ΔP en el catálogo: toma
  la del SIL-CZO (cota superior, ``dp_note`` de la familia).
- ΔP Casals (``dp_per_m``): Pa por metro de silenciador según la velocidad frontal (en la boca, Ø nominal), por
  la longitud; mismo criterio de interpolación y extrapolación.
- Selección automática del Ø (criterio RedAire, HIPÓTESIS): el menor cuyo caudal no pasa del punto de
  10 m/s de la ficha (``Q_POINT_AUTO``; Casals: velocidad frontal ≤ 10 m/s), salvo que el Ø del conducto sea
  mayor: entonces el del conducto.
- Atenuación (pérdida por inserción, dB por banda 125-8000 Hz) según la longitud L/D (1; 1,5; 2).
Sin FreeCAD.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Optional

DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "catalogs", "silenciadores")
PATH = os.path.join(DIR, "sp_sil.json")
Q_POINT_AUTO = 1          # índice del punto de la ficha que limita la selección (0: 5 m/s, 1: 10 m/s, 2: 15 m/s)
V_AUTO = 10.0             # m/s: velocidad frontal máxima de la selección automática (familias con dp_per_m)


@lru_cache(maxsize=1)
def catalog() -> dict:
    """Todas las familias de la carpeta; ``source`` es el de S&P (compatibilidad) y cada familia lleva el suyo."""
    out = {"source": "", "families": {}}
    for fn in sorted(os.listdir(DIR), key=lambda n: (n != "sp_sil.json", n)):     # S&P primero (la de siempre)
        if not fn.endswith(".json"):
            continue
        with open(os.path.join(DIR, fn), encoding="utf-8") as f:
            d = json.load(f)
        if fn == "sp_sil.json":
            out["source"] = d["source"]
        for name, fam in d["families"].items():
            fam.setdefault("source", d["source"])
            out["families"][name] = fam
    return out


def families() -> List[str]:
    return list(catalog()["families"])


def sizes(family: str) -> List[int]:
    return sorted(int(d) for d in catalog()["families"][family]["sizes"])


@dataclass
class SilencerSel:
    family: str
    dn: int
    ld: float
    length: float              # mm
    q: float                   # m³/h
    dp: Optional[float]        # Pa (None = fuera de catálogo)
    attenuation: Dict[int, float]
    source: str

    @property
    def label(self) -> str:
        return f"{self.family} {self.dn} L={self.length:.0f}"


def face_velocity(dn: float, q: float) -> float:
    """Velocidad frontal (m/s) en la boca de Ø nominal dn (mm)."""
    return q / 3600 / (math.pi * (dn / 1000) ** 2 / 4)


def _interp_loglog(xs, ys, x):
    """(y o None, nota): log-log entre puntos; ∝ x² por debajo; None por encima del último."""
    if x < xs[0]:
        return ys[0] * (x / xs[0]) ** 2, " — EXTRAPOLADO por debajo de la ficha (ΔP ∝ Q²)"
    if x > xs[-1] * 1.0001:
        return None, ""
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            t = math.log(x / xs[i]) / math.log(xs[i + 1] / xs[i])
            return math.exp(math.log(ys[i]) + t * (math.log(ys[i + 1]) - math.log(ys[i]))), ""
    return ys[-1], ""


def dp_at(family: str, dn: int, q: float, ld: float = 1.5):
    """(ΔP Pa o None, nota) del silenciador a caudal q (m³/h); ``ld`` = L/D."""
    fam = catalog()["families"][family]
    if q <= 0:
        return 0.0, ""
    if "dp_per_m" in fam:
        v = face_velocity(dn, q)
        vs, pm = [p[0] for p in fam["dp_per_m"]], [p[1] for p in fam["dp_per_m"]]
        dpm, note = _interp_loglog(vs, pm, v)
        if dpm is None:
            return None, f" — fuera de catálogo ({v:.1f} m/s; máx. {vs[-1]:g} m/s)"
        return dpm * dn * ld / 1000, note
    sz = fam["sizes"][str(dn)]
    qs = sz["q"]
    if "dp_by_ld" in sz:
        key = min(sz["dp_by_ld"], key=lambda k: abs(float(k) - ld))
        dps = sz["dp_by_ld"][key]
    else:
        dps = sz["dp"]
    extra = f" — {fam['dp_note']}" if fam.get("dp_note") else ""
    if q < qs[0]:
        return dps[0] * (q / qs[0]) ** 2, " — EXTRAPOLADO por debajo de la ficha (ΔP ∝ Q²)" + extra
    if q > qs[-1] * 1.0001:
        return None, f" — fuera de catálogo (máx. {qs[-1]:.0f} m³/h)"
    y, _n = _interp_loglog(qs, dps, q)
    return y, extra


def select(family: str, q: float, dn: Optional[int] = None, ld: float = 1.5,
           duct_d: Optional[float] = None) -> SilencerSel:
    """Silenciador de la familia para el caudal q: Ø fijo (``dn``) o automático."""
    fam = catalog()["families"][family]
    if dn is None:
        cands = sizes(family)
        if "dp_per_m" in fam:
            dn = next((d for d in cands if face_velocity(d, q) <= V_AUTO), cands[-1])
        else:
            dn = next((d for d in cands if q <= fam["sizes"][str(d)]["q"][Q_POINT_AUTO]), cands[-1])
        if duct_d:
            bigger = [d for d in cands if d >= duct_d - 1e-6]
            if bigger and bigger[0] > dn:
                dn = bigger[0]
    ld = min(fam["lengths_ld"], key=lambda x: abs(x - ld))
    dp, note = dp_at(family, dn, q, ld)
    il = fam["sizes"][str(dn)]["insertion_loss"][f"{ld:.1f}"]
    att = dict(zip(fam["bands_hz"], il))
    return SilencerSel(family, dn, ld, dn * ld, q, dp, att, fam["source"] + note)


def all_sizes() -> List[int]:
    """Ø de todas las familias (para la lista de la propiedad SilDiametro)."""
    return sorted({d for f in families() for d in sizes(f)})


def attenuation_text(label: str) -> str:
    """«2/7/20/14/12/8/6» (dB, 125-8000 Hz) a partir de la etiqueta «S&P SIL-CZ 630 L=945»; "" si no casa."""
    try:
        head, l_txt = label.rsplit(" L=", 1)
        family, dn = head.rsplit(" ", 1)
        fam = catalog()["families"][family]
        ld = min(fam["lengths_ld"], key=lambda x: abs(x - float(l_txt) / int(dn)))
        return "/".join(f"{v:g}" for v in fam["sizes"][dn]["insertion_loss"][f"{ld:.1f}"])
    except (ValueError, KeyError):
        return ""
