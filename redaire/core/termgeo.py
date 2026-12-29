"""Geometría 3D de los terminales (rejillas, rejillas de conducto, difusores y tomas).

Python puro: devuelve primitivas (cajas y cilindros) con su origen y sus ejes; la parte
de FreeCAD (gui/objects.py) solo las construye. Así se puede probar sin FreeCAD.

Qué sale de catálogo y qué es representativo
--------------------------------------------
* **De catálogo**: la medida L×H de la rejilla, la placa del difusor (``plate``), el cuello
  del DF-RO (``neck``) y el tipo de montaje (en el extremo del conducto o sobre el lateral
  del conducto circular, 21-SVC/21-DVC).
* **Representativo (solo dibujo, no entra en cálculo ni en mediciones)**: ancho del marco,
  paso y grueso de las lamas, número de ranuras dibujadas y altura del plénum del difusor.
  Van en las constantes ``REPR_*`` de abajo para que se vean y se puedan cambiar.

Orientación: el eje z local de cada pieza es la normal de la cara vista (hacia el local);
x es el lado L y y el lado H.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from .geom import duct_frame

Vec = Tuple[float, float, float]
Frame = Tuple[Vec, Vec, Vec]

# --- constantes de DIBUJO (representativas, no de catálogo) ---------------------------
REPR_MARCO = 25.0          # ancho visto del marco (mm)
REPR_FONDO = 30.0          # fondo del marco (mm)
REPR_LAMA_PASO = 20.0      # separación entre lamas (mm)
REPR_LAMA_GRUESO = 3.0     # grueso de lama (mm)
REPR_PLACA = 15.0          # grueso de la placa del difusor (mm)
REPR_PLENUM = 150.0        # altura de plénum/cuello del difusor bajo el conducto (mm)
REPR_RANURAS_MAX = 36      # ranuras dibujadas como máximo en un difusor rotacional
REPR_SEPARACION_EXTREMO = 100.0   # rejilla de conducto: distancia de su borde al final del tubo (mm)
REPR_CHAPA = 2.0          # grueso de chapa dibujado (marco, tapa) (mm)
REPR_BISEL = 20.0         # rejilla de conducto: lo que sobresale el marco del tubo hasta la cara vista (mm, representativo)
REPR_BOCA = 30.0          # difusor con plenum: largo dibujado del cuello de la boca (mm)


@dataclass
class Prim:
    """Primitiva en coordenadas locales: caja o cilindro, colocada en origin con los ejes frame.

    box: params = (x0, y0, z0, dx, dy, dz, giro_z_grados)
    cyl: params = (radio, z0, altura)
    prism: params = (((x, y), ...), z0, altura) — perfil cerrado en XY extruido según z
    """
    kind: str
    origin: Vec
    frame: Frame
    params: tuple


@dataclass
class TermGeo:
    """Dibujo de un terminal: primitivas + tipo de montaje + avisos."""
    tid: str
    mount: str                       # extremo | lateral | abajo | techo | esquema
    prims: List[Prim] = field(default_factory=list)
    note: str = ""
    hide: List[str] = field(default_factory=list)   # tramos que no se dibujan (cuello dentro de la rejilla)


# ----------------------------------------------------------------- utilidades
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b, k=1.0):
    return (a[0] + k * b[0], a[1] + k * b[1], a[2] + k * b[2])


def _neg(a):
    return (-a[0], -a[1], -a[2])


def _norm(a):
    n = math.sqrt(sum(c * c for c in a))
    return (a[0] / n, a[1] / n, a[2] / n)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _face_frame(seg_frame: Optional[Frame], u: Vec) -> Frame:
    """Ejes de una cara cuya normal es u, con x/y alineados con la sección del conducto."""
    if seg_frame is None:
        return duct_frame(u)
    x, y, z = seg_frame
    if _dot(z, u) >= 0:
        return x, y, u
    return x, _neg(y), u          # tramo dibujado al revés: se invierte y para seguir a derechas


def _dims(size: str) -> Optional[Tuple[float, float]]:
    """L×H en mm de la medida (rejillas 'LxH' o difusores por nº de ranuras → placa)."""
    if not size:
        return None
    from .terminals import parse_size
    try:
        return parse_size(size)
    except ValueError:
        return None


def _catalog(model: str) -> dict:
    from .terminals import catalogs
    return catalogs().get(model, {}) if model and model != "manual" else {}


def _group(cat: dict, size: str) -> dict:
    for g in cat.get("groups", []):
        if size.lower() in [s.lower() for s in g.get("sizes", [])]:
            return g
    return {}


# ----------------------------------------------------------------- piezas
GAP_INLINE = 100.0   # mm entre el nudo (reducción) y el borde de la rejilla en línea (criterio RedAire)


def _inline_grille(tid, model, size, P, u, sec) -> Optional[TermGeo]:
    """Rejilla de pared en un nudo de paso (el conducto sigue): sobre el lateral del conducto, L a lo largo
    del eje y la cara hacia fuera, sin embocadura (criterio RedAire; garajes). None si no aplica."""
    cat = _catalog(model)
    dims = _dims(size)
    if dims is None or cat.get("type") not in ("rejilla", "toma") or sec is None:
        return None
    L, H = dims
    if abs(u[2]) > 0.7:                               # tramo vertical: cara según X global
        n = (1.0, 0.0, 0.0)
    else:
        n = _norm(_cross((0.0, 0.0, 1.0), u))
    half = sec.a / 2.0 + REPR_FONDO                   # apoyada por fuera: la trasera del marco en la chapa
    origin = _add(_add(P, u, L / 2.0 + GAP_INLINE), n, half)   # u: hacia el conducto mayor
    y = _cross(n, u)
    prims = grille_prims(origin, (u, y, n), L, H)
    return TermGeo(tid, "lateral", prims, "rejilla en línea sobre el lateral del conducto (criterio RedAire)")


def grille_prims(origin: Vec, frame: Frame, L: float, H: float) -> List[Prim]:
    """Rejilla: marco perimetral + lamas horizontales (paralelas a L) en la cara z=0..-fondo."""
    m, f = REPR_MARCO, REPR_FONDO
    out = [
        Prim("box", origin, frame, (-L / 2 - m, H / 2, -f, L + 2 * m, m, f, 0.0)),        # arriba
        Prim("box", origin, frame, (-L / 2 - m, -H / 2 - m, -f, L + 2 * m, m, f, 0.0)),   # abajo
        Prim("box", origin, frame, (-L / 2 - m, -H / 2, -f, m, H, f, 0.0)),              # izquierda
        Prim("box", origin, frame, (L / 2, -H / 2, -f, m, H, f, 0.0)),                   # derecha
    ]
    n = max(1, int(H // REPR_LAMA_PASO) - 1)
    step = H / (n + 1)
    for i in range(1, n + 1):
        y = -H / 2 + i * step - REPR_LAMA_GRUESO / 2
        out.append(Prim("box", origin, frame, (-L / 2, y, -f + 2, L, REPR_LAMA_GRUESO, f - 4, 0.0)))
    return out


def diffuser_prims(origin: Vec, frame: Frame, A: float, B: float, slots: int,
                   neck: Optional[float]) -> List[Prim]:
    """Difusor rotacional: placa A×B con ranuras radiales + cuello/plénum hasta el conducto.

    origin = centro de la cara vista (abajo); frame z hacia arriba (placa 0..t, cuello encima).
    """
    t = REPR_PLACA
    out = [Prim("box", origin, frame, (-A / 2, -B / 2, 0.0, A, B, t, 0.0))]
    r_in, r_out = 0.18 * min(A, B), 0.45 * min(A, B)
    n = max(4, min(REPR_RANURAS_MAX, slots or 12))
    for i in range(n):
        ang = 360.0 * i / n
        out.append(Prim("box", origin, frame, (r_in, -4.0, -1.0, r_out - r_in, 8.0, 2.0, ang)))
    try:
        d = float(str(neck).lower().replace("ø", "")) if neck else 0.5 * min(A, B)
    except ValueError:
        d = 0.5 * min(A, B)
    out.append(Prim("cyl", origin, frame, (d / 2, t, REPR_PLENUM)))
    return out


# ----------------------------------------------------------------- plan de terminales
def _bottom_grille(tid, size, P, u, sec) -> Optional[TermGeo]:
    """Rejilla en la cara de abajo del conducto, en un nudo de paso (as-built: como la dibuja el plano):
    L a lo largo del eje, mirando hacia abajo, sobre la chapa. None si no hay medida o sección."""
    dims = _dims(size)
    if dims is None or sec is None or abs(u[2]) > 0.7:
        return None
    L, H = dims
    h = sec.a if sec.shape == "circular" else (sec.b or sec.a)
    n = (0.0, 0.0, -1.0)
    d = _norm((u[0], u[1], 0.0))
    # el nudo es el centro de la rejilla del plano; la rejilla va por fuera, con su trasera apoyada en la chapa
    # (el dibujo de grille_prims ocupa de la cara vista hacia dentro un fondo REPR_FONDO)
    origin = _add(P, n, h / 2.0 + REPR_FONDO)
    return TermGeo(tid, "abajo", grille_prims(origin, (d, _cross(n, d), n), L, H),
                   "rejilla en la cara de abajo del conducto, como en el plano")


def plan_terminals(net, res, plan3d=None) -> List[TermGeo]:
    """Geometría de cada terminal de la red según su modelo, medida y el tramo que lo alimenta."""
    out: List[TermGeo] = []
    ndz = getattr(plan3d, "node_dz", {}) if plan3d is not None else {}       # eje guía en una cara
    pos = {nid: (n.xyz[0], n.xyz[1], n.xyz[2] + ndz.get(nid, 0.0)) for nid, n in net.nodes.items()}
    segs = getattr(plan3d, "segments", {}) if plan3d is not None else {}
    for tid, t in net.terminals.items():
        tr = res.terminals.get(tid) if res is not None else None
        model = (tr.model if tr else None) or t.model or "manual"
        size = (tr.size if tr else "") or (t.size or "")
        # tramo que llega al nudo del terminal
        seg_id, other = None, None
        for sid, s in net.segments.items():
            if s.n2 == t.node:
                seg_id, other = sid, s.n1
            elif s.n1 == t.node:
                seg_id, other = sid, s.n2
            if seg_id:
                break
        P = pos[t.node]
        u = _norm(_sub(P, pos[other])) if other else (0.0, 0.0, -1.0)
        sec = res.segments[seg_id].section if (res is not None and seg_id in res.segments) else None
        sg = segs.get(seg_id)
        frame = _face_frame(sg.frame if sg else None, u)
        tee = other and sum(1 for sid, s in net.segments.items() if sid != seg_id and other in (s.n1, s.n2)) > 1
        if other and abs(u[2]) > 0.99 and (tee or sec is None or sec.shape != "rectangular"):
            # rejilla abajo (o arriba) colgada de un cuello: su largo L a lo largo del conducto del que cuelga
            # (tras un codo rectangular, no: sigue la sección del cuello, como su embocadura)
            for sid, s in net.segments.items():
                if sid != seg_id and other in (s.n1, s.n2):
                    far = s.n2 if s.n1 == other else s.n1
                    d = _sub(pos[far], pos[other])
                    if abs(d[2]) < 1e-6 and (d[0] or d[1]):
                        d = _norm(d)
                        frame = (d, _cross(u, d), u)
                        break
        wall = (_wall_grille(net, res, tid, model, size, seg_id, other, P, u, ndz) or
                _rect_face_grille(net, res, tid, model, size, ndz)) if other else None
        at = [(sid, s) for sid, s in net.segments.items() if t.node in (s.n1, s.n2)]
        side = None
        if len(at) >= 2 and not wall and res is not None:
            # sobre el conducto mayor de los que llegan al nudo, junto al nudo (fuera de la reducción)
            big = max(at, key=lambda kv: getattr(res.segments.get(kv[0]), "section", None).area_m2
                      if getattr(res.segments.get(kv[0]), "section", None) is not None else 0.0)
            bsec = res.segments[big[0]].section if big[0] in res.segments else None
            far = big[1].n2 if big[1].n1 == t.node else big[1].n1
            d = _norm(_sub(pos[far], P))
            if getattr(t, "face", "") == "abajo":
                side = _bottom_grille(tid, size, P, d, bsec)
            else:
                side = _inline_grille(tid, model, size, P, d, bsec)
        out.append(wall or side or _one(tid, t, model, size, P, u, frame, sec))
    return out


def _one(tid, t, model, size, P, u, frame, sec) -> TermGeo:
    cat = _catalog(model)
    ctype = cat.get("type", "")
    dims = _dims(size)
    if dims is None:
        # sin modelo ni medida: boca del propio conducto (no se inventa medida)
        if sec is None:
            return TermGeo(tid, "esquema", [], "sin medida ni sección: no se dibuja")
        a = sec.a
        b = sec.b if sec.shape != "circular" else sec.a
        g = TermGeo(tid, "esquema", grille_prims(P, frame, a, b),
                    "terminal manual sin medida: se dibuja una boca con la sección del conducto")
        return g
    L, H = dims
    if ctype == "rejilla para conducto circular":
        return _lateral(tid, P, u, L, H, sec, cat)
    if ctype == "difusor lineal":
        g = _group(cat, size)
        return _linear(tid, P, u, L, H, g.get("plenum") or {}, sec)
    if ctype == "boca":
        g = _group(cat, size)
        return _boca(tid, P, u, L, g.get("neck"), sec)
    if ctype == "difusor rotacional":
        g = _group(cat, size)
        slots = int(size) if size.isdigit() else 12
        if g.get("plenum"):
            return _diffuser_plenum(tid, P, u, g["plenum"], slots, cat.get("plenum_source", ""))
        return _diffuser(tid, P, u, L, H, slots, g.get("neck"), sec)
    # rejillas de pared y tomas exteriores: cara en el extremo del conducto. Si la rejilla solo
    # cabe girada en la cara (L en el alto del conducto), se gira 90° (regla frontal del solver)
    if sec is not None and sec.shape == "rectangular" and L > sec.a + 1e-6 and \
            L <= sec.b + 1e-6 and H <= sec.a + 1e-6:
        x, y, z = frame
        frame = (y, _neg(x), z)
    return TermGeo(tid, "extremo", grille_prims(P, frame, L, H))


def _arc_band(R0: float, R1: float, y0: float, y1: float, n: int = 8) -> list:
    """Perfil (x, y) de una banda curva entre los radios R0..R1 y las ordenadas y0..y1."""
    def pts(R, ya, yb):
        return [(math.sqrt(max(R * R - y * y, 0.0)), y) for y in
                [ya + (yb - ya) * k / n for k in range(n + 1)]]
    return pts(R1, y0, y1) + list(reversed(pts(R0, y0, y1)))


def duct_grille_prims(C: Vec, frame: Frame, R: float, L: float, H: float, g: dict) -> List[Prim]:
    """Rejilla para conducto circular según la ficha KOOLAIR 21-SVC/21-DVC ('Dimensiones genéricas').

    Ejes locales: x = normal hacia el local, y = ancho H, z = eje del conducto; origen en el eje.
    De la ficha: largo total L+30 (pestañas de 25), cuerpo L-5, hueco L-20, ancho H-5, fondo
    25 (21-SVC) o 43 (21-DVC); el marco abraza el tubo con su curvatura.
    """
    t = REPR_CHAPA
    w = (H - g.get("ancho_menos", 5)) / 2                     # medio ancho del cuerpo
    wing = g.get("pestana", 25.0)
    Lc = L - g.get("cuerpo_menos", 5)
    Lh = L - g.get("hueco_menos", 20)
    Lt = L + g.get("largo_total_mas", 30)
    depth = g.get("fondo", 25.0)
    w = min(w, 0.95 * R)
    xj = math.sqrt(R * R - w * w)                             # donde el cuerpo corta al tubo
    xf = max(xj + REPR_BISEL, R + REPR_CHAPA)                # cara vista (plana)
    wf = max(w - REPR_BISEL, 0.5 * w)                         # medio ancho de la cara vista
    x0 = xf - depth                                           # fondo del cuerpo (dentro del tubo)
    out = []
    for sg in (1, -1):
        # pestaña curvada sobre el tubo (marco), a lo largo de L+30
        yb = min(w + wing, 0.98 * R)
        band = [(x, sg * y) for x, y in _arc_band(R, R + t, w, yb)]
        out.append(Prim("prism", C, frame, (tuple(band), -Lt / 2, Lt)))
        # bisel del marco: del tubo a la cara vista
        bev = ((xj, sg * w), (xf, sg * wf), (xf, sg * (wf - t)), (xj - t, sg * (w - t)))
        out.append(Prim("prism", C, frame, (bev, -Lc / 2, Lc)))
        # paredes laterales del cuerpo (dentro del tubo)
        out.append(Prim("box", C, frame, (x0, (w - t) if sg > 0 else -w, -Lc / 2, xj - x0, t, Lc, 0.0)))
        # testeros: diferencia entre cuerpo L-5 y hueco L-20
        e = (Lc - Lh) / 2
        out.append(Prim("box", C, frame, (x0, -w, (Lh / 2) if sg > 0 else -Lc / 2, xf - x0, 2 * w, e, 0.0)))
    # lamas verticales (perpendiculares al eje), regulables: planos x-y repartidos en L-20
    n = max(2, int(Lh // REPR_LAMA_PASO))
    for k in range(1, n):
        z = -Lh / 2 + k * Lh / n - REPR_LAMA_GRUESO / 2
        xa = xf - min(depth, 25.0)
        out.append(Prim("box", C, frame, (xa + 1, -w + t, z, xf - xa - 2, 2 * (w - t), REPR_LAMA_GRUESO, 0.0)))
    if g.get("doble_deflexion"):
        # segunda fila (detrás): lamas paralelas al eje
        m = max(2, int((2 * w) // REPR_LAMA_PASO))
        for k in range(1, m):
            y = -w + k * 2 * w / m - REPR_LAMA_GRUESO / 2
            out.append(Prim("box", C, frame, (x0 + 1, y, -Lh / 2, depth - 25.0 - 2, REPR_LAMA_GRUESO, Lh, 0.0)))
    return out


def neck_along(net, segs, sid) -> bool:
    """¿El tramo ``sid`` es un cuello vertical rectangular a una rejilla (o toma) de catálogo? Entonces su lado largo
    va A LO LARGO del conducto del que cuelga, como la rejilla (así la dibuja plan_terminals); el resto de montantes
    hereda los ejes del tramo anterior. ``segs``: tramos calculados."""
    from .embocadura import TYPES
    s, sg = net.segments.get(sid), segs.get(sid)
    sec = getattr(sg, "section", None)
    if s is None or sec is None or sec.shape != "rectangular" or sec.n > 1 or sec.a <= sec.b:
        return False
    for t in net.terminals.values():
        if t.node not in (s.n1, s.n2):
            continue
        other = s.n2 if s.n1 == t.node else s.n1
        a, b = net.nodes[t.node].xyz, net.nodes[other].xyz
        if math.hypot(a[0] - b[0], a[1] - b[1]) > 1.0 or _catalog(t.model or "").get("type") not in TYPES \
                or any(t.node in (x.n1, x.n2) for k, x in net.segments.items() if k != sid):
            return False
        run = [x for k, x in net.segments.items() if k != sid and other in (x.n1, x.n2)]
        if len(run) < 2:                                 # tras un codo sigue los ejes del codo: girarlo no se puede fabricar
            return False
        far = [net.nodes[x.n2 if x.n1 == other else x.n1].xyz for x in run]
        return any(abs(f[2] - b[2]) < 1.0 and math.hypot(f[0] - b[0], f[1] - b[1]) > 1.0 for f in far)
    return False


FACE_NECK_EXTRA_MM = 400.0   # cuello de rejilla lateral en conducto rectangular: hasta media anchura + esto


def face_neck(net, res, tid, ndz=None):
    """Rejilla de pared (rejilla o toma de catálogo) puesta con el imán o «Rejillas a lo largo del conducto» en el
    lateral o en la cara de abajo de un tramo RECTANGULAR horizontal que sigue (nudo de paso): la red la une con
    un cuello corto perpendicular (la te de la rejilla). Devuelve (nudo del eje, tramo del cuello, sección del
    conducto, dirección del conducto, dirección hacia fuera, L de la rejilla) o None si no es el caso.

    El cuello sale de la medida del conducto al ponerla; si el cálculo ensancha el conducto, la punta del cuello
    queda DENTRO: por eso la rejilla se dibuja siempre en la cara del conducto (_rect_face_grille) y geom3d no le
    pone codo ni embocadura y deja la reducción del nudo pasada la rejilla."""
    if res is None or tid not in net.terminals:
        return None
    t = net.terminals[tid]
    tr = res.terminals.get(tid)
    model = (tr.model if tr else None) or t.model or ""
    dims = _dims((tr.size if tr else "") or (t.size or ""))
    if dims is None or _catalog(model).get("type") not in ("rejilla", "toma"):
        return None
    ndz = ndz or {}
    pos = {nid: (n.xyz[0], n.xyz[1], n.xyz[2] + ndz.get(nid, 0.0)) for nid, n in net.nodes.items()}
    at = [(sid, s) for sid, s in net.segments.items() if t.node in (s.n1, s.n2)]
    if len(at) != 1:
        return None
    neck, s = at[0]
    other = s.n2 if s.n1 == t.node else s.n1
    u = _sub(pos[t.node], pos[other])
    down = math.hypot(u[0], u[1]) < 1.0 and u[2] < -1.0          # cuello hacia abajo: rejilla en la cara de abajo
    if not down and (abs(u[2]) > 1.0 or math.hypot(u[0], u[1]) < 1.0):
        return None
    u = _norm(u)
    run = []
    for sid, sg in net.segments.items():
        if sid == neck or other not in (sg.n1, sg.n2):
            continue
        far = sg.n2 if sg.n1 == other else sg.n1
        d = _sub(pos[far], pos[other])
        if abs(d[2]) > 1.0 or math.hypot(d[0], d[1]) < 1.0:
            continue
        d = _norm(d)
        if abs(_dot(d, u)) < 0.2:
            run.append((getattr(res.segments.get(sid), "section", None), d))
    if len(run) != 2 or _dot(run[0][1], run[1][1]) > -0.98:
        return None
    run = [(sec, d) for sec, d in run if sec is not None]       # el tramo sin caudal tras la rejilla no tiene medida
    if not run or any(sec.shape != "rectangular" for sec, _ in run):
        return None
    sec, d = max(run, key=lambda kv: kv[0].area_m2)
    if math.dist(pos[t.node], pos[other]) > _half_toward(sec, u) + FACE_NECK_EXTRA_MM:
        return None
    return other, neck, sec, d, u, dims[0]


def _half_toward(sec, u) -> float:
    """Media dimensión de un conducto rectangular horizontal hacia u (lateral: ancho/2; abajo: alto/2)."""
    return (sec.b if abs(u[2]) > 0.9 else sec.a) / 2.0


def face_neck_room(L: float) -> float:
    """Medio largo que ocupa a lo largo del conducto una rejilla de cara de largo L (marco + holgura)."""
    return L / 2.0 + REPR_MARCO + GAP_INLINE


def _rect_face_grille(net, res, tid, model, size, ndz=None) -> Optional[TermGeo]:
    """Rejilla de pared en el lateral de un conducto rectangular (face_neck): ENTERA sobre la chapa, apoyada por
    fuera (trasera del marco en la cara), centrada en su cuello y L a lo largo del eje (regla de Juancar: las
    rejillas van montadas sobre la chapa de un tramo recto). El cuello queda dentro de la rejilla y no se dibuja."""
    fn = face_neck(net, res, tid, ndz)
    dims = _dims(size)
    if fn is None or dims is None:
        return None
    other, neck, sec, d, u, _ = fn
    ndz = ndz or {}
    n0 = net.nodes[other].xyz
    P = (n0[0], n0[1], n0[2] + ndz.get(other, 0.0))
    L, H = dims
    origin = _add(P, u, _half_toward(sec, u) + REPR_FONDO)
    face = "abajo" if abs(u[2]) > 0.9 else "lateral"
    return TermGeo(tid, face, grille_prims(origin, (d, _cross(u, d), u), L, H),
                   f"rejilla sobre la cara {'de abajo' if face == 'abajo' else 'lateral'} del conducto, apoyada por "
                   "fuera", [neck])


WALL_NECK_EXTRA_MM = 400.0   # cuello de la rejilla de conducto circular: hasta R + esto se toma como «en la pared»


def _wall_grille(net, res, tid, model, size, seg_id, other, P, u, ndz=None) -> Optional[TermGeo]:
    """21-SVC/21-DVC puesta con el imán en el lateral de un conducto: la red la une con un cuello corto
    perpendicular (la te de la rejilla). Se dibuja sobre la pared del conducto del que sale, a lo largo
    de su eje, y el cuello no se dibuja (queda dentro de la rejilla). None si no es el caso."""
    cat = _catalog(model)
    if cat.get("type") != "rejilla para conducto circular" or res is None:
        return None
    dims = _dims(size)
    if dims is None:
        return None
    ndz = ndz or {}
    pos = {nid: (n.xyz[0], n.xyz[1], n.xyz[2] + ndz.get(nid, 0.0)) for nid, n in net.nodes.items()}
    parent = None
    for sid, s in net.segments.items():
        if sid == seg_id or other not in (s.n1, s.n2):
            continue
        far = s.n2 if s.n1 == other else s.n1
        d = _norm(_sub(pos[other], pos[far]))
        if abs(_dot(d, u)) < 0.2 and sid in res.segments:
            parent = (sid, d)
            break
    if parent is None:
        return None
    psec = res.segments[parent[0]].section
    if psec is None or psec.shape != "circular":
        return None
    if math.dist(P, pos[other]) > psec.a / 2 + WALL_NECK_EXTRA_MM:
        return None
    L, H = dims
    z = parent[1]                                # eje del conducto
    n = u                                        # hacia el local
    y = _cross(z, n)
    g = cat.get("geometria") or {}
    tg = TermGeo(tid, "lateral", duct_grille_prims(pos[other], (n, y, z), psec.a / 2, L, H, g),
                 "rejilla sobre la pared del conducto (cuello de la te dentro de la rejilla)", [seg_id])
    rng = (cat.get("duct_range") or {}).get(f"{H:.0f}")
    if rng and not (rng[0] <= psec.a <= rng[1]):
        tg.note += f"; Ø{psec.a:.0f} fuera del rango de conducto del catálogo para H={H:.0f} ({rng[0]}–{rng[1]} mm)"
    return tg


def _lateral(tid, P, u, L, H, sec, cat) -> TermGeo:
    """21-SVC/21-DVC: rejilla sobre el lateral del tubo circular, L a lo largo del eje."""
    note = ""
    D = sec.a if sec is not None else 2 * H
    if sec is not None and sec.shape != "circular":
        note = "rejilla para conducto circular sobre un conducto no circular: VERIFICAR"
    rng = (cat.get("duct_range") or {}).get(f"{H:.0f}")
    if rng and sec is not None and sec.shape == "circular" and not (rng[0] <= D <= rng[1]):
        note = f"Ø{D:.0f} fuera del rango de conducto del catálogo para H={H:.0f} ({rng[0]}–{rng[1]} mm)"
    up = (0.0, 0.0, 1.0)
    side = _cross(up, u)
    if _dot(side, side) < 1e-6:              # tubo vertical: lateral según X global
        side = (1.0, 0.0, 0.0)
    n = _norm(side)
    z = u
    y = _cross(z, n)                         # a derechas: x = n, y = z × x, z = eje
    g = cat.get("geometria") or {}
    Lt = L + g.get("largo_total_mas", 30)
    C = _add(P, u, -(Lt / 2 + REPR_SEPARACION_EXTREMO))   # centro de la rejilla, en el eje
    prims = duct_grille_prims(C, (n, y, z), D / 2, L, H, g)
    # tapa del final del tubo: disco perpendicular al eje (normal = dirección del conducto)
    prims.append(Prim("cyl", P, duct_frame(u), (D / 2, 0.0, REPR_CHAPA)))
    return TermGeo(tid, "lateral", prims, note)


def _diffuser(tid, P, u, A, B, slots, neck, sec) -> TermGeo:
    """Difusor de techo: placa hacia abajo; si el tubo llega horizontal, cuello bajo su extremo."""
    down = (0.0, 0.0, -1.0)
    fr = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))   # z local hacia arriba: placa y cuello suben
    if u[2] < -0.7:                                      # bajante: placa en el extremo
        face = _add(P, down, REPR_PLENUM + REPR_PLACA)
    else:
        h = 0.0
        if sec is not None:
            h = sec.a / 2 if sec.shape == "circular" else sec.b / 2
        face = _add(P, down, h + REPR_PLENUM + REPR_PLACA)
    return TermGeo(tid, "techo", diffuser_prims(face, fr, A, B, slots, neck),
                   "plénum/cuello dibujado con altura representativa")


def boca_prims(origin: Vec, frame: Frame, D: float, neck: Optional[float]) -> List[Prim]:
    """Boca de extracción/impulsión de techo: placa circular de Ø D (núcleo) y cuello hasta el conducto."""
    t = REPR_PLACA
    out = [Prim("cyl", origin, frame, (D / 2, 0.0, t)),
           Prim("cyl", origin, frame, (0.35 * D, -2.0, 2.0))]             # núcleo, un poco más abajo
    try:
        d = float(str(neck).lower().replace("ø", "")) if neck else 0.6 * D
    except ValueError:
        d = 0.6 * D
    out.append(Prim("cyl", origin, frame, (d / 2, t, REPR_PLENUM)))
    return out


def linear_prims(origin: Vec, frame: Frame, L: float, S: float, plen: dict) -> List[Prim]:
    """Difusor lineal de techo: marco visto L × S y plenum de conexión lateral (ancho B, alto F) con su
    boca de Ø C en un lateral largo (catálogo DF-LIT-E-4.0, p. 4)."""
    t = REPR_PLACA
    out = [Prim("box", origin, frame, (-L / 2, -S / 2, 0.0, L, S, t, 0.0))]
    B, F, C = float(plen.get("B", S)), float(plen.get("F", 200.0)), float(plen.get("C", 0.0))
    out.append(Prim("box", origin, frame, (-L / 2, -B / 2, t, L, B, F - t, 0.0)))
    if C:                     # boca (cuello de 80 mm) en el centro, donde llega el flexible que calcula RedAire
        out.append(Prim("cyl", origin, frame, (C / 2, F, 80.0)))
    return out


def _linear(tid, P, u, L, S, plen, sec) -> TermGeo:
    """Difusor lineal con plenum, bajo el extremo del conducto (le llega por flexible)."""
    fr = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    if abs(u[2]) < 0.7:                            # largo del difusor a lo largo del tramo que llega
        n = math.hypot(u[0], u[1]) or 1.0
        fr = ((u[0] / n, u[1] / n, 0.0), (-u[1] / n, u[0] / n, 0.0), (0.0, 0.0, 1.0))
    h = 0.0
    if sec is not None and u[2] > -0.7:
        h = sec.a / 2 if sec.shape == "circular" else sec.b / 2
    F = float(plen.get("F", 200.0))
    face = _add(P, (0.0, 0.0, -1.0), h + F + 80.0)
    return TermGeo(tid, "techo", linear_prims(face, fr, L, S, plen),
                   ("plenum PFL-RL de catálogo; la boca se dibuja arriba en el centro, donde llega el flexible (en la PFL-RL va "
                    "en un lateral, y con L > 1200 mm son 2 bocas: VERIFICAR el reparto)"))


def _boca(tid, P, u, D, neck, sec) -> TermGeo:
    """Boca en el extremo del conducto: si el conducto baja, en su punta; si llega horizontal, bajo su
    extremo (con manguito o plénum de conexión lateral, que se dibuja con altura representativa)."""
    fr = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    down = (0.0, 0.0, -1.0)
    if u[2] < -0.7:
        face = _add(P, down, REPR_PLENUM + REPR_PLACA)
    else:
        h = 0.0
        if sec is not None:
            h = sec.a / 2 if sec.shape == "circular" else sec.b / 2
        face = _add(P, down, h + REPR_PLENUM + REPR_PLACA)
    return TermGeo(tid, "techo", boca_prims(face, fr, D, neck), "cuello dibujado con altura representativa")


def boca_arriba(model: str, size: str = "") -> bool:
    """¿La boca de conexión del terminal mira hacia arriba (le entra el conducto desde encima)? Difusor lineal
    (boca en lo alto del plenum, como se dibuja), boca y difusor rotacional sin plenum de conexión lateral."""
    cat = _catalog(model) if model and model != "manual" else {}
    ctype = cat.get("type", "")
    if ctype in ("difusor lineal", "boca"):
        return True
    if ctype == "difusor rotacional":
        g = _group(cat, size) if size else {}
        return not g.get("plenum")
    return False


def face_drop(model: str, size: str = "") -> float:
    """mm entre la cara vista del terminal y el final de la bajada que le llega desde arriba (lo que se dibuja
    entre ambos). Así la cara queda en la «Altura de la cara» del técnico.

    Difusor rotacional sin plenum y boca: cuello + placa (``_diffuser`` y ``_boca``); difusor lineal: plenum F +
    cuello de la boca (``_linear``, con la F del catálogo para esa medida); resto: 0 (la cara está en el final).
    """
    cat = _catalog(model) if model and model != "manual" else {}
    ctype = cat.get("type", "")
    if ctype in ("difusor rotacional", "boca"):
        return REPR_PLENUM + REPR_PLACA
    if ctype == "difusor lineal":
        g = _group(cat, size) if size else {}
        plen = g.get("plenum") or next((x.get("plenum") for x in cat.get("groups", []) if x.get("plenum")), {}) or {}
        return float(plen.get("F", 200.0)) + 80.0
    return 0.0


def plenum_lateral(plen: dict) -> dict:
    """Datos de conexión lateral de un plenum de catálogo (para core/connect.py).

    half: del eje del difusor a la boca (B/2 + cuello); z_off: altura de la boca sobre la cara
    (D/2, centrada: VERIFICAR); top: alto total D (conexión por arriba si no cabe la lateral).
    """
    return {"half": plen["B"] / 2 + REPR_BOCA, "z_off": plen["D"] / 2, "top": float(plen["D"]),
            "d": float(plen["C"])}


def _diffuser_plenum(tid, P, u, plen, slots, source) -> TermGeo:
    """Difusor con su plenum de catálogo (PDL-RE): caja A×B×D, boca ØC lateral y placa E×E.

    Si el conducto llega en horizontal, P es la boca: el plenum queda detrás, en la dirección
    del aire, y la cara del difusor D/2 por debajo. Si llega en vertical (bajante), P es la cara
    superior del plenum (conexión por arriba).
    """
    A, B, C, D, E = (float(plen[k]) for k in ("A", "B", "C", "D", "E"))
    t = REPR_PLACA
    up = (0.0, 0.0, 1.0)
    note = f"Plenum de catálogo A{A:.0f}×B{B:.0f}×D{D:.0f}, boca Ø{C:.0f}"
    if plen.get("boca_oval"):
        note += " (oval en catálogo, dibujada redonda)"
    prims: List[Prim] = []
    if abs(u[2]) < 0.7:
        n = _norm((u[0], u[1], 0.0))
        side = _cross(up, n)
        fr = (n, side, up)                            # x = eje de la boca, z = arriba
        face_z = P[2] - D / 2
        base = (P[0], P[1], face_z)                   # bajo la boca, a la cota de la cara
        prims.append(Prim("cyl", P, duct_frame(n), (C / 2, 0.0, REPR_BOCA)))      # cuello
        x0 = REPR_BOCA
        cx = x0 + B / 2
        note += "; boca centrada en D (VERIFICAR)"
    else:
        n = (1.0, 0.0, 0.0)
        fr = (n, (0.0, 1.0, 0.0), up)
        face_z = P[2] - D
        base = (P[0], P[1], face_z)
        x0 = -B / 2
        cx = 0.0
        note += "; conexión por arriba"
    prims.append(Prim("box", base, fr, (x0, -A / 2, t, B, A, D - t, 0.0)))           # plenum
    center = _add(base, n, cx)
    prims += diffuser_prims(center, ((n[0], n[1], n[2]), _cross(up, n), up), E, E, slots, None)[:-1]
    if source:
        note += f". Fuente: {source}"
    return TermGeo(tid, "techo", prims, note)
