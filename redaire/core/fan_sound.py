# SPDX-License-Identifier: GPL-3.0-or-later
"""Potencia sonora de un ventilador por bandas de octava (63-8000 Hz): aspiración, descarga y radiado.

Sin FreeCAD. De dónde sale el espectro, por orden:

1. El que escribe el técnico en el ventilador (propiedad *EspectroLwA*: 8 valores LwA por banda, de la ficha).
2. La ficha del selector del fabricante guardada en el catálogo (``"sound"`` de cada modelo: ajuste, punto
   (caudal, presión estática) y LwA por banda en aspiración, descarga y, si la da, radiado).
3. Estimado por semejanza a partir de las fichas de la misma serie y del mismo número de polos (si no hay, de
   la serie): nivel específico  Ls = LwA − 10·lg(q/1 m³/s) − 20·lg(p/1 Pa)  medio de las fichas y forma media
   del espectro (criterio RedAire, ESTIMADO: VERIFICAR con la ficha del modelo elegido).

Paso de la ficha al punto de trabajo (mismo modelo, otro punto): + 10·lg(q/q₀) + 20·lg(p/p₀) en cada banda,
la misma ley de semejanza (ESTIMADO si el punto se aparta más de un 20 % del de la ficha).

Si la ficha da solo la aspiración (CHGT), la descarga se toma igual (axial en línea, HIPÓTESIS: VERIFICAR).
Las fichas de S&P dan LwA (ponderado A) por banda; para la atenuación se pasa a Lw con la ponderación A.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from . import equipment as eq

BANDS = (63, 125, 250, 500, 1000, 2000, 4000, 8000)
#: ponderación A por banda (IEC 61672-1), dB
A_WEIGHT = (-26.2, -16.1, -8.6, -3.2, 0.0, 1.2, 1.0, -1.1)
SIDES = ("aspiracion", "descarga", "radiado")
SIDE_LABELS = {"aspiracion": "aspiración", "descarga": "descarga", "radiado": "radiado (envolvente)"}
FAR = 0.20       # más de un 20 % fuera del punto de la ficha: ESTIMADO


def total(levels: Sequence[Optional[float]]) -> Optional[float]:
    """Suma energética de varios niveles (dB). None si no hay ninguno."""
    vals = [v for v in levels if v is not None]
    if not vals:
        return None
    return 10 * math.log10(sum(10 ** (v / 10) for v in vals))


def to_lw(lwa: Sequence[float]) -> List[float]:
    """LwA por banda → Lw (sin ponderar)."""
    return [v - a for v, a in zip(lwa, A_WEIGHT)]


def to_lwa(lw: Sequence[float]) -> List[float]:
    """Lw por banda → LwA por banda."""
    return [v + a for v, a in zip(lw, A_WEIGHT)]


def _shift(q: float, p: float, q0: float, p0: float) -> float:
    return 10 * math.log10(q / q0) + 20 * math.log10(p / p0)


def specific_level(lwa_total: float, q: float, p: float) -> float:
    """Ls = LwA − 10·lg(q en m³/s) − 20·lg(p en Pa)."""
    return lwa_total - 10 * math.log10(q / 3600.0) - 20 * math.log10(p)


@dataclass
class FanSound:
    """Espectro de un ventilador en su punto de trabajo."""
    lwa: Dict[str, List[float]] = field(default_factory=dict)    # lado → LwA por banda
    status: str = "PENDIENTE"         # FICHA | ESTIMADO | PROPIO | PENDIENTE
    source: str = ""
    notes: List[str] = field(default_factory=list)

    def lw(self, side: str) -> Optional[List[float]]:
        """Lw (sin ponderar) del lado pedido, o None."""
        v = self.lwa.get(side)
        return to_lw(v) if v else None

    def total_a(self, side: str) -> Optional[float]:
        return total(self.lwa.get(side) or [])


def _entries(family: str, model: Optional[str]) -> List[dict]:
    md = eq.families().get(family, {}).get("models", {}).get(model or "", {})
    return list(md.get("sound") or [])


def _family_entries(family: str, poles: Optional[int]) -> List[dict]:
    """Fichas de la serie (las del mismo nº de polos si las hay)."""
    models = eq.families().get(family, {}).get("models", {})
    same, every = [], []
    for md in models.values():
        for e in md.get("sound") or []:
            every.append(e)
            if poles and md.get("poles") == poles:
                same.append(e)
    return same or every


def from_catalog(family: str, model: Optional[str], setting: Optional[str], q: float, p: float) -> FanSound:
    """Espectro del ventilador de catálogo en su punto (q m³/h, p Pa de presión estática)."""
    out = FanSound()
    if not family or q <= 0 or not p or p <= 0:
        out.notes.append("Sin punto de trabajo: calcula la red antes")
        return out
    own = _entries(family, model)
    if own:
        e = min(own, key=lambda e: (e.get("setting") != setting, abs(math.log(q / e["q"]))))
        d = _shift(q, p, e["q"], e["ps"])
        far = abs(q / e["q"] - 1) > FAR or abs(p / e["ps"] - 1) > FAR or e.get("setting") != setting
        out.lwa = {s: [round(v + d, 1) for v in vals] for s, vals in e["lwa"].items()}
        out.status = "ESTIMADO" if far else "FICHA"
        out.source = (f"{e['source']}: {model} {e.get('setting', '')} a {e['q']:.0f} m³/h y {e['ps']:.0f} Pa"
                      + (f", llevado al punto ({d:+.1f} dB por semejanza)" if abs(d) >= 0.05 else ""))
        if far:
            out.notes.append("Punto de trabajo lejos del de la ficha: ESTIMADO por semejanza (VERIFICAR con la ficha)")
    else:
        md = eq.families().get(family, {}).get("models", {}).get(model or "", {})
        refs = _family_entries(family, md.get("poles"))
        if not refs:
            out.notes.append(f"{family} no trae datos acústicos: escribe el espectro LwA de la ficha en el "
                             "ventilador (EspectroLwA)")
            return out
        lwa = {}
        for side in SIDES:
            rows = [e for e in refs if side in e["lwa"]]
            if not rows:
                continue
            ls = sum(specific_level(total(e["lwa"][side]), e["q"], e["ps"]) for e in rows) / len(rows)
            shape = [sum(e["lwa"][side][i] - total(e["lwa"][side]) for e in rows) / len(rows)
                     for i in range(len(BANDS))]
            tot = ls + 10 * math.log10(q / 3600.0) + 20 * math.log10(p)
            # la forma media no suma exactamente 0 dB: se reajusta al total
            corr = tot - total([tot + s for s in shape])
            lwa[side] = [round(tot + s + corr, 1) for s in shape]
        out.lwa = lwa
        out.status = "ESTIMADO"
        out.source = (f"Estimado con las {len(refs)} fichas EasyVent de la serie {family} (nivel específico y "
                      "forma media del espectro)")
        out.notes.append(f"{model}: sin ficha acústica; ESTIMADO por semejanza con la serie (VERIFICAR con la "
                         "ficha EasyVent del modelo)")
    if "descarga" not in out.lwa and "aspiracion" in out.lwa:
        out.lwa["descarga"] = list(out.lwa["aspiracion"])
        out.notes.append("La ficha solo da la aspiración: descarga igual (axial en línea, HIPÓTESIS: VERIFICAR)")
    return out


def from_user(values: Sequence[float], side: str = "descarga") -> Optional[FanSound]:
    """Espectro escrito por el técnico: 8 valores LwA (63-8000 Hz); el mismo para aspiración y descarga."""
    vals = [float(v) for v in values or []]
    if len(vals) != len(BANDS):
        return None
    return FanSound({"aspiracion": vals, "descarga": list(vals)}, "PROPIO",
                    "Espectro LwA escrito por el técnico (de la ficha del fabricante)",
                    ["Mismo espectro en aspiración y descarga (VERIFICAR con la ficha si da los dos)"])
