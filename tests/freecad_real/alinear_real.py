# SPDX-License-Identifier: GPL-3.0-or-later
"""«Alinear solas las plantas» con la interfaz REAL de FreeCAD y planos inventados: botón, superposición, clics de
«marcar un punto», planos movidos y un solo deshacer.

    xvfb-run -a freecad tests/freecad_real/alinear_real.py        → alinear_real_result.txt
"""
import os
import sys
import tempfile
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
LOG, FAIL = [], []


def check(ok, msg):
    (LOG if ok else FAIL).append(("OK " if ok else "") + msg)


def pump(ms=300):
    from PySide import QtWidgets
    end = time.time() + ms / 1000
    while time.time() < end:
        QtWidgets.QApplication.processEvents()


def run():
    import FreeCAD as App
    import FreeCADGui as Gui
    from PySide import QtCore, QtWidgets
    from PySide6 import QtTest
    import planos_sinteticos as P
    usar = {}

    def ex(self, *a):
        self.show()
        pump()
        r = usar["f"](self) if "Alinear" in self.windowTitle() and "f" in usar else 0
        self.hide()
        return r
    QtWidgets.QDialog.exec = QtWidgets.QDialog.exec_ = ex
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    Gui.getMainWindow().showMaximized()
    Gui.activateWorkbench("RedAireWorkbench")
    pump(1000)
    from redaire.gui import alinear_tool, floors
    doc = App.newDocument("Edificio")
    tmp = tempfile.mkdtemp()
    fs = []
    for k, (n, txt) in enumerate((("Planta baja", P.planta_dxf()), ("Planta 1", P.planta_dxf(60000, -700, P.PILARES[:-4])),
                                  ("Planta 2", P.planta_dxf(pilares=[(x + 140, y) for x, y in P.PILARES])))):
        f = floors.make_floor(doc, n, 3000.0 * k)
        ruta = os.path.join(tmp, f"p{k}.dxf")
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(txt)
        floors.load_plan(f, ruta)
        fs.append(f)
    doc.recompute()
    hechos = []
    crear = alinear_tool.AlinearDialog

    def nuevo(*a):
        hechos.append(crear(*a))
        return hechos[-1]
    alinear_tool.AlinearDialog = nuevo

    def tecnico(_):
        d = hechos[-1]
        check([p.estado for p in d.prop] == ["referencia", "clara", "dudosa"], "referencia, clara y dudosa")
        check(d.marcada(1) and not d.marcada(2), "solo viene marcada la clara")
        d.tabla.setCurrentCell(d._fila(2), 1)
        d.encuadra()
        pump()
        d.dlg.grab().save(os.path.join(ROOT, "artefactos", "alinear_plantas.png"))
        d.b_punto.click()
        v = d.lienzo                                   # el mismo pilar en los dos planos, con el ratón
        for x, y in ((40000, 20000), (40000, 20000)):
            QtTest.QTest.mouseClick(v.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                                    v.mapFromScene(QtCore.QPointF(x, y)))
            pump(100)
        c = d.opcion(2)
        check(c.con == "punto" and abs(c.dx + 140) < 1 and d.marcada(2), f"punto marcado con dos clics ({c.dx:.0f} mm)")
        check(d.ok.text() == "Mover 2 plantas", d.ok.text())
        return 1
    usar["f"] = tecnico
    os.makedirs(os.path.join(ROOT, "artefactos"), exist_ok=True)
    Gui.runCommand("RedAire_AlignFloors")
    pump()
    cajas = [floors.template_of(f).Shape.BoundBox for f in fs]
    check(abs(cajas[1].XMin - cajas[0].XMin) < 1 and abs(cajas[1].YMin - cajas[0].YMin) < 1, "planta 1 sobre la baja")
    check(abs(cajas[2].XMin - cajas[0].XMin + 140) < 1, "planta 2 movida 140 mm")
    check([round(c.ZMin) for c in cajas] == [0, 3000, 6000], "cada plano sigue a su cota")
    Gui.runCommand("Std_Undo")
    pump()
    check(abs(floors.template_of(fs[1]).Shape.BoundBox.XMin - 59700) < 1, "un solo deshacer lo deja como estaba")


def main():
    try:
        run()
    except Exception:
        FAIL.append(traceback.format_exc())
    with open(os.path.join(ROOT, "alinear_real_result.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + ["RESULTADO: " + ("TODO OK" if not FAIL else "HAY FALLOS")]))
    os._exit(0)


from PySide import QtCore  # noqa: E402
QtCore.QTimer.singleShot(2000, main)
