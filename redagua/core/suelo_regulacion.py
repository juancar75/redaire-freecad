# SPDX-License-Identifier: GPL-3.0-or-later
"""Regulación del suelo radiante: dónde va el termostato de cada sala y por dónde va su cable a la caja de conexiones del colector.
Sin FreeCAD ni Qt.

Son propuestas de partida, que el técnico mueve: el termostato, junto a la puerta y lejos de ventanas y muebles; el cable, por el techo a lo
largo de la pared del colector y luego recto hasta la sala. Alturas y distancias en ``DEFAULTS`` (HIPÓTESIS, no exigencia de norma).
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

from . import suelo_trazado as tz

Pt = Tuple[float, float]
#: mm. HIPÓTESIS editables
DEFAULTS = {"altura_termostato": 1500.0, "altura_cable": 2400.0, "altura_caja": 950.0, "junto_puerta": 200.0, "junto_ventana": 200.0,
            "junto_mueble": 100.0, "entre_cables": 25.0}
CABLE, RADIO = "Cable", "Radio"
CONEXIONES = (CABLE, RADIO)


def sitio_termostato(contorno: Sequence[Pt], entrada: Pt, puertas: Sequence[Tuple[Pt, float]] = (), ventanas: Sequence[Tuple[Pt, Pt]] = (),
                     muebles: Sequence[Sequence[Pt]] = (), ajustes=None) -> Optional[Tuple[Pt, Pt]]:
    """(punto de la pared, sentido hacia dentro) para el termostato: lo más cerca de la entrada que se pueda sin pisar puertas (centro y ancho),
    ventanas ni muebles, y mejor en una pared sin ventanas. ``None`` si no hay sitio."""
    a, mejor = {**DEFAULTS, **(ajustes or {})}, None
    puertas = list(puertas) or [(entrada, 800.0)]
    for p, q in tz._lados(contorno):
        L = math.dist(p, q)
        if L < 400:
            continue
        u = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
        con_ventana = any(tz._dist_seg(((v[0] + w[0]) / 2, (v[1] + w[1]) / 2), p, q) < 450 for v, w in ventanas)
        for i in range(int((L - 300) // 50) + 1):
            x = (p[0] + u[0] * (150 + 50 * i), p[1] + u[1] * (150 + 50 * i))
            if any(math.dist(x, c) < ancho / 2 + a["junto_puerta"] for c, ancho in puertas) or \
                    any(tz._dist_seg(x, v, w) < 450 and abs((x[0] - v[0]) * u[0] + (x[1] - v[1]) * u[1]) >= 0 and
                        _en_hueco(x, v, w, u, a["junto_ventana"]) for v, w in ventanas) or \
                    any(tz.dentro(x, m) or min(tz._dist_seg(x, *s) for s in tz._lados(m)) < a["junto_mueble"] for m in muebles):
                continue
            nota = math.dist(x, entrada) + (3000.0 if con_ventana else 0.0)
            if mejor is None or nota < mejor[0] - 1e-6:
                mejor = (nota, x, p, q)
    if mejor is None:
        return None
    return mejor[1], tz.pared_de(contorno, mejor[1])[1]


def _en_hueco(x: Pt, v: Pt, w: Pt, u: Pt, margen: float) -> bool:
    """¿Está ``x`` delante de la ventana v-w (con margen), medido a lo largo de la pared de dirección ``u``?"""
    t = sorted(((q[0] - x[0]) * u[0] + (q[1] - x[1]) * u[1]) for q in (v, w))
    return t[0] - margen < 0 < t[1] + margen


def ruta_cable(caja: Sequence[float], sentido: Pt, termostato: Sequence[float], altura: float, k: int = 0, ajustes=None) -> List[tuple]:
    """Eje 3D del cable de la caja (x, y, z) al termostato: sube a ``altura``, sigue la pared del colector (la ``k``-ésima línea, para que no
    vayan una encima de otra), va recto hasta la vertical del termostato y baja."""
    a = {**DEFAULTS, **(ajustes or {})}
    der, d = (sentido[1], -sentido[0]), 60.0 + a["entre_cables"] * k
    r = (termostato[0] - caja[0], termostato[1] - caja[1])
    x = r[0] * der[0] + r[1] * der[1]
    m = (caja[0] + sentido[0] * d, caja[1] + sentido[1] * d)
    e = (m[0] + der[0] * x, m[1] + der[1] * x)
    return tz.limpia([tuple(caja), (caja[0], caja[1], altura), (*m, altura), (*e, altura), (termostato[0], termostato[1], altura),
                      tuple(termostato)])


def reparte_bornes(zonas: Sequence[Tuple[int, int]], bornes: Sequence[Sequence[str]]) -> Optional[Dict[int, List[str]]]:
    """Bornes de los cabezales de cada sala. ``zonas``: (número, cabezales); ``bornes``: los de cada canal de la caja. Un canal es de una sola
    sala, y una sala puede ocupar varios. ``None`` si no caben. Los canales dobles son para las salas con más cabezales."""
    out: Dict[int, List[str]] = {z: [] for z, _ in zonas}
    falta = dict(zonas)
    dobles, simples = [list(c) for c in bornes if len(c) > 1], [list(c) for c in bornes if len(c) == 1]
    for z, _ in sorted(zonas, key=lambda x: -x[1]):
        while dobles and falta[z] >= len(dobles[0]):
            falta[z] -= len(dobles[0])
            out[z] += dobles.pop(0)
    simples = sorted(simples + dobles, key=len)          # lo que quede de los dobles, a medias y al final
    for z, _ in zonas:
        while falta[z]:
            if not simples:
                return None
            c = simples.pop(0)
            out[z] += c[:falta[z]]
            falta[z] -= min(falta[z], len(c))
    return out


def _cabe(zonas: Sequence[Tuple[int, int]], cajas: Sequence[dict]) -> bool:
    """¿Caben todos los termostatos y cabezales en la caja (con su módulo, si va en la lista)? Lo que el catálogo no dice no cuenta."""
    canales, total = (sum(c.get(k) or 0 for c in cajas) for k in ("canales", "cabezales"))
    if (canales and len(zonas) > canales) or (total and sum(n for _, n in zonas) > total):
        return False
    return not all(c.get("bornes") for c in cajas) or reparte_bornes(zonas, [b for c in cajas for b in c["bornes"]]) is not None


def con_modulo(zonas: Sequence[Tuple[int, int]], caja: Optional[dict], modulo: Optional[dict]) -> bool:
    """¿Hay que poner el módulo que amplía la caja? ``zonas``: (número, cabezales)."""
    return bool(caja and modulo and zonas) and not _cabe(zonas, [caja])


def avisos(zonas: Sequence[Tuple[str, str, int]], cat: Optional[dict], modulo: Optional[dict] = None) -> List[str]:
    """Lo que no cabe en la caja de conexiones o no se sabe. ``zonas``: (código, sala, cabezales) de cada canal; ``cat``: la caja del catálogo;
    ``modulo``: el que la amplía, si se ha puesto."""
    c, out = cat or {}, []
    if not zonas:
        return out
    cajas = [c] + ([modulo] if modulo else [])
    que = "la caja con su módulo" if modulo else "la caja"
    por_canal = c.get("cabezales_canal")
    canales, total = (sum(x.get(k) or 0 for x in cajas) for k in ("canales", "cabezales"))
    if canales and len(zonas) > canales:
        out.append(f"Hacen falta {len(zonas)} canales y {que} tiene {canales}: hace falta otra caja.")
    if por_canal:
        out += [f"{z} ({s}) mueve {n} cabezales y la caja admite {por_canal} por canal." for z, s, n in zonas if n > por_canal]
    n = sum(x[2] for x in zonas)
    if total and n > total:
        out.append(f"Son {n} cabezales y {que} admite {total} en total: hace falta otra caja.")
    if not out and not _cabe([(i, x[2]) for i, x in enumerate(zonas)], cajas):
        out.append(f"Los {n} cabezales no se pueden repartir en los bornes de {que} sin juntar dos salas en un canal: hace falta otra caja.")
    if not canales or not (por_canal or total):
        out.append("El catálogo no dice " + " ni ".join(([] if canales else ["cuántos canales tiene la caja"]) + (
            [] if por_canal or total else ["cuántos cabezales admite"])) + ": compruébalo con el fabricante (" + f"hacen falta {len(zonas)} canales y "
            f"hasta {max(x[2] for x in zonas)} cabezales en uno).")
    return out
