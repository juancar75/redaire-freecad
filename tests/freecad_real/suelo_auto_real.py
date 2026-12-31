# SPDX-License-Identifier: GPL-3.0-or-later
"""Del plano y las cargas a la entrega, en FreeCAD real, con un piso inventado distinto del de suelo_real.py. Deja lo entregado
en artefactos/suelo_auto/.

    xvfb-run -a -s "-screen 0 2200x1400x24" freecad tests/freecad_real/suelo_auto_real.py        → suelo_auto_real_result.txt
"""
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
OUT = os.path.join(ROOT, "artefactos", "suelo_auto")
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
    import planos_sinteticos as ps
    from PySide import QtWidgets
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    import redagua
    from redaire.gui import bancos, floors
    mw = Gui.getMainWindow()
    mw.showMaximized()
    doc = App.newDocument("Piso")
    bancos.poner_ambiente(redagua, "suelo_radiante", doc)
    Gui.activateWorkbench("RedAguaWorkbench")
    pump(1500)
    from redagua.gui import suelo, suelo_auto
    check("RedAgua_SueloAuto" in Gui.listCommands(), "botón «Del plano y las cargas, todo»")
    dxf, csv = os.path.join(OUT, "piso_inventado.dxf"), os.path.join(OUT, "cargas.csv")
    for r, t in ((dxf, ps.piso_suelo()), (csv, ps.CARGAS_PISO)):
        with open(r, "w", encoding="utf-8") as fh:
            fh.write(t)
    planta = floors.make_floor(doc, "Planta 1")
    floors.load_plan(planta, dxf)
    floors.activate(planta)
    doc.recompute()
    c = suelo_auto.Cuadro(doc, planta, mw)
    check(not c.b_traza.isEnabled(), "sin cargas no se traza")
    c.cargar(csv)
    c.marca.setCurrentText("Orkli")
    check("debajo" in c.texto.toPlainText() and not c.b_traza.isEnabled(), "pregunta qué hay debajo")
    c.debajo.setCurrentText("Local sin calefactar o terreno")
    c.td.setValue(10)
    check("1,25" in c.texto.toPlainText(), "avisa del aislante")
    c.rais.setValue(1.25)
    c.show()
    pump(300)
    c.grab().save(os.path.join(OUT, "cuadro.png"))
    LOG.append("   " + c.texto.toPlainText().replace("\n", "\n   "))
    check(c.b_traza.isEnabled(), "con todo contestado, se puede trazar")
    dicho = []
    QtWidgets.QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: OUT)
    QtWidgets.QMessageBox.information = staticmethod(lambda *a, **k: dicho.append(a[2]))
    t0 = time.time()
    c.trazar()
    LOG.append(f"   trazar, calcular y entregar: {time.time() - t0:.1f} s\n   " + (dicho or ["nada"])[0].replace("\n", "\n   "))
    salas, tubos = suelo.de_tipo(doc, suelo.Sala), suelo.de_tipo(doc, suelo.Tubos)[0]
    check(len(salas) == 8 and all(s.Estado == "Correcto" for s in salas), f"salas: {[(s.Label, s.Estado) for s in salas]}")
    LOG.append(f"   tubos: {tubos.Estado}")
    check(all(o.Shape.isValid() for o in salas + [tubos]), "sólidos válidos")
    r = suelo.calcular(doc)[0][1]
    LOG.append(f"   impulsión {r.impulsion:.1f} °C, manda {r.manda}, {r.caudal_kg_h:.0f} kg/h, {r.dp_mbar:.0f} mbar")
    LOG.extend("   " + " | ".join(f) for f in suelo_auto.calc.filas(r))
    hay = set(os.listdir(OUT))
    for n in ("suelo_radiante_planta_1.pdf", "suelo_radiante_planta_1_lamina.dxf", "suelo_radiante_planta_1_sobre_plano.dxf",
              "circuitos.csv", "materiales.csv", "mediciones.bc3", "suelo_radiante.ifc"):
        check(n in hay and os.path.getsize(os.path.join(OUT, n)) > 200, f"entrega {n}")
    view = Gui.ActiveDocument.ActiveView
    view.setAxisCross(False)
    view.viewTop()
    view.fitAll()
    pump(600)
    view.saveImage(os.path.join(OUT, "planta.png"), 2000, 1300, "White")
    doc.saveAs(os.path.join(OUT, "piso_suelo_radiante.FCStd"))


os.makedirs(OUT, exist_ok=True)
try:
    run()
except Exception:
    FAIL.append(traceback.format_exc())
with open(os.path.join(ROOT, "suelo_auto_real_result.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + ["RESULTADO: " + ("TODO OK" if not FAIL else "HAY FALLOS")]) + "\n")
os._exit(0 if not FAIL else 1)
