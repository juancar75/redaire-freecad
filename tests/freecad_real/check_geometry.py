# SPDX-License-Identifier: GPL-3.0-or-later
"""Prueba con FreeCAD REAL (OpenCascade): la CI la lanza con `freecadcmd` (ver .github/workflows/ci.yml).

Construye en 3D varias redes (circular, rectangular, oval, montante, derivación) y comprueba que
cada tramo y pieza es un sólido válido, con el volumen esperado y que codo y tramos casan.
Sale con código 1 si algo falla.
"""
import math
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

from redaire.core import Network, load_config, solve  # noqa: E402
from redaire.core.geom3d import plan  # noqa: E402
from redaire.core.model import Settings  # noqa: E402
from redaire.gui import objects  # noqa: E402

FAIL = []
cases = {}


def check(cond, msg):
    """Apunta un fallo sin parar."""
    if not cond:
        FAIL.append(msg)
        print("FALLO:", msg)


def build(lines, terms, **kw):
    """Red + cálculo + compuesto 3D real."""
    net = Network.from_lines(lines, Settings(**kw))
    net.set_source(lines[0][0])
    for p, q in terms:
        net.add_terminal(p, q, 20)
    res = solve(net)
    cfg = load_config()
    comp = objects.build_ducts(net, res, cfg)
    return net, res, comp, plan(net, res, cfg)


def run():
    """Casos de prueba."""
    global cases
    cases = {
        "circular codo 90": ([((0, 0, 0), (5000, 0, 0)), ((5000, 0, 0), (5000, 4000, 0))], [((5000, 4000, 0), 800)], {}),
        "rectangular codo 90": ([((0, 0, 0), (5000, 0, 0)), ((5000, 0, 0), (5000, 4000, 0))], [((5000, 4000, 0), 2500)],
                                {"shape": "rectangular", "fixed_height": 300}),
        "oval codo 45": ([((0, 0, 0), (5000, 0, 0)), ((5000, 0, 0), (8000, 3000, 0))], [((8000, 3000, 0), 2500)],
                         {"shape": "oval", "fixed_height": 250}),
        "montante rectangular": ([((0, 0, 0), (0, 0, 3000)), ((0, 0, 3000), (0, 5000, 3000))], [((0, 5000, 3000), 1500)],
                                 {"shape": "rectangular", "fixed_height": 250}),
        "derivación y reducción": ([((0, 0, 0), (6000, 0, 0)), ((6000, 0, 0), (12000, 0, 0)), ((6000, 0, 0), (6000, 3000, 0))],
                                   [((12000, 0, 0), 600), ((6000, 3000, 0), 600)], {}),
    }
    for name, (lines, terms, kw) in cases.items():
        net, res, comp, pl = build(lines, terms, **kw)
        solids = comp.Solids
        from redaire.core.termgeo import plan_terminals
        expected = len([s for s in pl.segments.values() if s.length >= 1.0]) + len(pl.fittings) + \
            sum(len(tg.prims) for tg in plan_terminals(net, res, pl)) + \
            len([r for r in res.registros if r.a])        # placas de registro UNE-EN 12097
        check(len(solids) == expected, f"{name}: {len(solids)} sólidos, esperados {expected}")
        LOG_REG = [f"{r.id}@{r.seg}:{r.pos_m} {r.size} {r.face} ({r.reason})" for r in res.registros]
        print(f"  {name} registros: {LOG_REG}")
        for i, s in enumerate(solids):
            check(s.isValid(), f"{name}: sólido {i} no válido")
            check(s.Volume > 0, f"{name}: sólido {i} sin volumen")
        for f in pl.fittings:
            if f.kind == "codo":
                area = f.section_in.area_m2 * 1e6
                vol = area * f.radius * math.radians(f.angle_deg)        # Pappus
                face = objects._placed(objects.section_face(f.section_in), f.start, f.frame_in)
                el = face.revolve(App.Vector(*f.center), App.Vector(*f.axis), f.angle_deg)
                check(abs(el.Volume - vol) / vol < 0.01, f"{name}: volumen del codo {el.Volume:.0f} ≠ {vol:.0f}")
                end_face = objects._placed(objects.section_face(f.section_in), f.start, f.frame_in)
                end_face.rotate(App.Vector(*f.center), App.Vector(*f.axis), f.angle_deg)
                starts = [sg.start for sg in pl.segments.values()] + \
                         [r.start for r in pl.fittings if r.kind == "reduccion"]
                ok = any(end_face.CenterOfMass.distanceToPoint(App.Vector(*p)) < 1.0 for p in starts)
                check(ok, f"{name}: la salida del codo no casa con el tramo siguiente")
            if f.kind == "reduccion":
                w0 = objects._placed(objects.section_face(f.section_in), f.start, f.frame_in).OuterWire
                w1 = objects._placed(objects.section_face(f.section_out), f.end, f.frame_out).OuterWire
                lo = Part.makeLoft([w0, w1], True)
                check(lo.isValid() and lo.Volume > 0, f"{name}: reducción no válida")
        print(f"OK {name}: {len(solids)} sólidos, volumen total {comp.Volume / 1e9:.3f} m³")
    # terminales de catálogo: rejilla de pared, rejilla de conducto circular y difusor
    for model, size, kind, shape in (("KOOLAIR 20-SH", "400x150", "rejilla", "rectangular"),
                                     ("KOOLAIR 21-SVC", "325x75", "rejilla", "circular"),
                                     ("KOOLAIR DF-RO", "12", "difusor", "circular")):
        net = Network.from_lines([((0, 0, 2700), (6000, 0, 2700))], Settings(shape=shape))
        net.set_source((0, 0, 2700))
        net.add_terminal((6000, 0, 2700), 300, 20, kind, "R", model, size)
        res = solve(net)
        sol = dict(objects.element_solids(net, res, load_config()))
        t = sol.get(("term", "R1"))
        check(t is not None and t.isValid() and t.Volume > 0, f"terminal {model}: sólido no válido")
        if t is not None:
            print(f"OK terminal {model} {size}: {len(t.Solids)} sólidos, caja {t.BoundBox}")
    # la red de ejemplo completa
    from redaire.core.io_json import load_network
    net = load_network(os.path.join(ROOT, "examples", "oficina.json"))
    res = solve(net)
    comp = objects.build_ducts(net, res, load_config())
    check(comp.isValid() and len(comp.Solids) > 11, "ejemplo oficina: compuesto 3D no válido")
    print(f"OK ejemplo oficina: {len(comp.Solids)} sólidos")
    out = os.path.join(ROOT, "artefactos")
    os.makedirs(out, exist_ok=True)
    comp.exportStep(os.path.join(out, "oficina.step"))
    shapes = {"Ejemplo oficina (circular)": comp}
    for name, (lines, terms, kw) in cases.items():
        shapes[name] = build(lines, terms, **kw)[2]
    render(shapes, os.path.join(out, "piezas_3d.png"))


def render(shapes, path):
    """Imagen de comprobación (matplotlib, sin pantalla) de los sólidos teselados."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    except ImportError:
        print("Sin matplotlib: no hay imagen")
        return
    fig = plt.figure(figsize=(15, 10))
    for i, (name, shp) in enumerate(shapes.items(), 1):
        ax = fig.add_subplot(2, 3, i, projection="3d")
        tris = []
        for sol in shp.Solids:
            pts, faces = sol.tessellate(20.0)
            tris += [[(pts[a].x, pts[a].y, pts[a].z) for a in f] for f in faces]
        ax.add_collection3d(Poly3DCollection(tris, facecolor="#9fb4c7", edgecolor="#5a6b7a", linewidth=0.05, alpha=0.9))
        bb = shp.BoundBox
        c = (bb.XMin + bb.XMax) / 2, (bb.YMin + bb.YMax) / 2, (bb.ZMin + bb.ZMax) / 2
        r = max(bb.XLength, bb.YLength, bb.ZLength) / 2
        ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
        ax.set_title(name, fontsize=10)
        ax.view_init(elev=35, azim=-60)
        ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    print("Imagen:", path)


try:
    run()
except Exception:
    traceback.print_exc()
    FAIL.append("excepción")
print("RESULTADO:", "FALLOS " + str(len(FAIL)) if FAIL else "TODO OK")
with open(os.path.join(ROOT, "freecad_real_result.txt"), "w", encoding="utf-8") as f:
    f.write("FALLOS\n" + "\n".join(FAIL) if FAIL else "TODO OK\n")
sys.stdout.flush()
sys.stderr.flush()
os._exit(1 if FAIL else 0)
