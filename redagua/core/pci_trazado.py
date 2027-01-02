# SPDX-License-Identifier: GPL-3.0-or-later
"""Recorrido de la tubería de las BIE: del cuarto de bombas a cada una, por el techo y en ángulo recto. Sin FreeCAD.

En cada planta se une primero lo más cercano a lo que ya hay, así que salen ramales cortos de un tubo común (red ramificada). Los tramos van a
escuadra con las paredes del sector. Cruzar una pared, salirse del sector o pasar por un conducto que esté a la misma altura se permite, pero
cuesta: si aun así pasa, se avisa para que el técnico lo decida. Medidas en mm.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from . import pci_normas as N
from .pci_red import GRUPO, Red, Tramo

Pt = Tuple[float, float]
#: HIPÓTESIS, criterio de trazado
SEPARA = 200.0                               # mm del eje del tubo a la pared
GIRO = 1500.0                                # lo que «cuesta» un codo, en mm de tubo
FUERA = 6.0                                  # veces que cuesta ir por dentro de un cuarto, un pilar o fuera del sector
CONDUCTO = 4.0                               # y por donde hay un conducto a la misma altura
MUESTRA = 250.0


@dataclass
class Planta:
    """Lo que hace falta de una planta. ``z``: eje del tubo. ``bies``: código → (punto de la pared, hacia dónde mira, altura de la válvula)."""
    nombre: str
    z: float
    bies: Dict[str, Tuple[Pt, Pt, float]]
    recintos: Sequence[Tuple[Sequence[Pt], Sequence[Sequence[Pt]]]] = ()
    conductos: Sequence[Tuple[Sequence[Pt], float, float, str]] = ()       # (huella, z bajo, z alto, nombre)
    paso: Sequence[Pt] = ()                  # puntos por los que tiene que pasar el tubo


@dataclass
class Trazado:
    """La red, qué tramo está en qué planta y lo que hay que mirar."""
    red: Red
    planta_de: Dict[int, str] = field(default_factory=dict)      # índice del tramo → planta ("" en los montantes)
    avisos: List[str] = field(default_factory=list)


def _dentro(p, poly) -> bool:
    dentro, n = False, len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        if (a[1] > p[1]) != (b[1] > p[1]) and a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) > p[0]:
            dentro = not dentro
    return dentro


def _caja(poly):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def orientacion(recintos) -> float:
    """Ángulo (radianes, entre −45° y 45°) al que están la mayoría de las paredes."""
    c = s = 0.0
    for cont, hs in recintos:
        for poly in [cont, *hs]:
            for a, b in zip(poly, list(poly[1:]) + [poly[0]]):
                L, t = math.dist(a, b), math.atan2(b[1] - a[1], b[0] - a[0])
                c, s = c + L * math.cos(4 * t), s + L * math.sin(4 * t)
    return math.atan2(s, c) / 4 if abs(c) + abs(s) > 1e-6 else 0.0


class _Malla:
    """Líneas por las que puede ir el tubo de una planta, ya a escuadra."""

    def __init__(self, recintos, conductos, puntos):
        self.zonas = [(list(c), _caja(c), [(list(h), _caja(h)) for h in hs]) for c, hs in recintos]
        self.cond = [(list(p), _caja(p)) for p in conductos]
        ejes = [{p[0] for p in puntos}, {p[1] for p in puntos}]
        fijos = [set(e) for e in ejes]
        for c, _, hs in self.zonas:
            for poly in [c] + [h for h, _ in hs]:
                for p in poly:
                    for k in (0, 1):
                        ejes[k] |= {p[k] - SEPARA, p[k] + SEPARA}
        self.x, self.y = (self._aclara(e, f) for e, f in zip(ejes, fijos))
        self.coste: Dict[tuple, float] = {}

    @staticmethod
    def _aclara(ejes, fijos) -> List[float]:
        """Sin líneas a menos de 150 mm unas de otras; las de los puntos se quedan todas."""
        out = sorted(fijos)
        for v in sorted(ejes - fijos):
            if all(abs(v - w) >= 150.0 for w in out):
                out.append(v)
        return sorted(out)

    def factor(self, p: Pt) -> float:
        """Lo que cuesta pasar por un punto."""
        f = FUERA if self.zonas else 1.0
        for c, k, hs in self.zonas:
            if k[0] <= p[0] <= k[2] and k[1] <= p[1] <= k[3] and _dentro(p, c):
                f = FUERA if any(q[0] <= p[0] <= q[2] and q[1] <= p[1] <= q[3] and _dentro(p, h) for h, q in hs) else 1.0
                if f == 1.0:
                    break
        if any(q[0] <= p[0] <= q[2] and q[1] <= p[1] <= q[3] and _dentro(p, h) for h, q in self.cond):
            f = max(f, CONDUCTO)
        return f

    def lado(self, a, b) -> float:
        """Coste del lado entre dos cruces vecinos."""
        k = (a, b) if a < b else (b, a)
        if k not in self.coste:
            p, q = self.punto(a), self.punto(b)
            L = math.dist(p, q)
            n = max(1, int(L / MUESTRA))
            self.coste[k] = sum(self.factor((p[0] + (q[0] - p[0]) * (i + .5) / n, p[1] + (q[1] - p[1]) * (i + .5) / n)) for i in range(n)) / n * L
        return self.coste[k]

    def punto(self, c) -> Pt:
        """Coordenadas de un cruce."""
        return self.x[c[0]], self.y[c[1]]

    def cruce(self, p: Pt):
        """El cruce de un punto de los fijos."""
        return min(range(len(self.x)), key=lambda i: abs(self.x[i] - p[0])), min(range(len(self.y)), key=lambda j: abs(self.y[j] - p[1]))

    def camino(self, desde, metas, no=frozenset()) -> List[tuple]:
        """El más barato de un conjunto de cruces a la meta que menos cueste, sin pisar los de ``no``."""
        cola, antes, vistos = [], {}, {}
        for c in desde:
            for e in (0, 1):
                vistos[(c, e)] = 0.0
                heapq.heappush(cola, (0.0, c, e))
        nx, ny = len(self.x), len(self.y)
        while cola:
            x, c, e = heapq.heappop(cola)
            if x > vistos.get((c, e), math.inf):
                continue
            if c in metas:
                out, k = [c], (c, e)
                while k in antes:
                    k = antes[k]
                    if k[0] != out[-1]:
                        out.append(k[0])
                return out[::-1]
            for i, j, f in ((1, 0, 0), (-1, 0, 0), (0, 1, 1), (0, -1, 1)):
                q = (c[0] + i, c[1] + j)
                if 0 <= q[0] < nx and 0 <= q[1] < ny and q not in no:
                    y = x + self.lado(c, q) + (GIRO if f != e and c not in desde else 0.0)
                    if y < vistos.get((q, f), math.inf):
                        vistos[(q, f)], antes[(q, f)] = y, (c, e)
                        heapq.heappush(cola, (y, q, f))
        raise N.Duda("No hay camino para la tubería.")


def _arbol(pl: Planta, inicios: Dict[str, Pt], metas: Dict[str, Pt], paso: Sequence[Pt] = ()) -> Tuple[Dict[Pt, set], Dict[str, Pt]]:
    """Une las metas a los inicios, pasando antes por los puntos de ``paso``: (grafo de puntos en planta, nombre → su punto)."""
    w = orientacion(pl.recintos)
    c, s = math.cos(-w), math.sin(-w)

    def gira(p):
        return p[0] * c - p[1] * s, p[0] * s + p[1] * c

    def vuelve(p):
        return p[0] * c + p[1] * s, -p[0] * s + p[1] * c
    todos = {**inicios, **metas, **{f"·paso{k}": tuple(p) for k, p in enumerate(paso)}}
    gr = {k: gira(p) for k, p in todos.items()}
    m = _Malla([([gira(p) for p in cc], [[gira(p) for p in h] for h in hs]) for cc, hs in pl.recintos],
               [[gira(p) for p in h] for h, z0, z1, _ in pl.conductos if z0 - 60 < pl.z < z1 + 60], list(gr.values()))
    donde = {k: m.cruce(p) for k, p in gr.items()}
    arbol = {donde[k] for k in inicios}
    lados: Dict[tuple, set] = {x: set() for x in arbol}
    quedan = {donde[k] for k in metas} - arbol
    fijos = set(arbol) | set(quedan)
    pasos = [donde[f"·paso{k}"] for k in range(len(paso))]
    while pasos or quedan:
        if pasos and pasos[0] in arbol:
            pasos.pop(0)
            continue
        ultimo = None if pasos or not paso else donde[f"·paso{len(paso) - 1}"]
        if ultimo in lados and len(lados[ultimo]) == 1:          # del último punto de paso sale algo, o no serviría de nada pedirlo
            try:
                cam = m.camino({ultimo}, quedan, arbol - {ultimo})
            except N.Duda:
                cam = m.camino(arbol, quedan)
        else:
            cam = m.camino(arbol, {pasos[0]} if pasos else quedan)
        for a, b in zip(cam, cam[1:]):
            lados.setdefault(a, set()).add(b)
            lados.setdefault(b, set()).add(a)
        arbol |= set(cam)
        quedan -= arbol
    puntas = [x for x, v in lados.items() if len(v) == 1 and x not in fijos]
    while puntas:                                # si tras un punto de paso no cuelga nada, ese trozo sobra
        x = puntas.pop()
        o = lados.pop(x).pop()
        lados[o].discard(x)
        if len(lados[o]) == 1 and o not in fijos:
            puntas.append(o)
    pt = {k: vuelve(m.punto(k)) for k in lados}
    pt.update({donde[k]: p for k, p in todos.items() if donde[k] in lados})           # los fijos, exactos
    return {pt[k]: {pt[x] for x in v} for k, v in lados.items()}, {k: pt[v] for k, v in donde.items() if v in pt}


def _recto(a, b, c) -> bool:
    return abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) <= 1e-6 * max(math.dist(a, b) * math.dist(b, c), 1.0) + 1.0


def _tramos(grafo: Dict[Pt, set], nombres: Dict[Pt, str]) -> List[List[Pt]]:
    """Líneas entre nudos: los nombrados, las derivaciones y las puntas."""
    nudo = {p for p, v in grafo.items() if len(v) != 2 or p in nombres}
    out, hechos = [], set()
    for a in sorted(nudo):
        for b in sorted(grafo[a]):
            if (a, b) in hechos:
                continue
            linea = [a, b]
            while linea[-1] not in nudo:
                linea.append(next(x for x in grafo[linea[-1]] if x != linea[-2]))
            hechos |= {(linea[0], linea[1]), (linea[-1], linea[-2])}
            fin = [linea[0]]
            for i in range(1, len(linea) - 1):
                if not _recto(fin[-1], linea[i], linea[i + 1]):
                    fin.append(linea[i])
            out.append(fin + [linea[-1]])
    return out


def traza(plantas: Sequence[Planta], grupo: Tuple[Pt, str, float], datos: Dict[str, dict], subidas: Sequence[Pt] = (), dn_ramal: int = N.DEFAULTS["dn_ramal"],
          dn_principal: int = N.DEFAULTS["dn_principal"], simultaneas: int = N.SIMULTANEAS) -> Trazado:
    """La red entera. ``grupo``: (punto, nombre de su planta, cota de la salida de la impulsión). ``datos``: código de BIE → {tipo, K}. ``subidas``: puntos por los que se cambia de planta."""
    con = [p for p in plantas if p.bies or p.nombre == grupo[1]]
    otras = [p for p in con if p.nombre != grupo[1] and p.bies]
    suya = next((p for p in con if p.nombre == grupo[1]), None)
    if suya is None:
        raise N.Duda("El grupo de presión no está en ninguna planta.")
    if not any(p.bies for p in con):
        raise N.Duda("Todavía no hay ninguna BIE.")
    if otras and not subidas:
        raise N.Duda("Hay BIE en otras plantas: pincha por dónde sube o baja la tubería.")
    red = Red(bies={b: dict(datos[b]) for p in con for b in p.bies})
    t = Trazado(red)
    S = {f"M{k}": tuple(p) for k, p in enumerate(subidas, 1)}
    usados: Dict[str, List[float]] = {}

    def planta(pl: Planta, inicios, extra):
        # el tubo baja a 200 mm de la pared, delante de cada BIE
        metas = {b: (p[0] + n[0] * SEPARA, p[1] + n[1] * SEPARA) for b, (p, n, _) in pl.bies.items()}
        grafo, donde = _arbol(pl, inicios, {**metas, **extra}, pl.paso)
        # una subida de la que no sale nada en esta planta no hace falta
        nom = {donde[k]: f"{k}·{pl.nombre}" for k in {**inicios, **metas, **extra} if grafo.get(donde[k])}
        for k in {**inicios, **extra}:
            if k in S and grafo.get(donde[k]):
                usados.setdefault(k, []).append(pl.z)
        libre = 0
        for lin in _tramos(grafo, nom):
            ids = []
            for p in (lin[0], lin[-1]):
                if p not in nom:
                    libre += 1
                    nom[p] = f"N{libre}·{pl.nombre}"
                red.nudos[nom[p]] = (p[0], p[1], pl.z)
                ids.append(nom[p])
            t.planta_de[len(red.tramos)] = pl.nombre
            red.tramos.append(Tramo(ids[0], ids[1], 0, [(x, y, pl.z) for x, y in lin]))
        for b, (_, _, h) in pl.bies.items():
            x, y = donde[b]
            arriba = f"{b}·{pl.nombre}"
            red.nudos.setdefault(arriba, (x, y, pl.z))           # BIE justo debajo del arranque
            red.nudos[b] = (x, y, h)
            t.planta_de[len(red.tramos)] = pl.nombre
            red.tramos.append(Tramo(arriba, b, 0, [(x, y, pl.z), (x, y, h)]))
        return donde
    for pl in otras:
        planta(pl, S, {})
    g = grupo[0]
    donde = planta(suya, {GRUPO: g}, {k: S[k] for k in usados})
    x, y = donde[GRUPO]
    arriba = f"{GRUPO}·{suya.nombre}"
    red.nudos.setdefault(arriba, (x, y, suya.z))
    red.nudos[GRUPO] = (x, y, grupo[2])
    t.planta_de[len(red.tramos)] = suya.nombre
    red.tramos.append(Tramo(GRUPO, arriba, 0, [(x, y, grupo[2]), (x, y, suya.z)]))
    nombre = {p.z: p.nombre for p in con}
    for k, zs in usados.items():
        zs = sorted(set(zs) | {suya.z}, reverse=True)
        for a, b in zip(zs, zs[1:]):
            (xa, ya), i, j = S[k], f"{k}·{nombre[a]}", f"{k}·{nombre[b]}"
            for n, z in ((i, a), (j, b)):
                red.nudos.setdefault(n, (xa, ya, z))
            t.planta_de[len(red.tramos)] = ""
            red.tramos.append(Tramo(i, j, 0, [(xa, ya, a), (xa, ya, b)]))
    _diametros(red, dn_ramal, dn_principal, simultaneas)
    for pl in con:
        for p in pl.paso:
            if not any(_sobre(p, a, b) for k, x in enumerate(red.tramos) if t.planta_de[k] == pl.nombre for a, b in zip(x.pts, x.pts[1:])):
                t.avisos.append(f"El punto de paso de {pl.nombre} en ({p[0] / 1000:.1f}, {p[1] / 1000:.1f}) m no se usa: ninguna BIE queda mejor por ahí.")
    _avisos(t, con)
    return t


def _sobre(p: Pt, a, b) -> bool:
    """¿Está el punto en el tramo?"""
    L = math.dist(a[:2], b[:2])
    return abs(math.dist(p, a[:2]) + math.dist(p, b[:2]) - L) < 1.0


def q_calculo(tipo: int) -> float:
    """Caudal de una BIE abierta para elegir el diámetro: el mínimo de su tipo y un margen, porque con más presión da más."""
    return N.BIE[tipo]["q_min"] * N.DEFAULTS["q_margen"]


def _diametros(red: Red, dn_ramal: int, dn_principal: int, sim: int) -> None:
    """Diámetro de partida: el tubo de una sola BIE, el del ramal; el de varias, el principal o mayor si el agua va deprisa."""
    vec: Dict[str, list] = {}
    for t in red.tramos:
        vec.setdefault(t.a, []).append((t, t.b))
        vec.setdefault(t.b, []).append((t, t.a))
    orden, padre, vistos = [], {}, {GRUPO}
    cola = [GRUPO]
    while cola:
        n = cola.pop()
        orden.append(n)
        for t, o in vec.get(n, ()):
            if o not in vistos:
                vistos.add(o)
                padre[o] = (t, n)
                cola.append(o)
    cuantas = {n: [q_calculo(red.bies[n]["tipo"])] if n in red.bies else [] for n in orden}
    for n in reversed(orden):
        if n in padre:
            t, p = padre[n]
            q = sorted(cuantas[n], reverse=True)[:sim + 1]           # basta con saber si hay más de una
            cuantas[p] += q
            t.dn = N.dn_para(sum(q[:sim]), N.DEFAULTS["v_calculo"], dn_ramal if len(q) < 2 else dn_principal)


def _toca(a, b, poly) -> Optional[Pt]:
    """Un punto del tramo que cae dentro del polígono."""
    n = max(1, int(math.dist(a, b) / 100.0))
    return next((q for q in ((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)) if _dentro(q, poly)), None)


def choques(red: Red, conductos: Sequence[Tuple[Sequence[Pt], float, float, str]]) -> List[Tuple[str, str, Tuple[float, float, float]]]:
    """[(tramo, conducto, punto)] donde un tubo se mete en un conducto."""
    out = []
    cajas = [(c, _caja(c[0])) for c in conductos]
    for k, t in enumerate(red.tramos, 1):
        r = N.EN10255_M[t.dn][0] / 2
        for a, b in zip(t.pts, t.pts[1:]):
            x0, x1, y0, y1, lo, hi = *sorted((a[0], b[0])), *sorted((a[1], b[1])), min(a[2], b[2]) - r, max(a[2], b[2]) + r
            for (poly, z0, z1, nom), q in cajas:
                if hi > z0 and lo < z1 and x1 >= q[0] and x0 <= q[2] and y1 >= q[1] and y0 <= q[3]:
                    p = _toca(a, b, poly)
                    if p and (t.n or f"T{k:02d}", nom) not in {o[:2] for o in out}:
                        out.append((t.n or f"T{k:02d}", nom, (p[0], p[1], min(max((z0 + z1) / 2, lo), hi))))
    return out


def _avisos(t: Trazado, plantas) -> None:
    """Pasos de pared y choques con conductos."""
    por = {p.nombre: p for p in plantas}
    for k, x in enumerate(t.red.tramos):
        x.n = f"T{k + 1:02d}"
        pl = por.get(t.planta_de.get(k, ""))
        if pl is None or not pl.recintos or len({p[2] for p in x.pts}) > 1:
            continue
        m = _Malla(pl.recintos, [], [])
        fuera = 0.0
        for a, b in zip(x.pts, x.pts[1:]):
            n = max(1, int(math.dist(a, b) / 100.0))
            fuera += sum(m.factor((a[0] + (b[0] - a[0]) * (i + .5) / n, a[1] + (b[1] - a[1]) * (i + .5) / n)) > 1 for i in range(n)) * math.dist(a, b) / n
        if fuera > 150.0:
            t.avisos.append(f"{x.n} ({pl.nombre}): {fuera / 1000:.1f} m van por dentro de una pared o un cuarto, o fuera del sector. Mira los pasamuros y su sellado.".replace(".", ",", 1))
    for pl in plantas:
        sub = Red(t.red.nudos, [x for k, x in enumerate(t.red.tramos) if t.planta_de.get(k) in (pl.nombre, "")])
        for n, c, p in choques(sub, pl.conductos):
            t.avisos.append(f"{n} ({pl.nombre}) choca con {c}: sube o baja el tubo, o muévelo.")
