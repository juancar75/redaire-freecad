# SPDX-License-Identifier: GPL-3.0-or-later
"""Red de ejemplo (la misma que examples/oficina.json) construida en FreeCAD."""
import json
import os

import FreeCAD as App
import Part

from . import objects

EXAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                       "examples", "oficina.json")


def build_demo():
    """Crea el documento de ejemplo (ejes, UTA, 7 difusores y red) y lo calcula. Devuelve el documento."""
    with open(EXAMPLE, encoding="utf-8") as f:
        d = json.load(f)
    doc = App.newDocument("RedAire_ejemplo")
    lines = []
    for i, (a, b) in enumerate(d["lines"], 1):
        o = doc.addObject("Part::Feature", f"Eje{i:02d}")
        o.Shape = Part.LineSegment(App.Vector(*a), App.Vector(*b)).toShape()
        lines.append(o)
    s = d["source"]
    src = objects.make_source(App.Vector(*s["at"]), doc)
    src.Nombre = s["name"]
    src.PerdidasInternas = s.get("extra_dp", 0.0)
    src.CurvaCaudal = [float(p[0]) for p in s.get("fan_curve", [])]
    src.CurvaPresion = [float(p[1]) for p in s.get("fan_curve", [])]
    for t in d["terminals"]:
        o = objects.make_terminal(App.Vector(*t["at"]), t["flow"], doc)
        o.Label = t.get("name", o.Label)
        o.PerdidaPropia = t.get("dp", 20.0)
    net = objects.make_network(lines, doc)
    st = d.get("settings", {})
    for prop, key in (("Forma", "shape"), ("Metodo", "method"), ("FriccionObjetivo", "target_friction"),
                      ("VmaxTronco", "vmax_main"), ("VmaxRamal", "vmax_branch"), ("Material", "material")):
        if key in st:
            setattr(net, prop, st[key])
    doc.recompute()
    if App.GuiUp:
        import FreeCADGui as Gui
        Gui.SendMsgToActiveView("ViewFit")
        Gui.activeDocument().activeView().viewIsometric()
        from .panels import show_results
        show_results(net)
    return doc
