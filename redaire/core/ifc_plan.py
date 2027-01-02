# SPDX-License-Identifier: GPL-3.0-or-later
"""Plano de una planta sacado de un IFC de arquitectura o estructura, para usarlo como plantilla.

Como un plano de planta de arquitectura: se **cortan** a una altura sobre el suelo (``CUT_H``, 1,00 m,
criterio RedAire, editable) los muros, pilares, puertas, ventanas, escaleras y muros cortina de la planta, y las
**vigas** se dibujan en proyección (su huella, en su capa). Además devuelve, para crear objetos de RedAire:
  * ``members``: vigas y pilares con su huella y su franja de cotas (las vigas cuentan como descuelgue en el
    trazado, como las que se dibujan a mano);
  * ``spaces``: los IfcSpace de la planta (nombre y contorno cortado a la misma altura), para crear locales.

Capas: «IFC muros», «IFC pilares», «IFC vigas (proyección)», «IFC puertas», «IFC ventanas», «IFC escaleras»,
«IFC otros» y «IFC espacios».

La geometría de cada elemento la da ifcopenshell (mallas de triángulos en coordenadas del mundo). El corte de
la malla con el plano z = cota de corte (:func:`slice_mesh` y :func:`chain`) es Python puro y tiene pruebas;
la lectura del IFC (:func:`read`) necesita ifcopenshell (FreeCAD 1.0+ lo trae con el banco BIM).

Cotas: z relativas al suelo de la planta del IFC (su Elevation), para colocarlas sobre la cota de la planta
de RedAire.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .dxf import Drawing
from .georef import Marco, marco_de

Pt = Tuple[float, float]
P3 = Tuple[float, float, float]

CUT_H = 1000.0          # mm sobre el suelo: altura del plano de corte (criterio RedAire, como un plano de planta)
CHAIN_TOL = 1.0         # mm para unir segmentos del corte

#: clase IFC → capa (las que se cortan)
CUT_LAYERS = {
    "IfcWall": "IFC muros", "IfcWallStandardCase": "IFC muros", "IfcCurtainWall": "IFC muros",
    "IfcColumn": "IFC pilares", "IfcColumnStandardCase": "IFC pilares",
    "IfcDoor": "IFC puertas", "IfcDoorStandardCase": "IFC puertas",
    "IfcWindow": "IFC ventanas", "IfcWindowStandardCase": "IFC ventanas",
    "IfcStair": "IFC escaleras", "IfcStairFlight": "IFC escaleras", "IfcRamp": "IFC escaleras",
    "IfcRampFlight": "IFC escaleras",
    "IfcPlate": "IFC otros", "IfcMember": "IFC otros", "IfcRailing": "IFC otros",
    "IfcBuildingElementProxy": "IFC otros", "IfcPile": "IFC pilares", "IfcFooting": "IFC otros",
}
BEAM_LAYER = "IFC vigas (proyección)"
SPACE_LAYER = "IFC espacios"
BEAM_CLASSES = ("IfcBeam", "IfcBeamStandardCase")
COLUMN_CLASSES = ("IfcColumn", "IfcColumnStandardCase")


@dataclass
class Member:
    """Viga o pilar del IFC (cotas relativas al suelo de la planta)."""
    kind: str               # viga | pilar
    name: str
    guid: str
    poly: List[Pt]
    z0: float
    z1: float


@dataclass
class Space:
    """IfcSpace de la planta: nombre (Name + LongName) y contorno cortado."""
    name: str
    guid: str
    poly: List[Pt]


@dataclass
class IfcPlan:
    """Resultado de :func:`read`."""
    drawing: Drawing
    storey: str = ""
    elevation: float = 0.0          # mm (Elevation de la planta en el IFC)
    members: List[Member] = field(default_factory=list)
    spaces: List[Space] = field(default_factory=list)
    counts: Dict[str, int] = field(default_factory=dict)
    marco: Optional[Marco] = None   # origen, norte y unidades del archivo (core/georef.py)


# ---------------------------------------------------------------- geometría pura
def slice_mesh(verts: Sequence[P3], faces: Sequence[Tuple[int, int, int]], z: float) -> List[Tuple[Pt, Pt]]:
    """Segmentos de la sección de una malla de triángulos con el plano horizontal ``z``."""
    out = []
    for f in faces:
        pts = [verts[i] for i in f]
        above = [p[2] > z for p in pts]
        if all(above) or not any(above):
            continue
        cut = []
        for i in range(3):
            a, b = pts[i], pts[(i + 1) % 3]
            if (a[2] > z) != (b[2] > z):
                t = (z - a[2]) / (b[2] - a[2])
                cut.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        if len(cut) == 2 and math.hypot(cut[1][0] - cut[0][0], cut[1][1] - cut[0][1]) > 1e-6:
            out.append((cut[0], cut[1]))
    return out


def chain(segs: Sequence[Tuple[Pt, Pt]], tol: float = CHAIN_TOL) -> List[List[Pt]]:
    """Une segmentos que comparten extremo (a ``tol``) en polilíneas (cerradas si vuelven al inicio)."""
    def key(p):
        return (round(p[0] / tol), round(p[1] / tol))

    ends: Dict[tuple, List[int]] = {}
    for i, (a, b) in enumerate(segs):
        ends.setdefault(key(a), []).append(i)
        ends.setdefault(key(b), []).append(i)
    used = [False] * len(segs)
    out: List[List[Pt]] = []
    for i in range(len(segs)):
        if used[i]:
            continue
        used[i] = True
        line = [segs[i][0], segs[i][1]]
        for forward in (True, False):
            while True:
                tip = line[-1] if forward else line[0]
                nxt = None
                for j in ends.get(key(tip), []):
                    if not used[j]:
                        nxt = j
                        break
                if nxt is None:
                    break
                used[nxt] = True
                a, b = segs[nxt]
                other = b if key(a) == key(tip) else a
                if forward:
                    line.append(other)
                else:
                    line.insert(0, other)
        out.append(_simplify(line))
    return out


def _simplify(pl: List[Pt]) -> List[Pt]:
    """Quita puntos repetidos y alineados (las mallas trianguladas parten las caras en muchos segmentos)."""
    pts: List[Pt] = []
    for p in pl:
        if not pts or math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) > 1e-6:
            pts.append(p)
    if len(pts) < 3:
        return pts
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = out[-1], pts[i], pts[i + 1]
        L = math.hypot(c[0] - a[0], c[1] - a[1])
        dist = abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / L if L > 1e-9 else 1.0
        if dist > 0.5:                     # mm: b no está en la recta a-c
            out.append(b)
    out.append(pts[-1])
    return out


def hull(points: Sequence[Pt]) -> List[Pt]:
    """Envolvente convexa (Andrew), en sentido antihorario, sin repetir el primero."""
    pts = sorted(set((round(p[0], 3), round(p[1], 3)) for p in points))
    if len(pts) <= 2:
        return list(pts)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def biggest_closed(polys: Sequence[List[Pt]]) -> Optional[List[Pt]]:
    """El contorno cerrado de mayor área (sin repetir el primero), o None."""
    best, best_a = None, 0.0
    for pl in polys:
        if len(pl) < 4 or math.hypot(pl[0][0] - pl[-1][0], pl[0][1] - pl[-1][1]) > CHAIN_TOL * 2:
            continue
        a = abs(area(pl[:-1]))
        if a > best_a:
            best, best_a = pl[:-1], a
    return best


def area(poly: Sequence[Pt]) -> float:
    """Área con signo (mm²)."""
    return 0.5 * sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                     for i in range(len(poly)))


def section(verts, faces, z) -> List[List[Pt]]:
    """Corte de una malla a la cota ``z``: polilíneas."""
    return chain(slice_mesh(verts, faces, z))


# ---------------------------------------------------------------- lectura del IFC (ifcopenshell)
def storeys(path: str) -> List[Tuple[str, float, str]]:
    """Plantas del IFC: [(nombre, cota mm, GlobalId)] ordenadas por cota."""
    import ifcopenshell
    import ifcopenshell.util.unit
    f = ifcopenshell.open(path)
    return _storeys(f, ifcopenshell.util.unit.calculate_unit_scale(f) * 1000.0)


def _storeys(f, to_mm):
    import ifcopenshell.util.placement
    out = []
    for s in f.by_type("IfcBuildingStorey"):
        z = s.Elevation
        if z is None and s.ObjectPlacement is not None:
            try:
                z = ifcopenshell.util.placement.get_local_placement(s.ObjectPlacement)[2][3]
            except Exception:
                z = None
        out.append((s.Name or s.LongName or s.GlobalId, 0.0 if z is None else float(z) * to_mm, s.GlobalId))
    return sorted(out, key=lambda t: t[1])


def _placement_z(st, to_mm, default):
    """Cota del suelo de la planta según su colocación (la de la geometría); si no, ``default``."""
    import ifcopenshell.util.placement
    try:
        return float(ifcopenshell.util.placement.get_local_placement(st.ObjectPlacement)[2][3]) * to_mm
    except Exception:
        return default


def _mesh(settings, el):
    """(vértices en mm, caras) de un elemento en coordenadas del mundo, o None."""
    import ifcopenshell.geom
    try:
        sh = ifcopenshell.geom.create_shape(settings, el)
    except Exception:
        return None
    g = getattr(sh, "geometry", sh)
    v = list(g.verts)
    fa = list(g.faces)
    verts = [(v[i] * 1000.0, v[i + 1] * 1000.0, v[i + 2] * 1000.0) for i in range(0, len(v), 3)]
    faces = [(fa[i], fa[i + 1], fa[i + 2]) for i in range(0, len(fa), 3)]
    return verts, faces


def _in_storey(el, storey) -> bool:
    import ifcopenshell.util.element
    try:
        c = ifcopenshell.util.element.get_container(el) or ifcopenshell.util.element.get_aggregate(el)
    except Exception:
        return False
    seen = 0
    while c is not None and seen < 8:
        if c == storey:
            return True
        if c.is_a("IfcBuildingStorey"):
            return False
        c = ifcopenshell.util.element.get_aggregate(c)
        seen += 1
    return False


def read(path: str, storey_guid: str = "", cut_h: float = CUT_H, storey_name: str = "") -> IfcPlan:
    """Plano de la planta del IFC (por GlobalId o nombre; sin ninguno, la primera) cortado a ``cut_h`` mm
    sobre su suelo. Requiere ifcopenshell."""
    try:
        import ifcopenshell
        import ifcopenshell.geom
        import ifcopenshell.util.unit
    except ImportError:
        raise ValueError("para leer IFC hace falta ifcopenshell (viene con FreeCAD 1.0 o posterior y su banco BIM)")
    f = ifcopenshell.open(path)
    to_mm = ifcopenshell.util.unit.calculate_unit_scale(f) * 1000.0
    sts = f.by_type("IfcBuildingStorey")
    if not sts:
        raise ValueError("el IFC no tiene plantas (IfcBuildingStorey)")
    st = next((s for s in sts if storey_guid and s.GlobalId == storey_guid), None) or \
        next((s for s in sts if storey_name and (s.Name or s.LongName) == storey_name), None)
    if st is None:
        if storey_guid or storey_name:
            raise ValueError(f"no encuentro la planta «{storey_name or storey_guid}» en el IFC")
        st = sts[0]
    elev = next(z for n, z, g in _storeys(f, to_mm) if g == st.GlobalId)
    elev = _placement_z(st, to_mm, elev)        # la geometría va en coordenadas del mundo
    zc = elev + cut_h
    settings = ifcopenshell.geom.settings()
    try:
        settings.set(settings.USE_WORLD_COORDS, True)
    except Exception:
        settings.set("use-world-coords", True)
    plan = IfcPlan(Drawing(units_src="IFC (mm)"), st.Name or st.LongName or st.GlobalId, elev)
    plan.marco = marco_de(f)
    d = plan.drawing
    for el in f.by_type("IfcProduct"):
        cls = el.is_a()
        if el.is_a("IfcSpatialStructureElement") and not el.is_a("IfcSpace"):
            continue
        if not (cls in CUT_LAYERS or cls in BEAM_CLASSES or el.is_a("IfcSpace")):
            continue
        if not _in_storey(el, st):
            continue
        m = _mesh(settings, el)
        if m is None:
            continue
        verts, faces = m
        if not verts:
            continue
        zs = [p[2] for p in verts]
        z0, z1 = min(zs), max(zs)
        name = el.Name or el.GlobalId
        if el.is_a("IfcSpace"):
            zz = zc if z0 < zc < z1 else (z0 + z1) / 2.0
            polys = section(verts, faces, zz)
            for pl in polys:
                d.add(SPACE_LAYER, pl)
            poly = biggest_closed(polys)
            if poly:
                long = getattr(el, "LongName", None) or ""
                nm = " ".join(x for x in (el.Name or "", long) if x).strip() or el.GlobalId
                plan.spaces.append(Space(nm, el.GlobalId, poly))
            plan.counts["IfcSpace"] = plan.counts.get("IfcSpace", 0) + 1
            continue
        if cls in BEAM_CLASSES:
            h = hull([(p[0], p[1]) for p in verts])
            if len(h) >= 3:
                d.add(BEAM_LAYER, h + [h[0]])
                plan.members.append(Member("viga", name, el.GlobalId, h, z0 - elev, z1 - elev))
            plan.counts[cls] = plan.counts.get(cls, 0) + 1
            continue
        if not (z0 < zc < z1):
            continue
        polys = section(verts, faces, zc)
        for pl in polys:
            d.add(CUT_LAYERS[cls], pl)
        if cls in COLUMN_CLASSES:
            h = hull([p for pl in polys for p in pl])
            if len(h) >= 3:
                plan.members.append(Member("pilar", name, el.GlobalId, h, z0 - elev, z1 - elev))
        plan.counts[cls] = plan.counts.get(cls, 0) + 1
    if d.count == 0:
        d.warnings.append(f"La planta «{plan.storey}» no tiene muros, pilares ni espacios que cortar a "
                          f"{cut_h:.0f} mm sobre su suelo.")
    return plan
