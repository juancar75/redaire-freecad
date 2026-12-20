# SPDX-License-Identifier: GPL-3.0-or-later
"""Caudal de los locales climatizados (oficinas, colegios, gimnasios, residencias): de la superficie del local a
su caudal de aire exterior y al de cada difusor. Sin FreeCAD.

Juancar (2026-12-20, ambiente de oficinas): «caudal por local según ocupación e IDA». Cadena:

1. **Ocupación**: la del proyecto (personas) o, si no se da, la de cálculo del CTE DB-SI, SI 3, tabla 2.1
   (m² útiles por persona según la zona; ``core/usos.REGLAS``). Es la ocupación de evacuación: se dice siempre que
   es estimada para que el técnico ponga la real si la conoce.
2. **Aire exterior mínimo**: RITE IT 1.1.4.2.3, método A (tabla 1.4.2.1): l/s por persona según la categoría IDA
   del uso (IT 1.1.4.2.2): IDA 2 12,5 l/s; IDA 3 8 l/s.
3. **Caudal del local**: el mayor del aire exterior y del que dé el técnico por carga térmica (``carga_m3h``). El
   RITE solo fija el aire exterior; el de la carga sale del cálculo de cargas, que RedAire no hace.
4. **Reparto**: el caudal del local, a partes iguales entre sus difusores de impulsión, redondeado a 10 m³/h por
   arriba (criterio RedAire, como el reparto del garaje y de las zonas comunes).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional

from .usos import REGLAS, SRC_IDA, SRC_OCC, SRC_QPER, SRC_VIV

SRC_REPARTO = "reparto a partes iguales entre los difusores del local, redondeado a 10 m³/h (criterio RedAire)"


@dataclass
class CaudalLocal:
    """Resultado del caudal de un local."""
    personas: int = 0
    estimada: bool = False          # ocupación del DB-SI (no del proyecto)
    aire_exterior_m3h: float = 0.0
    q_m3h: float = 0.0              # caudal del local (el mayor de aire exterior y carga)
    how: str = ""
    notes: List[str] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)


def zonas(ambiente: str) -> List[str]:
    """Zonas de ocupación del DB-SI que aplican al uso (la primera, la de partida)."""
    r = REGLAS.get(ambiente)
    return [o.zona for o in r.ocupaciones] if r else []


def caudal_local(ambiente: str, area_m2: float, personas: int = 0, zona: str = "",
                 carga_m3h: float = 0.0) -> CaudalLocal:
    """Caudal del local (ver el docstring del módulo). ``zona``: la del DB-SI (la de partida si no se da)."""
    out = CaudalLocal()
    r = REGLAS.get(ambiente)
    if r is None:                                   # viviendas: la calidad de aire la da el HS 3
        out.notes.append("En viviendas la calidad del aire interior se cumple con el CTE DB-HS 3: el caudal del "
                         "local es el de la carga térmica que escribas")
        out.sources.append(SRC_VIV)
        out.q_m3h = max(0.0, carga_m3h)
        out.how = f"carga térmica {carga_m3h:.0f} m³/h" if carga_m3h > 0 else "sin caudal"
        return out
    occ = next((o for o in r.ocupaciones if o.zona == zona), r.ocupaciones[0])
    if personas > 0:
        pers, txt = int(personas), f"{int(personas)} personas (dato del proyecto)"
    elif area_m2 > 0:
        pers = max(1, math.ceil(area_m2 / occ.m2_persona - 1e-9))
        txt = f"{pers} personas ({area_m2:.1f} m² / {occ.m2_persona:g} m²/persona, {occ.zona})"
        out.estimada = True
        out.sources.append(SRC_OCC)
        out.notes.append("Ocupación de evacuación del DB-SI (la máxima): si el proyecto fija otra, escríbela en "
                         "«Personas»")
    else:
        out.notes.append("Falta el área del local o su ocupación (personas)")
        return out
    out.personas = pers
    ls = pers * r.ls_persona
    out.aire_exterior_m3h = round(ls * 3.6, 1)
    out.sources[:0] = [SRC_IDA, SRC_QPER]
    how = f"IDA {r.ida} ({r.por_que}): {r.ls_persona:g} l/s·persona × {txt} = {ls:.1f} l/s = {ls * 3.6:.0f} m³/h"
    if carga_m3h > out.aire_exterior_m3h:
        out.q_m3h = float(carga_m3h)
        how += f"; manda la carga térmica: {carga_m3h:.0f} m³/h"
    else:
        out.q_m3h = out.aire_exterior_m3h
        if carga_m3h > 0:
            how += f" (la carga térmica, {carga_m3h:.0f} m³/h, es menor)"
    out.how = how
    return out


def por_difusor(q_m3h: float, n: int) -> float:
    """Caudal de cada difusor del local (a partes iguales, por arriba a 10 m³/h)."""
    if n <= 0 or q_m3h <= 0:
        return 0.0
    return math.ceil(q_m3h / n / 10.0 - 1e-9) * 10.0


def falta_aire(aire_exterior_m3h: float, difusores_m3h: float) -> Optional[str]:
    """Aviso si los difusores del local dan menos que el aire exterior mínimo del RITE (es una exigencia de norma)."""
    if aire_exterior_m3h > 0 and difusores_m3h + 1e-6 < aire_exterior_m3h:
        return (f"los difusores dan {difusores_m3h:.0f} m³/h y el aire exterior mínimo es {aire_exterior_m3h:.0f} "
                f"m³/h ({SRC_QPER}): si es aire de recirculación, comprueba que el exterior llega por otro sitio")
    return None
