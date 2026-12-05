# SPDX-License-Identifier: GPL-3.0-or-later
"""Exportar la vista actual a DXF (planta, alzado o la vista que tengas) y ejes de corte.

* **Eje de corte** (``make_cut``): línea en planta que marca el usuario con dos clics, con su letra
  (A, B…) y el sentido de vista (a la izquierda de la línea, de su primer punto al segundo;
  *InvertirVista* lo da la vuelta).
* **Exportar vista** (``export_view``): proyecta los sólidos de las redes calculadas, los
  recuperadores y los terminales con la orientación de la cámara y sin aristas ocultas
  (TechDraw.projectEx), recorta al encuadre de la pantalla, numera los elementos (marcas y leyenda
  con los datos del cálculo) y, por cada eje de corte, corta los sólidos reales por su plano
  vertical y dibuja la sección con el aislamiento rayado (``core/detail_dxf.py``).
"""
from __future__ import annotations

import math
import os
import tempfile

import FreeCAD as App
import Part

from ..core import detail_dxf as dd
from . import objects

CUT_FLAG = "RedAireCorte"

#: categoría del elemento a capa del detalle
LAYER_OF = {"seg": "RA_DET_CONDUCTOS", "fit": "RA_DET_CONDUCTOS", "ins": "RA_DET_AISLAMIENTO",
            "term": "RA_DET_TERMINALES", "rec": "RA_DET_EQUIPOS", "fan": "RA_DET_EQUIPOS",
            "reg": "RA_DET_REGISTROS"}


# ---------------------------------------------------------------- ejes de corte
def cuts(doc):
    return [o for o in doc.Objects if getattr(o, CUT_FLAG, False)]


def next_letter(doc) -> str:
    used = {getattr(o, "Letra", "") for o in cuts(doc)}
    for k in range(26):
        c = chr(ord("A") + k)
        if c not in used:
            return c
    return f"C{len(used) + 1}"


@objects.undoable("Eje de corte")
def make_cut(p0, p1, doc=None, letter=None):
    """Eje de corte entre dos puntos (x, y) a la cota z de p0 (solo cuenta su planta)."""
    doc = doc or App.ActiveDocument
    z = p0[2] if len(p0) > 2 else 0.0
    a, b = App.Vector(p0[0], p0[1], z), App.Vector(p1[0], p1[1], z)
    o = doc.addObject("Part::Feature", "EjeCorte")
    o.Shape = Part.LineSegment(a, b).toShape()
    o.addProperty("App::PropertyBool", CUT_FLAG, "RedAire", "Eje de corte de RedAire").RedAireCorte = True
    o.addProperty("App::PropertyString", "Letra", "RedAire", "Letra del corte (A, B…)")
    o.addProperty("App::PropertyBool", "InvertirVista", "RedAire",
                  "Mirar hacia el otro lado (por defecto, a la izquierda del primer punto al segundo)")
    o.Letra = letter or next_letter(doc)
    o.Label = f"Corte {o.Letra}-{o.Letra}"
    vo = getattr(o, "ViewObject", None)
    if vo is not None:
        try:
            vo.LineColor = (0.85, 0.1, 0.1)
            vo.LineWidth = 3.0
            vo.DrawStyle = "Dashdot"
        except Exception:
            pass
    return o


def _cut_line(o):
    vs = o.Shape.Vertexes
    return (vs[0].Point.x, vs[0].Point.y), (vs[-1].Point.x, vs[-1].Point.y)


def _ins_text(st, e):
    """'aislamiento exterior 30 mm, manta de lana mineral con aluminio' (o pared doble, interior)."""
    from ..core.insulation import MATERIALS, POSITION
    mat = MATERIALS.get(st.insulation_material, {}).get("label", st.insulation_material)
    if st.duct_type == "doble_pared":
        return f"pared doble preaislado {e:g} mm ({mat})"
    if st.duct_type == "climaver":
        from ..core.climaver import product
        return f"panel {product(st.climaver)['label']} de {e:g} mm (medida interior)"
    return f"aislamiento {POSITION.get(st.duct_type, '')} {e:g} mm ({mat[:1].lower() + mat[1:]})".replace("  ", " ")


# ---------------------------------------------------------------- qué se exporta
def _elements(doc, hidden=()):
    """[(categoría, sólido, datos)] de lo visible: redes calculadas, recuperadores y su texto.
    ``hidden``: nombres de objetos que no salen (los ocultos de una escena)."""
    from ..core import load_config
    from ..core.geom3d import plan
    cfg = load_config(objects.CONFIG_PATH)
    out = []
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS or n.Name in hidden:
            continue
        vo = getattr(n, "ViewObject", None)
        if vo is not None and not vo.Visibility:
            continue
        net, res = objects.RESULTS[n.Name]
        pl = plan(net, res, cfg)
        for key, sh in objects.element_solids(net, res, cfg, pl):
            out.append((key[0], sh, {"net": n, "netc": net, "res": res, "plan": pl, "key": key}))
    for f in doc.Objects:                              # ventiladores de catálogo con su caja
        if f.Name in hidden:
            continue
        if objects.proxy_type(f) == "RedAire_Source" and getattr(f, "CajaCatalogo", "") and not f.Shape.isNull():
            vo = getattr(f, "ViewObject", None)
            if vo is None or vo.Visibility:
                out.append(("fan", f.Shape, {"src": f}))
    for r in doc.Objects:
        if objects.proxy_type(r) == "RedAire_Recovery" and not r.Shape.isNull() and r.Name not in hidden:
            vo = getattr(r, "ViewObject", None)
            if vo is None or vo.Visibility:
                out.append(("rec", r.Shape, {"rec": r}))
    return out


def _marks(elems):
    """Marcas numeradas con texto de leyenda: equipos, transformaciones, embocaduras, conducto
    aislado (una por red y medida) y terminales. Devuelve [(punto 3D, texto)]."""
    from ..core import equipment as eq
    out, seen = [], set()
    for cat, sh, d in elems:
        if cat == "rec":
            r = d["rec"]
            res = objects.EQUIP_RESULTS.get(r.Name)
            q = ""
            if res is not None:
                rows = dict((a, b) for a, b, *_ in eq.summary_rows(res))
                q = " · ".join(f"{k} {v}" for k, v in rows.items() if "caudal" in k.lower())[:90]
            out.append((sh.BoundBox.Center, f"{r.Label} recuperador {r.Familia} {getattr(r, 'ModeloElegido', '') or r.Modelo}"
                        + (f" · {q}" if q else "")))
    for cat, sh, d in elems:
        if cat == "reg":
            r = next((x for x in getattr(d["res"], "registros", []) if x.id == d["key"][1]), None)
            if r is not None:
                out.append((sh.BoundBox.Center, f"Registro de limpieza {r.size} mm UNE-EN 12097 ({r.seg})"))
            continue
        if cat not in ("seg", "fit", "term"):
            continue
        res, key, n = d["res"], d["key"], d["net"]
        if cat == "fit":
            g = d["plan"].fittings[key[1]]
            if g.kind == "reduccion" and g.section_in.shape != (g.section_out or g.section_in).shape:
                out.append((sh.BoundBox.Center, f"Transformación {g.section_in.label()} a {g.section_out.label()} ({n.Label})"))
            elif g.kind == "embocadura":
                tr = next((t for t in res.terminals.values() if t.node == g.node), None)
                txt = f"Embocadura {g.section_in.label()} a {g.section_out.label()}"
                if tr is not None:
                    txt += f", L {tr.emb_len:.0f} mm ({tr.name})"
                out.append((sh.BoundBox.Center, txt))
        elif cat == "seg":
            s = res.segments.get(key[1])
            if s is None or s.section is None:
                continue
            ins = ""
            st = getattr(res, "settings", None)
            if st is not None and s.insulation_mm and st.duct_type not in ("sin_aislar",):
                ins = ", " + _ins_text(st, s.insulation_mm)
            flex = s.material == "flexible"
            if flex:
                ins = " aislado" if ins else ""
            k = (n.Name, s.section.label(), ins, flex)
            if k in seen:
                continue
            seen.add(k)
            what = "conducto flexible" if flex else "conducto"
            out.append((sh.BoundBox.Center, f"{n.Label}: {what} {s.section.label()}{ins}"))
        elif cat == "term":
            t = res.terminals.get(key[1])
            if t is not None:
                out.append((sh.BoundBox.Center, f"{t.name} {t.model} {t.size} · {t.q:.0f} m³/h"))
    return out


# ---------------------------------------------------------------- proyección
def _view_rotation(view=None):
    """Rotación cámara a mundo (la cámara mira a -Z de su sistema); planta si no hay vista."""
    if view is not None:
        try:
            return view.getCameraOrientation()
        except Exception:
            pass
    return App.Rotation()


def _to_cam(rot_inv, p):
    v = rot_inv.multVec(App.Vector(*p) if not isinstance(p, App.Vector) else p)
    return (v.x, v.y)


def _project(shape, rot_inv):
    """Aristas vistas de ``shape`` mirando según la cámara: [(x, y), …] por arista, en el
    sistema de la cámara. TechDraw.projectEx (sin ocultas); si no está, todas las aristas."""
    s = shape.copy()
    s.transformShape(App.Placement(App.Vector(), rot_inv).toMatrix())
    edges = None
    try:
        import TechDraw
        res = TechDraw.projectEx(s, App.Vector(0, 0, 1))
        vis = [c for c in res[:5] if c is not None and not c.isNull()]
        edges = [e for c in vis for e in c.Edges]
        # projectEx da el plano de vista: comprobamos que casa con XY del sólido girado
        if edges:
            bb = Part.makeCompound(edges).BoundBox
            sb = s.BoundBox
            if abs(bb.XMin - sb.XMin) > 1.0 or abs(bb.YMin - sb.YMin) > 1.0:
                edges = None
    except Exception:
        edges = None
    if edges is None:
        edges = s.Edges
    out = []
    for e in edges:
        try:
            pts = e.discretize(Deflection=0.5) if e.Curve.TypeId != "Part::GeomLine" else \
                [e.Vertexes[0].Point, e.Vertexes[-1].Point]
        except Exception:
            continue
        out.append([(p.x, p.y) for p in pts])
    return out


# ---------------------------------------------------------------- cortes
def _section(c_obj, elems):
    """Sección de los sólidos por el plano vertical del eje de corte, en (u a lo largo, z)."""
    (x0, y0), (x1, y1) = _cut_line(c_obj)
    L = math.hypot(x1 - x0, y1 - y0) or 1.0
    u = App.Vector((x1 - x0) / L, (y1 - y0) / L, 0)
    nrm = App.Vector(-u.y, u.x, 0)
    d = nrm.dot(App.Vector(x0, y0, 0))
    side = -1 if getattr(c_obj, "InvertirVista", False) else 1
    cut = dd.Cut(c_obj.Letra, (x0, y0), (x1, y1), side)
    notes = []
    for cat, sh, dat in elems:
        bb = sh.BoundBox
        if bb.XMax < min(x0, x1) - 1 or bb.XMin > max(x0, x1) + 1 or bb.YMax < min(y0, y1) - 1 or bb.YMin > max(y0, y1) + 1:
            continue
        try:
            wires = sh.slice(nrm, d)
        except Exception:
            continue
        loops = []
        for w in wires:
            pts = w.discretize(Deflection=0.5)
            if len(pts) > 1 and (pts[0] - pts[-1]).Length < 1e-6:
                pts = pts[:-1]
            uv = [((p - App.Vector(x0, y0, 0)).dot(u) * side, p.z) for p in pts]
            if len(uv) >= 3 and any(0 <= q[0] * side <= L for q in uv):
                loops.append(uv)
        if not loops:
            continue
        layer = "RA_DET_SECCION" if cat in ("seg", "fit") else LAYER_OF.get(cat, "RA_DET_SECCION")
        cut.loops.setdefault(layer, []).extend(loops)
        if cat == "ins":
            cut.hatch.extend(loops)
        if cat == "rec":
            r = dat["rec"]
            bb = sh.BoundBox
            notes.append(f"{r.Label} {r.Familia} {getattr(r, 'ModeloElegido', '') or r.Modelo} "
                         f"(caja {bb.XLength:.0f}x{bb.YLength:.0f}x{bb.ZLength:.0f} con bocas)")
        if cat == "seg":
            s = dat["res"].segments.get(dat["key"][1])
            st = getattr(dat["res"], "settings", None)
            if s is not None and s.section is not None:
                v = f"{s.v:.1f}".replace(".", ",")
                txt = f"{dat['net'].Label} {s.id}: {s.section.label()} ({s.q:.0f} m³/h, {v} m/s)"
                if s.insulation_mm and st is not None and st.duct_type != "sin_aislar":
                    txt += "; " + _ins_text(st, s.insulation_mm)
                notes.append(txt)
    cut.notes = sorted(set(notes))
    return cut


# ---------------------------------------------------------------- exportar
def export_view(doc=None, view=None, path=None, scale: float = 20.0):
    """Exporta la vista (orientación y encuadre de la cámara) a DXF con marcas, leyenda y cortes."""
    doc = doc or App.ActiveDocument
    elems = _elements(doc)
    if not elems:
        return None
    rot = _view_rotation(view)
    inv = rot.inverted()
    polys = []
    allp = []
    for cat, sh, _ in elems:
        layer = LAYER_OF.get(cat, "RA_DET_CONDUCTOS")
        for pts in _project(sh, inv):
            polys.append((layer, pts))
            allp += pts
    if not allp:
        return None
    zone = dd._bbox(allp)
    if view is not None:                              # encuadre de la pantalla
        try:
            w, h = view.getSize()
            corners = [_to_cam(inv, view.getPoint(x, y)) for x, y in ((0, 0), (w, 0), (w, h), (0, h))]
            sx0, sy0, sx1, sy1 = dd._bbox(corners)
            zone = (max(zone[0], sx0), max(zone[1], sy0), min(zone[2], sx1), min(zone[3], sy1))
        except Exception:
            pass
    m = 0.03 * max(zone[2] - zone[0], zone[3] - zone[1])
    zone = (zone[0] - m, zone[1] - m, zone[2] + m, zone[3] + m)
    marks = []
    for k, (p, txt) in enumerate(_marks(elems), 1):
        q = _to_cam(inv, p)
        if zone[0] <= q[0] <= zone[2] and zone[1] <= q[1] <= zone[3]:
            marks.append(dd.Mark(len(marks) + 1, q, txt))
    top = abs(rot.multVec(App.Vector(0, 0, 1)).z) > 0.999      # vista en planta: se dibujan los ejes
    cut_list = []
    for c in cuts(doc):
        cu = _section(c, elems)
        if top:
            cu.p0, cu.p1 = _to_cam(inv, (*cu.p0, 0)), _to_cam(inv, (*cu.p1, 0))
        else:                                         # en alzados: la sección sí, el eje no se ve
            cu.p0 = cu.p1 = None
        cut_list.append(cu)
    det = dd.Detail(f"{doc.Label} — detalle", zone, polys, marks, cut_list, scale,
                    ["Geometría del modelo RedAire; datos de la leyenda, del cálculo."])
    if path is None:
        folder = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else tempfile.gettempdir()
        path = os.path.join(folder, f"{doc.Label}_vista.dxf")
    dd.write(path, det)
    App.Console.PrintMessage(f"RedAire: vista exportada a {path} ({len(polys)} contornos, {len(marks)} marcas, "
                             f"{len(cut_list)} cortes)\n")
    return path, det
