# SPDX-License-Identifier: GPL-3.0-or-later
"""Imán de rejillas: dónde y cómo queda una rejilla al acercar el ratón a un conducto.

Python puro (la herramienta de FreeCAD está en ``gui/magnet_tool.py``). Dado el rayo del
ratón y los tramos rectos calculados, devuelve la cara del conducto que «atrae» la rejilla,
su posición a lo largo del eje (en pasos), su medida y si se puede poner.

Caras
-----
* **lateral** (izquierda/derecha, mirando de a hacia b): rejilla vertical; en rectangular su
  alto ≤ alto del conducto − 50 mm (regla del solver).
* **arriba / abajo**: rejilla horizontal; en rectangular su lado transversal ≤ ancho − 50 mm.
  En planta el ratón cae dentro del conducto: se usa la preferida (abajo; la tecla T cambia).
  En circular solo abajo.
* **frontal**: al final libre de un conducto (ratón más allá del extremo).

Reglas para el color (criterios RedAire, como en el solver):
* rojo: no cabe ninguna medida del modelo, o se solapa con otra rejilla del conducto
  (se deja un hueco de ``GAP_MM`` entre rejillas);
* ámbar: se puede poner pero el recto desde la pieza anterior (codo, te, reducción) es menor
  que k × lado mayor (k = 1,5) en impulsión/expulsión;
* verde: bien.
La rejilla queda al final de un cuello de ``COLLAR_MM`` desde la cara del conducto.

Puntos de anclaje (como EasyDuct)
---------------------------------
Al acercar la rejilla, la cara del conducto muestra sus puntos de anclaje: el primero posible (pegado
a la pieza o rejilla anterior), el primero con recto suficiente tras la pieza anterior (k × lado mayor,
en impulsión/expulsión), el centro del hueco libre y el último posible. Cerca de uno de ellos
(``ANCHOR_PULL_MM``) la rejilla se engancha a él; entre medias va en pasos de ``STEP_MM``.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

Vec = Tuple[float, float, float]

STEP_MM = 50.0
COLLAR_MM = 100.0
GAP_MM = 100.0
K_CLEAR = 1.5
SIDE_MARGIN_MM = 50.0
ANCHOR_PULL_MM = 150.0          # radio de atracción de los puntos de anclaje (a lo largo del eje)

FACES = ("lateral izquierda", "lateral derecha", "arriba", "abajo", "frontal")
OPPOSITE = {"lateral izquierda": "lateral derecha", "lateral derecha": "lateral izquierda",
            "arriba": "abajo", "abajo": "arriba"}


@dataclass
class End:
    """Qué hay en un extremo del tramo."""
    kind: str = "pieza"          # libre | pieza | rejilla
    half: float = 0.0            # rejilla: medio largo (mm) a lo largo de este conducto
    name: str = ""
    face: str = ""               # rejilla: cara en la que está (para poner otra enfrente)
    double: bool = False         # rejilla: ya tiene otra enfrente (cruz)


@dataclass
class Duct:
    """Tramo recto (eje a → b en el sentido del aire, medidas en mm)."""
    a: Vec
    b: Vec
    shape: str                   # rectangular | circular | oval
    w: float                     # ancho (circular: Ø)
    h: float                     # alto (circular: Ø)
    end_a: End = field(default_factory=End)
    end_b: End = field(default_factory=End)
    positive: bool = True        # impulsión/expulsión: cuenta la distancia a piezas
    ref: object = None           # lo que quiera la GUI (objeto línea, red...)
    name: str = ""

    @property
    def length(self) -> float:
        return _len(_sub(self.b, self.a))


@dataclass
class Snap:
    duct: int
    face: str
    along: float                 # mm desde a
    axis_point: Vec              # punto del eje donde sale el cuello (o el extremo, frontal)
    center: Vec                  # centro de la rejilla (punto del terminal)
    normal: Vec                  # hacia donde sopla
    u: Vec                       # dirección del eje
    t: Vec                       # dirección transversal de la rejilla (su «alto»)
    L: float                     # largo de la rejilla (a lo largo del conducto o del lado ancho)
    H: float                     # alto
    size: str
    corners: List[Vec]
    neck: Optional[Tuple[Vec, Vec]]
    status: str                  # ok | aviso | mal
    reasons: List[str] = field(default_factory=list)
    anchors: List[Tuple[str, Vec]] = field(default_factory=list)   # (nombre, punto en la cara)
    anchor: str = ""             # el anclaje enganchado ("" si va por pasos)
    opposite: bool = False       # enfrente de otra rejilla, en la misma te (cruz)
    guides: List[Tuple[Vec, Vec]] = field(default_factory=list)   # líneas guía de alineación (de, a)

    @property
    def text(self) -> str:
        s = f"{self.face} · {self.size or 'sin medida'} · a {self.along / 1000:.2f} m del inicio"
        s = s.replace(".", ",")
        return s + ("" if not self.reasons else " — " + "; ".join(self.reasons))


# ------------------------------------------------------------------ vectores
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b, k=1.0):
    return (a[0] + k * b[0], a[1] + k * b[1], a[2] + k * b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _len(v):
    return math.sqrt(_dot(v, v))


def _unit(v):
    m = _len(v)
    return (v[0] / m, v[1] / m, v[2] / m) if m > 1e-12 else (0.0, 0.0, 0.0)


def frame(u: Vec) -> Tuple[Vec, Vec]:
    """(izquierda horizontal, arriba) de un eje u; en un montante, (X, Y)."""
    s = (-u[1], u[0], 0.0)
    if math.hypot(s[0], s[1]) < 1e-6:
        return (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)
    s = _unit(s)
    up = _unit(_cross(u, s))
    if up[2] < 0:
        up = (-up[0], -up[1], -up[2])
    return s, up


def ray_axis(o: Vec, d: Vec, a: Vec, u: Vec) -> Tuple[float, float, float]:
    """Rayo o + r·d y recta a + s·u: (s, r, distancia) de los puntos más próximos."""
    w0 = _sub(o, a)
    aa, bb, cc = _dot(d, d), _dot(d, u), _dot(u, u)
    dd, ee = _dot(d, w0), _dot(u, w0)
    den = aa * cc - bb * bb
    if abs(den) < 1e-12:                 # rayo paralelo al eje
        s, r = ee / cc, 0.0
    else:
        r = (bb * ee - cc * dd) / den
        s = (aa * ee - bb * dd) / den
    p = _add(o, d, r)
    q = _add(a, u, s)
    return s, r, _len(_sub(p, q))


# ------------------------------------------------------------------ imán
SizeFn = Callable[[str, Duct, bool], Optional[Tuple[float, float, str]]]


def pick(ducts: Sequence[Duct], o: Vec, d: Vec, tol: float) -> Optional[Tuple[int, float, Vec]]:
    """Tramo más cercano al rayo: (índice, s sin recortar, desplazamiento rayo − eje)."""
    best = None
    d = _unit(d)
    for i, du in enumerate(ducts):
        L = du.length
        if L < 1.0:
            continue
        u = _unit(_sub(du.b, du.a))
        s, r, dist = ray_axis(o, d, du.a, u)
        over = max(-s, s - L, 0.0)           # fuera del tramo: cuenta lo que sobresale del extremo
        reach = max(du.w, du.h) / 2 + tol
        score = math.hypot(dist, over)
        if score <= reach and (best is None or score < best[0]):
            sc = min(max(s, 0.0), L)
            p = _add(o, d, r)
            off = _sub(p, _add(du.a, u, sc))
            best = (score, i, s, off)
    return None if best is None else (best[1], best[2], best[3])


def snap(ducts: Sequence[Duct], o: Vec, d: Vec, tol: float, size_for: SizeFn, rotated: bool = False,
         inner_face: str = "abajo", step: float = STEP_MM, collar: float = COLLAR_MM,
         k_clear: float = K_CLEAR, others: Sequence[Tuple[str, Vec]] = ()) -> Optional[Snap]:
    """Cara, posición y estado de la rejilla para el ratón (rayo o + t·d). None si no hay conducto cerca.

    ``others``: terminales ya puestos [(nombre, punto)]: dan anclajes «alineada con …» (misma X o misma Y
    en planta, como las líneas de alineación de EasyDuct) y su línea guía."""
    hit = pick(ducts, o, d, tol)
    if hit is None:
        return None
    i, s_raw, off = hit
    du = ducts[i]
    L = du.length
    u = _unit(_sub(du.b, du.a))
    side, up = frame(u)
    circ = du.shape == "circular"
    vertical_duct = abs(u[2]) > 0.9
    # --- cara
    if s_raw < 0 and du.end_a.kind == "libre":
        face = "frontal"
    elif s_raw > L and du.end_b.kind == "libre":
        face = "frontal"
    else:
        cs, cu = _dot(off, side), _dot(off, up)
        ns, nu = cs / (du.w / 2), cu / (du.h / 2)
        if max(abs(ns), abs(nu)) < 1.0 and not vertical_duct:      # en planta: dentro del conducto
            face = "abajo" if circ else inner_face
        elif abs(ns) >= abs(nu) or vertical_duct:
            face = "lateral izquierda" if cs >= 0 else "lateral derecha"
        else:
            face = "arriba" if cu > 0 else "abajo"
            if circ and face == "arriba":
                face = "lateral izquierda" if cs >= 0 else "lateral derecha"
    reasons: List[str] = []
    status = "ok"
    sz = size_for(face, du, rotated)
    if sz is None:
        return _bad_snap(i, du, face, s_raw, u, side, up, collar, "ninguna medida del modelo cabe en esta cara")
    gL, gH, label = sz
    # --- frontal: en el extremo libre, de cara al eje
    if face == "frontal":
        at_b = s_raw > L
        p = du.b if at_b else du.a
        n = u if at_b else (-u[0], -u[1], -u[2])
        tdir = up if not vertical_duct else side
        sdir = _cross(n, tdir)
        corners = _rect(p, sdir, tdir, gL, gH)
        return Snap(i, face, L if at_b else 0.0, p, p, n, u, tdir, gL, gH, label, corners, None, "ok", [])
    # --- cara lateral, arriba o abajo
    if face.startswith("lateral"):
        n = side if face.endswith("izquierda") else (-side[0], -side[1], -side[2])
        half = (du.w if not vertical_duct else du.w) / 2
        tdir = up if not vertical_duct else (0.0, 0.0, 1.0)
    else:
        n = up if face == "arriba" else (-up[0], -up[1], -up[2])
        half = du.h / 2
        tdir = side
    along_len = gH if rotated else gL          # lo que ocupa a lo largo del conducto
    across = gL if rotated else gH
    lo, hi = along_len / 2, L - along_len / 2
    if du.end_a.kind == "rejilla":
        lo = max(lo, du.end_a.half + GAP_MM + along_len / 2)
    if du.end_b.kind == "rejilla":
        hi = min(hi, L - du.end_b.half - GAP_MM - along_len / 2)
    s = round(min(max(s_raw, 0.0), L) / step) * step
    anchors: List[Tuple[str, float]] = []
    hit_anchor = ""
    # enfrente de una rejilla ya puesta (cara contraria, misma te): p. ej. extracción de garaje a dos caras
    front = []
    for at, end in ((0.0, du.end_a), (L, du.end_b)):
        if end.kind == "rejilla" and not end.double and OPPOSITE.get(end.face) == face:
            front.append((f"enfrente de {end.name}" if end.name else "enfrente", at, end))
    near_front = [(abs(at - s_raw), nm, at) for nm, at, end in front if abs(at - s_raw) <= ANCHOR_PULL_MM + end.half]
    opposite = False
    if near_front:
        _, hit_anchor, s = min(near_front)
        opposite = True
        anchors = [(nm, at) for nm, at, _ in front]
    elif hi < lo:
        status = "mal"
        reasons.append("no cabe: se solapa con otra rejilla o el tramo es corto")
        s = min(max(s, 0.0), L)
    else:
        anchors = anchor_positions(du, lo, hi, along_len, k_clear) + [(nm, at) for nm, at, _ in front]
        anchors += align_positions(du, lo, hi, others)
        near = [(abs(a - s_raw), n, a) for n, a in anchors if abs(a - s_raw) <= ANCHOR_PULL_MM]
        if near:
            _, hit_anchor, s = min(near)
        s = min(max(s, lo), hi)
    if du.positive and du.end_a.kind == "pieza" and status != "mal" and not opposite:
        need = k_clear * max(du.w, du.h)
        if s - along_len / 2 < need - 1e-6:
            status = "aviso"
            reasons.append(f"recto desde la pieza anterior {max(s - along_len / 2, 0) / 1000:.2f} m < "
                           f"{k_clear:g} × lado mayor ({need / 1000:.2f} m)".replace(".", ","))
    axis_pt = _add(du.a, u, s)
    face_pt = _add(axis_pt, n, half)
    center = _add(face_pt, n, collar)
    corners = _rect(center, u, tdir, along_len, across)
    marks = [(nm, _add(_add(du.a, u, a), n, half)) for nm, a in anchors]
    sn = Snap(i, face, s, axis_pt, center, n, u, tdir, along_len, across, label, corners,
              (axis_pt, center), status, reasons, marks, hit_anchor, opposite)
    if hit_anchor.startswith("alineada con "):          # línea guía hasta el terminal con el que se alinea
        who = hit_anchor[len("alineada con "):].split(" (")[0]
        for nm, q in others:
            if nm == who:
                sn.guides.append((tuple(q), center))
    return sn


ALIGN_TOL_MM = 1.0


def align_positions(du: Duct, lo: float, hi: float, others: Sequence[Tuple[str, Vec]]) -> List[Tuple[str, float]]:
    """Puntos del tramo (mm desde a) a la misma X o a la misma Y, en planta, que otros terminales."""
    out: List[Tuple[str, float]] = []
    v = _sub(du.b, du.a)
    for nm, q in others:
        for k, ax in ((0, "X"), (1, "Y")):
            if abs(v[k]) < 0.3 * (_len(v) or 1.0):        # el tramo casi no avanza en ese eje
                continue
            t = (q[k] - du.a[k]) / v[k]
            s = t * _len(v)
            if lo - 1e-6 <= s <= hi + 1e-6:
                p = _add(du.a, _unit(v), s)
                if math.hypot(p[0] - q[0], p[1] - q[1]) > ALIGN_TOL_MM:    # no es el propio punto
                    out.append((f"alineada con {nm} ({ax})", s))
    return out


def anchor_positions(du: Duct, lo: float, hi: float, along_len: float,
                     k_clear: float = K_CLEAR) -> List[Tuple[str, float]]:
    """Puntos de anclaje de una cara (mm desde a): primero posible, primero con recto suficiente tras la
    pieza anterior (impulsión/expulsión), centro del hueco libre y último posible; sin repetidos."""
    out: List[Tuple[str, float]] = [("primero", lo)]
    if du.positive and du.end_a.kind == "pieza":
        ok = k_clear * max(du.w, du.h) + along_len / 2
        if lo < ok < hi:
            out.append(("recto suficiente", ok))
    out.append(("centro", (lo + hi) / 2))
    out.append(("último", hi))
    clean: List[Tuple[str, float]] = []
    for nm, a in out:
        if all(abs(a - b) > 25.0 for _, b in clean):
            clean.append((nm, a))
    return clean


def _rect(c: Vec, a: Vec, b: Vec, la: float, lb: float) -> List[Vec]:
    ha, hb = la / 2, lb / 2
    return [_add(_add(c, a, sa * ha), b, sb * hb) for sa, sb in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def _bad_snap(i, du, face, s_raw, u, side, up, collar, why) -> Snap:
    L = du.length
    s = min(max(s_raw, 0.0), L)
    n = side if face != "abajo" else (-up[0], -up[1], -up[2])
    axis_pt = _add(du.a, u, s)
    c = _add(axis_pt, n, max(du.w, du.h) / 2 + collar)
    return Snap(i, face, s, axis_pt, c, n, u, up, 300.0, 150.0, "", _rect(c, u, up, 300.0, 150.0), None, "mal", [why])


def rect_limit(face: str, du: Duct, rotated: bool) -> dict:
    """Límites de la rejilla en esa cara para elegir medida: {'max_h': …} o {'face': (w, h)}."""
    if face == "frontal":
        return {"face": (du.w, du.h)}
    if du.shape == "circular":
        return {"duct_d": du.w}
    room = (du.h if face.startswith("lateral") else du.w) - SIDE_MARGIN_MM
    return {"max_h": room} if not rotated else {"max_l": room}


def catalog_size(model: str, q: float, lwa: float, face: str, du: Duct, rotated: bool,
                 fixed: str = "") -> Optional[Tuple[float, float, str]]:
    """(largo, alto, medida) de catálogo para esa cara (mismas reglas que el solver). None si no cabe."""
    from . import terminals as tc
    if fixed:
        try:
            L, H = tc.parse_size(fixed)
            return L, H, fixed
        except ValueError:
            pass
    if not model or model == "manual" or model not in tc.catalogs():
        return 300.0, 150.0, ""                       # sin catálogo: solo para dibujar
    if tc.catalogs()[model].get("type") in ("boca", "difusor lineal"):   # de techo: abajo o en la punta
        if face not in ("abajo", "frontal"):
            return None
        sel = tc.select(model, q, None, lwa)
        if sel is None:
            return None
        L, H = tc.parse_size(sel.size)
        return L, H, sel.size
    lim = rect_limit(face, du, rotated)
    try:
        if "face" in lim:
            sel = tc.fit_size(model, q, lwa, face=lim["face"])
        elif "duct_d" in lim:
            sel = tc.select(model, q, None, lwa, duct_d=lim["duct_d"])
        elif "max_h" in lim:
            sel = tc.fit_size(model, q, lwa, max_h=lim["max_h"])
        else:                                          # girada: el largo va en vertical
            sel = tc.select(model, q, None, lwa)
            if sel is not None and tc.parse_size(sel.size)[0] > lim["max_l"]:
                sel = None
    except (KeyError, ValueError):
        sel = None
    if sel is None:
        return None
    L, H = tc.parse_size(sel.size)
    return L, H, sel.size


def split(ducts: List[Duct], sn: Snap, name: str = "") -> List[Duct]:
    """Tramos después de poner la rejilla: el tramo se parte en la te del cuello (o el extremo deja de ser libre)."""
    out = list(ducts)
    du = out[sn.duct]
    if sn.face == "frontal":
        if sn.along > 0:
            du.end_b = End("pieza", 0.0, "rejilla frontal")
        else:
            du.end_a = End("pieza", 0.0, "rejilla frontal")
        return out
    half = sn.L / 2
    p = sn.axis_point
    if sn.opposite:                          # enfrente de otra: la misma te pasa a cruz, no se parte nada
        from dataclasses import replace       # copias: deshacer vuelve a la lista anterior intacta
        for k, d in enumerate(out):
            ea = replace(d.end_a, double=True, half=max(d.end_a.half, half)) \
                if d.end_a.kind == "rejilla" and _len(_sub(d.a, p)) < 1.0 else d.end_a
            eb = replace(d.end_b, double=True, half=max(d.end_b.half, half)) \
                if d.end_b.kind == "rejilla" and _len(_sub(d.b, p)) < 1.0 else d.end_b
            if ea is not d.end_a or eb is not d.end_b:
                out[k] = replace(d, end_a=ea, end_b=eb)
        return out
    first = Duct(du.a, p, du.shape, du.w, du.h, du.end_a, End("rejilla", half, name, sn.face), du.positive, du.ref,
                 du.name)
    second = Duct(p, du.b, du.shape, du.w, du.h, End("rejilla", half, name, sn.face), du.end_b, du.positive, du.ref,
                  du.name)
    out[sn.duct:sn.duct + 1] = [first, second]
    return out
