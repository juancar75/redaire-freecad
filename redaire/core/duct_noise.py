# SPDX-License-Identifier: GPL-3.0-or-later
"""Ruido del ventilador que llega por el conducto a cada boca: potencia sonora radiada en el local, por bandas.

Sin FreeCAD. Estructura de la UNE-EN 12354-5:2024, apartado 6.2.2.2 y anexo E (solo se citan; el texto de la
norma no se reproduce):

  L_W,r = L_W,d − Σ ΔL_W − D_t,io                       (fórmulas 11-12 y E.1-E.3)

* L_W,d: potencia del ventilador en el conducto (descarga en impulsión y expulsión, aspiración en retorno,
  extracción y admisión), por bandas (core/fan_sound.py).
* ΔL_W de cada elemento del camino:
  - silenciador: su pérdida por inserción D_i (E.3), de la ficha S&P;
  - derivación: reparto de la potencia en proporción a la sección de cada salida, 10·lg(S_salida/ΣS_salidas)
    (reparto energético con la misma intensidad en las salidas, criterio RedAire);
  - codo (E.1, por unidad): la norma remite a VDI 2081 / ASHRAE para sus valores; se toma la tabla 7-6 de la
    UFC 3-450-01 (2003), de dominio público: codo sin revestir, todos los tamaños (también en panel de lana,
    del lado de la seguridad);
  - tramos rectos (E.2, por metro): 0 dB (del lado de la seguridad) salvo la atenuación por metro que dé el
    técnico (de la ficha del fabricante).
* D_t,io: reflexión final de la abertura (E.4) = 10·lg(1 + Ω/(4·k₀²·S)), con Ω el ángulo sólido (techo o
  pared 2π) y S la sección de la boca.

No incluye el ruido regenerado por el aire en codos y derivaciones (se limita con las velocidades del NC).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from .fan_sound import BANDS
from .model import POSITIVE_SYSTEMS

C0 = 343.0                     # m/s, velocidad del sonido a 20 °C
#: pérdida de un codo sin aislar por dentro, todos los tamaños, 63-8000 Hz (dB): UFC 3-450-01 (2003) / TM 5-805-4,
#: tabla 7-6 (documento del Gobierno de EE. UU., de dominio público)
ELBOW_UNLINED = (1.0, 2.0, 3.0, 3.0, 3.0, 3.0, 3.0, 3.0)
SRC_ELBOW = "UFC 3-450-01 (2003), tabla 7-6, codos sin revestir"
ELBOW_MIN_DEG = 60.0           # cambios de dirección menores no cuentan como codo (criterio RedAire)
SRC = "UNE-EN 12354-5:2024, 6.2.2.2 y anexo E (E.1-E.4)"
#: ángulo sólido de radiación de la boca (E.4/E.5)
OMEGA = {"en el aire": 4 * math.pi, "techo o pared": 2 * math.pi, "encuentro techo-pared": math.pi,
         "rincón": math.pi / 2}


def end_reflection(area_m2: float, omega: float = 2 * math.pi) -> List[float]:
    """D_t,io por banda (dB): reflexión final de una abertura de sección ``area_m2`` (E.4)."""
    out = []
    for f in BANDS:
        k = 2 * math.pi * f / C0
        out.append(10 * math.log10(1 + omega / (4 * k * k * max(area_m2, 1e-4))))
    return out


def fan_side(system: str) -> str:
    """Lado del ventilador que da a la red: descarga en impulsión/expulsión, aspiración en el resto."""
    return "descarga" if system in POSITIVE_SYSTEMS else "aspiracion"


@dataclass
class Step:
    what: str
    db: List[float]             # dB que se restan en cada banda


@dataclass
class Path:
    terminal: str
    lw_duct: List[float]                        # L_W,d del ventilador
    steps: List[Step] = field(default_factory=list)
    lw_room: List[float] = field(default_factory=list)   # L_W,r radiado por la boca
    notes: List[str] = field(default_factory=list)


def _silencer_il(detail: str) -> Optional[Dict[int, float]]:
    from . import silencers as sil
    txt = sil.attenuation_text(detail.split(": ")[-1]) if detail else ""
    if not txt:
        return None
    fam = sil.catalog()["families"]
    bands = next(iter(fam.values()))["bands_hz"]
    return dict(zip(bands, [float(v) for v in txt.split("/")]))


def path(net, res, term_id: str, fan_lw: Sequence[float], place: str = "techo o pared",
         lining_db_m: Optional[Sequence[float]] = None) -> Path:
    """Potencia que radia la boca ``term_id`` por el ruido del ventilador (dB por banda, sin ponderar)."""
    t = res.terminals[term_id]
    p = Path(t.name, list(fan_lw))
    lw = list(fan_lw)
    children: Dict[str, List[str]] = {}
    for sid, s in res.segments.items():
        children.setdefault(s.n_from, []).append(sid)

    def area(sid):
        sec = res.segments[sid].section
        return sec.area_m2 if sec is not None else None

    length = 0.0
    for sid in t.route:
        s = res.segments[sid]
        # derivación al entrar en este tramo: reparto por secciones de las salidas del nudo
        outs = children.get(s.n_from, [])
        if len(outs) > 1:
            areas = [area(o) for o in outs]
            if all(a for a in areas) and area(sid):
                d = -10 * math.log10(area(sid) / sum(areas))
                p.steps.append(Step(f"derivación en {s.n_from} ({len(outs)} salidas)", [d] * len(BANDS)))
            else:
                d = -10 * math.log10(1 / len(outs))
                p.steps.append(Step(f"derivación en {s.n_from} (sin medidas: a partes iguales)", [d] * len(BANDS)))
        for fid in getattr(s, "fittings", []) or []:
            f = res.fittings.get(fid)
            if f is not None and getattr(f, "kind", "") == "codo" and abs(getattr(f, "angle", 0.0)) >= ELBOW_MIN_DEG:
                p.steps.append(Step(f"codo {fid} ({SRC_ELBOW})", list(ELBOW_UNLINED)))
                continue
            if f is None or getattr(f, "kind", "") != "adicional":
                continue
            il = _silencer_il(getattr(f, "detail", ""))
            if il:
                db = [il.get(hz, 0.5 * il.get(125, 0.0) if hz == 63 else 0.0) for hz in BANDS]
                p.steps.append(Step(f"silenciador {f.detail.split(': ')[-1]}", db))
        length += float(getattr(s, "length", 0.0) or 0.0)
    if lining_db_m and len(lining_db_m) == len(BANDS) and length > 0:
        p.steps.append(Step(f"atenuación del conducto ({length:.1f} m, dato del técnico)",
                            [v * length for v in lining_db_m]))
    else:
        p.notes.append("Tramos rectos sin atenuación (0 dB, del lado de la seguridad): la UNE-EN 12354-5 remite a "
                       "VDI 2081 / ASHRAE para sus valores. Codos: UFC 3-450-01, tabla 7-6")
    last = res.segments[t.route[-1]] if t.route else None
    a = area(t.route[-1]) if last is not None else None
    if a:
        p.steps.append(Step(f"reflexión final de la boca ({a * 1e4:.0f} cm², {place})",
                            end_reflection(a, OMEGA.get(place, 2 * math.pi))))
    for st in p.steps:
        lw = [v - d for v, d in zip(lw, st.db)]
    p.lw_room = lw
    return p
