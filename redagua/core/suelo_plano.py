# SPDX-License-Identifier: GPL-3.0-or-later
"""Planos del suelo radiante: lámina con cajetín (PDF y DXF) y DXF sobre el plano de arquitectura. Sin FreeCAD ni Qt.

El plano queda limpio: ida en rojo, retorno en azul, cada circuito con su número y nada más. Los datos van en la tabla.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from redaire.core import dxf_out, pdf_out, sheet

from . import suelo_calculo as calc
from . import suelo_medicion as med

Pt = Tuple[float, float]
CAPAS = {"RG_IDA": 1, "RG_RETORNO": 5, "RG_COLECTOR": 6, "RG_MUEBLES": 9, "RG_FONDO": 9, "RG_ROTULOS": 7}
TABLA = ("Nº", "Sala", "Paso mm", "Tubo m", "W", "l/h", "mbar", "Ajuste mbar")


@dataclass
class Dibujo:
    """Lo que se dibuja de un colector (mm de modelo)."""
    nombre: str
    colector: List[Pt]                                   # su rectángulo en planta
    circuitos: List[dict]                                # numero, sala, partes (tramos de tz.curvado), centro
    muebles: List[List[Pt]]
    resultado: calc.Resultado
    rollos: Sequence[med.Rollo] = field(default_factory=list)


def _tabla(d: Dibujo) -> tuple:
    r, filas = d.resultado, []
    for x, c in zip(d.circuitos, d.resultado.circuitos):
        paso = f"{c.paso_mm:.0f}" + (f"/{c.paso_fachada_mm:.0f}" if c.area_fachada_m2 and c.paso_fachada_mm else "")
        filas.append((f"C{x['numero']}", x["sala"], paso, f"{c.longitud_m:.0f}", f"{c.q * c.area_m2:.0f}",
                      f"{calc.caudal_l_h(r, c):.0f}", f"{c.dp_mbar:.0f}", f"{c.ajuste_mbar:.0f}"))
    total = sum(calc.caudal_l_h(r, c) for c in r.circuitos)
    return (f"{d.nombre}: {r.impulsion:.1f} °C, {total:.0f} l/h, {r.dp_mbar:.0f} mbar", TABLA, filas)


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


def lamina(ds: Sequence[Dibujo], arquitectura: Sequence[Sequence[Pt]], info: Optional[Dict[str, str]] = None,
           notas: Sequence[str] = (), th: float = 2.5) -> sheet.Sheet:
    """Lámina de una planta, a la escala y el formato en que quepa. ``arquitectura``: polilíneas ya en mm de modelo."""
    tablas = [_tabla(d) for d in ds]
    tablas += [(f"Rollos · {d.nombre}", ("Rollo", "Circuitos", "Sobra m"),
                [(f"{i}: {r.largo_m:.0f} m", ", ".join(n.split(" ")[0] for n, _ in r.cortes), f"{r.sobrante_m:.0f}")
                 for i, r in enumerate(d.rollos, 1)]) for d in ds if d.rollos]
    if notas:
        tablas.append(("Notas", ("Nº", "Nota"), [(str(i), n) for i, n in enumerate(notas, 1)]))
    lwh = sheet.legend_size(tablas, th)
    pts = [p for pl in arquitectura for p in pl] or [q for d in ds for q in d.colector]
    gb = (min(p[0] for p in pts) - 300, min(p[1] for p in pts) - 300, max(p[0] for p in pts) + 300, max(p[1] for p in pts) + 300)
    papel, esc = sheet.choose(gb, lwh, c={**sheet.DEFAULT, "escala_max_preferida": 50})
    W, H = sheet.PAPERS[papel]
    x0, y0, vw, vh = sheet.viewport(papel, lwh)
    ox, oy = x0 + (vw - (gb[2] - gb[0]) / esc) / 2, y0 + (vh - (gb[3] - gb[1]) / esc) / 2

    def T(p):
        return (ox + (p[0] - gb[0]) / esc, oy + (p[1] - gb[1]) / esc)
    P, out = sheet.Prim, list(sheet.frame_prims(W, H))
    for d in ds:
        out += [P("poly", "RG_MUEBLES", [T(p) for p in m], fill=True) for m in d.muebles]
    for pl in arquitectura:
        out += [P("line", "RA_ARQ", [T(a), T(b)]) for a, b in zip(pl, pl[1:])]
    for d in ds:
        for c in d.circuitos:
            for i, tramos in enumerate(c["partes"]):
                capa = "RG_IDA" if i < 2 else "RG_RETORNO"
                for tr in tramos:
                    q = [T(p) for p in _partido(tr)]
                    out += [P("line", capa, [a, b]) for a, b in zip(q, q[1:])]
        out.append(P("poly", "RG_COLECTOR", [T(p) for p in d.colector], fill=True))
        for c in d.circuitos:
            x, y = T(c["centro"])
            w = 1.3 + 1.0 * len(f"C{c['numero']}") * 1.2
            r = [(x - w, y - 2.4), (x + w, y - 2.4), (x + w, y + 2.4), (x - w, y + 2.4)]
            out += [P("poly", "RG_FONDO", r, fill=True), P("poly", "RG_ROTULOS", r),
                    P("text", "RG_ROTULOS", [(x, y)], f"C{c['numero']}", 3.0)]
    out += sheet.legend_prims(W - sheet.MARGIN - sheet.GAP - max(sheet.TITLE_W, lwh[0]), H - sheet.MARGIN - sheet.GAP, th, tablas)
    datos = {"plano": "Suelo radiante", "programa": "RedAgua (RedIFC)", "escala": f"1:{esc}", **(info or {})}
    return sheet.Sheet(papel, W, H, esc, out + sheet.title_prims(W, datos), datos)


def escribe_lamina(h: sheet.Sheet, sin_extension: str) -> List[str]:
    """La lámina en PDF y en DXF."""
    return [pdf_out.write(h, sin_extension + ".pdf"), sheet.write_dxf(h, sin_extension + "_lamina.dxf", CAPAS)]


def escribe_dxf(ds: Sequence[Dibujo], ruta: str, al_plano: Callable[[Pt], Pt] = lambda p: p) -> str:
    """DXF en las coordenadas del plano de arquitectura, para ponerlo encima como referencia: tubos con sus arcos de verdad,
    colector, muebles, números y tabla."""
    ents: List[str] = []

    def linea(capa, pts, cerrada=False):
        q = [al_plano(p) for p in pts]
        for a, b in zip(q, q[1:] + (q[:1] if cerrada else [])):
            ents.extend(dxf_out._line(capa, a, b))
    for d in ds:
        for m in d.muebles:
            linea("RG_MUEBLES", m, True)
        linea("RG_COLECTOR", d.colector, True)
        for c in d.circuitos:
            for i, tramos in enumerate(c["partes"]):
                capa = "RG_IDA" if i < 2 else "RG_RETORNO"
                for tr in tramos:
                    if tr.radio and abs(tr.eje[2]) > 0.9:
                        o, a, b = (al_plano(x[:2]) for x in (tr.centro, tr.a, tr.b))
                        if tr.eje[2] < 0:
                            a, b = b, a                  # ARC va siempre en antihorario
                        ang = [math.degrees(math.atan2(q[1] - o[1], q[0] - o[0])) % 360 for q in (a, b)]
                        ents.extend(dxf_out._ent("ARC", capa, [(10, float(o[0])), (20, float(o[1])), (30, 0.0), (40, math.dist(o, a)),
                                                               (50, ang[0]), (51, ang[1])]))
                    else:
                        linea(capa, _partido(tr))
            ents.extend(dxf_out._text("RG_ROTULOS", al_plano(c["centro"]), 200.0, f"C{c['numero']}", 0.0))
    todos = [al_plano(p[:2]) for d in ds for c in d.circuitos for q in c["partes"] for tr in q for p in (tr.a, tr.b)]
    if todos:
        ents.extend(dxf_out._table(max(p[0] for p in todos) + 1500.0, max(p[1] for p in todos), 120.0, [_tabla(d) for d in ds]))
    capas = {**{k: v for k, v in CAPAS.items() if k != "RG_FONDO"}, "RA_LEYENDA": 7}
    cab = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$DWGCODEPAGE", "3", "ANSI_1252", "9", "$INSUNITS",
           "70", "4", "0", "ENDSEC", "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", str(len(capas))]
    for n, color in capas.items():
        cab += ["0", "LAYER", "2", n, "70", "0", "62", str(color), "6", "CONTINUOUS"]
    cab += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    with open(ruta, "w", encoding="cp1252", errors="replace", newline="\r\n") as fh:
        fh.write("\n".join(cab + ents + ["0", "ENDSEC", "0", "EOF"]) + "\n")
    return ruta
