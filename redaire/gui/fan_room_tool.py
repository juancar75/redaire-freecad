# SPDX-License-Identifier: GPL-3.0-or-later
"""Sala de ventiladores (pedido de Juancar, 2026-12-08: en las salas pequeñas las piezas especiales van muy juntas).

Guiado: (1) contorno de la sala (esquinas, pinchar dentro o polilínea cerrada), (2) su altura libre, (3) RedAire
dibuja cada pieza a su medida real (el 3D de las redes calculadas, el ventilador con sus accesorios y los
silenciadores) y marca en rojo lo que no cabe (se mete en un muro, el techo o el suelo, o choca con otra pieza,
un pilar o una viga) y en ámbar lo que ha tenido que achicar. Una lista, en el orden del aire desde el ventilador,
dice qué pasa con cada pieza; «Pieza especial» la cambia y «Repasar» vuelve a mirar. (4) «Detalle DXF de la
sala»: planta y corte de la sala con marcas y leyenda (``gui/detail.py``). Lo que no necesita FreeCAD está en
``core/fan_room.py``."""
from __future__ import annotations

import math

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part

from ..core import fan_room as fr
from ..core import garage as gar
from . import objects
from .qt import QtWidgets

TYPE = "RedAire_FanRoom"
CMD = "RedAire_FanRoom"
OVERLAY = "RedAireRevisionSala"           # marca de los sólidos de colores de la revisión (se borran al cerrar)
RED, AMBER = (0.9, 0.1, 0.1), (1.0, 0.6, 0.0)


class FanRoom(objects._Proxy):
    """Sala de ventiladores: contorno en planta (Puntos), planta, cota del suelo y altura libre."""
    TYPE = TYPE

    def __init__(self, obj):
        super().__init__(obj)
        g = "Sala de ventiladores"
        obj.addProperty("App::PropertyVectorList", "Puntos", g, "Esquinas del contorno (cara interior de los muros)")
        obj.addProperty("App::PropertyString", "Planta", g, "Planta a la que pertenece")
        obj.addProperty("App::PropertyFloat", "Suelo", g, "Cota del suelo de la sala (mm)")
        obj.addProperty("App::PropertyFloat", "AlturaLibre", g, "Altura libre suelo-techo de la sala (mm)")
        obj.addProperty("App::PropertyFloat", "Area", g, "Área de la sala (m²)")
        obj.setEditorMode("Area", 1)
        _sector_prop(obj)
        plenum_props(obj)
        obj.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
        obj.RedAirePlantilla = True

    def execute(self, obj):
        pts = list(obj.Puntos)
        if len(pts) < 3:
            return
        obj.Area = gar.polygon_area([(p.x, p.y) for p in pts]) / 1e6
        z0, h = float(obj.Suelo), max(float(obj.AlturaLibre), 1.0)
        lo = [App.Vector(p.x, p.y, z0) for p in pts]
        hi = [App.Vector(p.x, p.y, z0 + h) for p in pts]
        edges = [Part.makePolygon(lo + [lo[0]]), Part.makePolygon(hi + [hi[0]])]
        edges += [Part.makeLine(a, b) for a, b in zip(lo, hi)]
        obj.Shape = Part.makeCompound(edges)      # solo aristas: no es un sólido (no cuenta en interferencias)


def plenum_props(obj) -> None:
    """Sala-plenum: el ventilador aspira de la sala (core/plenum.py). Criterios de velocidad editables."""
    g = "Sala-plenum"
    if not hasattr(obj, "Plenum"):
        obj.addProperty("App::PropertyBool", "Plenum", g,
                        "El ventilador aspira de la sala (aspiración no conectada): la red se corta en el muro "
                        "(descarga ζ = 1) y la sala hace de conducto de humos (DB-SI SI 3-8)")
    if not hasattr(obj, "NEntrada"):
        obj.addProperty("App::PropertyFloat", "NEntrada", g,
                        "Criterio de diseño RedAire: velocidad del conducto de entrada n veces menor que la de la "
                        "boca del ventilador (aviso). Con n = 1,5 la descarga pierde el 44 % de la presión dinámica "
                        "de la boca")
        old = float(getattr(obj, "PctEntrada", 100.0) or 100.0)
        obj.NEntrada = 100.0 / old if old not in (0.0, 100.0) else 1.5
        if hasattr(obj, "PctEntrada"):
            try:
                obj.removeProperty("PctEntrada")
            except Exception:
                pass
    if not hasattr(obj, "PctSala"):
        obj.addProperty("App::PropertyFloat", "PctSala", g,
                        "Criterio RedAire: velocidad del aire en la sala ≤ este % de la de la boca (aviso)")
        obj.PctSala = 25.0


def plenum_rooms(doc) -> list:
    """[(sala, contorno [(x, y)], suelo, altura)] de las salas marcadas como plenum."""
    out = []
    for r in rooms(doc):
        if getattr(r, "Plenum", False) and len(r.Puntos) >= 3:
            out.append((r, [(p.x, p.y) for p in r.Puntos], float(r.Suelo), float(r.AlturaLibre)))
    return out


def plenum_split_points(doc, lines) -> list:
    """Puntos donde los ejes cruzan el muro de una sala-plenum (para cortar ahí la red)."""
    from ..core.clash import seg_intersection
    out = []
    for _r, poly, z0, h in plenum_rooms(doc):
        for a, b in lines:
            for i in range(len(poly)):
                c = seg_intersection(a[:2], b[:2], poly[i], poly[(i + 1) % len(poly)])
                if c is None:
                    continue
                L = math.dist(a[:2], b[:2])
                t = math.dist(a[:2], c) / L if L > 1e-9 else 0.0
                z = a[2] + t * (b[2] - a[2])
                if z0 - 1 <= z <= z0 + h + 1:
                    out.append((c[0], c[1], z))
    return out


def plenum_of(doc, net, src_xyz):
    """{"segs", "label"} de la sala-plenum donde está el ventilador de la red, o None."""
    from ..core.clash import point_in_poly
    for r, poly, z0, h in plenum_rooms(doc):
        if not (point_in_poly(src_xyz[:2], poly) and z0 - 1 <= src_xyz[2] <= z0 + h + 1):
            continue
        segs = set()
        for sid, sg in net.segments.items():
            a, b = net.nodes[sg.n1].xyz, net.nodes[sg.n2].xyz
            m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2)
            if point_in_poly(m[:2], poly) and z0 - 1 <= m[2] <= z0 + h + 1:
                segs.add(sid)
        return {"segs": segs, "label": r.Label.lower(), "room": r.Name}
    return None


def _src_obj(net_obj, xyz=None):
    """Ventilador de la red: el de su grupo o, si no, el que está en el nudo de arranque ``xyz``."""
    for o in getattr(net_obj, "Group", []) or []:
        if objects.proxy_type(o) == "RedAire_Source":
            return o
    if xyz is not None:
        for o in net_obj.Document.Objects:
            if objects.proxy_type(o) == "RedAire_Source":
                b = o.Placement.Base
                if math.dist((b.x, b.y, b.z), xyz) < 5.0:
                    return o
    return None


def _bb_box(sh):
    from ..core import plenum as pl
    b = sh.BoundBox
    return pl.Box([(b.XMin, b.YMin), (b.XMax, b.YMin), (b.XMax, b.YMax), (b.XMin, b.YMax)], b.ZMin, b.ZMax)


def plenum_inputs(doc, room):
    """Lo que la sala-plenum necesita para comprobarla y para su CFD, sacado de las redes calculadas:
    [(red, ventilador, [Entry], Mouth)] y los obstáculos [Box] (ventiladores, pilares y vigas de la sala)."""
    from ..core import plenum as pl
    from ..core.clash import point_in_poly
    poly = [(p.x, p.y) for p in room.Puntos]
    z0, h = float(room.Suelo), float(room.AlturaLibre)
    out, boxes = [], []
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        plen = getattr(net, "plenum", None) or {}
        if plen.get("room") != room.Name or getattr(net, "source", None) is None:
            continue
        src = net.source.node
        c = net.nodes[src].xyz
        first = next((s for s in res.segments.values() if s.n_from == src and s.section is not None), None)
        if first is None:
            continue
        far = net.nodes[first.n_to].xyz
        nrm = _unit(tuple(far[i] - c[i] for i in range(3)))
        d = _mouth_d(_src_obj(n, c)) or math.sqrt(4.0 * first.section.area_m2 / math.pi) * 1000.0
        mouth = pl.Mouth(n.Label, tuple(c), nrm, d)
        entries = []
        for f in res.fittings.values():
            if getattr(f, "subtype", "") != "descarga a sala-plenum":
                continue
            o = res.segments.get(f.seg_out)
            if o is None or o.section is None:
                continue
            wall, away = net.nodes[o.n_from].xyz, net.nodes[o.n_to].xyz
            entries.append(pl.Entry(f"{n.Label} {o.section.label()}", tuple(wall),
                                    _unit(tuple(wall[i] - away[i] for i in range(3))), o.section.area_m2, o.q,
                                    o.section.label()))
        out.append((n, _src_obj(n, c), entries, mouth))
    for o in doc.Objects:
        t = objects.proxy_type(o)
        sh = getattr(o, "Shape", None)
        if t not in ("RedAire_Source", "RedAire_Structure") or sh is None or sh.isNull() or _vol(sh) <= 0:
            continue
        b = sh.BoundBox
        if point_in_poly(((b.XMin + b.XMax) / 2, (b.YMin + b.YMax) / 2), poly) and b.ZMin < z0 + h and b.ZMax > z0:
            boxes.append(_bb_box(sh))
    return out, boxes


def _behind(b, mouth, gap: float = 300.0):
    """El cuerpo del ventilador que contiene su boca, recortado detrás de ella (la boca queda libre: en el CFD la
    rejilla de la boca no puede caer dentro de un sólido). Los demás obstáculos no cambian."""
    from ..core import plenum as pl
    xs, ys = [p[0] for p in b.poly], [p[1] for p in b.poly]
    lo, hi = [min(xs), min(ys), b.z0], [max(xs), max(ys), b.z1]
    c, n = mouth.center, mouth.normal
    if not all(lo[i] - 1 <= c[i] <= hi[i] + 1 for i in range(3)):
        return b
    k = max(range(3), key=lambda i: abs(n[i]))
    if n[k] > 0:
        hi[k] = min(hi[k], c[k] - gap)
    else:
        lo[k] = max(lo[k], c[k] + gap)
    if hi[k] - lo[k] < 1:
        return None
    return pl.Box([(lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])], lo[2], hi[2])


def _mouth_d(src):
    """Ø de la boca de aspiración del modelo de catálogo (core/fan_geom.py): circular = su Ø; rectangular = Ø de
    la misma área. None sin caja de catálogo (entonces vale el Ø equivalente del primer tramo)."""
    if src is None:
        return None
    try:
        from .commands import fan_frame
        fr_ = fan_frame(src)
    except Exception as e:
        App.Console.PrintLog(f"RedAire: boca del ventilador sin caja de catálogo ({e})\n")
        fr_ = None
    if not fr_:
        return None
    w, h = fr_[0].inlet[0], fr_[0].inlet[1]
    if w <= 0 or h <= 0:
        return None
    return w if abs(w - h) < 1 else math.sqrt(4.0 * w * h / math.pi)


def _unit(v):
    n = math.sqrt(sum(x * x for x in v))
    return tuple(x / n for x in v) if n > 1e-9 else (1.0, 0.0, 0.0)


def plenum_checks(doc, room):
    """[(título, PlenumCheck o None, avisos [texto])] de cada red que aspira de la sala-plenum."""
    from ..core import plenum as pl
    plenum_props(room)
    poly = [(p.x, p.y) for p in room.Puntos]
    z0, h = float(room.Suelo), float(room.AlturaLibre)
    nets, boxes = plenum_inputs(doc, room)
    out = []
    for n, src, entries, mouth in nets:
        extra = []
        ub = str(getattr(src, "Ubicacion", "") or "") if src is not None else ""
        if ub and not ub.startswith("inmerso"):
            extra.append(f"El ventilador {src.Label} aspira de la sala-plenum: está dentro de los humos. Pon "
                         f"«Ubicacion» = inmerso (F300 60, DB-SI SI 3-8)")
        if not entries:
            out.append((n.Label, None, extra + ["Ningún conducto descarga en la sala: ¿cruza el eje el muro?"]))
            continue
        mine = [x for x in (_behind(b, mouth) for b in boxes) if x is not None]
        for e in entries:
            c = pl.check(poly, z0, h, e, mouth, mine, float(getattr(room, "NEntrada", 1.5)), float(room.PctSala),
                         getattr(room, "Sector", ""), mouths=objects.parallel(src) if src is not None else 1)
            out.append((f"{n.Label}: {e.size} → boca Ø{mouth.d:.0f}", c, extra))
    return out


def plenum_cfd_dir(doc, room) -> str:
    import re
    base = os.path.dirname(getattr(doc, "FileName", "") or "") or os.path.join(os.path.expanduser("~"), "RedAire_CFD")
    return os.path.join(base, re.sub(r"[^A-Za-z0-9_-]", "_", f"{doc.Name}_CFD_{room.Label}"))


def plenum_cfd_write(doc, room):
    """Escribe el caso de OpenFOAM de la sala (core/plenum.cfd_input). Devuelve (carpeta, entradas, bocas) o None."""
    from ..core import cfd_case as cc
    from ..core import plenum as pl
    nets, boxes = plenum_inputs(doc, room)
    entries = [e for _n, _s, es, _m in nets for e in es]
    mouths = [m for _n, _s, es, m in nets if es]
    if not entries or not mouths:
        return None
    for m in mouths:
        boxes = [x for x in (_behind(b, m) for b in boxes) if x is not None]
    poly = [(p.x, p.y) for p in room.Puntos]
    case = plenum_cfd_dir(doc, room)
    inp = pl.cfd_input(poly, float(room.Suelo), float(room.AlturaLibre), entries, mouths, boxes, room.Label)
    cc.write_case(inp, case)
    return case, entries, mouths


def _sector_prop(obj) -> None:
    if not hasattr(obj, "Sector"):
        obj.addProperty("App::PropertyEnumeration", "Sector", "Sala de ventiladores",
                        "¿Los muros y el techo de la sala son sector de incendio? Con EI t, los pasos de conducto "
                        "piden conducto EI (redes de humos de garaje: EI 60 o más, sin compuerta, DB-SI SI 3-8 c) o, "
                        "en otras redes, compuerta cortafuegos EI t (i↔o) o conducto EI t (DB-SI SI 1, 3.2)")
        obj.Sector = list(fr.SECTOR_CHOICES)


def rooms(doc):
    return [o for o in doc.Objects if objects.proxy_type(o) == TYPE]


def make_room(points, floor=None, height: float = 0.0, doc=None, sector: str = ""):
    """Crea la sala con sus esquinas [(x, y)] en la planta ``floor`` y su altura libre (mm)."""
    doc = doc or App.ActiveDocument
    obj = doc.addObject("Part::FeaturePython", "SalaVentiladores")
    FanRoom(obj)
    z0 = float(floor.Cota) if floor is not None else 0.0
    obj.Puntos = [App.Vector(x, y, z0) for x, y in points]      # a la cota del suelo (como la zona de garaje)
    obj.Planta = floor.Label if floor is not None else ""
    obj.Suelo = z0
    obj.AlturaLibre = float(height)
    if sector in fr.SECTOR_CHOICES:
        obj.Sector = sector
    obj.Label = "Sala de ventiladores"
    if App.GuiUp:
        objects._view(obj, "RedAire_FanRoom.svg", (0.2, 0.4, 0.9))
        try:
            obj.ViewObject.LineColor = (0.2, 0.4, 0.9)
            obj.ViewObject.LineWidth = 2.0
            obj.ViewObject.DrawStyle = "Dashed"
        except Exception:
            pass
    try:
        obj.recompute()
    except AttributeError:                       # FreeCAD simulado de las pruebas
        pass
    return obj


def room_solid(room):
    pts = [App.Vector(p.x, p.y, float(room.Suelo)) for p in room.Puntos]
    face = Part.Face(Part.makePolygon(pts + [pts[0]]))
    return face.extrude(App.Vector(0, 0, max(float(room.AlturaLibre), 1.0)))


def _bb_hit(a, b, m: float = 1.0) -> bool:
    return not (a.XMax < b.XMin - m or a.XMin > b.XMax + m or a.YMax < b.YMin - m or a.YMin > b.YMax + m
                or a.ZMax < b.ZMin - m or a.ZMin > b.ZMax + m)


def _vol(sh) -> float:
    try:
        return abs(float(sh.Volume))
    except Exception:
        return 0.0


def _common(a, b) -> float:
    try:
        return _vol(a.common(b))
    except Exception:
        return 0.0


def _near_segment(p, net, res, tol: float = 400.0):
    """Nudos (n_from, n_to) del tramo de ``net`` más cercano a p (a menos de ``tol`` mm), o None."""
    import math
    best = None
    for s in res.segments.values():
        a, b = net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz
        ab = [b[i] - a[i] for i in range(3)]
        L2 = sum(c * c for c in ab) or 1.0
        t = max(0.0, min(1.0, sum((p[i] - a[i]) * ab[i] for i in range(3)) / L2))
        d = math.dist(p, [a[i] + t * ab[i] for i in range(3)])
        if d <= tol and (best is None or d < best[0]):
            best = (d, frozenset((s.n_from, s.n_to)))
    return best[1] if best else None


def collect(doc, room):
    """[(Piece, sólido)] de lo que hay en la sala: piezas de las redes calculadas, ventiladores con sus
    accesorios, silenciadores, recuperadores y, como obstáculos, pilares y vigas."""
    from ..core import load_config
    from ..core.geom3d import plan
    cfg = load_config(objects.CONFIG_PATH)
    box = room_solid(room)
    bb = box.BoundBox
    out = []
    nets = []
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        pl = plan(net, res, cfg)
        ps = fr.pieces(net, res, pl, n.Label)
        nets.append((n, net, res))
        for key, sh in objects.element_solids(net, res, cfg, pl):
            p = ps.get(key)
            if p is None or not _bb_hit(sh.BoundBox, bb):
                continue
            out.append((p, sh))
        order = fr.order_from(net, res, pl, ps)
        rank = {p.key: i for i, p in enumerate(order)}
        out.sort(key=lambda it: (it[0].net != n.Label, rank.get(it[0].key, 1e9)))
    for o in doc.Objects:
        t = objects.proxy_type(o)
        sh = getattr(o, "Shape", None)
        if not t or sh is None or sh.isNull() or not _bb_hit(sh.BoundBox, bb):
            continue
        if t == "RedAire_Source" and _vol(sh) > 0:
            b = o.Placement.Base
            tag, nodes = "", frozenset()
            for n, net, res in nets:
                src = getattr(net, "source", None)
                if src is not None and (App.Vector(*net.nodes[src.node].xyz) - b).Length < 5.0:
                    tag, nodes = n.Label, frozenset((src.node,))
            p = fr.Piece(("obj", o.Name), "ventilador", o.Label,
                         f"{o.Label} {getattr(o, 'ModeloElegido', '') or getattr(o, 'Modelo', '')}".strip()
                         + " con sus accesorios", nodes, tag, at=(b.x, b.y, b.z))
            out.insert(0, (p, sh))
        elif t == "RedAire_ExtraLoss" and getattr(o, "Silenciador", "") and _vol(sh) > 0:
            b = o.Placement.Base
            tag, nodes = "", frozenset()
            for n, net, res in nets:
                hit = _near_segment((b.x, b.y, b.z), net, res)
                if hit:
                    tag, nodes = n.Label, hit
                    break
            out.append((fr.Piece(("obj", o.Name), "silenciador", o.Label, f"{o.Label} {o.Silenciador}", nodes,
                                 tag), sh))
        elif t == "RedAire_Recovery" and _vol(sh) > 0:
            out.append((fr.Piece(("obj", o.Name), "equipo", o.Label, o.Label), sh))
        elif t == "RedAire_Structure" and _vol(sh) > 0:
            kind = "pilar" if getattr(o, "Tipo", "") == "pilar" else "viga"
            out.append((fr.Piece(("obj", o.Name), kind, o.Label, o.Label), sh))
    # solo lo que de verdad está dentro (al menos en parte)
    return [(p, sh) for p, sh in out if _common(sh, box) > fr.TOL_MM3 or p.kind in ("pilar", "viga") and
            _common(sh, box) > 0]


def analyze(doc, room):
    """Piezas de la sala con su estado (core.fan_room.judge). Los pilares y vigas solo cuentan como obstáculos."""
    box = room_solid(room)
    items = collect(doc, room)
    vols = {id(sh): _vol(sh) for _, sh in items}
    clashes = {p.key: [] for p, _ in items}
    for i, (a, sa) in enumerate(items):
        for b, sb in items[i + 1:]:
            if fr.adjacent(a, b) or (a.kind in ("pilar", "viga") and b.kind in ("pilar", "viga")):
                continue
            if a.kind == "silenciador" and b.kind == "tramo" and b.nodes <= a.nodes or \
                    b.kind == "silenciador" and a.kind == "tramo" and a.nodes <= b.nodes:
                continue                              # el silenciador va en su tramo
            if not _bb_hit(sa.BoundBox, sb.BoundBox, 0.0):
                continue
            c = _common(sa, sb)
            if fr.overlap_counts(c, vols[id(sa)], vols[id(sb)]):
                clashes[a.key].append(b.title)
                clashes[b.key].append(a.title)
    out = []
    for p, sh in items:
        if p.kind in ("pilar", "viga"):
            continue
        outside = 0.0
        if p.kind not in fr.CAN_LEAVE:
            try:
                outside = _vol(sh.cut(box))
            except Exception:
                outside = 0.0
        out.append((fr.judge(p, outside, clashes[p.key]), sh))
    return out


def room_passes(doc, room):
    """Pasos de los conductos por los muros, el techo y el suelo de la sala (core.fan_room.passes)."""
    _sector_prop(room)
    poly = [(p.x, p.y) for p in room.Puntos]
    ei = fr.ei_of(getattr(room, "Sector", ""))
    out = []
    for n in doc.Objects:
        if objects.proxy_type(n) == "RedAire_Network" and n.Name in objects.RESULTS:
            net, res = objects.RESULTS[n.Name]
            from .fire_duct_tool import is_smoke, protected
            prot = {s.id for n2, _p, _q, s, _pr in protected(doc) if n2 is n}
            out += fr.passes(poly, float(room.Suelo), float(room.AlturaLibre), net, res, n.Label, ei,
                             is_smoke(n), prot)
    return out


def _hole_dims(hole: str):
    import re
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", hole)]
    if hole.startswith("Ø"):
        return nums[0], nums[0]
    return (nums[0], nums[1]) if len(nums) >= 2 else (nums[0], nums[0])


def pass_solid(doc, wp):
    """Marca del hueco: caja del tamaño del hueco y 250 mm de fondo, en el paso."""
    import math
    w, h = _hole_dims(wp.hole)
    x, y, z = wp.point
    if wp.where == "muro":
        net = next((objects.RESULTS[n.Name][0] for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"
                    and n.Label == wp.net and n.Name in objects.RESULTS), None)
        ang = 0.0
        if net is not None and wp.seg in net.segments:
            sg = net.segments[wp.seg]
            a, b = net.nodes[sg.n1].xyz, net.nodes[sg.n2].xyz
            ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        box = Part.makeBox(250.0, w, h, App.Vector(-125.0, -w / 2, -h / 2))
        box.Placement = App.Placement(App.Vector(x, y, z), App.Rotation(App.Vector(0, 0, 1), ang))
        return box
    return Part.makeBox(w, h, 250.0, App.Vector(x - w / 2, y - h / 2, z - 125.0))


def clear_overlay(doc) -> None:
    for o in list(doc.Objects):
        if getattr(o, OVERLAY, False):
            try:
                doc.removeObject(o.Name)
            except Exception:
                pass


def draw_overlay(doc, results):
    """Sólidos rojos (no cabe) y ámbar (achicada), uno por pieza, para verlos y seleccionarlos desde la lista."""
    clear_overlay(doc)
    made = {}
    for p, sh in results:
        if p.status == "ok":
            continue
        o = doc.addObject("Part::Feature", "RevisionSala")
        o.addProperty("App::PropertyBool", OVERLAY, "RedAire", "Revisión de la sala (se borra al cerrar)")
        setattr(o, OVERLAY, True)
        o.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
        o.RedAirePlantilla = True
        o.Shape = sh.copy()
        o.Label = ("✗ " if p.status == "no cabe" else "⚠ ") + p.title[:60]
        vo = getattr(o, "ViewObject", None)
        if vo is not None:
            try:
                vo.ShapeColor = RED if p.status == "no cabe" else AMBER
                vo.LineColor = vo.ShapeColor
                vo.LineWidth = 3.0
                vo.Transparency = 20
            except Exception:
                pass
        made[p.key] = o
    return made


def draw_passes(doc, wps):
    """Huecos de paso en azul (rojo si el DB-SI pide compuerta y no la hay)."""
    made = []
    for wp in wps:
        try:
            sh = pass_solid(doc, wp)
        except Exception:
            continue
        o = doc.addObject("Part::Feature", "HuecoPaso")
        o.addProperty("App::PropertyBool", OVERLAY, "RedAire", "Revisión de la sala (se borra al cerrar)")
        setattr(o, OVERLAY, True)
        o.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
        o.RedAirePlantilla = True
        o.Shape = sh
        o.Label = f"Hueco {wp.hole} ({wp.where})"
        vo = getattr(o, "ViewObject", None)
        if vo is not None:
            try:
                vo.ShapeColor = RED if fr.needs_fire(wp.fire) else (0.2, 0.45, 0.95)
                vo.Transparency = 50
            except Exception:
                pass
        made.append(o)
    try:
        doc.recompute()
    except Exception:
        pass
    return made


# ---------------------------------------------------------------- detalle DXF
class _Cut:
    """Eje de corte provisional para ``gui/detail._section`` (sin objeto en el documento)."""

    def __init__(self, letter, a, b):
        self.Letra, self.InvertirVista = letter, False
        self.Shape = Part.LineSegment(App.Vector(*a), App.Vector(*b)).toShape()


def auto_cuts(room, results):
    """Corte A por el eje del ventilador (o por el centro) a lo largo de la sala y B en perpendicular; los dos de
    muro a muro, 300 mm más allá de la sala."""
    pts = [(p.x, p.y) for p in room.Puntos]
    xs, ys = [x for x, _ in pts], [y for _, y in pts]
    x0, x1, y0, y1 = min(xs) - 300.0, max(xs) + 300.0, min(ys) - 300.0, max(ys) + 300.0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    along_x = (x1 - x0) >= (y1 - y0)
    fan = next((sh for p, sh in results if p.kind == "ventilador"), None)
    if fan is not None:
        bb = fan.BoundBox
        cx, cy = bb.Center.x, bb.Center.y
        along_x = bb.XLength >= bb.YLength
    z = float(room.Suelo)
    if along_x:
        return [_Cut("A", (x0, cy, z), (x1, cy, z)), _Cut("B", (cx, y0, z), (cx, y1, z))]
    return [_Cut("A", (cx, y0, z), (cx, y1, z)), _Cut("B", (x1, cy, z), (x0, cy, z))]


def export_detail(doc, room, results=None, path=None, scale: float = 20.0):
    """DXF de detalle de la sala: planta (contorno real de lo que hay en la sala, sin aristas ocultas), contorno de
    la sala, cortes A-A y B-B automáticos (y los ejes de corte que haya dentro), marcas numeradas de cada pieza
    con su leyenda. Devuelve (ruta, detalle) o None."""
    from ..core import detail_dxf as dd
    from . import detail
    results = results if results is not None else analyze(doc, room)
    if not results:
        return None
    box = room_solid(room)
    bb = box.BoundBox
    big = room_solid(room)                         # la sala y 300 mm más allá de sus muros, techo y suelo
    big = big.makeOffsetShape(300.0, 0.01, join=2) if hasattr(big, "makeOffsetShape") else big
    elems = []
    for c, sh, d in detail._elements(doc):
        if not _bb_hit(sh.BoundBox, bb) or _common(sh, box) <= 0:
            continue
        try:
            cut_sh = sh.common(big)                     # lo de fuera (el conducto que sigue) no sale en el detalle
            elems.append((c, cut_sh if _vol(cut_sh) > 0 else sh, d))
        except Exception:
            elems.append((c, sh, d))
    polys = []
    for cat, sh, _ in elems:
        layer = detail.LAYER_OF.get(cat, "RA_DET_CONDUCTOS")
        for pts in detail._project(sh, App.Rotation()):
            polys.append((layer, pts))
    for p, sh in results:                          # silenciadores y equipos que el detalle general no lleva
        if p.kind in ("silenciador", "equipo"):
            for pts in detail._project(sh, App.Rotation()):
                polys.append(("RA_DET_EQUIPOS", pts))
        room_pts = [(p.x, p.y) for p in room.Puntos]
    polys.append(("RA_DET_SECCION", room_pts + [room_pts[0]]))
    zone = dd._bbox(room_pts)                      # la sala y un poco alrededor (muros y lo que sale por ellos)
    m = max(500.0, 0.08 * max(zone[2] - zone[0], zone[3] - zone[1]))
    zone = (zone[0] - m, zone[1] - m, zone[2] + m, zone[3] + m)
    marks = []
    for p, sh in results:
        if p.kind == "tramo" and p.status == "ok":
            continue
        c = sh.BoundBox.Center
        txt = p.title + (": " + "; ".join(p.why) if p.why else "")
        marks.append(dd.Mark(len(marks) + 1, (c.x, c.y), txt))
    for wp in room_passes(doc, room):
        marks.append(dd.Mark(len(marks) + 1, wp.point[:2], wp.text()))
    for m in marks:                                 # DXF R12 (ANSI 1252): sin flecha doble
        m.text = m.text.replace("↔", "<->")
    cuts = []
    for c in auto_cuts(room, results) + [c for c in detail.cuts(doc) if _bb_hit(c.Shape.BoundBox, bb)]:
        cu = detail._section(c, elems + [("sala", box, {})])     # la sala: suelo, techo y muros cortados
        h = float(room.AlturaLibre)
        z0 = float(room.Suelo)
        cu.notes = [f"Sala: suelo {z0:.0f}, techo {z0 + h:.0f} mm (altura libre {h:.0f} mm)"] + cu.notes
        cuts.append(cu)
    det = dd.Detail(f"{doc.Label}: {room.Label}", zone, polys, marks, cuts, scale,
                    [f"{room.Label}: {room.Area:.1f} m², altura libre {float(room.AlturaLibre):.0f} mm.",
                     fr.summary([p for p, _ in results]),
                     "Geometría del modelo RedAire (piezas a su medida); datos de la leyenda, del cálculo."])
    if path is None:
        folder = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else tempfile.gettempdir()
        path = os.path.join(folder, f"{doc.Label}_{room.Name}_detalle.dxf")
    dd.write(path, det)
    App.Console.PrintMessage(f"RedAire: detalle de la sala en {path} ({len(polys)} contornos, {len(marks)} marcas, "
                             f"{len(cuts)} cortes)\n")
    return path, det


# ---------------------------------------------------------------- panel de revisión
class ReviewPanel:
    """Lista de piezas en el orden del aire, con su estado, y botones para cambiar, repasar y sacar el DXF."""

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Close | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        from .whatsthis import show
        show(CMD)

    def __init__(self, doc, room):
        from .route_tool import show_step, step_label
        self.doc, self.room = doc, room
        self.results, self.made = [], {}
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · sala de ventiladores")
        lay = QtWidgets.QVBoxLayout(w)
        self.step = step_label()
        lay.addWidget(self.step)
        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        self.list = QtWidgets.QListWidget()
        self.list.setWordWrap(True)
        self.list.currentRowChanged.connect(self.show_row)
        lay.addWidget(self.list, 1)
        row = QtWidgets.QHBoxLayout()
        self.change = QtWidgets.QPushButton("⚙ Pieza especial aquí")
        self.change.setToolTip("Cambia la pieza seleccionada: codo de gajos, a inglete, de tacón, transición o K")
        self.change.clicked.connect(self.change_piece)
        row.addWidget(self.change)
        again = QtWidgets.QPushButton("↻ Repasar")
        again.setToolTip("Recalcula y vuelve a mirar la sala (tras cambiar piezas o el trazado)")
        again.clicked.connect(self.refresh)
        row.addWidget(again)
        dxf = QtWidgets.QPushButton("📐 Detalle DXF de la sala")
        dxf.setToolTip("Planta y cortes A-A y B-B de la sala con las marcas y su leyenda (GstarCAD/AutoCAD)")
        dxf.clicked.connect(self.export)
        row.addWidget(dxf)
        lay.addLayout(row)
        plenum_props(room)
        prow = QtWidgets.QHBoxLayout()
        self.plenum = QtWidgets.QCheckBox("Sala-plenum (el ventilador aspira de la sala)")
        self.plenum.setChecked(bool(room.Plenum))
        self.plenum.setToolTip("La aspiración del ventilador no va conectada: el conducto descarga en la sala y el "
                               "ventilador aspira de ella. El cálculo corta la red en el muro (ζ = 1) y RedAire "
                               "comprueba la sala (velocidades, 1 D libre delante de la boca, chorro enfrentado)")
        self.plenum.toggled.connect(self.toggle_plenum)
        prow.addWidget(self.plenum)
        self.cfd = QtWidgets.QPushButton("🌀 CFD de la sala")
        self.cfd.setToolTip("Calcula el aire dentro de la sala con OpenFOAM (el mismo del barrido del garaje) y "
                            "saca una imagen: plantas a la altura de la entrada y de la boca y corte por la boca")
        self.cfd.clicked.connect(self.run_cfd)
        prow.addWidget(self.cfd)
        lay.addLayout(prow)
        show_step(self.step, "5 · " + fr.STEPS_TEXT)
        self.refresh()

    def refresh(self):
        try:
            from .commands import auto_calculate
            auto_calculate(self.doc, show=False)
        except Exception:
            pass
        self.results = analyze(self.doc, self.room)
        self.made = draw_overlay(self.doc, self.results)
        self.passes = room_passes(self.doc, self.room)
        self.pass_objs = draw_passes(self.doc, self.passes)
        self.list.clear()
        for p, _ in self.results:
            it = QtWidgets.QListWidgetItem(fr.row_text(p))
            if p.status != "ok":
                try:
                    from .qt import QtGui
                    it.setForeground(QtGui.QColor(200, 0, 0) if p.status == "no cabe" else QtGui.QColor(190, 110, 0))
                except Exception:
                    pass
            self.list.addItem(it)
        for wp in self.passes:
            need = fr.needs_fire(wp.fire)
            it = QtWidgets.QListWidgetItem(("✗ " if need else "⬚ ") + wp.text())
            if need:
                try:
                    from .qt import QtGui
                    it.setForeground(QtGui.QColor(200, 0, 0))
                except Exception:
                    pass
            self.list.addItem(it)
        self.cfd.setVisible(bool(self.room.Plenum))
        if self.room.Plenum:
            for title, chk, extra in plenum_checks(self.doc, self.room):
                self._row("◆ Sala-plenum · " + title, "dato")
                for t in extra:
                    self._row("⚠ " + t, "aviso")
                for r in (chk.rows if chk is not None else []):
                    self._row({"ok": "✓ ", "aviso": "⚠ ", "dato": "· "}[r.status] + r.text, r.status)
        txt = fr.summary([p for p, _ in self.results])
        if self.passes:
            txt += (f" {len(self.passes)} paso(s) por muros o techo con su hueco (azul en la vista; holgura 50 mm "
                    "por lado, criterio RedAire). Sector de la sala: " + getattr(self.room, "Sector", "") + ".")
        self.info.setText(txt)
        App.Console.PrintMessage("RedAire: " + self.info.text() + "\n")

    def _row(self, text, status):
        """Fila de la sala-plenum: ámbar si es aviso (nunca rojo: son criterios RedAire o de fabricante)."""
        it = QtWidgets.QListWidgetItem(text)
        if status == "aviso":
            try:
                from .qt import QtGui
                it.setForeground(QtGui.QColor(190, 110, 0))
            except Exception:
                pass
        self.list.addItem(it)

    def toggle_plenum(self, on):
        objects.begin(self.doc, "Sala-plenum")
        self.room.Plenum = bool(on)
        objects.end(self.doc)
        self.refresh()

    def run_cfd(self):
        run_plenum_cfd(self.doc, self.room)

    def current(self):
        i = self.list.currentRow()
        return self.results[i][0] if 0 <= i < len(self.results) else None

    def show_row(self, i):
        p = self.current()
        k = i - len(self.results)
        if p is None and 0 <= k < len(getattr(self, "pass_objs", [])):
            self.change.setEnabled(False)
            try:
                Gui.Selection.clearSelection()
                Gui.Selection.addSelection(self.pass_objs[k])
                Gui.SendMsgToActiveView("ViewSelection")
            except Exception:
                pass
            return
        if p is None:
            return
        self.change.setEnabled(p.at is not None and p.kind not in ("tramo", "ventilador", "silenciador"))
        o = self.made.get(p.key)
        try:
            Gui.Selection.clearSelection()
            if o is not None:
                Gui.Selection.addSelection(o)
                Gui.SendMsgToActiveView("ViewSelection")
        except Exception:
            pass

    def change_piece(self):
        p = self.current()
        if p is None or p.at is None:
            return
        from .commands import CmdFittingChoice
        CmdFittingChoice().place(App.Vector(*p.at))
        self.refresh()

    def export(self):
        out = export_detail(self.doc, self.room, self.results)
        if out is None:
            from .whatsthis import message
            message(Gui.getMainWindow(), "RedAire", "No hay piezas en la sala.", "RedAire_FanRoom", warning=True)
            return
        path, det = out
        from .whatsthis import message
        message(Gui.getMainWindow(), "RedAire · detalle de la sala",
                f"Detalle exportado:\n{path}\n\n{len(det.marks)} marcas y {len(det.cuts)} cortes.", "RedAire_FanRoom")

    def reject(self):
        clear_overlay(self.doc)
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        return True

    def accept(self):
        return self.reject()


PLENUM_RUNS = {}        # nombre de la sala → (proceso, carpeta, entradas, bocas)
_TIMER = {"t": None}


def run_plenum_cfd(doc, room):
    """CFD de la sala-plenum: escribe el caso, lo lanza con OpenFOAM en segundo plano y, al terminar, saca la
    imagen y el resumen (core/plenum.cfd_summary y render_png)."""
    from . import foam
    mb = QtWidgets.QMessageBox
    out = plenum_cfd_write(doc, room)
    if out is None:
        mb.information(Gui.getMainWindow(), "RedAire · CFD de la sala",
                       "Falta el cálculo de la red con la sala-plenum: marca la casilla, pulsa «Repasar» y mira que "
                       "un conducto cruce el muro de la sala.")
        return None
    case, entries, mouths = out
    f = foam.find()
    if f is None:
        mb.information(Gui.getMainWindow(), "RedAire · CFD de la sala",
                       "No encuentro OpenFOAM. Instálalo desde «Barrido del aire (CFD)» (barra Garaje) y vuelve a "
                       f"pulsar «CFD de la sala». El caso ya está escrito en\n{case}")
        return case
    PLENUM_RUNS[room.Name] = (foam.start(f, case), case, entries, mouths, doc.Name)
    App.Console.PrintMessage(f"RedAire: CFD de la {room.Label.lower()} en marcha ({case})\n")
    mb.information(Gui.getMainWindow(), "RedAire · CFD de la sala",
                   f"Calculando la sala con {f.label} en segundo plano (unos minutos). Puedes seguir trabajando: "
                   "cuando termine, RedAire abre la imagen.")
    _plenum_timer()
    return case


def _plenum_timer():
    from .qt import QtCore
    t = _TIMER["t"]
    if t is None:
        t = QtCore.QTimer()
        t.timeout.connect(_plenum_tick)
        _TIMER["t"] = t
    if not t.isActive():
        t.start(3000)


def _plenum_tick():
    for name, (p, case, entries, mouths, dname) in list(PLENUM_RUNS.items()):
        if p.poll() is None:
            continue
        PLENUM_RUNS.pop(name, None)
        doc = App.getDocument(dname) if dname in App.listDocuments() else None
        room = doc.getObject(name) if doc is not None else None
        text = plenum_cfd_finish(room, case, entries, mouths, p.returncode)
        App.Console.PrintMessage("RedAire: " + text + "\n")
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAire · CFD de la sala", text)
    if not PLENUM_RUNS and _TIMER["t"] is not None:
        _TIMER["t"].stop()


def plenum_cfd_finish(room, case, entries, mouths, code: int = 0) -> str:
    """Resumen y PNG del CFD de la sala (y lo abre)."""
    from ..core import cfd_case as cc
    from ..core import plenum as pl
    if code != 0 or room is None:
        pr = cc.progress(case)
        return f"OpenFOAM se ha parado con error en «{pr.stage}». {pr.error}\n(registros log.* en {case})"
    sm = pl.cfd_summary(case, mouths)
    png = pl.render_png(case, os.path.join(case, "sala_plenum.png"), [(q.x, q.y) for q in room.Puntos],
                        float(room.Suelo), float(room.AlturaLibre), entries, mouths,
                        f"RedAire · CFD de la {room.Label.lower()} (OpenFOAM simpleFoam k-ε)")
    text = (sm.text if sm else "Sin resultado de velocidad.") + (f"\nImagen: {png}" if png else "")
    if png:
        try:
            from .qt import QtCore, QtGui
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(png))
        except Exception:
            pass
    return text


def review(doc, room):
    """Abre el panel de revisión de la sala."""
    panel = ReviewPanel(doc, room)
    try:
        Gui.Control.closeDialog()
    except Exception:
        pass
    try:
        Gui.Control.showDialog(panel)
    except Exception:
        pass
    return panel


def ask_height(floor, default: float = 0.0):
    """Altura libre de la sala (mm): propone la de la planta; el técnico la confirma o la cambia."""
    from .structure_tool import ceiling_of
    h = default or (ceiling_of(floor) - float(floor.Cota) if floor is not None else 3000.0)
    try:
        v, ok = QtWidgets.QInputDialog.getDouble(
            Gui.getMainWindow(), "RedAire · sala de ventiladores",
            "2 · Altura libre de la sala, del suelo al techo o al fondo de la viga más baja (mm).\n"
            "Propuesta: la de la planta.", h, 500.0, 20000.0, 0)
    except Exception:
        return h
    return v if ok else None


def ask_sector():
    """¿Es la sala sector de incendio? (sus pasos de conducto lo necesitan saber; no se supone)."""
    try:
        v, ok = QtWidgets.QInputDialog.getItem(
            Gui.getMainWindow(), "RedAire · sala de ventiladores",
            "3 · ¿Los muros y el techo de la sala son sector de incendio?\n"
            "Por el DB-SI, una sala de ventiladores de extracción NO es local de riesgo especial (no está en la tabla "
            "2.1 del SI 1)\ny suele quedar dentro del sector del aparcamiento: «No es sector», salvo que el proyecto "
            "la sectorice.\nCon EI t, cada paso de la red de humos pide conducto EI (foseado de placa rosa, EI 60 o "
            "más, sin compuerta: DB-SI SI 3-8 c).",
            list(fr.SECTOR_CHOICES), 0, False)
    except Exception:
        return fr.SECTOR_CHOICES[0]
    return v if ok else None


def ask_plenum(default_yes: bool = False):
    """¿Aspira el ventilador de la sala (sala-plenum)? Sí / No; Cancelar sale. ``default_yes``: el plano lo dice."""
    mb = QtWidgets.QMessageBox
    try:
        ans = mb.question(Gui.getMainWindow(), "RedAire · sala de ventiladores",
                          "4 · ¿El ventilador aspira de la sala (aspiración no conectada: el conducto descarga en la "
                          "sala)?\n\nSí: sala-plenum. El cálculo corta la red en el muro (descarga ζ = 1), el "
                          "ventilador va inmerso F300 60 y la sala hace de conducto de humos: E300 60, o EI 60 si es "
                          "sector (DB-SI SI 3-8). RedAire comprueba las velocidades y lo que queda libre delante de "
                          "la boca, y puede sacar el CFD de la sala.\nNo: la aspiración va conectada con conducto.",
                          mb.Yes | mb.No | mb.Cancel, mb.Yes if default_yes else mb.No)
    except Exception:
        return False
    if ans == mb.Cancel:
        return None
    return ans == mb.Yes


def sector_walls(doc):
    """Muros de las salas de ventiladores marcadas como sector (EI t) para «Compuertas cortafuegos»:
    [(capa, polilínea, z0, z1, resistencia)]. Su techo, si es sector, va como forjado (ForjadoSectoriza)."""
    out = []
    for r in rooms(doc):
        _sector_prop(r)
        ei = fr.ei_of(getattr(r, "Sector", ""))
        if ei and len(r.Puntos) >= 3:
            pl = [(p.x, p.y) for p in r.Puntos]
            z0 = float(r.Suelo)
            out.append((f"sala {r.Label}", pl + [pl[0]], z0 - 5.0, z0 + float(r.AlturaLibre), f"EI {ei}"))
    return out


def bc3_items(doc):
    """Partidas de los huecos de paso de cada sala (RA5, ud, sin precio): [(EquipItem, circuito)]."""
    from ..core.bc3 import EquipItem
    out = []
    for room in rooms(doc):
        for wp in room_passes(doc, room):
            where = {"muro": "muro", "techo": "forjado (techo)", "suelo": "forjado (suelo)"}[wp.where]
            text = (f"Formación de hueco de {wp.hole} mm en {where} de la {room.Label.lower()} para el paso de "
                    f"conducto {wp.duct}, incluso remate y sellado perimetral."
                    + (f" {wp.fire}" if wp.fire and ("compuerta" in wp.fire or "conducto EI" in wp.fire) else ""))
            out.append((EquipItem("paso", wp.hole, f"Hueco de paso {wp.hole} en {where}"[:60], text, 1.0),
                        f"{room.Label}: pasos"))
    return out


def _tool_class():
    from . import zone_tool

    class RoomContour(zone_tool.ZoneTool):
        """Contorno de la sala de ventiladores por clics, pinchando dentro o de una polilínea."""
        TITLE = "RedAire · sala de ventiladores"
        HELP = CMD
        FINISH = "✔ Cerrar la sala"

        def hint(self):
            from .route_tool import show_step
            area = gar.polygon_area(self.pts) / 1e6 if len(self.pts) >= 3 else 0.0
            show_step(self.panel.step, fr.room_hint(len(self.pts), area))

        def finish(self):
            from .route_tool import show_step
            if len(self.pts) < 3:
                show_step(self.panel.step, "Faltan esquinas: pincha al menos 3 (o Esc para salir).")
                return None
            self._stop()
            return created(self.doc, self.pts, self.floor)

        def ask_discount(self):
            return 0.0
    return RoomContour


def created(doc, pts, floor):
    """Tras el contorno: altura libre, la sala y su revisión."""
    h = ask_height(floor)
    if h is None:
        return None
    sector = ask_sector()
    if sector is None:
        return None
    plenum = ask_plenum()
    if plenum is None:
        return None
    objects.begin(doc, "Sala de ventiladores")
    room = make_room(pts, floor, h, doc, sector)
    room.Plenum = plenum
    objects.end(doc)
    try:
        doc.recompute()
    except Exception:
        pass
    review(doc, room)
    return room


def start(doc=None, view=None):
    """Sala de ventiladores: revisa la sala seleccionada (o la única de la planta) o dibuja una nueva."""
    from . import floors as fl
    from . import zone_tool
    doc = doc or App.ActiveDocument
    if not any(objects.proxy_type(n) == "RedAire_Network" for n in doc.Objects):
        from .whatsthis import message
        message(Gui.getMainWindow(), "RedAire · sala de ventiladores",
                "Primero coloca el ventilador y dibuja su red: luego reviso la sala.", "RedAire_FanRoom", warning=True)
        return None
    fls = fl.floors(doc)
    floor = fl.work_floor(doc, what="sala de ventiladores")   # con varias plantas y ninguna activa: pregunta
    if fls and floor is None:
        return None
    sel = [o for o in Gui.Selection.getSelection() if objects.proxy_type(o) == TYPE]
    mine = [r for r in rooms(doc) if floor is None or r.Planta == floor.Label]
    if sel or len(mine) == 1:
        room = sel[0] if sel else mine[0]
        mb = QtWidgets.QMessageBox
        ans = mb.question(Gui.getMainWindow(), "RedAire · sala de ventiladores",
                          f"¿Reviso «{room.Label}» ({room.Area:.1f} m², altura libre {room.AlturaLibre:.0f} mm)?\n\n"
                          "Sí: la reviso. No: dibujo otra sala.", mb.Yes | mb.No | mb.Cancel, mb.Yes)
        if ans == mb.Yes:
            return review(doc, room)
        if ans == mb.Cancel:
            return None
    pts = zone_tool.selected_closed_wire(zone_tool.MIN_ROOM_MM2)
    if pts:
        return created(doc, pts, floor)
    Gui.Selection.clearSelection()
    return _tool_class()(doc, floor, view)


# ------------------------------------------------------------------ reconocer el cuarto al colocar el extractor
def room_around(doc, x: float, y: float, z: float):
    """(Region, frase, rótulos [(texto, tipo)]) del cuarto cerrado del plano donde cae (x, y), o None: sin plano,
    fuera de un recinto cerrado, más grande que un cuarto de ventiladores o ya dentro de una sala marcada."""
    from . import arq_tool
    from . import floors as fl
    from ..core.clash import point_in_poly
    floor = fl.floor_for_z(doc, z)
    if floor is None or not getattr(floor, "ArchivoDXF", ""):
        return None
    for r in rooms(doc):
        if len(r.Puntos) >= 3 and point_in_poly((x, y), [(p.x, p.y) for p in r.Puntos]):
            return None
    try:
        reg, how = arq_tool.region_at(floor, x, y)
    except Exception as e:
        App.Console.PrintLog(f"RedAire: cuarto del extractor: {e}\n")
        return None
    if reg is None or reg.area_m2 > fr.ROOM_MAX_M2:
        return None
    try:
        d = arq_tool.drawing(floor)
        pos = arq_tool.to_model(floor, [t.pos for t in d.texts]) if d.texts else []
        hits = fr.room_texts([(t.text, p) for t, p in zip(d.texts, pos)], reg.outline)
    except Exception:
        hits = []
    return floor, reg, how, hits


def offer_from_fan(src, force: bool = False):
    """Al colocar un extractor o impulsor: si cae en un cuarto cerrado del plano, pregunta si es la sala de
    ventiladores (y si aspira de ella) y la marca con el contorno del plano. Nada en silencio («acompaña al
    técnico»). Devuelve la sala creada o None. ``force``: también sin interfaz (pruebas)."""
    if not (App.GuiUp or force):
        return None
    doc, b = src.Document, src.Placement.Base
    found = room_around(doc, b.x, b.y, b.z)
    if found is None:
        return None
    floor, reg, how, hits = found
    from . import arq_tool
    mb = QtWidgets.QMessageBox
    ans = mb.question(Gui.getMainWindow(), "RedAire · sala de ventiladores",
                      fr.offer_text(src.Label.lower(), reg.area_m2, how, hits) + "\n\n" + arq_tool.region_text(reg),
                      mb.Yes | mb.No, mb.Yes)
    if ans != mb.Yes:
        return None
    h = ask_height(floor)
    if h is None:
        return None
    sector = ask_sector()
    if sector is None:
        return None
    plenum = ask_plenum(default_yes=any(k == "plenum" for _, k in hits))
    if plenum is None:
        return None
    objects.begin(doc, "Sala de ventiladores")
    room = make_room([(p[0], p[1]) for p in reg.outline], floor, h, doc, sector)
    room.Plenum = plenum
    if plenum and hasattr(src, "Ubicacion"):
        inm = [u for u in (src.getEnumerationsOfProperty("Ubicacion") or []) if u.startswith("inmerso")]
        if inm:
            src.Ubicacion = inm[0]                       # aspira de la sala: dentro de los humos (F300 60)
    objects.end(doc)
    doc.recompute()
    txt = (f"{room.Label} marcada ({reg.area_m2:.1f} m²{', sala-plenum' if plenum else ''}). Cuando dibujes la red, "
           "«Sala de ventiladores» revisa las piezas" + (" y la sala-plenum." if plenum else "."))
    App.Console.PrintMessage("RedAire: " + txt + "\n")
    try:
        Gui.getMainWindow().statusBar().showMessage("RedAire: " + txt, 20000)
    except Exception:
        pass
    return room
