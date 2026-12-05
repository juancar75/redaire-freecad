# SPDX-License-Identifier: GPL-3.0-or-later
"""Barrido del aire de una planta de garaje con OpenFOAM (el que instala CfdOF): monta el caso con lo dibujado
(core/cfd_case.py), lo lanza en segundo plano y, al terminar, dibuja en la planta las zonas de aire quieto.

Cómo se lanza OpenFOAM, por orden:
  1. ``simpleFoam`` en el PATH (Linux con OpenFOAM cargado): ``sh Allrun`` en la carpeta del caso.
  2. CfdOF instalado (Gestor de complementos) con su OpenFOAM: el comando de CfdOF (``CfdTools.makeRunCommand``),
     que en Windows abre el entorno de OpenFOAM que CfdOF instaló.
  3. Nada de lo anterior: el caso queda escrito y RedAire dice cómo ejecutarlo (Allrun) y cómo verlo (ParaView).
"""
from __future__ import annotations

import math
import os
import shutil
import subprocess

import FreeCAD as App

from ..core import cfd_case as cc
from . import objects

RUNS = {}            # planta (Name) -> (Popen, carpeta del caso)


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
    """Comando para ejecutar el Allrun del caso, o None si no hay OpenFOAM a mano. Devuelve (cmd, env, origen)."""
    if shutil.which("simpleFoam") and shutil.which("snappyHexMesh"):
        return ["sh", "Allrun"], None, "OpenFOAM del sistema"
    for mod in ("CfdOF.CfdTools", "CfdTools"):
        try:
            tools = __import__(mod, fromlist=["makeRunCommand"])
        except Exception:
            continue
        try:
            cmd = tools.makeRunCommand("./Allrun", case, source_env=True)
            env = tools.getRunEnvironment() if hasattr(tools, "getRunEnvironment") else None
            if env is not None:
                env = dict(os.environ, **env)
            return cmd, env, "OpenFOAM de CfdOF"
        except Exception as e:  # CfdOF sin OpenFOAM configurado
            App.Console.PrintWarning(f"RedAire: CfdOF no da el comando de OpenFOAM ({e})\n")
    return None


def prepare(doc, floor):
    """Escribe el caso de la planta. Devuelve (carpeta, resumen del caso, comprobación del alcance)."""
    inp = build_input(doc, floor)
    case = case_dir(doc, floor)
    if os.path.isdir(case):
        shutil.rmtree(case, ignore_errors=True)
    info = cc.write_case(inp, case)
    throws = cc.throw_check(inp.grilles, inp.zones, inp.obstacles)
    return case, info, throws


def launch(doc, floor, case: str):
    """Lanza el cálculo en segundo plano. Devuelve el texto de lo que ha hecho."""
    run = runner(case)
    if run is None:
        return ("No encuentro OpenFOAM. Instala CfdOF desde Herramientas → Gestor de complementos y, en sus "
                "preferencias, deja que instale OpenFOAM; luego vuelve a pulsar el botón. El caso ya está escrito "
                f"en {case}: también puedes ejecutar su Allrun en una terminal de OpenFOAM.")
    cmd, env, src = run
    log = open(os.path.join(case, "log.Allrun"), "w")
    p = subprocess.Popen(cmd, cwd=case, env=env, stdout=log, stderr=subprocess.STDOUT)
    RUNS[floor.Name] = (p, case)
    return (f"Calculando con el {src} en segundo plano (malla y cálculo: de unos minutos a alguna hora en "
            f"garajes grandes). Cuando termine, RedAire dibuja el resultado en la planta. Caso: {case}")


def poll(doc, floor):
    """None si sigue calculando; si no, el texto del resultado (y lo dibuja)."""
    p, case = RUNS.get(floor.Name, (None, None))
    if p is None or p.poll() is None:
        return None
    RUNS.pop(floor.Name, None)
    if p.returncode != 0:
        return f"OpenFOAM se ha parado con error: mira los log.* de {case}"
    return finish(doc, floor, case)


def finish(doc, floor, case: str) -> str:
    """Lee el resultado del caso y lo dibuja en la planta. Devuelve el resumen."""
    res = cc.read_result(case)
    if res is None:
        return f"El caso de {floor.Label} aún no tiene resultado ({case})"
    draw(doc, floor, res)
    return summary(floor.Label, res)


CLASSES = (("CFD_quieto_", "aire casi quieto (< 0,10 m/s)", (0.85, 0.15, 0.1), 0.0, cc.SLOW_V),
           ("CFD_lento_", "barrido lento (0,10-0,25 m/s)", (0.95, 0.75, 0.2), cc.SLOW_V, 0.25),
           ("CFD_bien_", "barrido (> 0,25 m/s)", (0.15, 0.65, 0.3), 0.25, 1e9))


def draw(doc, floor, res: cc.Result) -> None:
    """Cuadros de 1 m a 1,7 m del suelo coloreados por velocidad (rojo quieto, ámbar lento, verde barrido)."""
    import Part
    step = cc.SAMPLE_STEP
    z = float(floor.Cota) + 30.0
    for pre, label, col, lo, hi in CLASSES:
        old = doc.getObject(pre + floor.Name)
        if old is not None:
            doc.removeObject(old.Name)
        faces = []
        for x, y, v in res.points:
            if lo <= v < hi:
                pts = [App.Vector(x - step / 2, y - step / 2, z), App.Vector(x + step / 2, y - step / 2, z),
                       App.Vector(x + step / 2, y + step / 2, z), App.Vector(x - step / 2, y + step / 2, z)]
                faces.append(Part.Face(Part.makePolygon(pts + [pts[0]])))
        if not faces:
            continue
        o = doc.addObject("Part::Feature", pre + floor.Name)
        o.Label = f"CFD {floor.Label}: {label}"
        o.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
        o.RedAirePlantilla = True
        o.Shape = Part.makeCompound(faces)
        try:
            o.ViewObject.ShapeColor = col
            o.ViewObject.LineColor = col
            o.ViewObject.Transparency = 55
        except Exception:
            pass
    doc.recompute()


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
