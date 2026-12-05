# SPDX-License-Identifier: GPL-3.0-or-later
"""Silenciadores circulares de catálogo (S&P SIL-CZ y SIL-CZO): pérdida de carga y atenuación.

Datos: ``redaire/catalogs/silenciadores/sp_sil.json`` (ficha S&P, págs. 662-663; ver su ``source``).
- ΔP: la ficha da 3 puntos (caudal, Pa) por diámetro; entre ellos se interpola en log-log (ley potencial);
  por debajo del primero, ΔP ∝ Q² (EXTRAPOLADO); por encima del último, fuera de catálogo (None).
- Selección automática del Ø (criterio RedAire, HIPÓTESIS): el menor cuyo caudal no pasa del punto de
  10 m/s de la ficha (``Q_POINT_AUTO``), salvo que el Ø del conducto sea mayor: entonces el del conducto.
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

PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "catalogs", "silenciadores", "sp_sil.json")
Q_POINT_AUTO = 1          # índice del punto de la ficha que limita la selección (0: 5 m/s, 1: 10 m/s, 2: 15 m/s)


@lru_cache(maxsize=1)
def catalog() -> dict:
    with open(PATH, encoding="utf-8") as f:
        return json.load(f)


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


def dp_at(family: str, dn: int, q: float):
    """(ΔP Pa o None, nota) del silenciador a caudal q (m³/h)."""
    sz = catalog()["families"][family]["sizes"][str(dn)]
    qs, dps = sz["q"], sz["dp"]
    if q <= 0:
        return 0.0, ""
    if q < qs[0]:
        return dps[0] * (q / qs[0]) ** 2, " — EXTRAPOLADO por debajo de la ficha (ΔP ∝ Q²)"
    if q > qs[-1] * 1.0001:
        return None, f" — fuera de catálogo (máx. {qs[-1]:.0f} m³/h)"
    for i in range(len(qs) - 1):
        if qs[i] <= q <= qs[i + 1]:
            t = math.log(q / qs[i]) / math.log(qs[i + 1] / qs[i])
            return math.exp(math.log(dps[i]) + t * (math.log(dps[i + 1]) - math.log(dps[i]))), ""
    return dps[-1], ""


def select(family: str, q: float, dn: Optional[int] = None, ld: float = 1.5,
           duct_d: Optional[float] = None) -> SilencerSel:
    """Silenciador de la familia para el caudal q: Ø fijo (``dn``) o automático."""
    fam = catalog()["families"][family]
    if dn is None:
        cands = sizes(family)
        dn = next((d for d in cands if q <= fam["sizes"][str(d)]["q"][Q_POINT_AUTO]), cands[-1])
        if duct_d:
            bigger = [d for d in cands if d >= duct_d - 1e-6]
            if bigger and bigger[0] > dn:
                dn = bigger[0]
    ld = min(fam["lengths_ld"], key=lambda x: abs(x - ld))
    dp, note = dp_at(family, dn, q)
    il = fam["sizes"][str(dn)]["insertion_loss"][f"{ld:.1f}"]
    att = dict(zip(fam["bands_hz"], il))
    return SilencerSel(family, dn, ld, dn * ld, q, dp, att, catalog()["source"] + note)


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
