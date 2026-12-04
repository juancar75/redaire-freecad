# SPDX-License-Identifier: GPL-3.0-or-later
"""Etiquetas de planta: medida, caudal y velocidad de cada tramo; modelo y caudal de cada terminal.

Sin FreeCAD: da textos con posición y giro en coordenadas del modelo (mm). La GUI los pone como
textos Draft y ``dxf_out`` los escribe en un DXF que se superpone al plano de arquitectura.

Plantillas en la configuración (``etiquetas``), con estos campos:
  tramo:    {id} {medida} {caudal} {v} {dp_m} (Pa/m)
  terminal: {nombre} {modelo} {medida} {caudal} {dp}
  equipo:   {nombre} {caudal} {dp}
Criterios (configurables): altura de texto 150 mm (2,5 mm en plano a 1:60), tramos de menos
de 0,60 m sin etiqueta (cuellos de rejilla), texto al lado del conducto a 100 mm de su cara.

Flechas de sentido del aire (``flechas``: True): una por tramo horizontal etiquetado, en el eje a un
cuarto del tramo desde aguas arriba del aire, apuntando como va el aire: en impulsión y expulsión
del equipo hacia las rejillas; en retorno, extracción y admisión, de las rejillas hacia el equipo.
Son etiquetas de tipo «flecha» sin texto, con ``axis`` en el sentido del aire.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

#: «\n» parte la etiqueta en líneas (se apilan centradas).
#: modo «leyenda» (por defecto): en planta solo marcas (*_marca) y los datos en una tabla aparte;
#: modo «completo»: los textos largos en planta.
DEFAULT = {
    "modo": "leyenda",
    "tramo_marca": "{id}",
    "montante_marca": "{id}",
    "terminal_marca": "{nombre}",
    "equipo_marca": "{nombre}",
    "tramo": "{medida}\n{caudal} m³/h · {v} m/s",
    "montante": "Montante {medida}\n{caudal} m³/h",
    "terminal": "{nombre} {modelo}\n{medida} · {caudal} m³/h",
    "equipo": "{nombre}\n{caudal} m³/h · {dp} Pa",
    "altura_texto": 150.0,
    "largo_min_m": 0.60,
    "separacion": 100.0,
    "flechas": True,
    "flecha_largo": 1.6,          # largo de la flecha en alturas de texto (criterio de dibujo)
}


@dataclass
class Label:
    kind: str                     # tramo | montante | terminal | equipo
    ref: str
    text: str
    x: float
    y: float
    z: float
    angle: float = 0.0            # grados en planta, siempre legible (-90, 90]
    height: float = 150.0
    # geometría en planta para el DXF: eje y contorno del conducto (mm)
    axis: Optional[Tuple[Tuple[float, float], Tuple[float, float]]] = None
    width: float = 0.0
    node_xy: Optional[Tuple[float, float]] = None   # terminal: posición del nudo (símbolo)
    data: Optional[dict] = None                     # campos para la leyenda
    key: str = ""                                   # clave estable (red:tipo:id) para conservar ajustes
    hidden: bool = False                            # ocultada a mano: no va al DXF


def _num(x: float, dec: int = 0) -> str:
    """1234.5 → '1.235' (dec 0) o '1.234,5'."""
    s = f"{x:,.{dec}f}"
    return s.replace(",", "#").replace(".", ",").replace("#", ".")


def _cfg(cfg: dict) -> dict:
    out = dict(DEFAULT)
    out.update((cfg or {}).get("etiquetas", {}))
    return out


CHAR_W = 0.6          # ancho medio de carácter / altura (fuentes SHX y TrueType habituales)
LINE_STEP = 1.5       # interlineado / altura


def size(text: str, h: float) -> Tuple[float, float]:
    """(ancho, alto) aproximados del bloque de texto."""
    lines = text.split("\n")
    return max(len(x) for x in lines) * h * CHAR_W, (len(lines) - 1) * h * LINE_STEP + h


def _readable(ang: float) -> float:
    while ang > 90:
        ang -= 180
    while ang <= -90:
        ang += 180
    return ang


#: prefijo de las marcas de tramo cuando hay varios circuitos en el mismo plano
SYSTEM_PREFIX = {"impulsion": "I", "retorno": "R", "extraccion": "X", "admision": "A", "expulsion": "E"}


def labels(net, res, cfg: Optional[dict] = None, prefix: str = "") -> List[Label]:
    """Etiquetas de una red calculada. ``prefix``: antepuesto a las marcas de tramo y montante («I-T2»)
    para que no se repitan entre circuitos del mismo plano."""
    c = _cfg(cfg)
    if c.get("modo", "leyenda") == "leyenda":
        c = dict(c, tramo=c["tramo_marca"], montante=c["montante_marca"], terminal=c["terminal_marca"],
                 equipo=c["equipo_marca"])
    h = float(c["altura_texto"])
    gap = float(c["separacion"])
    out: List[Label] = []
    xyz = lambda nid: net.nodes[nid].xyz
    tpts = [xyz(t.node) for t in res.terminals.values()]
    from .model import POSITIVE_SYSTEMS
    forward = getattr(getattr(net, "settings", None), "system", "impulsion") in POSITIVE_SYSTEMS

    def busy(a, b, nx, ny, side):
        """¿Hay un terminal junto al tramo por ese lado (a menos de 2 m)?"""
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy or 1.0
        for p in tpts:
            t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2
            d = (p[0] - a[0]) * nx + (p[1] - a[1]) * ny
            if -0.1 <= t <= 1.1 and 0 < d * side < 2000 and abs(p[2] - a[2]) < 1000:
                return True
        return False
    for sid, s in res.segments.items():
        if s.section is None:
            continue
        a, b = xyz(s.n_from), xyz(s.n_to)
        dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        horiz = math.hypot(dx, dy)
        f = dict(id=f"{prefix}{sid}", medida=s.section.label(), caudal=_num(s.q), v=_num(s.v, 1),
                 dp_m=_num(s.r, 2))
        if horiz < 1.0 and abs(dz) > 1.0:            # montante: etiqueta en el arranque
            w = s.section.a / 2 + gap
            out.append(Label("montante", f["id"], c["montante"].format(**f), a[0] + w, a[1] + w,
                             min(a[2], b[2]), 0.0, h, None, s.section.a, data=f))
            continue
        if s.length < float(c["largo_min_m"]):           # cuello o boca: se dibuja, sin rótulo
            out.append(Label("tramo_corto", f["id"], "", (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2,
                             0.0, h, ((a[0], a[1]), (b[0], b[1])), s.section.a))
            continue
        ang = math.degrees(math.atan2(dy, dx))
        ra = _readable(ang)
        nx, ny = -math.sin(math.radians(ra)), math.cos(math.radians(ra))   # normal «hacia arriba» del texto
        txt = c["tramo"].format(**f)
        _, th = size(txt, h)
        # dentro del conducto si cabe (alto del bloque + una altura de margen); si no, a su lado
        off = 0.0 if s.section.a >= th + h else s.section.a / 2 + gap + th / 2
        if off and busy(a, b, nx, ny, 1) and not busy(a, b, nx, ny, -1):
            off = -off                         # al lado sin rejillas
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        out.append(Label("tramo", f["id"], txt, mx + nx * off, my + ny * off,
                         (a[2] + b[2]) / 2, ra, h, ((a[0], a[1]), (b[0], b[1])), s.section.a, data=f))
        if c.get("flechas", True):
            u, w_ = (a, b) if forward else (b, a)          # en el sentido del aire
            fx, fy = u[0] + (w_[0] - u[0]) * 0.25, u[1] + (w_[1] - u[1]) * 0.25
            out.append(Label("flecha", f["id"], "", fx, fy, (a[2] + b[2]) / 2,
                             math.degrees(math.atan2(w_[1] - u[1], w_[0] - u[0])),
                             h * float(c.get("flecha_largo", 1.6)), ((u[0], u[1]), (w_[0], w_[1])),
                             s.section.a))
    last = {}                                  # nudo terminal → nudo anterior (para el lado de fuera)
    for s in res.segments.values():
        last[s.n_to] = s.n_from
    for tid, t in res.terminals.items():
        p = xyz(t.node)
        q = xyz(last[t.node]) if t.node in last else (p[0] - 1.0, p[1], p[2])
        ux, uy = p[0] - q[0], p[1] - q[1]
        n = math.hypot(ux, uy)
        ux, uy = (ux / n, uy / n) if n > 1.0 else (1.0, 0.0)   # montante: a la derecha
        f = dict(nombre=t.name or tid, modelo="" if t.model == "manual" else t.model,
                 medida=t.size or "", caudal=_num(t.q),
                 dp=_num(t.dp_terminal, 0) if t.dp_terminal is not None else "PENDIENTE")
        txt = "\n".join(" ".join(x.split()) for x in c["terminal"].format(**f).split("\n"))
        tw, th = size(txt, h)
        d = 150.0 + gap + (tw / 2 if abs(ux) > abs(uy) else th / 2)   # medio símbolo + separación + medio texto
        out.append(Label("terminal", tid, txt, p[0] + ux * d, p[1] + uy * d, p[2], 0.0, h,
                         node_xy=(p[0], p[1]), data=f))
    src = getattr(net, "source", None)
    if src is not None and src.node in net.nodes:
        p = xyz(src.node)
        q = sum(t.q for t in res.terminals.values())
        dp = res.fan_dp_required
        f = dict(nombre=getattr(src, "name", "") or "Equipo", caudal=_num(q),
                 dp=_num(dp, 0) if dp is not None else "PENDIENTE")
        txt = c["equipo"].format(**f)
        nxt = next((s.n_to for s in res.segments.values() if s.n_from == src.node), None)
        ux, uy = 1.0, 0.0
        if nxt is not None:                    # detrás del equipo, en contra del primer tramo
            r_ = xyz(nxt)
            n = math.hypot(r_[0] - p[0], r_[1] - p[1])
            if n > 1.0:
                ux, uy = (p[0] - r_[0]) / n, (p[1] - r_[1]) / n
        tw, th = size(txt, h * 1.4)
        d = gap * 3 + (tw / 2 if abs(ux) > abs(uy) else th / 2)
        out.append(Label("equipo", src.id, txt, p[0] + ux * d, p[1] + uy * d, p[2], 0.0, h * 1.4, data=f))
    return out


def arrow_shape(it: Label, size: Optional[float] = None):
    """Flecha de una etiqueta «flecha»: (asta (p, q), punta [3 puntos]) en planta, centrada en (x, y).
    ``size``: largo total (por defecto ``it.height``); la punta es el 40 % del largo y su base el 30 %."""
    L = float(size if size is not None else it.height)
    ang = math.radians(it.angle)
    dx, dy, nx, ny = math.cos(ang), math.sin(ang), -math.sin(ang), math.cos(ang)
    head, half = 0.4 * L, 0.15 * L
    tail = (it.x - dx * L / 2, it.y - dy * L / 2)
    tip = (it.x + dx * L / 2, it.y + dy * L / 2)
    base = (tip[0] - dx * head, tip[1] - dy * head)
    return (tail, base), [tip, (base[0] + nx * half, base[1] + ny * half), (base[0] - nx * half, base[1] - ny * half)]


def by_floor(items: List[Label], cotas: List[Tuple[str, float]]) -> dict:
    """Reparte etiquetas por planta: la más alta con cota ≤ z. Sin plantas, todo en ''."""
    if not cotas:
        return {"": list(items)}
    cs = sorted(cotas, key=lambda kv: kv[1])
    out = {name: [] for name, _ in cs}
    for it in items:
        name = cs[0][0]
        for n, z in cs:
            if z <= it.z + 1.0:
                name = n
        out[name].append(it)
    return out


def _key(ref: str):
    """T2 < T10."""
    import re
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", ref)]


def legend(items: List[Label]) -> List[Tuple[str, List[str], List[List[str]]]]:
    """Tablas de la leyenda: [(título, cabecera, filas)] para equipos, tramos y terminales.

    Los terminales iguales (modelo, medida y caudal) van en una fila con sus marcas.
    """
    out = []
    eq = [i.data for i in items if i.kind == "equipo" and i.data]
    if eq:
        out.append(("Equipos", ["Equipo", "Caudal (m³/h)", "Presión necesaria (Pa)"],
                    [[d["nombre"], d["caudal"], d["dp"]] for d in eq]))
    tr = sorted((i for i in items if i.kind in ("tramo", "montante") and i.data), key=lambda i: _key(i.ref))
    if tr:
        out.append(("Conductos", ["Tramo", "Medida", "Caudal (m³/h)", "v (m/s)"],
                    [[i.ref + (" (montante)" if i.kind == "montante" else ""), i.data["medida"],
                      i.data["caudal"], i.data["v"]] for i in tr]))
    groups = {}
    for i in items:
        if i.kind == "terminal" and i.data:
            d = i.data
            groups.setdefault((d["modelo"] or "manual", d["medida"], d["caudal"]), []).append(d["nombre"])
    if groups:
        rows = [[", ".join(sorted(n, key=_key)), m, med, q, str(len(n))]
                for (m, med, q), n in sorted(groups.items(), key=lambda kv: _key(min(kv[1], key=_key)))]
        out.append(("Terminales", ["Marcas", "Modelo", "Medida", "Caudal (m³/h)", "Uds."], rows))
    return out


def legend_text(tables) -> str:
    """Leyenda en texto plano (columnas separadas por « | »), para el texto del modelo."""
    lines = []
    for title, head, rows in tables:
        lines.append(title.upper())
        lines.append(" | ".join(head))
        lines += [" | ".join(r) for r in rows]
        lines.append("")
    return "\n".join(lines).strip()


def bbox(items: List[Label]):
    """(xmin, ymin, xmax, ymax) de ejes, nudos y textos."""
    xs, ys = [], []
    for i in items:
        xs.append(i.x)
        ys.append(i.y)
        if i.axis:
            xs += [i.axis[0][0], i.axis[1][0]]
            ys += [i.axis[0][1], i.axis[1][1]]
        if i.node_xy:
            xs.append(i.node_xy[0])
            ys.append(i.node_xy[1])
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0.0, 0.0, 0.0, 0.0)
