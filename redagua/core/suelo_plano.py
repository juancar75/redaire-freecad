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
         "RG_CAJA": 3, "RG_PANEL": 40, "RG_PANEL_FONDO": 9, "RG_BANDA": 30, "RG_LIBRE": 8, "RG_JUNTA": 200, "RG_FUNDA": 130, "RG_ARMARIO": 8, "RG_FORJADO": 9, "RG_TUBO_FONDO": 9, "RG_MORTERO": 254,
         "RG_ACABADO": 34}
#: capas por colector del DXF sobre el plano: nombre y color
POR_COLECTOR = {"IDA": 1, "RETORNO": 5, "COLECTOR": 6, "PUERTOS": 6, "ROTULOS": 7, "TERMOSTATOS": 3, "CABLES": 3, "CAJA": 3, "FUNDAS": 130, "CURVAS": 250,
                "ARMARIO": 8}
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


def _tira(a: Pt, b: Pt, d: float, capa: str, dentro: Optional[Pt] = None) -> P:
    """Línea gruesa rellena, de ``d`` mm de papel; hacia ``dentro`` o centrada."""
    L = math.dist(a, b) or 1.0
    n = (-(b[1] - a[1]) / L, (b[0] - a[0]) / L)
    lo, hi = (0.0, d) if dentro else (-d / 2, d / 2)
    if dentro and (dentro[0] - a[0]) * n[0] + (dentro[1] - a[1]) * n[1] < 0:
        lo, hi = -d, 0.0
    return P("poly", capa, [(a[0] + n[0] * lo, a[1] + n[1] * lo), (b[0] + n[0] * lo, b[1] + n[1] * lo), (b[0] + n[0] * hi, b[1] + n[1] * hi),
                            (a[0] + n[0] * hi, a[1] + n[1] * hi)], fill=True)


def _accesorios(vs, T, grueso: float = 0.7) -> List[P]:
    """Banda perimetral, juntas, fundas y armarios en planta."""
    out = []
    for v in vs:
        for p in v.de(iv.BANDA):
            for a, b in p.geo["trozos"]:
                n = tz.pared_de(p.geo["contorno"], ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))[1]
                out.append(_tira(T(a), T(b), grueso, "RG_BANDA", T((a[0] + n[0] * 100, a[1] + n[1] * 100))))
        out += [_tira(T(p.geo["a"]), T(p.geo["b"]), grueso * 1.3, "RG_JUNTA") for p in v.de(iv.JUNTA)]
        for p in v.de(iv.FUNDA):
            for t in p.geo["solidos"][0][1]:
                q = [T(x) for x in _partido(t)]
                out += [_tira(a, b, grueso, "RG_FUNDA") for a, b in zip(q, q[1:]) if math.dist(a, b) > 1e-6]
        out += [P("poly", "RG_ARMARIO", [T(q) for q in p.geo["planta"]]) for p in v.de(iv.ARMARIO)]
    return out


def _leyenda(vs) -> List[tuple]:
    """Qué es cada color de la planta, con su código y su referencia."""
    filas = [("Rojo", "Ida", "C1.03", ""), ("Azul", "Retorno", "C1.03", "")]
    for tipo, color, nombre in ((iv.BANDA, "Naranja", "Banda perimetral"), (iv.JUNTA, "Morado", "Junta de movimiento (propuesta)"), (iv.FUNDA, "Celeste", "Funda del tubo en juntas y muros"),
                                (iv.CURVA, "Al pie del colector", "Curva guía del tubo"), (iv.ARMARIO, "Gris", "Armario del colector"), (iv.MARCO, "", "Marco y puerta del armario"),
                                (iv.LLAVES, "", "Llaves de corte del colector")):
        ps = [p for v in vs for p in v.de(tipo)]
        if ps:
            filas.append((color, nombre, ps[0].codigo + ("…" if len(ps) > 1 else ""), ", ".join(dict.fromkeys(str(p.datos["Referencia"]) for p in ps))))
    return [("Leyenda", ("Color", "Qué es", "Código", "Referencia"), filas), ("No lleva", ("Pieza", "Por qué"), med.no_lleva(vs[0].catalogo))]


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
           notas: Sequence[str] = (), generador: Optional[Callable] = None, puntos: Sequence[Pt] = ()) -> sheet.Sheet:
    """Circuitos, colectores, termostatos y cables de una planta. ``arquitectura``: polilíneas ya en mm de modelo. ``generador``: dibuja encima la
    bomba de calor y su red (recibe la función de paso a papel), y ``puntos``, lo que tiene que caber además."""
    tablas = [t for v in vs for t in _tablas(v)] + _leyenda(vs)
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
        out += _accesorios(vs, T)
        if generador:
            out += generador(T)
        for v in vs:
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
            txt = " + ".join([v.codigo] + [x.codigo for x in cxs + v.de(iv.MODULO) + v.de(iv.ARMARIO)])
            u, w = (-s[1], s[0]), 0.32 * 3.0 * len(txt) + 1.5
            ancho = math.dist(col[0], col[1]) / 2 + w
            base = w if abs(s[0]) > 0.7 else 3.2
            encima.append(_donde_quepa([_placa((m[0] + s[0] * a + u[0] * b, m[1] + s[1] * a + u[1] * b), txt) for a in (base, base + 3, base + 6, base + 9)
                                        for b in (0, ancho * 0.6, -ancho * 0.6)], encima))
        return out + [p for g in encima for p in g]
    return _monta((info or {}).get("plano", "Suelo radiante"), _puntos(arquitectura, vs) + list(puntos), tablas, dibuja, info)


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
                c = T(centro(pa.geo["contorno"]))
                encima += _placa(c, f"{pa.codigo}  {iv.fijo(pa.medicion, 1)} m²", 2.5) + _placa((c[0], c[1] - 4.6), pa.codigo.replace("PA", "BP"), 2.0, "RG_BANDA")
        return out + _arquitectura(arquitectura, T, []) + [q for q in _accesorios(vs, T, 0.9) if q.layer in ("RG_BANDA", "RG_JUNTA")] + encima
    return _monta("Panel aislante y banda perimetral", _puntos(arquitectura, vs), tablas, dibuja, info)


def lamina_juntas(vs: Sequence[iv.Inventario], arquitectura, info=None) -> sheet.Sheet:
    """Plano de juntas, como propuesta: huecos de paso y losas grandes, con su perfil, y la funda de cada tubo que las cruza."""
    js = [(v, p) for v in vs for p in v.de(iv.JUNTA)]
    fundas = [p for v in vs for p in v.de(iv.FUNDA)]
    tablas = [("Juntas de movimiento. PROPUESTA", ("Junta", "Dónde", "Largo m", "Por qué"), [(p.codigo, p.nombre, iv.fijo(p.medicion, 2), p.datos["Motivo"]) for _, p in js])]
    por = {}
    for p in fundas:
        por.setdefault(p.datos["Circuito"], []).append(p.codigo)
    tablas.append((f"Fundas de {iv.fijo((fundas[0].datos['Longitud_mm'] if fundas else 300) / 1000)} m: {len(fundas)}", ("Circuito", "Fundas"), [(c, ", ".join(x)) for c, x in por.items()]))
    tablas.append(("Material", ("Qué es", "Referencia", "Se compra"), list(dict.fromkeys(
        (m.concepto, m.referencia, f"{v.codigo}: {m.compra}") for v in vs for m in v.materiales if m.tipo in (iv.JUNTA, iv.FUNDA)))))
    notas = ["Propuesta: la UNE-EN 1264-4 deja el plano de juntas a quien proyecta el edificio. Tiene que aprobarlo la dirección de obra.",
             "Criterio de Uponor: junta en los huecos de paso y en losas de más de 40 m² o de 8 m de lado.",
             "UNE-EN 1264-4: ninguna junta cruza una espiral. Solo la pasan los tubos de conexión, con funda aislante flexible de unos 0,3 m."]
    notas += [a for v in vs for a in v.avisos if a.startswith("Losa")]
    tablas.append(("Notas", ("Nº", "Nota"), [(str(i), n) for i, n in enumerate(notas, 1)]))

    def dibuja(T, esc):
        out, encima = [], []
        for v in vs:
            for c in v.de(iv.TUBO):
                for tr in (t for q in c.geo["partes"] for t in q):
                    q = [T(p) for p in _partido(tr)]
                    out += [P("line", "RG_TUBO_FONDO", [a, b]) for a, b in zip(q, q[1:])]
        for v, p in js:
            a, b = T(p.geo["a"]), T(p.geo["b"])
            m, u = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), _unidad(a, b)
            n = (-u[1], u[0])
            encima.append(_donde_quepa([_placa((m[0] + n[0] * d + u[0] * e, m[1] + n[1] * d + u[1] * e), p.codigo, 2.5, "RG_JUNTA") for d in (6, -6, 9, -9) for e in (0, 8, -8)], encima))
        return out + _arquitectura(arquitectura, T, []) + [q for q in _accesorios(vs, T, 1.0) if q.layer != "RG_BANDA"] + [x for g in encima for x in g]
    return _monta("Plano de juntas (propuesta)", _puntos(arquitectura, vs), tablas, dibuja, info)


def detalle(v: iv.Inventario, info=None) -> sheet.Sheet:
    """Sección del suelo junto a la pared y en una junta, con cada capa, su grueso y su referencia, a la escala más grande que quepa en A2."""
    for tam in (10, 8, 5, 4):
        h = _detalle(v, {**(info or {}), "escala": "1:" + f"{20 / tam:g}".replace(".", ",")}, tam)
        if h.scale == 20 and h.paper in ("A3", "A2"):
            return h
    return _detalle(v, info, 1)


def _detalle(v: iv.Inventario, info, tam: float) -> sheet.Sheet:
    """La sección, ampliada ``tam`` veces."""
    cat, d = v.catalogo, 2 * v.de(iv.TUBO)[0].geo["radio"]
    pan = cat.get("panel") or {}
    base, teton = pan.get("base_mm") or iv.MEDIDAS["panel"][0], pan.get("tetones_mm", iv.MEDIDAS["panel"][1])
    sobre = v.de(iv.MORTERO)[0].datos["Sobre_el_tubo_mm"]
    bg, ba = (cat.get("banda") or {}).get("medidas_mm") or iv.MEDIDAS["banda"]
    jg = ((cat.get("junta") or {}).get("medidas_mm") or iv.MEDIDAS["junta"])[0]
    paso, cara = v.de(iv.TUBO)[0].rel["calculo"].paso_mm, base + d + sobre
    forj, aca, xj = 60.0, 15.0, bg + 400.0 + 2 * paso
    fin = xj + 330.0
    pts = [(-150 * tam, (-forj - 45) * tam), ((fin + 190) * tam, (cara + 125) * tam)]

    def ref(k, que):
        c = cat.get(k) or {}
        return (que, c.get("nombre", med.PENDIENTE), c.get("ref") or med.PENDIENTE)
    capas = [("Acabado", "El que diga el proyecto", "—", "Dibujado con 15 mm"), ("Mortero con aditivo", f"{med._coma(sobre)} mm sobre el tubo", (cat.get("aditivo") or {}).get("ref", med.PENDIENTE),
             f"{med._coma(d + sobre)} mm en total; la UNE-EN 1264-4 pide 30 mm como mínimo sobre el tubo"),
             (*ref("tubo", "Tubo")[:2], " / ".join((cat.get("tubo") or {}).get("rollos", {}).values()) or med.PENDIENTE, f"cada {paso:.0f} mm en este dibujo"),
             (*ref("panel", "Panel con tetones" if teton else "Panel aislante"), f"base de {med._coma(base)} mm y tetones de {med._coma(teton)}" if teton else f"{med._coma(base)} mm, liso"),
             (*ref("banda", "Banda perimetral"), f"{med._coma(bg)} x {med._coma(ba)} mm, del forjado al acabado; lo que sobra se corta al final"),
             (*ref("junta", "Junta"), "sobre el panel, hasta la cara del mortero"), (*ref("funda", "Funda del tubo"), "centrada en la junta")]

    def dibuja(T0, esc):
        out: List[P] = []

        def T(p):
            return T0((p[0] * tam, p[1] * tam))

        def caja(x0, y0, x1, y1, capa, borde="RG_ROTULOS"):
            q = [T(p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            out.extend([P("poly", capa, q, fill=True)] + ([P("poly", borde, q)] if borde else []))

        def circ(x, y, r, capa, fill=True):
            q = [T((x + r * math.cos(i * math.pi / 12), y + r * math.sin(i * math.pi / 12))) for i in range(24)]
            out.append(P("poly", capa, q, fill=fill))

        def nota(p, q, txt, al="l"):
            out.append(P("line", "RG_ROTULOS", [T(p), T(q)]))
            out.append(P("text", "RG_ROTULOS", [T((q[0] + (4 if al == "l" else -4), q[1]))], txt, 2.5, 0.0, al))
        caja(-80, -forj, fin, 0, "RG_FORJADO")
        caja(-80, 0, 0, cara + 90, "RG_FORJADO")                          # pared
        caja(bg, base, fin, cara, "RG_MORTERO")
        caja(bg, 0, fin, base, "RG_PANEL")
        x = bg + 60.0
        while teton and x < fin - 20:                                              # tetones, cada 50 mm
            if abs(x - xj) > 25:
                caja(x - 9, base, x + 9, base + teton, "RG_PANEL", None)
            x += 50.0
        caja(bg, cara, xj - jg / 2, cara + aca, "RG_ACABADO")
        caja(xj + jg / 2, cara, fin, cara + aca, "RG_ACABADO")
        caja(0, 0, bg, min(ba, cara + aca), "RG_BANDA")
        if ba > cara + aca:                                              # lo que se corta
            q = [T(p) for p in ((0, cara + aca), (0, ba), (bg, ba), (bg, cara + aca))]
            out.extend(_trazos(q, "RG_BANDA", 1.0, 0.7))
        e = 5.0 if not cat.get("funda") else cat["funda"].get("espesor_mm", 5.0)
        caja(xj - 150, base + d / 2 - d / 2 - e, xj + 150, base + d + e, "RG_FUNDA")
        caja(xj - 230, base, xj + 230, base + d, "RG_IDA")               # el tubo de conexión, a lo largo
        caja(xj - jg / 2, base + d + e, xj + jg / 2, cara + aca, "RG_JUNTA")
        xs = [bg + 85 + i * paso for i in range(6) if bg + 85 + i * paso < xj - 240]
        for i, x in enumerate(xs):
            circ(x, base + d / 2, d / 2, "RG_IDA" if i % 2 == 0 else "RG_RETORNO")
            circ(x, base + d / 2, d / 2 - 2, "RG_FONDO")
        # nombres
        yt = cara + 60
        nota((bg / 2, ba - 5), (60, cara + 112), "Banda perimetral")
        nota((xs[0], base + d / 2), (130, yt + 26), "Tubo, sujeto por los tetones" if teton else "Tubo, agarrado al panel por su cinta" if pan.get("fijacion") == "autofijación" else "Tubo")
        nota((xj, cara - 5), (xj + 40, yt + 26), "Junta de movimiento, solo donde marca el plano")
        nota((xj + 120, base + d + 2), (xj + 170, yt), "Funda de 0,3 m")
        for y, t in ((cara + aca / 2, "Acabado"), (base + d + sobre / 2, f"Mortero, {med._coma(d + sobre)} mm"), (base / 2, f"Panel, {med._coma(base)} mm" + (" + tetones" if teton else "")), (-forj / 2, "Forjado")):
            nota((fin - 10, y), (fin + 25, y), t)

        def cota(x, y0, y1, txt):
            a, b = T((x, y0)), T((x, y1))
            out.append(P("line", "RG_ROTULOS", [a, b]))
            out.extend(P("line", "RG_ROTULOS", [(q[0] - 1.2, q[1]), (q[0] + 1.2, q[1])]) for q in (a, b))
            out.append(P("text", "RG_ROTULOS", [(a[0] - 1.5, (a[1] + b[1]) / 2)], txt, 2.2, 90.0, "c"))
        cota(-95, 0, cara, med._coma(cara))
        cota(xs[0] + paso / 2, base + d, cara, med._coma(sobre))
        out.append(P("text", "RG_ROTULOS", [T((bg + 85 + paso / 2, -forj - 25))], f"Primer tubo a {med._coma(85 + bg)} mm de la pared (50 como mínimo, UNE-EN 1264-4)", 2.2, 0.0, "l"))
        return out
    return _monta("Sección del suelo radiante", pts, [("Capas, de arriba abajo", ("Capa", "Producto", "Referencia"), [c[:3] for c in capas]), ("Cómo va", ("Capa", "Nota"), [(c[0], c[3]) for c in capas]),
                                                      ("No lleva", ("Pieza", "Por qué"), med.no_lleva(cat))], dibuja, info, preferida=20)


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
    def poli(capa: str, vs: Sequence[Tuple[Pt, float]], cerrada=False, ancho=0.0) -> List[str]:
        """Polilínea con arcos; con ``ancho``, gruesa."""
        out = dxf_out._ent("POLYLINE", capa, [(66, 1), (10, 0.0), (20, 0.0), (30, 0.0), (70, 1 if cerrada else 0)] + ([(40, float(ancho)), (41, float(ancho))] if ancho else []))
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


def escribe_dxf(vs: Sequence[iv.Inventario], ruta: str, al_plano: Callable[[Pt], Pt] = lambda p: p, encima: Optional[Callable] = None,
                mas_tablas: Sequence[tuple] = ()) -> str:
    """DXF en las coordenadas y unidades del plano de arquitectura, para ponerlo encima como referencia. ``encima(dxf, paso al plano, escala)`` añade lo de la
    bomba de calor, y ``mas_tablas``, sus tablas."""
    M = al_plano
    k = math.dist(M((0.0, 0.0)), M((10000.0, 0.0))) / 10000.0
    d, h = _Dxf(k), 150.0 * k
    zonas = d.capa("RG-ZONAS", 8)
    panel, banda, junta = d.capa("RG-PANEL", -40), d.capa("RG-BANDA", 30), d.capa("RG-JUNTAS", 200)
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
            gordo = 30.0 * k                                       # se dibuja con 30 mm de grueso para que se vea; el suyo va en el atributo
            ents = []
            for a, b in bp.geo["trozos"]:
                n = tz.pared_de(z.contorno, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))[1]
                ents += d.poli(banda, vs_([(q[0] + n[0] * 15, q[1] + n[1] * 15) for q in (a, b)]), ancho=gordo)
            d.bloque(cod.cad(bp.codigo), c, ents, banda, [
                ("CODIGO", bp.codigo), ("SALA", z.sala), ("COLECTOR", v.codigo), ("MODELO", bp.datos["Modelo"]), ("REFERENCIA", bp.datos["Referencia"]),
                ("GRUESO_MM", bp.datos["Grueso_mm"]), ("ALTO_MM", bp.datos["Alto_mm"]), ("METROS", iv.fijo(bp.medicion, 2))], h)
        for j in v.de(iv.JUNTA):
            a, b = j.geo["a"], j.geo["b"]
            u = _unidad(a, b)
            m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            c = aparta([M((m[0] - u[1] * s, m[1] + u[0] * s)) for s in (300, -300, 600, -600)], j.codigo, 110 * k)
            d.bloque(cod.cad(j.codigo), M(m), d.poli(junta, vs_([a, b]), ancho=30.0 * k) + fondo(junta, c, j.codigo, 110 * k), junta, [
                ("CODIGO", j.codigo), ("DONDE", j.nombre), ("COLECTOR", v.codigo), ("MOTIVO", j.datos["Motivo"]), ("ESTADO", j.datos["Estado"]),
                ("MODELO", j.datos["Modelo"]), ("REFERENCIA", j.datos["Referencia"]), ("METROS", iv.fijo(j.medicion, 2))], 110 * k, c)
        for tipo, capa in ((iv.FUNDA, "FUNDAS"), (iv.CURVA, "CURVAS")):
            for x in v.de(tipo):
                tr = x.geo["solidos"][0][1]
                q = [(M(p), b) for p, b in _polilinea(tr)]
                d.bloque(cod.cad(x.codigo), q[0][0], d.poli(cap[capa], q, ancho=2 * x.geo["solidos"][0][2] * k), cap[capa], [
                    ("CODIGO", x.codigo), ("CIRCUITO", x.datos["Circuito"]), ("SALA", x.sala), ("COLECTOR", v.codigo), ("MODELO", x.datos["Modelo"]),
                    ("REFERENCIA", x.datos["Referencia"])], 60 * k)
        for x in v.de(iv.ARMARIO):
            ma, ll = v.de(iv.MARCO)[0], v.de(iv.LLAVES)
            d.bloque(cod.cad(x.codigo), M(x.geo["planta"][0]), d.poli(cap["ARMARIO"], vs_(x.geo["planta"]), True), cap["ARMARIO"], [
                ("CODIGO", x.codigo), ("COLECTOR", v.codigo), ("MODELO", x.datos["Modelo"]), ("REFERENCIA", x.datos["Referencia"]), ("ANCHO_MM", x.datos["Ancho_mm"]),
                ("ALTO_MM", x.datos["Alto_mm"]), ("FONDO_MM", x.datos["Fondo_mm"]), ("MARCO", ma.codigo), ("MARCO_REFERENCIA", ma.datos["Referencia"]),
                ("LLAVES", ll[0].codigo if ll else "En el colector"), ("LLAVES_REFERENCIA", ll[0].datos["Referencia"] if ll else "")], h)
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
    if encima:
        encima(d, M, k)
    if todos:
        q = [M(p) for p in todos]
        ts = [t for v in vs for t in _tablas(v) + [(f"Zonas de {v.codigo}", iv.CAB_ZONAS, iv.filas_zonas(v)),
                                                   (f"Puertos de {v.codigo}", iv.CAB_PUERTOS, iv.filas_puertos(v))]] + list(mas_tablas)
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
