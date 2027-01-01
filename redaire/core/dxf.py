# SPDX-License-Identifier: GPL-3.0-or-later
"""Lector de DXF (ASCII) para usar planos de arquitectura como plantilla de una planta.

Python puro y sin dependencias: lee lo que hace falta para dibujar encima, no todo el formato.

Qué lee (en el espacio modelo, sección ENTITIES, y dentro de los bloques):
  LINE · LWPOLYLINE (con bulges: arcos) · POLYLINE/VERTEX · ARC · CIRCLE · INSERT (bloques
  anidados, con escala, giro y punto base; las entidades de la capa «0» toman la capa del INSERT)
  · extrusión −Z (simetría de bloques en planta).
Textos: TEXT, MTEXT (sin códigos de formato) y ATTRIB de los bloques no se dibujan, pero se guardan en
``Drawing.texts`` (capa, texto, posición, altura) para reconocer locales y plazas (``core/arq.py``). De cada INSERT
se guarda el nombre del bloque, su capa y su caja en ``Drawing.inserts`` (coches, plazas, mobiliario).
Qué no lee: cotas, sombreados, splines, elipses, sólidos 3D, referencias externas y DXF binario (se avisa).

Unidades: $INSUNITS de la cabecera (pulgadas, pies, mm, cm, m) → mm. Sin unidades: se supone
mm y se avisa (se puede forzar con ``units``).

Resultado: :class:`Drawing` con polilíneas 2D (lista de puntos en mm) agrupadas por capa.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Tuple

Pt = Tuple[float, float]

#: $INSUNITS → mm (0 = sin unidades)
UNITS_MM = {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}
UNIT_NAMES = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "pulgadas": 25.4, "pies": 304.8}
ARC_STEP_DEG = 10.0            # máximo ángulo por segmento al pasar arcos a polilínea (dibujo)
MAX_BLOCK_DEPTH = 8


@dataclass
class Text:
    """Texto del plano (TEXT, MTEXT o ATTRIB) en mm: ``pos`` es el centro aproximado del rótulo."""
    layer: str
    text: str
    pos: Pt
    height: float = 0.0
    angle: float = 0.0                 # grados, en el plano


@dataclass
class Insert:
    """Bloque insertado: nombre, capa, punto de inserción y caja (xmin, ymin, xmax, ymax) de lo dibujado, en mm.
    ``size`` = (lado largo, lado corto) de la caja girada con el bloque (aproximado por sus ejes)."""
    name: str
    layer: str
    pos: Pt
    box: Tuple[float, float, float, float]
    size: Tuple[float, float] = (0.0, 0.0)
    depth: int = 0


@dataclass
class Drawing:
    """Plano leído: polilíneas por capa (mm), textos, bloques, unidades y avisos."""
    layers: Dict[str, List[List[Pt]]] = field(default_factory=dict)
    texts: List[Text] = field(default_factory=list)
    inserts: List[Insert] = field(default_factory=list)
    scale_to_mm: float = 1.0
    units_src: str = ""
    warnings: List[str] = field(default_factory=list)
    skipped: Dict[str, int] = field(default_factory=dict)

    def add(self, layer: str, pts: List[Pt]) -> None:
        if len(pts) >= 2:
            self.layers.setdefault(layer, []).append(pts)

    @property
    def count(self) -> int:
        return sum(len(v) for v in self.layers.values())

    def bbox(self, layers=None) -> Optional[Tuple[float, float, float, float]]:
        xs, ys = [], []
        for name, pls in self.layers.items():
            if layers is not None and name not in layers:
                continue
            for pl in pls:
                xs += [p[0] for p in pl]
                ys += [p[1] for p in pl]
        return (min(xs), min(ys), max(xs), max(ys)) if xs else None

    def transformed(self, layers=None, origin: Pt = (0.0, 0.0)) -> Dict[str, List[List[Pt]]]:
        """Polilíneas de las capas pedidas, desplazadas para que ``origin`` quede en (0, 0)."""
        ox, oy = origin
        return {n: [[(x - ox, y - oy) for x, y in pl] for pl in pls]
                for n, pls in self.layers.items() if layers is None or n in layers}


# ---------------------------------------------------------------- lectura de pares
def _pairs(text: str) -> Iterator[Tuple[int, str]]:
    lines = text.splitlines()
    for i in range(0, len(lines) - 1, 2):
        try:
            code = int(lines[i].strip())
        except ValueError:
            continue
        yield code, lines[i + 1].strip()


def _decode(data: bytes) -> str:
    if data.startswith(b"AutoCAD Binary DXF"):
        raise ValueError("DXF binario: guárdalo como DXF ASCII desde el CAD")
    for enc in ("utf-8", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def _entities(pairs: List[Tuple[int, str]]) -> List[Tuple[str, List[Tuple[int, str]]]]:
    """Agrupa una lista de pares en entidades: [(tipo, [(código, valor)...])]."""
    out = []
    cur = None
    for code, val in pairs:
        if code == 0:
            if cur is not None:
                out.append(cur)
            cur = (val, [])
        elif cur is not None:
            cur[1].append((code, val))
    if cur is not None:
        out.append(cur)
    return out


def _sections(text: str) -> Dict[str, List[Tuple[int, str]]]:
    sec: Dict[str, List[Tuple[int, str]]] = {}
    name, buf, expect_name = None, [], False
    for code, val in _pairs(text):
        if code == 0 and val == "SECTION":
            name, buf, expect_name = None, [], True
            continue
        if expect_name and code == 2:
            name, expect_name = val, False
            continue
        if code == 0 and val == "ENDSEC":
            if name:
                sec[name] = buf
            name, buf = None, []
            continue
        if name:
            buf.append((code, val))
    return sec


def _f(d: dict, code: int, default: float = 0.0) -> float:
    try:
        return float(d.get(code, default))
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------- geometría
def _arc_pts(cx, cy, r, a0, a1) -> List[Pt]:
    """Arco CCW de a0 a a1 (grados) como polilínea."""
    sweep = (a1 - a0) % 360.0
    if sweep <= 1e-9:
        sweep = 360.0
    n = max(2, int(math.ceil(sweep / ARC_STEP_DEG)))
    return [(cx + r * math.cos(math.radians(a0 + sweep * i / n)),
             cy + r * math.sin(math.radians(a0 + sweep * i / n))) for i in range(n + 1)]


def _bulge_pts(p0: Pt, p1: Pt, bulge: float) -> List[Pt]:
    """Puntos del arco de un tramo con bulge (sin p0, con p1). bulge = tan(θ/4), + = antihorario."""
    if abs(bulge) < 1e-9:
        return [p1]
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    c = math.hypot(dx, dy)
    if c < 1e-12:
        return [p1]
    theta = 4 * math.atan(bulge)                    # ángulo barrido, con signo
    sag = bulge * c / 2                             # flecha, con signo
    r = ((c / 2) ** 2 + sag * sag) / (2 * sag)      # radio, con signo
    nx, ny = -dy / c, dx / c                        # normal a la izquierda de la cuerda
    cx = (p0[0] + p1[0]) / 2 + nx * (r - sag)
    cy = (p0[1] + p1[1]) / 2 + ny * (r - sag)
    a0 = math.atan2(p0[1] - cy, p0[0] - cx)
    n = max(2, int(math.ceil(math.degrees(abs(theta)) / ARC_STEP_DEG)))
    ra = abs(r)
    pts = [(cx + ra * math.cos(a0 + theta * i / n), cy + ra * math.sin(a0 + theta * i / n)) for i in range(1, n)]
    return pts + [p1]


class _T:
    """Transformación 2D afín de un INSERT: p' = R·S·(p − base) + ins (y simetría por extrusión −Z)."""

    def __init__(self, a=1.0, b=0.0, c=0.0, d=1.0, e=0.0, f=0.0):
        self.m = (a, b, c, d, e, f)

    def __call__(self, p: Pt) -> Pt:
        a, b, c, d, e, f = self.m
        return (a * p[0] + c * p[1] + e, b * p[0] + d * p[1] + f)

    def then(self, o: "_T") -> "_T":
        """Primero self, después o."""
        a, b, c, d, e, f = self.m
        A, B, C, D, E, F = o.m
        return _T(A * a + C * b, B * a + D * b, A * c + C * d, B * c + D * d, A * e + C * f + E, B * e + D * f + F)


def _insert_t(g: dict, base: Pt) -> _T:
    sx, sy = _f(g, 41, 1.0), _f(g, 42, 1.0)
    rot = math.radians(_f(g, 50))
    ix, iy = _f(g, 10), _f(g, 20)
    if _f(g, 230, 1.0) < 0:                         # extrusión −Z: simetría en X (OCS)
        ix = -ix
        sx, rot = -sx, -rot
    cs, sn = math.cos(rot), math.sin(rot)
    t = _T(1, 0, 0, 1, -base[0], -base[1])
    t = t.then(_T(sx, 0, 0, sy, 0, 0))
    return t.then(_T(cs, sn, -sn, cs, ix, iy))


def _ocs(g: dict, p: Pt) -> Pt:
    """Entidades planas con extrusión −Z (ARC, CIRCLE, LWPOLYLINE): x → −x."""
    return (-p[0], p[1]) if _f(g, 230, 1.0) < 0 else p


# ---------------------------------------------------------------- lectura
def read(path: str, units: Optional[str] = None) -> Drawing:
    """Lee un DXF ASCII. ``units`` («mm», «cm», «m»…) fuerza las unidades del dibujo."""
    with open(path, "rb") as f:
        return parse(f.read(), units)


def parse(data, units: Optional[str] = None) -> Drawing:
    text = _decode(data) if isinstance(data, bytes) else data
    secs = _sections(text)
    dwg = Drawing()
    head = secs.get("HEADER", [])
    insunits = None
    for i, (code, val) in enumerate(head):
        if code == 9 and val == "$INSUNITS" and i + 1 < len(head):
            try:
                insunits = int(head[i + 1][1])
            except ValueError:
                pass
    if units:
        dwg.scale_to_mm, dwg.units_src = UNIT_NAMES[units], f"{units} (elegidas)"
    elif insunits in UNITS_MM:
        dwg.scale_to_mm = UNITS_MM[insunits]
        dwg.units_src = {1: "pulgadas", 2: "pies", 4: "mm", 5: "cm", 6: "m"}[insunits] + " ($INSUNITS)"
    else:
        dwg.units_src = "mm (supuestas: el DXF no indica unidades)"
        dwg.warnings.append("El DXF no indica unidades: se suponen mm. Revisa una cota conocida.")
    if "ENTITIES" not in secs:
        raise ValueError("El archivo no tiene sección ENTITIES: ¿es un DXF?")
    blocks: Dict[str, Tuple[Pt, list]] = {}
    cur_name, cur_base, cur_ents = None, (0.0, 0.0), []
    for etype, g in _entities(secs.get("BLOCKS", [])):
        d = dict(g)
        if etype == "BLOCK":
            cur_name, cur_base, cur_ents = d.get(2, ""), (_f(d, 10), _f(d, 20)), []
        elif etype == "ENDBLK":
            if cur_name is not None:
                blocks[cur_name] = (cur_base, cur_ents)
            cur_name = None
        elif cur_name is not None:
            cur_ents.append((etype, g))
    k = dwg.scale_to_mm
    scale = _T(k, 0, 0, k, 0, 0)
    _emit(_entities(secs["ENTITIES"]), scale, None, dwg, blocks, 0)
    if dwg.skipped:
        dwg.warnings.append("No se dibujan: " + ", ".join(f"{n} {t}" for t, n in sorted(dwg.skipped.items())))
    return dwg


SKIP_QUIET = {"DIMENSION", "HATCH", "ATTDEF", "POINT", "VIEWPORT", "LEADER",
              "MLEADER", "MULTILEADER", "SEQEND", "VERTEX", "SOLID", "WIPEOUT", "IMAGE", "OLE2FRAME"}


def _emit(ents, t: _T, layer_over: Optional[str], dwg: Drawing, blocks, depth: int) -> None:
    i = 0
    while i < len(ents):
        etype, g = ents[i]
        d = dict(g)
        layer = d.get(8, "0")
        if layer_over is not None and layer == "0":
            layer = layer_over
        if etype == "LINE":
            dwg.add(layer, [t((_f(d, 10), _f(d, 20))), t((_f(d, 11), _f(d, 21)))])
        elif etype == "LWPOLYLINE":
            pts, bul = [], []
            for code, val in g:
                if code == 10:
                    pts.append([float(val), 0.0])
                    bul.append(0.0)
                elif code == 20 and pts:
                    pts[-1][1] = float(val)
                elif code == 42 and bul:
                    bul[-1] = float(val)
            closed = int(_f(d, 70)) & 1
            _poly(dwg, layer, [_ocs(d, (p[0], p[1])) for p in pts], bul, closed, t, _f(d, 230, 1.0) < 0)
        elif etype == "POLYLINE":
            flags = int(_f(d, 70))
            pts, bul = [], []
            j = i + 1
            while j < len(ents) and ents[j][0] == "VERTEX":
                vd = dict(ents[j][1])
                if not int(_f(vd, 70)) & 16:          # sin vértices de control de spline
                    pts.append((_f(vd, 10), _f(vd, 20)))
                    bul.append(_f(vd, 42))
                j += 1
            if not flags & (16 | 64):                 # mallas y caras poligonales: no
                _poly(dwg, layer, pts, bul, flags & 1, t, False)
            i = j
            continue
        elif etype == "ARC":
            c = _ocs(d, (_f(d, 10), _f(d, 20)))
            a0, a1 = _f(d, 50), _f(d, 51)
            if _f(d, 230, 1.0) < 0:
                a0, a1 = 180 - a1, 180 - a0
            dwg.add(layer, [t(p) for p in _arc_pts(c[0], c[1], _f(d, 40), a0, a1)])
        elif etype == "CIRCLE":
            c = _ocs(d, (_f(d, 10), _f(d, 20)))
            dwg.add(layer, [t(p) for p in _arc_pts(c[0], c[1], _f(d, 40), 0.0, 360.0)])
        elif etype in ("TEXT", "MTEXT", "ATTRIB"):
            _text(dwg, etype, g, d, layer, t)
        elif etype == "INSERT":
            name = d.get(2, "")
            if name not in blocks:
                dwg.skipped["INSERT sin bloque"] = dwg.skipped.get("INSERT sin bloque", 0) + 1
            elif depth >= MAX_BLOCK_DEPTH:
                dwg.skipped["bloques demasiado anidados"] = dwg.skipped.get("bloques demasiado anidados", 0) + 1
            else:
                base, bents = blocks[name]
                before = {n: len(v) for n, v in dwg.layers.items()}
                cols, rows = int(_f(d, 70, 1)) or 1, int(_f(d, 71, 1)) or 1
                dc, dr = _f(d, 44), _f(d, 45)
                for ci in range(cols):
                    for ri in range(rows):
                        g2 = dict(d)
                        rot = math.radians(_f(d, 50))
                        ox, oy = ci * dc, ri * dr
                        g2[10] = _f(d, 10) + ox * math.cos(rot) - oy * math.sin(rot)
                        g2[20] = _f(d, 20) + ox * math.sin(rot) + oy * math.cos(rot)
                        _emit(bents, _insert_t(g2, base).then(t), layer, dwg, blocks, depth + 1)
                _record_insert(dwg, name, layer, d, t, before, depth)
        elif etype not in SKIP_QUIET:
            dwg.skipped[etype] = dwg.skipped.get(etype, 0) + 1
        i += 1


#: códigos de formato de MTEXT: {\\fArial|b0;…}, \\P (párrafo), \\H2.5x; …
_MTEXT_CODES = re.compile(r"\\[ACcFfHhQqTtWw][^;]*;|\\[LlOoKk]|\\S([^;]*);|[{}]")


def clean_mtext(raw: str) -> str:
    """Texto de un MTEXT sin códigos de formato; los párrafos (\\P) pasan a espacio. %%c, %%d → Ø, °."""
    s = raw.replace("\\P", " ").replace("\\~", " ").replace("\\n", " ")
    s = _MTEXT_CODES.sub(lambda m: (m.group(1) or "").replace("^", "/").replace("#", "/"), s)
    s = s.replace("%%c", "Ø").replace("%%C", "Ø").replace("%%d", "°").replace("%%D", "°").replace("%%p", "±")
    s = re.sub(r"%%[uUoO]", "", s)
    s = re.sub(r"\\U\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), s)
    return " ".join(s.split())


def _text(dwg: Drawing, etype: str, g, d: dict, layer: str, t: _T) -> None:
    """Guarda un TEXT, MTEXT o ATTRIB con su centro aproximado (ancho ≈ 0,6·altura por carácter)."""
    if etype == "MTEXT":
        raw = "".join(v for c, v in g if c == 3) + d.get(1, "")
        txt = clean_mtext(raw)
    else:
        txt = clean_mtext(d.get(1, ""))
    if not txt:
        return
    h = _f(d, 40, 0.0)
    rot = math.radians(_f(d, 50))
    x, y = _f(d, 10), _f(d, 20)
    w = 0.6 * h * len(txt)
    if etype == "MTEXT":
        if 11 in d:                                # dirección del texto
            rot = math.atan2(_f(d, 21), _f(d, 11))
        ap = int(_f(d, 71, 1)) or 1                # punto de anclaje 1..9 (1 = arriba izquierda)
        width = _f(d, 41, 0.0) or w
        col, row = (ap - 1) % 3, (ap - 1) // 3
        dx = (0.5 - col / 2.0) * min(width, w if w else width)
        dy = (row / 2.0 - 0.5) * h
    else:
        h72, v73 = int(_f(d, 72)), int(_f(d, 73 if etype == "TEXT" else 74))
        if h72 or v73:
            x, y = _f(d, 11, x), _f(d, 21, y)
            dx = {0: 0.5, 1: 0.0, 2: -0.5, 3: 0.0, 4: 0.0, 5: 0.0}.get(h72, 0.0) * w
            dy = {0: 0.5, 1: 0.5, 2: 0.0, 3: -0.5}.get(v73, 0.0) * h
        else:
            dx, dy = w / 2.0, h / 2.0
    cx = x + dx * math.cos(rot) - dy * math.sin(rot)
    cy = y + dx * math.sin(rot) + dy * math.cos(rot)
    k = math.hypot(t.m[0], t.m[1]) or 1.0
    u, o = t((math.cos(rot), math.sin(rot))), t((0.0, 0.0))
    dwg.texts.append(Text(layer, txt, t((cx, cy)), h * k, math.degrees(math.atan2(u[1] - o[1], u[0] - o[0]))))


def _record_insert(dwg: Drawing, name: str, layer: str, d: dict, t: _T, before: Dict[str, int], depth: int) -> None:
    """Guarda el INSERT con la caja de lo que acaba de dibujar (si dibujó algo)."""
    xs, ys = [], []
    for n, v in dwg.layers.items():
        for pl in v[before.get(n, 0):]:
            xs += [p[0] for p in pl]
            ys += [p[1] for p in pl]
    if not xs:
        return
    rot = math.radians(_f(d, 50))
    cs, sn = math.cos(rot), math.sin(rot)
    # tamaño en los ejes del bloque (girado), con la escala de unidades de ``t``
    us = [p[0] * cs + p[1] * sn for p in zip(xs, ys)]
    vs = [-p[0] * sn + p[1] * cs for p in zip(xs, ys)]
    a, b = max(us) - min(us), max(vs) - min(vs)
    dwg.inserts.append(Insert(name, layer, t((_f(d, 10), _f(d, 20))), (min(xs), min(ys), max(xs), max(ys)),
                              (max(a, b), min(a, b)), depth))


def _poly(dwg, layer, pts, bul, closed, t, mirrored) -> None:
    if len(pts) < 2:
        return
    seq = list(pts) + ([pts[0]] if closed else [])
    bseq = list(bul) + ([bul[-1]] if closed else [])
    out = [seq[0]]
    for k in range(len(seq) - 1):
        b = bseq[k] if k < len(bseq) else 0.0
        out += _bulge_pts(seq[k], seq[k + 1], -b if mirrored else b)
    dwg.add(layer, [t(p) for p in out])


# ---------------------------------------------------------------- colocación en el modelo
def place_point(p: Pt, origin: Pt = (0.0, 0.0), scale: float = 1.0, angle_deg: float = 0.0,
                offset: Pt = (0.0, 0.0)) -> Pt:
    """Punto del DXF (mm) → modelo: (p − origen) · escala, girado ``angle_deg`` y desplazado ``offset``.

    Así se alinean las plantas: el mismo punto de referencia del DXF (``origin``) va a ``offset``
    en todas; la escala corrige un plano mal escalado y el giro, uno girado.
    """
    x, y = (p[0] - origin[0]) * scale, (p[1] - origin[1]) * scale
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)
    return (x * c - y * s + offset[0], x * s + y * c + offset[1])


def unplace_point(q: Pt, origin: Pt = (0.0, 0.0), scale: float = 1.0, angle_deg: float = 0.0,
                  offset: Pt = (0.0, 0.0)) -> Pt:
    """Inversa de :func:`place_point`: punto del modelo → punto del DXF (mm)."""
    x, y = q[0] - offset[0], q[1] - offset[1]
    a = math.radians(-angle_deg)
    c, s = math.cos(a), math.sin(a)
    x, y = x * c - y * s, x * s + y * c
    return (x / scale + origin[0], y / scale + origin[1])
