# SPDX-License-Identifier: GPL-3.0-or-later
"""DXF de planta de la red (ASCII, AC1009/R12: lo abren GstarCAD, AutoCAD, BricsCAD y LibreCAD).

Capas:
  RA_EJES        ejes de los tramos horizontales
  RA_CONDUCTOS   contorno en planta (ancho del conducto a cada lado del eje)
  RA_TERMINALES  símbolo de rejilla/difusor (cuadrado de 300 mm, criterio)
  RA_ETIQUETAS   textos (medida, caudal, velocidad; terminales; equipo)
  RA_FLECHAS     sentido del aire (asta y punta rellena, SOLID)
Las coordenadas se pasan por ``to_dxf`` (por defecto la identidad) para devolverlas al sistema
del plano de arquitectura de la planta (inversa de su colocación), y así se superpone con
«insertar como referencia» en el origen.
"""
from __future__ import annotations

import math
from typing import Callable, Iterable, List, Optional, Tuple

Pt = Tuple[float, float]
LAYERS = {"RA_EJES": 8, "RA_CONDUCTOS": 4, "RA_TERMINALES": 3, "RA_ETIQUETAS": 7, "RA_LEYENDA": 7,
          "RA_FLECHAS": 5}
SYMBOL_MM = 300.0


def _ent(kind: str, layer: str, pairs: List[Tuple[int, object]]) -> List[str]:
    out = ["0", kind, "8", layer]
    for code, val in pairs:
        out += [str(code), f"{val:.3f}" if isinstance(val, float) else str(val)]
    return out


def _line(layer, p, q):
    return _ent("LINE", layer, [(10, float(p[0])), (20, float(p[1])), (30, 0.0),
                                (11, float(q[0])), (21, float(q[1])), (31, 0.0)])


def _text(layer, p, h, text, ang):
    # justificación centro-medio (72=1, 73=2) con punto de alineación en 11/21
    return _ent("TEXT", layer, [(10, float(p[0])), (20, float(p[1])), (30, 0.0), (40, float(h)),
                                (1, text), (50, float(ang)), (72, 1), (11, float(p[0])),
                                (21, float(p[1])), (31, 0.0), (73, 2)])


def _solid(layer, pts):
    """Triángulo relleno (SOLID de R12: el cuarto punto repite el tercero)."""
    a, b, c = pts
    return _ent("SOLID", layer, [(10, float(a[0])), (20, float(a[1])), (30, 0.0), (11, float(b[0])),
                                 (21, float(b[1])), (31, 0.0), (12, float(c[0])), (22, float(c[1])), (32, 0.0),
                                 (13, float(c[0])), (23, float(c[1])), (33, 0.0)])


def _ascii(s: str) -> str:
    """Texto en ANSI 1252 (ñ, tildes, ³ y · existen); Ø, ° y ± a los códigos de AutoCAD (fuentes SHX)."""
    rep = {"Ø": "%%c", "°": "%%d", "±": "%%p", "→": "->"}
    for k, v in rep.items():
        s = s.replace(k, v)
    return s


def _table(x0: float, y0: float, h: float, tables) -> List[str]:
    """Leyenda: tablas apiladas hacia abajo desde (x0, y0) (esquina superior izquierda), sin girar."""
    ents: List[str] = []
    y = y0
    cw = 0.7 * h                                  # holgado: el ancho real depende de la fuente
    for title, head, rows in tables:
        widths = [max(len(str(r[k])) for r in [head] + rows) * cw + 2 * h for k in range(len(head))]
        total = sum(widths)
        ents += _ent("TEXT", "RA_LEYENDA", [(10, x0), (20, y - h * 1.6), (30, 0.0), (40, h * 1.3),
                                            (1, _ascii(title.upper()))])
        y -= h * 2.6
        for k, row in enumerate([head] + rows):
            x = x0
            ents += _line("RA_LEYENDA", (x0, y), (x0 + total, y))
            for w, cell in zip(widths, row):
                ents += _ent("TEXT", "RA_LEYENDA", [(10, x + h * 0.5), (20, y - h * 1.4), (30, 0.0),
                                                    (40, h), (1, _ascii(str(cell)))])
                x += w
            y -= h * 2.0
        ents += _line("RA_LEYENDA", (x0, y), (x0 + total, y))
        x = x0
        for w in [0.0] + widths:                     # verticales
            x += w
            ents += _line("RA_LEYENDA", (x, y), (x, y + h * 2.0 * (len(rows) + 1)))
        y -= h * 2.0
    return ents


def write(path: str, items: Iterable, to_dxf: Optional[Callable[[Pt], Pt]] = None,
          scale: float = 1.0, angle_deg: float = 0.0, legend=None, extras=None, notes=None) -> str:
    """Escribe el DXF de las etiquetas (``labels.Label``) con ejes, contornos y símbolos.

    ``scale`` y ``angle_deg`` son los de la colocación de la planta: los tamaños se dividen por la
    escala y los ángulos se giran al revés, para que en el plano original casen.
    """
    T = to_dxf or (lambda p: p)
    items = list(items)
    extras = list(extras or [])
    notes = list(notes or [])
    ents: List[str] = []
    layers = dict(LAYERS)
    if notes:                                          # textos libres y cotas (core/annot)
        from . import annot
        layers.update(annot.LAYERS)
        hm = items[0].height if items else 150.0       # altura de texto en mm de modelo
        for n in notes:
            lns, txs = annot.geometry(n, hm)
            for a, b in lns:
                ents += _line(n.layer, T(a), T(b))
            for q, txt, hh, ang in txs:
                if txt:
                    ents += _text(n.layer, T(q), hh / (scale or 1.0), _ascii(txt), ang - angle_deg)
    if extras:                                         # garaje, estructura, detección, cuadros… (core/plan_extras)
        from . import plan_extras as px
        layers.update(px.layers_used(extras))
        legend = list(legend or []) + px.legend(extras)
        h0 = (items[0].height if items else 150.0) / (scale or 1.0)
        for e in extras:
            for poly in e.polys:
                pts = [T(q) for q in poly]
                for i in range(len(pts) - (0 if e.closed else 1)):
                    ents += _line(e.layer, pts[i], pts[(i + 1) % len(pts)])
            if e.mark and e.at is not None:
                c = T(e.at)
                off = px.SYMBOL / (scale or 1.0)
                ents += _text(e.layer, (c[0], c[1] + off + h0), h0, _ascii(e.mark), 0.0)
    if legend:
        from .labels import bbox
        x0, y0, x1, y1 = bbox(items) if items else (0.0, 0.0, 0.0, 0.0)
        if extras:
            xs = [q[0] for e in extras for poly in e.polys for q in poly]
            ys = [q[1] for e in extras for poly in e.polys for q in poly]
            if xs:
                x1, y1 = max([x1] + xs) if items else max(xs), max([y1] + ys) if items else max(ys)
        h0 = (items[0].height if items else 150.0) / (scale or 1.0)
        corner = T((x1 + 2000.0, y1))                   # a la derecha de la red (en el plano)
        ents += _table(corner[0], corner[1], h0, legend)
    for it in items:
        ang = it.angle - angle_deg
        h = it.height / (scale or 1.0)
        if it.kind == "flecha":
            if not getattr(it, "hidden", False):
                from .labels import arrow_shape
                (p0, p1), tri = arrow_shape(it)
                ents += _line("RA_FLECHAS", T(p0), T(p1))
                ents += _solid("RA_FLECHAS", [T(q) for q in tri])
            continue
        if it.axis is not None:
            a, b = T(it.axis[0]), T(it.axis[1])
            ents += _line("RA_EJES", a, b)
            dx, dy = b[0] - a[0], b[1] - a[1]
            n = math.hypot(dx, dy) or 1.0
            w = it.width / (scale or 1.0) / 2
            ox, oy = -dy / n * w, dx / n * w
            ents += _line("RA_CONDUCTOS", (a[0] + ox, a[1] + oy), (b[0] + ox, b[1] + oy))
            ents += _line("RA_CONDUCTOS", (a[0] - ox, a[1] - oy), (b[0] - ox, b[1] - oy))
        if it.kind == "terminal":
            # el símbolo va en el nudo: la etiqueta está desplazada
            gap = SYMBOL_MM / 2 / (scale or 1.0)
            c = T(it.node_xy) if getattr(it, "node_xy", None) else None
            if c is not None:
                pts = [(c[0] - gap, c[1] - gap), (c[0] + gap, c[1] - gap), (c[0] + gap, c[1] + gap),
                       (c[0] - gap, c[1] + gap)]
                for i in range(4):
                    ents += _line("RA_TERMINALES", pts[i], pts[(i + 1) % 4])
                ents += _line("RA_TERMINALES", pts[0], pts[2])
                ents += _line("RA_TERMINALES", pts[1], pts[3])
        if getattr(it, "hidden", False) or not it.text:   # ocultada a mano o sin rótulo: el conducto sí
            continue
        lines = it.text.split("\n")
        c = T((it.x, it.y))
        nx, ny = -math.sin(math.radians(ang)), math.cos(math.radians(ang))
        step = h * 1.5
        for k, ln in enumerate(lines):                 # apiladas y centradas en el punto
            o = ((len(lines) - 1) / 2 - k) * step
            ents += _text("RA_ETIQUETAS", (c[0] + nx * o, c[1] + ny * o), h, _ascii(ln), ang)
    head = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$DWGCODEPAGE", "3", "ANSI_1252",
            "9", "$INSUNITS", "70", "4",
            "0", "ENDSEC",
            "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", str(len(layers))]
    for name, color in layers.items():
        head += ["0", "LAYER", "2", name, "70", "0", "62", str(color), "6", "CONTINUOUS"]
    head += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    tail = ["0", "ENDSEC", "0", "EOF"]
    with open(path, "w", encoding="cp1252", errors="replace", newline="\r\n") as fh:
        fh.write("\n".join(head + ents + tail) + "\n")
    return path
