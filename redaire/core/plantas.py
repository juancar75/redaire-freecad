# SPDX-License-Identifier: GPL-3.0-or-later
"""Plantas de un edificio para el asistente: nombres y cotas de suelo a partir del nº de sótanos y de plantas,
la altura libre de cada una y el canto de forjado.

Cotas en mm. La planta baja (o la de acceso) tiene el suelo en ``base`` (0 por defecto). Cada sótano está
debajo del anterior: suelo = suelo de la de encima − forjado − su altura libre. Cada planta sobre rasante,
encima de la anterior: suelo = suelo de la de debajo + su altura libre + forjado. Son propuestas: el técnico
pone las cotas reales de la sección.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence

FORJADO = 300.0      # canto de forjado propuesto (criterio RedAire)
LIBRE = 2500.0       # altura libre suelo-techo propuesta para un sótano (mm)
LIBRE_ARRIBA = 2700.0


@dataclass
class Planta:
    nombre: str
    cota: float
    libre: float
    dxf: str = ""
    estimada: bool = False     # el técnico no sabe la altura libre: se estima con las cotas
    opciones: dict = field(default_factory=dict)   # cómo leer el plano (página/escala del PDF, planta del IFC…)


#: alturas libres mínimas de referencia (mm), para recordarlas en el asistente: CTE DB-SUA 2 1.1 (2200 en zonas
#: de circulación, 2100 en uso restringido) y Madrid NN.UU. 7.5.14 (garaje 2300, puntualmente 2100 bajo
#: conductos y equipos)
MINIMOS = {"CTE": 2200.0, "Madrid": 2300.0, "Madrid bajo conductos": 2100.0}


def names(n_sot: int, n_up: int, baja: bool = True) -> List[str]:
    """Nombres de abajo arriba: Sótano n … Sótano 1, Planta baja, Planta 1 …"""
    out = [f"Sótano {i}" for i in range(n_sot, 0, -1)]
    if baja:
        out.append("Planta baja")
    out += [f"Planta {i}" for i in range(1, n_up + 1)]
    return out


def plan(n_sot: int, n_up: int = 0, baja: bool = False, libre: float = LIBRE,
         forjado: float = FORJADO, base: float = 0.0, libres: Optional[Sequence[float]] = None) -> List[Planta]:
    """Plantas propuestas, de abajo arriba. ``libres`` (de abajo arriba) da la altura libre de cada una; si
    falta, ``libre``. Sin planta baja, el primer sótano cuelga de ``base`` (cota de la calle o del forjado de
    planta baja)."""
    n_sot, n_up = max(0, int(n_sot)), max(0, int(n_up))
    nm = names(n_sot, n_up, baja)
    lib = list(libres or [])
    lib += [libre if i < n_sot else LIBRE_ARRIBA if libre == LIBRE else libre for i in range(len(lib), len(nm))]
    cotas = [0.0] * len(nm)
    # sótanos, de arriba abajo, colgando de la base
    top = base
    for i in range(n_sot - 1, -1, -1):
        cotas[i] = top - forjado - lib[i]
        top = cotas[i]
    # planta baja en la base; plantas sobre rasante encima
    j0 = n_sot
    if baja:
        cotas[j0] = base
    for j in range(j0 + (1 if baja else 0), len(nm)):
        below = cotas[j - 1] + lib[j - 1] + forjado if j > 0 and (j - 1 >= n_sot or baja) else base
        cotas[j] = below
    return [Planta(n, round(c), round(h)) for n, c, h in zip(nm, cotas, lib)]


def estimate(rows: Sequence[Planta], forjado: float = FORJADO, above: Optional[float] = None) -> List[Planta]:
    """Altura libre de las plantas marcadas «no la sé»: cota del suelo de la de encima − la suya − forjado. La de
    más arriba usa ``above`` (suelo de la planta que tiene encima, p. ej. la calle o la planta baja, si está por
    encima de ella); si no, se queda con la que tenga (o la propuesta) y sigue marcada como estimada."""
    rows = sorted(rows, key=lambda r: r.cota)
    out = []
    for i, r in enumerate(rows):
        h = r.libre
        up = rows[i + 1].cota if i + 1 < len(rows) else above
        if r.estimada and up is not None and up - r.cota - forjado > 0:
            h = round(up - r.cota - forjado)
        out.append(Planta(r.nombre, r.cota, h, r.dxf, r.estimada))
    return out


def recompute(rows: Sequence[Planta], n_sot: int, forjado: float = FORJADO, base: float = 0.0) -> List[Planta]:
    """Vuelve a proponer las cotas tras cambiar alturas libres (mantiene nombres, alturas y DXF)."""
    rows = list(rows)
    baja = any(r.nombre.lower() == "planta baja" for r in rows)
    new = plan(n_sot, len(rows) - n_sot - (1 if baja else 0), baja, forjado=forjado, base=base,
               libres=[r.libre for r in rows])
    return [Planta(r.nombre, n.cota, r.libre, r.dxf, r.estimada) for r, n in zip(rows, new)]


def check(rows: Sequence[Planta]) -> List[str]:
    """Avisos: plantas que se solapan (el suelo de una por debajo del techo de la de debajo) o sin altura."""
    out = []
    rows = sorted(rows, key=lambda r: r.cota)
    for a, b in zip(rows, rows[1:]):
        if b.cota < a.cota + a.libre:
            out.append(f"{b.nombre} empieza ({b.cota:.0f}) por debajo del techo de {a.nombre} "
                       f"({a.cota + a.libre:.0f}): revisa cotas o alturas.")
    for r in rows:
        if r.libre <= 0:
            out.append(f"{r.nombre}: falta la altura libre.")
        elif r.libre < MINIMOS["CTE"]:
            out.append(f"{r.nombre}: altura libre {r.libre:.0f} mm, menor que la mínima del CTE (2200 mm).")
        if r.estimada:
            out.append(f"{r.nombre}: altura libre estimada ({r.libre:.0f} mm). Compruébala en la sección.")
    return out


def level_of(cotas: Sequence[float], z: float, tol: float = 1.0) -> int:
    """Índice de la planta (cotas de suelo de abajo arriba) en la que cae la cota z: la más alta con
    cota ≤ z; -1 si queda por debajo de todas."""
    i = -1
    for k, c in enumerate(sorted(cotas)):
        if c <= z + tol:
            i = k
    return i


def same_level(cotas: Sequence[float], z_a: float, z_b: float) -> bool:
    """z_a y z_b están en la misma planta. Sin plantas, siempre (no hay con qué separar).

    Sirve a los enganches: en planta, un sótano de debajo tiene el extractor, los conductos y los cuadros del de
    encima en el mismo sitio, y el clic no debe engancharse a lo de otra planta."""
    if not cotas:
        return True
    return level_of(cotas, z_a) == level_of(cotas, z_b)
