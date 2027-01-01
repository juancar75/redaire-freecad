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
    return {"DXF": dxf, "PDF": pdf, "IFC": ifc}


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
    from redaire.gui import bancos, conjunto, floors
    from redaire.gui.demo import build_demo
    doc = build_demo()
    f = floors.make_floor(doc, "Planta baja")
    tubo = doc.addObject("Part::Feature", "Tubo")                # agua sin módulo propio: sale entera en un color
    tubo.Shape = Part.makeCylinder(25, 6000, App.Vector(0, 1500, 300), App.Vector(1, 0, 0))
    bancos.marcar(tubo, "RedAgua")
    check("RedAire_Joint" in Gui.listCommands(), "botón «Plano conjunto»")
    for kind, ruta in planos(tempfile.mkdtemp()).items():
        floors.import_plan(f, ruta)
        doc.recompute()
        doc.Label = "conjunto_" + kind
        antes = open(ruta, "rb").read()
        Gui.runCommand("RedAire_Joint")
        sale = [os.path.join(OUT, f"{doc.Label}_conjunto_Planta_baja.{e}") for e in ("dxf", "pdf")]
        check(all(os.path.exists(r) for r in sale), f"{kind}: salen el DXF y el PDF")
        d = lector.read(sale[0])
        arq = [n for n in d.layers if n.startswith("ARQ_")]
        check(bool(arq) and "RA_IMPULSION" in d.layers and "REDAGUA" in d.layers, f"{kind}: arquitectura {arq}, aire y agua")
        a, b = lector.Drawing({n: d.layers[n] for n in arq}).bbox(), floors.template_of(f).Shape.BoundBox
        check(max(abs(x - y) for x, y in zip(a, (b.XMin, b.YMin, b.XMax, b.YMax))) < 1.0, f"{kind}: la arquitectura, en su sitio")
        check(open(ruta, "rb").read() == antes, f"{kind}: el archivo de arquitectura no cambia")
    t = conjunto.recoge(doc)[0]["Planta baja"]
    check(len({s.color for s in t}) == len(t), "un color para cada sistema: " + ", ".join(s.nombre for s in t))
    Gui.activateWorkbench("RedAguaWorkbench")
    check("RedAgua_Conjunto" in Gui.listCommands(), "y el botón en RedAgua")


os.makedirs(OUT, exist_ok=True)
try:
    run()
except Exception:
    FAIL.append("excepción:\n" + traceback.format_exc())
with open(os.path.join(ROOT, "conjunto_real_result.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + ["RESULTADO: " + ("TODO OK" if not FAIL else f"FALLOS {len(FAIL)}")]) + "\n")
os._exit(0)
