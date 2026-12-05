# SPDX-License-Identifier: GPL-3.0-or-later
"""Barrido del aire de una planta de garaje con OpenFOAM, sin salir de RedAire: monta el caso con lo dibujado
(core/cfd_case.py), busca o instala OpenFOAM (gui/foam.py), lo lanza en segundo plano con su avance y, al
terminar, dibuja en la vista de FreeCAD la velocidad a 1,7 m, flechas, dos cortes verticales y líneas de
corriente (grupo «CFD <planta>»). No hace falta ParaView ni la interfaz de CfdOF.
"""
from __future__ import annotations

import math
import os
import shutil

import FreeCAD as App

from ..core import cfd_case as cc
from . import objects

RUNS = {}            # planta (Name) -> (Popen, carpeta del caso)
LAST = {}            # planta (Name) -> (carpeta, resumen del caso, alcance) del último caso escrito


def case_dir(doc, floor) -> str:
    """Carpeta del caso: junto al .FCStd («<documento>_CFD_<planta>»), o en la carpeta temporal si no está guardado."""
    import re
    base = os.path.dirname(getattr(doc, "FileName", "") or "") or os.path.join(
        os.path.expanduser("~"), "RedAire_CFD")
    name = re.sub(r"[^A-Za-z0-9_-]", "_", f"{doc.Name}_CFD_{floor.Label}")
    return os.path.join(base, name)


def _effective_face(model, size, L, H):
    """Lados (mm) de la cara con el área efectiva Ak de la ficha y la misma proporción que la rejilla."""
    from ..core import terminals as tcat
    ak = tcat.effective_area_cm2(model, size) if model and size else None
    if not ak or not L or not H:
        return L, H
    k = math.sqrt(ak * 100.0 / (L * H))          # cm² → mm²
    return L * min(k, 1.0), H * min(k, 1.0)


def build_input(doc, floor) -> cc.CfdInput:
    """Datos del caso de la planta: zona, altura, vigas y pilares, rejillas de las redes calculadas y admisión natural."""
    from . import floors as fl
    from . import zone_tool
    from .structure_tool import elements
    from ..core.geom3d import plan
    from ..core.termgeo import plan_terminals, _dims
    from ..core.data import load_config
    zones = [[(p.x, p.y) for p in z.Puntos] for z in zone_tool.zones_of(doc, floor) if len(z.Puntos) >= 3]
    hv = getattr(floor, "AlturaLibre", 0)
    height = float(getattr(hv, "Value", hv) or 0) or 3000.0
    zf = float(floor.Cota)
    inp = cc.CfdInput(floor.Label, zones, zf, height)
    for e in elements(doc):
        if e.z1 > zf and e.z0 < zf + height:
            inp.obstacles.append(cc.Prism(e.name, list(e.poly), e.z0, e.z1))
    cfg = load_config(objects.CONFIG_PATH)
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        sysk = getattr(n, "TipoRed", "") or net.settings.system
        kind = "extraccion" if sysk in ("extraccion", "retorno") else "impulsion"
        try:
            geos = {g.tid: g for g in plan_terminals(net, res, plan(net, res, cfg))}
        except Exception:
            geos = {}
        for tid, t in net.terminals.items():
            P = net.nodes[t.node].xyz
            ff = fl.floor_for_z(doc, P[2])
            if ff is None or ff.Label != floor.Label:
                continue
            tr = res.terminals.get(tid)
            g = geos.get(tid)
            normal, center = (0.0, 0.0, -1.0), P
            if g is not None and g.prims:
                pr = g.prims[0]
                normal, center = pr.frame[2], pr.origin
            model = (tr.model if tr else "") or t.model
            size = (tr.size if tr else "") or (t.size or "")
            d = _dims(size) if size else None
            L, H = d if d else (300.0, 150.0)
            w, h = _effective_face(model, size, L, H)
            inp.grilles.append(cc.Grille(f"{n.Label}_{t.name or tid}", kind, tuple(center), tuple(normal), w, h,
                                         tr.q if tr else t.flow, getattr(tr, "vk", None),
                                         getattr(tr, "throw", None)))
    for o in doc.Objects:
        if objects.proxy_type(o) == "RedAire_NaturalOpening":
            b = o.Placement.Base
            ff = fl.floor_for_z(doc, b.z)
            if ff is None or ff.Label != floor.Label:
                continue
            v = lambda p: float(getattr(getattr(o, p), "Value", getattr(o, p)) or 0)  # noqa: E731
            inp.openings.append(cc.Opening(o.Label, (b.x, b.y, b.z), v("Ancho") or 1000.0, v("Alto") or 500.0))
    return inp


def runner(case: str):
    """(cmd, env, origen) para ejecutar el Allrun del caso, o None si no hay OpenFOAM."""
    from . import foam
    f = foam.find()
    if f is None:
        return None
    cmd, env = foam.command(f, case)
    return cmd, env, f.label


def prepare(doc, floor):
    """Escribe el caso de la planta. Devuelve (carpeta, resumen del caso, comprobación del alcance)."""
    inp = build_input(doc, floor)
    case = case_dir(doc, floor)
    if os.path.isdir(case):
        shutil.rmtree(case, ignore_errors=True)
    info = cc.write_case(inp, case)
    throws = cc.throw_check(inp.grilles, inp.zones, inp.obstacles)
    LAST[floor.Name] = (case, info, throws)
    return case, info, throws


def launch(doc, floor, case: str):
    """Lanza el cálculo en segundo plano. Devuelve el texto de lo que ha hecho."""
    from . import foam
    f = foam.find()
    if f is None:
        return ("No encuentro OpenFOAM: pulsa «Instalar OpenFOAM» en este mismo cuadro. El caso ya está escrito "
                f"en {case}.")
    RUNS[floor.Name] = (foam.start(f, case), case)
    return (f"Calculando con {f.label} en segundo plano (malla y cálculo: de unos minutos a alguna hora en "
            f"garajes grandes). Puedes seguir trabajando; cuando termine, RedAire dibuja el resultado.")


def cancel(floor) -> None:
    from . import foam
    p, _case = RUNS.pop(floor.Name, (None, None))
    foam.stop(p)


def poll(doc, floor):
    """None si sigue calculando; si no, el texto del resultado (y lo dibuja)."""
    p, case = RUNS.get(floor.Name, (None, None))
    if p is None or p.poll() is None:
        return None
    RUNS.pop(floor.Name, None)
    if p.returncode != 0:
        pr = cc.progress(case)
        why = f"\n{pr.error}" if pr.error else ""
        return f"OpenFOAM se ha parado con error en «{pr.stage}».{why}\n(registros log.* en {case})"
    return finish(doc, floor, case)


def finish(doc, floor, case: str) -> str:
    """Lee el resultado del caso y lo dibuja en la planta. Devuelve el resumen."""
    res = cc.read_result(case)
    if res is None:
        return f"El caso de {floor.Label} aún no tiene resultado ({case})"
    draw(doc, floor, res)
    try:
        draw_extras(doc, floor, case)
    except Exception as e:  # el resumen vale aunque falle algún dibujo
        App.Console.PrintWarning(f"RedAire CFD: no se pudieron dibujar flechas/cortes/líneas ({e})\n")
    return summary(floor.Label, res)


CLASSES = (("CFD_quieto_", "aire casi quieto (< 0,10 m/s)", (0.85, 0.15, 0.1), 0.0, cc.SLOW_V),
           ("CFD_lento_", "barrido lento (0,10-0,25 m/s)", (0.95, 0.75, 0.2), cc.SLOW_V, 0.25),
           ("CFD_bien_", "barrido (> 0,25 m/s)", (0.15, 0.65, 0.3), 0.25, 1e9))


def group(doc, floor):
    """Grupo «CFD <planta>» donde van todas las capas del resultado (se encienden y apagan en el árbol)."""
    name = "CFD_" + floor.Name
    g = doc.getObject(name)
    if g is None:
        g = doc.addObject("App::DocumentObjectGroup", name)
        g.Label = f"CFD {floor.Label}"
    return g


def _layer(doc, floor, pre, label, shape, col, transparency=0, width=None):
    """Crea (o sustituye) una capa del resultado dentro del grupo de la planta."""
    old = doc.getObject(pre + floor.Name)
    if old is not None:
        doc.removeObject(old.Name)
    if shape is None:
        return None
    o = doc.addObject("Part::Feature", pre + floor.Name)
    o.Label = f"CFD {floor.Label}: {label}"
    o.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
    o.RedAirePlantilla = True
    o.Shape = shape
    try:
        group(doc, floor).addObject(o)
    except Exception:
        pass
    try:
        o.ViewObject.ShapeColor = col
        o.ViewObject.LineColor = col
        o.ViewObject.Transparency = transparency
        if width:
            o.ViewObject.LineWidth = width
    except Exception:
        pass
    return o


def _cls(v):
    for i, (_pre, _label, _col, lo, hi) in enumerate(CLASSES):
        if lo <= v < hi:
            return i
    return len(CLASSES) - 1


@objects.undoable("Resultado CFD")
def draw(doc, floor, res: cc.Result) -> None:
    """Cuadros de 1 m a 1,7 m del suelo coloreados por velocidad (rojo quieto, ámbar lento, verde barrido)."""
    import Part
    step = cc.SAMPLE_STEP
    z = float(floor.Cota) + 30.0
    for pre, label, col, lo, hi in CLASSES:
        faces = []
        for x, y, v in res.points:
            if lo <= v < hi:
                pts = [App.Vector(x - step / 2, y - step / 2, z), App.Vector(x + step / 2, y - step / 2, z),
                       App.Vector(x + step / 2, y + step / 2, z), App.Vector(x - step / 2, y + step / 2, z)]
                faces.append(Part.Face(Part.makePolygon(pts + [pts[0]])))
        _layer(doc, floor, pre, label, Part.makeCompound(faces) if faces else None, col, 55)
    doc.recompute()


EXTRA = (("CFD_flechas_", "flechas a 1,7 m"), ("CFD_corteX_", "corte longitudinal"),
         ("CFD_corteY_", "corte transversal"), ("CFD_lineas_", "líneas de corriente"))


def _arrow_edges(x, y, z, ux, uy, sp):
    """Flecha en planta (mm): largo 0,4-1,8 m según la velocidad (1 m/s o más: el máximo)."""
    import Part
    h = math.hypot(ux, uy)
    if h < 1e-6:
        return []
    L = 400.0 + 1400.0 * min(sp, 1.0)
    dx, dy = ux / h, uy / h
    a = App.Vector(x - dx * L / 2, y - dy * L / 2, z)
    b = App.Vector(x + dx * L / 2, y + dy * L / 2, z)
    k = min(250.0, L * 0.35)
    l1 = App.Vector(b.x - k * (dx * 0.87 - dy * 0.5), b.y - k * (dy * 0.87 + dx * 0.5), z)
    l2 = App.Vector(b.x - k * (dx * 0.87 + dy * 0.5), b.y - k * (dy * 0.87 - dx * 0.5), z)
    return [Part.makeLine(a, b), Part.makeLine(b, l1), Part.makeLine(b, l2)]


@objects.undoable("Resultado CFD")
def draw_extras(doc, floor, case: str, grid=None) -> dict:
    """Flechas a 1,7 m, cortes verticales por el centro de la zona (en los dos sentidos) y líneas de corriente,
    con los colores de la planta. Devuelve cuántos elementos ha dibujado de cada capa."""
    import Part
    if grid is None:
        f = cc.read_field(case)
        if f is None:
            return {}
        grid = cc.Grid(*f)
    zs = (float(floor.Cota) + cc.SAMPLE_H) / 1000.0
    n = {}
    # flechas
    by = [[] for _ in CLASSES]
    arr = cc.arrows(grid, zs)
    for x, y, ux, uy, sp in arr:
        by[_cls(sp)] += _arrow_edges(x * 1000, y * 1000, zs * 1000 + 40, ux, uy, sp)
    edges = [e for b in by for e in b]
    _layer(doc, floor, "CFD_flechas_", "flechas a 1,7 m", Part.makeCompound(edges) if edges else None,
               (0.1, 0.1, 0.5), 0, 2)
    n["flechas"] = len(arr)
    # cortes por el centro de la zona: cuadros de la celda de fondo coloreados por velocidad
    s = grid.step
    cx = (grid.lo[0] + grid.hi[0] + 1) * s / 2
    cy = (grid.lo[1] + grid.hi[1] + 1) * s / 2
    for pre, label, axis, val in (("CFD_corteX_", "corte longitudinal", 1, cy),
                                  ("CFD_corteY_", "corte transversal", 0, cx)):
        faces = [[] for _ in CLASSES]
        for c, sp in grid.plane(axis, val):
            h = s * 500.0
            X, Y, Z = c[0] * 1000, c[1] * 1000, c[2] * 1000
            if axis == 1:
                pts = [App.Vector(X - h, Y, Z - h), App.Vector(X + h, Y, Z - h), App.Vector(X + h, Y, Z + h),
                       App.Vector(X - h, Y, Z + h)]
            else:
                pts = [App.Vector(X, Y - h, Z - h), App.Vector(X, Y + h, Z - h), App.Vector(X, Y + h, Z + h),
                       App.Vector(X, Y - h, Z + h)]
            faces[_cls(sp)].append(Part.Face(Part.makePolygon(pts + [pts[0]])))
        n[label] = sum(len(f) for f in faces)
        for i, (_p, lab, col, _lo, _hi) in enumerate(CLASSES):
            _layer(doc, floor, f"{pre}{i}_", f"{label}, {lab}",
                   Part.makeCompound(faces[i]) if faces[i] else None, col, 30)
    # líneas de corriente, coloreadas por tramos según la velocidad
    lines = cc.streamlines(grid, cc.seeds(case, grid, zs))
    segs = [[] for _ in CLASSES]
    for line in lines:
        run, cls = [], None
        for p, sp in line:
            k = _cls(sp)
            v = App.Vector(p[0] * 1000, p[1] * 1000, p[2] * 1000)
            if cls is None:
                run = [v]
            elif k != cls:
                run.append(v)
                segs[cls].append(Part.makePolygon(run))
                run = [v]
            else:
                run.append(v)
            cls = k
        if cls is not None and len(run) >= 2:
            segs[cls].append(Part.makePolygon(run))
    n["líneas"] = len(lines)
    for i, (_p, lab, col, _lo, _hi) in enumerate(CLASSES):
        _layer(doc, floor, f"CFD_lineas_{i}_", f"líneas de corriente, {lab}",
               Part.makeCompound(segs[i]) if segs[i] else None, col, 0, 2)
    doc.recompute()
    return n


def summary(floor_label: str, res: cc.Result) -> str:
    """Resumen para el técnico."""
    pct = 100.0 * res.slow_m2 / res.total_m2 if res.total_m2 else 0.0
    conv = "" if res.converged is None else (" (convergido)" if res.converged else
                                               " (sin converger del todo: tómalo como orientativo)")
    return (f"{floor_label}: velocidad media a 1,7 m {res.v_mean:.2f} m/s; aire casi quieto (< {cc.SLOW_V:.2f} m/s) "
            f"en {res.slow_m2:.0f} m² de {res.total_m2:.0f} m² ({pct:.0f} %). {res.iterations or '?'} iteraciones"
            f"{conv}. En rojo las zonas quietas: acerca o añade rejillas, o una de impulsión que las barra. "
            + (f"Velocidad máxima {res.v_max:.1f} m/s: más de {cc.FAST_V:.0f} m/s en {res.fast_m2:.0f} m² "
               f"(estorba la evacuación si es un vial con plazas). " if res.fast_m2 else
               f"Velocidad máxima {res.v_max:.1f} m/s (≤ {cc.FAST_V:.0f} m/s). ")
            + f"Ábrelo en ParaView (redaire.foam) para ver líneas de corriente. Criterios de aceptación del "
            f"{cc.SRC_LB} (> 0,10 m/s a la altura de respiración; < 3 m/s en viales, < 5 m/s en rampas y rutas "
            f"de escape); el CTE pide evitar estancamientos (HS 3, 3.1.4.2-3). {cc.SRC}.")


def throws_text(throws) -> str:
    """Alcance de la ficha frente al recorrido libre delante de cada rejilla de impulsión."""
    if not throws:
        return ""
    lines = ["Alcance de las rejillas de impulsión (ficha) frente al recorrido libre delante:"]
    for name, x, free, msg in throws:
        lines.append(f"   {name}: alcance {x:.1f} m, recorrido libre {free:.1f} m: {msg}")
    return "\n".join(lines)
