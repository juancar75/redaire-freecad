# SPDX-License-Identifier: GPL-3.0-or-later
"""As-built de garaje: reconstruir la red de conductos y las rejillas dibujadas en un plano (DWG o DXF).

Sirve para hacer ingeniería inversa de un proyecto: leer la instalación de ventilación que otro dibujó (en
Revit, AutoCAD…), convertirla en una red de RedAire de verdad y, con ella, medir la chapa (UNE 100716/100717),
contar rejillas, calcular, comprobar normas o hacer modificados.

Todo lo de aquí es una PROPUESTA para que el técnico la confirme («Acompaña siempre al técnico»): las capas de
cada sistema, la escala del dibujo de instalación y las medidas que no se puedan leer se preguntan; lo que no se
entiende se devuelve en ``avisos`` con su posición, nunca se descarta en silencio.

Qué entiende (lo que dibujan Revit y AutoCAD MEP al exportar a DWG):
  - conducto rectangular en planta dibujado con sus dos caras (dos líneas paralelas): rectángulos cerrados por
    tramo, polilíneas abiertas o líneas sueltas, da igual; los lados de unión entre piezas (dos líneas que se
    tapan) se quitan;
  - codos con sus dos caras en arco (concéntricos);
  - reducciones y transformaciones dibujadas como trapecio cerrado (dos lados paralelos de distinta medida);
  - rejillas de conducto: rectángulo cerrado puesto encima de un conducto (no comparte caras con él);
  - equipos (cajas de ventilador y similares): rectángulo cerrado con un círculo o una cruz dentro;
  - etiquetas de texto: medida «950 x 350 mm» (ancho x alto), caudal «10740 m3/h», nº de tramo y, para las
    rejillas, «RR-03 (1193.32 m3/h)»; el caudal de una rejilla también se lee de «1193 m3/h» suelto al lado.
Qué no entiende aún (sale en ``avisos``): conductos circulares dibujados con una sola línea, y piezas que no
encajan en lo anterior.

Escala del dibujo de instalación: hay planos con la instalación dibujada a otra escala que la arquitectura (en
el ejemplo real, ×2). :func:`read` la deduce comparando los anchos dibujados con las medidas de las etiquetas y
la devuelve en ``AsBuilt.escala`` para que el técnico la confirme (o se fuerza con ``escala=``). Todas las
coordenadas que devuelve están en mm REALES: mm del dibujo / escala.

Medidas de reconocimiento (criterio RedAire, no son exigencias; en mm reales salvo que se diga): ancho de
conducto 100-3000; holgura de dibujo 5 mm del dibujo (líneas que se tapan); una etiqueta vale para un tramo si
está a menos de 6 m y su ancho coincide ±10 % (+10 mm) con el dibujado.

Python puro, sin FreeCAD.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

Pt = Tuple[float, float]

SISTEMAS = {"extraccion": "Extracción", "impulsion": "Impulsión"}
ROLES = {
    "extraccion": "Conductos de extracción",
    "impulsion": "Conductos de impulsión o admisión",
    "etiquetas": "Etiquetas (medidas y caudales)",
    "otros": "Otros (no se usa)",
}
#: palabras del nombre de la capa (sin tildes, mayúsculas) → rol; la primera que encaja manda
NAME_RULES: List[Tuple[str, Tuple[str, ...]]] = [
    ("etiquetas", ("ETIQ", "TAG", "ANNO", "ROTUL", "LABEL", "TEXT")),
    ("extraccion", ("EXTRAC", "EXTR", "EXHAUST", "RETORNO", "RETURN", "EXT")),
    ("impulsion", ("IMPUL", "SUPPLY", "ADMIS", "APORT", "IMP")),
]
#: además, la capa tiene que hablar de conductos o aire para ser de una red
DUCT_WORDS = ("COND", "DUCT", "HVAC", "VENT", "AIRE", "AIR", "M-")

ESCALAS = (1.0, 2.0, 2.5, 5.0, 10.0, 20.0, 25.0, 50.0, 100.0)
W_MIN, W_MAX = 100.0, 3000.0          # ancho real de conducto que se busca (mm)
TOL_DRAW = 5.0                         # mm del dibujo: dos líneas que se tapan
LABEL_DIST = 6000.0                    # mm reales: alcance de una etiqueta
ANG_TOL = math.radians(1.0)

RE_SIZE = re.compile(r"^\s*(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*(mm)?\s*$")
RE_DIAM = re.compile(r"^\s*(?:Ø|ø|%%[cC]|D)\s*(\d{2,4})\s*(mm)?\s*$")
RE_FLOW = re.compile(r"^\s*([\d.,]+)\s*m3/h\s*$", re.I)
RE_GRILLE = re.compile(r"^\s*([A-Za-z]{1,4}[-_ ]?\d{1,3})\s*\(\s*([\d.,]+)\s*m3/h\s*\)\s*$", re.I)
RE_GRILLE_SIZE = re.compile(r"(\d{3,4})\s*[xX×]\s*(\d{2,4})\s*mm", re.I)


# ------------------------------------------------------------------ resultado
@dataclass
class Tramo:
    """Tramo de conducto reconstruido: eje (mm reales) entre dos nudos de la red, con su medida."""
    id: str
    sistema: str
    eje: List[Pt]
    ancho_mm: float
    alto_mm: Optional[float]           # None = no se sabe (preguntar); 0 = circular (ancho_mm es el Ø)
    caudal_m3h: Optional[float] = None
    etiqueta: str = ""                 # nº de tramo del proyecto, si se lee
    conecta: Tuple[List[str], List[str]] = field(default_factory=lambda: ([], []))
    medida_src: str = ""               # de dónde sale la medida: «etiqueta» o «dibujo»

    @property
    def longitud_m(self) -> float:
        return sum(math.dist(self.eje[i], self.eje[i + 1]) for i in range(len(self.eje) - 1)) / 1000.0

    @property
    def medida(self) -> str:
        if self.alto_mm == 0:
            return f"Ø{self.ancho_mm:.0f}"
        return f"{self.ancho_mm:.0f}x{self.alto_mm:.0f}" if self.alto_mm else f"{self.ancho_mm:.0f}x?"


@dataclass
class Rejilla:
    """Rejilla de conducto: posición sobre el eje de su tramo (mm reales)."""
    id: str
    sistema: str
    pos: Pt
    medida: str = ""
    caudal_m3h: Optional[float] = None
    nombre: str = ""
    tramo: str = ""
    giro_deg: float = 0.0
    cara: str = ""                     # «abajo»: centrada en el eje o dentro de la huella; «lateral»: a un lado


@dataclass
class Equipo:
    """Caja de ventilador u otro equipo dibujado (posición del centro, medida en planta, texto cercano)."""
    id: str
    sistema: str
    pos: Pt
    medida: str
    texto: str = ""


@dataclass
class AsBuilt:
    tramos: List[Tramo] = field(default_factory=list)
    rejillas: List[Rejilla] = field(default_factory=list)
    equipos: List[Equipo] = field(default_factory=list)
    escala: float = 1.0
    escala_src: str = ""
    avisos: List[str] = field(default_factory=list)

    def tramo(self, tid: str) -> Optional[Tramo]:
        return next((t for t in self.tramos if t.id == tid), None)


# ------------------------------------------------------------------ capas
def _norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).upper()


def role_by_name(name: str) -> Optional[str]:
    """Rol de una capa por su nombre, o None si el nombre no dice nada."""
    n = _norm(name)
    words = [w for w in re.split(r"[^A-Z0-9]+", n) if w]
    for role, keys in NAME_RULES:
        if any(w.startswith(k) for w in words for k in keys):
            if role == "etiquetas" or any(k in n for k in DUCT_WORDS):
                return role
    return None


def guess_layers(d) -> Dict[str, List[str]]:
    """Propuesta de capas por papel {«extraccion», «impulsion», «etiquetas»: [capas]} para que el técnico la
    confirme. Las etiquetas se proponen también por contenido (capas con medidas «A x B mm» o «m3/h»)."""
    out: Dict[str, List[str]] = {"extraccion": [], "impulsion": [], "etiquetas": []}
    names = set(d.layers) | {t.layer for t in d.texts}
    for name in sorted(names):
        r = role_by_name(name)
        if r in out and (r == "etiquetas" or name in d.layers):
            out[r].append(name)
    by_text = Counter(t.layer for t in d.texts if RE_SIZE.match(t.text) or RE_FLOW.match(t.text)
                      or RE_GRILLE.match(t.text))
    for name, n in by_text.most_common():
        if n >= 3 and name not in out["etiquetas"]:
            out["etiquetas"].append(name)
    return out


# ------------------------------------------------------------------ geometría básica
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _unit(v):
    n = math.hypot(v[0], v[1])
    return (v[0] / n, v[1] / n) if n else (0.0, 0.0)


def _clean(pl: Sequence[Pt], tol: float) -> Tuple[List[Pt], bool]:
    """Quita vértices repetidos; devuelve (puntos, cerrada) sin repetir el primero al final."""
    out: List[Pt] = []
    for p in pl:
        p = (float(p[0]), float(p[1]))
        if not out or math.dist(p, out[-1]) > tol:
            out.append(p)
    closed = len(out) > 2 and math.dist(out[0], out[-1]) <= tol
    if closed:
        out.pop()
    return out, closed


def _turn(a, b, c) -> float:
    """Ángulo con signo (rad) al pasar de a→b a b→c."""
    u, v = _sub(b, a), _sub(c, b)
    return math.atan2(_cross(u, v), _dot(u, v))


def _circle3(a, b, c) -> Optional[Tuple[Pt, float]]:
    ax, ay = a
    bx, by = b
    cx, cy = c
    dd = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(dd) < 1e-9:
        return None
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / dd
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / dd
    return (ux, uy), math.dist((ux, uy), a)


@dataclass
class _Arc:
    c: Pt
    r: float
    a0: float      # ángulo inicial (rad), recorrido en sentido antihorario hasta a1
    a1: float
    p0: Pt
    p1: Pt


def _split_poly(pts: List[Pt], closed: bool, tol: float):
    """Parte una polilínea en lados rectos (uniendo los colineales) y arcos (tiras de segmentos cortos que
    giran poco y siempre hacia el mismo lado, como deja el lector de DXF al pasar un ARC o un bulge)."""
    seq = pts + ([pts[0]] if closed else [])
    lines: List[Tuple[Pt, Pt]] = []
    arcs: List[_Arc] = []
    i, n = 0, len(seq)
    while i < n - 1:
        # ¿empieza aquí una tira de arco? (al menos 3 segmentos con giro 2-20° del mismo signo y largo parecido)
        j = i
        if i + 2 < n:
            t0 = _turn(seq[i], seq[i + 1], seq[i + 2])
            l0 = math.dist(seq[i], seq[i + 1])
            if math.radians(1.5) < abs(t0) < math.radians(20):
                j = i + 1
                while j + 1 < n:
                    lj = math.dist(seq[j], seq[j + 1])
                    if abs(lj - l0) > 0.35 * l0 + tol:
                        break
                    if j + 2 < n:
                        tj = _turn(seq[j], seq[j + 1], seq[j + 2])
                        if not (math.radians(1.5) < abs(tj) < math.radians(20)) or (tj > 0) != (t0 > 0):
                            j += 1
                            break
                    j += 1
                if j - i < 3:
                    j = i
        if j > i:
            a, m, b = seq[i], seq[(i + j) // 2], seq[j]
            cr = _circle3(a, m, b)
            if cr:
                c, r = cr
                ang0 = math.atan2(a[1] - c[1], a[0] - c[0])
                ang1 = math.atan2(b[1] - c[1], b[0] - c[0])
                ccw = _turn(seq[i], seq[i + 1], seq[i + 2]) > 0
                if not ccw:
                    ang0, ang1, a, b = ang1, ang0, b, a
                if ang1 < ang0:
                    ang1 += 2 * math.pi
                arcs.append(_Arc(c, r, ang0, ang1, a, b))
                i = j
                continue
        # lado recto: se alarga mientras los siguientes vértices sigan en la misma recta
        a = seq[i]
        k = i + 1
        while k + 1 < n:
            u = _unit(_sub(seq[k], a))
            v = _unit(_sub(seq[k + 1], seq[k]))
            if abs(_cross(u, v)) > math.sin(ANG_TOL) or _dot(u, v) < 0:
                break
            k += 1
        if math.dist(a, seq[k]) > tol:
            lines.append((a, seq[k]))
        i = k
    return lines, arcs


def _rect_of(pts: List[Pt], tol: float) -> Optional[Tuple[Pt, Pt, float, float]]:
    """Si los 4 puntos son un rectángulo: (centro, eje unitario del lado largo, largo, ancho)."""
    if len(pts) != 4:
        return None
    for k in range(4):
        u = _sub(pts[(k + 1) % 4], pts[k])
        v = _sub(pts[(k + 2) % 4], pts[(k + 1) % 4])
        if abs(_dot(_unit(u), _unit(v))) > math.sin(ANG_TOL * 2):
            return None
    s0, s1 = math.dist(pts[0], pts[1]), math.dist(pts[1], pts[2])
    c = (sum(p[0] for p in pts) / 4, sum(p[1] for p in pts) / 4)
    if s0 >= s1:
        return c, _unit(_sub(pts[1], pts[0])), s0, s1
    return c, _unit(_sub(pts[2], pts[1])), s1, s0


def _trapezoid(pts: List[Pt]) -> Optional[Tuple[Pt, Pt, float, float]]:
    """Trapecio (reducción): (medio del lado paralelo 1, medio del lado 2, medida 1, medida 2), o None."""
    if len(pts) != 4:
        return None
    for k in (0, 1):
        a0, a1 = pts[k], pts[k + 1]
        b0, b1 = pts[(k + 2) % 4], pts[(k + 3) % 4]
        u, v = _unit(_sub(a1, a0)), _unit(_sub(b1, b0))
        if abs(_cross(u, v)) < math.sin(ANG_TOL * 2):
            # los dos lados paralelos; los otros dos no
            w, z = _unit(_sub(b0, a1)), _unit(_sub(a0, b1))
            if abs(_cross(w, z)) < math.sin(ANG_TOL * 2):
                return None            # paralelogramo: no es una reducción
            m1 = ((a0[0] + a1[0]) / 2, (a0[1] + a1[1]) / 2)
            m2 = ((b0[0] + b1[0]) / 2, (b0[1] + b1[1]) / 2)
            return m1, m2, math.dist(a0, a1), math.dist(b0, b1)
    return None


def _inside(p: Pt, poly: Sequence[Pt]) -> bool:
    x, y = p
    ins = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            ins = not ins
    return ins


def _proj(p: Pt, a: Pt, b: Pt) -> Tuple[float, float]:
    """(t a lo largo de a→b en mm, distancia con signo a la recta)."""
    u = _unit(_sub(b, a))
    w = _sub(p, a)
    return _dot(w, u), _cross(u, w)


# ------------------------------------------------------------------ textos
def _num(s: str) -> Optional[float]:
    s = s.strip()
    if s.count(".") > 1:                       # «10.739.96» → miles con punto
        head, _, tail = s.rpartition(".")
        s = head.replace(".", "") + "." + tail
    s = s.replace(",", ".") if s.count(",") == 1 and "." not in s else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


@dataclass
class _Label:
    pos: Pt
    w: float
    h: float
    shape: str                 # rectangular | circular
    flow: Optional[float]
    tag: str
    used: bool = False


def _labels(texts, layers: Iterable[str], k: float):
    """Etiquetas de medida (con el caudal y el nº de tramo de su grupo), de rejilla y caudales sueltos."""
    lay = set(layers)
    tx = [t for t in texts if t.layer in lay]
    sizes, grilles, flows, grille_sizes = [], [], [], []
    for t in tx:
        m = RE_SIZE.match(t.text)
        if m:
            sizes.append((t, float(m.group(1)), float(m.group(2)), "rectangular"))
            continue
        m = RE_DIAM.match(t.text)
        if m:
            sizes.append((t, float(m.group(1)), 0.0, "circular"))
            continue
        m = RE_GRILLE.match(t.text)
        if m:
            grilles.append((t, m.group(1).replace(" ", "-").upper(), _num(m.group(2))))
            continue
        m = RE_FLOW.match(t.text)
        if m:
            flows.append(t)
            continue
        if "rejilla" in t.text.lower():
            m = RE_GRILLE_SIZE.search(t.text)
            if m:
                grille_sizes.append(f"{m.group(1)}x{m.group(2)}")
    out = []
    for t, a, b, shape in sizes:
        h = t.height or 1.0
        # el caudal del grupo: el «m3/h» más cercano, a menos de 4 alturas de texto (la línea de debajo; el
        # centro de cada línea se estima por su número de letras y se aleja en horizontal)
        f = min(flows, key=lambda q: math.dist(q.pos, t.pos), default=None)
        flow = _num(RE_FLOW.match(f.text).group(1)) if f is not None and math.dist(f.pos, t.pos) < 4 * h else None
        # el nº de tramo: un número solo en la línea de encima (a menos de 4 alturas)
        tag = ""
        cands = [q for q in tx if q.text.strip().isdigit() and math.dist(q.pos, t.pos) < 4 * h
                 and q.pos[1] > t.pos[1] + 0.5 * h]
        if cands:
            tag = min(cands, key=lambda q: math.dist(q.pos, t.pos)).text.strip()
        out.append(_Label((t.pos[0] / k, t.pos[1] / k), a, b, shape, flow, tag))
    gl = [((t.pos[0] / k, t.pos[1] / k), name, flow) for t, name, flow in grilles]
    loose = [((t.pos[0] / k, t.pos[1] / k), _num(RE_FLOW.match(t.text).group(1))) for t in flows]
    return out, gl, loose, grille_sizes


# ------------------------------------------------------------------ piezas del dibujo
@dataclass
class _Piece:
    """Trozo de eje sacado del dibujo (mm del dibujo): recto entre dos caras, codo o reducción."""
    kind: str                  # recto | codo | reduccion
    a: Pt
    b: Pt
    w: float                   # ancho dibujado (en a)
    w2: float = 0.0            # ancho en b (reducción)
    corner: Optional[Pt] = None   # codo: esquina donde se cortan las tangentes


def _drop_overlaps(lines, tol):
    """Quita las parejas de líneas que se tapan (lado de unión de dos piezas, dibujado dos veces)."""
    keep = [True] * len(lines)
    for i, (a, b) in enumerate(lines):
        for j in range(i + 1, len(lines)):
            c, d = lines[j]
            u, v = _unit(_sub(b, a)), _unit(_sub(d, c))
            if abs(_cross(u, v)) > math.sin(ANG_TOL):
                continue
            t1, s1 = _proj(c, a, b)
            t2, s2 = _proj(d, a, b)
            if abs(s1) > tol or abs(s2) > tol:
                continue
            L, L2 = math.dist(a, b), math.dist(c, d)
            lo, hi = max(0.0, min(t1, t2)), min(L, max(t1, t2))
            if hi - lo > 0.5 * min(L, L2):
                if L > 1.5 * L2:
                    keep[j] = False          # tapa de un ramal apoyada en la cara del principal: solo la tapa
                elif L2 > 1.5 * L:
                    keep[i] = False
                else:
                    keep[i] = keep[j] = False
    return [ln for ln, k in zip(lines, keep) if k]


def _covered(ln, others, tol) -> bool:
    """¿La línea coincide (colineal y solapada más de la mitad) con alguna de ``others``?"""
    a, b = ln
    L = math.dist(a, b)
    for c, d in others:
        u, v = _unit(_sub(b, a)), _unit(_sub(d, c))
        if abs(_cross(u, v)) > math.sin(ANG_TOL):
            continue
        t1, s1 = _proj(c, a, b)
        t2, s2 = _proj(d, a, b)
        if abs(s1) > tol or abs(s2) > tol:
            continue
        lo, hi = max(0.0, min(t1, t2)), min(L, max(t1, t2))
        if hi - lo > 0.5 * min(L, math.dist(c, d)):
            return True
    return False


def _drop_axes(lines, tol):
    """Quita las líneas de eje (Revit dibuja el eje del conducto entre sus dos caras): una línea con una
    paralela a cada lado a la misma distancia y solapadas con ella. Devuelve (caras, ejes)."""
    axes = set()
    for i, (a, b) in enumerate(lines):
        L = math.dist(a, b)
        dist = {1: [], -1: []}
        for j, (c, d) in enumerate(lines):
            if i == j:
                continue
            u, v = _unit(_sub(b, a)), _unit(_sub(d, c))
            if abs(_cross(u, v)) > math.sin(ANG_TOL):
                continue
            t1, s1 = _proj(c, a, b)
            t2, s2 = _proj(d, a, b)
            if abs(s1 - s2) > tol or abs(s1) < tol:
                continue
            lo, hi = max(0.0, min(t1, t2)), min(L, max(t1, t2))
            if hi - lo > 0.5 * L:
                dist[1 if s1 > 0 else -1].append(abs(s1))
        if any(abs(x - y) <= tol for x in dist[1] for y in dist[-1]):
            axes.add(i)
    return [ln for i, ln in enumerate(lines) if i not in axes], [lines[i] for i in sorted(axes)]


def _pair_lines(lines, wmin, wmax, tol, inward=None):
    """Empareja caras paralelas enfrentadas → piezas rectas (eje en el medio, ancho = separación).
    ``inward``: lado interior de las caras que vienen de un contorno cerrado (la pareja tiene que estar
    hacia dentro; así no se empareja la cara de fuera de un conducto con la de fuera del de al lado)."""
    inward = inward or {}
    pieces = []
    n = len(lines)
    best: Dict[Tuple[int, int], Tuple[float, int]] = {}
    for i in range(n):
        a, b = lines[i]
        L = math.dist(a, b)
        for j in range(n):
            if i == j:
                continue
            c, d = lines[j]
            u, v = _unit(_sub(b, a)), _unit(_sub(d, c))
            if abs(_cross(u, v)) > math.sin(ANG_TOL):
                continue
            t1, s1 = _proj(c, a, b)
            t2, s2 = _proj(d, a, b)
            s = (s1 + s2) / 2
            if not (wmin <= abs(s) <= wmax) or abs(s1 - s2) > tol:
                continue
            lo, hi = max(0.0, min(t1, t2)), min(L, max(t1, t2))
            ov = hi - lo
            if ov < max(0.25 * min(L, math.dist(c, d)), tol):
                continue
            side = 1 if s > 0 else -1
            ni = inward.get(lines[i])
            if ni is not None and _dot(ni, (-u[1], u[0])) * side < 0:
                continue                        # la otra cara queda por fuera de este contorno
            nj = inward.get(lines[j])
            if nj is not None and _dot(nj, (-u[1], u[0])) * side > 0:
                continue
            key = (i, side)
            if key not in best or abs(s) < best[key][0]:
                best[key] = (abs(s), j)
    done = set()
    for (i, side), (w, j) in best.items():
        # pareja mutua: j también tiene a i como la cara más cercana de su lado
        back = [k for k, (ww, jj) in best.items() if k[0] == j and jj == i]
        if not back or (min(i, j), max(i, j)) in done:
            continue
        done.add((min(i, j), max(i, j)))
        a, b = lines[i]
        c, d = lines[j]
        t1, s1 = _proj(c, a, b)
        t2, s2 = _proj(d, a, b)
        L = math.dist(a, b)
        lo, hi = max(0.0, min(t1, t2)), min(L, max(t1, t2))
        u = _unit(_sub(b, a))
        nrm = (-u[1], u[0])
        s = (s1 + s2) / 2
        p0 = (a[0] + u[0] * lo + nrm[0] * s / 2, a[1] + u[1] * lo + nrm[1] * s / 2)
        p1 = (a[0] + u[0] * hi + nrm[0] * s / 2, a[1] + u[1] * hi + nrm[1] * s / 2)
        pieces.append(_Piece("recto", p0, p1, abs(s)))
    return pieces


def _pair_arcs(arcs, wmin, wmax, tol):
    """Codos: dos arcos concéntricos → eje en arco (de él se guarda la esquina de las tangentes)."""
    pieces = []
    used = set()
    # cada arco con el concéntrico más separado (así el arco de eje, en medio, se queda sin pareja)
    order = []
    for i, a in enumerate(arcs):
        for j, b in enumerate(arcs):
            if j > i:
                order.append((-abs(a.r - b.r), i, j))
    order.sort()
    for _, i, j in order:
        a, b = arcs[i], arcs[j]
        if True:
            if i in used or j in used:
                continue
            if math.dist(a.c, b.c) > max(tol * 4, 0.02 * max(a.r, b.r)):
                continue
            w = abs(a.r - b.r)
            if not (wmin <= w <= wmax):
                continue
            a0, a1 = max(a.a0, b.a0), min(a.a1, b.a1)
            if a1 - a0 < math.radians(10):
                # prueba con una vuelta de diferencia
                a0, a1 = max(a.a0, b.a0 + 2 * math.pi), min(a.a1, b.a1 + 2 * math.pi)
                if a1 - a0 < math.radians(10):
                    a0, a1 = max(a.a0 + 2 * math.pi, b.a0), min(a.a1 + 2 * math.pi, b.a1)
                    if a1 - a0 < math.radians(10):
                        continue
            used |= {i, j}
            c = ((a.c[0] + b.c[0]) / 2, (a.c[1] + b.c[1]) / 2)
            r = (a.r + b.r) / 2
            p0 = (c[0] + r * math.cos(a0), c[1] + r * math.sin(a0))
            p1 = (c[0] + r * math.cos(a1), c[1] + r * math.sin(a1))
            th = a1 - a0
            corner = None
            if th < math.radians(175):
                rr = r / math.cos(th / 2)
                corner = (c[0] + rr * math.cos(a0 + th / 2), c[1] + rr * math.sin(a0 + th / 2))
            pieces.append(_Piece("codo", p0, p1, w, w, corner))
    return pieces, used


# ------------------------------------------------------------------ escala
def _guess_scale(widths: List[float], labels: List[_Label], grille_rects: List[Tuple[float, float]],
                 grille_sizes: List[str]) -> Tuple[float, str]:
    """Escala del dibujo de instalación: la que hace que más anchos dibujados coincidan con alguna medida
    de las etiquetas (o con la medida de rejilla escrita en el plano)."""
    known = sorted({lb.w for lb in labels} | {lb.h for lb in labels if lb.h})
    gs = []
    for s in grille_sizes:
        a, b = s.split("x")
        gs.append((float(a), float(b)))
    if not known and not gs:
        return 1.0, "sin etiquetas de medida: se supone 1 (CONFIRMAR)"
    score = {}
    for k in ESCALAS:
        n = 0
        for w in widths:
            r = w / k
            if any(abs(r - x) <= 0.03 * x + 10 for x in known):
                n += 1
        for L, W in grille_rects:
            if any(abs(L / k - a) <= 0.03 * a + 10 and abs(W / k - b) <= 0.03 * b + 10 for a, b in gs):
                n += 2
        score[k] = n
    k = max(score, key=lambda x: (score[x], -abs(math.log(x))))
    tot = len(widths) + 2 * len(grille_rects)
    return k, f"deducida de las etiquetas: {score[k]} de {tot} anchos coinciden a escala {k:g} (CONFIRMAR)"


# ------------------------------------------------------------------ lectura
def read(d, roles: Dict[str, List[str]], window: Optional[Tuple[float, float, float, float]] = None,
         escala: Optional[float] = None) -> AsBuilt:
    """Reconstruye la red de conductos y las rejillas de las capas de ``roles`` (ver :func:`guess_layers`).

    ``window`` = (xmin, ymin, xmax, ymax) en mm del dibujo: solo lo que cae dentro (p. ej. la copia del plano
    que tiene la instalación). ``escala`` fuerza la escala del dibujo de instalación; si no se da, se deduce.
    """
    ab = AsBuilt()

    def inwin(p):
        return window is None or (window[0] <= p[0] <= window[2] and window[1] <= p[1] <= window[3])

    lab_layers = roles.get("etiquetas", [])
    texts = [t for t in d.texts if inwin(t.pos)]
    # primero, sin escala, para deducirla
    raw: Dict[str, dict] = {}
    all_widths: List[float] = []
    all_grilles: List[Tuple[float, float]] = []
    for sis in ("extraccion", "impulsion"):
        pls = []
        for name in roles.get(sis, []):
            for pl in d.layers.get(name, []):
                if all(inwin(p) for p in pl):
                    pls.append(pl)
        if not pls:
            continue
        r = _scan(pls)
        raw[sis] = r
        all_widths += [p.w for p in r["pieces"] if p.kind == "recto" and math.dist(p.a, p.b) >= p.w]
        all_grilles += [(L, W) for _, _, L, W in r["grilles"]]
    labels0, _, _, gsizes = _labels(texts, lab_layers, 1.0)
    if escala:
        ab.escala, ab.escala_src = float(escala), "elegida por el técnico"
    else:
        ab.escala, ab.escala_src = _guess_scale(all_widths, labels0, all_grilles, gsizes)
    k = ab.escala
    labels, glabels, loose, gsizes = _labels(texts, lab_layers, k)
    nt = nr = ne = 0
    for sis, r in raw.items():
        tramos, nt = _build(r["pieces"], k, sis, nt, ab.avisos, labels)
        ab.tramos += tramos
        for c, ax, L, W in r["grilles"]:
            nr += 1
            pos = (c[0] / k, c[1] / k)
            t, q = _nearest_tramo(tramos, pos)
            rj = Rejilla(f"R{nr}", sis, q if t else pos, f"{_round5(L / k):.0f}x{_round5(W / k):.0f}",
                         giro_deg=math.degrees(math.atan2(ax[1], ax[0])), tramo=t.id if t else "")
            if t is not None:
                off = math.dist(pos, q)
                # centrada en el eje (aunque sea más ancha que el conducto) = abajo; desplazada a un lado = lateral
                rj.cara = "abajo" if off <= 50 or off + (W / k) / 2 <= t.ancho_mm / 2 + 25 else "lateral"
            if t is None:
                ab.avisos.append(f"Rejilla {rj.id} en ({pos[0]:.0f}, {pos[1]:.0f}) no está sobre ningún conducto.")
            ab.rejillas.append(rj)
        for c, L, W in r["equipos"]:
            if any(math.dist(e.pos, (c[0] / k, c[1] / k)) < 50 for e in ab.equipos):
                continue                    # el mismo equipo dibujado dos veces
            ne += 1
            ab.equipos.append(Equipo(f"E{ne}", sis, (c[0] / k, c[1] / k), f"{L / k:.0f}x{W / k:.0f}"))
        for c, what in r["dudas"]:
            ab.avisos.append(f"{SISTEMAS[sis]}: {what} en ({c[0] / k:.0f}, {c[1] / k:.0f}): no sé qué es; revísalo.")
    _grille_flows(ab.rejillas, glabels, loose)
    _loose_ends(ab)
    for e in ab.equipos:
        near = [t for t in texts if math.dist((t.pos[0] / k, t.pos[1] / k), e.pos) < 4000]
        near.sort(key=lambda t: math.dist((t.pos[0] / k, t.pos[1] / k), e.pos))
        e.texto = " · ".join(t.text for t in near[:3])
    return ab


def _scan(pls) -> dict:
    """Separa rejillas, equipos, reducciones, codos y caras de conducto (todo en mm del dibujo)."""
    tol = TOL_DRAW
    polys = [_clean(pl, 0.5) for pl in pls]
    rects = []
    circles = []
    others = []
    for idx, (pts, closed) in enumerate(polys):
        if closed and len(pts) == 4:
            r = _rect_of(pts, tol)
            if r:
                rects.append((idx, pts, r))
                continue
        if closed and len(pts) >= 8:
            c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
            rs = [math.dist(c, p) for p in pts]
            if max(rs) - min(rs) < 0.05 * max(rs):
                circles.append((c, max(rs)))
                continue
        others.append(idx)
    # equipos: rectángulo con un círculo (o una cruz) en el centro
    equipos, skip = [], set()
    for idx, pts, (c, ax, L, W) in rects:
        if any(_inside(cc, pts) and r < W / 2 for cc, r in circles):
            equipos.append((c, L, W))
            skip.add(idx)
    # piezas de cada polilínea
    lines, arcs, traps, symbols = [], [], [], []
    inward: Dict[Tuple[Pt, Pt], Pt] = {}
    rect_lines: Dict[int, List[int]] = {}
    for idx, (pts, closed) in enumerate(polys):
        if idx in skip:
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        if len(pts) < 2:
            continue
        diag = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
        if diag < 2 * W_MIN * 0.5:          # flechas, marcas: demasiado pequeñas para ser conducto
            symbols.append(idx)
            continue
        if closed and len(pts) == 4 and not _rect_of(pts, tol):
            tz = _trapezoid(pts)
            if tz:
                traps.append(tz)
                continue
        if closed and len(pts) >= 8 and any(abs(math.dist(c, pts[0]) - r) < 1 for c, r in circles):
            continue
        ls, ars = _split_poly(pts, closed, tol)
        side = 0
        if closed:
            # cara de un contorno cerrado: se sabe hacia dónde queda el interior
            area2 = sum(_cross(pts[q], pts[(q + 1) % len(pts)]) for q in range(len(pts)))
            side = 1 if area2 > 0 else -1
        elif len(ls) >= 2 and not ars:
            # polilínea abierta en U (Revit: conducto con un extremo abierto): si gira siempre hacia el
            # mismo lado, el interior queda en ese lado
            turns = [_cross(_unit(_sub(ls[q][1], ls[q][0])), _unit(_sub(ls[q + 1][1], ls[q + 1][0])))
                     for q in range(len(ls) - 1)]
            if all(t > 0.5 for t in turns):
                side = 1
            elif all(t < -0.5 for t in turns):
                side = -1
        if side:
            for a, b in ls:
                u = _unit(_sub(b, a))
                left = (-u[1], u[0])
                inward[(a, b)] = left if side > 0 else (-left[0], -left[1])
        if closed and len(pts) == 4:
            rect_lines[idx] = list(range(len(lines), len(lines) + len(ls)))
        lines += ls
        arcs += ars
    # rejillas: rectángulo encima de un conducto (sus caras no coinciden con las del conducto y hay caras
    # paralelas más largas a los dos lados de su centro)
    grilles, gl, grille_idx = [], set(), set()
    for idx, pts, (c, ax, L, W) in rects:
        if idx in skip or idx not in rect_lines:
            continue
        own = set(rect_lines[idx])
        sides = {1: False, -1: False}
        for li, (a, b) in enumerate(lines):
            if li in own:
                continue
            u = _unit(_sub(b, a))
            if abs(_cross(u, ax)) > math.sin(ANG_TOL) or math.dist(a, b) < 1.4 * L:
                continue
            t, _ = _proj(c, a, b)
            s = _cross(ax, _sub(a, c))             # lado respecto al eje del rectángulo (no al de la línea)
            if not (-tol <= t <= math.dist(a, b) + tol) or abs(s) < tol:
                continue
            # ninguna cara del rectángulo coincide con esta línea
            if any(abs(_proj(p, a, b)[1]) < tol for p in pts):
                sides = {1: False, -1: False}
                break
            if abs(s) <= 1.5 * L:
                sides[1 if s > 0 else -1] = True
        if sides[1] and sides[-1]:
            grilles.append((c, ax, L, W))
            grille_idx.add(idx)
            gl |= own
    # fuera también lo dibujado dentro de cada rejilla (lamas)
    def in_grille(p):
        for c, ax, L, W in grilles:
            t, s = _dot(_sub(p, c), ax), _cross(ax, _sub(p, c))
            if abs(t) <= L / 2 + tol and abs(s) <= W / 2 + tol:
                return True
        return False
    lines = [ln for i, ln in enumerate(lines) if i not in gl and not (in_grille(ln[0]) and in_grille(ln[1]))]
    lines = _drop_overlaps(lines, tol)
    # las caras de los extremos de los conductos que llegan a una reducción coinciden con sus lados
    # paralelos: no son caras de conducto
    tz_sides = []
    for m1, m2, w1, w2 in traps:
        u = _unit(_sub(m2, m1))
        for m, w in ((m1, w1), (m2, w2)):
            n = (-u[1], u[0])
            tz_sides.append(((m[0] - n[0] * w / 2, m[1] - n[1] * w / 2), (m[0] + n[0] * w / 2, m[1] + n[1] * w / 2)))
    lines = [ln for ln in lines if not _covered(ln, tz_sides, tol)]
    # una línea que queda dentro de otra pieza cerrada (la tapa de un ramal que Revit mete hasta el eje del
    # conducto principal, el eje dibujado) no es cara de conducto
    shells = [pts for idx, (pts, closed) in enumerate(polys)
              if closed and len(pts) >= 4 and idx not in skip and idx not in grille_idx]

    def buried(ln):
        # un tercio o más de la línea dentro de otra pieza (sin contar lo que va por su borde)
        a, b = ln
        n_in = 0
        for f in (0.1, 0.3, 0.5, 0.7, 0.9):
            m = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            for sh in shells:
                if _inside(m, sh) and min(_seg_dist(m, sh[q], sh[(q + 1) % len(sh)])
                                          for q in range(len(sh))) > tol:
                    n_in += 1
                    break
        return n_in >= 2
    lines = [ln for ln in lines if not buried(ln)]
    lines, axes = _drop_axes(lines, tol)
    pieces = _pair_lines(lines, W_MIN * 0.1, W_MAX * 100, tol, inward)   # anchos acotados luego, con la escala
    ap, _ = _pair_arcs(arcs, W_MIN * 0.1, W_MAX * 100, tol)
    pieces += ap
    for m1, m2, w1, w2 in traps:
        pieces.append(_Piece("reduccion", m1, m2, w1, w2))
    dudas = []
    if symbols:
        pass                                    # flechas de sentido y marcas: no son conducto
    return {"pieces": pieces, "grilles": grilles, "equipos": equipos, "dudas": dudas}


# ------------------------------------------------------------------ red
def _round5(x: float) -> float:
    return 5.0 * round(x / 5.0)


def _build(pieces: List[_Piece], k: float, sis: str, nt: int, avisos: List[str], labels=()):
    """Une las piezas en una red: nudos compartidos, tes y esquinas de codo; devuelve tramos (mm reales)."""
    tol = max(20.0, TOL_DRAW / k * 4)
    segs: List[List] = []           # [a, b, ancho] en mm reales
    for p in pieces:
        a, b = (p.a[0] / k, p.a[1] / k), (p.b[0] / k, p.b[1] / k)
        w, w2 = p.w / k, (p.w2 or p.w) / k
        if not (W_MIN <= w <= W_MAX) or (p.kind == "reduccion" and not (W_MIN <= w2 <= W_MAX)):
            continue
        if p.kind == "recto" and math.dist(a, b) < 0.25 * w:
            continue                # tira de unión o tapa vista de canto: no es tramo
        if p.kind == "codo" and p.corner is not None:
            c = (p.corner[0] / k, p.corner[1] / k)
            segs.append([a, c, w])
            segs.append([c, b, w])
        elif p.kind == "reduccion":
            m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            segs.append([a, m, w])
            segs.append([m, b, w2])
        else:
            segs.append([a, b, w])
    # quita rectos repetidos (el mismo eje sacado dos veces)
    uniq = []
    for s in segs:
        if not any(math.dist(s[0], u[0]) < tol and math.dist(s[1], u[1]) < tol or
                   math.dist(s[0], u[1]) < tol and math.dist(s[1], u[0]) < tol for u in uniq):
            uniq.append(s)
    segs = uniq
    # extremos sueltos: alargarlos hasta el eje del conducto al que llegan (te) o hasta otro extremo (codo
    # dibujado con líneas): como mucho medio ancho del otro + medio propio
    _join(segs, tol)
    # nudos: extremos a menos de tol son el mismo punto
    pts: List[Pt] = []

    def node(p):
        for i, q in enumerate(pts):
            if math.dist(p, q) <= tol:
                return i
        pts.append(p)
        return len(pts) - 1

    edges = []
    for a, b, w in segs:
        i, j = node(a), node(b)
        if i != j:
            edges.append((i, j, w))
    # partir por las tes: un nudo que cae en mitad de otro tramo
    changed = True
    while changed:
        changed = False
        for ei, (i, j, w) in enumerate(edges):
            for n, p in enumerate(pts):
                if n in (i, j):
                    continue
                t, s = _proj(p, pts[i], pts[j])
                if tol < t < math.dist(pts[i], pts[j]) - tol and abs(s) <= tol:
                    edges[ei:ei + 1] = [(i, n, w), (n, j, w)]
                    changed = True
                    break
            if changed:
                break
    # etiqueta de cada arista: la más cercana con su mismo ancho (un tramo cambia de alto sin cambiar de ancho)
    elab = [_edge_label(pts[i], pts[j], w, labels) for i, j, w in edges]
    # tramos: cadenas de aristas con el mismo ancho (y la misma medida de etiqueta) entre nudos de grado ≠ 2
    adj = defaultdict(list)
    for ei, (i, j, w) in enumerate(edges):
        adj[i].append(ei)
        adj[j].append(ei)
    seen = set()
    tramos: List[Tramo] = []
    ends: List[Tuple[int, int]] = []

    def stop(n, w):
        es = adj[n]
        if len(es) != 2 or abs(edges[es[0]][2] - edges[es[1]][2]) > 0.02 * w + 5:
            return True
        l0, l1 = elab[es[0]], elab[es[1]]
        return l0 is not None and l1 is not None and (l0.w, l0.h) != (l1.w, l1.h)

    for ei, (i, j, w) in enumerate(edges):
        if ei in seen:
            continue
        chain = [ei]
        seen.add(ei)
        # crecer hacia los dos lados
        for forward in (True, False):
            cur_n = j if forward else i
            while not stop(cur_n, w):
                nxt = [e for e in adj[cur_n] if e not in seen]
                if not nxt:
                    break
                e = nxt[0]
                seen.add(e)
                chain.append(e) if forward else chain.insert(0, e)
                a2, b2, _ = edges[e]
                cur_n = b2 if a2 == cur_n else a2
        # ordenar puntos
        seq_nodes = []
        if len(chain) == 1:
            seq_nodes = [i, j]
        else:
            e0, e1 = edges[chain[0]], edges[chain[1]]
            start = e0[0] if e0[0] not in (e1[0], e1[1]) else e0[1]
            seq_nodes = [start]
            for e in chain:
                a2, b2, _ = edges[e]
                seq_nodes.append(b2 if a2 == seq_nodes[-1] else a2)
        eje = [pts[n] for n in seq_nodes]
        # quitar vértices alineados
        eje2 = [eje[0]]
        for q in range(1, len(eje) - 1):
            if abs(_cross(_unit(_sub(eje[q], eje2[-1])), _unit(_sub(eje[q + 1], eje[q])))) > math.sin(ANG_TOL):
                eje2.append(eje[q])
        eje2.append(eje[-1])
        nt += 1
        ws = [edges[e][2] for e in chain]
        t = Tramo(f"T{nt}", sis, eje2, _round5(sum(ws) / len(ws)), None, medida_src="dibujo")
        labs = [(math.dist(pts[edges[e][0]], pts[edges[e][1]]), elab[e]) for e in chain if elab[e] is not None]
        if labs:
            lb = max(labs, key=lambda x: x[0])[1]
            lb.used = True
            t.ancho_mm, t.alto_mm = lb.w, (lb.h if lb.shape == "rectangular" else 0.0)
            t.caudal_m3h, t.etiqueta, t.medida_src = lb.flow, lb.tag, "etiqueta"
        else:
            avisos.append(f"Tramo {t.id} ({t.ancho_mm:.0f} de ancho, {t.longitud_m:.2f} m): no encuentro su "
                          "etiqueta de medida; ¿qué alto tiene?")
        tramos.append(t)
        ends.append((seq_nodes[0], seq_nodes[-1]))
    by_node = defaultdict(list)
    for t, (n0, n1) in zip(tramos, ends):
        by_node[n0].append(t.id)
        by_node[n1].append(t.id)
    for t, (n0, n1) in zip(tramos, ends):
        t.conecta = ([x for x in by_node[n0] if x != t.id], [x for x in by_node[n1] if x != t.id])
    return tramos, nt


def _join(segs, tol):
    """Alarga los extremos sueltos: hasta cortar el eje de otro conducto (te) o el de otro extremo suelto
    (esquina de un codo dibujado con líneas)."""
    def free(p, me):
        return not any(k != me and (math.dist(p, s[0]) <= tol or math.dist(p, s[1]) <= tol)
                       for k, s in enumerate(segs))

    for k, s in enumerate(segs):
        for end in (0, 1):
            p, q = s[end], s[1 - end]
            if not free(p, k):
                continue
            u = _unit(_sub(p, q))
            best = None
            for m, o in enumerate(segs):
                if m == k:
                    continue
                reach = o[2] / 2 + s[2] / 2 + tol
                # corte de la prolongación con el eje de o
                v = _sub(o[1], o[0])
                den = _cross(u, v)
                if abs(den) < 1e-9:
                    continue
                w0 = _sub(o[0], p)
                t = _cross(w0, v) / den             # avance desde p
                sv = _cross(w0, u) / den            # posición sobre o (0..1)
                if -tol <= t <= reach and -0.02 <= sv <= 1.02:
                    if best is None or t < best[0]:
                        best = (t, (p[0] + u[0] * t, p[1] + u[1] * t))
            if best and best[0] > tol / 4:
                s[end] = best[1]


def _loose_ends(ab: AsBuilt) -> None:
    """Aviso por cada extremo de tramo que no llega a otro tramo, a una rejilla ni a un equipo: puede ser
    una tapa de verdad o una unión que no se ha sabido leer (el técnico decide)."""
    for t in ab.tramos:
        for end, p in ((0, t.eje[0]), (1, t.eje[-1])):
            if t.conecta[end]:
                continue
            if any(r.tramo == t.id and math.dist(r.pos, p) < 1500 for r in ab.rejillas):
                continue
            if any(math.dist(e.pos, p) < 2000 for e in ab.equipos):
                continue
            ab.avisos.append(f"Tramo {t.id} ({t.medida}): el extremo en ({p[0]:.0f}, {p[1]:.0f}) no llega a "
                             "otro conducto, rejilla ni equipo. ¿Es una tapa o falta unirlo?")


def _nearest_tramo(tramos: List[Tramo], p: Pt):
    best, bq, bd = None, p, float("inf")
    for t in tramos:
        for i in range(len(t.eje) - 1):
            a, b = t.eje[i], t.eje[i + 1]
            L = math.dist(a, b)
            tt, s = _proj(p, a, b)
            tt = min(max(tt, 0.0), L)
            u = _unit(_sub(b, a))
            q = (a[0] + u[0] * tt, a[1] + u[1] * tt)
            dd = math.dist(p, q)
            if dd < bd:
                best, bq, bd = t, q, dd
    if best is None or bd > best.ancho_mm / 2 + 50:
        return None, p
    return best, bq


def _edge_label(a: Pt, b: Pt, w: float, labels) -> Optional[_Label]:
    """Etiqueta de medida más cercana a la arista a-b (a menos de LABEL_DIST) cuyo ancho coincide con el
    dibujado (±3 % + 10 mm)."""
    best, bd = None, LABEL_DIST
    for lb in labels:
        if abs(lb.w - w) > 0.03 * lb.w + 10:
            continue
        d = _seg_dist(lb.pos, a, b)
        if d <= bd:
            best, bd = lb, d
    return best


def _seg_dist(p, a, b):
    L = math.dist(a, b)
    if L < 1e-9:
        return math.dist(p, a)
    t, s = _proj(p, a, b)
    if t < 0:
        return math.dist(p, a)
    if t > L:
        return math.dist(p, b)
    return abs(s)


def _grille_flows(rejillas: List[Rejilla], glabels, loose) -> None:
    """Nombre y caudal de cada rejilla: etiqueta «RR-03 (1193 m3/h)» más cercana (cada una vale para una)."""
    free = list(glabels)
    for rj in sorted(rejillas, key=lambda r: min((math.dist(r.pos, g[0]) for g in free), default=0)):
        if not free:
            break
        g = min(free, key=lambda g: math.dist(rj.pos, g[0]))
        if math.dist(rj.pos, g[0]) <= LABEL_DIST:
            rj.nombre, rj.caudal_m3h = g[1], g[2]
            free.remove(g)
    for rj in rejillas:
        if rj.caudal_m3h is None and loose:
            q = min(loose, key=lambda f: math.dist(rj.pos, f[0]))
            if math.dist(rj.pos, q[0]) <= LABEL_DIST / 2:
                rj.caudal_m3h = q[1]


# ------------------------------------------------------------------ red de RedAire y medición
def to_network(ab: AsBuilt, sistema: str, settings=None):
    """Red de :mod:`core.model` del sistema pedido: ejes, medidas bloqueadas (las de la etiqueta o, sin
    alto, solo el ancho) y rejillas como terminales con su caudal (m³/h → l/s). Las rejillas que caen en
    mitad de un tramo lo parten. Devuelve (red, avisos)."""
    from .model import Network, Settings, seg_key
    avisos = []
    st = settings or Settings()
    tr = [t for t in ab.tramos if t.sistema == sistema]
    rj = [r for r in ab.rejillas if r.sistema == sistema]
    lines, locks = [], {}
    for t in tr:
        for i in range(len(t.eje) - 1):
            lines.append((t.eje[i] + (0.0,), t.eje[i + 1] + (0.0,)))
    net = Network.from_lines(lines, st, split_points=[r.pos + (0.0,) for r in rj])
    for seg in net.segments.values():
        a, b = net.nodes[seg.n1].xyz, net.nodes[seg.n2].xyz
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        t, _ = _nearest_tramo(tr, m)
        if t is None:
            continue
        if t.alto_mm == 0:
            locks[seg_key(a, b)] = f"Ø{t.ancho_mm:.0f}"
        elif t.alto_mm:
            locks[seg_key(a, b)] = f"{t.ancho_mm:.0f}x{t.alto_mm:.0f}"
        else:
            locks[seg_key(a, b)] = f"{t.ancho_mm:.0f}x?"
    net.lock_sizes(locks)
    for r in rj:
        if r.caudal_m3h is None:
            avisos.append(f"Rejilla {r.nombre or r.id}: sin caudal en el plano; ¿cuánto lleva?")
            continue
        try:
            net.add_terminal(r.pos + (0.0,), r.caudal_m3h / 3.6, kind="rejilla", name=r.nombre or r.id,
                             size=r.medida or None)
        except ValueError as e:
            avisos.append(str(e))
    return net, avisos


def measure(ab: AsBuilt, cfg: Optional[dict] = None) -> dict:
    """Recuento rápido de materiales, sin calcular la red: chapa por tramo (UNE 100716: S = 2(A+B)·L,
    rectos en piezas de taller y cada pieza ≥ 1 m²; circular, UNE 100717 en ml) y rejillas por medida.

    No mide aún codos, tes ni reducciones como piezas (eso lo hace la medición UNE de la red calculada,
    ``measure_une.measure``); lo dice en ``avisos``. Devuelve m2_rect, ml_circ, por_medida, rejillas
    (Counter (sistema, medida) → nº), piezas (líneas de medición) y avisos."""
    from .data import DEFAULTS
    from .measure_une import UT_VALUES, piece_length, rect_pieces, _piece
    c = cfg or DEFAULTS
    m = c.get("une100716", {})
    ut = UT_VALUES.get(m.get("union", "vaina"), m.get("union_m", 0.024))
    lp = piece_length(c)
    min_rest = m.get("min_rest_length", 0.30)
    pieces, avisos = [], []
    m2, ml = 0.0, 0.0
    por = defaultdict(float)
    for t in ab.tramos:
        L = t.longitud_m
        if t.alto_mm is None:
            avisos.append(f"{t.id}: sin alto, no se mide (dime su medida)")
            continue
        if t.alto_mm == 0:
            ml += L
            por[(t.sistema, t.medida)] += L
            continue
        perim = 2 * (t.ancho_mm + t.alto_mm) / 1000.0
        for li, note in rect_pieces(L, lp, min_rest):
            p = _piece("recto", t.id, t.medida, perim, li, ut, note)
            pieces.append(p)
            m2 += p.s
            por[(t.sistema, t.medida)] += p.s
    rej = Counter((r.sistema, r.medida or "?") for r in ab.rejillas)
    avisos.append("Recuento rápido: codos, tes y reducciones se miden como tramo recto por su eje; la medición "
                  "UNE por piezas sale al calcular la red.")
    return {"m2_rect": m2, "ml_circ": ml, "por_medida": dict(por), "rejillas": rej, "piezas": pieces,
            "avisos": avisos}
