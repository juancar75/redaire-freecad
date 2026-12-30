# SPDX-License-Identifier: GPL-3.0-or-later
"""Todos los locales de un plano de una vez, aunque las salas estén abiertas entre sí.

Juancar (2026-12-30): «que se reconozcan los locales, paredes, alturas, vigas, cerchas, ventanas y arquitectura en
general para que sepas ventilar y climatizar los locales». Aquí sale lo que viene en una planta 2D; lo que no viene
(altura libre, canto de vigas y cerchas) no se supone: se pregunta (``gui/plano_locales.py``).

- **Locales** (:func:`recintos`): los recintos cerrados por muros, pilares, puertas y ventanas. En una nave las salas
  están abiertas unas a otras: donde un muro acaba en punta se sigue en su dirección hasta lo primero que encuentra (como
  mucho ``hueco`` mm) y ese paso queda apuntado en ``abiertos``, para que el técnico vea por dónde se ha cerrado.
- **Nombre** (:func:`nombre_en`): el rótulo que cae dentro. Sin rótulo se queda con su número y el técnico lo nombra.
- **Ventanas** (:func:`ventanas_en`): metros de ventana o carpintería en cada lado del contorno.
- **Vigas y cerchas** (:func:`vigas`): las franjas entre dos líneas paralelas de su capa, con su ancho en planta.

Todo es una PROPUESTA que el técnico confirma. ``HUECO_MM``, ``VIGA_ANCHO`` y las demás medidas son para encontrar cosas en
el dibujo (criterio RedAire, HIPÓTESIS), no exigencias. Geometría en mm. Sin FreeCAD.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import arq

Pt = Tuple[float, float]
Seg = Tuple[Pt, Pt]

HUECO_MM = 10000.0               # paso más ancho entre dos salas que se cierra al buscar los recintos
TAPA_MM = (40.0, 1000.0)         # grueso de un muro o de una mampara: largo de la línea que lo remata en punta
CARA_MM = 900.0                  # un muro en punta tiene al menos este largo; menos es un pilar
MIN_M2 = 4.0                     # recinto más pequeño que se ofrece como local
VIGA_ANCHO = (60.0, 1200.0)      # ancho en planta de una viga o cercha
VIGA_LARGO = 1500.0              # una franja más corta es un pilar o un detalle


@dataclass
class Recinto:
    """Un local encontrado en el plano (coordenadas del plano, contorno antihorario)."""
    n: int
    contorno: List[Pt]
    area_m2: float
    abiertos: List[Seg] = field(default_factory=list)     # pasos sin muro que se han cerrado con una línea
    nombre: str = ""

    @property
    def centro(self) -> Pt:
        """Un punto de dentro, para poner el número."""
        return punto_dentro(self.contorno)


def punto_dentro(poly: Sequence[Pt]) -> Pt:
    """Punto interior, en el tramo más ancho de la horizontal o la vertical por el medio del contorno."""
    x0, x1 = min(p[0] for p in poly), max(p[0] for p in poly)
    y0, y1 = min(p[1] for p in poly), max(p[1] for p in poly)
    mejor = (-1.0, tuple(poly[0]))
    for k in (0.5, 0.4, 0.6, 0.25, 0.75):
        for eje, c in ((1, y0 + (y1 - y0) * k + 0.137), (0, x0 + (x1 - x0) * k + 0.137)):
            cortes = []
            for a, b in zip(poly, list(poly[1:]) + [poly[0]]):
                if (a[eje] - c) * (b[eje] - c) < 0:
                    t = (c - a[eje]) / (b[eje] - a[eje])
                    cortes.append(a[1 - eje] + t * (b[1 - eje] - a[1 - eje]))
            cortes.sort()
            for u, v in zip(cortes[::2], cortes[1::2]):
                if v - u > mejor[0] * (1.2 if k != 0.5 else 1.0):
                    m = (u + v) / 2
                    mejor = (v - u, (m, c) if eje == 1 else (c, m))
    return mejor[1]


# ------------------------------------------------------------------ huecos entre salas
def _vecinos(segs: Sequence[Seg], tol: float):
    """(puntos, {nudo: nudos unidos}) sin quitar los cabos sueltos."""
    nodes, adj = arq._Nodes(tol), {}
    for a, b in segs:
        i, j = nodes.id(a), nodes.id(b)
        if i != j:
            adj.setdefault(i, set()).add(j)
            adj.setdefault(j, set()).add(i)
    return nodes.pts, adj


def _cara(pts, adj, i: int, j: int, n: Pt) -> float:
    """Largo de la cara recta que sale del nudo i por j en contra de n, aunque la partan otras líneas."""
    tot, a, b = 0.0, i, j
    while True:
        tot += math.dist(pts[a], pts[b])
        sig = [k for k in adj[b] if k != a and _hacia(pts[b], pts[k], n) < -0.99]
        if not sig or tot > CARA_MM:
            return tot
        a, b = b, sig[0]


def _hacia(a: Pt, b: Pt, n: Pt) -> float:
    """Coseno entre a→b y n."""
    L = math.dist(a, b)
    return ((b[0] - a[0]) * n[0] + (b[1] - a[1]) * n[1]) / L if L > 0 else 0.0


def _puntas(pts, adj) -> List[Tuple[Pt, Pt]]:
    """(punto, dirección hacia fuera) de cada muro que acaba en punta: el remate corto entre sus dos caras, o el cabo suelto
    de un muro de una sola línea."""
    out = []
    for i, nb in adj.items():
        if len(nb) == 1:
            j = next(iter(nb))
            L = math.dist(pts[i], pts[j])
            if L >= TAPA_MM[1]:
                out.append((pts[i], ((pts[i][0] - pts[j][0]) / L, (pts[i][1] - pts[j][1]) / L)))
        for j in nb:
            if j < i:
                continue
            a, c = pts[i], pts[j]
            L = math.dist(a, c)
            if not TAPA_MM[0] <= L <= TAPA_MM[1]:
                continue
            u = ((c[0] - a[0]) / L, (c[1] - a[1]) / L)
            for n in ((-u[1], u[0]), (u[1], -u[0])):
                ok = True
                for p, o in ((i, j), (j, i)):
                    cs = {k: _hacia(pts[p], pts[k], n) for k in adj[p] if k != o}
                    # todas las líneas de ese extremo vuelven hacia dentro del muro, y una es su cara (un pilar es corto)
                    if not cs or max(cs.values()) > 0.02 or \
                            max((_cara(pts, adj, p, k, n) for k, x in cs.items() if x < -0.99), default=0.0) < max(CARA_MM, 1.5 * L):
                        ok = False
                if ok:
                    out.append((((a[0] + c[0]) / 2, (a[1] + c[1]) / 2), n))
    return out


def cierres(segs: Sequence[Seg], hueco: float = HUECO_MM, tol: float = arq.GAP_MM) -> List[Seg]:
    """Líneas que cierran los pasos: de cada muro en punta, en su dirección, hasta lo primero que encuentra."""
    pts, adj = _vecinos(segs, tol)
    out = []
    for m, n in _puntas(pts, adj):
        s, f = (m[0] + n[0] * 5.0, m[1] + n[1] * 5.0), (m[0] + n[0] * hueco, m[1] + n[1] * hueco)
        r, mejor = (f[0] - s[0], f[1] - s[1]), None
        for a, b in segs:
            d = (b[0] - a[0], b[1] - a[1])
            den = r[0] * d[1] - r[1] * d[0]
            if abs(den) < 1e-9:
                continue
            t = ((a[0] - s[0]) * d[1] - (a[1] - s[1]) * d[0]) / den
            u = ((a[0] - s[0]) * r[1] - (a[1] - s[1]) * r[0]) / den
            if 0.0 < t <= 1.0 and -0.001 <= u <= 1.001 and (mejor is None or t < mejor):
                mejor = t
        if mejor is not None:
            out.append((m, (s[0] + r[0] * mejor, s[1] + r[1] * mejor)))
    return out


def _sobre(a: Pt, b: Pt, s: Seg, tol: float) -> bool:
    return all(arq._proj(p, *s)[1] <= tol for p in (a, b))


def recintos(polylines: Sequence[Sequence[Pt]], hueco: float = HUECO_MM, min_m2: float = MIN_M2,
             tol: float = arq.GAP_MM) -> List[Recinto]:
    """Los recintos de más de ``min_m2`` m², de arriba abajo y de izquierda a derecha. ``hueco`` 0: solo los cerrados."""
    segs, _n = arq.close_doors(polylines)
    segs = arq._split(segs, tol)
    ab = cierres(segs, hueco, tol) if hueco > 0 else []
    pts, adj = arq._graph(arq._split(segs + ab, tol), tol)
    out = []
    for f in arq._faces(pts, adj):
        poly = [pts[i] for i in f]
        a = arq.polygon_area(poly) / 1e6
        if a < min_m2:
            continue
        pasos = []
        for s in ab:                              # un paso es de este local si alguna arista del contorno va por él
            if math.dist(*s) > TAPA_MM[1] and any(_sobre(p, q, s, tol) for p, q in zip(poly, poly[1:] + poly[:1])):
                if not any(_sobre(s[0], s[1], t, 300.0) or _sobre(t[0], t[1], s, 300.0) for t in pasos):
                    pasos.append(s)
        out.append(Recinto(0, limpia(poly), a, pasos))
    out.sort(key=lambda r: (-round(r.centro[1] / 5000.0), r.centro[0]))
    for i, r in enumerate(out):
        r.n = i + 1
    return out


def limpia(poly: Sequence[Pt], entrante: float = 1300.0, tol: float = 60.0) -> List[Pt]:
    """Contorno sin los pilares, mochetas y puntas de muro que asoman menos de ``entrante`` mm: las paredes quedan enteras,
    que es como se nombran y por donde van los conductos. Los quiebros de verdad se quedan."""
    p = arq._simplify(_sin_picos(list(poly), tol), 5.0)
    while len(p) > 4:
        q = _sin_un_saliente(p, entrante, tol)
        if q is None:
            break
        p = arq._simplify(_sin_picos(q, tol), 20.0)
    return p


def _sin_picos(p: List[Pt], tol: float) -> List[Pt]:
    """Sin lados de menos de ``tol`` mm ni puntas que van y vuelven por la misma línea."""
    i = 0
    while len(p) > 4 and i < len(p):
        a, b, c = p[i - 1], p[i], p[(i + 1) % len(p)]
        L, M = math.dist(a, b), math.dist(b, c)
        pico = L > 0 and M > 0 and ((a[0] - b[0]) * (c[0] - b[0]) + (a[1] - b[1]) * (c[1] - b[1])) / (L * M) > 0.9995
        if L < tol or pico:
            del p[i]
            i = 0
        else:
            i += 1
    return p


def _en_recta(p: Pt, a: Pt, b: Pt, tol: float) -> bool:
    """¿p está en la recta que pasa por a y b?"""
    L = math.dist(a, b)
    return L > 1.0 and abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / L <= tol


def _sin_un_saliente(p: List[Pt], entrante: float, tol: float) -> Optional[List[Pt]]:
    """El contorno sin el primer saliente que encuentra, o None si no queda ninguno."""
    n = len(p)
    for i in range(n):
        antes, a = p[i - 1], p[i]
        for k in (3, 4, 5, 6, 7):                     # sale en a y vuelve en b a la misma pared
            if n - k < 3:
                break
            b, desp = p[(i + k) % n], p[(i + k + 1) % n]
            medio = [p[(i + j) % n] for j in range(1, k)]
            if math.dist(antes, a) < 300.0 or math.dist(b, desp) < 300.0 or not 1.0 < math.dist(a, b) <= 3 * entrante:
                continue
            if _en_recta(b, antes, a, tol) and _en_recta(desp, antes, a, 2 * tol) and \
                    (b[0] - a[0]) * (a[0] - antes[0]) + (b[1] - a[1]) * (a[1] - antes[1]) > 0 and \
                    all(arq._proj(m, a, b)[1] <= entrante for m in medio):
                return [q for q in p if q not in medio]
        b, c, desp = p[(i + 1) % n], p[(i + 2) % n], p[(i + 3) % n]      # pilar en un rincón: antes-a | a-b-c | c-desp
        if math.dist(a, b) <= entrante and math.dist(b, c) <= entrante and \
                min(math.dist(antes, a), math.dist(c, desp)) >= 300.0:
            u, v = (a[0] - antes[0], a[1] - antes[1]), (c[0] - desp[0], c[1] - desp[1])
            den = u[0] * v[1] - u[1] * v[0]
            if abs(den) > 0.5 * math.hypot(*u) * math.hypot(*v):
                t = ((desp[0] - antes[0]) * v[1] - (desp[1] - antes[1]) * v[0]) / den
                w = ((desp[0] - antes[0]) * u[1] - (desp[1] - antes[1]) * u[0]) / den
                if t > 1.0 and w > 1.0:               # las dos paredes se juntan detrás del pilar
                    e = (antes[0] + u[0] * t, antes[1] + u[1] * t)
                    if math.dist(e, a) <= entrante and math.dist(e, c) <= entrante:
                        q = [x for x in p if x not in (a, b, c)]
                        q.insert(q.index(desp), e)
                        return q
    return None


# ------------------------------------------------------------------ rótulos y ventanas
_NO_NOMBRE = re.compile(r"^[\W\d_]*$|\b(M2|M²|COTA|ESCALA|EI|RF)\b|^\\")


def nombre_en(contorno: Sequence[Pt], textos: Iterable, roles: Optional[Dict[str, str]] = None) -> str:
    """El rótulo que da nombre al local: el de letra más grande de dentro, primero en las capas de rótulos. "" si no hay."""
    roles = roles or {}
    mejor = None
    for t in textos:
        s = " ".join(t.text.split())
        if roles.get(t.layer) in ("cotas", "mobiliario") or len(s) < 3 or len(s) > 40 or _NO_NOMBRE.search(arq.norm(s)):
            continue
        if not arq.point_in_polygon(t.pos, contorno):
            continue
        k = (roles.get(t.layer) == "textos", float(t.height or 0))
        if mejor is None or k > mejor[0]:
            mejor = (k, s)
    return mejor[1] if mejor else ""


def ventanas_en(contorno: Sequence[Pt], ventanas: Iterable[Sequence[Pt]], tol: float = 500.0) -> List[Seg]:
    """Los trozos de pared que son ventana: lo que ocupan, sobre cada lado del contorno, las líneas paralelas a él de las capas
    de ventanas."""
    segs = [s for s in arq._segments(ventanas) if math.dist(*s) >= 300.0]
    out = []
    for a, b in zip(contorno, list(contorno[1:]) + [contorno[0]]):
        L = math.dist(a, b)
        if L < 300.0:
            continue
        u, tramos = ((b[0] - a[0]) / L, (b[1] - a[1]) / L), []
        for p, q in segs:
            sp, sq = ((x[0] - a[0]) * u[0] + (x[1] - a[1]) * u[1] for x in (p, q))
            dp, dq = (abs((x[1] - a[1]) * u[0] - (x[0] - a[0]) * u[1]) for x in (p, q))
            if max(dp, dq) <= tol and abs(dp - dq) < 0.1 * math.dist(p, q):
                lo, hi = max(min(sp, sq), 0.0), min(max(sp, sq), L)
                if hi - lo > 200.0:
                    tramos.append((lo, hi))
        out += [((a[0] + u[0] * lo, a[1] + u[1] * lo), (a[0] + u[0] * hi, a[1] + u[1] * hi)) for lo, hi in _union(tramos)]
    return out


def _union(tramos: Sequence[Tuple[float, float]]) -> List[Tuple[float, float]]:
    """Los tramos, juntos los que se pisan."""
    out: List[Tuple[float, float]] = []
    for lo, hi in sorted(tramos):
        if out and lo <= out[-1][1] + 1.0:
            out[-1] = (out[-1][0], max(hi, out[-1][1]))
        else:
            out.append((lo, hi))
    return out


# ------------------------------------------------------------------ vigas y cerchas
@dataclass
class Viga:
    """Una viga o cercha vista en planta: su eje y su ancho. El canto no está en la planta."""
    a: Pt
    b: Pt
    ancho: float

    @property
    def largo(self) -> float:
        return math.dist(self.a, self.b)


def vigas(polylines: Iterable[Sequence[Pt]]) -> List[Viga]:
    """Las franjas entre dos líneas paralelas enfrentadas. Cada línea se empareja con la más cercana."""
    segs = arq._merge_collinear([s for s in arq._segments(polylines)])
    segs = sorted((s for s in segs if math.dist(*s) >= VIGA_LARGO), key=lambda s: -math.dist(*s))
    pares = []
    for i, (a, b) in enumerate(segs):
        L = math.dist(a, b)
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        for j in range(i + 1, len(segs)):
            sc, sd = ((x[0] - a[0]) * u[0] + (x[1] - a[1]) * u[1] for x in segs[j])
            dc, dd = ((x[1] - a[1]) * u[0] - (x[0] - a[0]) * u[1] for x in segs[j])
            if abs(dc - dd) > 10.0 or not VIGA_ANCHO[0] <= abs(dc) <= VIGA_ANCHO[1]:
                continue
            lo, hi = max(0.0, min(sc, sd)), min(L, max(sc, sd))
            if hi - lo >= max(VIGA_LARGO, 0.6 * abs(sd - sc)):
                pares.append((abs(dc), i, j, lo, hi, dc / 2, a, u))
    usado, out = set(), []
    for w, i, j, lo, hi, d, a, u in sorted(pares, key=lambda t: (t[0], -(t[4] - t[3]))):
        if i in usado or j in usado:
            continue
        usado |= {i, j}
        out.append(Viga((a[0] + u[0] * lo - u[1] * d, a[1] + u[1] * lo + u[0] * d),
                        (a[0] + u[0] * hi - u[1] * d, a[1] + u[1] * hi + u[0] * d), w))
    return out


# ------------------------------------------------------------------ contorno para trazar
def alisa(poly: Sequence[Pt], salto: float = 700.0) -> List[Pt]:
    """Contorno sin los quiebros de menos de ``salto`` mm entre dos trozos de la misma pared, llevada a la línea que más
    entra en el local: por ahí pasa el conducto recto sin chocar. Es solo para trazar; el área es la del contorno entero."""
    p = arq._simplify(limpia(poly, 1500.0), 60.0)
    while len(p) > 4:
        q = _sin_un_salto(p, salto)
        if q is None:
            break
        p = arq._simplify(limpia(q, 1500.0), 60.0)
    return p


def _sin_un_salto(p: List[Pt], salto: float) -> Optional[List[Pt]]:
    """El contorno con el quiebro más corto alisado, o None si no queda ninguno."""
    n, area = len(p), arq.polygon_area(p)
    for i in sorted(range(n), key=lambda i: math.dist(p[i], p[(i + 1) % n])):
        a, b, c, d = p[i - 1], p[i], p[(i + 1) % n], p[(i + 2) % n]
        if math.dist(b, c) > salto:
            return None
        L, M = math.dist(a, b), math.dist(c, d)
        if L < 1.0 or M < 1.0:
            continue
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        if ((d[0] - c[0]) * u[0] + (d[1] - c[1]) * u[1]) / M < 0.99:
            continue                                  # no sigue en la misma dirección: es un rincón
        s = u[0] * (c[1] - a[1]) - u[1] * (c[0] - a[0])      # > 0: el trozo siguiente entra más en el local
        x, y = (a, p[i - 2]) if s > 0 else (d, p[(i + 3) % n])       # el extremo que se mueve, por la pared que lo toca
        W = math.dist(x, y)
        v = ((y[0] - x[0]) / W, (y[1] - x[1]) / W) if W > 1.0 else (0.0, 0.0)
        sen = u[0] * v[1] - u[1] * v[0]
        if abs(sen) < 0.3:
            continue
        q = [z for z in p if z not in (b, c)]
        q[q.index(x)] = (x[0] + v[0] * abs(s) / sen, x[1] + v[1] * abs(s) / sen)
        if 0 < arq.polygon_area(q) and abs(arq.polygon_area(q) - area) < 0.1 * area:
            return q
    return None
