# SPDX-License-Identifier: GPL-3.0-or-later
"""Plan geométrico 3D de la red: tramos recortados y piezas especiales (sin FreeCAD).

La GUI (gui/objects.py) solo convierte este plan en sólidos de FreeCAD; todo lo que se puede
calcular (recortes, radios, ejes de giro, orientación de las secciones) se calcula aquí y se
prueba con pytest.

Piezas que se dibujan (en mm):

- **Codo**: barrido de la sección por un arco de radio R en el eje. R = (R/D de SMACNA IG C-7)
  × Ø en circular y oval; R = (R/W de la configuración, 1,0) × lado en el plano del codo en
  rectangular. Ocupa t = R·tan(θ/2) de cada tramo. Si los tramos no dan para t, se reduce R
  y se anota.
- **Reducción / transición**: tronco de pirámide o cono entre las dos secciones, de longitud
  `une100716.reduction_length` (0,30 m, la misma que mide la UNE). Va al principio del tramo
  de salida (después del codo si lo hay).
- **Derivación (te)**: cuerpo recto con la sección del tronco y longitud L1 = mayor dimensión de
  los ramales + `une100717.tee_body_extra` (0,10 m), centrado en el nudo (como mide la UNE
  100717). El paso recto sigue tras el cuerpo (con reducción si cambia de sección) y cada ramal
  nace en la pared del cuerpo. Sin paso recto (el tronco llega de frente y se abre a los dos lados), el cuerpo
  pasa del nudo hasta la pared del otro lado de los ramales, para que la boca de cada ramal quede entera.

Orientación de las secciones rectangulares y ovales: en tramos horizontales el ancho va en
horizontal y el alto en vertical (como el dimensionado); en montantes se hereda la del tramo
anterior girada por el codo, para que codo y montante casen.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .geom import Vec, _cross, _norm, duct_frame

Frame = Tuple[Vec, Vec, Vec]


def _dot(a, b) -> float:
    """Producto escalar."""
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _add(a, b, k=1.0) -> Vec:
    """a + k·b."""
    return (a[0] + k * b[0], a[1] + k * b[1], a[2] + k * b[2])


def _rotate(v, axis, ang) -> Vec:
    """Gira v un ángulo ang (rad) alrededor del eje unitario axis (Rodrigues)."""
    c, s = math.cos(ang), math.sin(ang)
    kxv = _cross(axis, v)
    kdv = _dot(axis, v)
    return tuple(v[i] * c + kxv[i] * s + axis[i] * kdv * (1 - c) for i in range(3))


def transport(frame: Frame, u_new: Sequence[float]) -> Frame:
    """Lleva un sistema de ejes a la nueva dirección con el giro mínimo (sin torcer la sección)."""
    x, y, z = frame
    u = _norm(u_new)
    axis = _cross(z, u)
    s = math.sqrt(_dot(axis, axis))
    if s < 1e-9:
        return frame if _dot(z, u) > 0 else (tuple(-c for c in x), y, u)
    axis = tuple(c / s for c in axis)
    ang = math.atan2(s, _dot(z, u))
    return _rotate(x, axis, ang), _rotate(y, axis, ang), u


@dataclass
class SegGeo:
    """Tramo recto ya recortado por las piezas de sus extremos."""
    seg: str
    start: Vec
    end: Vec
    frame: Frame
    section: object                  # core.section.Section
    trim_start: float = 0.0
    trim_end: float = 0.0

    @property
    def length(self) -> float:
        """Longitud que queda para el tubo recto (mm)."""
        return math.dist(self.start, self.end)


@dataclass
class FitGeo:
    """Pieza especial para dibujar."""
    kind: str                        # codo | reduccion | derivacion (cuerpo de la te) | zapato (en branch_elbows)
    node: str
    start: Vec                       # punto de entrada en el eje
    frame_in: Frame                  # ejes de la sección de entrada (z = dirección de entrada)
    section_in: object
    section_out: object = None
    # codo
    center: Optional[Vec] = None
    axis: Optional[Vec] = None
    angle_deg: float = 0.0
    radius: float = 0.0
    # reducción
    end: Optional[Vec] = None
    frame_out: Optional[Frame] = None
    note: str = ""
    branch_starts: list = field(default_factory=list)   # derivación: [(tramo ramal, punto de su boca)]
    branch_elbows: list = field(default_factory=list)   # derivación: codo de 90° de cada ramal (UNE 100716 3.9)
    subtype: str = ""                # compuerta: tipo (model.DAMPER_TYPES)
    name: str = ""                   # compuerta: descripción del usuario
    climaver: bool = False           # codo de tacón de CLIMAVER (talón achaflanado); en chapa, codo recto UNE
    seg_out: str = ""                # tramo de salida (reducción, codo del ramal): eje guía


@dataclass
class Plan3D:
    """Resultado: tramos recortados, piezas y avisos."""
    segments: Dict[str, SegGeo] = field(default_factory=dict)
    fittings: List[FitGeo] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    tacon: List[str] = field(default_factory=list)   # nudos con codo de tacón (no cabe el de radio)
    guide: str = "centro"                            # eje guía (core.model.Settings.guide)
    node_dz: Dict[str, float] = field(default_factory=dict)   # desplazamiento vertical del eje en cada nudo (mm)
    seg_dz: Dict[str, float] = field(default_factory=dict)    # el de cada tramo horizontal (mm)


def _extent(frame: Frame, section, direction) -> float:
    """Media dimensión de la sección medida en una dirección perpendicular al eje (mm)."""
    x, y, _ = frame
    section = section.envelope() if getattr(section, "n", 1) > 1 else section
    a = section.a
    b = section.b if section.shape != "circular" else section.a
    return 0.5 * (abs(_dot(x, direction)) * a + abs(_dot(y, direction)) * b)


def plan(net, res, cfg: dict) -> Plan3D:
    """Calcula tramos recortados y piezas 3D a partir de la red y su resultado de cálculo."""
    out = Plan3D()
    segs = {sid: s for sid, s in res.segments.items() if s.section is not None}
    if not segs:
        return out
    pos = {nid: n.xyz for nid, n in net.nodes.items()}
    unit = {sid: _norm(tuple(pos[s.n_to][i] - pos[s.n_from][i] for i in range(3))) for sid, s in segs.items()}
    length = {sid: math.dist(pos[s.n_from], pos[s.n_to]) for sid, s in segs.items()}
    into = {s.n_to: sid for sid, s in segs.items()}            # tramo que llega a cada nudo
    children: Dict[str, List[str]] = {}
    for sid, s in segs.items():
        children.setdefault(s.n_from, []).append(sid)
    l_red = cfg.get("une100716", {}).get("reduction_length", 0.30) * 1000.0
    start_dz: Dict[str, float] = {}      # ramal que arranca más bajo (zapato + transformación excéntrica)
    tee_extra = cfg.get("une100717", {}).get("tee_body_extra", 0.10) * 1000.0
    rw = cfg.get("fittings", {}).get("rect_elbow_rw", 1.0)
    min_ang = cfg.get("fittings", {}).get("min_angle_deg", 10.0)
    l_damper = cfg.get("dibujo", {}).get("compuerta_largo", 0.20) * 1000.0   # representativo
    alpha = cfg.get("fittings", {}).get("contraction_angle", 30.0)

    st = getattr(res, "settings", None)
    is_cv = getattr(st, "duct_type", "") == "climaver"
    guide = getattr(st, "guide", "centro") or "centro"
    cv_elbow = getattr(st, "climaver_elbow", "tres piezas") if is_cv else ""

    def red_len(a, b):
        """Largo de la reducción (mm): UNE-EN 1506 entre circulares; CLIMAVER con la relación 7 a 1 del
        manual (p. 64); si no, el de la configuración."""
        if a.shape == "circular" and b.shape == "circular":
            from .une_en1506 import eccentric_reduction_length_mm, reduction_length_mm
            if guide != "centro":                                   # excéntrica (UNE-EN 1506 fig. 8 b)
                return eccentric_reduction_length_mm(a.a, b.a, alpha)
            return reduction_length_mm(a.a, b.a, alpha)
        if is_cv and a.shape == "rectangular" and b.shape == "rectangular":
            from .climaver import reduction_length_mm as cv_len
            return cv_len(max(abs(a.a - b.a), abs(a.b - b.b)), l_red)
        return l_red
    from .model import DAMPER_TYPES

    # 1) ejes de cada tramo: horizontales con el ancho en horizontal; montantes heredan del
    #    tramo anterior (o, si no hay, del siguiente) girados con el mínimo giro
    frames: Dict[str, Frame] = {sid: duct_frame(unit[sid]) for sid in segs if abs(unit[sid][2]) < 0.99}
    vertical = [sid for sid in segs if sid not in frames]
    for _ in range(len(vertical) + 1):
        for sid in vertical:
            if sid in frames:
                continue
            parent = into.get(segs[sid].n_from)
            kids = [c for c in children.get(segs[sid].n_to, []) if c in frames]
            if parent in frames:
                frames[sid] = transport(frames[parent], unit[sid])
            elif kids:
                frames[sid] = transport(frames[kids[0]], unit[sid])
    from .termgeo import neck_along
    for sid in vertical:
        parent = into.get(segs[sid].n_from)
        if parent in frames and abs(unit[parent][2]) < 0.99 and neck_along(net, segs, sid):
            x, y, z = frames[sid]                        # cuello a una rejilla: el lado largo, a lo largo del conducto
            frames[sid] = (y, (-x[0], -x[1], -x[2]), z)
        frames.setdefault(sid, duct_frame(unit[sid]))

    trim_s = {sid: 0.0 for sid in segs}
    trim_e = {sid: 0.0 for sid in segs}
    fits = {f.node: [] for f in res.fittings.values()}
    for f in res.fittings.values():
        fits[f.node].append(f)
    # rejillas sobre la cara lateral de un tramo rectangular (termgeo.face_neck): su cuello no lleva codo ni
    # embocadura y la te ocupa al menos el largo de la rejilla, para que la reducción del nudo quede pasada ella
    from .termgeo import face_neck, face_neck_room
    face_necks = {}
    for tid in res.terminals:
        fn = face_neck(net, res, tid)
        if fn:
            face_necks[fn[1]] = max(face_necks.get(fn[1], 0.0), face_neck_room(fn[5]))
    # reservas al final de cada tramo: embocadura de su rejilla y medio tramo si acaba en otro codo
    emb_res = {}
    for tr in res.terminals.values():
        sid = into.get(tr.node)
        if sid is not None and getattr(tr, "emb_size", "") and getattr(tr, "emb_len", 0):
            emb_res[sid] = float(tr.emb_len)

    def ends_in_elbow(sid):
        nxt = children.get(segs[sid].n_to, [])
        if len(nxt) != 1:
            return False
        c = max(-1.0, min(1.0, _dot(unit[sid], unit[nxt[0]])))
        return math.degrees(math.acos(c)) >= min_ang

    # 2) piezas por nudo
    for node, sin in into.items():
        outs = children.get(node, [])
        if not outs:
            continue
        s_in = segs[sin]
        u_in, f_in = unit[sin], frames[sin]
        p = pos[node]
        if len(outs) == 1:
            so = outs[0]
            s_out = segs[so]
            u_out = unit[so]
            ang = math.degrees(math.acos(max(-1.0, min(1.0, _dot(u_in, u_out)))))
            done_red = False
            if ang >= min_ang and ang < 179:
                n_vec = _norm(_add(u_out, u_in, -_dot(u_out, u_in)))
                if s_in.section.shape == "circular":
                    rd = next((f.rd for f in fits.get(node, []) if f.kind == "codo" and f.rd), 1.5)
                    R = rd * s_in.section.a
                elif s_in.section.shape == "oval":
                    rd = next((f.rd for f in fits.get(node, []) if f.kind == "codo" and f.rd), 1.5)
                    R = rd * 2 * _extent(f_in, s_in.section, n_vec)
                else:
                    from .une_en1506 import rect_elbow_center_radius_mm
                    w_bend = 2 * _extent(f_in, s_in.section, n_vec)
                    if s_out.section != s_in.section and s_out.section.shape == "rectangular":
                        n_out = _norm(_add(tuple(-x for x in u_in), u_out, _dot(u_in, u_out)))
                        w_bend = max(w_bend, 2 * _extent(frames[so], s_out.section, n_out))   # codo reducción
                    R = rect_elbow_center_radius_mm(w_bend, rw)
                half = math.radians(ang) / 2
                t = R * math.tan(half)
                # codo reducción (UNE 100716 3.5): rectangular que cambia de medida en el codo = una pieza, la
                # reducción va dentro del codo de radio (el codo recto 3.4 sigue llevando la reducción aparte)
                red_in_elbow = s_in.section != s_out.section and s_in.section.shape == "rectangular" and \
                    s_out.section.shape == "rectangular" and s_in.section.n == s_out.section.n and \
                    getattr(s_out, "material", "") != "flexible" and not is_cv and \
                    guide == "centro"         # en CLIMAVER y con eje guía en una cara: codo y reducción aparte
                free_out = length[so] - (l_red if s_out.section != s_in.section and not red_in_elbow else 0.0) \
                    - emb_res.get(so, 0.0)
                if ends_in_elbow(so):
                    free_out *= 0.5                              # el otro medio, para el codo siguiente
                free_in = length[sin] - trim_s[sin]
                up = into.get(segs[sin].n_from)
                if up is not None and ends_in_elbow(up):
                    free_in = min(free_in, 0.5 * length[sin])       # el otro medio es del codo anterior
                avail = min(free_in, free_out)
                note = ""
                forced = any(f.kind == "codo" and f.subtype == "tacón" for f in fits.get(node, []))
                side = 2 * _extent(f_in, s_in.section, n_vec)
                if s_in.section.shape == "rectangular" and (forced or t > 0.95 * avail) and \
                        getattr(s_out, "material", "") != "flexible":
                    # no cabe el codo de radio: codo de tacón (garganta en escuadra, talón achaflanado)
                    R = side / 2
                    t = R * math.tan(half)
                    if t > 0.95 * avail:
                        note = "codo de tacón: tampoco cabe entero entre los nudos (revisar trazado)"
                        out.notes.append(f"Codo en {node}: {note}")
                    out.tacon.append(node)
                    start = _add(p, u_in, -t)
                    axis = _norm(_cross(u_in, u_out))
                    out.fittings.append(FitGeo("codo", node, start, f_in, s_in.section, s_in.section,
                                               center=_add(start, n_vec, R), axis=axis, angle_deg=ang,
                                               radius=R, note=note, subtype="tacón", climaver=bool(is_cv)))
                    trim_e[sin] += t
                    trim_s[so] += t
                    t = -1.0                                     # ya colocado
                if t > 0.95 * avail:
                    t = max(0.0, 0.95 * avail)
                    R = t / math.tan(half) if half > 0 else 0.0
                    note = "radio reducido: no cabe el de SMACNA entre los nudos"
                    out.notes.append(f"Codo en {node}: {note}")
                if R > 0 and t >= 0 and red_in_elbow:
                    start = _add(p, u_in, -t)
                    axis = _norm(_cross(u_in, u_out))
                    out.fittings.append(FitGeo("codo", node, start, f_in, s_in.section, s_out.section,
                                               center=_add(start, n_vec, R), axis=axis, angle_deg=ang,
                                               radius=R, note=note, frame_out=frames[so], subtype="reducción"))
                    trim_e[sin] += t
                    trim_s[so] += t
                    t = -1.0                                     # reducción ya hecha dentro del codo
                    done_red = True
                if R > 0 and t >= 0:
                    start = _add(p, u_in, -t)
                    axis = _norm(_cross(u_in, u_out))
                    out.fittings.append(FitGeo("codo", node, start, f_in, s_in.section, s_in.section,
                                               center=_add(start, n_vec, R), axis=axis, angle_deg=ang,
                                               radius=R, note=note,
                                               subtype="flexible" if getattr(s_out, "material", "") == "flexible"
                                               else (cv_elbow if s_in.section.shape == "rectangular" else "")))
                    trim_e[sin] += t
                    trim_s[so] += t
            if s_out.section != s_in.section and not done_red:
                p0 = _add(p, u_out, trim_s[so])
                L = min(red_len(s_in.section, s_out.section), 0.9 * (length[so] - trim_s[so]))
                out.fittings.append(FitGeo("reduccion", node, p0, frames[so], s_in.section, s_out.section,
                                           end=_add(p0, u_out, L), frame_out=frames[so], seg_out=so))
                trim_s[so] += L
            dampers = [f for f in fits.get(node, []) if f.kind == "adicional" and f.subtype in DAMPER_TYPES]
            if dampers:
                d = dampers[0]
                if ang >= min_ang or s_out.section != s_in.section:
                    out.notes.append(f"Compuerta '{d.detail}' en {node}: coincide con un codo o una "
                                     "reducción; no se dibuja (muévela a un tramo recto)")
                else:
                    want = d.length or l_damper
                    h_in = min(want / 2, 0.45 * (length[sin] - trim_s[sin] - trim_e[sin]))
                    h_out = min(want / 2, 0.45 * (length[so] - trim_s[so] - trim_e[so]))
                    if h_in + h_out < 0.95 * want:
                        out.notes.append(f"Compuerta '{d.detail}' en {node}: no cabe entera "
                                         f"({h_in + h_out:.0f} de {want:.0f} mm)")
                    out.fittings.append(FitGeo("compuerta", node, _add(p, u_in, -h_in), f_in, s_in.section,
                                               s_in.section, end=_add(p, u_in, h_out), frame_out=f_in,
                                               subtype=d.subtype, name=d.detail,
                                               note="" if d.length else "largo de dibujo representativo"))
                    trim_e[sin] += h_in
                    trim_s[so] += h_out
        else:
            # derivación: cuerpo de te (tramo del tronco de L1 = mayor ramal + holgura, como la
            # UNE 100717) con el ramal naciendo en su pared y el paso recto a continuación. En rectangular, la
            # bifurcación de la UNE 100716 (3.9): cada ramal a 90° sale del tronco con un codo de 90° (su L2 es el
            # desarrollo del codo), con la pared interior del codo en la del tronco.
            straight = min(outs, key=lambda so: math.acos(max(-1.0, min(1.0, _dot(u_in, unit[so])))))
            if _dot(u_in, unit[straight]) < math.cos(math.radians(45)):
                straight = None
            branches = [so for so in outs if so != straight]
            from .une_en1506 import rect_elbow_center_radius_mm
            elbows = {}
            # en CLIMAVER, la derivación del Método del Tramo Recto (manual de montaje CLIMAVER 2026, 2.4): el ramal
            # sale del tronco a 45° y gira otros 45° (codo MTR de tres piezas, o redondo si se elige así)
            # zapato (manual CLIMAVER 2.4.4): con paso recto, el ramal más bajo que el principal sale a 90° con su
            # cara de aguas arriba a 45° (core/climaver.zapato_dims)
            shoes = {}
            # sin paso recto (te al final del principal, Juancar 2026-12-20: «haz la te»): el principal acaba en
            # tapa pasado el último zapato y cada ramal sale con su zapato
            if is_cv and (straight or len(branches) > 1):
                from .climaver import CORONA_LARGO_MM, ZAPATO_MM, zapato_dims, zapato_transforma
                for b in branches:
                    if b in face_necks:
                        continue
                    zd = zapato_dims(s_in.section, segs[b].section, u_in, unit[b], neck_along(net, segs, b))
                    o = _extent(f_in, s_in.section, unit[b])
                    corona = CORONA_LARGO_MM if segs[b].section.shape == "circular" else 0.0
                    if zd and o + ZAPATO_MM + corona < 0.9 * length[b]:
                        shoes[b] = (zd[0], o, ZAPATO_MM, zd[1])
            if s_in.section.shape == "rectangular":
                for b in branches:
                    if b in shoes or b in face_necks:
                        continue
                    sb = segs[b].section
                    if sb is None or sb.shape != "rectangular" or abs(_dot(u_in, unit[b])) > 0.17:
                        continue
                    wb = 2 * _extent(frames[b], sb, u_in)            # ancho del ramal en el plano del giro
                    W = 2 * _extent(f_in, s_in.section, unit[b])     # ancho del tronco hacia el ramal
                    rc = rect_elbow_center_radius_mm(wb, rw)
                    o = W / 2 - wb / 2                               # pared interior del codo en la del tronco
                    if rc > 0.9 * (length[sin] - trim_s[sin]) or o + rc > 0.9 * length[b]:
                        continue                                     # no cabe: te de cuerpo recto
                    elbows[b] = (wb, rc, o)
            if elbows:
                # el tronco llega hasta el plano de entrada de los codos; si hay paso recto (o ramales sin
                # codo), sigue con su sección hasta el nudo; si todo son codos, el cuerpo no tiene largo
                d_up = min(max(rc for _, rc, _ in elbows.values()), 0.9 * (length[sin] - trim_s[sin]))
                rest = [b for b in branches if b not in elbows]
                half_in = d_up
                half_out = max((_extent(frames[b], segs[b].section, u_in) for b in rest), default=0.0)
                if not straight and not rest:
                    half_in, half_out = d_up, -d_up
            else:
                l1 = max(2 * _extent(frames[b], segs[b].section, u_in) for b in branches) + tee_extra
                if straight:
                    half_in = min(l1 / 2, 0.9 * (length[sin] - trim_s[sin]))
                    half_out = min(l1 / 2, 0.9 * length[straight])
                else:
                    # te sin paso recto (el tronco llega de frente y se abre a los dos lados): el cuerpo
                    # pasa del nudo hasta la pared del otro lado de los ramales, para que su boca quede entera
                    ext = max(_extent(frames[b], segs[b].section, u_in) for b in branches)
                    half_out = ext
                    half_in = min(max(l1 - ext, ext), 0.9 * (length[sin] - trim_s[sin]))
            room = max((face_necks[b] for b in branches if b in face_necks), default=0.0)
            if room and straight:                        # la rejilla de cara cabe entera antes de la reducción
                half_in = max(half_in, min(room, 0.9 * (length[sin] - trim_s[sin])))
                half_out = max(half_out, min(room, 0.9 * length[straight]))
            if shoes:                                    # el cuerpo abarca la base del zapato (ancho + 45°)
                half_in = max(half_in, min(max(wb / 2 + lz for wb, _, lz, _ in shoes.values()) + tee_extra / 2,
                                           0.9 * (length[sin] - trim_s[sin])))
                half_out = max(half_out, min(max(wb / 2 for wb, *_ in shoes.values()) + tee_extra / 2,
                                             0.9 * length[straight]) if straight else
                               max(wb / 2 for wb, *_ in shoes.values()) + tee_extra / 2)
            body = FitGeo("derivacion", node, _add(p, u_in, -half_in), f_in, s_in.section, s_in.section,
                          end=_add(p, u_in, half_out), frame_out=f_in)
            body.branch_starts = []
            body.branch_elbows = []
            out.fittings.append(body)
            trim_e[sin] += half_in
            half_out = max(half_out, 0.0)
            for so in outs:
                s_out = segs[so]
                if so == straight:
                    trim_s[so] += half_out
                    if s_out.section != s_in.section:
                        p0 = _add(p, unit[so], trim_s[so])
                        L = min(red_len(s_in.section, s_out.section), 0.9 * (length[so] - trim_s[so]))
                        out.fittings.append(FitGeo("reduccion", node, p0, frames[straight], s_in.section,
                                                   s_out.section, end=_add(p0, unit[so], L), frame_out=frames[so],
                                                   seg_out=so))
                        trim_s[so] += L
                elif so in shoes:
                    wb, o, lz, hz = shoes[so]
                    d = unit[so]
                    base = _add(p, d, o)                     # boca en la pared del principal, en el eje del ramal
                    round_ = s_out.section.shape == "circular"
                    if round_:                               # a un difusor: zapato cuadrado, tapa y manguito corona
                        from .section import Section
                        zsec = Section("rectangular", *((hz, wb) if abs(d[2]) > 0.98 else (wb, hz)))
                        note = (f"zapato de CLIMAVER {wb:.0f}x{hz:.0f} con tapa y manguito corona "
                                f"Ø{s_out.section.a:.0f} (manual CLIMAVER 3.3)")
                    else:
                        zsec = s_out.section
                        note = "zapato MTR: ramal más bajo que el principal, cara de aguas arriba a 45° (manual CLIMAVER 2.4.4)"
                    trans = round_ and zapato_transforma(s_out.section, (wb, hz))   # transformación excéntrica
                    if trans:
                        note = (f"zapato de CLIMAVER {wb:.0f}x{hz:.0f} y transformación excéntrica a "
                                f"Ø{s_out.section.a:.0f} con la cara de arriba recta")
                    zf = FitGeo("zapato", node, base, frames[so], zsec, s_out.section, center=base, axis=u_in,
                                end=_add(base, d, lz), frame_out=frames[so], radius=lz, seg_out=so, climaver=True,
                                note=note, subtype="corona" if round_ and not trans else "")
                    body.branch_elbows.append(zf)
                    if trans:
                        # Juancar: «reducir de cuadrado a circular excéntrica»: tras el zapato, del zapato al Ø con la
                        # cara de arriba recta (en un ramal vertical, centrada)
                        t0 = _add(base, d, lz)
                        L = min(red_len(zsec, s_out.section), 0.9 * (length[so] - (o + lz)))
                        dzt = -(s_out.section.a - hz) / 2 if abs(d[2]) < 0.98 else 0.0
                        t1 = _add(_add(t0, d, L), (0.0, 0.0, 1.0), dzt)
                        out.fittings.append(FitGeo("reduccion", node, t0, frames[so], zsec, s_out.section, end=t1,
                                                   frame_out=frames[so], seg_out=so, climaver=True,
                                                   subtype="excéntrica, cara de arriba recta"
                                                   if abs(d[2]) < 0.98 else "concéntrica",
                                                   note=note))
                        trim_s[so] += o + lz + L
                        start_dz[so] = dzt
                        body.branch_starts.append((so, _add(_add(p, d, trim_s[so]), (0.0, 0.0, 1.0), dzt)))
                        continue
                    trim_s[so] += o + lz + (CORONA_LARGO_MM if round_ else 0.0)
                    body.branch_starts.append((so, _add(p, d, trim_s[so])))
                elif so in elbows:
                    wb, rc, o = elbows[so]
                    d = unit[so]
                    st0 = _add(_add(p, d, o), u_in, -rc)
                    fr = (_cross(frames[so][1], u_in), frames[so][1], u_in)
                    eb = FitGeo("codo", node, st0, fr, s_out.section, s_out.section,
                                center=_add(st0, d, rc), axis=_norm(_cross(u_in, d)), angle_deg=90.0,
                                radius=rc, subtype=cv_elbow if is_cv else "", seg_out=so,
                                note="derivación MTR a 45° (manual CLIMAVER 2.4)" if is_cv else
                                "ramal de la bifurcación (UNE 100716 3.9)")
                    body.branch_elbows.append(eb)
                    trim_s[so] += o + rc
                    body.branch_starts.append((so, _add(p, d, trim_s[so])))
                else:
                    off = _extent(f_in, s_in.section, unit[so])
                    trim_s[so] += min(off, 0.9 * length[so])
                    body.branch_starts.append((so, _add(p, unit[so], trim_s[so])))
    # 2b) embocaduras de rejilla (core/embocadura.py): al final del tramo que llega al terminal
    from .section import Section
    for tid, tr in res.terminals.items():
        sid = into.get(tr.node)
        if not getattr(tr, "emb_size", "") or sid is None:
            continue
        if any(fn and fn[1] == sid for fn in [face_neck(net, res, tid)]):
            continue                                 # rejilla sobre la cara del conducto: sin embocadura
        w, h = (float(x) for x in tr.emb_size.split("x"))
        free = length[sid] - trim_s[sid] - trim_e[sid]
        L = min(tr.emb_len, 0.9 * free)
        if L < 1.0:
            out.notes.append(f"Embocadura de {tr.name}: no cabe en el tramo {sid}")
            continue
        u = unit[sid]
        end = _add(pos[tr.node], u, -trim_e[sid])
        out.fittings.append(FitGeo("embocadura", tr.node, _add(end, u, -L), frames[sid], segs[sid].section,
                                   Section("rectangular", w, h), end=end, frame_out=frames[sid],
                                   name=f"embocadura {tr.name}"))
        trim_e[sid] += L
    # 2c) embocadura a máquina (solver._machine_mouth): de la boca del equipo al primer tramo, al principio de él
    mm = getattr(res, "machine_mouth", None)
    if mm and mm.get("seg") in segs:
        sid = mm["seg"]
        w, h = (float(x) for x in mm["size"].split("x"))
        free = length[sid] - trim_s[sid] - trim_e[sid]
        L = min(float(mm["len"]), 0.9 * free)
        if L < 1.0:
            out.notes.append(f"Embocadura a máquina: no cabe en el tramo {sid}")
        else:
            u = unit[sid]
            a0 = _add(pos[segs[sid].n_from], u, trim_s[sid])
            out.fittings.append(FitGeo("embocadura", segs[sid].n_from, a0, frames[sid], Section("rectangular", w, h),
                                       segs[sid].section, end=_add(a0, u, L), frame_out=frames[sid],
                                       name="embocadura a máquina", subtype="máquina", climaver=is_cv,
                                       note=f"embocadura a máquina {mm['size']} → {mm['face']}"
                                            f"{' (reducción a dos caras, manual CLIMAVER 2.5.2)' if is_cv else ''}"))
            trim_s[sid] += L
    # 3) tramos recortados
    for sid, s in segs.items():
        a, b = pos[s.n_from], pos[s.n_to]
        u = unit[sid]
        out.segments[sid] = SegGeo(sid, _add(_add(a, u, trim_s[sid]), (0.0, 0.0, 1.0), start_dz.get(sid, 0.0)),
                                   _add(b, u, -trim_e[sid]), frames[sid], s.section, trim_s[sid], trim_e[sid])
        if trim_s[sid] + trim_e[sid] > length[sid] + 1e-6:
            out.notes.append(f"Tramo {sid} más corto que sus piezas: revisar trazado")
    if guide in ("arriba", "abajo"):
        _apply_guide(out, segs, frames, into, children, guide)
    elif is_cv:
        _eccentric_round(out, segs, frames, children, net)
    return out


def _eccentric_round(out: "Plan3D", segs, frames, children, net) -> None:
    """CLIMAVER con eje centrado que sigue en circular (Juancar: «reducir de cuadrado a circular excéntrica»): la
    transformación de cuadrado a redondo es excéntrica con la cara de ARRIBA recta (criterio RedAire: el conducto
    va colgado del forjado), así que el circular que sigue sube (alto − Ø)/2. Sube todo lo rígido aguas abajo hasta
    los flexibles (que se tienden desde la boca subida hasta el difusor, sin moverlo) y los terminales."""
    up = lambda p, d: (p[0], p[1], p[2] + d)                       # noqa: E731
    term_nodes = {t.node for t in net.terminals.values()}
    for f in list(out.fittings):
        if f.kind != "reduccion" or f.subtype or f.section_out is None or f.seg_out not in segs or \
                f.section_in.shape != "rectangular" or f.section_out.shape != "circular" or \
                abs(f.frame_in[2][2]) > 0.99:
            continue
        dz = (2 * _extent(f.frame_in, f.section_in, (0.0, 0.0, 1.0)) - f.section_out.a) / 2
        f.subtype = "excéntrica, cara de arriba recta"
        if dz <= 0.5:                      # Ø = alto: la cara de arriba ya sale recta, sin subir nada
            f.note = "transformación de cuadrado a redondo, cara de arriba recta (Ø igual al alto)"
            continue
        f.end = up(f.end, dz)
        f.note = (f"transformación de cuadrado a redondo excéntrica, cara de arriba recta (el circular sube "
                  f"{dz:.0f} mm)")
        sub, stack = set(), [f.seg_out]                           # tramos rígidos aguas abajo
        while stack:
            sid = stack.pop()
            sub.add(sid)
            if getattr(segs[sid], "material", "") == "flexible" or segs[sid].n_to in term_nodes:
                continue
            stack.extend(children.get(segs[sid].n_to, []))
        nodes = {segs[sid].n_to for sid in sub if getattr(segs[sid], "material", "") != "flexible"
                 and segs[sid].n_to not in term_nodes}
        for sid in sub:
            sg = out.segments.get(sid)
            if sg is None:
                continue
            sg.start = up(sg.start, dz)
            if getattr(segs[sid], "material", "") != "flexible" and segs[sid].n_to not in term_nodes:
                sg.end = up(sg.end, dz)
                out.seg_dz[sid] = dz
        for g in out.fittings:
            if g.node not in nodes:
                continue
            g.start = up(g.start, dz)
            if g.center is not None:
                g.center = up(g.center, dz)
            if g.end is not None:
                g.end = up(g.end, dz)
            for e in g.branch_elbows:
                e.start = up(e.start, dz)
                if e.center is not None:
                    e.center = up(e.center, dz)
                if e.end is not None:
                    e.end = up(e.end, dz)
            g.branch_starts = [(so, up(pt, dz)) for so, pt in g.branch_starts]
        for nd in nodes:
            out.node_dz[nd] = dz


def _guide_dz(section, frame, guide: str) -> float:
    """Desplazamiento vertical del eje (mm) para que la cara de arriba o de abajo quede en la línea del trazado
    (eje guía); 0 en montantes (eje vertical) y con eje centrado."""
    if guide not in ("arriba", "abajo") or section is None or abs(frame[2][2]) > 0.99:
        return 0.0
    h = 2 * _extent(frame, section, (0.0, 0.0, 1.0))
    return -h / 2 if guide == "arriba" else h / 2


def _apply_guide(out: "Plan3D", segs, frames, into, children, guide: str) -> None:
    """Eje guía en una cara (arriba o abajo): baja o sube cada tramo horizontal medio alto, para que esa cara
    siga la línea del trazado en toda la red. Las reducciones quedan excéntricas (la cara guía, recta), los codos
    y tes se mueven con su tramo y los montantes se alargan o acortan hasta los tramos que unen."""
    out.guide = guide
    dz = {sid: _guide_dz(segs[sid].section, frames[sid], guide) for sid in segs}
    out.seg_dz = dict(dz)
    up = lambda p, d: (p[0], p[1], p[2] + d)                       # noqa: E731
    for sid, sg in out.segments.items():
        if abs(frames[sid][2][2]) > 0.99:                          # montante: hasta el eje de lo que une
            s = segs[sid]
            par = into.get(s.n_from)
            kid = next((c for c in children.get(s.n_to, []) if abs(frames[c][2][2]) <= 0.99), None)
            sg.start = up(sg.start, dz.get(par, 0.0) if par else 0.0)
            sg.end = up(sg.end, dz.get(kid, 0.0) if kid else 0.0)
        else:
            sg.start, sg.end = up(sg.start, dz[sid]), up(sg.end, dz[sid])
    for f in out.fittings:
        sin = into.get(f.node)
        d_in = d_out = _guide_dz(f.section_in, f.frame_in, guide)
        if f.kind == "codo" and abs(f.frame_in[2][2]) > 0.99:      # codo que sale de un montante
            kid = next((c for c in children.get(f.node, []) if abs(frames[c][2][2]) <= 0.99), None)
            d_in = dz.get(kid, 0.0) if kid else 0.0
        f.start = up(f.start, d_in)
        if f.center is not None:
            f.center = up(f.center, d_in)
        if f.end is not None:
            d_out = _guide_dz(f.section_out or f.section_in, f.frame_out or f.frame_in, guide)
            f.end = up(f.end, d_out if f.kind in ("reduccion", "embocadura") else d_in)
        if f.kind == "reduccion" and f.section_out is not None and abs(d_out - d_in) > 0.5:
            f.subtype = f"excéntrica, cara de {guide} recta"
        for e in f.branch_elbows:
            d_b = _guide_dz(e.section_in, e.frame_in, guide)
            e.start = up(e.start, d_b)
            e.center = up(e.center, d_b)
            if e.end is not None:
                e.end = up(e.end, d_b)
        f.branch_starts = [(so, up(pt, dz.get(so, 0.0))) for so, pt in f.branch_starts]
        if sin is not None:
            out.node_dz.setdefault(f.node, dz.get(sin, 0.0))
    for sid, s in segs.items():                                    # nudos (rejillas, registros): el del tramo
        out.node_dz.setdefault(s.n_to, dz[sid])
        out.node_dz.setdefault(s.n_from, dz[sid])


def elbow_end(f: FitGeo) -> Vec:
    """Punto de salida del codo en el eje (para comprobar que casa con el tramo siguiente)."""
    v = _add(f.start, f.center, -1.0)
    return _add(f.center, _rotate(v, f.axis, math.radians(f.angle_deg)))


@dataclass
class PanelGeo:
    """Registro de inspección (core/registros.py) para dibujar: placa A x B sobre una cara."""
    rid: str
    seg: str
    center: Vec                      # centro de la placa, sobre la cara exterior del conducto
    normal: Vec                      # hacia fuera de la cara
    u: Vec                           # eje del conducto (lado A)
    v: Vec                           # transversal (lado B)
    a: float
    b: float


def panels(net, res, pl: "Plan3D", with_insulation: bool = False) -> List[PanelGeo]:
    """Placas de los registros: en el tramo recto (recortado por las piezas), en la cara inferior o
    lateral que eligió core/registros.size_for; ``with_insulation`` la pone sobre el aislamiento."""
    out = []
    pos = {nid: n.xyz for nid, n in net.nodes.items()}
    for r in getattr(res, "registros", []) or []:
        sg, s = pl.segments.get(r.seg), res.segments.get(r.seg)
        if sg is None or s is None or not r.a:
            continue
        p0 = pos[s.n_from]
        u = _norm(tuple(pos[s.n_to][i] - p0[i] for i in range(3)))
        dz = getattr(pl, "seg_dz", {}).get(r.seg, 0.0)              # eje guía en una cara
        p0 = (p0[0], p0[1], p0[2] + dz)
        t0 = sum((sg.start[i] - p0[i]) * u[i] for i in range(3))
        t1 = sum((sg.end[i] - p0[i]) * u[i] for i in range(3))
        half = r.a / 2.0
        t = r.pos_m * 1000.0
        t = min(max(t, t0 + half), t1 - half) if t1 - t0 > r.a else 0.5 * (t0 + t1)
        x, y, _ = sg.frame
        cands = [x, tuple(-c for c in x), y, tuple(-c for c in y)]
        down = min(cands, key=lambda d: d[2])
        if r.face == "lateral":
            n = min((d for d in cands if abs(_dot(d, down)) < 0.5), key=lambda d: d[1] + d[0])
        else:
            n = down
        ins = (s.insulation_mm or 0.0) if with_insulation else 0.0
        st = getattr(res, "settings", None)
        if getattr(st, "duct_type", "") == "climaver" and sg.section.shape == "rectangular":
            from .climaver import product
            ins = product(st.climaver)["e"]                 # sobre la cara exterior del panel
        off = _extent(sg.frame, sg.section, n) + ins
        c = tuple(p0[i] + u[i] * t + n[i] * off for i in range(3))
        out.append(PanelGeo(r.id, r.seg, c, n, u, _cross(n, u), r.a, r.b))
    return out
