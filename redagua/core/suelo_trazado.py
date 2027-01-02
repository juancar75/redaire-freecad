# SPDX-License-Identifier: GPL-3.0-or-later
"""Trazado del suelo radiante: la espiral de cada sala y los tubos hasta el colector. Sin FreeCAD ni Qt.

**Espiral** (:func:`circuitos`). La sala se divide en celdas de dos pasos de tubo. Las celdas libres (dentro del
contorno y fuera de muebles, duchas…) se recorren siguiendo la pared hacia dentro, lo que da un árbol en espiral; el tubo
es el borde de ese árbol. Así la ida y el retorno van siempre juntos, a un paso, sin cruzarse, y la espiral rodea
cualquier mueble. Junto a la fachada las celdas son más bajas: el paso más junto.

**Tubos hasta el colector** (:func:`conectar`). Cada pareja ida-retorno busca camino por una retícula, sin pisar las
espirales ni los muebles; atravesar una pared fuera de la puerta cuesta mucho y se cuenta (pasamuros). Los caminos salen
todos a la vez (flujo de coste mínimo): ninguno pisa a otro, el total es el más corto y cada salida del colector queda
asignada sin cruces.

Las medidas de este módulo que no salen del plano son HIPÓTESIS editables (``DEFAULTS``) hasta elegir fabricante.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

Pt = Tuple[float, float]

#: mm. HIPÓTESIS hasta tener el manual del fabricante
DEFAULTS = {
    "separacion": 100.0,     # del tubo a paredes y muebles (la UNE-EN 1264-4 pide más de 50 a paredes y más de 200 a chimeneas y huecos)
    "junto": 50.0,           # entre la ida y el retorno de una pareja camino del colector
    "reticula": 100.0,       # entre parejas camino del colector
    "radio": 80.0,           # radio de curva del tubo (se reduce si no cabe)
    "puerta": 900.0,         # ancho de paso por el punto de entrada
}
FACHADAS = ("Ninguna", "Enfrente", "Izquierda", "Derecha")
_VEC = ((0, 1), (1, 0), (0, -1), (-1, 0))        # norte, este, sur, oeste (sentido horario)


class Duda(ValueError):
    """Falta un dato o la sala no admite el trazado: el mensaje es para el técnico."""


@dataclass
class Espiral:
    """El tubo de un circuito dentro de su sala, de la entrada a la salida."""
    puntos: List[Pt]
    entrada: Pt                 # punto medio entre los dos extremos
    sentido: Pt                 # hacia dentro de la sala
    area_m2: float              # suelo que cubre
    area_fachada_m2: float = 0.0

    @property
    def longitud_m(self) -> float:
        return largo(self.puntos) / 1000.0


@dataclass
class Trazado:
    espirales: List[Espiral]
    area_m2: float              # sala menos muebles
    sin_cubrir_m2: float
    avisos: List[str] = field(default_factory=list)


def largo(p: Sequence) -> float:
    """Longitud de una polilínea (2D o 3D)."""
    return sum(math.dist(a, b) for a, b in zip(p, p[1:]))


def area(poly: Sequence[Pt]) -> float:
    """Área sin signo, en las unidades del contorno."""
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, list(poly[1:]) + [poly[0]]))) / 2.0


def dentro(p: Pt, poly: Sequence[Pt]) -> bool:
    """¿Está el punto dentro del contorno?"""
    r = False
    for (x1, y1), (x2, y2) in zip(poly, list(poly[1:]) + [poly[0]]):
        if (y1 > p[1]) != (y2 > p[1]) and p[0] < (x2 - x1) * (p[1] - y1) / (y2 - y1) + x1:
            r = not r
    return r


def _dist_seg(p: Pt, a: Pt, b: Pt) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _lados(poly):
    return list(zip(poly, list(poly[1:]) + [poly[0]]))


def _corta(a: Pt, b: Pt, c: Pt, d: Pt) -> bool:
    def g(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return (g(a, b, c) > 0) != (g(a, b, d) > 0) and (g(c, d, a) > 0) != (g(c, d, b) > 0)


def _gira(p: Pt, c: float, s: float) -> Pt:
    return (p[0] * c - p[1] * s, p[0] * s + p[1] * c)


def pared_de(contorno: Sequence[Pt], entrada: Pt) -> Tuple[Pt, Pt]:
    """(punto de la pared más cercano a ``entrada``, sentido hacia dentro de la sala)."""
    a, b = min(_lados(contorno), key=lambda s: _dist_seg(entrada, *s))
    L = math.dist(a, b) or 1.0
    u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    t = max(0.0, min(L, (entrada[0] - a[0]) * u[0] + (entrada[1] - a[1]) * u[1]))
    q = (a[0] + u[0] * t, a[1] + u[1] * t)
    m = (a[0] + u[0] * L / 2, a[1] + u[1] * L / 2)
    n = (-u[1], u[0])
    return (q, n) if dentro((m[0] + n[0], m[1] + n[1]), contorno) else (q, (-n[0], -n[1]))


# ------------------------------------------------------------------ celdas
def _bandas(lo: float, hi: float, paso: float, junto_lo: float, junto_hi: float, paso_f: float, des: float):
    """Límites de las celdas entre ``lo`` y ``hi``: de dos pasos, y de dos pasos de fachada en sus franjas."""
    bajo, alto, a, b = [], [], lo, hi
    for _ in range(int(round(junto_lo / (2 * paso_f))) if junto_lo else 0):
        bajo.append((a, a + 2 * paso_f, True))
        a += 2 * paso_f
    for _ in range(int(round(junto_hi / (2 * paso_f))) if junto_hi else 0):
        alto.insert(0, (b - 2 * paso_f, b, True))
        b -= 2 * paso_f
    medio, x = [], a + des
    while x + 2 * paso <= b + 1:
        medio.append((x, x + 2 * paso, False))
        x += 2 * paso
    if medio:                                # lo que sobra a cada lado: una fila más junta, en módulos de 50 mm
        w = _relleno(medio[0][0] - a, paso)
        if w:
            medio.insert(0, (medio[0][0] - w, medio[0][0], False))
        w = _relleno(b - medio[-1][1], paso)
        if w:
            medio.append((medio[-1][1], medio[-1][1] + w, False))
    return bajo + medio + alto


def _relleno(hueco: float, paso: float) -> float:
    """Ancho de la celda de relleno que cabe en ``hueco`` (paso de 100 mm o más, menor que el normal); 0 si ninguna."""
    t = 50.0 * math.floor((hueco + 0.5) / 100.0)
    return 2 * t if 100.0 <= t < paso else 0.0


def _libres(xs, ys, contorno, zonas, sep: float):
    """Celdas cuyo tubo (el cuadrado interior) queda a ``sep`` o más de paredes y muebles."""
    lados = _lados(contorno) + [s for z in zonas for s in _lados(z)]
    out = set()
    for i, (x0, x1, _) in enumerate(xs):
        for j, (y0, y1, _) in enumerate(ys):
            dx, dy = (x1 - x0) / 4, (y1 - y0) / 4
            q = [(x0 + dx, y0 + dy), (x1 - dx, y0 + dy), (x1 - dx, y1 - dy), (x0 + dx, y1 - dy)]
            c = ((x0 + x1) / 2, (y0 + y1) / 2)
            if not dentro(c, contorno) or any(dentro(c, z) for z in zonas):
                continue
            if any(min(_dist_seg(p, a, b) for p in q) < sep - 0.5 or _toca(a, b, q) for a, b in lados):
                continue
            out.add((i, j))
    return out


def _toca(a: Pt, b: Pt, q: Sequence[Pt]) -> bool:
    """¿El lado a-b entra en el cuadrado q?"""
    return dentro(a, q) or dentro(b, q) or any(_corta(a, b, c, d) for c, d in _lados(q))


def _isla(celdas, desde):
    vis, pila = {desde}, [desde]
    while pila:
        i, j = pila.pop()
        for dx, dy in _VEC:
            k = (i + dx, j + dy)
            if k in celdas and k not in vis:
                vis.add(k)
                pila.append(k)
    return vis


def _arbol(celdas, ini):
    """Árbol en espiral: siempre con la pared a la izquierda; donde se cierra, vuelve y rellena lo que quede."""
    lig: Dict[Tuple[int, int], set] = {c: set() for c in celdas}
    vis, pila = {ini}, [(ini, 0)]
    while pila:
        c, d = pila[-1]
        for g in (3, 0, 1, 2):
            e = (d + g) % 4
            k = (c[0] + _VEC[e][0], c[1] + _VEC[e][1])
            if k in celdas and k not in vis:
                vis.add(k)
                lig[c].add(e)
                lig[k].add((e + 2) % 4)
                pila.append((k, e))
                break
        else:
            pila.pop()
    return lig


def _borde(lig, ini, xs, ys) -> List[Pt]:
    """El tubo: borde del árbol, abierto por el lado sur de la celda de entrada (de su izquierda a su derecha)."""
    def pt(c, e, o):                       # esquina interior (este?, norte?)
        x0, x1 = xs[c[0]][:2]
        y0, y1 = ys[c[1]][:2]
        return (x0 + (x1 - x0) * (0.75 if e else 0.25), y0 + (y1 - y0) * (0.75 if o else 0.25))
    ESQ = {0: ((0, 1), (1, 1)), 1: ((1, 1), (1, 0)), 2: ((1, 0), (0, 0)), 3: ((0, 0), (0, 1))}   # horario
    c, lado, pts = ini, 3, [pt(ini, 0, 0)]
    # se camina en sentido horario; en cada lado abierto se pasa a la celda vecina
    for _ in range(8 * len(lig) + 8):
        if lado in lig[c]:
            c = (c[0] + _VEC[lado][0], c[1] + _VEC[lado][1])
            lado = (lado + 3) % 4
            pts.append(pt(c, *ESQ[lado][0]))
            continue
        if c == ini and lado == 2:
            break
        pts.append(pt(c, *ESQ[lado][1]))
        lado = (lado + 1) % 4
    return limpia(pts)


def limpia(p: Sequence) -> List:
    """Quita puntos repetidos y alineados (2D o 3D)."""
    out: List = []
    for q in p:
        if out and math.dist(out[-1], q) < 0.01:
            continue
        if len(out) > 1:
            a, b = out[-2], out[-1]
            if math.dist(a, b) + math.dist(b, q) - math.dist(a, q) < 1e-6:
                out.pop()
        out.append(tuple(q))
    return out


@dataclass
class Tramo:
    """Trozo recto o curvo del eje de un tubo (3D, mm). Recto si ``radio`` es 0."""
    a: tuple
    b: tuple
    sentido: tuple = ()              # dirección de llegada a la curva
    centro: tuple = ()
    eje: tuple = ()                  # eje de giro
    angulo: float = 0.0              # grados
    radio: float = 0.0

    @property
    def largo(self) -> float:
        """Longitud del eje."""
        return math.radians(self.angulo) * self.radio if self.radio else math.dist(self.a, self.b)

    @property
    def medio(self) -> tuple:
        """Punto del eje a mitad de la curva."""
        k = [(p + q) / 2 - c for p, q, c in zip(self.a, self.b, self.centro)]
        m = math.hypot(*k)
        return tuple(c + v / m * self.radio for c, v in zip(self.centro, k))


def curvado(pts: Sequence, radio: float, minimo: float = 8.0) -> List[Tramo]:
    """Eje de un tubo que pasa por ``pts`` (3D) con sus esquinas en curva de radio ``radio``, o menos si no cabe; por debajo de
    ``minimo`` se queda la esquina viva."""
    p = limpia([tuple(q) for q in pts])
    out: List[Tramo] = []
    if len(p) < 2:
        return out

    def uni(a, b):
        d = math.dist(a, b)
        return tuple((y - x) / d for x, y in zip(a, b))
    a = p[0]
    for i in range(1, len(p)):
        b, rc, t = p[i], 0.0, 0.0
        u = uni(p[i - 1], b)
        if i < len(p) - 1:
            w = uni(b, p[i + 1])
            ang = math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(u, w)))))
            if 1e-3 < ang < 3.0:
                t = math.tan(ang / 2)
                rc = min(radio, 0.49 * min(math.dist(p[i - 1], b), math.dist(b, p[i + 1])) / t)
        if rc <= minimo:
            rc = 0.0
        fin = tuple(x - v * rc * t for x, v in zip(b, u))
        if math.dist(a, fin) > 0.1:
            out.append(Tramo(a, fin))
        a = b
        if rc:
            n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
            m = math.hypot(*n)
            n = tuple(x / m for x in n)
            lado = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])
            a = tuple(x + v * rc * t for x, v in zip(b, w))
            out.append(Tramo(fin, a, u, tuple(x + v * rc for x, v in zip(fin, lado)), n, math.degrees(ang), rc))
    return out


def recorta(tramos: Sequence[Tramo], s0: float, s1: float) -> List[Tramo]:
    """El trozo de un eje entre las distancias ``s0`` y ``s1`` desde su principio (mm)."""
    def gira(v, eje, g):
        c, s = math.cos(g), math.sin(g)
        e = sum(x * y for x, y in zip(v, eje))
        x = (eje[1] * v[2] - eje[2] * v[1], eje[2] * v[0] - eje[0] * v[2], eje[0] * v[1] - eje[1] * v[0])
        return tuple(p * c + q * s + k * e * (1 - c) for p, q, k in zip(v, x, eje))
    out, s = [], 0.0
    for t in tramos:
        L = t.largo
        a, b = max(0.0, s0 - s), min(L, s1 - s)
        s += L
        if b - a < 0.5:
            continue
        if t.radio:
            v = tuple(p - c for p, c in zip(t.a, t.centro))
            p, q = (tuple(c + x for c, x in zip(t.centro, gira(v, t.eje, d / t.radio))) for d in (a, b))
            out.append(Tramo(p, q, gira(t.sentido, t.eje, a / t.radio), t.centro, t.eje, math.degrees((b - a) / t.radio), t.radio))
        else:
            out.append(Tramo(*(tuple(x + (y - x) * d / L for x, y in zip(t.a, t.b)) for d in (a, b))))
    return out


def circuitos(contorno: Sequence[Pt], entrada: Pt, paso: float, zonas: Sequence[Sequence[Pt]] = (),
              fachada: str = "Ninguna", paso_fachada: float = 0.0, franja: float = 1000.0, n: int = 0,
              longitud_max_m: float = 120.0, separacion: float = DEFAULTS["separacion"]) -> Trazado:
    """Espirales de una sala. ``entrada``: por dónde entra el tubo (la puerta). ``fachada``: pared del ventanal vista
    desde la puerta. ``n``: circuitos (0: los que hagan falta para no pasar de ``longitud_max_m``, que es un criterio
    del fabricante, no de la norma)."""
    if len(contorno) < 3:
        raise Duda("La sala no tiene contorno.")
    if not 50.0 <= paso <= 375.0:
        raise Duda("El paso del tubo tiene que estar entre 50 y 375 mm.")
    if fachada not in FACHADAS:
        raise Duda(f"Pared del ventanal desconocida: {fachada}.")
    pf = paso_fachada if fachada != "Ninguna" and paso_fachada > 0 else 0.0
    if pf and not 50.0 <= pf <= 375.0:
        raise Duda("El paso junto a la fachada tiene que estar entre 50 y 375 mm.")
    q, nn = pared_de(contorno, entrada)
    # ejes locales: la pared de entrada abajo y la sala hacia arriba
    c, s = nn[1], nn[0]
    loc = [_gira(p, c, s) for p in contorno]
    zs = [[_gira(p, c, s) for p in z] for z in zonas]
    e = _gira(q, c, s)
    x0, x1 = min(p[0] for p in loc), max(p[0] for p in loc)
    y0, y1 = min(p[1] for p in loc), max(p[1] for p in loc)
    neta = _area_neta(loc, zs)

    def celdas(px, py):
        m = separacion - paso / 2            # el tubo va a medio paso del borde de su celda
        mf = separacion - (pf or paso) / 2
        xs = _bandas(x0 + (mf if fachada == "Izquierda" else m), x1 - (mf if fachada == "Derecha" else m), paso,
                     franja if pf and fachada == "Izquierda" else 0, franja if pf and fachada == "Derecha" else 0,
                     pf, px)
        ys = _bandas(y0 + m, y1 - (mf if fachada == "Enfrente" else m), paso, 0,
                     franja if pf and fachada == "Enfrente" else 0, pf, py)
        return xs, ys, _libres(xs, ys, loc, zs, separacion)

    def cubre(t):                             # lo que más cubra y, a igualdad, con menos celdas (menos tubo)
        return round(sum((t[0][i][1] - t[0][i][0]) * (t[1][j][1] - t[1][j][0]) for i, j in t[2])), -len(t[2])
    pasos = [k * paso / 4 for k in range(8)]
    xs, ys, libres = max((celdas(px, py) for px in pasos for py in pasos), key=cubre)
    if not libres:
        raise Duda("No cabe ningún circuito: la sala es muy pequeña o los muebles la ocupan entera.")

    def centro(k):
        return ((xs[k[0]][0] + xs[k[0]][1]) / 2, (ys[k[1]][0] + ys[k[1]][1]) / 2)

    def boca(grupo):
        """Celda por la que entra el circuito: da a la pared de la puerta y es la más cercana a ella."""
        ab = [k for k in grupo if (k[0], k[1] - 1) not in libres]
        return min(ab, key=lambda k: abs(centro(k)[0] - e[0]) + 2 * abs(centro(k)[1] - e[1]))
    todo = _isla(libres, boca(libres))
    partes = n
    if n <= 0:
        L = sum((xs[i][1] - xs[i][0]) * (ys[j][1] - ys[j][0]) / _paso_de(xs, ys, i, j, paso, pf)
                for i, j in todo) / 1000.0
        partes = max(1, math.ceil(L / longitud_max_m))
    avisos, esp, cub = [], [], 0.0
    c2, s2 = c, -s
    for grupo in _reparte(todo, partes, xs, ys):
        b = boca(grupo)
        g = _isla(grupo, b)
        borde = _borde(_arbol(g, b), b, xs, ys)
        a_f = sum((xs[i][1] - xs[i][0]) * (ys[j][1] - ys[j][0]) for i, j in g if xs[i][2] or ys[j][2])
        a_t = sum((xs[i][1] - xs[i][0]) * (ys[j][1] - ys[j][0]) for i, j in g)
        cub += a_t
        m = ((borde[0][0] + borde[-1][0]) / 2, borde[0][1])
        esp.append(Espiral([_gira(p, c2, s2) for p in borde], _gira(m, c2, s2), nn, a_t / 1e6, a_f / 1e6))
    falta = max(0.0, neta - cub) / 1e6
    if len(todo) < len(libres):
        avisos.append("Hay una zona de la sala separada por muebles: no lleva tubo.")
    if falta > 0.25 * neta / 1e6:
        avisos.append(f"Quedan {falta:.1f} m² sin tubo de {neta / 1e6:.1f} m² libres.")
    return Trazado(esp, neta / 1e6, falta, avisos)


def _paso_de(xs, ys, i, j, paso, pf):
    """Paso equivalente de una celda: m² por metro de tubo (cuatro lados de subcelda)."""
    return ((xs[i][1] - xs[i][0]) + (ys[j][1] - ys[j][0])) / 4


def _area_neta(loc, zs) -> float:
    """Área de la sala menos los muebles que quedan dentro (cuadrícula de 25 mm si los hay)."""
    if not zs:
        return area(loc)
    h, tapado = 25.0, 0
    vistos = set()
    for z in zs:
        for i in range(int(min(p[0] for p in z) // h), int(max(p[0] for p in z) // h) + 1):
            for j in range(int(min(p[1] for p in z) // h), int(max(p[1] for p in z) // h) + 1):
                p = ((i + 0.5) * h, (j + 0.5) * h)
                if (i, j) not in vistos and dentro(p, z) and dentro(p, loc):
                    vistos.add((i, j))
                    tapado += 1
    return area(loc) - tapado * h * h


def _reparte(celdas, n: int, xs, ys) -> List[set]:
    """Divide las celdas en ``n`` franjas de área parecida, a lo ancho de la pared de la puerta."""
    if n <= 1:
        return [set(celdas)]
    cols: Dict[int, List] = {}
    for k in celdas:
        cols.setdefault(k[0], []).append(k)
    if len(cols) < 2 * n:
        raise Duda(f"No caben {n} circuitos a lo ancho de la sala: usa un paso mayor o divide la sala.")
    a = {i: sum((xs[i][1] - xs[i][0]) * (ys[k[1]][1] - ys[k[1]][0]) for k in ks) for i, ks in cols.items()}
    total, acc, out = sum(a.values()), 0.0, [set() for _ in range(n)]
    for i in sorted(cols):
        g = min(n - 1, int((acc + a[i] / 2) / total * n))
        out[g].update(cols[i])
        acc += a[i]
    return [g for g in out if g]


# ------------------------------------------------------------------ hasta el colector
@dataclass
class Sala:
    """Lo que hace falta de una sala para llevar sus tubos al colector."""
    contorno: Sequence[Pt]
    entrada: Pt
    espirales: Sequence[Espiral]
    zonas: Sequence[Sequence[Pt]] = ()


@dataclass
class Conexion:
    """Pareja de tubos de un circuito, del colector a la sala."""
    sala: int
    espiral: int
    salida: int                 # posición en el colector, de 0 a n-1
    ida: List[Pt]
    retorno: List[Pt]
    pasamuros: int = 0


def salidas_suelo(pos: Pt, sentido: Pt, n: int, sep: float = DEFAULTS["reticula"], fondo: float = 150.0) -> List[Pt]:
    """Dónde llega al suelo cada pareja, delante del colector. La 0, a la izquierda mirando desde la pared."""
    u = (sentido[1], -sentido[0])            # a la derecha mirando desde la pared
    return [(pos[0] + sentido[0] * fondo + u[0] * (i - (n - 1) / 2) * sep,
             pos[1] + sentido[1] * fondo + u[1] * (i - (n - 1) / 2) * sep) for i in range(n)]


def paralela(p: Sequence[Pt], d: float) -> List[Pt]:
    """Polilínea a distancia ``d`` a la izquierda de ``p`` (esquinas a inglete)."""
    p = limpia(p)
    if len(p) < 2:
        return list(p)
    ns = []
    for a, b in zip(p, p[1:]):
        L = math.dist(a, b)
        ns.append((-(b[1] - a[1]) / L, (b[0] - a[0]) / L))
    out = [(p[0][0] + ns[0][0] * d, p[0][1] + ns[0][1] * d)]
    for i in range(1, len(p) - 1):
        a, b = ns[i - 1], ns[i]
        k = d / max(0.3, 1 + a[0] * b[0] + a[1] * b[1])
        out.append((p[i][0] + (a[0] + b[0]) * k, p[i][1] + (a[1] + b[1]) * k))
    out.append((p[-1][0] + ns[-1][0] * d, p[-1][1] + ns[-1][1] * d))
    return out


def conectar(salas: Sequence[Sala], colector: Pt, sentido: Pt, muros: Sequence[Tuple[Pt, Pt]] = (),
             junto: float = DEFAULTS["junto"], h: float = DEFAULTS["reticula"],
             puerta: float = DEFAULTS["puerta"], ajenas: Sequence[Sala] = (),
             obstaculos: Sequence[Sequence[Pt]] = ()) -> List[Conexion]:
    """Lleva la ida y el retorno de cada circuito a su salida del colector, sin cruces. ``muros``: segmentos del plano que
    no son contorno de una sala (las puertas son sus huecos). ``ajenas``: salas de otro colector, que tampoco se pisan;
    ``obstaculos``: tubos (y colectores) ya puestos."""
    redes = [(i, k) for i, s in enumerate(salas) for k in range(len(s.espirales))]
    if not redes:
        return []
    # retícula alineada con el colector
    ax = (sentido[1], -sentido[0])
    base = salidas_suelo(colector, sentido, len(redes), h)

    def nodo(p):
        d = (p[0] - base[0][0], p[1] - base[0][1])
        return (round((d[0] * ax[0] + d[1] * ax[1]) / h), round((d[0] * sentido[0] + d[1] * sentido[1]) / h))

    def pto(k):
        return (base[0][0] + ax[0] * k[0] * h + sentido[0] * k[1] * h,
                base[0][1] + ax[1] * k[0] * h + sentido[1] * k[1] * h)
    todas = list(salas) + list(ajenas)
    todos = [p for s in todas for p in s.contorno] + [colector]
    kk = [nodo(p) for p in todos]
    lim = (min(k[0] for k in kk) - 8, max(k[0] for k in kk) + 8, min(k[1] for k in kk) - 8, max(k[1] for k in kk) + 8)
    # ocupado por tubo o muebles
    ocupado = set()

    def ocupa(a, b, r):
        m = max(1, int(math.dist(a, b) / (h / 2)))
        for t in range(m + 1):
            p = (a[0] + (b[0] - a[0]) * t / m, a[1] + (b[1] - a[1]) * t / m)
            c = nodo(p)
            for di in range(-2, 3):
                for dj in range(-2, 3):
                    k = (c[0] + di, c[1] + dj)
                    if _dist_seg(pto(k), a, b) < r - 0.5:
                        ocupado.add(k)
    for pl in obstaculos:
        for a, b in zip(pl, pl[1:]):
            ocupa(a, b, junto / 2 + 45.0)
    for s in todas:
        for e in s.espirales:
            for a, b in zip(e.puntos, e.puntos[1:]):
                ocupa(a, b, junto / 2 + 45.0)
        for z in s.zonas:
            ks = [nodo(p) for p in z]
            for i in range(min(k[0] for k in ks) - 1, max(k[0] for k in ks) + 2):
                for j in range(min(k[1] for k in ks) - 1, max(k[1] for k in ks) + 2):
                    if dentro(pto((i, j)), z):
                        ocupado.add((i, j))
    paredes = [(a, b, i) for i, s in enumerate(todas) for a, b in _lados(s.contorno)] + [(a, b, -1) for a, b in muros]
    cache: Dict[Tuple, int] = {}
    pegado: Dict[Tuple[int, int], bool] = {}
    cerca: Dict[Tuple[int, int], List] = {}
    for w in paredes:                        # paredes por cuadros de 1 m, para no mirarlas todas en cada paso
        m = max(1, int(math.dist(w[0], w[1]) / 250))
        for t in range(m + 1):
            x, y = w[0][0] + (w[1][0] - w[0][0]) * t / m, w[0][1] + (w[1][1] - w[0][1]) * t / m
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    lst = cerca.setdefault((int(x // 1000) + di, int(y // 1000) + dj), [])
                    if w not in lst:
                        lst.append(w)

    def en_pared(k):
        """¿Va el tubo por dentro de una pared (a menos de media pareja de su cara) fuera de una puerta?"""
        if k not in pegado:
            a = pto(k)
            pegado[k] = any(_dist_seg(a, p, q) < h / 2 + 15.0 and not (i >= 0 and math.dist(a, todas[i].entrada) <= puerta / 2)
                            for p, q, i in cerca.get((int(a[0] // 1000), int(a[1] // 1000)), ()))
        return pegado[k]

    def cruza(k, m):
        """Paredes que atraviesa el paso k→m fuera de una puerta."""
        key = (k, m) if k < m else (m, k)
        if key not in cache:
            a, b = pto(k), pto(m)
            md = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            v = 0
            for p, q, i in cerca.get((int(md[0] // 1000), int(md[1] // 1000)), ()):
                if _corta(a, b, p, q) and not (i >= 0 and math.dist(md, todas[i].entrada) <= puerta / 2):
                    v += 1
            cache[key] = v
        return cache[key]
    ini = []
    for i, k in redes:
        e = salas[i].espirales[k]
        for d in (1.0, 1.5, 2.0, 2.5, 3.0):
            c = nodo((e.entrada[0] - e.sentido[0] * h * d, e.entrada[1] - e.sentido[1] * h * d))
            if c not in ocupado and c not in ini:
                break
        else:
            raise Duda("No hay sitio para llevar los tubos de una sala a su puerta: separa más el tubo de la pared.")
        ini.append(c)
    metas = {(i, 0): i for i in range(len(redes))}
    detras = {(i, j) for i in range(-3, len(redes) + 3) for j in range(-6, 0)}       # detrás del colector no se pasa
    no = ocupado | detras

    def coste(k, m):
        lateral = (k in metas or m in metas) and k[1] == m[1]     # a la salida del colector se llega de frente
        return 1.0 + 1000.0 * cruza(k, m) + (300.0 if en_pared(m) else 0.0) + (50.0 if lateral else 0.0)
    rutas = _flujo(ini, set(metas), no, lim, coste)
    if rutas is None:
        raise Duda("Los tubos no llegan al colector sin cruzarse: revisa las puertas, acerca el colector o pon otro.")
    for _ in range(3):                       # con los demás quietos, cada uno se endereza (menos curvas)
        for r in range(len(redes)):
            otros = {k for q in range(len(redes)) if q != r for k in rutas[q]}
            rutas[r] = _camino(ini[r], set(metas) - otros, no | otros, lim, coste) or rutas[r]
    out = []
    for (i, k), ruta in zip(redes, rutas):
        e = salas[i].espirales[k]
        eje = [pto(c) for c in reversed(ruta)]               # del colector a la sala: la ida, a la izquierda
        out.append(Conexion(i, k, metas[ruta[-1]], paralela(eje, junto / 2) + [e.puntos[0]],
                            paralela(eje, -junto / 2) + [e.puntos[-1]],
                            math.ceil((sum(cruza(a, b) for a, b in zip(ruta, ruta[1:]))          # dos caras por tabique
                                       + (math.dist(e.entrada, salas[i].entrada) > puerta / 2 + junto)) / 2)))
    return out


def _flujo(ini, metas, no, lim, coste):
    """Caminos sin puntos comunes de cada ``ini`` a una meta cualquiera, de coste total mínimo (flujo de coste mínimo con
    un solo paso por nodo). None si no caben todos."""
    sig: Dict = {}                           # flujo: de cada nodo ocupado, al siguiente
    ant: Dict = {}
    pot: Dict = {}
    fin: set = set()                         # metas ya usadas
    for s0 in ini:
        # estados (nodo, 0) = entrando, (nodo, 1) = saliendo
        d = {(s0, 0): 0.0}
        de: Dict = {}
        cola, hecho = [(0.0, (s0, 0))], set()
        while cola:
            g, st = heapq.heappop(cola)
            if st in hecho:
                continue
            hecho.add(st)
            k, sal = st
            sucesores = []
            usado = k in sig or k in fin
            if not sal:
                if not usado:
                    sucesores.append(((k, 1), 0.0))
                if k in ant:                 # deshacer el tramo por el que otro llega aquí
                    sucesores.append(((ant[k], 1), -coste(ant[k], k)))
            else:
                if usado:                    # volver a su entrada
                    sucesores.append(((k, 0), 0.0))
                for dx, dy in _VEC:
                    m = (k[0] + dx, k[1] + dy)
                    if m in no or sig.get(k) == m or m in ini and m != s0 and m not in sig:
                        continue
                    if lim[0] <= m[0] <= lim[1] and lim[2] <= m[1] <= lim[3]:
                        sucesores.append(((m, 0), coste(k, m)))
            for t, c in sucesores:
                v = g + max(0.0, c + pot.get(st, 0.0) - pot.get(t, 0.0))
                if v < d.get(t, 1e18) - 1e-9:
                    d[t] = v
                    de[t] = st
                    heapq.heappush(cola, (v, t))
        libres = [(d[(k, 1)] + pot.get((k, 1), 0.0), k) for k in metas if k not in fin and (k, 1) in d]
        if not libres:
            return None
        tope = max(d.values())
        cam, st = [], (min(libres)[1], 1)
        fin.add(st[0])
        while st is not None:
            cam.append(st)
            st = de.get(st)
        cam.reverse()
        quita, pon = [], []
        for (a, sa), (b, sb) in zip(cam, cam[1:]):
            if sa == 1 and sb == 0 and a != b:
                pon.append((a, b))
            elif sa == 0 and sb == 1 and a != b:
                quita.append((b, a))
        for a, b in quita:
            if sig.get(a) == b:
                del sig[a]
                ant.pop(b, None)
        for a, b in pon:
            sig[a] = b
            ant[b] = a
        for st in set(d) | set(pot):
            pot[st] = pot.get(st, 0.0) + d.get(st, tope)
    out = []
    for s0 in ini:
        r = [s0]
        while r[-1] in sig:
            r.append(sig[r[-1]])
        if r[-1] not in metas:
            return None
        out.append(r)
    return out


def _camino(a, metas, no, lim, coste):
    """Camino más barato de ``a`` a una de ``metas`` contando también las curvas (Dijkstra)."""
    cola = [(0.0, a, -1)]
    mejor = {(a, -1): 0.0}
    de: Dict = {}
    while cola:
        g, k, d = heapq.heappop(cola)
        if g > mejor.get((k, d), 1e18):
            continue
        if k in metas:
            ruta, st = [], (k, d)
            while st is not None:
                ruta.append(st[0])
                st = de.get(st)
            return ruta[::-1]
        for e, (dx, dy) in enumerate(_VEC):
            m = (k[0] + dx, k[1] + dy)
            if d >= 0 and e == (d + 2) % 4 or m in no:
                continue
            if not (lim[0] <= m[0] <= lim[1] and lim[2] <= m[1] <= lim[3]):
                continue
            c = g + coste(k, m) + (0.6 if d >= 0 and e != d else 0.0)
            if c < mejor.get((m, e), 1e18):
                mejor[(m, e)] = c
                de[(m, e)] = (k, d)
                heapq.heappush(cola, (c, m, e))
    return []


# ------------------------------------------------------------------ colector
#: mm. HIPÓTESIS: colector genérico, a sustituir por el del fabricante elegido
COLECTOR = {"entre_salidas": 50.0, "alto_ida": 700.0, "alto_retorno": 480.0, "fondo_ida": 100.0,
            "fondo_retorno": 60.0, "diametro_barra": 35.0, "extremo": 60.0}


@dataclass(frozen=True)
class Puerto:
    """Punto de conexión del colector. Posición y sentido en sus ejes: x a la derecha mirando desde la pared, y hacia la
    sala, z desde el suelo."""
    clave: str
    nombre: str
    pos: Tuple[float, float, float]
    sentido: Tuple[float, float, float]
    barra: str                  # «ida» o «retorno»


def puertos(n: int, m: Optional[dict] = None) -> List[Puerto]:
    """Todos los puertos de un colector de ``n`` circuitos: ida y retorno de cada uno, las dos conexiones generales, y
    purga y llenado/vaciado en cada barra."""
    m = {**COLECTOR, **(m or {})}
    ds, r = m["entre_salidas"], m["diametro_barra"] / 2
    x1 = (n - 1) / 2 * ds + m["extremo"]
    out = []
    for b, y, z in (("ida", m["fondo_ida"], m["alto_ida"]), ("retorno", m["fondo_retorno"], m["alto_retorno"])):
        dx = -ds / 4 if b == "ida" else ds / 4
        for i in range(n):
            out.append(Puerto(f"C{i + 1}-{b}", f"Circuito {i + 1}, {b}", ((i - (n - 1) / 2) * ds + dx, y, z - r - 25.0),
                              (0, 0, -1), b))
        out.append(Puerto(f"general-{b}", "Impulsión general" if b == "ida" else "Retorno general",
                          (-x1 - 80.0, y, z), (-1, 0, 0), b))
        out.append(Puerto(f"purga-{b}", f"Purga, {b}", (x1 - 15.0, y, z + r + 45.0), (0, 0, 1), b))
        out.append(Puerto(f"llenado-{b}", f"Llenado y vaciado, {b}", (x1 + 60.0, y, z), (1, 0, 0), b))
    return out


def piezas_colector(n: int, m: Optional[dict] = None) -> List[Tuple[str, str, tuple, tuple, float]]:
    """Cilindros con los que se representa el colector, en sus ejes: (de qué es, color, a, b, radio). «De qué es»: «cuerpo» o la clave
    del puerto con su pieza: «C3-ida» (racor), «C3-ida:caudalimetro», «C3-retorno:valvula», «C3-retorno:cabezal», «general-ida»…"""
    m = {**COLECTOR, **(m or {})}
    r = m["diametro_barra"] / 2
    x1 = (n - 1) / 2 * m["entre_salidas"] + m["extremo"]
    out = [("cuerpo", "gris", (-x1, m["fondo_" + b], m["alto_" + b]), (x1, m["fondo_" + b], m["alto_" + b]), r) for b in ("ida", "retorno")]
    out += [("cuerpo", "gris", (s * (x1 - 35), 0, m["alto_" + b]), (s * (x1 - 35), m["fondo_" + b], m["alto_" + b]), 6.0)
            for s in (-1, 1) for b in ("ida", "retorno")]
    for p in puertos(n, m):
        y, z, k = m["fondo_" + p.barra], m["alto_" + p.barra], p.clave
        x, color = p.pos[0], p.barra
        if k.startswith("C"):
            out.append((k, "laton", (x, y, z - r + 2), p.pos, 11.0))
            if p.barra == "ida":
                out.append((k + ":caudalimetro", color, (x, y, z + r - 2), (x, y, z + r + 70), 9.0))
            else:
                out += [(k + ":valvula", "laton", (x, y, z + r - 2), (x, y, z + r + 12), 13.0),
                        (k + ":cabezal", color, (x, y, z + r + 12), (x, y, z + r + 57), 18.0)]
        elif k.startswith("general"):                # llave de corte con su maneta
            out += [(k, "laton", (-x1 + 2, y, z), p.pos, r + 4), (k, color, (-x1 - 40, y + r, z), (-x1 - 40, y + r + 22, z), 6.0),
                    (k, color, (-x1 - 40, y + r + 22, z), (-x1 - 40, y + r + 22, z + 75), 7.0)]
        elif k.startswith("purga"):
            out.append((k, "laton", (x, y, z + r - 2), p.pos, 13.0))
        else:                                        # llenado y vaciado
            out += [(k, "laton", (x1 - 2, y, z), p.pos, 10.0), (k, color, (x1 + 30, y, z), (x1 + 30, y, z + 32), 5.0)]
    return out


def al_mundo(p, pos: Sequence[float], sentido: Pt) -> Tuple[float, float, float]:
    """De los ejes del colector a los del proyecto."""
    return (pos[0] + sentido[1] * p[0] + sentido[0] * p[1], pos[1] - sentido[0] * p[0] + sentido[1] * p[1],
            pos[2] + p[2])


def bajante(clave: str, n: int, suelo: Pt, z_tubo: float, pos, sentido: Pt, m: Optional[dict] = None) -> List:
    """Tubo 3D del puerto de un circuito al punto del suelo donde empieza su camino."""
    p = next(q for q in puertos(n, m) if q.clave == clave)
    a = al_mundo(p.pos, pos, sentido)
    b = (a[0], a[1], a[2] - 60.0)
    alto = pos[2] + 150.0
    y = (suelo[0] - pos[0]) * sentido[0] + (suelo[1] - pos[1]) * sentido[1]
    atras = y - p.pos[1]
    c = (suelo[0] - sentido[0] * atras, suelo[1] - sentido[1] * atras, alto)       # abanico: de 50 a 100 mm entre parejas
    d = (c[0], c[1], z_tubo)
    m = {**COLECTOR, **(m or {})}
    otra = "ida" if p.barra == "retorno" else "retorno"
    sale = m["fondo_" + otra] + m["diametro_barra"] / 2 + 15.0 - p.pos[1]
    if m["alto_" + p.barra] > m["alto_" + otra] and sale > 0:                       # baja por delante de la otra barra
        v = (a[0] + sentido[0] * sale, a[1] + sentido[1] * sale)
        w = (c[0] + sentido[0] * sale, c[1] + sentido[1] * sale)
        return limpia([a, (a[0], a[1], a[2] - 30.0), (*v, a[2] - 30.0 - sale), (*v, pos[2] + m["alto_" + otra] - 100.0), (*w, alto + sale), c, d,
                       (suelo[0], suelo[1], z_tubo)])
    return limpia([a, b, c, d, (suelo[0], suelo[1], z_tubo)])
