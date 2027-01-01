# SPDX-License-Identifier: GPL-3.0-or-later
"""Planos de la bomba de calor y la red general: planta, detalle junto a la unidad interior y esquema de principio, y sus bloques en el DXF. Sin FreeCAD ni Qt.

Todo sale de ``core/generador.py``: los mismos códigos, metros y diámetros que la medición, el BC3 y el IFC.
"""
from __future__ import annotations

import math
import textwrap
from typing import List

from redaire.core import sheet

from . import generador as gn
from . import suelo_codigo as cod
from . import suelo_inventario as iv
from . import suelo_plano as sp

P = sheet.Prim
#: capa de las láminas y del DXF de cada color de tubo o cable
CAPA = {"rojo": "RG_RED_IDA", "azul": "RG_RED_RETORNO", "naranja": "RG_ACS", "azul_claro": "RG_AGUA_FRIA", "verde": "RG_CABLE"}
CAPAS = {"RG_RED_IDA": 1, "RG_RED_RETORNO": 5, "RG_ACS": 30, "RG_AGUA_FRIA": 4, "RG_EQUIPOS": 6, "RG_VALVULAS": 94}
sp.CAPAS.update(CAPAS)


def _tubos(g, T, grueso=0.7) -> List[P]:
    out = []
    for p in g.piezas:
        if p.clase in ("tuberia", "cable"):
            q = [T(x[:2]) for x in p.geo["eje"]]
            capa = CAPA[p.geo["color"]]
            if p.clase == "cable":
                out += sp._trazos(q, capa)
            else:
                out += [sp._tira(a, b, grueso, capa) for a, b in zip(q, q[1:]) if math.dist(a, b) > 1e-6]
    return out


def _equipos(g, T) -> List[P]:
    out = []
    for c in ("BC1", "UI1"):
        q = [T(x) for x in g.pieza(c).geo["planta"]]
        out += [P("poly", "RG_FONDO", q, fill=True), P("poly", "RG_EQUIPOS", q)]
    return out


def _codigos(g, T, encima, tam=2.5, todo=False) -> None:
    """Rótulos de equipos y tramos, sin pisarse. Los que no caben con su tubo se quedan para el detalle."""
    for c in ("BC1", "UI1"):
        q = [T(x) for x in g.pieza(c).geo["planta"]]
        encima.append(sp._placa((sum(x[0] for x in q) / 4, sum(x[1] for x in q) / 4), c, 3.0, "RG_EQUIPOS"))
    for p in g.de("te"):                                 # adónde va cada te de agua caliente
        if p.geo.get("local"):
            q = T(p.geo["planta"][0])
            out_ = [sp._placa((q[0] + dx, q[1] + dy), f"{p.codigo} · {p.geo['local']}", tam, "RG_ACS") for dy in (-7, -10, 7, 10) for dx in (0, 14, -14)]
            encima.append(sp._donde_quepa(out_, encima))
    tramos = sorted((p for p in g.de("tuberia")), key=lambda p: -_mayor(p)[2])
    for p in tramos:
        a, b, d = _mayor(p)
        if d < (150 if todo else 1500):
            continue
        a, b = T(a), T(b)
        horizontal = abs(a[0] - b[0]) >= abs(a[1] - b[1])
        ops = []
        for f in (0.5, 0.35, 0.65, 0.2, 0.8):
            m = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            ops += [(m[0], m[1] + e) if horizontal else (m[0] + e * 2.4, m[1]) for e in ((3.2, -3.2) if CAPA[p.geo["color"]] == "RG_RED_RETORNO" else (-3.2, 3.2))]
        txt = f"{p.codigo} Ø{p.tipo.split('|')[1]}"
        encima.append(sp._donde_quepa([sp._placa(o, txt, tam, CAPA[p.geo["color"]]) for o in ops], encima))


def _mayor(p):
    """Trozo más largo en planta de un tramo: extremos y largo (mm)."""
    e = p.geo["eje"]
    return max(((a[:2], b[:2], math.dist(a[:2], b[:2])) for a, b in zip(e, e[1:])), key=lambda x: x[2])


def en_planta(g, T, rotulos=True) -> List[P]:
    """Lo de la bomba de calor para ponerlo en otra lámina."""
    encima: list = []
    if rotulos:
        _codigos(g, T, encima)
    else:                                                # en la lámina de los circuitos, solo las dos unidades: lo demás va en la suya
        for c in ("BC1", "UI1"):
            q = [T(x) for x in g.pieza(c).geo["planta"]]
            encima.append(sp._placa((sum(x[0] for x in q) / 4, sum(x[1] for x in q) / 4), c, 2.5, "RG_EQUIPOS"))
    return _tubos(g, T) + _equipos(g, T) + [x for e in encima for x in e]


def _colectores(vs, T) -> List[P]:
    out = []
    for v in vs:
        q = [T(p) for p in v.planta_colector]
        m = (sum(x[0] for x in q) / 4, sum(x[1] for x in q) / 4)
        s = sp._unidad(q[2], q[1])
        out += [P("poly", "RG_COLECTOR", q, fill=True)] + sp._placa((m[0] + s[0] * 5, m[1] + s[1] * 5), v.codigo, 3.0, "RG_COLECTOR")
    return out


def _notas(g, ancho=62) -> tuple:
    filas = []
    for i, t in enumerate(g.avisos, 1):
        filas += [(str(i) if k == 0 else "", x) for k, x in enumerate(textwrap.wrap(t, ancho))]
    return ("Notas", ("Nº", "Nota"), filas)


def lamina_red(g, vs, arquitectura, info=None) -> sheet.Sheet:
    """Planta de la red general, con el cálculo de cada tramo."""
    pts = sp._puntos(arquitectura, vs) + [q for c in ("BC1", "UI1") for q in g.pieza(c).geo["planta"]]
    tablas = [("Red general, tramo a tramo", gn.CAB_TRAMOS, gn.filas_tramos(g)), ("Cálculo", gn.CAB_CALCULO, gn.filas_calculo(g)), _notas(g)]

    def dibuja(T, esc):
        return sp._arquitectura(arquitectura, T, []) + _colectores(vs, T) + en_planta(g, T)
    return sp._monta("Bomba de calor y red general", pts, tablas, dibuja, info)


def lamina_detalle(g, vs, arquitectura, info=None) -> sheet.Sheet:
    """Las dos unidades y lo que llevan alrededor, ampliado."""
    foco = [q for c in ("BC1", "UI1") for q in g.pieza(c).geo["planta"]] + [q for p in g.piezas for q in p.geo.get("planta", ())
                                                                          if p.clase in ("vaso", "llenado")] + [p.puertos[0].pos[:2] for p in g.de("llave")]
    x0, y0, x1, y1 = min(p[0] for p in foco) - 700, min(p[1] for p in foco) - 500, max(p[0] for p in foco) + 500, max(p[1] for p in foco) + 500

    def dentro(a, b):
        """Trozo de un segmento que cae en el recuadro (Liang-Barsky)."""
        t0, t1, d = 0.0, 1.0, (b[0] - a[0], b[1] - a[1])
        for p_, q_ in ((-d[0], a[0] - x0), (d[0], x1 - a[0]), (-d[1], a[1] - y0), (d[1], y1 - a[1])):
            if abs(p_) < 1e-9:
                if q_ < 0:
                    return None
            elif p_ < 0:
                t0 = max(t0, q_ / p_)
            else:
                t1 = min(t1, q_ / p_)
        return ((a[0] + d[0] * t0, a[1] + d[1] * t0), (a[0] + d[0] * t1, a[1] + d[1] * t1)) if t0 < t1 else None
    tablas = [("Equipos y valvulería", gn.CAB_EQUIPOS, gn.filas_equipos(g))]

    def dibuja(T, esc):
        out = [P("line", "RA_ARQ", [T(s[0]), T(s[1])]) for pl in arquitectura for a, b in zip(pl, pl[1:]) for s in [dentro(a, b)] if s]
        out += _equipos(g, T)
        for p in g.piezas:
            if p.clase in ("tuberia", "cable"):
                d = float(p.tipo.split("|")[1]) if p.clase == "tuberia" else 0.0
                for a, b in zip(p.geo["eje"], p.geo["eje"][1:]):
                    s = dentro(a[:2], b[:2])
                    if s:
                        a_, b_ = T(s[0]), T(s[1])
                        out += [sp._tira(a_, b_, max(d / esc, 0.5), CAPA[p.geo["color"]])] if d else sp._trazos([a_, b_], "RG_CABLE")
        encima: list = []
        for c in ("BC1", "UI1"):
            q = [T(x) for x in g.pieza(c).geo["planta"]]
            encima.append(sp._placa((sum(x[0] for x in q) / 4, sum(x[1] for x in q) / 4), c, 3.5, "RG_EQUIPOS"))
        puntos: dict = {}                                # lo que en planta cae en el mismo sitio, en un solo rótulo
        for p in g.piezas:
            if p.incluida_en or p.clase in ("tuberia", "cable", "codo", "adaptador", "aislante", "bomba", "interior", "bandeja", "soporte"):
                continue
            c = p.geo["planta"][0] if p.geo.get("planta") else _medio(p)
            if x0 <= c[0] <= x1 and y0 <= c[1] <= y1:
                puntos.setdefault((round(c[0] / 30), round(c[1] / 30)), [c, []])[1].append(p)
        for c, ps in puntos.values():
            q = T(c)
            r = 1.2
            for p in ps:
                r = max([r] + [s[2] / esc for s in p.geo["solidos"] if s[0] == "tubo" and p.clase == "vaso"])
            circ = [(q[0] + r * math.cos(i * math.pi / 8), q[1] + r * math.sin(i * math.pi / 8)) for i in range(16)]
            out += [P("poly", "RG_FONDO", circ, fill=True), P("poly", "RG_VALVULAS", circ)]
            txt = " + ".join(p.codigo for p in ps)
            w = 0.32 * 2.2 * len(txt) + 1.5
            ops = [(q[0] + dx * (w + r + e), q[1] + dy * (r + 2.5 + e)) for e in (0, 3, 6, 10, 15, 20, 26) for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (-1, 1), (1, -1), (-1, -1))]
            pl = sp._donde_quepa([sp._placa(o, txt, 2.2, "RG_VALVULAS") for o in ops], encima)
            fin = pl[2].pts[0]
            out.append(P("line", "RG_VALVULAS", [q, fin]))
            encima.append(pl)
        for p in g.de("tuberia"):
            tr = [s for a, b in zip(p.geo["eje"], p.geo["eje"][1:]) for s in [dentro(a[:2], b[:2])] if s and math.dist(*s) > 150]
            if tr:
                a, b = max(tr, key=lambda s: math.dist(*s))
                a, b = T(a), T(b)
                ops = [(a[0] + (b[0] - a[0]) * f + dx, a[1] + (b[1] - a[1]) * f + dy) for dx, dy in ((0, 0), (0, 4), (0, -4), (9, 0), (-9, 0)) for f in (0.5, 0.3, 0.7, 0.15, 0.85)]
                encima.append(sp._donde_quepa([sp._placa(o, p.codigo[4:], 2.2, CAPA[p.geo["color"]]) for o in ops], encima))
        return out + [x for e in encima for x in e]
    return sp._monta("Detalle de la bomba de calor (los tramos, sin su TG1)", [(x0, y0), (x1, y1)], tablas, dibuja, info, preferida=20)


def _medio(p):
    """Centro en planta de una pieza que va en un tubo."""
    t = p.geo["solidos"][0]
    if t[0] == "prisma":
        return tuple(sum(q[i] for q in t[1]) / len(t[1]) for i in (0, 1))
    a, b = t[1][0].a, t[1][-1].b
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


# ------------------------------------------------------------------ esquema de principio
def esquema(g, vs, info=None) -> sheet.Sheet:
    """Esquema de principio, sin escala, con todos los puertos y sus códigos, tan grande como quepa en un A2."""
    hs = [_esquema(g, vs, info, t) for t in (3.2, 2.9, 2.6, 2.3, 2.0)]
    buenas = [(h.scale / t, h) for t, h in zip((3.2, 2.9, 2.6, 2.3, 2.0), hs) if h.paper in ("A3", "A2")]
    return min(buenas, key=lambda x: x[0])[1] if buenas else hs[-1]


def _esquema(g, vs, info, tam: float) -> sheet.Sheet:
    """El esquema, ampliado ``tam`` veces."""
    pz = {p.codigo: p for p in g.piezas}
    pt = {q.codigo: q for p in g.piezas for q in p.puertos}
    tr = {t.codigo: t for t in g.tramos}
    n_c = len(vs)
    ancho = 2350 + 430 * n_c
    con_ret, locales = g.calculo["retorno_acs"], g.calculo["locales"]
    techo = 1190 if con_ret else 1095
    pts = [(-330 * tam, (-420 - 45 * n_c) * tam), ((ancho + 60) * tam, (techo + 35) * tam)]
    por_te = {t.a.rsplit(".", 1)[0]: t for t in g.tramos if t.a.endswith(".A")}
    orden = [c for t in g.tramos if t.codigo[4] == "I" and t.a.endswith(".IG") for c in [t.a.split(".")[0]]]
    ultimo = orden[0]                                    # el tramo que sigue recto se escribe antes que las derivaciones
    orden = orden[1:] + [ultimo]

    def dibuja(T0, esc):
        out: List[P] = []

        def T(p):
            return T0((p[0] * tam, p[1] * tam))

        def li(capa, *q, g_=0.6):
            q = [T(p) for p in q]
            out.extend(sp._tira(a, b, g_, capa) for a, b in zip(q, q[1:]) if math.dist(a, b) > 1e-6)

        def tx(p, s, h=2.0, capa="RG_ROTULOS", al="c", ang=0.0):
            out.append(P("text", capa, [T(p)], s, h, ang, al))

        def caja(x0, y0, x1, y1, capa="RG_EQUIPOS"):
            q = [T(p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            out.extend([P("poly", "RG_FONDO", q, fill=True), P("poly", capa, q)])

        def borne(c, x, y, txt=None, al="l", dx=14, dy=0):
            q = pt[c]
            o, r = T((x, y)), 1.0
            circ = [(o[0] + r * math.cos(i * math.pi / 6), o[1] + r * math.sin(i * math.pi / 6)) for i in range(12)]
            out.append(P("poly", "RG_EQUIPOS" if q.conecta else "RG_FONDO", circ, fill=True))
            out.append(P("poly", "RG_EQUIPOS" if q.conecta else "RG_LIBRE", circ))
            tx((x + dx, y + dy), txt or c.split(".")[1], 1.6, al=al)

        def valvula(c, x, y, vert=False, capa="RG_VALVULAS", dx=0, dy=26, al="c"):
            """Dos triángulos enfrentados y su código."""
            a, b = 20, 12
            q = [(-a, -b), (-a, b), (a, -b), (a, b)]
            if vert:
                q = [(v, u) for u, v in q]
            q = [T((x + u, y + v)) for u, v in q]
            out.append(P("poly", "RG_FONDO", [q[0], q[1], q[2], q[3]], fill=True))
            out.append(P("poly", capa, [q[0], q[1], q[2], q[3]]))
            tx((x + dx, y + dy), c, 1.8, capa, al)

        def dato(c, x, y, al="c", ang=0.0):
            t = tr[c]
            tx((x, y), f"{c} · Ø{t.d} · {gn._n(t.metros)} m" + (f" · {gn._n(t.l_h, 0)} l/h" if t.l_h else ""), 1.7, al=al, ang=ang)

        def pendiente(x, y, txt, al):
            tx((x, y), txt.replace("Por conectar: ", "a "), 1.6, "RG_LIBRE", al)
        def retorno_acs(xf):
            """Ida de ACS hasta el último local y su retorno, con la bomba."""
            x2, xs_ = x_ui + 470, [1080 + 330 * k for k in range(len(locales))]
            li("RG_ACS", (x2 + 330, 1030), (x2 + xs_[-1], 1030))
            li("RG_ACS", (x2 + xs_[-1], 1030), (x2 + xs_[-1], 1110), (x2 + 120, 1110), (x2 + 120, 940), g_=0.4)
            for k, (x, l_) in enumerate(zip(xs_, locales)):
                _punto(out, T((x2 + x, 1030)), "RG_ACS")
                tx((x2 + x - 12, 1052), l_["te"], 1.6, al="r")
                fin = l_ is locales[-1]
                q = (x2 + x + 60, 1030) if fin else (x2 + x, 975)
                li("RG_ACS", (x2 + x, 1030), q, g_=0.4)
                borne(l_["te"] + (".B" if fin else ".C"), *q, l_["te"] + (".B" if fin else ".C"))
                tx((q[0] + 14, q[1] - 28), f"a fontanería, {l_['sala']}", 1.6, "RG_LIBRE", "l")
                dato(f"TG1.C{k + 2:02d}", x2 + (x + (xs_[k - 1] if k else 330)) / 2 - 20, 1010)
            for c, x in (("VC8", 230), ("RT2", 330), ("VC7", 560)):
                valvula(c, x2 + x, 1110)
            cy = T((x2 + 445, 1110))
            circ = [(cy[0] + 22 * tam / esc * math.cos(i * math.pi / 12), cy[1] + 22 * tam / esc * math.sin(i * math.pi / 12)) for i in range(24)]
            out.extend([P("poly", "RG_FONDO", circ, fill=True), P("poly", "RG_VALVULAS", circ)])
            tx((x2 + 445, 1110), "BR1", 1.5, "RG_VALVULAS")
            w = next(p for p in g.de("cable") if p.datos["Hasta"] == "BR1.E")
            tx((x2 + 445, 1072), f"{w.codigo}, de {w.datos['Desde']}", 1.5, "RG_CABLE")
            dato("TG1.H01", x2 + 760, 1130)
            tx((x2 + 132, 1075), "TG1.H02", 1.6, al="l")
        tx((ancho / 2, techo), "Esquema de principio: bomba de calor, ACS y red general", 3.5)
        yi, yr = 560, 360
        # exterior
        caja(0, 100, 360, 700)
        tx((180, 670), "BC1", 3.0, "RG_EQUIPOS")
        tx((180, 640), pz["BC1"].datos["Referencia"], 1.8)
        for c, y, t in (("BA1", yi, "Bomba"), ("FM1", yr, "Filtro"), ("VS1", 230, "Válvula de seguridad")):
            caja(60, y - 28, 300, y + 28, "RG_VALVULAS")
            tx((180, y + 8), c, 1.9, "RG_VALVULAS")
            tx((180, y - 14), t, 1.5)
        li("RG_RED_IDA", (300, yi), (360, yi), (470, yi))
        li("RG_RED_RETORNO", (300, yr), (360, yr), (470, yr))
        borne("BC1.I", 360, yi, al="r", dx=-10, dy=22)
        borne("BC1.R", 360, yr, al="r", dx=-10, dy=22)
        for c, y, al in (("BC1.E", 160, "l"), ("BC1.D", 125, "l")):
            borne(c, 0, y, al=al)
            pendiente(-14, y, pt[c].nota, "r")
        # de una unidad a otra
        x_ui = 1050
        li("RG_RED_IDA", (470, yi), (x_ui, yi))
        li("RG_RED_RETORNO", (470, yr), (x_ui, yr))
        valvula("VA1", 440, yi)
        valvula("VA2", 440, yr)
        out.extend(sp._trazos([T((600, 40)), T((600, 760))], "RG_LIBRE"))
        tx((600, 775), "Fachada: PM1, PM2 y PM3", 1.7)
        dato("TG1.I01", 730, yi + 32)
        dato("TG1.R01", 730, yr - 26)
        for c, y in (("PU3", yi), ("PU4", yr)):
            li("RG_VALVULAS", (900, y), (900, y + 45), g_=0.3)
            tx((900, y + 58), c, 1.7, "RG_VALVULAS")
        valvula("VC3", 985, yi)
        # interior
        caja(x_ui, 60, x_ui + 470, 860)
        tx((x_ui + 120, 830), "UI1", 3.0, "RG_EQUIPOS")
        tx((x_ui + 120, 800), pz["UI1"].datos["Referencia"], 1.8)
        x2 = x_ui + 470
        li("RG_RED_IDA", (x_ui, yi), (x2, yi))
        li("RG_RED_RETORNO", (x_ui, yr), (x2, yr))
        caja(x_ui + 60, yi - 25, x_ui + 170, yi + 25, "RG_VALVULAS")
        tx((x_ui + 115, yi), "RE1", 1.8, "RG_VALVULAS")
        li("RG_RED_IDA", (x_ui + 260, yi), (x_ui + 260, 640))
        caja(x_ui + 235, yi - 25, x_ui + 290, yi + 25, "RG_VALVULAS")
        tx((x_ui + 262, yi), "V31", 1.6, "RG_VALVULAS")
        li("RG_RED_RETORNO", (x_ui + 380, 640), (x_ui + 380, yr))
        caja(x_ui + 210, 640, x_ui + 430, 770, "RG_VALVULAS")
        tx((x_ui + 320, 720), "DA1", 2.0, "RG_VALVULAS")
        tx((x_ui + 320, 690), f"{pz['DA1'].datos['Litros']} l de ACS", 1.6)
        li("RG_VALVULAS", (x_ui + 130, yr), (x_ui + 130, 290), g_=0.3)
        caja(x_ui + 60, 220, x_ui + 200, 290, "RG_VALVULAS")
        tx((x_ui + 130, 255), f"VE1 · {pz['VE1'].datos['Litros']} l", 1.6, "RG_VALVULAS")
        borne("UI1.IB", x_ui, yi, dy=24)
        borne("UI1.RB", x_ui, yr, dy=24)
        borne("UI1.IG", x2, yi, al="r", dx=-10, dy=24)
        borne("UI1.RG", x2, yr, al="r", dx=-10, dy=24)
        for c, y in (("UI1.E", 160), ("UI1.D", 100)):
            borne(c, x_ui, y)
            pendiente(x_ui - 14, y, pt[c].nota, "r")
        # ACS y agua fría, por arriba
        xh, xf = x_ui + 270, x_ui + 390
        li("RG_ACS", (xh, 770), (xh, 1030), (x2 + 330, 1030))
        if con_ret:
            retorno_acs(xf)
        li("RG_AGUA_FRIA", (xf, 770), (xf, 940), (x2 + 720, 940))
        borne("UI1.AC", xh, 860, al="r", dx=-12, dy=14)
        borne("UI1.AF", xf, 860, dy=14)
        valvula("VC6", x2 + 270, 1030)
        dato("TG1.C01", x2 - (45 if con_ret else -40), 1052)
        if not con_ret:
            borne("VC6.B", x2 + 330, 1030, "VC6.B")
            pendiente(x2 + 430, 1030, pt["VC6.B"].nota, "l")
        li("RG_AGUA_FRIA", (x2 + 240, 940), (x2 + 240, 860), g_=0.4)
        caja(x2 + 170, 800, x2 + 310, 860, "RG_VALVULAS")
        tx((x2 + 240, 830), f"VE3 · {pz['VE3'].datos['Litros']} l", 1.6, "RG_VALVULAS")
        tx((x2 + 255, 885), "TG1.F03", 1.6, al="l")
        tx((x2 + 240, 962), "TE1.90", 1.6)
        tx((x2 + 185, 922) if con_ret else (x2 + 60, 962), "TG1.F02", 1.6)
        if con_ret:
            tx((x2 + 40, 922), "TG1.F04", 1.6)
            _punto(out, T((x2 + 120, 940)), "RG_AGUA_FRIA")
            tx((x2 + 108, 962), "TE1.91", 1.6, al="r")
        tx((x2 + 335, 916), "TG1.F01", 1.6)
        for c, x in (("RT1", 420), ("VR1", 530), ("VC5", 640)):
            valvula(c, x2 + x, 940)
        borne("VC5.A", x2 + 720, 940, "VC5.A")
        pendiente(x2 + 820, 940, pt["VC5.A"].nota, "l")
        # red general
        x_fin = ancho - 215
        li("RG_RED_IDA", (x2, yi), (x_fin, yi))
        li("RG_RED_RETORNO", (x2, yr), (x_fin + 70, yr))
        valvula("VC1", x2 + 65, yi)
        valvula("VC2", x2 + 65, yr)
        if any(t.de == "VF1.B" for t in g.tramos):       # aquí salen y entran los fancoils
            for y, y1, capa, txt in ((yi, yi + 95, "RF_IDA", "VF1.C: a los fancoils"), (yr, yr - 65, "RF_RETORNO", "TEF1.00.C: de los fancoils")):
                li(capa, (x2 + 105, y), (x2 + 105, y1), g_=0.4)
                _punto(out, T((x2 + 105, y)), capa)
                tx((x2 + 105, y1 + (10 if y == yi else -10)), txt, 1.5)
        for c, y in (("PU1", yi), ("PU2", yr)):
            li("RG_VALVULAS", (x2 + 140, y), (x2 + 140, y + 45), g_=0.3)
            tx((x2 + 140, y + 58), c, 1.7, "RG_VALVULAS")
        xs = {"V": x2 + 200, "L": x2 + 370}
        for k, cx, txt in (("V", "VE2", f"{pz['VE2'].datos['Litros']} l"), ("L", "GL1", "Llenado")):
            x, t = xs[k], tr[f"TG1.{k}01"]
            te = next(q.rsplit(".", 1)[0] for q in (t.de, t.a) if q.startswith("TE"))
            li("RG_RED_RETORNO", (x, yr), (x, 230), g_=0.4)
            _punto(out, T((x, yr)), "RG_RED_RETORNO")
            tx((x, yr + 27), te, 1.6)
            caja(x - 65, 160, x + 65, 230, "RG_VALVULAS")
            tx((x, 207), cx, 1.9, "RG_VALVULAS")
            tx((x, 180), txt, 1.5)
            tx((x + 10, 285), t.codigo, 1.6, al="l")
        borne("GL1.A", xs["L"], 160, "GL1.A", dy=-16)
        pendiente(xs["L"], 118, pt["GL1.A"].nota, "c")
        x0 = x2 + 560
        paso = (x_fin - x0 - 170) / max(1, n_c - 1) if n_c > 1 else 0
        sitio = {c: x0 + 60 + i * paso for i, c in enumerate(orden[:-1])}
        sitio[ultimo] = x_fin
        xb = x_fin - 190
        for v in vs:
            c, x = v.codigo, sitio[v.codigo]
            ti = next(t for t in g.tramos if t.a == c + ".IG")
            tr_ = next(t for t in g.tramos if t.de == c + ".RG")
            li("RG_RED_IDA", (x, yi), (x, 40))
            li("RG_RED_RETORNO", (x + 70, yr), (x + 70, 40))
            if c != ultimo:
                for t, xx, yy, capa, dy in ((ti.de, x, yi, "RG_RED_IDA", 27), (tr_.a, x + 70, yr, "RG_RED_RETORNO", 27)):
                    _punto(out, T((xx, yy)), capa)
                    tx((xx, yy + dy), t.rsplit(".", 1)[0], 1.6)
            dato(ti.codigo, x - 22, 50, "l", 90.0)
            dato(tr_.codigo, x + 92, 50, "l", 90.0)
            caja(x - 90, -140, x + 160, 0)
            for xx, k in ((x, ".IG"), (x + 70, ".RG")):
                valvula(cod.propio("LL", c) if k == ".IG" else "", xx, 24, True, dx=-20, dy=-6, al="r")
                q = T((xx, 0))
                out.append(P("poly", "RG_EQUIPOS", [(q[0] + math.cos(i * math.pi / 6), q[1] + math.sin(i * math.pi / 6)) for i in range(12)], fill=True))
                tx((xx, -22), c + k, 1.6)
            tx((x + 35, -58), c, 3.0, "RG_EQUIPOS")
            r = v.resultado
            tx((x + 35, -92), f"{len(r.circuitos)} circuitos", 1.7)
            tx((x + 35, -118), f"{g.calculo['por_colector'][c][1] / 10:.1f} kPa".replace(".", ","), 1.7)
            # caja de conexiones y su orden de marcha
            for cx in v.de(iv.CAJA):
                w = next((p for p in g.de("cable") if p.datos["Desde"] == cx.codigo + ".B"), None)
                caja(x - 60, -330, x + 130, -250, "RG_CAJA")
                tx((x + 35, -290), cx.codigo, 2.0, "RG_CAJA")
                if w:
                    i = int(w.codigo[2:]) - 1
                    y = -390 - 45 * (i - 1)
                    out.extend(sp._trazos([T(q) for q in ((x + 35, -330), (x + 35, y), (x_ui + 60 + 80 * i, y), (x_ui + 60 + 80 * i, 60))], "RG_CABLE"))
                    tx((x - 60, y + 14), f"{w.codigo} · {gn._n(w.medicion)} m, de {w.datos['Desde']} a {w.datos['Hasta']}", 1.6, "RG_CABLE", "r")
                    borne(w.datos["Hasta"], x_ui + 60 + 80 * i, 60, dy=16)
        # bypass
        li("RG_RED_IDA", (xb, yi), (xb, (yi + yr) / 2), g_=0.4)
        li("RG_RED_RETORNO", (xb, (yi + yr) / 2), (xb, yr), g_=0.4)
        for t, y, capa in ((tr["TG1.B01"].de, yi, "RG_RED_IDA"), (tr["TG1.B02"].a, yr, "RG_RED_RETORNO")):
            _punto(out, T((xb, y)), capa)
            tx((xb, y + (27 if y == yi else -27)), t.rsplit(".", 1)[0], 1.6)
        valvula("VD1", xb, (yi + yr) / 2, True, dx=20, dy=0, al="l")
        # tramos rectos
        def x_de(te, retorno):
            if te == tr["TG1.B01"].de[:6] or te == tr["TG1.B02"].a[:6]:
                return xb
            for k in "VL":
                if te in (tr[f"TG1.{k}01"].de[:6], tr[f"TG1.{k}01"].a[:6]):
                    return xs[k]
            t = next((t for t in g.tramos if t.de == te + ".C" or t.a == te + ".C"), None)
            c = (t.a if t.de == te + ".C" else t.de).split(".")[0]
            return sitio[c] + (70 if retorno else 0)
        for te, t in por_te.items():
            if t.codigo[4] not in "IR" or not te.startswith("TE1"):
                continue
            ret = t.codigo[4] == "R"
            o = t.de.rsplit(".", 1)[0]
            xa, xb_ = x_de(te, ret), (x_de(o, ret) if o.startswith("TE1") else x2 + 65 if not ret else None)
            if xb_ is not None:
                m = (xa + xb_) / 2
                corto = abs(xa - xb_) < 330
                tx((m, (yi + 42 if not ret else yr - 24)), t.codigo if corto else f"{t.codigo} · Ø{t.d} · {gn._n(t.metros)} m · {gn._n(t.l_h, 0)} l/h", 1.6)
        ult = next(t for t in g.tramos if t.a in ("VC2.A", "TEF1.00.A"))
        tx(((x2 + 65 + xs["V"]) / 2, yr - 24), ult.codigo, 1.6)
        # señal entre unidades
        out.extend(sp._trazos([T((180, 100)), T((180, 0)), T((x_ui + 60, 0)), T((x_ui + 60, 60))], "RG_CABLE"))
        borne("BC1.S", 180, 100, dy=16)
        borne("UI1.S", x_ui + 60, 60, dy=16)
        w = pz["WB1"]
        tx((600, 16), f"WB1 · {gn._n(w.medicion)} m, de BC1.S a UI1.S", 1.6, "RG_CABLE")
        return out
    falta = [(f[0], f[1], f[5]) for f in gn.filas_puertos(g) if not f[5].startswith("Conectado")]
    tablas = [("Puertos por conectar, fuera de este trabajo", ("Puerto", "Qué es", "Estado"), falta), ("Cálculo", gn.CAB_CALCULO, gn.filas_calculo(g)),
              ("Tramos", ("Tramo", "De", "A", "Tubo", "m"), [f[:5] for f in gn.filas_tramos(g)])]
    return sp._monta("Esquema de principio", pts, tablas, dibuja, info, preferida=0)


def _punto(out, q, capa):
    """Punto de una te."""
    out.append(P("poly", capa, [(q[0] + 0.9 * math.cos(i * math.pi / 6), q[1] + 0.9 * math.sin(i * math.pi / 6)) for i in range(12)], fill=True))


def laminas(g, vs, arquitectura, info=None) -> list:
    """[(nombre de archivo, lámina)] de todo lo de la bomba de calor."""
    return [("red_general", lamina_red(g, vs, arquitectura, info)), ("bomba_de_calor_detalle", lamina_detalle(g, vs, arquitectura, info)), ("esquema_de_principio", esquema(g, vs, info))]


# ------------------------------------------------------------------ DXF sobre el plano
def en_dxf(d, g, M, k: float) -> None:
    """Un bloque por tramo, equipo, válvula y cable, con sus datos en atributos."""
    capas = {c: d.capa("RG-BC1-" + n, col) for c, n, col in (("rojo", "IDA", 1), ("azul", "RETORNO", 5), ("naranja", "ACS", 30), ("azul_claro", "AGUA-FRIA", 4), ("verde", "CABLES", 3))}
    eq, va, ac = d.capa("RG-BC1-EQUIPOS", 6), d.capa("RG-BC1-VALVULERIA", 94), d.capa("RG-BC1-ACCESORIOS", 250)

    def comun(p):
        return [("CODIGO", p.codigo), ("QUE_ES", p.nombre), ("MODELO", p.datos.get("Modelo", "")), ("REFERENCIA", p.datos.get("Referencia", ""))]

    def fondo(capa, c, txt, alto):
        w, a = 0.36 * alto * len(txt) + 0.35 * alto, 0.8 * alto
        q = [(c[0] - w, c[1] - a), (c[0] + w, c[1] - a), (c[0] + w, c[1] + a), (c[0] - w, c[1] + a)]
        return d.solido(capa, q, 255) + d.poli(capa, [(p, 0.0) for p in q], True)
    ais = {}
    for p in g.de("aislante"):
        ais.setdefault(p.datos["Tramo"], []).append(p)
    for p in g.piezas:
        nombre = cod.cad(p.codigo)
        if p.clase in ("tuberia", "cable"):
            a, b, largo = _mayor(p)
            capa = capas[p.geo["color"]]
            es = p.clase == "tuberia"
            dato = p.datos
            v = M(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) if largo > 1500 else None
            v = (v[0], v[1] + 170 * k * (1 if p.geo["color"] == "azul" else -1)) if v and abs(a[1] - b[1]) < 1 else v
            eje = [(M(q[:2]), 0.0) for q in p.geo["eje"]]
            ents = d.poli(capa, eje, ancho=float(p.tipo.split("|")[1]) * k if es else 0.0) + (fondo(capa, v, p.codigo, 110 * k) if v else [])
            ats = comun(p) + [("DESDE", dato["Desde"]), ("HASTA", dato["Hasta"]), ("METROS", iv.fijo(p.medicion, 2))]
            if es:
                ats += [("TUBO", dato["Seccion"]), ("CAUDAL_L_H", dato["Caudal_l_h"]), ("VELOCIDAD_M_S", dato.get("Velocidad_ms", "-")), ("PERDIDA_KPA", dato.get("DP_tramo_kPa", "-")),
                        ("AISLANTE_MM", " y ".join(f"{x.datos['Grueso_mm']:.0f}" for x in ais.get(p.codigo, [])) or "-"), ("AISLAMIENTO", ", ".join(x.codigo for x in ais.get(p.codigo, [])) or "-")]
            d.bloque(nombre, eje[0][0], ents, capa, ats, 110 * k, v)
        elif p.clase in ("bomba", "interior"):
            q = p.geo["planta"]
            c = M(tuple(sum(x[i] for x in q) / 4 for i in (0, 1)))
            dentro = [x for x in g.piezas if x.incluida_en == p.codigo]
            d.bloque(nombre, c, d.poli(eq, [(M(x), 0.0) for x in q], True) + fondo(eq, c, p.codigo, 150 * k), eq, comun(p) + [
                ("ELECTRICA", p.datos["Electrica"]), ("DENTRO", ", ".join(x.codigo for x in dentro)), ("PUERTOS", ", ".join(x.codigo for x in p.puertos))], 150 * k, c)
        elif p.clase != "aislante" and not p.incluida_en:
            c = M(p.geo["planta"][0] if p.geo.get("planta") else _medio(p))
            peq = p.clase in ("codo", "adaptador")
            d.bloque(nombre, c, d.circulo(ac if peq else va, c, (20 if peq else 30) * k), ac if peq else va, comun(p) + [("TRAMO", p.datos.get("Tramo", ""))], 40 * k)


def tablas_dxf(g) -> list:
    """Las tablas que van junto al plano en el DXF."""
    return [("Red general, tramo a tramo", gn.CAB_TRAMOS, gn.filas_tramos(g)), ("Bomba de calor: cálculo", gn.CAB_CALCULO, gn.filas_calculo(g)),
            ("Equipos y valvulería", gn.CAB_EQUIPOS, gn.filas_equipos(g)), ("Puertos de la red general", gn.CAB_PUERTOS, gn.filas_puertos(g))]

