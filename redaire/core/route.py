# SPDX-License-Identifier: GPL-3.0-or-later
"""Trazado interactivo de conductos (lógica sin FreeCAD), al estilo de 3skeng/SketchUp.

La herramienta de la GUI (gui/route_tool.py) solo convierte los clics y teclas en llamadas a
:class:`Route`; aquí está todo lo demás, para poder probarlo sin pantalla:

- **altura de trabajo**: los clics en planta caen a la cota ``z`` actual (p. ej. 2800 mm);
- **enganches** (por orden): extremo de un conducto existente o del propio trazado, punto de un
  conducto existente (ahí saldrá una **te**: el cálculo parte el tramo solo) y, si no, libre;
- **bloqueo de ejes**: en modo ``auto`` el tramo se alinea con X o Y si el ratón va a menos de
  ``axis_tol_deg`` de ese eje; ``x`` / ``y`` lo fuerzan; ``libre`` deja ir en diagonal;
- **longitud tecleada** en la dirección que marca el ratón;
- **subir / bajar**: añade un montante vertical desde el último punto y cambia la cota de
  trabajo (los dos codos los pone el cálculo).

El resultado son pares de puntos (líneas) que RedAire ya sabe convertir en red y calcular.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

Point = Tuple[float, float, float]
Line = Tuple[Point, Point]

AXIS_MODES = ("auto", "x", "y", "libre")


@dataclass
class Snap:
    """Punto propuesto y a qué se ha enganchado."""
    point: Point
    kind: str = "libre"              # extremo | en tramo | boca | libre | eje X | eje Y
    line: Optional[int] = None       # índice de la línea existente (extremo / en tramo)
    direction: Optional[Point] = None    # boca de equipo: hacia dónde sale el conducto


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b, k=1.0):
    return (a[0] + k * b[0], a[1] + k * b[1], a[2] + k * b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _len(a):
    return math.sqrt(_dot(a, a))


def project_on_segment(p: Point, a: Point, b: Point) -> Tuple[Point, float]:
    """Proyección de p sobre el segmento ab: (punto, t en [0, 1])."""
    ab = _sub(b, a)
    L2 = _dot(ab, ab)
    if L2 == 0:
        return a, 0.0
    t = max(0.0, min(1.0, _dot(_sub(p, a), ab) / L2))
    return _add(a, ab, t), t


class Route:
    """Estado del trazado: puntos dados, cota de trabajo y enganches contra las líneas existentes."""

    MAGNET = 3.0                          # radio del imán de las bocas de equipo (veces la tolerancia)

    def __init__(self, z: float = 2800.0, existing: Sequence[Line] = (), axis_tol_deg: float = 10.0,
                 ports: Sequence[Tuple[Point, Optional[Point]]] = (), levels: Sequence[float] = ()):
        self.z = float(z)
        # cotas de suelo de las plantas: solo se engancha a lo de la planta en la que se traza (en planta, el
        # sótano de encima tiene su extractor y sus conductos en el mismo sitio); sin plantas, a todo
        self.levels: List[float] = sorted(float(c) for c in levels)
        # bocas de equipo (punta del cuello, sentido de salida): el imán engancha el conducto y lo alinea;
        # sentido None = equipo sin caja (ventilador sin modelo: un punto), solo engancha
        self.ports: List[Tuple[Point, Optional[Point]]] = [(tuple(p), tuple(d) if d else None) for p, d in ports]
        self.existing: List[Line] = [(tuple(a), tuple(b)) for a, b in existing]
        self.points: List[Point] = []
        self.starts: List[Snap] = []          # enganche de cada punto (para saber dónde hay tes)
        self.axis = "auto"
        self.axis_tol = math.radians(axis_tol_deg)

    # ------------------------------------------------------------ consultas
    @property
    def last(self) -> Optional[Point]:
        return self.points[-1] if self.points else None

    def lines(self) -> List[Line]:
        """Tramos trazados (pares de puntos consecutivos, sin los de longitud nula)."""
        return [(a, b) for a, b in zip(self.points, self.points[1:]) if _len(_sub(b, a)) > 1e-6]

    def total_length(self) -> float:
        """Longitud total trazada (mm)."""
        return sum(_len(_sub(b, a)) for a, b in self.lines())

    def tees(self) -> List[int]:
        """Líneas existentes en cuyo interior arranca o acaba el trazado (llevarán te)."""
        return sorted({s.line for s in self.starts if s.kind == "en tramo" and s.line is not None})

    # ------------------------------------------------------------ enganches
    def _here(self, p: Point) -> bool:
        """El punto está en la planta en la que se traza (siempre, si no hay plantas)."""
        from .plantas import same_level
        return same_level(self.levels, p[2], self.z)

    def snap(self, raw: Point, tol: float) -> Snap:
        """Engancha raw (ya a la cota de trabajo) a un extremo o a un tramo existente, si está a menos de tol."""
        raw = (raw[0], raw[1], self.z)
        best: Optional[Snap] = None
        best_d = tol * self.MAGNET
        for p, d in self.ports:                 # imán: las bocas de los equipos tiran más que nada
            if not self._here(p):
                continue
            dist = _plan_dist(p, raw)
            if dist <= best_d:
                best, best_d = Snap(tuple(p), "boca", None, tuple(d) if d else None), dist
        if best is not None:
            return best
        best_d = tol
        ends = [(p, i) for i, (a, b) in enumerate(self.existing) for p in (a, b)]
        ends += [(p, None) for p in self.points[:-1]]       # cerrar sobre el propio trazado
        for p, i in ends:
            if not self._here(p):
                continue
            d = _len(_sub(p, raw)) if abs(p[2] - self.z) < 1.0 else _plan_dist(p, raw)
            if d <= best_d:
                best, best_d = Snap(tuple(p), "extremo", i), d
        if best is not None:
            return best
        for i, (a, b) in enumerate(self.existing):
            horizontal = abs(a[2] - b[2]) < 1.0
            if not (self._here(a) or self._here(b)):
                continue        # tramo de otra planta (un montante que la cruza sí vale)
            if horizontal and self.points and abs(a[2] - self.z) >= 1.0:
                continue        # trazando: no se engancha al interior de un conducto de otra cota (otra planta)
            q, t = project_on_segment(raw, a, b)
            if 0.0 < t < 1.0:
                d = _plan_dist(q, raw) if horizontal else _len(_sub(q, raw))
                if d <= best_d:
                    best, best_d = Snap(q, "en tramo", i), d
        return best or Snap(raw, "libre")

    def propose(self, raw: Point, tol: float) -> Snap:
        """Punto que se añadiría con el ratón en raw: primero enganches, si no bloqueo de ejes."""
        s = self.snap(raw, tol)
        if self.last is None or s.kind != "libre":
            return s
        if len(self.points) == 1 and self.starts and self.starts[0].kind == "boca" and self.starts[0].direction:
            d0 = self.starts[0].direction                 # primer tramo: en el eje de la boca
            n = math.hypot(d0[0], d0[1])
            if n > 1e-9:
                u = (d0[0] / n, d0[1] / n)
                t = max(0.0, (s.point[0] - self.last[0]) * u[0] + (s.point[1] - self.last[1]) * u[1])
                return Snap((self.last[0] + u[0] * t, self.last[1] + u[1] * t, self.z), "eje de la boca")
        d = _sub(s.point, self.last)
        dx, dy = d[0], d[1]
        if self.axis == "x" or (self.axis == "auto" and _near_axis(dx, dy, self.axis_tol)):
            return Snap((self.last[0] + dx, self.last[1], self.z), "eje X")
        if self.axis == "y" or (self.axis == "auto" and _near_axis(dy, dx, self.axis_tol)):
            return Snap((self.last[0], self.last[1] + dy, self.z), "eje Y")
        return s

    # ------------------------------------------------------------ acciones
    def add(self, snap: Snap) -> Point:
        """Añade el punto propuesto. Si es el primero y está en otra cota, adopta esa cota.

        Trazando, si se engancha a un extremo de otra cota (p. ej. el final de un conducto o de un
        montante de otra planta), se llega en horizontal hasta su vertical y se baja o sube en
        **montante** hasta él: nunca un tramo inclinado.
        """
        p = tuple(snap.point)
        if not self.points and snap.kind in ("extremo", "en tramo", "boca"):
            self.z = p[2]
        if self.points and _len(_sub(p, self.last)) < 1e-6:
            return p
        if self.points and snap.kind in ("extremo", "en tramo", "boca") and abs(p[2] - self.last[2]) >= 1.0:
            above = (p[0], p[1], self.last[2])
            if _plan_dist(above, self.last) > 1e-6:
                self.points.append(above)
                self.starts.append(Snap(above, "libre"))
            self.points.append(p)
            self.starts.append(snap)
            self.z = p[2]
            return p
        self.points.append(p)
        self.starts.append(snap)
        return p

    def insert_before_last(self, pts) -> None:
        """Mete puntos entre el penúltimo y el último (p. ej. el salto bajo una viga)."""
        if len(self.points) < 2 or not pts:
            return
        last_p, last_s = self.points.pop(), self.starts.pop()
        for p in pts:
            self.points.append(tuple(p))
            self.starts.append(Snap(tuple(p), "libre"))
        self.points.append(last_p)
        self.starts.append(last_s)

    def add_length(self, length: float, toward: Optional[Point] = None, tol: float = 0.0) -> Point:
        """Añade un punto a ``length`` mm del último, en la dirección del ratón (eje bloqueado)."""
        if self.last is None:
            raise ValueError("Primero pincha el punto de origen")
        if length <= 0:
            raise ValueError("La longitud tiene que ser positiva")
        d = (1.0, 0.0, 0.0)
        if toward is not None:
            tgt = self.propose(toward, tol).point
            v = _sub(tgt, self.last)
            if _len(v) > 1e-6:
                d = tuple(c / _len(v) for c in v)
        return self.add(Snap(_add(self.last, d, length), "longitud"))

    def change_height(self, dz: float) -> Point:
        """Montante: sube (dz > 0) o baja desde el último punto y pasa a trazar a la nueva cota."""
        if self.last is None:
            self.z += dz
            return (0.0, 0.0, self.z)
        p = (self.last[0], self.last[1], self.last[2] + dz)
        self.z = p[2]
        return self.add(Snap(p, "montante"))

    def set_height(self, z: float) -> None:
        """Cambia la cota de trabajo (sin montante: para empezar a otra altura)."""
        self.z = float(z)

    def undo(self) -> None:
        """Quita el último punto (y recupera la cota del anterior)."""
        if self.points:
            self.points.pop()
            self.starts.pop()
        if self.points:
            self.z = self.points[-1][2]


def _plan_dist(a, b) -> float:
    """Distancia en planta (XY)."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _near_axis(along: float, across: float, tol: float) -> bool:
    """True si el vector (along, across) va a menos de tol del eje 'along'."""
    if abs(along) < 1e-9:
        return False
    return math.atan2(abs(across), abs(along)) <= tol
