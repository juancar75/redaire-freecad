# SPDX-License-Identifier: GPL-3.0-or-later
"""Lámina de plano con cajetín: la planta de la red a escala, su leyenda y el cajetín, en mm de papel.

Sin FreeCAD. Parte de las etiquetas de ``labels.py`` (ejes, contornos, rejillas, textos y flechas) y,
si la hay, de la plantilla de arquitectura de la planta (polilíneas de ``dxf.py`` ya colocadas en el
modelo). Da primitivas en mm de papel (:class:`Prim`) que escriben ``write_dxf`` (DXF R12 a escala
1:1 de papel) y ``pdf_out.write`` (PDF vectorial).

Criterios (de dibujo, configurables en ``lamina`` de la configuración):

* Formatos UNE-EN ISO 5457: A3 420x297, A2 594x420, A1 841x594, A0 1189x841. Margen de 20 mm a la
  izquierda (encuadernar) y 10 mm en el resto.
* Cajetín de 180 mm de ancho (UNE-EN ISO 7200) abajo a la derecha, con la firma alineada a la derecha.
* Escalas normalizadas 1:20 ... 1:500 (UNE-EN ISO 5455). «auto»: el formato más pequeño en el que la
  red cabe a 1:100 o más grande; si no, a 1:200; si no, en A0 a la que quepa.
* Texto de 2,5 mm en papel; las etiquetas se recalculan a esa altura para la escala elegida.
* Encuadre: la red con ``entorno_mm`` (2 m) alrededor, para que se vea la arquitectura cercana; la
  plantilla se recorta al hueco del dibujo. Si con los textos a esa escala algo se sale del hueco, se
  prueba la escala o el formato siguiente.
"""
from __future__ import annotations

import datetime as _dt
import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

Pt = Tuple[float, float]

PAPERS = {"A3": (420.0, 297.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0), "A0": (1189.0, 841.0)}
SCALES = [20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500]
MARGIN_L, MARGIN = 20.0, 10.0
TITLE_W, TITLE_H = 180.0, 50.0
GAP = 5.0                                   # separación entre el dibujo, la leyenda y el marco
DEFAULT = {"papel": "auto", "escala": 0, "texto_mm": 2.5, "escala_max_preferida": 100, "escala_max": 200,
           "entorno_mm": 2000.0}

LAYERS = {"RA_MARCO": 7, "RA_CAJETIN": 7, "RA_ARQ": 8, "RA_EJES": 8, "RA_CONDUCTOS": 4, "RA_EQUIPOS": 6,
          "RA_AISLAMIENTO": 4, "RA_REGISTROS": 6, "RA_MANTENIMIENTO": 30, "RA_MANT_RAYADO": 30,
          "RA_PUERTOS_AGUA": 5, "RA_PUERTOS_COND": 4, "RA_PUERTOS_FRIG": 32, "RA_PUERTOS_ELEC": 1,
          "RA_TERMINALES": 3, "RA_ETIQUETAS": 7, "RA_FLECHAS": 5, "RA_LEYENDA": 7, "RA_TEXTOS": 7, "RA_COTAS": 2}


@dataclass
class Prim:
    """Primitiva en mm de papel. kind: line | poly (cerrada; ``fill`` la rellena) | text."""
    kind: str
    layer: str
    pts: List[Pt] = field(default_factory=list)
    text: str = ""
    h: float = 2.5
    angle: float = 0.0
    align: str = "c"                        # c centrado (en el punto) | l izquierda | r derecha
    fill: bool = False


@dataclass
class Sheet:
    paper: str
    width: float
    height: float
    scale: int
    prims: List[Prim]
    info: Dict[str, str]
    notes: List[str] = field(default_factory=list)
    estilos: Dict[str, tuple] = field(default_factory=dict)   # capa → (grueso, color, trazo) solo de esta lámina (PDF)


def _cfg(cfg: Optional[dict]) -> dict:
    out = dict(DEFAULT)
    out.update((cfg or {}).get("lamina", {}))
    return out


def geom_bbox(items) -> Tuple[float, float, float, float]:
    """Caja de la red (ejes, contornos y rejillas, sin textos) en mm de modelo."""
    xs, ys = [], []
    for i in items:
        if i.axis and i.kind != "flecha":
            w = (i.width or 0.0) / 2
            for p in i.axis:
                xs += [p[0] - w, p[0] + w]
                ys += [p[1] - w, p[1] + w]
        if i.node_xy:
            xs += [i.node_xy[0] - 300, i.node_xy[0] + 300]
            ys += [i.node_xy[1] - 300, i.node_xy[1] + 300]
        if i.kind in ("equipo", "montante"):
            xs.append(i.x)
            ys.append(i.y)
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0.0, 0.0, 1000.0, 1000.0)


def legend_size(tables, h: float) -> Tuple[float, float]:
    """(ancho, alto) en mm de papel de la leyenda (mismo trazado que :func:`legend_prims`)."""
    if not tables:
        return 0.0, 0.0
    w = 0.0
    y = 0.0
    for _, head, rows in tables:
        cells = [[_wrap(c) for c in r] for r in [head] + rows]
        w = max(w, sum(_widths(cells, h)))
        y += h * 2.6 + sum(h * 2.0 * max(len(c) for c in r) for r in cells) + h * 2.0
    return w, y


CELL_CHARS = 70                     # una celda más larga (p. ej. la lista de marcas) pasa a varias líneas


def _wrap(cell, n: int = CELL_CHARS) -> List[str]:
    """Líneas de una celda: parte por «, » o espacios para no pasar de ``n`` caracteres."""
    txt = str(cell)
    if len(txt) <= n:
        return [txt]
    out, cur = [], ""
    for word in txt.replace(" ", " \u0000").split("\u0000"):
        if cur and len(cur) + len(word) > n:
            out.append(cur.rstrip())
            cur = ""
        cur += word
    if cur:
        out.append(cur.rstrip())
    return out


def _widths(cells, h: float) -> List[float]:
    return [max(len(line) for r in cells for line in r[k]) * 0.6 * h + 2 * h for k in range(len(cells[0]))]


def legend_prims(x0: float, y0: float, h: float, tables) -> List[Prim]:
    """Tablas de la leyenda desde la esquina superior izquierda (x0, y0), en mm de papel."""
    out: List[Prim] = []
    y = y0
    for title, head, rows in tables:
        cells = [[_wrap(c) for c in r] for r in [head] + rows]
        widths = _widths(cells, h)
        total = sum(widths)
        out.append(Prim("text", "RA_LEYENDA", [(x0, y - h * 1.3)], title.upper(), h * 1.2, 0.0, "l"))
        y -= h * 2.6
        top = y
        for row in cells:
            out.append(Prim("line", "RA_LEYENDA", [(x0, y), (x0 + total, y)]))
            x = x0
            for w, lines in zip(widths, row):
                for i, line in enumerate(lines):
                    out.append(Prim("text", "RA_LEYENDA", [(x + h * 0.5, y - h * (1.0 + 2.0 * i))], line, h, 0.0, "l"))
                x += w
            y -= h * 2.0 * max(len(c) for c in row)
        out.append(Prim("line", "RA_LEYENDA", [(x0, y), (x0 + total, y)]))
        x = x0
        for w in [0.0] + widths:
            x += w
            out.append(Prim("line", "RA_LEYENDA", [(x, y), (x, top)]))
        y -= h * 2.0
    return out


def text_bbox(items, scale: float):
    """Caja (mm de modelo) de las etiquetas con texto, con su tamaño a la altura que llevan."""
    from .labels import size
    xs, ys = [], []
    for i in items:
        if not i.text or i.hidden or i.kind == "flecha":
            continue
        w, h = size(i.text, i.height)
        a = math.radians(i.angle)
        ex = abs(math.cos(a)) * w / 2 + abs(math.sin(a)) * h / 2
        ey = abs(math.sin(a)) * w / 2 + abs(math.cos(a)) * h / 2
        xs += [i.x - ex, i.x + ex]
        ys += [i.y - ey, i.y + ey]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def choose(gb, legend_wh, paper: str = "auto", scale: int = 0, c: Optional[dict] = None, skip=()):
    """(formato, escala) para la caja de la red ``gb`` (mm de modelo) y la leyenda (mm de papel).
    ``skip``: pares (formato, escala) ya descartados."""
    c = c or dict(DEFAULT)
    gw, gh = max(gb[2] - gb[0], 1.0), max(gb[3] - gb[1], 1.0)
    papers = list(PAPERS) if paper in ("", "auto", None) else [paper]

    def fits(p, s):
        if (p, s) in skip:
            return False
        vw, vh = viewport(p, legend_wh)[2:]
        return gw / s <= vw and gh / s <= vh and legend_wh[1] <= PAPERS[p][1] - 2 * MARGIN - TITLE_H - 2 * GAP

    if scale:
        for p in papers:
            if fits(p, scale):
                return p, scale
        return papers[-1], scale
    for limit in (c.get("escala_max_preferida", 100), c.get("escala_max", 200), SCALES[-1]):
        for p in papers:
            for s in SCALES:
                if s <= limit and fits(p, s):
                    return p, s
    return papers[-1], SCALES[-1]


def viewport(paper: str, legend_wh) -> Tuple[float, float, float, float]:
    """(x0, y0, ancho, alto) del hueco del dibujo en mm de papel: a la izquierda de la columna de la
    leyenda y el cajetín."""
    W, H = PAPERS[paper]
    col = max(TITLE_W, legend_wh[0])
    x0, y0 = MARGIN_L + GAP, MARGIN + GAP
    return x0, y0, W - MARGIN - col - 2 * GAP - x0, H - MARGIN - GAP - y0


def _clip_box(box):
    from .detail_dxf import clip
    return lambda p, q: clip(p, q, box)


def frame_prims(W: float, H: float) -> List[Prim]:
    r = [(MARGIN_L, MARGIN), (W - MARGIN, MARGIN), (W - MARGIN, H - MARGIN), (MARGIN_L, H - MARGIN)]
    return [Prim("poly", "RA_MARCO", r)]


def title_prims(W: float, info: Dict[str, str]) -> List[Prim]:
    """Cajetín de 180 x 50 mm abajo a la derecha. Filas: obra | nº de plano; plano | escala;
    empresa | fecha; y abajo la firma, alineada a la derecha."""
    x1, y0 = W - MARGIN, MARGIN
    x0 = x1 - TITLE_W
    out = [Prim("poly", "RA_CAJETIN", [(x0, y0), (x1, y0), (x1, y0 + TITLE_H), (x0, y0 + TITLE_H)])]
    split = x0 + 125.0
    rows = [("OBRA", info.get("obra", ""), "Nº DE PLANO", info.get("numero", "")),
            ("PLANO", info.get("plano", ""), "ESCALA", info.get("escala", "")),
            ("EMPRESA", info.get("empresa", ""), "FECHA", info.get("fecha", ""))]
    hr = 10.0
    y = y0 + TITLE_H
    for lab_l, val_l, lab_r, val_r in rows:
        out.append(Prim("line", "RA_CAJETIN", [(x0, y - hr), (x1, y - hr)]))
        out.append(Prim("line", "RA_CAJETIN", [(split, y), (split, y - hr)]))
        out.append(Prim("text", "RA_CAJETIN", [(x0 + 1.5, y - 2.6)], lab_l, 1.8, 0.0, "l"))
        out.append(Prim("text", "RA_CAJETIN", [(x0 + 1.5, y - 7.0)], _fit(val_l, 120.0, 3.0), 3.0, 0.0, "l"))
        out.append(Prim("text", "RA_CAJETIN", [(split + 1.5, y - 2.6)], lab_r, 1.8, 0.0, "l"))
        out.append(Prim("text", "RA_CAJETIN", [(split + 1.5, y - 7.0)], _fit(val_r, 52.0, 3.0), 3.0, 0.0, "l"))
        y -= hr
    # firma (a la derecha): «Fdo.:», autor y titulación; a la izquierda, quién lo calculó
    out.append(Prim("text", "RA_CAJETIN", [(x1 - 1.5, y - 2.6)], "FIRMA", 1.8, 0.0, "r"))
    out.append(Prim("text", "RA_CAJETIN", [(x1 - 1.5, y0 + 6.5)], _fit(info.get("autor", ""), 100.0, 2.5), 2.5,
                    0.0, "r"))
    out.append(Prim("text", "RA_CAJETIN", [(x1 - 1.5, y0 + 2.5)], _fit(info.get("titulacion", ""), 100.0, 2.0),
                    2.0, 0.0, "r"))
    out.append(Prim("text", "RA_CAJETIN", [(x0 + 1.5, y0 + 2.5)], info.get("programa", "RedAire"), 1.8, 0.0, "l"))
    return out


def _fit(s: str, width: float, h: float) -> str:
    """Corta el texto que no cabe en ``width`` mm (ancho medio 0,6 h por carácter)."""
    n = int(width / (0.6 * h))
    return s if len(s) <= n else s[: max(n - 1, 1)] + "…"


PORT_LAYER = {"CHILLEDWATER": "RA_PUERTOS_AGUA", "HEATING": "RA_PUERTOS_AGUA", "DRAINAGE": "RA_PUERTOS_COND",
              "REFRIGERATION": "RA_PUERTOS_FRIG", "ELECTRICAL": "RA_PUERTOS_ELEC"}


def port_prims(ports, T, th: float) -> List[Prim]:
    """Símbolo de cada conexión de equipo (círculo lleno: tubería; vacío con aspa: eléctrica) y, por cada
    cara de cada equipo, una sola guía hacia fuera con los códigos de lo que hay en ella («AI/AR/CI/CR/C»):
    así no se pisan los textos aunque las conexiones estén muy juntas."""
    from .equip_ports import KINDS
    out = []
    r = th * 0.3
    faces = {}
    for p in ports:
        x, y = T(p.point)
        layer = PORT_LAYER.get(KINDS[p.kind][3], "RA_PUERTOS_AGUA")
        elec = layer == "RA_PUERTOS_ELEC"
        circ = [(x + r * math.cos(a * math.pi / 6), y + r * math.sin(a * math.pi / 6)) for a in range(12)]
        out.append(Prim("poly", layer, circ, fill=not elec))
        if elec:
            d = r * 0.7
            out += [Prim("line", layer, [(x - d, y - d), (x + d, y + d)]),
                    Prim("line", layer, [(x - d, y + d), (x + d, y - d)])]
        n = math.hypot(p.normal[0], p.normal[1]) or 1.0
        key = (p.owner, round(p.normal[0] / n, 2), round(p.normal[1] / n, 2))
        faces.setdefault(key, []).append((x, y, layer, p.code))
    for (_, nx, ny), pts in faces.items():
        x = sum(q[0] for q in pts) / len(pts)
        y = sum(q[1] for q in pts) / len(pts)
        base = max(((q[0] - x) * nx + (q[1] - y) * ny) for q in pts)
        x0, y0 = x + nx * (base + r), y + ny * (base + r)
        e = (x0 + nx * th * 1.6, y0 + ny * th * 1.6)
        layers = {q[2] for q in pts}
        layer = layers.pop() if len(layers) == 1 else "RA_PUERTOS_AGUA"
        out.append(Prim("line", layer, [(x0, y0), e]))
        codes = "/".join(dict.fromkeys(q[3] for q in pts))
        align = "l" if nx > 0.3 else ("r" if nx < -0.3 else "c")
        ty = e[1] + (th * 0.5 if ny > 0.3 else (-th * 1.0 if ny < -0.3 else -th * 0.3))
        tx = e[0] + (th * 0.3 if align == "l" else -th * 0.3 if align == "r" else 0.0)
        out.append(Prim("text", layer, [(tx, ty)], codes, th * 0.8, 0.0, align))
    return out


def build(make_items: Callable[[Optional[float]], list], info: Optional[Dict[str, str]] = None,
          arch: Sequence[Sequence[Pt]] = (), cfg: Optional[dict] = None, legend: bool = True,
          equip: Sequence[Sequence[Pt]] = (), cad: Sequence[Tuple[str, Sequence[Pt]]] = (),
          zones: Sequence = (), ports: Sequence = (), extra_tables: Sequence = (), notes: Sequence = ()) -> Sheet:
    """Lámina de una planta. ``make_items(altura_texto_modelo)`` da las etiquetas de ``labels.py`` con
    esa altura de texto (None: la de la configuración); ``arch``: polilíneas de arquitectura en mm de
    modelo; ``equip``: contornos en planta de los equipos (recuperadores); ``cad``: el dibujo «como en
    CAD», [(capa, polilínea)] en mm de modelo: la planta vista desde arriba de los sólidos 3D (tramos,
    piezas, aislamiento, rejillas a su medida, registros y equipos). Con ``cad`` no se dibujan el eje ni
    el contorno simplificado de las etiquetas. ``zones``: zonas de mantenimiento (``service.Zone``),
    rayadas en la capa RA_MANTENIMIENTO con su marca y su tabla en la leyenda. ``ports``: conexiones
    de agua, condensados, refrigerante y eléctrica de los equipos (``equip_ports.EqPort``), con su
    símbolo y código en las capas RA_PUERTOS_* y su tabla en la leyenda. ``notes``: textos libres y cotas
    (``annot.Note``), en las capas RA_TEXTOS y RA_COTAS. ``info``: campos del cajetín (obra, plano, numero,
    empresa, autor, titulacion, fecha)."""
    from .labels import arrow_shape, legend as mk_legend
    annots = list(notes)                            # («notes» se usa luego para los avisos de la lámina)
    c = _cfg(cfg)
    th = float(c["texto_mm"])
    items0 = make_items(None)
    tables = mk_legend(items0) if legend else []
    if zones and legend:
        from .service import LEGEND_HEAD, legend_rows
        tables = tables + [("Zonas de mantenimiento", LEGEND_HEAD, legend_rows(list(zones)))]
    if ports and legend:
        from . import equip_ports as ep
        tables = tables + [("Conexiones de equipos", ep.LEGEND_HEAD, ep.legend_rows(list(ports)))]
    if legend and extra_tables:                     # cuadros del ambiente (p. ej. caudales del garaje)
        tables = list(extra_tables) + tables
    lwh = legend_size(tables, th)
    gb = geom_bbox(items0)
    npts = [[q] for n in annots for q in ([n.at] if n.kind == "texto" else [n.p1, n.p2]) if q is not None]
    for poly in (list(equip) + [pl for _, pl in cad] + [z.poly for z in zones] + [[p.point[:2]] for p in ports]
                 + npts):
        gb = (min([gb[0]] + [p[0] for p in poly]), min([gb[1]] + [p[1] for p in poly]),
              max([gb[2]] + [p[0] for p in poly]), max([gb[3]] + [p[1] for p in poly]))
    env = float(c.get("entorno_mm", 2000.0))
    gb = (gb[0] - env, gb[1] - env, gb[2] + env, gb[3] + env)
    fixed = int(c.get("escala", 0) or 0)
    skip = set()
    for _ in range(len(PAPERS) * len(SCALES)):
        paper, scale = choose(gb, lwh, c.get("papel", "auto"), fixed, c, skip)
        items = make_items(th * scale)
        vx, vy, vw, vh = viewport(paper, lwh)
        tb = text_bbox(items, scale)
        full = gb if tb is None else (min(gb[0], tb[0]), min(gb[1], tb[1]), max(gb[2], tb[2]), max(gb[3], tb[3]))
        if fixed or ((full[2] - full[0]) / scale <= vw and (full[3] - full[1]) / scale <= vh):
            break
        skip.add((paper, scale))
    gb = full
    W, H = PAPERS[paper]
    cx, cy = (gb[0] + gb[2]) / 2, (gb[1] + gb[3]) / 2
    T = lambda p: (vx + vw / 2 + (p[0] - cx) / scale, vy + vh / 2 + (p[1] - cy) / scale)
    box = (vx, vy, vx + vw, vy + vh)
    clip = _clip_box(box)
    prims: List[Prim] = frame_prims(W, H)
    notes: List[str] = []
    for poly in arch:                               # arquitectura, recortada al hueco del dibujo
        q = [T(p) for p in poly]
        for a, b in zip(q, q[1:]):
            cc = clip(a, b)
            if cc is not None:
                prims.append(Prim("line", "RA_ARQ", list(cc)))
    if cad:
        for layer, poly in cad:                       # la planta de los sólidos, como en CAD
            q = [T(p) for p in poly]
            for a, b in zip(q, q[1:]):
                if math.dist(a, b) > 1e-3:
                    prims.append(Prim("line", layer, [a, b]))
    else:
        for poly in equip:
            prims.append(Prim("poly", "RA_EQUIPOS", [T(p) for p in poly]))
    if zones:                                         # zonas de mantenimiento: contorno, rayado y marca
        from .service import hatch
        for z in zones:
            q = [T(p) for p in z.poly]
            prims.append(Prim("poly", "RA_MANTENIMIENTO", q))
            for a, b in hatch(q, 3.0):
                prims.append(Prim("line", "RA_MANT_RAYADO", [a, b]))
            cxp, cyp = sum(p[0] for p in q) / len(q), sum(p[1] for p in q) / len(q)
            prims.append(Prim("text", "RA_MANTENIMIENTO", [(cxp, cyp)], z.ref, th, 0.0, "c"))
    if ports:
        prims += port_prims(ports, T, th)
    for it in items:
        if it.kind == "flecha":
            if not it.hidden:
                (p0, p1), tri = arrow_shape(it, th * 1.6 * scale)
                prims.append(Prim("line", "RA_FLECHAS", [T(p0), T(p1)]))
                prims.append(Prim("poly", "RA_FLECHAS", [T(p) for p in tri], fill=True))
            continue
        if it.axis is not None and not cad:
            a, b = T(it.axis[0]), T(it.axis[1])
            dx, dy = b[0] - a[0], b[1] - a[1]
            n = math.hypot(dx, dy) or 1.0
            pc = T((it.x, it.y))
            t_c = ((pc[0] - a[0]) * dx + (pc[1] - a[1]) * dy) / n
            d_c = abs((pc[0] - a[0]) * dy - (pc[1] - a[1]) * dx) / n
            if it.text and not it.hidden and d_c < 0.5:     # texto sobre el eje: el eje se corta
                half = (max(len(x) for x in it.text.split("\n")) * 0.6 * it.height / scale) / 2 + 1.0
                for t0, t1 in ((0.0, t_c - half), (t_c + half, n)):
                    if t1 - t0 > 0.5:
                        prims.append(Prim("line", "RA_EJES", [(a[0] + dx / n * t0, a[1] + dy / n * t0),
                                                              (a[0] + dx / n * t1, a[1] + dy / n * t1)]))
            else:
                prims.append(Prim("line", "RA_EJES", [a, b]))
            w = it.width / scale / 2
            ox, oy = -dy / n * w, dx / n * w
            prims.append(Prim("line", "RA_CONDUCTOS", [(a[0] + ox, a[1] + oy), (b[0] + ox, b[1] + oy)]))
            prims.append(Prim("line", "RA_CONDUCTOS", [(a[0] - ox, a[1] - oy), (b[0] - ox, b[1] - oy)]))
        if it.kind == "terminal" and it.node_xy and not cad:
            cc = T(it.node_xy)
            g = max(300.0 / scale, 1.5) / 2
            sq = [(cc[0] - g, cc[1] - g), (cc[0] + g, cc[1] - g), (cc[0] + g, cc[1] + g), (cc[0] - g, cc[1] + g)]
            prims.append(Prim("poly", "RA_TERMINALES", sq))
            prims.append(Prim("line", "RA_TERMINALES", [sq[0], sq[2]]))
            prims.append(Prim("line", "RA_TERMINALES", [sq[1], sq[3]]))
        if it.hidden or not it.text:
            continue
        h = it.height / scale
        lines = it.text.split("\n")
        p = T((it.x, it.y))
        nx, ny = -math.sin(math.radians(it.angle)), math.cos(math.radians(it.angle))
        for k, ln in enumerate(lines):
            o = ((len(lines) - 1) / 2 - k) * h * 1.5
            prims.append(Prim("text", "RA_ETIQUETAS", [(p[0] + nx * o, p[1] + ny * o)], ln, h, it.angle, "c"))
    if annots:                                        # textos libres y cotas
        from .annot import geometry
        for n in annots:
            lns, txs = geometry(n, th * scale)
            for a, b in lns:
                prims.append(Prim("line", n.layer, [T(a), T(b)]))
            for q, txt, hh, ang in txs:
                if txt:
                    prims.append(Prim("text", n.layer, [T(q)], txt, hh / scale, ang, "c"))
    col = max(TITLE_W, lwh[0])
    if tables:
        lx = W - MARGIN - GAP - col                  # separada del marco, no pegada a él
        prims += legend_prims(lx, H - MARGIN - GAP, th, tables)
        if lwh[1] > H - 2 * MARGIN - TITLE_H - 2 * GAP:
            notes.append(f"La leyenda no cabe en {paper}: se sale por abajo")
    inf = dict(info or {})
    inf.setdefault("escala", f"1:{scale}")
    inf.setdefault("fecha", _dt.date.today().strftime("%d/%m/%Y"))
    prims += title_prims(W, inf)
    return Sheet(paper, W, H, scale, prims, inf, notes)


# ------------------------------------------------------------------ DXF
def write_dxf(sheet: Sheet, path: str, capas: Optional[Dict[str, int]] = None) -> str:
    """DXF R12 de la lámina en mm de papel (insertar a escala 1:1 en el espacio papel o imprimir). ``capas``: otras además de
    las de RedAire, con su color."""
    layers = {**LAYERS, **(capas or {})}
    from .dxf_out import _ascii, _ent, _line, _solid
    ents: List[str] = []
    for p in sheet.prims:
        if p.kind == "line":
            ents += _line(p.layer, p.pts[0], p.pts[1])
        elif p.kind == "poly":
            if p.fill and len(p.pts) == 3:
                ents += _solid(p.layer, p.pts)
            q = list(p.pts) + [p.pts[0]]
            for a, b in zip(q, q[1:]):
                ents += _line(p.layer, a, b)
        elif p.kind == "text":
            x, y = p.pts[0]
            j = {"l": 0, "c": 1, "r": 2}[p.align]
            ents += _ent("TEXT", p.layer, [(10, float(x)), (20, float(y)), (30, 0.0), (40, float(p.h)),
                                           (1, _ascii(p.text.replace("…", "..."))), (50, float(p.angle)),
                                           (72, j), (11, float(x)), (21, float(y)), (31, 0.0), (73, 2)])
    head = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$DWGCODEPAGE", "3",
            "ANSI_1252", "9", "$INSUNITS", "70", "4", "9", "$EXTMIN", "10", "0.0", "20", "0.0", "30", "0.0",
            "9", "$EXTMAX", "10", f"{sheet.width:.1f}", "20", f"{sheet.height:.1f}", "30", "0.0",
            "0", "ENDSEC", "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", str(len(layers))]
    for name, color in layers.items():
        head += ["0", "LAYER", "2", name, "70", "0", "62", str(color), "6", "CONTINUOUS"]
    head += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    with open(path, "w", encoding="cp1252", errors="replace", newline="\r\n") as fh:
        fh.write("\n".join(head + ents + ["0", "ENDSEC", "0", "EOF"]) + "\n")
    return path
