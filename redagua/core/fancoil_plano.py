# SPDX-License-Identifier: GPL-3.0-or-later
"""Planos de los fancoils: planta con su red, sus desagües y sus mandos, esquema de principio y bloques del DXF. Sin FreeCAD ni Qt.

Todo sale de ``core/fancoil.py``: los mismos códigos, metros y diámetros que la medición, el BC3, la memoria y el IFC.
"""
from __future__ import annotations

import math
import textwrap
from typing import List

from redaire.core import sheet

from . import fancoil as fn
from . import generador_plano as gp
from . import suelo_codigo as cod
from . import suelo_inventario as iv
from . import suelo_plano as sp

P = sheet.Prim
CAPA = {"azul_claro": "RF_IDA", "azul": "RF_RETORNO", "verde": "RF_MANDO"}
CAPAS = {"RF_IDA": 4, "RF_RETORNO": 5, "RF_MANDO": 3, "RF_DESAGUE": 94, "RF_FANCOIL": 6, "RF_VALVULAS": 30}
sp.CAPAS.update(CAPAS)


def _centro(p):
    q = p.geo["planta"]
    return tuple(sum(x[i] for x in q) / len(q) for i in (0, 1))


def _capa(p):
    return "RF_DESAGUE" if p.clase == "desague" else CAPA[p.geo["color"]]


def en_planta(x, T) -> List[P]:
    """Fancoils, tubos, desagües y mandos, con sus códigos sin pisarse."""
    out: List[P] = []
    for p in x.piezas:
        if p.clase in ("tuberia", "cable", "desague"):
            q = [T(e[:2]) for e in p.geo["eje"]]
            if p.clase == "cable":
                out += sp._trazos(q, _capa(p))
            else:
                out += [sp._tira(a, b, 0.7 if p.clase == "tuberia" else 1.1, _capa(p)) for a, b in zip(q, q[1:]) if math.dist(a, b) > 1e-6]
    encima: list = []
    for u in x.calculo["us"]:
        p = x.pieza(u["c"])
        q = [T(a) for a in p.geo["planta"]]
        out += [P("poly", "RG_FONDO", q, fill=True), P("poly", "RF_FANCOIL", q)]
    for p in x.de("valvula_cambio"):
        q = T(_centro(p))
        circ = [(q[0] + 1.2 * math.cos(i * math.pi / 8), q[1] + 1.2 * math.sin(i * math.pi / 8)) for i in range(16)]
        out += [P("poly", "RG_FONDO", circ, fill=True), P("poly", "RF_VALVULAS", circ)]
        encima.append(sp._donde_quepa([sp._placa((q[0] + dx, q[1] + dy), p.codigo, 2.5, "RF_VALVULAS") for dx, dy in ((6, 0), (-6, 0), (0, 5), (0, -5), (8, 5), (8, -5))], encima))
    for u in x.calculo["us"]:                            # el rótulo, hacia el centro de la sala
        p = x.pieza(u["c"])
        a, b = (T(k) for k in (_centro(p), (sum(k[0] for k in u["z"].contorno) / len(u["z"].contorno), sum(k[1] for k in u["z"].contorno) / len(u["z"].contorno))))
        txt = f"{u['c']} · {u['m']['modelo']}"
        w = 0.32 * 2.5 * len(txt) + 1.5
        s = 1 if b[0] > a[0] else -1
        q = [T(k) for k in p.geo["planta"]]
        mx = max(abs(k[0] - a[0]) for k in q)
        encima.append(sp._donde_quepa([sp._placa((a[0] + s * (mx + w + e), a[1] + d), txt, 2.5, "RF_FANCOIL") for e in (0, 2, 5) for d in (0, 5, -5, 9, -9)], encima))
        t = x.pieza(f"TF{u['n']}")
        c = T(_centro(t))
        circ = [(c[0] + 1.0 * math.cos(i * math.pi / 8), c[1] + 1.0 * math.sin(i * math.pi / 8)) for i in range(16)]
        out += [P("poly", "RF_MANDO", circ, fill=True)]
        encima.append(sp._donde_quepa([sp._placa((c[0] + dx, c[1] + dy), t.codigo, 2.0, "RF_MANDO") for dx, dy in ((s * 5, 3), (s * 5, -3), (s * 5, 6), (s * 5, -6), (s * 9, 0), (-s * 5, 4))], encima))
        d = x.pieza(f"DF{u['n']}")
        c = T(d.geo["eje"][-1][:2])
        encima.append(sp._donde_quepa([sp._placa((c[0] + dx, c[1] + dy), d.codigo, 2.0, "RF_DESAGUE") for dx, dy in ((-s * 6, 0), (-s * 6, 4), (-s * 6, -4), (0, 5), (0, -5), (-s * 10, 0))], encima))
    for p in sorted(x.de("tuberia"), key=lambda p: -gp._mayor(p)[2]):
        a, b, largo = gp._mayor(p)
        if largo < 700:
            continue
        a, b = T(a), T(b)
        horizontal = abs(a[0] - b[0]) >= abs(a[1] - b[1])
        ops = []
        for f in (0.5, 0.35, 0.65, 0.2, 0.8):
            m = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            ops += [(m[0], m[1] + e) if horizontal else (m[0] + e * 2.4, m[1]) for e in ((-3.2, 3.2, -6.5, 6.5) if p.codigo[4] == "I" else (3.2, -3.2, 6.5, -6.5))]
        pl = [sp._placa(o, f"{p.codigo} Ø{p.tipo.split('|')[1]}", 2.0, _capa(p)) for o in ops]
        libre = [o for o in pl if not any(sp._choca(o, e) for e in encima)]
        if libre:                                        # el que no cabe está en la tabla y en el esquema
            encima.append(libre[0])
    return out + [p for e in encima for p in e]


def _notas(x, ancho=62) -> tuple:
    filas = []
    for i, t in enumerate(x.avisos, 1):
        filas += [(str(i) if k == 0 else "", q) for k, q in enumerate(textwrap.wrap(t, ancho))]
    return ("Notas", ("Nº", "Nota"), filas)


def lamina(x, g, vs, arquitectura, info=None) -> sheet.Sheet:
    """Planta de los fancoils y su red."""
    pts = sp._puntos(arquitectura, vs) + [q for c in ("BC1", "UI1") for q in g.pieza(c).geo["planta"]]
    tablas = [("Fancoils", fn.CAB_FANCOILS, fn.filas_fancoils(x)), ("Red de agua fría, tramo a tramo", fn.CAB_TRAMOS, fn.filas_tramos(x)), ("Cálculo", fn.CAB_CALCULO, fn.filas_calculo(x)), _notas(x)]

    def dibuja(T, esc):
        uni = []
        for c in ("BC1", "UI1"):
            q = [T(k) for k in g.pieza(c).geo["planta"]]
            uni += sp._placa((sum(k[0] for k in q) / 4, sum(k[1] for k in q) / 4), c, 2.5, "RG_EQUIPOS")
        comun = [sp._tira(T(a[:2]), T(b[:2]), 0.7, "RG_ROTULOS") for t in g.de("tuberia") if t.codigo in {k.codigo for k in g.tramos if k.corte}
                 for a, b in zip(t.geo["eje"], t.geo["eje"][1:]) if math.dist(a[:2], b[:2]) > 1]
        return sp._arquitectura(arquitectura, T, []) + comun + gp._equipos(g, T) + uni + en_planta(x, T)
    return sp._monta("Fancoils para refrescar", pts, tablas, dibuja, info)


def esquema(x, g, info=None) -> sheet.Sheet:
    """Esquema de principio en verano, sin escala: de la máquina a cada fancoil, con todos los códigos, en el formato más pequeño en que se lee bien."""
    tam = 4.5                                            # con la escala de 50 que se pide abajo, 11 unidades del esquema por mm de papel
    c, us = x.calculo, x.calculo["us"]
    paso = 330
    tr = {t.codigo: t for t in x.tramos}
    orden = [k["c"] for k in sorted(us, key=lambda u: len([t for t in x.tramos if t.codigo[4] == "I" and u["c"] in t.circula.split(", ")]))]
    x0, yi, yr = 760, 700, 560
    sitio = {k: x0 + 200 + i * paso for i, k in enumerate(orden)}
    ancho = max(sitio.values()) + 260
    pts = [(-180 * tam, -120 * tam), (ancho * tam, 900 * tam)]

    def dibuja(T0, esc):
        out: List[P] = []

        def T(p):
            return T0((p[0] * tam, p[1] * tam))

        def li(capa, *q, g_=0.6):
            q = [T(p) for p in q]
            out.extend(sp._tira(a, b, g_, capa) for a, b in zip(q, q[1:]) if math.dist(a, b) > 1e-6)

        def tx(p, s, h=2.0, capa="RG_ROTULOS", al="c", ang=0.0):
            out.append(P("text", capa, [T(p)], s, h, ang, al))

        def caja(a0, b0, a1, b1, capa="RF_FANCOIL"):
            q = [T(p) for p in ((a0, b0), (a1, b0), (a1, b1), (a0, b1))]
            out.extend([P("poly", "RG_FONDO", q, fill=True), P("poly", capa, q)])

        def valvula(c_, a, b, vert=False, capa="RF_VALVULAS", dx=0, dy=26, al="c"):
            q = [(-20, -12), (-20, 12), (20, -12), (20, 12)]
            q = [T((a + (v if vert else u), b + (u if vert else v))) for u, v in q]
            out.extend([P("poly", "RG_FONDO", q, fill=True), P("poly", capa, q)])
            tx((a + dx, b + dy), c_, 1.7, capa, al)

        def dato(cod_, a, b, al="c", ang=0.0):
            t = tr[cod_]
            tx((a, b), f"{cod_} · Ø{t.d} · {fn._n(t.metros)} m · {fn._n(t.l_h, 0)} l/h", 1.6, al=al, ang=ang)
        tx((ancho / 2, 870), "Esquema de principio de los fancoils, en verano", 3.5)
        caja(-140, 500, 180, 780, "RG_EQUIPOS")
        tx((20, 740), "BC1 + UI1", 2.4, "RG_EQUIPOS")
        fr = c["frio"]
        tx((20, 660), c["maquina"], 1.7)
        tx((20, 635), f"{fn._n(fr['kW'])} kW en frío, modo {fr['modo']}" if fr and fr["modo"] else "Frío: no llega" if fr else "Frío: PENDIENTE", 1.5)
        li("RF_IDA", (180, yi), (sitio[orden[-1]], yi))
        li("RF_RETORNO", (180, yr), (sitio[orden[-1]] + 90, yr))
        valvula("VC1", 250, yi)
        valvula("VC2", 250, yr)
        li("RG_RED_IDA", (400, yi), (400, 820), g_=0.4)
        tx((412, 812), "VF1.B: al suelo radiante, en invierno", 1.6, al="l")
        li("RG_RED_RETORNO", (470, yr), (470, 440), g_=0.4)
        tx((482, 448), "TEF1.00.A: retorno del suelo", 1.6, al="l")
        caja(375, yi - 25, 425, yi + 25, "RF_VALVULAS")
        tx((400, yi), "VF1", 1.7, "RF_VALVULAS")
        tx((400, yi - 42), "con ACF1", 1.5)
        gp._punto(out, T((470, yr)), "RF_RETORNO")
        tx((470, yr + 20), "TEF1.00", 1.6)
        dato("CF1.I01", 640, yi + 20)
        dato("CF1.R01", 660, yr - 20)
        for i, k in enumerate(orden):
            u = next(u for u in us if u["c"] == k)
            a, n, ult = sitio[k], u["n"], i == len(orden) - 1
            ti = next(t for t in x.tramos if t.a == f"LFI{n}.A")
            tr_ = next(t for t in x.tramos if t.de == f"LFR{n}.B")
            li("RF_IDA", (a, yi), (a, 260))
            li("RF_RETORNO", (a + 90, yr), (a + 90, 260))
            if not ult:
                for t, xx, yy, capa in ((ti.de, a, yi, "RF_IDA"), (tr_.a, a + 90, yr, "RF_RETORNO")):
                    gp._punto(out, T((xx, yy)), capa)
                    tx((xx, yy + 20), t.rsplit(".", 1)[0], 1.5)
                for s, yy, dy, base in (("I", yi, 20, 0), ("R", yr, -20, 90)):
                    s_ = f"CF1.{s}{i + 2:02d}"
                    if s_ in tr and i + 1 < len(orden) - 1:
                        tx((a + base + paso / 2, yy + dy), f"{s_} · Ø{tr[s_].d} · {fn._n(tr[s_].metros)} m", 1.5)
            for t, xx in ((ti, a - 14), (tr_, a + 104)):
                tx((xx, 430), f"{t.codigo} · Ø{t.d} · {fn._n(t.metros)} m", 1.6, ang=90.0)
            valvula(f"LFI{n}", a, 285, True, dx=-20, dy=0, al="r")
            valvula(f"LFR{n}", a + 90, 285, True, dx=20, dy=0, al="l")
            for xx, c_, al in ((a, f"PFI{n}", -1), (a + 90, f"PFR{n}", 1)):
                li("RF_VALVULAS", (xx, 320), (xx + al * 16, 320), g_=0.3)
                tx((xx + al * 20, 320), c_, 1.5, "RF_VALVULAS", "r" if al < 0 else "l")
            caja(a - 95, 60, a + 185, 260)
            tx((a + 45, 232), k, 2.6, "RF_FANCOIL")
            tx((a + 45, 205), u["q"].sala, 1.8)
            tx((a + 45, 180), x.pieza(k).datos["Referencia"], 1.5)
            tx((a + 45, 155), f"{fn._n(u['total_W'], 0)} W · {fn._n(u['l_h'], 0)} l/h · {fn._n(u['dp_kPa'])} kPa", 1.5)
            tx((a + 45, 130), f"MF{n}: tres vías, " + ("incluida" if x.pieza(f"MF{n}").incluida_en else "en su kit"), 1.5)
            li("RF_DESAGUE", (a, 60), (a, -20), g_=0.5)
            tx((a - 8, 20), f"DF{n}", 1.6, "RF_DESAGUE", "r")
            tx((a, -38), u["st"].desagua and "a " + u["st"].desagua or "PENDIENTE", 1.5, "RF_DESAGUE")
            out.extend(sp._trazos([T((a + 120, 60)), T((a + 120, 5))], "RF_MANDO"))
            tx((a + 128, 34), f"WF{n}", 1.5, "RF_MANDO", "l")
            caja(a + 85, -25, a + 155, 5, "RF_MANDO")
            tx((a + 120, -10), f"TF{n}", 1.6, "RF_MANDO")
        return out
    falta = [(f[0], f[1], f[5]) for f in fn.filas_puertos(x) if not f[5].startswith("Conectado")]
    tablas = [("Puertos por conectar, fuera de este trabajo", ("Puerto", "Qué es", "Estado"), falta)]
    return sp._monta("Esquema de los fancoils", pts, tablas, dibuja, {**(info or {}), "escala": "Sin escala"}, preferida=50)


def laminas(x, g, vs, arquitectura, info=None) -> list:
    """[(nombre de archivo, lámina)]"""
    return [("fancoils", lamina(x, g, vs, arquitectura, info)), ("esquema_de_fancoils", esquema(x, g, info))]


# ------------------------------------------------------------------ DXF sobre el plano
def en_dxf(d, x, M, k: float) -> None:
    """Un bloque por fancoil, tramo, desagüe, mando, cable y válvula, con sus datos en atributos."""
    c_ = {n: d.capa("RG-CF1-" + n, col) for n, col in (("FANCOILS", 6), ("IDA", 4), ("RETORNO", 5), ("CONDENSADOS", 94), ("MANDOS", 3), ("VALVULERIA", 30), ("ACCESORIOS", 250))}

    def comun(p):
        return [("CODIGO", p.codigo), ("QUE_ES", p.nombre), ("SALA", p.sala or "Todas"), ("MODELO", str(p.datos.get("Modelo", ""))), ("REFERENCIA", str(p.datos.get("Referencia", "")))]

    def fondo(capa, c, txt, alto):
        w, a = 0.36 * alto * len(txt) + 0.35 * alto, 0.8 * alto
        q = [(c[0] - w, c[1] - a), (c[0] + w, c[1] - a), (c[0] + w, c[1] + a), (c[0] - w, c[1] + a)]
        return d.solido(capa, q, 255) + d.poli(capa, [(p, 0.0) for p in q], True)
    ais = {p.datos["Tramo"]: p for p in x.de("aislante")}
    for p in x.piezas:
        nombre, dt = cod.cad(p.codigo), p.datos
        if p.clase in ("tuberia", "cable", "desague"):
            a, b, largo = gp._mayor(p)
            capa = c_[{"cable": "MANDOS", "desague": "CONDENSADOS"}.get(p.clase) or ("IDA" if p.codigo[4] == "I" else "RETORNO")]
            eje = [(M(q[:2]), 0.0) for q in p.geo["eje"]]
            v = M(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) if largo > 1500 and p.clase == "tuberia" else None
            ancho = 0.0 if p.clase == "cable" else float(p.tipo.split("|")[1]) * k
            ats = comun(p) + [("METROS", iv.fijo(p.medicion, 2))]
            if p.clase == "tuberia":
                ats += [("DESDE", dt["Desde"]), ("HASTA", dt["Hasta"]), ("TUBO", dt["Seccion"]), ("CAUDAL_L_H", dt["Caudal_l_h"]), ("VELOCIDAD_M_S", dt["Velocidad_ms"]), ("PERDIDA_KPA", dt["DP_tramo_kPa"]),
                        ("SIRVE_A", dt["Da_servicio_a"]), ("AISLAMIENTO", ais[p.codigo].codigo), ("AISLANTE_MM", f"{ais[p.codigo].datos['Grueso_mm']:.0f}")]
            elif p.clase == "desague":
                ats += [("VIERTE_EN", dt["Vierte_en"]), ("AGUA_L_H", dt["Condensado_l_h"])]
            d.bloque(nombre, eje[0][0], d.poli(capa, eje, ancho=ancho) + (fondo(capa, v, p.codigo, 100 * k) if v else []), capa, ats, 100 * k, v)
        elif p.clase == "fancoil":
            q = p.geo["planta"]
            c = M(_centro(p))
            d.bloque(nombre, c, d.poli(c_["FANCOILS"], [(M(e), 0.0) for e in q], True) + fondo(c_["FANCOILS"], c, p.codigo, 130 * k), c_["FANCOILS"], comun(p) + [
                ("CARGA_W", dt["Carga_total_W"]), ("POTENCIA_W", dt["Potencia_total_W"]), ("SENSIBLE_W", dt["Potencia_sensible_W"]), ("CAUDAL_L_H", dt["Caudal_l_h"]), ("PERDIDA_KPA", dt["DP_bateria_kPa"]),
                ("PUERTOS", ", ".join(e.codigo for e in p.puertos))], 130 * k, c)
        elif p.clase != "aislante" and not p.incluida_en:
            c = M(_centro(p) if p.geo.get("planta") else gp._medio(p))
            capa = c_["MANDOS" if p.clase == "mando" else "ACCESORIOS" if p.clase in ("codo", "te", "adaptador") else "VALVULERIA"]
            d.bloque(nombre, c, d.circulo(capa, c, (40 if p.clase == "mando" else 20) * k), capa, comun(p) + [("TRAMO", str(dt.get("Tramo", "")))], 40 * k)


def tablas_dxf(x) -> list:
    """Las tablas que van junto al plano en el DXF."""
    return [("Fancoils", fn.CAB_FANCOILS, fn.filas_fancoils(x)), ("Fancoils: tramo a tramo", fn.CAB_TRAMOS, fn.filas_tramos(x)), ("Fancoils: cálculo", fn.CAB_CALCULO, fn.filas_calculo(x))]
