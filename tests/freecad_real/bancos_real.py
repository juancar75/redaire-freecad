# SPDX-License-Identifier: GPL-3.0-or-later
"""RedAire, RedAgua y RedGas con la interfaz REAL de FreeCAD: salen en el desplegable, comparten plantas y lo de un
banco se ve pero no se puede seleccionar (ni borrar) desde otro.

    xvfb-run -a freecad tests/freecad_real/bancos_real.py        → bancos_real_result.txt
"""
import os
import sys
import tempfile
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
LOG, FAIL = [], []


def check(ok, msg):
    (LOG if ok else FAIL).append(("OK " if ok else "") + msg)


def pump(ms=400):
    from PySide import QtWidgets
    end = time.time() + ms / 1000
    while time.time() < end:
        QtWidgets.QApplication.processEvents()


def barras(mw):
    from PySide import QtWidgets
    return {t.objectName() for t in mw.findChildren(QtWidgets.QToolBar) if t.isVisible()}


def panel(mw, name):
    from PySide import QtWidgets
    d = mw.findChild(QtWidgets.QDockWidget, name)
    return d is not None and not d.isHidden()


def run():
    import FreeCAD as App
    import FreeCADGui as Gui
    import Part
    from PySide import QtWidgets
    vistos, pulsar = [], []

    def ex(self, *a):
        """Cuadros: se apuntan y se pulsa el botón pedido; si no hay ninguno, cancelar (inicio de RedAire)."""
        vistos.append((self.windowTitle(), [b.text() for b in self.findChildren(QtWidgets.QPushButton)]))
        self.show()
        pump(200)
        if self.windowTitle() in ("RedIFC · RedAgua", "RedIFC · RedGas"):
            self.grab().save(os.path.join(ROOT, "artefactos", f"inicio_{self.windowTitle().split()[-1]}.png"))
        b = self.findChild(QtWidgets.QPushButton, pulsar.pop(0)) if pulsar else None
        if b is not None:
            b.click()
        self.hide()
        return 1 if b is not None else 0
    QtWidgets.QDialog.exec = QtWidgets.QDialog.exec_ = ex
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    wbs = Gui.listWorkbenches()
    menu = {k: getattr(v, "MenuText", "") for k, v in wbs.items()}
    import redgas
    for k, t in (("RedAireWorkbench", "RedAire Conductos"), ("RedAguaWorkbench", "RedAgua"), ("RedGasWorkbench", "RedGas")):
        if t == "RedGas" and not redgas.VISIBLE:
            check(k not in menu, "desplegable de bancos: RedGas apartado, no sale")
            continue
        check(menu.get(k) == t, f"desplegable de bancos: {t}")

    import redagua
    from redaire.gui import bancos, floors, objects
    from redaire.gui.demo import build_demo
    mw = Gui.getMainWindow()
    mw.showMaximized()
    Gui.activateWorkbench("RedAireWorkbench")
    pump(1200)
    doc = build_demo()
    floors.make_floor(doc, "Planta baja")
    pump()
    check(bancos.activo() == "RedAire", "RedAire es el banco activo")
    check("RedAire · Inicio" in barras(mw) and "RedAire · Perfil" not in barras(mw), "barra Inicio, sin barra Perfil")
    check(panel(mw, "RedAirePasos"), "Pasos a la vista en RedAire")
    check(not [a for a in mw.findChildren(QtWidgets.QToolButton) if "Tuberías" in a.text()], "sin tuberías en RedAire")
    red = next(o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Network")
    planta = floors.floors(doc)[0]
    linea = list(red.Lineas)[0]
    tramos = len(objects.RESULTS[red.Name][0].segments)

    def seleccion(o):
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(o)
        pump(150)
        return o in Gui.Selection.getSelection()

    check(seleccion(red), "en RedAire se selecciona la red de conductos")
    for wb, n in (("RedAguaWorkbench", "RedAgua"), ("RedGasWorkbench", "RedGas"))[:2 if redgas.VISIBLE else 1]:
        vistos.clear()
        pulsar[:] = ["RedAgua_fontaneria" if n == "RedAgua" else "RedGas_combustible"]
        Gui.activateWorkbench(wb)
        pump(1200)
        banco, nombres, elegido = ((redagua, ["Suelo radiante (en pruebas)", "Clima", "Fontanería", "PCI (en pruebas)"], "Fontanería") if n == "RedAgua" else
                                   (redgas, ["Refrigeración", "Combustible"], "Combustible"))
        check([v[1][:-1] for v in vistos if v[0] == f"RedIFC · {n}"] == [nombres], f"{n} pregunta el ambiente: {nombres}")
        a = bancos.ambiente(banco, doc)
        check(a is not None and a.nombre == elegido, f"{n}: ambiente elegido, guardado en el proyecto")
        vis = barras(mw)
        check(bancos.activo() == n and f"{n} · Inicio" in vis, f"{n} activo, con su barra")
        check(not [b for b in vis if b.startswith("RedAire ·")], f"{n}: sin barras de RedAire")
        check(not panel(mw, "RedAirePasos") and panel(mw, "RedAirePlantas"), f"{n}: Plantas sí, Pasos de RedAire no")
        App.setActiveDocument(doc.Name)
        pump(200)
        check(not [b for b in barras(mw) if b.startswith("RedAire ·")], f"{n}: siguen sin salir al activar el proyecto")
        check(red.ViewObject.Visibility, f"{n}: la red de aire se ve")
        check(not seleccion(red) and not seleccion(linea), f"{n}: la red de aire y su eje no se seleccionan")
        antes = len(doc.Objects)
        Gui.runCommand("Std_Delete", 0)
        pump(200)
        check(len(doc.Objects) == antes, f"{n}: Suprimir no borra nada de RedAire")
        check(seleccion(planta), f"{n}: la planta (base común) sí se selecciona")
        Gui.runCommand(f"{n}_Inicio", 0)
        pump(100)
        check(bool(vistos) and vistos[-1][0] == f"RedIFC · {n}", f"{n}: su botón Inicio")
        mw.grab().save(os.path.join(ROOT, "artefactos", f"banco_{n}.png"))

    vistos.clear()
    Gui.activateWorkbench("RedAguaWorkbench")
    pump(900)
    check(not vistos, "RedAgua: al volver ya no pregunta")
    tubo = doc.addObject("Part::Feature", "Tubo")
    a, b = (e.Point for e in linea.Shape.Edges[0].Vertexes[:2])
    tubo.Shape = Part.makeLine(b, b + App.Vector(0, 0, 900))        # toca la red de aire
    bancos.marcar(tubo, "RedAgua")
    check(seleccion(tubo), "RedAgua: su tubería sí se selecciona")

    Gui.activateWorkbench("RedAireWorkbench")
    pump(900)
    check(panel(mw, "RedAirePasos") and "RedAire · Inicio" in barras(mw), "al volver a RedAire, sus barras y Pasos")
    check(not seleccion(tubo) and seleccion(red), "RedAire: la tubería de RedAgua no se selecciona; la red, sí")
    from redaire.gui import commands
    commands.auto_calculate(doc, show=False)
    check(len(objects.RESULTS[red.Name][0].segments) == tramos and tubo not in red.Lineas,
          "la tubería no entra en el cálculo de los conductos")
    f = os.path.join(tempfile.mkdtemp(), "tres_bancos.FCStd")
    doc.saveAs(f)
    App.closeDocument(doc.Name)
    d2 = App.openDocument(f)
    pump()
    red2 = next((o for o in d2.Objects if objects.proxy_type(o) == "RedAire_Network"), None)
    check(bancos.banco_de(d2.getObject("Tubo")) == "RedAgua" and red2 is not None and bancos.banco_de(red2) == "RedAire",
          "guardar y abrir: cada cosa sigue siendo de su banco")
    a = bancos.ambiente(redagua, d2)
    check(a is not None and a.clave == "fontaneria", "guardar y abrir: sigue el ambiente de RedAgua")
    Gui.activateWorkbench("PartWorkbench")
    pump()
    check(bancos.activo() == "", "en otro banco de FreeCAD el bloqueo no actúa")


def _hook(t, v, tb):
    FAIL.append(f"excepción en Qt: {t.__name__}: {v}\n" + "".join(traceback.format_tb(tb)[-4:]))


sys.excepthook = _hook
os.makedirs(os.path.join(ROOT, "artefactos"), exist_ok=True)
try:
    run()
except Exception:
    FAIL.append("excepción:\n" + traceback.format_exc())
with open(os.path.join(ROOT, "bancos_real_result.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] +
                       ["RESULTADO: " + ("TODO OK" if not FAIL else f"FALLOS {len(FAIL)}")]) + "\n")
os._exit(0)
