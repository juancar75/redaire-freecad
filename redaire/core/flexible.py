# SPDX-License-Identifier: GPL-3.0-or-later
"""Conexión flexible (tipo Biflex) entre la red y los difusores y bocas.

Las bocas de extracción e impulsión (tipo «boca») y los difusores lineales con plenum de boca
(tipo «difusor lineal») se conectan siempre con flexible; los difusores rotacionales, cuando la red lo
pide (propiedad FlexibleDifusores).

* **RITE IT 1.3.4.2.10.3** (conexión de unidades terminales): los conductos flexibles cumplen la
  UNE-EN 13180, se instalan totalmente desplegados, con curvas de radio ≥ diámetro nominal, y cada
  conexión flexible mide como mucho **1,5 m**.
* **Pérdida de carga** (ASHRAE Duct Systems Design Guide 2019): flexible desplegado «medium rough»
  (ε = 0,003 ft, pág. 20) por el factor de corrección por compresión PDCF de la figura 2-3 (pág. 34;
  ASHRAE Fundamentals 2017, cap. 21, fig. 8, Abushakra 2004 y Culp 2011). La figura es lineal con la
  compresión y se reproduce con PDCF = 1 + 58·Rc·e^(−0,126·D), D en pulgadas y Rc en tanto por uno
  (comprobado en 4, 10 y 20 in al 30 %: 11,5; 5,9; 2,4). La guía pide no pasar del 4 % (pág. 33).
* **Curvas en el flexible**: la guía (pág. 35) da K de 0,9 a 3,3 sin tendencia; se toma 3,3 (lado seguro).
"""
import math

SRC = "ASHRAE Duct Systems Design Guide 2019"
RITE = "RITE IT 1.3.4.2.10.3"


def pdcf(d_mm: float, compression_pct: float) -> float:
    """Factor de corrección de la pérdida por fricción del flexible comprimido (1 = desplegado)."""
    rc = max(0.0, compression_pct) / 100.0
    return 1.0 + 58.0 * rc * math.exp(-0.126 * d_mm / 25.4)


def branches(net, term_at, parent_seg, oriented, node_nt, kinds=("difusor rotacional",), max_m: float = 1.5):
    """{terminal: [tramos]} en flexible de cada difusor de catálogo: desde el difusor hacia arriba por su
    ramal exclusivo (sin pasar de la te) mientras la suma no pase de ``max_m``; el tramo del difusor va
    siempre (si es más largo, el cálculo lo avisa). El resto del ramal sigue en chapa."""
    from . import terminals as tcat
    out = {}
    for t in net.terminals.values():
        cat = tcat.catalogs().get(t.model) if t.model and t.model != "manual" else None
        ctype = (cat or {}).get("type")
        tk = (t.kind or "").lower()
        is_diff = ctype in kinds or tk in kinds or ("difusor rotacional" in kinds and tk == "difusor")
        if not is_diff:
            continue
        segs, n, total = [], t.node, 0.0
        while parent_seg.get(n):
            sid = parent_seg[n]
            if node_nt.get(oriented[sid][1], 0) != 1:
                break
            L = net.length_m(net.segments[sid])
            if segs and total + L > max_m + 1e-6:
                break
            total += L
            segs.append(sid)
            n = oriented[sid][0]
            if node_nt.get(n, 0) != 1:          # el nudo de arriba ya reparte: ahí está la te
                break
        if segs:
            out[t.id] = list(reversed(segs))
    return out
