# SPDX-License-Identifier: GPL-3.0-or-later
"""Alinear solas las plantas de un edificio: qué giro, escala y desplazamiento cuadran un plano con otro.

Cada estudio dibuja las plantas como quiere: con las mismas coordenadas, una al lado de otra, giradas o en otras
unidades. Lo que se repite en vertical dice cómo casan:

1. :func:`rasgos` saca de un plano ya leído (:class:`core.dxf.Drawing`) los **pilares** (bloques o contornos de la
   capa de estructura con medida de pilar), los **huecos verticales** (ascensores, escaleras, patinillos) y las
   esquinas de los muros.
2. :func:`candidatas` busca las colocaciones que hacen coincidir los pilares de un plano con los de la planta de
   referencia, de mejor a peor. Los huecos desempatan y sirven de comprobación. Si no hay pilares en común, prueba
   con las esquinas de los muros.
3. :func:`alinear` decide y lo explica: «ya cuadra», «clara», «dudosa» (hay dos colocaciones casi iguales o pocos
   pilares: el técnico elige o pincha un punto) o «sin_datos». Nunca se aplica nada sin su confirmación.
4. :func:`con_punto` afina la colocación a partir de un punto que el técnico marca en los dos planos.

Las vigas no se usan: cambian de una planta a otra. Un plano en espejo no se reconoce.

Medidas de reconocimiento (criterio RedAire, no son exigencias; solo sirven para encontrar cosas en el dibujo): las
constantes de abajo.

Python puro, sin FreeCAD.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import arq

Pt = Tuple[float, float]
Box = Tuple[float, float, float, float]

PILAR_MIN, PILAR_MAX = 150.0, 2000.0      # lados de un pilar (mm)
HUECO_MIN, HUECO_MAX = 800.0, 4500.0      # lados de un hueco de ascensor o patinillo (mm)
HUELLA = (220.0, 380.0)                   # separación entre peldaños dibujados (mm)
PELDANO = (600.0, 3000.0)                 # ancho de un peldaño (mm)
N_PELDANOS = 5                            # peldaños seguidos para decir que es una escalera
TOL_BUSCA = 150.0                         # un pilar casa con otro si sus centros quedan a menos de esto (cambian de medida)
TOL_BIEN = 25.0                           # y «cuadra» si queda a menos de esto
TOL_HUECO = 400.0                         # lo mismo para huecos (en cada planta se dibujan algo distintos)
MIN_PARES = 4                             # pilares en común para dar una colocación por clara
MIN_PARTE = 0.30                          # y qué parte de los del plano que menos tiene
EMPATE = 0.90                             # otra colocación con esta parte de los puntos de la mejor es un empate
DISTINTA = 500.0                          # dos colocaciones son distintas si difieren más que esto (mm)
YA = 5.0                                  # diferencia que no merece mover el plano (mm)
MAX_PUNTOS = 400                          # puntos por plano que se comparan (coste)
TOL_ASCENSOR = 50.0                       # si los ascensores piden otra cosa que los pilares por más de esto, se avisa
#: unidades mal puestas que se prueban si en el plano no sale ningún pilar (mm, cm, m, pulgadas, pies)
ESCALAS = (10.0, 100.0, 1000.0, 0.1, 0.01, 0.001, 25.4, 1 / 25.4, 304.8, 1 / 304.8)

ASCENSOR, ESCALERA, PATINILLO, HUECO = "ascensor", "escalera", "patinillo", "hueco"
#: cómo se dice cada cosa (singular, plural)
NOMBRES = {ASCENSOR: ("ascensor", "ascensores"), ESCALERA: ("escalera", "escaleras"),
           PATINILLO: ("patinillo", "patinillos"), HUECO: ("hueco con aspa", "huecos con aspa")}
_RE_ASC = re.compile(r"ASCENSOR|ELEVADOR|MONTACARG|MONTACOCH|\bLIFT|ELEVATOR|EVTR")
_RE_ESC = re.compile(r"ESCALERA|STAIR|STRS|PELDAN")
_RE_PAT = re.compile(r"PATINILLO|SHAFT|SHFT|PATIO DE INSTAL")
_RE_NO = re.compile(r"PUERTA|DOOR|ESCALA|CARTEL|SENAL")
_FUERA = ("plazas", "coches", "mobiliario", "cotas", "textos", "superficies")


@dataclass
class Punto:
    """Algo que se repite en vertical: centro y lados de su caja (mm del plano)."""
    x: float
    y: float
    a: float = 0.0
    b: float = 0.0


@dataclass
class Nucleo:
    """Hueco vertical reconocido: qué es, su caja y por qué se cree."""
    tipo: str
    caja: Box
    porque: str = ""

    @property
    def centro(self) -> Pt:
        return (self.caja[0] + self.caja[2]) / 2.0, (self.caja[1] + self.caja[3]) / 2.0


@dataclass
class Rasgos:
    """Lo que se compara de un plano. ``fondo``: líneas de muros, estructura y escaleras para enseñarlo."""
    pilares: List[Punto] = field(default_factory=list)
    nucleos: List[Nucleo] = field(default_factory=list)
    esquinas: List[Punto] = field(default_factory=list)
    angulos: List[float] = field(default_factory=list)
    fondo: List[List[Pt]] = field(default_factory=list)
    de_donde: str = ""
    unidades: float = 1.0        # por cuánto hay que multiplicar el plano para que esté en mm (1 = ya lo está)

    def resumen(self) -> str:
        """«62 pilares, 3 ascensores y 2 escaleras»."""
        n = len(self.pilares)
        bits = [f"{n} pilar" + ("" if n == 1 else "es")]
        for t, (uno, varios) in NOMBRES.items():
            k = sum(1 for c in self.nucleos if c.tipo == t)
            if k:
                bits.append(f"{k} {uno if k == 1 else varios}")
        return bits[0] if len(bits) == 1 else ", ".join(bits[:-1]) + " y " + bits[-1]


@dataclass
class Colocacion:
    """Transformación del plano al modelo (q = escala · giro · p + d) y lo bien que casa."""
    escala: float = 1.0
    giro: float = 0.0            # grados
    dx: float = 0.0
    dy: float = 0.0
    pares: int = 0               # pilares (o esquinas) emparejados, uno a uno
    bien: int = 0                # de ellos, a menos de TOL_BIEN
    posibles: int = 0            # los del plano que menos tiene
    medio: float = 0.0           # separación media de los emparejados (mm)
    maximo: float = 0.0
    ascensores: int = 0          # ascensores de la misma medida en los dos planos
    sep_asc: float = 0.0         # a cuánto quedan uno de otro (mediana, mm)
    nucleos: int = 0             # huecos verticales que coinciden
    puntos: float = 0.0          # para ordenar
    con: str = "pilares"

    def aplica(self, p: Pt) -> Pt:
        a = math.radians(self.giro)
        c, s = math.cos(a) * self.escala, math.sin(a) * self.escala
        return p[0] * c - p[1] * s + self.dx, p[0] * s + p[1] * c + self.dy


@dataclass
class Propuesta:
    """Resultado para una planta: ``estado`` (igual, clara, dudosa, sin_datos), opciones y la frase que lo explica."""
    estado: str
    opciones: List[Colocacion] = field(default_factory=list)
    texto: str = ""
    mueve: float = 0.0           # cuánto se mueve el plano respecto a como está (mm)


# ---------------------------------------------------------------- reconocer
def _caja(pts: Iterable[Pt]) -> Box:
    pts = list(pts)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _lados(c: Box) -> Tuple[float, float]:
    return c[2] - c[0], c[3] - c[1]


def _pilar(c: Box) -> bool:
    a, b = _lados(c)
    return PILAR_MIN <= min(a, b) and max(a, b) <= PILAR_MAX


def _junta(cajas: Sequence[Box], holgura: float) -> List[Box]:
    """Une las cajas que se tocan (o casi: ``holgura``) en grupos y devuelve la caja de cada grupo."""
    n = len(cajas)
    padre = list(range(n))

    def raiz(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i
    orden = sorted(range(n), key=lambda i: cajas[i][0])
    activas: List[int] = []
    for i in orden:
        c = cajas[i]
        activas = [j for j in activas if cajas[j][2] + holgura >= c[0]]
        for j in activas:
            d = cajas[j]
            if d[1] <= c[3] + holgura and c[1] <= d[3] + holgura:
                padre[raiz(i)] = raiz(j)
        activas.append(i)
    grupos: Dict[int, Box] = {}
    for i, c in enumerate(cajas):
        r = raiz(i)
        g = grupos.get(r)
        grupos[r] = c if g is None else (min(g[0], c[0]), min(g[1], c[1]), max(g[2], c[2]), max(g[3], c[3]))
    return list(grupos.values())


def _sin_repetir(cajas: Iterable[Box], d: float = 100.0) -> List[Punto]:
    """Cajas → puntos, sin repetir los que tienen el centro a menos de ``d`` (el pilar y su trama, dos planos
    superpuestos): queda el mayor."""
    out: List[Punto] = []
    celdas: Dict[Tuple[int, int], List[Punto]] = {}
    for c in sorted(cajas, key=lambda c: -(c[2] - c[0]) * (c[3] - c[1])):
        p = Punto((c[0] + c[2]) / 2.0, (c[1] + c[3]) / 2.0, *_lados(c))
        k = (int(p.x // d), int(p.y // d))
        if any(math.hypot(q.x - p.x, q.y - p.y) < d
               for i in (-1, 0, 1) for j in (-1, 0, 1) for q in celdas.get((k[0] + i, k[1] + j), ())):
            continue
        celdas.setdefault(k, []).append(p)
        out.append(p)
    return out


def _cerrada(pl: Sequence[Pt]) -> bool:
    return len(pl) >= 4 and math.hypot(pl[0][0] - pl[-1][0], pl[0][1] - pl[-1][1]) < 1.0


def _pilares(d, roles: Dict[str, str]) -> Tuple[List[Punto], str]:
    capas = [n for n in d.layers if roles.get(n) == "estructura"]
    cajas = [i.box for i in d.inserts
             if (roles.get(i.layer) == "estructura" or arq.name_says(i.name, ("estructura",))) and _pilar(i.box)]
    for n in capas:
        pls = d.layers[n]
        cajas += [c for c in (_caja(p) for p in pls if _cerrada(p)) if _pilar(c)]
        # pilares dibujados con líneas sueltas (también con las esquinas redondeadas sin dibujar)
        cajas += [c for c in _junta([_caja(p) for p in pls if max(_lados(_caja(p))) <= PILAR_MAX], 80.0) if _pilar(c)]
    pts = _sin_repetir(cajas)
    if len(pts) >= MIN_PARES:
        return pts, "capas " + ", ".join(sorted(capas)) if capas else "bloques de pilar"
    # sin capa de pilares: contornos cerrados de cuatro lados con medida de pilar
    cajas = [c for n, pls in d.layers.items() if roles.get(n) not in _FUERA + ("puertas", "ventanas", "vigas")
             for c in (_caja(p) for p in pls if _cerrada(p) and len(p) == 5) if _pilar(c) and max(_lados(c)) <= 1200.0]
    otros = _sin_repetir(cajas)
    if len(otros) > len(pts):
        return otros, "recuadros con medida de pilar (no hay capa de pilares reconocida)"
    return pts, "capas " + ", ".join(sorted(capas)) if capas else ""


def _segs(pls: Iterable[Sequence[Pt]]) -> List[Tuple[Pt, Pt]]:
    return [(a, b) for pl in pls for a, b in zip(pl, pl[1:])]


def _aspas(segs: Sequence[Tuple[Pt, Pt]]) -> List[Box]:
    """Rectángulos marcados con sus dos diagonales: dos líneas iguales que se cruzan en su punto medio."""
    medios: Dict[Tuple[int, int], List[Tuple[Pt, Pt, float]]] = {}
    out = []
    for a, b in segs:
        dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
        largo = math.hypot(dx, dy)
        if not HUECO_MIN <= largo <= HUECO_MAX * 1.5 or min(dx, dy) < 0.15 * largo:
            continue
        mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
        k = (int(mx // 50), int(my // 50))
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for c, e, l2 in medios.get((k[0] + i, k[1] + j), ()):
                    cruz = (b[0] - a[0]) * (e[1] - c[1]) - (b[1] - a[1]) * (e[0] - c[0])
                    if abs(largo - l2) < 60.0 and abs(cruz) > 0.25 * largo * l2 and math.hypot(
                            (c[0] + e[0]) / 2.0 - mx, (c[1] + e[1]) / 2.0 - my) < 50.0:
                        out.append(_caja((a, b, c, e)))
        medios.setdefault(k, []).append((a, b, largo))
    return [c for c in out if min(_lados(c)) >= HUECO_MIN and max(_lados(c)) <= HUECO_MAX]


def _escaleras(segs: Sequence[Tuple[Pt, Pt]]) -> List[Box]:
    """Tramos de escalera: al menos N_PELDANOS líneas paralelas, iguales y seguidas a una huella de distancia."""
    fam: Dict[Tuple[int, int, int], List[Tuple[float, Tuple[Pt, Pt]]]] = {}
    for a, b in segs:
        dx, dy = b[0] - a[0], b[1] - a[1]
        largo = math.hypot(dx, dy)
        if not PELDANO[0] <= largo <= PELDANO[1]:
            continue
        ang = math.degrees(math.atan2(dy, dx)) % 180.0
        t = math.radians(ang if ang < 179.0 else ang - 180.0)
        mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
        u = mx * math.cos(t) + my * math.sin(t)          # a lo largo del peldaño
        v = -mx * math.sin(t) + my * math.cos(t)         # a lo largo del tramo
        fam.setdefault((round(math.degrees(t) / 2.0), round(largo / 100.0), round(u / 200.0)), []).append((v, (a, b)))
    out = []
    for lst in fam.values():
        lst.sort(key=lambda e: e[0])
        serie = [lst[0]]
        paso = 0.0

        def cierra():
            if len(serie) >= N_PELDANOS:
                out.append(_caja(p for _, s in serie for p in s))
        for e in lst[1:]:
            h = e[0] - serie[-1][0]
            if h < 20.0:
                continue                                 # la misma línea repetida
            if HUELLA[0] <= h <= HUELLA[1] and (not paso or abs(h - paso) <= 15.0):
                paso = paso or h
                serie.append(e)
            else:
                cierra()
                serie, paso = [e], 0.0
        cierra()
    return _junta(out, 300.0)


def _dentro(p: Pt, c: Box, m: float = 0.0) -> bool:
    return c[0] - m <= p[0] <= c[2] + m and c[1] - m <= p[1] <= c[3] + m


def _nucleos(d, roles: Dict[str, str]) -> List[Nucleo]:
    """Ascensores, escaleras, patinillos y huecos con aspa del plano, cada uno con el porqué."""
    out: List[Nucleo] = []

    def pon(tipo, caja, porque):
        a, b = _lados(caja)
        tope = 12000.0 if tipo == ESCALERA else HUECO_MAX
        if min(a, b) < HUECO_MIN or max(a, b) > tope:
            return
        n = Nucleo(tipo, caja, porque)
        for o in out:
            if o.tipo == tipo and (_dentro(n.centro, o.caja) or _dentro(o.centro, caja)):
                return
            if tipo == HUECO and _dentro(n.centro, o.caja):
                return                                   # ya se sabe qué es
        out.append(n)
    for i in d.inserts:
        n = arq.norm(i.name)
        if _RE_NO.search(n):
            continue
        if _RE_ASC.search(n):
            pon(ASCENSOR, i.box, "por el nombre del bloque")
        elif _RE_PAT.search(n):
            pon(PATINILLO, i.box, "por el nombre del bloque")
    for n, pls in d.layers.items():
        u = arq.norm(n)
        tipo = ASCENSOR if _RE_ASC.search(u) else PATINILLO if _RE_PAT.search(u) else None
        if tipo and not _RE_NO.search(u):
            for c in _junta([_caja(p) for p in pls], 5.0):
                pon(tipo, c, f"por la capa {n}")
    segs = _segs(pl for n, pls in d.layers.items() if roles.get(n) not in _FUERA for pl in pls)
    aspas = _aspas(segs)
    for t in d.texts:                                    # el rótulo da nombre al recuadro que lo rodea
        u = arq.norm(t.text)
        tipo = ASCENSOR if _RE_ASC.search(u) else PATINILLO if _RE_PAT.search(u) else None
        if tipo:
            c = min((c for c in aspas if _dentro(t.pos, c, 300.0)), key=lambda c: _lados(c)[0] * _lados(c)[1], default=None)
            if c is None:
                c = min((c for n, pls in d.layers.items() if roles.get(n) not in _FUERA for pl in pls if _cerrada(pl)
                         for c in (_caja(pl),) if _dentro(t.pos, c) and HUECO_MIN <= min(_lados(c))
                         and max(_lados(c)) <= HUECO_MAX), key=lambda c: _lados(c)[0] * _lados(c)[1], default=None)
            if c is not None:
                pon(tipo, c, f"por el rótulo «{t.text.strip()[:30]}»")
    for c in _escaleras(segs):
        pon(ESCALERA, c, "por sus peldaños")
    for c in aspas:
        pon(HUECO, c, "recuadro con sus dos diagonales: ascensor o patinillo")
    return out


def _angulos(segs: Sequence[Tuple[Pt, Pt]], n: int = 2) -> List[float]:
    """Direcciones principales del dibujo (grados, entre 0 y 90), por metros de línea."""
    datos = []
    for a, b in segs:
        largo = math.hypot(b[0] - a[0], b[1] - a[1])
        if largo >= 500.0:
            datos.append((math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 90.0, largo))
    hist: Dict[int, float] = {}
    for g, largo in datos:
        hist[int(g * 2) % 180] = hist.get(int(g * 2) % 180, 0.0) + largo
    out: List[float] = []
    for k in sorted(hist, key=lambda k: -(hist[k] + hist.get((k - 1) % 180, 0) + hist.get((k + 1) % 180, 0))):
        g0 = k / 2.0 + 0.25
        if any(abs((g0 - o + 45.0) % 90.0 - 45.0) < 2.0 for o in out):
            continue
        cerca = [((g - g0 + 45.0) % 90.0 - 45.0, largo) for g, largo in datos]
        cerca = [(e, largo) for e, largo in cerca if abs(e) <= 0.75]
        out.append((g0 + sum(e * w for e, w in cerca) / sum(w for _, w in cerca)) % 90.0)
        if len(out) >= n:
            break
    return out or [0.0]


def _a_escala(d, k: float):
    """Copia del plano con todo multiplicado por ``k``."""
    from .dxf import Drawing, Insert, Text
    out = Drawing()
    out.layers = {n: [[(x * k, y * k) for x, y in pl] for pl in pls] for n, pls in d.layers.items()}
    out.texts = [Text(t.layer, t.text, (t.pos[0] * k, t.pos[1] * k), t.height * k) for t in d.texts]
    out.inserts = [Insert(i.name, i.layer, (i.pos[0] * k, i.pos[1] * k), tuple(v * k for v in i.box),
                          (i.size[0] * k, i.size[1] * k), i.depth) for i in d.inserts]
    return out


def _unidades(d, roles: Dict[str, str]) -> float:
    """1 si en la capa de estructura hay pilares con su medida; si no, la unidad con la que sí los hay (un plano en
    cm o en metros leído como mm)."""
    capas = {n: pls for n, pls in d.layers.items() if roles.get(n) == "estructura"}
    if not capas:
        return 1.0
    from .dxf import Drawing
    solo = Drawing(layers=capas)

    def cuantos(k):
        cajas = [_caja(p) for pls in _a_escala(solo, k).layers.values() for p in pls]
        return sum(1 for c in _junta([c for c in cajas if max(_lados(c)) <= PILAR_MAX], 80.0) if _pilar(c))
    if cuantos(1.0) >= MIN_PARES or any(i.layer in capas and _pilar(i.box) for i in d.inserts):
        return 1.0
    n, k = max(((cuantos(k), k) for k in ESCALAS), key=lambda e: e[0])
    return k if n >= MIN_PARES else 1.0


def rasgos(d, roles: Optional[Dict[str, str]] = None) -> Rasgos:
    """Saca de un plano lo que sirve para alinearlo. ``roles``: {capa: rol} (si faltan, los propone ``arq``)."""
    roles = roles or arq.roles_dict(arq.classify_layers(d))
    k = _unidades(d, roles)
    if k != 1.0:
        r = rasgos(_a_escala(d, k), roles)
        r = coloca(r, Colocacion(1.0 / k))
        r.unidades = k
        return r
    r = Rasgos()
    r.pilares, r.de_donde = _pilares(d, roles)
    r.nucleos = _nucleos(d, roles)
    muros, _ = arq.boundary_layers(d, {n: (v if v in ("muros", "estructura") else "cotas" if v in _FUERA else v)
                                       for n, v in roles.items()})
    lineas = [pl for n in muros for pl in d.layers[n]]
    segs = _segs(lineas)
    r.angulos = _angulos(segs)
    largas = sorted((s for s in segs if math.hypot(s[0][0] - s[1][0], s[0][1] - s[1][1]) >= 1000.0),
                    key=lambda s: -math.hypot(s[0][0] - s[1][0], s[0][1] - s[1][1]))[:MAX_PUNTOS]
    r.esquinas = _sin_repetir([(p[0], p[1], p[0], p[1]) for s in largas for p in s], 50.0)[:MAX_PUNTOS]
    esc = [pl for n, pls in d.layers.items() if n not in muros and _RE_ESC.search(arq.norm(n)) for pl in pls]
    r.fondo = lineas + esc
    return r


# ---------------------------------------------------------------- casar
def _pareja(ref: Sequence[Punto], pts: Sequence[Pt], tol: float) -> List[Tuple[int, int, float]]:
    """Empareja uno a uno (i de ref, j de pts, separación), los más cercanos primero."""
    celda: Dict[Tuple[int, int], List[int]] = {}
    for i, p in enumerate(ref):
        celda.setdefault((int(p.x // tol), int(p.y // tol)), []).append(i)
    cand = []
    for j, (x, y) in enumerate(pts):
        kx, ky = int(x // tol), int(y // tol)
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                for i in celda.get((kx + a, ky + b), ()):
                    s = math.hypot(ref[i].x - x, ref[i].y - y)
                    if s <= tol:
                        cand.append((s, i, j))
    cand.sort()
    vi, vj, out = set(), set(), []
    for s, i, j in cand:
        if i not in vi and j not in vj:
            vi.add(i)
            vj.add(j)
            out.append((i, j, s))
    return out


def _mediana(v: Sequence[float]) -> float:
    v = sorted(v)
    n = len(v)
    return (v[n // 2] + v[(n - 1) // 2]) / 2.0


def _ajusta(ref: Sequence[Punto], pts: Sequence[Punto], c: Colocacion, tol: float) -> Colocacion:
    """Afina giro y desplazamiento con los pares que casan (la mediana quita los pilares que cambian de medida)."""
    for vuelta in range(4):
        par = _pareja(ref, [c.aplica((p.x, p.y)) for p in pts], tol)
        if not par:
            return c
        q = [c.aplica((pts[j].x, pts[j].y)) for _, j, _ in par]
        ex = _mediana([ref[i].x - a[0] for (i, _, _), a in zip(par, q)])
        ey = _mediana([ref[i].y - a[1] for (i, _, _), a in zip(par, q)])
        buenos = [(ref[i], pts[j]) for (i, j, _), a in zip(par, q)
                  if math.hypot(ref[i].x - a[0] - ex, ref[i].y - a[1] - ey) <= (60.0 if vuelta < 2 else TOL_BIEN)]
        nueva = Colocacion(c.escala, c.giro, c.dx + ex, c.dy + ey)
        if len(buenos) >= 3:
            n = len(buenos)
            ax, ay = sum(r.x for r, _ in buenos) / n, sum(r.y for r, _ in buenos) / n
            bx, by = sum(p.x for _, p in buenos) / n, sum(p.y for _, p in buenos) / n
            sc = sum((p.x - bx) * (r.x - ax) + (p.y - by) * (r.y - ay) for r, p in buenos)
            ss = sum((p.x - bx) * (r.y - ay) - (p.y - by) * (r.x - ax) for r, p in buenos)
            g = math.degrees(math.atan2(ss, sc))
            g = c.giro + ((g - c.giro + 180.0) % 360.0 - 180.0)
            if abs(g - c.giro) > 1.0:
                g = c.giro
            if abs(g - round(g / 90.0) * 90.0) < 0.02:
                g = round(g / 90.0) * 90.0               # lo normal: el plano no está girado 0,01°
            nueva = Colocacion(c.escala, g)
            x, y = nueva.aplica((bx, by))
            nueva.dx, nueva.dy = ax - x, ay - y
        c = nueva
    return c


def _parecidos(a: str, b: str) -> bool:
    """¿Pueden ser el mismo hueco? El del aspa puede ser un ascensor o un patinillo."""
    return a == b or HUECO in (a, b) and ESCALERA not in (a, b)


def _ascensores(ref: Rasgos, r: Rasgos, c: Colocacion) -> List[Pt]:
    """Lo que le falta a cada ascensor del plano para caer en el mismo ascensor (misma medida) de la referencia."""
    out = []
    libres = [n for n in ref.nucleos if n.tipo == ASCENSOR]
    girado = round(c.giro / 90.0) % 2 == 1
    for n in r.nucleos:
        if n.tipo != ASCENSOR:
            continue
        a, b = _lados(n.caja)
        a, b = (b * c.escala, a * c.escala) if girado else (a * c.escala, b * c.escala)
        q = c.aplica(n.centro)
        cerca = [(math.hypot(m.centro[0] - q[0], m.centro[1] - q[1]), i) for i, m in enumerate(libres)
                 if abs(_lados(m.caja)[0] - a) <= 60.0 and abs(_lados(m.caja)[1] - b) <= 60.0]
        if cerca and min(cerca)[0] <= TOL_HUECO:
            m = libres.pop(min(cerca)[1])
            out.append((m.centro[0] - q[0], m.centro[1] - q[1]))
    return out


def _mide(ref: Rasgos, r: Rasgos, c: Colocacion, a: Sequence[Punto], b: Sequence[Punto], tol: float,
          con: str) -> Colocacion:
    """Rellena lo bien que casa la colocación."""
    par = _pareja(a, [c.aplica((p.x, p.y)) for p in b], tol)
    sep = [s for _, _, s in par]
    c.pares, c.bien, c.posibles, c.con = len(par), sum(1 for s in sep if s <= TOL_BIEN), min(len(a), len(b)), con
    c.medio, c.maximo = (sum(sep) / len(sep), max(sep)) if sep else (0.0, 0.0)
    c.nucleos = 0
    libres = list(ref.nucleos)
    for n in r.nucleos:
        q = c.aplica(n.centro)
        hit = next((o for o in libres if _parecidos(o.tipo, n.tipo)
                    and math.hypot(o.centro[0] - q[0], o.centro[1] - q[1]) <= TOL_HUECO), None)
        if hit is not None:
            libres.remove(hit)
            c.nucleos += 1
    asc = _ascensores(ref, r, c)
    c.ascensores = len(asc)
    c.sep_asc = math.hypot(_mediana([e[0] for e in asc]), _mediana([e[1] for e in asc])) if asc else 0.0
    igual = 0.0
    if con == "pilares":                                 # la misma medida, además del mismo sitio
        girado = round(c.giro / 90.0) % 2 == 1
        for i, j, _ in par:
            m = (b[j].b, b[j].a) if girado else (b[j].a, b[j].b)
            if abs(a[i].a - m[0] * c.escala) <= 60.0 and abs(a[i].b - m[1] * c.escala) <= 60.0:
                igual += 1.0
    c.puntos = c.bien + 0.5 * (c.pares - c.bien) + 0.5 * igual + 2.0 * c.nucleos
    return c


def _distintas(a: Colocacion, b: Colocacion, centro: Pt) -> bool:
    p, q = a.aplica(centro), b.aplica(centro)
    giro = abs((a.giro - b.giro + 180.0) % 360.0 - 180.0)
    return giro > 1.0 or abs(a.escala / b.escala - 1.0) > 0.01 or math.hypot(p[0] - q[0], p[1] - q[1]) > DISTINTA


def _centro(pts: Sequence[Punto]) -> Pt:
    return (sum(p.x for p in pts) / len(pts), sum(p.y for p in pts) / len(pts)) if pts else (0.0, 0.0)


def _reparte(pts: Sequence[Punto]) -> List[Punto]:
    """Como mucho MAX_PUNTOS, cogidos de todo el plano."""
    if len(pts) <= MAX_PUNTOS:
        return list(pts)
    k = len(pts) / MAX_PUNTOS
    return [pts[int(i * k)] for i in range(MAX_PUNTOS)]


def _busca(ref: Rasgos, r: Rasgos, a: Sequence[Punto], b: Sequence[Punto], tol: float, con: str,
           escala: float) -> List[Colocacion]:
    """Vota el desplazamiento para cada giro posible y afina los más votados."""
    giros = {0.0}
    for ga in ref.angulos:
        for gb in r.angulos:
            giros |= {round((ga - gb + k) % 360.0, 4) for k in (0.0, 90.0, 180.0, 270.0)}
    lista: List[float] = []
    for g in sorted(giros, key=lambda g: min(g, 360.0 - g)):
        if all(abs((g - o + 180.0) % 360.0 - 180.0) > 0.05 for o in lista):
            lista.append(g)
    votos: List[Tuple[int, float, int, int]] = []
    va, vb = _reparte(a), _reparte(b)
    for g in lista:
        giro = Colocacion(escala, g)
        q = [giro.aplica((p.x, p.y)) for p in vb]
        cuenta: Dict[Tuple[int, int], int] = {}
        for p in va:
            for x, y in q:
                k = (int((p.x - x) // tol), int((p.y - y) // tol))
                cuenta[k] = cuenta.get(k, 0) + 1
        suma = {}
        for (i, j), n in cuenta.items():
            if n >= 2:                                   # el pico puede caer en el borde entre celdas
                suma[(i, j)] = n + max(cuenta.get((i + s, j), 0) for s in (-1, 1)) + max(
                    cuenta.get((i, j + s), 0) for s in (-1, 1))
        votos += [(n, g, i, j) for (i, j), n in sorted(suma.items(), key=lambda e: -e[1])[:12]]
    votos.sort(key=lambda v: -v[0])
    return _sin_gemelas([_mide(ref, r, _ajusta(a, b, Colocacion(escala, g, (i + 0.5) * tol, (j + 0.5) * tol), tol * 1.5),
                               a, b, tol, con) for n, g, i, j in votos[:40]], _centro(b))


def _sin_gemelas(lista: Iterable[Colocacion], centro: Pt) -> List[Colocacion]:
    """De mejor a peor, y de las que son casi la misma solo la mejor."""
    out: List[Colocacion] = []
    for c in sorted(lista, key=lambda c: -c.puntos):
        if all(_distintas(c, o, centro) for o in out):
            out.append(c)
    return out


def _clara(c: Colocacion) -> bool:
    return c.bien >= MIN_PARES and c.pares >= MIN_PARTE * c.posibles


def _sin_iguales(v: Iterable[float]) -> List[float]:
    out: List[float] = []
    for x in v:
        if all(abs(x / o - 1.0) > 1e-6 for o in out):
            out.append(x)
    return out


def candidatas(ref: Rasgos, r: Rasgos, actual: Optional[Colocacion] = None, maximo: int = 4) -> List[Colocacion]:
    """Colocaciones posibles del plano ``r`` sobre la referencia (ya en coordenadas del modelo), de mejor a peor.
    ``actual``: cómo está puesto ahora (se prueba la primera: lo normal es que las plantas compartan
    coordenadas)."""
    actual = actual or Colocacion()
    vias = (("pilares", ref.pilares, r.pilares, TOL_BUSCA), ("esquinas de muros", ref.esquinas, r.esquinas, 50.0))
    todo: List[Colocacion] = []
    for escala in _sin_iguales((actual.escala, r.unidades / ref.unidades)):
        for con, a, b, tol in vias:
            if len(a) < 2 or len(b) < 2:
                continue
            lista = _busca(ref, r, a, b, tol, con, escala)
            if escala == actual.escala:
                lista.append(_mide(ref, r, _ajusta(a, b, actual, tol), a, b, tol, con))
            lista = _sin_gemelas((c for c in lista if c.pares >= 2), _centro(b))
            if lista and _clara(lista[0]):
                return lista[:maximo]
            todo += lista[:maximo]
    return sorted(todo, key=lambda c: (-c.puntos))[:maximo]


def frase(c: Colocacion) -> str:
    """Lo bien que casa, en palabras."""
    if c.con == "ascensores":
        return (f"coinciden {c.ascensores} ascensor{'' if c.ascensores == 1 else 'es'}; los pilares quedan a "
                f"{c.medio:.0f} mm de media")
    t = (f"coinciden {c.pares} de {c.posibles} {'pilares' if c.con == 'punto' else c.con}; {c.bien} a menos de {TOL_BIEN:.0f} mm "
         f"(separación media {c.medio:.0f} mm, la mayor {c.maximo:.0f} mm)")
    if c.nucleos:
        t += f" y {c.nucleos} hueco" + ("" if c.nucleos == 1 else "s") + " de ascensor, escalera o patinillo"
    return t


def desplazamiento(r: Rasgos, a: Colocacion, b: Colocacion) -> float:
    """Lo que se mueve el plano (mm, el pilar que más) al pasar de la colocación ``a`` a la ``b``."""
    pts = r.pilares or r.esquinas or [Punto(0.0, 0.0)]
    return max(math.hypot(p[0] - q[0], p[1] - q[1])
               for p, q in ((a.aplica((t.x, t.y)), b.aplica((t.x, t.y))) for t in pts))


def _resuelve(r: Rasgos, actual: Colocacion, op: List[Colocacion]) -> Propuesta:
    """Decide si la mejor colocación es clara, dudosa o la que ya tiene."""
    if not op:
        return Propuesta("sin_datos", [], "no encuentro nada que se repita en las dos plantas: marca el mismo punto en "
                                          "los dos planos")
    c = op[0]
    mueve = desplazamiento(r, actual, c)
    if not _clara(c):
        return Propuesta("dudosa", op, "muy poco en común: " + frase(c) + ". Comprueba el dibujo o marca un punto", mueve)
    if len(op) > 1 and op[1].puntos >= EMPATE * c.puntos:
        return Propuesta("dudosa", op, "hay más de una colocación que casa casi igual: " + frase(c)
                         + ". Elige la buena o marca un punto", mueve)
    if mueve <= YA:
        return Propuesta("igual", op, "ya cuadra: " + frase(c), mueve)
    return Propuesta("clara", op, frase(c), mueve)


def _por_ascensores(ref: Rasgos, r: Rasgos, c: Colocacion) -> Optional[Colocacion]:
    """La colocación que cuadra los ascensores, si no es la de los pilares (en obra pasa: cada plano trae la
    estructura movida respecto a la arquitectura)."""
    if not c.ascensores or c.sep_asc <= TOL_ASCENSOR:
        return None
    e = _ascensores(ref, r, c)
    a = Colocacion(c.escala, c.giro, c.dx + _mediana([v[0] for v in e]), c.dy + _mediana([v[1] for v in e]))
    a = _mide(ref, r, a, ref.pilares, r.pilares, TOL_BUSCA * 2, "pilares")
    a.con = "ascensores"
    return a


def alinear(ref: Rasgos, r: Rasgos, actual: Optional[Colocacion] = None) -> Propuesta:
    """Propuesta para colocar el plano ``r`` sobre ``ref`` (rasgos ya en coordenadas del modelo)."""
    actual = actual or Colocacion()
    p = _resuelve(r, actual, candidatas(ref, r, actual))
    otra = _por_ascensores(ref, r, p.opciones[0]) if p.estado in ("igual", "clara") else None
    if otra is not None:
        c = p.opciones[0]
        uno = c.ascensores == 1
        p.estado = "dudosa"
        p.opciones = [c, otra]
        p.texto = (f"los {c.con} y {'el ascensor' if uno else 'los ascensores'} no dicen lo mismo: con los {c.con}, "
                   f"{'el ascensor queda' if uno else f'los {c.ascensores} ascensores quedan'} a {c.sep_asc:.0f} mm de "
                   f"donde {'está' if uno else 'están'} en la otra planta. Con los {c.con}: {frase(c)}. Elige cuál manda")
    return p


def con_punto(ref: Rasgos, r: Rasgos, actual: Colocacion, en_plano: Pt, en_modelo: Pt) -> Colocacion:
    """Colocación a partir de un mismo punto marcado en el plano (coordenadas del plano) y en la referencia
    (modelo). Si alguna candidata lo lleva ahí (a menos de 1 m), esa, que es más fina que el clic; si no, el
    punto exacto con el giro y la escala que tenía."""
    for c in candidatas(ref, r, actual, 12):
        q = c.aplica(en_plano)
        if c.pares >= 3 and math.hypot(q[0] - en_modelo[0], q[1] - en_modelo[1]) <= 1000.0:
            return c
    c = Colocacion(actual.escala, actual.giro)
    q = c.aplica(en_plano)
    c.dx, c.dy = en_modelo[0] - q[0], en_modelo[1] - q[1]
    return _mide(ref, r, c, ref.pilares, r.pilares, TOL_BUSCA, "pilares")


def coloca(r: Rasgos, c: Colocacion) -> Rasgos:
    """Los rasgos del plano llevados al modelo con esa colocación (para servir de referencia a otra planta)."""
    girado = round(c.giro / 90.0) % 2 == 1

    def pt(p: Punto) -> Punto:
        x, y = c.aplica((p.x, p.y))
        a, b = (p.b, p.a) if girado else (p.a, p.b)
        return Punto(x, y, a * c.escala, b * c.escala)

    def caja(b: Box) -> Box:
        return _caja([c.aplica(q) for q in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]))])
    return Rasgos([pt(p) for p in r.pilares], [Nucleo(n.tipo, caja(n.caja), n.porque) for n in r.nucleos],
                  [pt(p) for p in r.esquinas], [(g + c.giro) % 90.0 for g in r.angulos],
                  [[c.aplica(p) for p in pl] for pl in r.fondo], r.de_donde, r.unidades / c.escala)


def orden(n: int, base: int) -> List[int]:
    """Orden en que se alinean las plantas (de abajo arriba) desde la de referencia: primero las vecinas."""
    return sorted((i for i in range(n) if i != base), key=lambda i: (abs(i - base), i))


def elige_base(lista: Sequence[Rasgos], con_dibujo: Sequence[int] = ()) -> int:
    """Planta de referencia propuesta: la que ya tiene cosas dibujadas (su plano no debe moverse) o, si no hay, la
    que tiene más pilares."""
    cand = list(con_dibujo) or list(range(len(lista)))
    return max(cand, key=lambda i: (len(lista[i].pilares), -i)) if cand else 0


def alinear_todas(lista: Sequence[Rasgos], actuales: Sequence[Colocacion], base: int) -> List[Propuesta]:
    """Propuestas de todas las plantas (de abajo arriba). Cada una se compara con la de referencia y, si con ella
    no queda claro, con las ya alineadas más cercanas: los pilares cambian poco entre plantas seguidas."""
    out: List[Optional[Propuesta]] = [None] * len(lista)
    out[base] = Propuesta("referencia", [actuales[base]], "no se mueve: las demás se llevan a ella", 0.0)
    puestas = {base: coloca(lista[base], actuales[base])}
    for i in orden(len(lista), base):
        mejor = None
        for j in [base] + sorted((k for k in puestas if k != base), key=lambda k: abs(k - i)):
            p = alinear(puestas[j], lista[i], actuales[i])
            if mejor is None or (p.opciones and (p.estado in ("igual", "clara") or p.opciones[0].puntos
                                                 > (mejor.opciones[0].puntos if mejor.opciones else 0.0))):
                mejor = p
            if p.estado in ("igual", "clara"):
                break
        out[i] = mejor
        if mejor.estado in ("igual", "clara"):
            puestas[i] = coloca(lista[i], mejor.opciones[0])
    return out  # type: ignore[return-value]
