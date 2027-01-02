# SPDX-License-Identifier: GPL-3.0-or-later
"""Dónde van las BIE de un sector y qué queda sin cubrir (RIPCI, anexo I, sección 1.ª, 5.3). Sin FreeCAD.

Las distancias se miden **andando**, rodeando paredes, pilares y cuartos, no en línea recta: el suelo se divide en una cuadrícula y se busca
el camino más corto. Ese camino sale hasta un 3 % más largo que el real, así que el error cae del lado seguro. No se cuentan los coches
aparcados ni el mobiliario. Todo en mm.

Propuesta: primero, las menos BIE que dejen una a 5 m o menos de cada salida; después, las que hagan falta para cubrir el resto, siempre en
una pared o un pilar y, si se puede, no detrás de una plaza. Es un punto de partida: el técnico las mueve y se vuelve a comprobar.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from . import pci_normas as N
from .pci_comprobar import Comprobacion, f

Pt = Tuple[float, float]
CELDA = 500.0                                # mm de la cuadrícula
TOLERA_M2 = 0.5                              # lo que puede fallar la cuadrícula en un rincón
PASO = 500.0                                 # mm entre los sitios que se prueban en cada pared
LIBRE_PUERTA = 1200.0                        # HIPÓTESIS: de la BIE al centro de una puerta, para no taparla
DELANTE_PLAZA = 2800.0                       # HIPÓTESIS: más cerca del centro de una plaza, el coche la taparía
PARED_MIN = 700.0                            # HIPÓTESIS: trozo de pared en el que cabe el armario
PILAR_MIN = 250.0                            # HIPÓTESIS: cara de pilar en la que se puede colgar
_VEC = [(i, j, math.hypot(i, j) * CELDA) for i in range(-2, 3) for j in range(-2, 3) if math.gcd(i, j) == 1 and max(abs(i), abs(j)) * min(abs(i), abs(j)) != 4]


def _cruce(p: Pt, q: Pt, a: Pt, b: Pt) -> Optional[Pt]:
    """Punto en que se cruzan dos segmentos, o None."""
    ux, uy, vx, vy = q[0] - p[0], q[1] - p[1], b[0] - a[0], b[1] - a[1]
    d = ux * vy - uy * vx
    if abs(d) < 1e-9:
        return None
    t, k = ((a[0] - p[0]) * vy - (a[1] - p[1]) * vx) / d, ((a[0] - p[0]) * uy - (a[1] - p[1]) * ux) / d
    return (p[0] + ux * t, p[1] + uy * t) if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= k <= 1 + 1e-9 else None


@dataclass
class Sitio:
    """Punto de una pared y hacia dónde mira."""
    p: Pt
    n: Pt
    malo: bool = False                       # detrás de una plaza

    @property
    def frente(self) -> Pt:
        """Punto del suelo delante de la BIE, desde el que se mide."""
        return self.p[0] + self.n[0] * 300, self.p[1] + self.n[1] * 300


@dataclass
class Revision:
    """Lo que cubren las BIE puestas."""
    lineas: List[Comprobacion]
    sin_cubrir: List[Tuple[float, float, float, float]]          # rectángulos x0, y0, x1, y1
    sin_cubrir_m2: float
    aislado_m2: float                        # suelo al que no se llega andando desde las salidas ni las BIE


class Suelo:
    """Suelo por el que se anda de un sector: recintos [(contorno, huecos)], tabiques sueltos y puertas (centro, ancho) que unen recintos."""

    def __init__(self, recintos: Sequence[Tuple[Sequence[Pt], Sequence[Sequence[Pt]]]], muros: Sequence[Tuple[Pt, Pt]] = (), puertas: Sequence[Tuple[Pt, float]] = ()):
        self.recintos, self.puertas = [(list(c), [list(h) for h in hs]) for c, hs in recintos], list(puertas)
        xs, ys = [p[0] for c, _ in self.recintos for p in c], [p[1] for c, _ in self.recintos for p in c]
        if not xs:
            raise N.Duda("El sector no tiene contorno.")
        self.x0, self.y0 = min(xs), min(ys)
        self.nx, self.ny = math.ceil((max(xs) - self.x0) / CELDA) + 1, math.ceil((max(ys) - self.y0) / CELDA) + 1
        if self.nx * self.ny > 400000:
            raise N.Duda(f"El sector mide {(max(xs) - self.x0) / 1000:.0f} × {(max(ys) - self.y0) / 1000:.0f} m: mira las unidades del plano en «Plantas».")
        self.libre = set()
        for c, hs in self.recintos:
            dentro = self._celdas(c)
            for h in hs:
                dentro -= self._celdas(h)
            self.libre |= dentro
        for (x, y), ancho in self.puertas:       # una puerta deja pasar a los dos lados de su pared
            i, j = self.celda((x, y))
            r = max(ancho / 2, CELDA)
            m = int(r // CELDA) + 1
            self.libre |= {(u, v) for u in range(i - m, i + m + 1) for v in range(j - m, j + m + 1) if math.dist(self.centro((u, v)), (x, y)) <= r}
        self.corta = set()                       # pasos de una celda a otra que atraviesan una pared
        for a, b in [*muros, *(x for c, hs in self.recintos for q in [c, *hs] for x in zip(q, q[1:] + q[:1]))]:
            self._pared(a, b)

    def _pared(self, a: Pt, b: Pt) -> None:
        """Apunta los pasos que corta una pared, menos los de sus puertas."""
        L = math.dist(a, b)
        cerca = set()
        for k in range(int(L / CELDA) + 2):
            s = min(k * CELDA / max(L, 1.0), 1.0)
            i, j = self.celda((a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s))
            cerca |= {(u, v) for u in range(i - 2, i + 3) for v in range(j - 2, j + 3)}
        for c in cerca & self.libre:
            p = self.centro(c)
            for i, j, _ in _VEC:
                q = self.centro((c[0] + i, c[1] + j))
                x = _cruce(p, q, a, b)
                if x and not any(math.dist(x, o) <= max(w / 2, CELDA) for o, w in self.puertas):
                    self.corta.add((c, i, j))

    def _celdas(self, poly) -> set:
        """Celdas con el centro dentro del polígono."""
        out, n = set(), len(poly)
        for j in range(self.ny):
            y = self.y0 + (j + .5) * CELDA
            xs = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in ((poly[k], poly[(k + 1) % n]) for k in range(n)) if (a[1] > y) != (b[1] > y))
            for a, b in zip(xs[::2], xs[1::2]):
                out |= {(i, j) for i in range(math.ceil((a - self.x0) / CELDA - .5), math.floor((b - self.x0) / CELDA - .5) + 1)}
        return out

    def celda(self, p: Pt) -> Tuple[int, int]:
        """Celda en la que cae un punto."""
        return int((p[0] - self.x0) // CELDA), int((p[1] - self.y0) // CELDA)

    def centro(self, c) -> Pt:
        """Centro de una celda."""
        return self.x0 + (c[0] + .5) * CELDA, self.y0 + (c[1] + .5) * CELDA

    def cerca(self, p: Pt) -> Optional[Tuple[int, int]]:
        """La celda libre más próxima, a menos de 1,5 m; None si no hay."""
        i, j = self.celda(p)
        m = 3
        cs = [(math.dist(self.centro((u, v)), p), (u, v)) for u in range(i - m, i + m + 1) for v in range(j - m, j + m + 1) if (u, v) in self.libre]
        d, c = min(cs, default=(math.inf, None))
        return c if d <= 1500.0 else None

    def andando(self, p: Pt, hasta: float = math.inf) -> Dict[Tuple[int, int], float]:
        """Distancia a pie desde un punto a cada celda que está a ``hasta`` o menos."""
        c = self.cerca(p)
        if c is None:
            return {}
        # el primer paso, del punto a su celda y a las de alrededor, es en línea recta
        cola = [(math.dist(p, self.centro(c)), c)]
        d = {}
        ini = {c: cola[0][0]}
        while cola:
            x, c = heapq.heappop(cola)
            if c in d:
                continue
            d[c] = x
            for i, j, L in _VEC:
                q = (c[0] + i, c[1] + j)
                y = x + L
                if q in self.libre and q not in d and y <= hasta and y < ini.get(q, math.inf) and self._pasa(c, i, j):
                    ini[q] = y
                    heapq.heappush(cola, (y, q))
        return d

    def _pasa(self, c, i, j) -> bool:
        """¿Se puede ir, sin atravesar una pared ni cortar una esquina?"""
        if (c, i, j) in self.corta:
            return False
        if abs(i) + abs(j) == 1:
            return True
        if abs(i) == abs(j):
            return (c[0] + i, c[1]) in self.libre and (c[0], c[1] + j) in self.libre
        a, b = ((i // 2, 0), (i // 2, j)) if abs(i) == 2 else ((0, j // 2), (i, j // 2))
        return (c[0] + a[0], c[1] + a[1]) in self.libre and (c[0] + b[0], c[1] + b[1]) in self.libre

    def distancia(self, d: dict, p: Pt) -> float:
        """La de un punto en un resultado de :meth:`andando`."""
        c = self.cerca(p)
        return d.get(c, math.inf) + math.dist(p, self.centro(c)) if c is not None else math.inf

    def sitios(self, plazas: Sequence[Pt] = ()) -> List[Sitio]:
        """Puntos de las paredes y pilares en los que puede ir una BIE, lejos de las puertas."""
        out = []
        for c, hs in self.recintos:
            for k, poly in enumerate([c] + hs):
                s = 1.0 if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])) > 0 else -1.0
                s = s if k == 0 else -s                      # hacia dentro del contorno o hacia fuera del hueco
                grande = k == 0 or max(math.dist(a, b) for a, b in zip(poly, poly[1:] + poly[:1])) > 1500.0
                for a, b in zip(poly, poly[1:] + poly[:1]):
                    L = math.dist(a, b)
                    if L < (PARED_MIN if grande else PILAR_MIN):
                        continue
                    n = (-(b[1] - a[1]) / L * s, (b[0] - a[0]) / L * s)
                    m = max(1, int((L - PARED_MIN) // PASO) + 1)
                    for i in range(m):
                        t = ((i + .5) / m * (L - PARED_MIN) + PARED_MIN / 2) / L if L > PARED_MIN else .5
                        p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                        if any(math.dist(p, q) < max(LIBRE_PUERTA, w / 2 + 300.0) for q, w in self.puertas) or self.cerca((p[0] + n[0] * 300, p[1] + n[1] * 300)) is None:
                            continue
                        out.append(Sitio(p, n, any(math.dist(p, q) < DELANTE_PLAZA for q in plazas)))
        return out


def radio_m(tipo: int, manguera_m: float) -> float:
    """Radio de acción: la manguera más 5 m de chorro."""
    return manguera_m + N.CHORRO_M


def propone(s: Suelo, salidas: Sequence[Pt], radio: float, plazas: Sequence[Pt] = (), ya: Sequence[Pt] = ()) -> List[Sitio]:
    """BIE que faltan para que el sector cumpla, contando con las que ``ya`` están (su punto de delante). ``radio`` en mm."""
    sitios = s.sitios(plazas)
    libres = [x for x in sitios if not any(math.dist(x.p, q) < LIBRE_PUERTA for q in salidas)]
    if not libres:
        raise N.Duda("No encuentro ninguna pared en la que quepa una BIE. Revisa el contorno del sector.")
    lim, out = N.SALIDA_MAX_M * 1000, []
    cubre: Dict[int, dict] = {}                  # sitio → {salida: distancia}
    faltan = set()
    for k, q in enumerate(salidas):
        d = s.andando(q, lim)
        if any(s.distancia(d, p) <= lim for p in ya):
            continue
        faltan.add(k)
        for i, x in enumerate(libres):
            y = s.distancia(d, x.frente)
            if y <= lim:
                cubre.setdefault(i, {})[k] = y
    while faltan:
        i = min(cubre, key=lambda i: (-len(faltan & set(cubre[i])), libres[i].malo, sum(cubre[i][k] for k in faltan & set(cubre[i]))), default=None)
        if i is None or not faltan & set(cubre[i]):
            break                                # ninguna pared a 5 m de esas salidas: lo dirá la revisión
        out.append(libres[i])
        faltan -= set(cubre[i])
    sin = set(s.libre)
    for p in [*ya, *(x.frente for x in out)]:
        sin -= set(s.andando(p, radio))
    alcance = set()
    for q in [*salidas, *ya, *(x.frente for x in out)]:
        if s.cerca(q) not in alcance:
            alcance |= set(s.andando(q))
    sin = sin & alcance if alcance else sin
    while len(sin) * (CELDA / 1000) ** 2 > TOLERA_M2:
        # la celda más apartada manda: entre los sitios que la alcanzan, el que más suelo nuevo cubre
        lejos = max(sin, key=lambda c: (min((math.dist(s.centro(c), p) for p in [*ya, *(x.frente for x in out)]), default=0.0), c))
        d = s.andando(s.centro(lejos), radio)
        cand = sorted(((x.malo, -s.distancia(d, x.frente), i) for i, x in enumerate(libres) if s.distancia(d, x.frente) <= radio))
        buenos = [c for c in cand if not c[0]] or cand
        mejor = None
        for _, _, i in buenos[::max(1, len(buenos) // 24)]:
            g = len(sin & set(s.andando(libres[i].frente, radio)))
            if mejor is None or g > mejor[0]:
                mejor = (g, libres[i])
        if mejor is None or not mejor[0]:
            sin.discard(lejos)                   # no hay pared que la alcance
            continue
        out.append(mejor[1])
        sin -= set(s.andando(mejor[1].frente, radio))
    return out


def revisa(s: Suelo, salidas: Sequence[Pt], bies: Dict[str, Tuple[Pt, float]], alturas: Dict[str, float] = {}, otras: Sequence[Pt] = ()) -> Revision:
    """Comprueba las BIE puestas: ``bies``: código → (punto de delante, radio de acción en mm); ``alturas`` en mm; ``otras``: las de los sectores de al lado en la
    misma planta, que solo cuentan para la separación si se llega a ellas andando por este sector."""
    L, g = [], "Colocación"

    def pon(*a):
        L.append(Comprobacion(g, *a))
    lim, R53 = N.SALIDA_MAX_M * 1000, N.RIPCI_53
    d = {b: s.andando(p, max(r, N.SEPARACION_MAX_M * 1000)) for b, (p, r) in bies.items()}
    fuera = [b for b in bies if not d[b]]
    if fuera:
        pon("BIE fuera del sector", ", ".join(fuera), "dentro", N.NO_CUMPLE, R53, "No tocan el suelo del sector: acércalas a su pared")
    if not salidas:
        pon("BIE junto a cada salida", "sin dato", f"≤ {f(N.SALIDA_MAX_M, 0)} m", N.PENDIENTE, R53, "Falta decir cuáles son las salidas del sector")
    for k, q in enumerate(salidas, 1):
        x, b = min(((s.distancia(d[b], q), b) for b in bies), default=(math.inf, ""))
        pon(f"BIE junto a la salida {k}", f"{f(x / 1000, 1)} m, {b}" if x < math.inf else "ninguna", f"≤ {f(N.SALIDA_MAX_M, 0)} m", N.CUMPLE if x <= lim else N.NO_CUMPLE, R53)
    sin, alcance = set(s.libre), set()
    for b, (p, r) in bies.items():
        sin -= {c for c, x in d[b].items() if x <= r}
    for q in [*salidas, *(p for p, _ in bies.values())]:
        if s.cerca(q) not in alcance:
            alcance |= set(s.andando(q))
    a = (CELDA / 1000) ** 2
    aislado = len(s.libre - alcance) * a if alcance else 0.0
    sin = sin & alcance if alcance else sin
    m2 = len(sin) * a
    pon("Superficie sin cubrir", f"{f(m2, 1)} de {f(len(s.libre) * a, 0)} m²", "0 m²", N.CUMPLE if bies and m2 <= TOLERA_M2 else N.NO_CUMPLE, R53, "Manguera más 5 m, medidos andando")
    if aislado > 2.0:
        pon("Suelo al que no se llega andando", f"{f(aislado, 1)} m²", "", N.REVISAR, "Lectura del plano", "Falta alguna puerta o es un hueco: no se ha contado como cubierto")
    if len(bies) > 1:
        x, b = max((min([s.distancia(d[b], bies[o][0]) for o in bies if o != b] + [s.distancia(d[b], o) for o in otras]), b) for b in bies)
        t = N.SEPARACION_MAX_M * 1000
        pon("Separación hasta la BIE más cercana", f"{f(x / 1000, 1)} m, {b}" if x <= t else f"más de {f(N.SEPARACION_MAX_M, 0)} m, {b}", f"≤ {f(N.SEPARACION_MAX_M, 0)} m",
            N.CUMPLE if x <= t else N.NO_CUMPLE, R53)
    altas = [b for b, h in alturas.items() if h > N.ALTURA_MAX_M * 1000 + 1]
    if alturas:
        pon("Altura de la válvula y la boquilla", f"{f(max(alturas.values()) / 1000)} m", f"≤ {f(N.ALTURA_MAX_M)} m", N.NO_CUMPLE if altas else N.CUMPLE, R53, ", ".join(altas))
    return Revision(L, _rectangulos(s, sin) if m2 > TOLERA_M2 else [], m2, aislado)


def _rectangulos(s: Suelo, celdas) -> List[Tuple[float, float, float, float]]:
    """Las celdas, juntas en tiras y las tiras iguales en rectángulos."""
    filas: Dict[int, List[Tuple[int, int]]] = {}
    for j in {c[1] for c in celdas}:
        xs = sorted(i for i, k in celdas if k == j)
        ini = xs[0]
        for a, b in zip(xs, xs[1:] + [None]):
            if b != a + 1:
                filas.setdefault(j, []).append((ini, a))
                ini = b
    out, abiertos = [], {}
    for j in range(min(filas, default=0), max(filas, default=-1) + 2):
        hoy = set(filas.get(j, []))
        for t in [t for t in abiertos if t not in hoy]:
            out.append((s.x0 + t[0] * CELDA, s.y0 + abiertos.pop(t) * CELDA, s.x0 + (t[1] + 1) * CELDA, s.y0 + j * CELDA))
        for t in hoy:
            abiertos.setdefault(t, j)
    return out
