# SPDX-License-Identifier: GPL-3.0-or-later
"""Planos del suelo radiante: láminas con cajetín (PDF y DXF) y DXF sobre el plano de arquitectura. Sin FreeCAD ni Qt.

En la planta, solo códigos cortos (C1.03, T1.02); los datos van en las tablas. Láminas: circuitos y regulación, panel aislante y, por colector,
su esquema de conexiones con todos los puertos. Todo sale del inventario (``suelo_inventario``).

El DXF que va sobre el plano de arquitectura es R12 (lo abren AutoCAD y GstarCAD): un bloque por circuito, termostato, cable, caja, colector,
zona y panel, con sus datos en atributos (se extraen con EXTRACDAT o _DATAEXTRACTION), y las capas separadas por colector.
"""
from __future__ import annotations

import math
import textwrap
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from redaire.core import dxf_out, pdf_out, sheet

from . import suelo_calculo as calc
from . import suelo_codigo as cod
from . import suelo_inventario as iv
from . import suelo_medicion as med
from . import suelo_trazado as tz

Pt = Tuple[float, float]
#: capas de las láminas y su color
CAPAS = {"RG_IDA": 1, "RG_RETORNO": 5, "RG_COLECTOR": 6, "RG_MUEBLES": 9, "RG_FONDO": 9, "RG_ROTULOS": 7, "RG_TERMOSTATO": 3, "RG_CABLE": 3,
         "RG_CAJA": 3, "RG_PANEL": 40, "RG_PANEL_FONDO": 9, "RG_BANDA": 30, "RG_LIBRE": 8}
#: capas por colector del DXF sobre el plano: nombre y color
POR_COLECTOR = {"IDA": 1, "RETORNO": 5, "COLECTOR": 6, "PUERTOS": 6, "ROTULOS": 7, "TERMOSTATOS": 3, "CABLES": 3, "CAJA": 3}
P = sheet.Prim


# ------------------------------------------------------------------ geometría
def _partido(tr, paso_grados: float = 15.0) -> List[Pt]:
    """Puntos en planta de un tramo: los arcos, en trozos."""
    if not tr.radio:
        return [tr.a[:2], tr.b[:2]]
    n = max(2, math.ceil(tr.angulo / paso_grados))
    cx, cy = tr.centro[:2]
    if abs(tr.eje[2]) < 0.9:                             # curva que no está en planta (bajante del colector)
        return [tr.a[:2], tr.medio[:2], tr.b[:2]]
    a0, s = math.atan2(tr.a[1] - cy, tr.a[0] - cx), math.copysign(1, tr.eje[2])
    return [(cx + tr.radio * math.cos(a0 + s * math.radians(tr.angulo) * i / n),
             cy + tr.radio * math.sin(a0 + s * math.radians(tr.angulo) * i / n)) for i in range(n + 1)]


def _polilinea(tramos) -> List[Tuple[Pt, float]]:
    """Tubo en planta como vértices con su abombamiento (bulge): los arcos siguen siendo arcos."""
    out: List[Tuple[Pt, float]] = []
    for t in tramos:
        if math.dist(t.a[:2], t.b[:2]) < 0.5:            # bajantes
            continue
        b = math.copysign(math.tan(math.radians(t.angulo) / 4), t.eje[2]) if t.radio and abs(t.eje[2]) > 0.9 else 0.0
        out.append((t.a[:2], b))
        fin = t.b[:2]
    return out + [(fin, 0.0)] if out else []


def _tablas(v: iv.Inventario) -> List[tuple]:
    r = v.resultado
    total = sum(calc.caudal_l_h(r, c) for c in r.circuitos)
    n = len(iv.CAB_CIRCUITOS)
    ve = [i for i in range(n) if iv.CAB_CIRCUITOS[i] not in ("Colector", "Zona", "Impulsión", "Retorno")]
    out = [(f"{v.codigo}: {r.impulsion:.1f} °C, {total:.0f} l/h, {r.dp_mbar:.0f} mbar", tuple(iv.CAB_CIRCUITOS[i] for i in ve),
            [tuple(f[i] for i in ve) for f in iv.filas_circuitos(v)])]
    if any(z.termostato for z in v.zonas):
        out.append((f"Termostatos y caja {cod.caja(v.codigo)}", iv.CAB_CONEXIONES, iv.filas_conexiones(v)))
    return out


# ------------------------------------------------------------------ láminas
def _monta(planta: str, pts, tablas, dibuja, info, th=2.5, preferida=50) -> sheet.Sheet:
    """Lámina a la escala y el formato en que quepan ``pts`` (mm de modelo) y las tablas. ``dibuja(T, escala)`` da lo que va dentro."""
    lwh = sheet.legend_size(tablas, th)
    gb = (min(p[0] for p in pts) - 300, min(p[1] for p in pts) - 300, max(p[0] for p in pts) + 300, max(p[1] for p in pts) + 300)
    papel, esc = sheet.choose(gb, lwh, c={**sheet.DEFAULT, "escala_max_preferida": preferida})
    W, H = sheet.PAPERS[papel]
    x0, y0, vw, vh = sheet.viewport(papel, lwh)
    ox, oy = x0 + (vw - (gb[2] - gb[0]) / esc) / 2, y0 + (vh - (gb[3] - gb[1]) / esc) / 2

    def T(p):
        return (ox + (p[0] - gb[0]) / esc, oy + (p[1] - gb[1]) / esc)
    out = list(sheet.frame_prims(W, H)) + dibuja(T, esc)
    out += sheet.legend_prims(W - sheet.MARGIN - sheet.GAP - max(sheet.TITLE_W, lwh[0]), H - sheet.MARGIN - sheet.GAP, th, tablas)
    datos = {"programa": "RedAgua (RedIFC)", "escala": f"1:{esc}" if preferida else "Sin escala", **(info or {}), "plano": planta}
    return sheet.Sheet(papel, W, H, esc, out + sheet.title_prims(W, datos), datos)


def _placa(p: Pt, txt: str, h: float = 3.0, capa: str = "RG_ROTULOS") -> List[P]:
    """Código sobre fondo blanco, en mm de papel."""
    w = 0.32 * h * len(txt) + 0.9
    r = [(p[0] - w, p[1] - 0.8 * h), (p[0] + w, p[1] - 0.8 * h), (p[0] + w, p[1] + 0.8 * h), (p[0] - w, p[1] + 0.8 * h)]
    return [P("poly", "RG_FONDO", r, fill=True), P("poly", capa, r), P("text", capa, [p], txt, h)]


def _trazos(q: Sequence[Pt], capa: str, raya=1.8, hueco=0.9) -> List[P]:
    """Línea a trazos en mm de papel."""
    out, lleva = [], 0.0
    for a, b in zip(q, q[1:]):
        L, t = math.dist(a, b), 0.0
        while t < L - 1e-6:
            fase = lleva % (raya + hueco)
            d = min(L - t, (raya if fase < raya else raya + hueco) - fase + 1e-9)
            if fase < raya:
                out.append(P("line", capa, [(a[0] + (b[0] - a[0]) * x / L, a[1] + (b[1] - a[1]) * x / L) for x in (t, t + d)]))
            t, lleva = t + d, lleva + d
    return out


def _choca(a: Sequence[P], b: Sequence[P]) -> bool:
    """¿Se pisan las cajas de dos dibujos?"""
    def caja(ps):
        q = [x for p in ps if p.kind == "poly" for x in p.pts]
        return min(x[0] for x in q), min(x[1] for x in q), max(x[0] for x in q), max(x[1] for x in q)
    (a0, b0, a1, b1), (c0, d0, c1, d1) = caja(a), caja(b)
    return a0 < c1 and c0 < a1 and b0 < d1 and d0 < b1


def _donde_quepa(opciones, puestos) -> List[P]:
    """El primero de varios dibujos que no pisa a los ``puestos``; si todos pisan, el primero."""
    return next((o for o in opciones if not any(_choca(o, x) for x in puestos)), opciones[0])


def _termostato(p: Pt, sentido: Pt, txt: str, lado: int = 1) -> List[P]:
    """Símbolo del termostato junto a su pared y su código (a un lado o al otro), en mm de papel."""
    c, r = (p[0] + sentido[0] * 2.0, p[1] + sentido[1] * 2.0), 1.7
    circ = [(c[0] + r * math.cos(i * math.pi / 8), c[1] + r * math.sin(i * math.pi / 8)) for i in range(16)]
    w = 0.32 * 2.5 * len(txt) + 0.9
    q = (c[0] + sentido[0] * (r + w + 0.4) if abs(sentido[0]) > 0.7 else c[0] + lado * (r + w + 0.4), c[1] + (0 if abs(sentido[0]) > 0.7 else sentido[1] * 1.0))
    return [P("poly", "RG_FONDO", circ, fill=True), P("poly", "RG_TERMOSTATO", circ), P("text", "RG_TERMOSTATO", [c], "T", 2.2)] + \
        _placa(q, txt, 2.5, "RG_TERMOSTATO")


def _arquitectura(arq_, T, vs) -> List[P]:
    out = [P("poly", "RG_MUEBLES", [T(p) for p in m], fill=True) for v in vs for z in v.zonas for m in z.muebles]
    return out + [P("line", "RA_ARQ", [T(a), T(b)]) for pl in arq_ for a, b in zip(pl, pl[1:])]


def _puntos(arq_, vs):
    return [p for pl in arq_ for p in pl] or [q for v in vs for z in v.zonas for q in z.contorno] + [q for v in vs for q in v.planta_colector]


def lamina(vs: Sequence[iv.Inventario], arquitectura: Sequence[Sequence[Pt]], info: Optional[Dict[str, str]] = None,
           notas: Sequence[str] = ()) -> sheet.Sheet:
    """Circuitos, colectores, termostatos y cables de una planta. ``arquitectura``: polilíneas ya en mm de modelo."""
    tablas = [t for v in vs for t in _tablas(v)]
    tablas += [(f"Rollos de {v.codigo}", ("Rollo", "Circuitos", "Sobra m"), [(f"{i}: {r.largo_m:.0f} m", ", ".join(n.split(" ")[0] for n, _ in r.cortes),
                f"{r.sobrante_m:.0f}") for i, r in enumerate(v.rollos, 1)]) for v in vs if v.rollos]
    if notas:
        tablas.append(("Notas", ("Nº", "Nota"), [(str(i), n) for i, n in enumerate(notas, 1)]))

    def dibuja(T, esc):
        out, encima = _arquitectura(arquitectura, T, vs), []
        for v in vs:
            for c in v.de(iv.TUBO):
                for i, tramos in enumerate(c.geo["partes"]):
                    for tr in tramos:
                        q = [T(p) for p in _partido(tr)]
                        out += [P("line", "RG_IDA" if i < 2 else "RG_RETORNO", [a, b]) for a, b in zip(q, q[1:])]
                encima.append(_placa(T(c.geo["centro"]), c.codigo))
            for w in v.de(iv.CABLE):
                out += _trazos([T(p[:2]) for p in w.geo["ruta"]], "RG_CABLE")
        for v in vs:
            col = [T(p) for p in v.planta_colector]
            encima.append([P("poly", "RG_COLECTOR", col, fill=True)])
        for v in vs:                                     # los rótulos se apartan unos de otros
            for t in v.de(iv.TERMOSTATO):
                encima.append(_donde_quepa([_termostato(T(t.geo["pos"][:2]), t.geo["sentido"], t.codigo, k) for k in (1, -1)], encima))
        for v in vs:
            col, cxs = [T(p) for p in v.planta_colector], v.de(iv.CAJA)
            m, s = ((col[0][0] + col[1][0]) / 2, (col[0][1] + col[1][1]) / 2), _unidad(col[2], col[1])      # s: hacia la pared
            txt = " + ".join([v.codigo] + [x.codigo for x in cxs + v.de(iv.MODULO)])
            u, w = (-s[1], s[0]), 0.32 * 3.0 * len(txt) + 1.5
            ancho = math.dist(col[0], col[1]) / 2 + w
            base = w if abs(s[0]) > 0.7 else 3.2
            encima.append(_donde_quepa([_placa((m[0] + s[0] * a + u[0] * b, m[1] + s[1] * a + u[1] * b), txt) for a in (base, base + 3, base + 6, base + 9)
                                        for b in (0, ancho * 0.6, -ancho * 0.6)], encima))
        return out + [p for g in encima for p in g]
    return _monta((info or {}).get("plano", "Suelo radiante"), _puntos(arquitectura, vs), tablas, dibuja, info)


def _unidad(a: Pt, b: Pt) -> Pt:
    d = math.dist(a, b) or 1.0
    return ((b[0] - a[0]) / d, (b[1] - a[1]) / d)


def lamina_panel(vs: Sequence[iv.Inventario], arquitectura, info=None) -> sheet.Sheet:
    """Panel aislante y banda perimetral de cada sala, con las juntas de las placas si se saben sus medidas."""
    filas = []
    for v in vs:
        for z in v.zonas:
            pa, bp, mo = (v.pieza(cod.de(k, v.codigo, z.n)) for k in ("PA", "BP", "MO"))
            filas.append((pa.codigo, z.sala, iv.fijo(pa.medicion, 2), iv.fijo(bp.medicion, 2), iv.fijo(mo.medicion, 3)))
    tablas = [("Panel, banda y mortero por sala", ("Código", "Sala", "Panel m²", "Banda m", "Mortero m³"), filas)]
    compra = [(v.codigo, m.concepto, iv.fijo(m.medicion, 2), m.compra) for v in vs for m in v.materiales if m.tipo in (iv.PANEL, iv.BANDA, iv.MORTERO)]
    tablas.append(("Colocado y comprado", ("Colector", "Material", "Colocado", "Se compra"), compra))

    criterios = [(n if i == 0 else "", x) for n, t in (("Panel", iv.PANEL), ("Banda", iv.BANDA), ("Mortero", iv.MORTERO))
                 for i, x in enumerate(textwrap.wrap(med.CRITERIOS[t][0].upper() + med.CRITERIOS[t][1:] + ".", 70))]
    tablas.append(("Cómo se ha medido. " + med.CRITERIO_PROPIO, ("Material", "Criterio"), criterios))

    def dibuja(T, esc):
        out, encima = [], []
        for v in vs:
            for pa in v.de(iv.PANEL):
                out.append(P("poly", "RG_PANEL_FONDO", [T(p) for p in pa.geo["contorno"]], fill=True))
                out += [P("line", "RG_PANEL", [T(a), T(b)]) for a, b in iv.placas(pa.geo["contorno"], pa.geo["placa"])]
                out.append(P("poly", "RG_BANDA", [T(p) for p in pa.geo["contorno"]]))
                c = T(centro(pa.geo["contorno"]))
                encima += _placa(c, f"{pa.codigo}  {iv.fijo(pa.medicion, 1)} m²", 2.5)
        return out + _arquitectura(arquitectura, T, []) + encima
    return _monta("Panel aislante y banda perimetral", _puntos(arquitectura, vs), tablas, dibuja, info)


def centro(c: Sequence[Pt]) -> Pt:
    """Un punto de dentro de la sala: el centro de su caja o, si cae fuera, el del primer trozo que esté dentro."""
    x0, x1, y0, y1 = min(p[0] for p in c), max(p[0] for p in c), min(p[1] for p in c), max(p[1] for p in c)
    m = ((x0 + x1) / 2, (y0 + y1) / 2)
    if tz.dentro(m, c):
        return m
    q = [(x0 + (x1 - x0) * i / 8, y0 + (y1 - y0) * j / 8) for i in range(1, 8) for j in range(1, 8)]
    return min((p for p in q if tz.dentro(p, c)), key=lambda p: math.dist(p, m), default=m)


def esquema(v: iv.Inventario, info=None) -> sheet.Sheet:
    """Esquema (sin escala) del colector y su caja, tan grande como quepa junto a sus tablas."""
    return min(((h.scale / t, -t, h) for t in (1.6, 1.4, 1.2, 1.0) for h in [_esquema(v, info, t)]), key=lambda x: x[:2])[2]


def _esquema(v: iv.Inventario, info, tam: float) -> sheet.Sheet:
    """Esquema (sin escala) del colector y su caja, ampliado ``tam`` veces: cada puerto con su código, y qué termostato manda en qué cabezales."""
    n = int(v.pieza(v.codigo).datos["Salidas"])
    por_salida = {c.rel["salida"]: c for c in v.de(iv.TUBO)}
    zona_de = {c: z for z in v.zonas for c in z.circuitos}
    ds = 200.0                                           # separación en el esquema: en papel, mm × 10
    ancho = n * ds
    pts = [(-420 * tam, -700 * tam), ((ancho + 420) * tam, 1000 * tam)]
    puertos = {q.codigo: q for p in v.piezas for q in p.puertos}

    def dibuja(T0, esc):
        out: List[P] = []

        def T(p):
            return T0((p[0] * tam, p[1] * tam))

        def li(capa, *q):
            q = [T(p) for p in q]
            out.extend(P("line", capa, [a, b]) for a, b in zip(q, q[1:]))

        def tx(p, s, h=2.0, capa="RG_ROTULOS", al="c", ang=0.0):
            out.append(P("text", capa, [T(p)], s, h, ang, al))

        def caja(capa, x0, y0, x1, y1, fondo="RG_FONDO"):
            q = [T(p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            out.extend([P("poly", fondo, q, fill=True), P("poly", capa, q)])

        def borne(q, x, y, capa):
            """Punto de conexión: lleno si está conectado, gris y vacío si no."""
            c, r = T((x, y)), 1.1
            circ = [(c[0] + r * math.cos(i * math.pi / 6), c[1] + r * math.sin(i * math.pi / 6)) for i in range(12)]
            out.append(P("poly", capa if q.conecta else "RG_FONDO", circ, fill=True))
            out.append(P("poly", capa if q.conecta else "RG_LIBRE", circ))
        c = v.codigo
        tx((ancho / 2, 960), f"{v.nombre if v.nombre == c else c + ' · ' + v.nombre} y caja de conexiones {' + '.join(x.codigo for x in v.de(iv.CAJA) + v.de(iv.MODULO))}", 3.5)
        for clave, y, capa, txt in (("ida", 0, "RG_IDA", "IMPULSIÓN"), ("retorno", -260, "RG_RETORNO", "RETORNO")):
            caja(capa, -60, y - 28, ancho + 60, y + 28)
            tx((ancho / 2, y), txt, 2.0, capa)
            for k, x in ((f"general-{clave}", -60), (f"llenado-{clave}", ancho + 60)):
                q = puertos[cod.puerto(c, k)]
                s = -1 if x < 0 else 1
                li(capa, (x, y), (x + 90 * s, y))
                borne(q, x + 90 * s, y, capa)
                tx((x + 110 * s, y + 22), q.codigo, 2.0, al="r" if s < 0 else "l")
                tx((x + 110 * s, y - 22), "Red general" if s < 0 else "Llenado", 1.6, al="r" if s < 0 else "l")
            q = puertos[cod.puerto(c, f"purga-{clave}")]
            li(capa, (ancho + 35, y + 28), (ancho + 35, y + 70))
            borne(q, ancho + 35, y + 70, capa)
            tx((ancho + 55, y + 78), q.codigo + " purga", 1.6, al="l")
        for i in range(1, n + 1):
            xi, xr = (i - 0.5) * ds - 45, (i - 0.5) * ds + 45
            t = por_salida.get(i)
            for x, y, k, capa in ((xi, -28, "ida", "RG_IDA"), (xr, -288, "retorno", "RG_RETORNO")):
                q = puertos[cod.puerto(c, f"C{i}-{k}")]
                col = capa if t else "RG_LIBRE"
                li(col, (x, y), (x, -400))
                borne(q, x, -400, capa)
                tx((x - 14, -420), q.codigo, 1.6, al="r", ang=90.0)
                if t:
                    li(capa, (x, -400), (x, -560))
            if t:
                z = zona_de[t.codigo]
                caja("RG_ROTULOS", xi - 48, -640, xr + 48, -560)
                tx(((xi + xr) / 2, -585), t.codigo, 2.4)
                tx(((xi + xr) / 2, -618), f"{z.codigo}" + (f" {t.datos['Parte']}" if len(z.circuitos) > 1 else ""), 1.6)
            else:
                tx(((xi + xr) / 2, -600), "LIBRE", 2.0, "RG_LIBRE")
        cxs = v.de(iv.CAJA)
        if cxs:
            caja("RG_CAJA", -60, 480, ancho + 60, 660)
            tx((-40, 640), cxs[0].codigo, 2.5, "RG_CAJA", "l")
            for q in cxs[0].puertos:
                if q.codigo.endswith((".L", ".B")):
                    x = -60
                    y = 610 if q.codigo.endswith(".L") else 530
                    li("RG_CAJA", (x, y), (x - 90, y))
                    borne(q, x - 90, y, "RG_CAJA")
                    tx((x - 110, y + 20), q.codigo, 1.8, al="r")
                    tx((x - 110, y - 20), "Alimentación" if q.codigo.endswith(".L") else "Marcha bomba", 1.6, al="r")
            for z in v.zonas:
                if not z.termostato:
                    continue
                xs = []
                for a, codigo in zip(z.cabezales, z.bornes):
                    i = int(a.rsplit(".", 1)[1])
                    x = (i - 0.5) * ds + 45
                    xs.append(x)
                    q = puertos[codigo]
                    y = 480
                    if codigo.startswith(cod.modulo(c) + "."):                 # el borne es del módulo, que cuelga de la caja
                        y = 390
                        caja("RG_CAJA", x - 85, y, x + 85, 480)
                        li("RG_CAJA", (x, 480), (x, 535))
                        tx((x - 8, 452), cod.modulo(c), 2.2, "RG_CAJA", "r")
                    li("RG_CABLE", (x, y), (x, -170))
                    borne(q, x, y, "RG_CAJA")
                    tx((x + 14, y + 32), q.codigo.split(".")[1], 1.6, "RG_CAJA", "l")
                    caja("RG_TERMOSTATO", x - 34, -232, x + 34, -170)          # cabezal
                    tx((x - 14, -110), a, 1.6, "RG_TERMOSTATO", ang=90.0, al="l")
                xm = sum(xs) / len(xs)
                li("RG_CAJA", (min(xs), 560), (max(xs), 560))                 # canal
                for x in xs:
                    li("RG_CAJA", (x, 535), (x, 560))
                li("RG_CAJA", (xm, 560), (xm, 660))
                tx((xm + 12, 600), f"Canal {z.n}", 1.8, "RG_CAJA", "l")
                b = next(p for p in puertos.values() if p.codigo.endswith(f".T{z.n:02d}"))
                li("RG_CABLE", (xm, 660), (xm, 800))
                borne(b, xm, 660, "RG_CAJA")
                tx((xm + 14, 685), b.codigo.split(".")[1], 1.6, "RG_CAJA", "l")
                if z.cable:
                    tx((xm + 12, 740), f"{z.cable} {iv.fijo(z.cable_m)} m", 1.6, "RG_CABLE", "l")
                caja("RG_TERMOSTATO", xm - 85, 800, xm + 85, 880)
                tx((xm, 855), z.termostato, 2.4, "RG_TERMOSTATO")
                tx((xm, 822), z.sala[:16], 1.6, "RG_TERMOSTATO")
        return out
    tablas = [("Qué abre cada termostato", iv.CAB_CONEXIONES, iv.filas_conexiones(v))] if cxs_(v) else []
    falta = [f for f in iv.filas_puertos(v) if not f[5].startswith("Conectado")]
    tablas.append(("Puertos sin conectar", ("Puerto", "Qué es", "Sentido", "Estado"), [(f[0], f[1], f[2], f[5]) for f in falta]))
    return _monta(f"Esquema de conexiones de {v.codigo}", pts, tablas, dibuja, info, preferida=0)


def cxs_(v: iv.Inventario) -> bool:
    """¿Tiene caja de conexiones?"""
    return bool(v.de(iv.CAJA))


def escribe_lamina(h: sheet.Sheet, sin_extension: str) -> List[str]:
    """La lámina en PDF y en DXF."""
    return [pdf_out.write(h, sin_extension + ".pdf"), sheet.write_dxf(h, sin_extension + "_lamina.dxf", CAPAS)]


# ------------------------------------------------------------------ DXF sobre el plano
class _Dxf:
    """Escritor de R12 con capas y bloques con atributos."""

    def __init__(self, k: float):
        self.k, self.capas, self.bloques, self.ents = k, {"0": 7}, [], []

    def capa(self, nombre: str, color: int) -> str:
        """Apunta una capa (color negativo: apagada)."""
        self.capas[nombre] = color
        return nombre

    @staticmethod
    def poli(capa: str, vs: Sequence[Tuple[Pt, float]], cerrada=False) -> List[str]:
        """Polilínea con arcos."""
        out = dxf_out._ent("POLYLINE", capa, [(66, 1), (10, 0.0), (20, 0.0), (30, 0.0), (70, 1 if cerrada else 0)])
        for (x, y), b in vs:
            out += ["0", "VERTEX", "8", capa, "10", f"{x:.4f}", "20", f"{y:.4f}", "30", "0.0", "42", f"{b:.6f}"]
        return out + ["0", "SEQEND", "8", capa]

    @staticmethod
    def solido(capa, pts, color=None) -> List[str]:
        """Rectángulo relleno."""
        a, b, c, d = pts
        q = [(10, a[0]), (20, a[1]), (11, b[0]), (21, b[1]), (12, d[0]), (22, d[1]), (13, c[0]), (23, c[1])]
        return dxf_out._ent("SOLID", capa, ([(62, color)] if color else []) + [(n, float(v)) for n, v in q])

    @staticmethod
    def circulo(capa, c, r, color=None) -> List[str]:
        """Círculo."""
        return dxf_out._ent("CIRCLE", capa, ([(62, color)] if color else []) + [(10, float(c[0])), (20, float(c[1])), (30, 0.0), (40, float(r))])

    @staticmethod
    def texto(capa, p, h, s, ang=0.0, color=None) -> List[str]:
        """Texto centrado."""
        t = dxf_out._text(capa, p, h, dxf_out._ascii(s), ang)
        return t[:4] + (["62", str(color)] if color else []) + t[4:]

    def bloque(self, nombre: str, base: Pt, ents: List[str], capa: str, atributos: Sequence[Tuple[str, object]], h: float, visible: Optional[Pt] = None,
               color: Optional[int] = None):
        """Define el bloque (``ents`` en coordenadas del plano, con ``base`` como punto de inserción) y lo inserta. El primer atributo es el código, y
        se ve en ``visible``; los demás, ocultos."""
        nombre = "RG-" + nombre
        bl = ["0", "BLOCK", "8", "0", "2", nombre, "70", "2", "10", f"{base[0]:.4f}", "20", f"{base[1]:.4f}", "30", "0.0", "3", nombre]
        bl += ents
        ins = dxf_out._ent("INSERT", capa, [(66, 1), (2, nombre), (10, float(base[0])), (20, float(base[1])), (30, 0.0)])
        q = visible or base
        for i, (tag, val) in enumerate(atributos):
            val = dxf_out._ascii(str(val))
            ve = i == 0 and visible is not None
            p = (q[0], q[1] - (0 if i == 0 else i * 1.6 * h))
            comun = [(10, float(p[0])), (20, float(p[1])), (30, 0.0), (40, float(h))] + ([(62, color)] if color else [])
            fin = [(70, 0 if ve else 1), (72, 1), (11, float(p[0])), (21, float(p[1])), (31, 0.0), (74, 2)]
            bl += dxf_out._ent("ATTDEF", capa, comun + [(1, val if i else "CODIGO"), (3, tag), (2, tag)] + fin)
            ins += dxf_out._ent("ATTRIB", capa, comun + [(1, val), (2, tag)] + fin)
        self.bloques += bl + ["0", "ENDBLK", "8", "0"]
        self.ents += ins + ["0", "SEQEND", "8", capa]

    def escribe(self, ruta: str):
        """Escribe el archivo."""
        un = min(((1.0, 4), (0.1, 5), (0.001, 6)), key=lambda x: abs(math.log(self.k / x[0])))
        cab = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$DWGCODEPAGE", "3", "ANSI_1252", "9", "$INSUNITS",
               "70", str(un[1] if abs(math.log(self.k / un[0])) < 0.1 else 0), "0", "ENDSEC", "0", "SECTION", "2", "TABLES",
               "0", "TABLE", "2", "LTYPE", "70", "2", "0", "LTYPE", "2", "CONTINUOUS", "70", "0", "3", "Continua", "72", "65", "73", "0", "40", "0.0",
               "0", "LTYPE", "2", "RG-TRAZOS", "70", "0", "3", "__ __ __", "72", "65", "73", "2", "40", f"{135 * self.k:.4f}", "49", f"{90 * self.k:.4f}",
               "49", f"{-45 * self.k:.4f}", "0", "ENDTAB",
               "0", "TABLE", "2", "LAYER", "70", str(len(self.capas))]
        for n, color in self.capas.items():
            cab += ["0", "LAYER", "2", n, "70", "0", "62", str(color), "6", "RG-TRAZOS" if n.endswith("-CABLES") else "CONTINUOUS"]
        cab += ["0", "ENDTAB", "0", "TABLE", "2", "STYLE", "70", "1", "0", "STYLE", "2", "STANDARD", "70", "0", "40", "0.0", "41", "1.0", "50", "0.0",
                "71", "0", "42", "2.5", "3", "txt", "4", "", "0", "ENDTAB", "0", "ENDSEC"]
        cuerpo = ["0", "SECTION", "2", "BLOCKS"] + self.bloques + ["0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"] + self.ents
        with open(ruta, "w", encoding="cp1252", errors="replace", newline="\r\n") as fh:
            fh.write("\n".join(cab + cuerpo + ["0", "ENDSEC", "0", "EOF"]) + "\n")
        return ruta


def escribe_dxf(vs: Sequence[iv.Inventario], ruta: str, al_plano: Callable[[Pt], Pt] = lambda p: p) -> str:
    """DXF en las coordenadas y unidades del plano de arquitectura, para ponerlo encima como referencia."""
    M = al_plano
    k = math.dist(M((0.0, 0.0)), M((10000.0, 0.0))) / 10000.0
    d, h = _Dxf(k), 150.0 * k
    zonas = d.capa("RG-ZONAS", 8)
    panel, banda = d.capa("RG-PANEL", -40), d.capa("RG-BANDA", -30)
    muebles, tablas = d.capa("RG-MUEBLES", 9), d.capa("RG-TABLAS", 7)

    def vs_(pts):
        return [(M(p[:2]), 0.0) for p in pts]

    def fondo(capa, c, txt, alto):
        w, a = 0.36 * alto * len(txt) + 0.35 * alto, 0.8 * alto
        q = [(c[0] - w, c[1] - a), (c[0] + w, c[1] - a), (c[0] + w, c[1] + a), (c[0] - w, c[1] + a)]
        return d.solido(capa, q, 255) + d.poli(capa, [(p, 0.0) for p in q], True)
    todos, ocupado = [], []

    def aparta(opciones, txt, alto):
        """El primer sitio (en el plano) donde la placa no pisa a otra."""
        w, a = 0.36 * alto * len(txt) + 0.6 * alto, 1.0 * alto
        for c in opciones + opciones[:1]:
            caja = (c[0] - w, c[1] - a, c[0] + w, c[1] + a)
            if not any(caja[0] < q[2] and q[0] < caja[2] and caja[1] < q[3] and q[1] < caja[3] for q in ocupado):
                break
        ocupado.append(caja)
        return c
    for v in vs:
        cap = {n: d.capa(f"RG-{cod.cad(v.codigo)}-{n}", col) for n, col in POR_COLECTOR.items()}
        for z in v.zonas:
            for m in z.muebles:
                d.ents += d.poli(muebles, vs_(m), True)
            c = M(centro(z.contorno))
            pa, bp, mo = (v.pieza(cod.de(x, v.codigo, z.n)) for x in ("PA", "BP", "MO"))
            d.bloque(cod.cad(z.codigo), c, d.poli(zonas, vs_(z.contorno), True), zonas, [
                ("CODIGO", z.codigo), ("SALA", z.sala), ("M2", iv.fijo(z.area_m2, 2)), ("CARGA_W", f"{z.carga_W:.0f}"), ("COLECTOR", v.codigo),
                ("CIRCUITOS", ", ".join(z.circuitos)), ("TERMOSTATO", z.termostato or "No tiene"), ("CANAL", z.canal or "No tiene"),
                ("MORTERO", mo.codigo), ("MORTERO_M3", iv.fijo(mo.medicion, 3))], h)
            ents = d.poli(panel, vs_(z.contorno), True)
            for a, b in iv.placas(z.contorno, pa.geo["placa"]):
                ents += dxf_out._line(panel, M(a), M(b))
            d.bloque(cod.cad(pa.codigo), c, ents, panel, [
                ("CODIGO", pa.codigo), ("SALA", z.sala), ("COLECTOR", v.codigo), ("MODELO", pa.datos["Modelo"]), ("REFERENCIA", pa.datos["Referencia"]),
                ("M2", iv.fijo(pa.medicion, 2))], h, (c[0], c[1] - 3 * h))
            d.bloque(cod.cad(bp.codigo), c, d.poli(banda, vs_(z.contorno), True), banda, [
                ("CODIGO", bp.codigo), ("SALA", z.sala), ("COLECTOR", v.codigo), ("MODELO", bp.datos["Modelo"]), ("METROS", iv.fijo(bp.medicion, 2))], h)
        for w in v.de(iv.CABLE):
            q = [p[:2] for p in w.geo["ruta"]]
            d.bloque(cod.cad(w.codigo), M(q[-1]), d.poli(cap["CABLES"], vs_(tz.limpia(q))), cap["CABLES"], [
                ("CODIGO", w.codigo), ("SALA", w.sala), ("COLECTOR", v.codigo), ("DESDE", w.datos["Desde"]), ("HASTA", w.datos["Hasta"]),
                ("METROS", iv.fijo(w.medicion, 2))], h)
        for f, c in zip(iv.filas_circuitos(v), v.de(iv.TUBO)):
            ida, ret = (_polilinea([t for q in c.geo["partes"][i:i + 2] for t in q]) for i in (0, 2))
            todos += [p for p, _ in ida + ret]
            o = M(c.geo["centro"])
            ents = d.poli(cap["IDA"], [(M(p), b) for p, b in ida]) + d.poli(cap["RETORNO"], [(M(p), b) for p, b in ret]) + \
                fondo(cap["ROTULOS"], o, c.codigo, h)
            z = next(z for z in v.zonas if c.codigo in z.circuitos)
            d.bloque(cod.cad(c.codigo), o, ents, cap["ROTULOS"], [
                ("CODIGO", c.codigo), ("SALA", c.sala), ("PARTE", c.datos["Parte"]), ("ZONA", c.zona), ("COLECTOR", v.codigo), ("PLANTA", v.planta),
                ("PUERTO_IMPULSION", f[5]), ("PUERTO_RETORNO", f[6]), ("TERMOSTATO", z.termostato or "No tiene"), ("CANAL", z.canal or "No tiene"),
                ("TUBO", c.datos["Medida"]), ("PASO_MM", f[7]), ("METROS", iv.fijo(c.medicion, 2)), ("POTENCIA_W", f[9]), ("CAUDAL_L_H", f[10]),
                ("PERDIDA_TUBO_MBAR", f[11]), ("PERDIDA_COLECTOR_MBAR", f[12]), ("AJUSTE_MBAR", f[13]), ("ROLLO", f[14])], h, o, 250)
        for t in v.de(iv.TERMOSTATO):
            z = next(z for z in v.zonas if z.termostato == t.codigo)
            s = t.geo["sentido"]
            c = tuple(t.geo["pos"][i] + s[i] * 90 for i in (0, 1))
            r = [(c[0] + 380 * s[0], c[1]), (c[0] + 380 * s[0], c[1] + 260), (c[0] + 380 * s[0], c[1] - 260)] if abs(s[0]) > 0.7 else \
                [(c[0] + 380, c[1]), (c[0] - 380, c[1])]
            r = aparta([M(q) for q in r], t.codigo, 120 * k)
            ents = d.solido(cap["TERMOSTATOS"], [M((c[0] + a, c[1] + b)) for a, b in ((-60, -60), (60, -60), (60, 60), (-60, 60))], 255) + \
                d.circulo(cap["TERMOSTATOS"], M(c), 85 * k) + d.texto(cap["TERMOSTATOS"], M(c), 110 * k, "T") + \
                fondo(cap["TERMOSTATOS"], r, t.codigo, 120 * k)
            d.bloque(cod.cad(t.codigo), M(t.geo["pos"][:2]), ents, cap["TERMOSTATOS"], [
                ("CODIGO", t.codigo), ("SALA", t.sala), ("COLECTOR", v.codigo), ("CAJA", cod.caja(v.codigo)), ("CANAL", z.canal),
                ("CIRCUITOS", ", ".join(z.circuitos)), ("CABEZALES", ", ".join(z.cabezales)), ("CABLE", z.cable or "Por radio"),
                ("CABLE_M", iv.fijo(z.cable_m, 2)), ("ALTURA_MM", t.datos["Altura_mm"]), ("MODELO", t.datos["Modelo"]),
                ("REFERENCIA", t.datos["Referencia"])], 120 * k, r, 3)
    for v in vs:                                         # al final, para apartar sus placas de las de los termostatos
        _bloque_colector(d, v, {n: f"RG-{cod.cad(v.codigo)}-{n}" for n in POR_COLECTOR}, M, k, h, fondo, aparta)
    if todos:
        q = [M(p) for p in todos]
        ts = [t for v in vs for t in _tablas(v) + [(f"Zonas de {v.codigo}", iv.CAB_ZONAS, iv.filas_zonas(v)),
                                                   (f"Puertos de {v.codigo}", iv.CAB_PUERTOS, iv.filas_puertos(v))]]
        x0, alto = max(p[0] for p in q) + 2500.0 * k, max(p[1] for p in q)
        d.ents += [tablas if x == "RA_LEYENDA" else x for x in dxf_out._table(x0, alto, 100.0 * k, ts)]
    return d.escribe(ruta)


def _bloque_colector(d: _Dxf, v: iv.Inventario, cap, M, k, h, fondo, aparta):
    """Bloques del colector, con sus puertos rotulados (los libres, en amarillo), y de su caja de conexiones."""
    col, cx = v.pieza(v.codigo), v.de(iv.CAJA) + v.de(iv.MODULO)
    a, b, e = v.planta_colector[:3]
    s = _unidad(b, e)                                    # hacia la sala
    m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    ents = d.poli(cap["COLECTOR"], [(M(p), 0.0) for p in v.planta_colector], True)
    ang = 90.0 if abs(s[1]) > 0.7 else 0.0
    for q in col.puertos:
        libre = 2 if q.estado == iv.LIBRE else None
        ents += d.circulo(cap["PUERTOS"], M(q.pos[:2]), 9 * k, libre)
        if q.codigo[-1].isdigit():
            t = (q.pos[0] - m[0]) * s[0] + (q.pos[1] - m[1]) * s[1]
            p = tuple(q.pos[i] - s[i] * (t + 50) for i in (0, 1))
            ents += d.texto(cap["PUERTOS"], M(p), 14 * k, q.codigo, ang, libre)
    u = (s[1], -s[0])

    def sitios(*xs):
        return [M(tuple(m[i] - s[i] * y + u[i] * x for i in (0, 1))) for y in (260, 560, 860) for x in xs]
    c = aparta(sitios(0, 500, -500), v.codigo, h)
    r = v.resultado
    d.bloque(cod.cad(v.codigo), M(m), ents + fondo(cap["COLECTOR"], c, v.codigo, h), cap["COLECTOR"], [
        ("CODIGO", v.codigo), ("NOMBRE", v.nombre), ("PLANTA", v.planta), ("SALIDAS", col.datos["Salidas"]), ("CIRCUITOS", col.datos["Circuitos"]),
        ("PUERTOS_LIBRES", col.datos["Puertos_libres"]), ("IMPULSION_C", f"{r.impulsion:.1f}"), ("PERDIDA_MBAR", f"{r.dp_mbar:.0f}"),
        ("MODELO", col.datos["Modelo"]), ("REFERENCIA", col.datos["Referencia"])], h, c, 250)
    for x in cx:
        w, manda = iv.ANCHO_CAJA[x.tipo] / 2, [z.termostato for z in v.zonas if any(b.startswith(x.codigo + ".") for b in z.bornes)]
        o = x.geo["pos"]
        q = [(o[0] + u[0] * i + s[0] * j, o[1] + u[1] * i + s[1] * j) for i, j in ((-w, -30), (w, -30), (w, 30), (-w, 30))]
        c = aparta(sitios(650, -650, 1150), x.codigo, h)
        d.bloque(cod.cad(x.codigo), M(o[:2]), d.poli(cap["CAJA"], [(M(p), 0.0) for p in q], True) + fondo(cap["CAJA"], c, x.codigo, h), cap["CAJA"], [
            ("CODIGO", x.codigo), ("COLECTOR", v.codigo), ("CANALES", x.datos["Canales"]), ("CANALES_USADOS", x.datos["Canales_usados"]),
            ("CABEZALES", x.datos["Cabezales"]), ("TERMOSTATOS", ", ".join(manda)),
            ("MODELO", x.datos["Modelo"]), ("REFERENCIA", x.datos["Referencia"])], h, c, 3)
