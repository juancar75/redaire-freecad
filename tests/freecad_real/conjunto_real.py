# SPDX-License-Identifier: GPL-3.0-or-later
"""Plano conjunto con la interfaz REAL de FreeCAD: el botón, el cuadro y los archivos, con la arquitectura en DXF, PDF e IFC.

    xvfb-run -a freecad tests/freecad_real/conjunto_real.py        → conjunto_real_result.txt (planos en artefactos/conjunto/)
"""
import os
import sys
import tempfile
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "freecad_real")]
OUT = os.path.join(ROOT, "artefactos", "conjunto")
LOG, FAIL = [], []


def check(ok, msg):
    (LOG if ok else FAIL).append(("OK " if ok else "") + msg)


def planos(tmp):
    """Los de ``plantillas_real.py`` (DXF, PDF e IFC), sin arrancar su recorrido."""
    import ast
    ruta = os.path.join(ROOT, "tests", "freecad_real", "plantillas_real.py")
    arbol = ast.parse(open(ruta, encoding="utf-8").read())
    arbol.body = [n for n in arbol.body if isinstance(n, (ast.Import, ast.ImportFrom)) or isinstance(n, ast.FunctionDef) and n.name in ("_fake_pytest", "make_inputs")]
    g = {"FAIL": FAIL}
    exec(compile(arbol, ruta, "exec"), g)
    dxf, _, pdf, ifc = g["make_inputs"](tmp)
    import ifc_sinteticos
    real = ifc_sinteticos.variante(os.path.join(tmp, "real.ifc"), (26, *ifc_sinteticos.UTM), None, (0.6, 0.8))
    return {"DXF": dxf, "PDF": pdf, "IFC": ifc, "IFC_girado": real}


def run():
    import FreeCAD as App
    import FreeCADGui as Gui
    import Part
    from PySide import QtWidgets
    dichos = []

    def ex(self, *a):
        self.show()
        for _ in range(10):
            QtWidgets.QApplication.processEvents()
            time.sleep(0.02)
        if self.windowTitle() == "RedIFC · Plano conjunto" and hasattr(self, "sistemas"):
            self.carpeta.setText(OUT)
            self.grab().save(os.path.join(OUT, "cuadro.png"))
        else:
            dichos.append(" ".join(x.text() for x in self.findChildren(QtWidgets.QLabel)))
        self.hide()
        return 1
    QtWidgets.QDialog.exec = QtWidgets.QDialog.exec_ = ex
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    Gui.activateWorkbench("RedAireWorkbench")
    from redaire.core import dxf as lector
    from redagua.gui.conjunto import SISTEMAS
    from redaire.gui import bancos, conjunto, floors, objects
    from redaire.gui.demo import build_demo
    doc = build_demo()
    f = floors.make_floor(doc, "Planta baja")
    tubo = doc.addObject("Part::Feature", "Tubo")                # agua sin módulo propio: sale entera en un color
    tubo.Shape = Part.makeCylinder(25, 6000, App.Vector(0, 1500, 300), App.Vector(1, 0, 0))
    bancos.marcar(tubo, "RedAgua")
    check("RedAire_Joint" in Gui.listCommands(), "botón «Plano conjunto»")
    for kind, ruta in planos(tempfile.mkdtemp()).items():
        if kind == "IFC_girado":                                # coordenadas reales y norte girado: la planta ya no va en la identidad
            f = floors.make_floor(doc, "Planta 1", 3000.0)
            floors.load_plan(f, ruta, opts={"planta": "Planta baja", "vigas": False})
            a = floors.placement_args(f)
            check(abs(a["angle_deg"]) > 1 or max(map(abs, a["offset"] + a["origin"])) > 1e6, f"{kind}: planta girada o desplazada {a}")
            tubo2 = doc.addObject("Part::Feature", "Tubo")
            tubo2.Shape = Part.makeCylinder(25, 6000, App.Vector(0, 1500, 3300), App.Vector(1, 0, 0))
            bancos.marcar(tubo2, "RedAgua")
        else:
            floors.import_plan(f, ruta)
        doc.recompute()
        doc.Label = "conjunto_" + kind
        antes = open(ruta, "rb").read()
        Gui.runCommand("RedAire_Joint")
        sale = [os.path.join(OUT, f"{doc.Label}_conjunto_{f.Label.replace(' ', '_')}.{e}") for e in ("dxf", "pdf")]
        check(all(os.path.exists(r) for r in sale), f"{kind}: salen el DXF y el PDF")
        d = lector.read(sale[0])
        arq = [n for n in d.layers if n.startswith("ARQ_")]
        check(bool(arq) and ("RA_IMPULSION" in d.layers or kind == "IFC_girado") and "REDAGUA" in d.layers, f"{kind}: arquitectura {arq}, aire y agua")
        kw = floors.placement_args(f)                           # el DXF va en las coordenadas del arquitecto
        puesto = {n: [[lector.place_point(p, **kw) for p in pl] for pl in d.layers[n]] for n in arq}
        a, b = lector.Drawing(puesto).bbox(), floors.template_of(f).Shape.BoundBox
        check(max(abs(x - y) for x, y in zip(a, (b.XMin, b.YMin, b.XMax, b.YMax))) < 1.0, f"{kind}: la arquitectura, en su sitio")
        check(open(ruta, "rb").read() == antes, f"{kind}: el archivo de arquitectura no cambia")
    t = conjunto.recoge(doc)[0]["Planta baja"]
    check(len({s.color for s in t}) == len(t), "un color para cada sistema: " + ", ".join(s.nombre for s in t))
    Gui.activateWorkbench("RedAguaWorkbench")
    check("RedAgua_Conjunto" in Gui.listCommands(), "y el botón en RedAgua")
    casa = os.path.join(ROOT, "artefactos", "fancoils", "casa_fancoils.FCStd")      # la hace fancoil_real.py
    if not os.path.exists(casa):
        LOG.append("SIN PROBAR: la casa con suelo radiante, bomba de calor y fancoils (ejecuta antes fancoil_real.py)")
        return
    agua = App.openDocument(casa)
    suelto = agua.addObject("Part::Feature", "Tubo")              # lo que RedAgua no conoce tampoco se pierde
    suelto.Shape = Part.makeCylinder(25, 3000, App.Vector(3000, 3000, 300), App.Vector(1, 0, 0))
    bancos.marcar(suelto, "RedAgua")
    lineas = [agua.addObject("Part::Feature", "Eje")]
    lineas[0].Shape = Part.makeLine(App.Vector(2000, 6000, 2700), App.Vector(12000, 6000, 2700))
    objects.make_source(App.Vector(2000, 6000, 2700), agua)
    objects.make_terminal(App.Vector(12000, 6000, 2700), 300, agua)
    objects.make_network(lineas, agua)
    agua.recompute()
    recogido, avisos = conjunto.recoge(agua)[:2]
    check(len(recogido) == 1 and not avisos, f"casa con aire y agua: {list(recogido)} {avisos}")
    t = next(iter(recogido.values()))
    claves = {s.clave for s in t}
    faltan = ({"RedAire:impulsion"} | {"RedAgua:" + k for k in SISTEMAS} | {"RedAgua:todo"}) - claves
    check(not faltan, f"salen el aire y los {len(SISTEMAS)} sistemas de agua, más un tubo suelto; faltan {sorted(faltan)}")
    check(sum(len(s.lineas) for s in t if s.clave == "RedAgua:todo") < 10, "casa: lo de RedAgua no sale dos veces")
    check(len({s.color for s in t}) == len(t), "casa: un color para cada sistema")
    rutas, _ = conjunto.exporta(agua, OUT, recogido=(recogido, avisos))
    d = lector.read(next(r for r in rutas if r.endswith(".dxf")))
    check(all(s.capa in d.layers for s in t if s.lineas), "casa: cada sistema, en su capa del DXF")


os.makedirs(OUT, exist_ok=True)
try:
    run()
except Exception:
    FAIL.append("excepción:\n" + traceback.format_exc())
with open(os.path.join(ROOT, "conjunto_real_result.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + ["RESULTADO: " + ("TODO OK" if not FAIL else f"FALLOS {len(FAIL)}")]) + "\n")
os._exit(0)
