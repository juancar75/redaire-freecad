# SPDX-License-Identifier: GPL-3.0-or-later
"""Plano de juntas del suelo radiante (propuesta), fundas de los tubos que las cruzan y banda perimetral. Sin FreeCAD ni Qt.

Quién manda en cada cosa:

* **UNE-EN 1264-4**: las juntas las decide quien proyecta el edificio y no cruzan un circuito; solo las pasan los tubos de conexión, con una funda
  aislante flexible de unos 0,3 m. La banda va en todas las paredes.
* **Criterio del fabricante** (Uponor): junta en los huecos de paso y donde la losa pase de 40 m² o de 8 m de lado; conviene no pasar de 2:1.

Por eso todo lo que sale de aquí es una PROPUESTA que tiene que aprobar la dirección de obra. Medidas en mm.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

from . import suelo_trazado as tz

Pt = Tuple[float, float]
DEFAULTS = {"area_max_m2": 40.0, "lado_max": 8000.0, "proporcion": 2.0, "funda": 300.0, "junta_cruces": 350.0, "hueco_muro": 450.0}
PUERTA, TAMANO = "Hueco de paso", "Tamaño de la losa"
CRITERIO = "UNE-EN 1264-4 y criterio de Uponor: en los huecos de paso y en losas de más de 40 m² o de 8 m de lado"


@dataclass
class Junta:
    """Una junta de movimiento, de ``a`` a ``b`` en planta. ``salas``: identificadores de las que separa."""
    a: Pt
    b: Pt
    motivo: str
    salas: List[str] = field(default_factory=list)

    @property
    def largo(self) -> float:
        """Longitud (mm)."""
        return math.dist(self.a, self.b)


def _lado_de(contorno, p: Pt):
    """(distancia, a, dirección, largo) del lado del contorno más cercano a ``p``."""
    out = []
    for a, b in tz._lados(contorno):
        L = math.dist(a, b)
        if L > 1:
            out.append((tz._dist_seg(p, a, b), a, ((b[0] - a[0]) / L, (b[1] - a[1]) / L), L))
    return min(out, key=lambda x: x[0])


def de_puerta(centro: Pt, ancho: float, contorno, salas: Sequence[str]) -> Junta:
    """Junta a lo ancho de un hueco, paralela a su pared."""
    u = _lado_de(contorno, centro)[2]
    return Junta(*((centro[0] + s * u[0] * ancho / 2, centro[1] + s * u[1] * ancho / 2) for s in (-1, 1)), PUERTA, list(salas))


def banda(contorno: Sequence[Pt], huecos: Sequence[Junta] = ()) -> List[Tuple[Pt, Pt]]:
    """Trozos de pared con banda perimetral: el contorno menos los huecos que ya llevan su junta."""
    cortes = {}
    for j in huecos:
        c = ((j.a[0] + j.b[0]) / 2, (j.a[1] + j.b[1]) / 2)
        d, a, u, L = _lado_de(contorno, c)
        if d <= DEFAULTS["hueco_muro"]:
            x = (c[0] - a[0]) * u[0] + (c[1] - a[1]) * u[1]
            cortes.setdefault(a, []).append((max(0.0, x - j.largo / 2), min(L, x + j.largo / 2)))
    out = []
    for a, b in tz._lados(contorno):
        L, t = math.dist(a, b), 0.0
        if L < 1:
            continue
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        for c0, c1 in sorted(cortes.get(a, [])) + [(L, L)]:
            if c0 - t > 1:
                out.append(((a[0] + u[0] * t, a[1] + u[1] * t), (a[0] + u[0] * c0, a[1] + u[1] * c0)))
            t = max(t, c1)
    return out


# ------------------------------------------------------------------ losas grandes
def _recorte(poly, eje: int, v: float, menor: bool):
    """Parte del polígono a un lado de la recta ``eje`` = ``v``."""
    s, out = (1 if menor else -1), []
    for a, b in tz._lados(poly):
        da, db = s * (v - a[eje]), s * (v - b[eje])
        if da >= 0:
            out.append(a)
        if da * db < 0:
            t = da / (da - db)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def _caja(poly):
    return min(p[0] for p in poly), min(p[1] for p in poly), max(p[0] for p in poly), max(p[1] for p in poly)


def _grande(poly) -> bool:
    x0, y0, x1, y1 = _caja(poly)
    return tz.area(poly) / 1e6 > DEFAULTS["area_max_m2"] or max(x1 - x0, y1 - y0) > DEFAULTS["lado_max"]


def _losas(poly) -> int:
    """En cuántas losas hay que partirlo, como mínimo."""
    x0, y0, x1, y1 = _caja(poly)
    return max(1, math.ceil(tz.area(poly) / 1e6 / DEFAULTS["area_max_m2"] - 1e-6)) if tz.area(poly) / 1e6 > DEFAULTS["area_max_m2"] else max(
        1, math.ceil((x1 - x0) / DEFAULTS["lado_max"] - 1e-6)) * max(1, math.ceil((y1 - y0) / DEFAULTS["lado_max"] - 1e-6))


def _tramos(poly, eje: int, v: float) -> List[Tuple[Pt, Pt]]:
    """Lo que la recta ``eje`` = ``v`` corta dentro del polígono."""
    cs = sorted(a[1 - eje] + (v - a[eje]) / (b[eje] - a[eje]) * (b[1 - eje] - a[1 - eje]) for a, b in tz._lados(poly) if (a[eje] - v) * (b[eje] - v) < 0)
    return [((v, p), (v, q)) if eje == 0 else ((p, v), (q, v)) for p, q in zip(cs[::2], cs[1::2])]


def _divide(poly, espirales, tubos, vetos, vueltas: int = 4):
    """(segmentos, ¿queda alguna losa grande?) para partir ``poly`` sin cruzar una espiral. Ejes de la sala."""
    if not _grande(poly):
        return [], False
    if not vueltas:
        return [], True
    c, mejor = _caja(poly), None

    def cruza(ls, v, eje):
        return sum((a[eje] - v) * (b[eje] - v) < 0 for pl in ls for a, b in zip(pl, pl[1:]))

    def cerca(v, eje):
        """¿Alguna espiral cruza la junta o corre a menos de 40 mm de ella?"""
        return any(min(a[eje], b[eje]) < v + 40 and max(a[eje], b[eje]) > v - 40 for pl in espirales for a, b in zip(pl, pl[1:]))
    for eje in (0, 1):
        lo, hi = c[eje], c[eje + 2]
        for i in range(1, int((hi - lo - 600) // 25)):
            v = lo + 300 + 25 * i
            segs = _tramos(poly, eje, v)
            if not segs or cerca(v, eje) or any(a < v < b for a, b in (sorted((p[eje], q[eje])) for p, q in vetos)):
                continue
            pega = sum(abs(a[eje] - v) < 70 and abs(b[eje] - v) < 70 and math.dist(a, b) > 100 for pl in tubos for a, b in zip(pl, pl[1:]))
            if pega:                                     # un tubo corriendo a lo largo de la junta
                continue
            partes = [_recorte(poly, eje, v, m) for m in (True, False)]
            nota = (sum(_losas(q) for q in partes), cruza(tubos, v, eje), sum(math.dist(*s) for s in segs) / 1000 + abs(2 * v - lo - hi) / (hi - lo))
            if mejor is None or nota < mejor[0]:
                mejor = (nota, segs, partes)
    if mejor is None:
        return [], True
    out, falta = list(mejor[1]), False
    for q in mejor[2]:
        s, f = _divide(q, espirales, tubos, vetos, vueltas - 1)
        out, falta = out + s, falta or f
    return out, falta


def por_tamano(contorno, espirales=(), tubos=(), vetos=()) -> Tuple[List[Tuple[Pt, Pt]], bool]:
    """Juntas para que ninguna losa pase de 40 m² ni de 8 m, entre circuitos y con los menos tubos cruzados. ``vetos``: segmentos (colector, puertas) que
    no se cortan. Devuelve también si queda alguna losa grande."""
    a, b = max(tz._lados(contorno), key=lambda s: math.dist(*s))
    L = math.dist(a, b)
    c, s = (b[0] - a[0]) / L, (b[1] - a[1]) / L

    def gira(pl, s_=-s):
        return [tz._gira(p[:2], c, s_) for p in pl]
    segs, falta = _divide(gira(contorno), [gira(e) for e in espirales], [gira(t) for t in tubos], [gira(v) for v in vetos])
    return [tuple(gira(x, s)) for x in segs], falta


# ------------------------------------------------------------------ fundas
def cruces(tramos, lineas: Sequence[Tuple[Pt, Pt]]) -> List[float]:
    """A qué distancia del principio del tubo (mm) cruza un muro o una junta. Las dos caras de un muro y su junta cuentan como un solo cruce."""
    s, hay = 0.0, []
    for t in tramos:
        q = [t.a, t.medio, t.b] if t.radio else [t.a, t.b]
        for i, (a, b) in enumerate(zip(q, q[1:])):
            d = t.largo / (len(q) - 1)
            for c, e in lineas:
                if math.dist(a[:2], b[:2]) > 1 and tz._corta(a[:2], b[:2], c, e):
                    r, w = (b[0] - a[0], b[1] - a[1]), (e[0] - c[0], e[1] - c[1])
                    k = ((c[0] - a[0]) * w[1] - (c[1] - a[1]) * w[0]) / (r[0] * w[1] - r[1] * w[0])
                    hay.append(s + d * (i + k))
        s += t.largo
    out: List[List[float]] = []
    for x in sorted(hay):
        if out and x - out[-1][-1] <= DEFAULTS["junta_cruces"]:
            out[-1].append(x)
        else:
            out.append([x])
    return [(g[0] + g[-1]) / 2 for g in out]


# ------------------------------------------------------------------ toda la planta
def prepara(gs: Sequence[dict]) -> None:
    """Añade a los datos de cada colector (los de ``suelo_inventario.inventario``) sus ``juntas``, los ``huecos`` con junta y las ``lineas`` que obligan a
    poner funda, mirando a la vez todos los de su planta. ``puertas`` de cada uno: [{centro, ancho, salas: [id, id]}]; si no está, no se sabe dónde hay
    huecos de paso y se avisa."""
    for planta in {g["planta"] for g in gs}:
        mios = [g for g in gs if g["planta"] == planta]
        salas = {s["id"]: s for g in mios for s in g["salas"]}
        planos = [([[(t.a, t.b) for t in q] for q in x["partes"]], x["sala"]) for g in mios for x in g["circuitos"]]

        def linea(tr):
            return [tr[0][0][:2]] + [b[:2] for _, b in tr]
        tubos = [linea(p[k]) for p, _ in planos for k in (0, 3) if p[k]]
        huecos: List[Junta] = []
        for g in mios:
            g["juntas"], g["sin_partir"] = [], []
            for q in g.get("puertas") or ():
                en = [i for i in q["salas"] if i in salas]
                if len(en) == 2:
                    g["juntas"].append(de_puerta(tuple(q["centro"]), q["ancho"], salas[en[0]]["contorno"], en))
            huecos += g["juntas"]
        vetos = [(j.a, j.b) for j in huecos] + [tuple(tz.al_mundo((s * 450.0, 0.0, 0.0), g["pos"], g["sentido"])[:2] for s in (-1, 1)) for g in mios]
        for g in mios:
            for s in g["salas"]:
                esp = [linea(p[1] + p[2]) for p, sid in planos if sid == s["id"]]
                segs, falta = por_tamano(s["contorno"], esp, tubos, vetos)
                g["juntas"] += [Junta(a, b, TAMANO, [s["id"]]) for a, b in segs]
                if falta:
                    g["sin_partir"].append(s["nombre"])
        lineas = [x for s in salas.values() for x in tz._lados(s["contorno"])] + [(j.a, j.b) for g in mios for j in g["juntas"]]
        for g in mios:
            g["huecos"], g["lineas"], g["nombres"] = huecos, lineas, {i: s["nombre"] for i, s in salas.items()}


def alargadas(salas: Sequence[Tuple[str, Sequence[Pt]]]) -> List[str]:
    """Salas cuya losa es más del doble de larga que de ancha."""
    out = []
    for nombre, c in salas:
        x0, y0, x1, y1 = _caja(c)
        if max(x1 - x0, y1 - y0) > DEFAULTS["proporcion"] * min(x1 - x0, y1 - y0):
            out.append(nombre)
    return out
