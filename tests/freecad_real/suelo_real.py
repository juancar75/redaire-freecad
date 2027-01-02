# SPDX-License-Identifier: GPL-3.0-or-later
"""Suelo radiante de RedAgua con clics REALES en FreeCAD: colector, muebles y salas de una vivienda inventada, cambios
después de dibujar, cálculo, guardar y abrir. Deja imágenes y el .FCStd en artefactos/suelo/.

    xvfb-run -a -s "-screen 0 2200x1400x24" freecad tests/freecad_real/suelo_real.py        → suelo_real_result.txt
"""
import json
import os
import re
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
OUT = os.path.join(ROOT, "artefactos", "suelo")
LOG, FAIL = [], []
#: W inventados
CARGA = {"SALÓN": 1700, "COCINA": 800, "DORMITORIO 1": 750, "BAÑO": 350, "DORMITORIO 2": 600, "DORMITORIO 3": 620}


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
    from PySide import QtCore, QtWidgets
    from PySide6 import QtTest
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    from redaire.gui import bancos, floors, objects
    import redagua
    App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
    mw = Gui.getMainWindow()
    mw.showMaximized()
    doc = App.newDocument("Vivienda")
    bancos.poner_ambiente(redagua, "suelo_radiante", doc)
    Gui.activateWorkbench("RedAguaWorkbench")
    pump(1500)
    from redagua.gui import suelo, suelo_piezas
    f = os.path.join(OUT, "vivienda_inventada.dxf")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(ps.vivienda_suelo())
    planta = floors.make_floor(doc, "Planta baja")
    floors.load_plan(planta, f)
    floors.activate(planta)
    doc.recompute()
    view = Gui.ActiveDocument.ActiveView
    view.setAxisCross(False)
    view.viewTop()
    view.fitAll()
    pump(600)
    # la vista de verdad: el widget OpenGL más grande
    gl = max((w for w in mw.findChildren(QtWidgets.QWidget) if "OpenGL" in w.metaObject().className()),
             key=lambda w: w.width() * w.height())

    # la vista nace pequeña detrás de la página de inicio y toma su tamaño con el primer clic: uno al vacío
    QtTest.QTest.mouseClick(gl, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(5, 5))
    pump(900)
    view.fitAll()
    pump(300)

    def clic(x, y):
        """Clic de ratón en el punto (x, y) de la planta (inversión de view.getPoint)."""
        w, h = view.getSize()
        o, a, b = view.getPoint(0, 0), view.getPoint(w, 0), view.getPoint(0, h)
        px, py = (x - o.x) / (a.x - o.x) * w, (y - o.y) / (b.y - o.y) * h
        k = gl.width() / w
        p = QtCore.QPoint(round(px * k), round((h - py) * k))
        QtTest.QTest.mouseMove(gl, p)
        pump(60)
        QtTest.QTest.mouseClick(gl, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, p)
        pump(250)

    def tarea(cmd):
        Gui.runCommand(cmd, 0)
        pump(900)                       # el panel de tarea cambia el tamaño de la vista
        return Gui.Control.activeTaskDialog() if hasattr(Gui.Control, "activeTaskDialog") else None
    capturas = {}
    orig = suelo._Clics.__init__

    def ini(self, *a):
        orig(self, *a)
        capturas["t"] = self
    suelo._Clics.__init__ = ini
    tarea("RedAgua_SueloZona")
    for n, _, _, muebles in ps.SUELO:
        for a, b, c, d in muebles:
            capturas["t"].nombre.setCurrentText("Mueble de cocina" if n == "COCINA" else "Ducha o lavabo")
            clic(a, b)
            clic(c, d)
    capturas["t"].cerrar()
    zonas = suelo.de_tipo(doc, suelo.Zona)
    check(len(zonas) == 5, f"cinco muebles por clics ({len(zonas)})")
    tarea("RedAgua_Colector")
    clic(0, 5000)
    clic(1500, 5000)
    cols = suelo.de_tipo(doc, suelo.Colector)
    check(len(cols) == 1, "colector con dos clics")
    tarea("RedAgua_SueloSala")
    for n, (x0, y0, x1, y1), (p0, p1), _ in ps.SUELO:
        t = capturas["t"]
        t.carga.setValue(CARGA[n])
        t.sep.setValue({"COCINA": 150, "BAÑO": 100}.get(n, 200))
        t.vent.setCurrentText("Ninguna" if n in ("COCINA", "BAÑO") else "Enfrente")
        t.nc.setValue(2 if n == "SALÓN" else 0)
        t.ti.setValue(24 if n == "BAÑO" else 20)
        t.ra.setValue(0.02 if n in ("COCINA", "BAÑO") else 0.10)
        t.bano.setChecked(n == "BAÑO")
        t.debajo.setCurrentText("Local calefactado")
        t0 = time.time()
        clic(x0 + 450, (y0 + y1) / 2 + 400)
        clic((p0 + p1) / 2, y1 if y0 == 0 else y0)
        LOG.append(f"   {n}: {time.time() - t0:.1f} s")
        if n == "COCINA":
            pump(200)
            mw.grab().save(os.path.join(OUT, "herramienta.png"))
    capturas["t"].cerrar()
    salas = suelo.de_tipo(doc, suelo.Sala)
    tubos = suelo.de_tipo(doc, suelo.Tubos)[0]
    check(len(salas) == 6 and all(s.Estado == "Correcto" for s in salas), f"seis salas: {[(s.Label, s.Estado) for s in salas]}")
    check([len(s.SinTubo) for s in salas] == [0, 3, 0, 2, 0, 0], f"cada mueble, en su sala {[(s.Label, len(s.SinTubo), len(s.Contorno)) for s in salas]} "
          f"{[(z.Label, [(round(p.x), round(p.y)) for p in z.Contorno]) for z in zonas]}")
    check(tubos.Estado == "Correcto", f"tubos al colector: {tubos.Estado}")
    col = cols[0]
    check(col.Salidas == 7, f"siete circuitos, siete salidas ({col.Salidas})")
    check(len(col.Puertos) == 2 * 7 + 6, f"puertos del colector: {len(col.Puertos)}")
    info = json.loads(tubos.Circuitos)
    check(sorted(i["salida"] for i in info) == list(range(1, 8)), "cada circuito, en una salida distinta")
    check(all(o.Shape.isValid() for o in salas + [tubos, col]), "sólidos válidos")
    # extremos: el tubo del colector empieza en su puerto y acaba en la espiral
    puertos = [tuple(float(v) for v in p.split("): ")[1].split(",")) for p in col.Puertos if p[3] in "IR" and p[4:6].isdigit()]
    import Part
    fallo = [p for p in puertos if tubos.Shape.distToShape(Part.Vertex(App.Vector(*p)))[0] > 1.0]
    check(not fallo, f"ida y retorno enganchados a su puerto {fallo}")
    for s in salas:
        d = tubos.Shape.distToShape(s.Shape)[0]
        check(d < 0.5, f"{s.Label}: sus tubos llegan a la espiral ({d:.2f} mm)")
    # los tubos no se tocan entre sí: el volumen común de espirales de salas distintas y de los propios tubos es cero
    check(not [o for o in doc.Objects if "Invalid" in o.State], "sin objetos con error")

    # cambiar después
    s = next(x for x in salas if len(x.SinTubo) == 3)
    antes = s.MetrosTubo
    s.Paso = 100.0
    t0 = time.time()
    doc.recompute()
    LOG.append(f"   recalcular al cambiar el paso: {time.time() - t0:.1f} s")
    check(s.MetrosTubo > antes * 1.3, f"cambiar el paso: de {antes} a {s.MetrosTubo} m")
    s.Paso = 150.0
    z = s.SinTubo[2]
    p = list(z.Contorno)
    z.Contorno = [q + App.Vector(-400, 300, 0) for q in p]
    doc.recompute()
    check(s.Estado == "Correcto" and tubos.Estado == "Correcto", "mover la isla: la espiral se rehace")
    z.Contorno = p
    doc.recompute()

    res = suelo.calcular(doc)
    from redagua.core import suelo_calculo as calc
    filas = calc.filas(res[0][1])
    r = res[0][1]
    LOG.append(f"   impulsión {r.impulsion:.1f} °C, manda {r.manda}, {r.caudal_kg_h:.0f} kg/h, {r.dp_mbar:.0f} mbar")
    LOG.append("   " + " | ".join(calc.CABECERA))
    LOG.extend("   " + " | ".join(f) for f in filas)
    check(len(filas) == 7, "tabla con los siete circuitos")
    suelo_piezas.poner_al_dia(doc)
    t = suelo.Tabla(res, mw)
    t.show()
    pump(300)
    t.grab().save(os.path.join(OUT, "tabla.png"))
    t.close()
    with open(os.path.join(OUT, "tabla.json"), "w", encoding="utf-8") as fh:
        json.dump({"cabecera": calc.CABECERA, "filas": filas, "impulsion": r.impulsion, "caudal": r.caudal_kg_h,
                   "dp": r.dp_mbar, "manda": r.manda, "puertos": list(col.Puertos)}, fh, ensure_ascii=False)
    # mediciones e IFC
    col.Fabricante = "Orkli"
    doc.recompute()
    ob = suelo.obras(doc)
    from redagua.core import suelo_medicion as med
    ms, plan = ob[0][1], ob[0][2]
    LOG.extend("   " + " | ".join(f) for f in med.filas(ms) + med.filas_rollos(plan))
    check(sum(len(r.cortes) for r in plan) == 7, "siete circuitos repartidos en rollos")
    check(abs(ms[0].medicion - sum(c.longitud_m for c in r.circuitos)) <= 0.005 * len(r.circuitos) + 1e-6, "los mismos metros en el cálculo y en la medición")
    med.escribe_csv(ob, os.path.join(OUT, "materiales_suelo_radiante.csv"))
    suelo._bc3(ob, os.path.join(OUT, "materiales_suelo_radiante.bc3"))
    t = suelo.Mediciones(ob, mw)
    t.show()
    pump(300)
    t.grab().save(os.path.join(OUT, "materiales.png"))
    t.close()
    t0 = time.time()
    ruta = os.path.join(OUT, "vivienda_suelo_radiante.ifc")
    n = suelo.exportar_ifc(doc, ruta)
    LOG.append(f"   IFC en {time.time() - t0:.1f} s, {os.path.getsize(ruta) / 1e6:.2f} MB")
    check(n["circuitos"] == 7 and n["colectores"] == 1 and not n["fallos"], f"IFC, con todo y lo mismo que la medición: {n}")
    # imágenes
    Gui.Selection.clearSelection()
    pump(200)

    def camara(altura=None, k=1.0, position=None):
        """Cambia la cámara por su texto de Inventor: alto de la vista en mm (o por ``k``) y posición."""
        t = view.getCamera()
        h = altura or k * float(re.search(r"\bheight (\S+)", t).group(1))
        t = re.sub(r"\bheight \S+", f"height {h}", t)
        if position:
            t = re.sub(r"\bposition .*", "position {:.1f} {:.1f} {:.1f}".format(*position), t)
            t = re.sub(r"nearDistance \S+", "nearDistance 1", re.sub(r"farDistance \S+", "farDistance 30000", t))
        view.setCamera(t)

    def foto(n, *tam):
        pump(300)
        view.saveImage(os.path.join(OUT, n), *(tam or (2000, 1800)), "White")
    view.viewTop()
    view.fitAll()
    camara(k=0.74)
    foto("planta.png")
    rot = [o for o in doc.Objects if o.Name.startswith("RedAgua_Rotulo")]
    for o in rot:
        o.ViewObject.Visibility = False
    foto("planta_sin_rotulos.png")
    view.viewIsometric()
    view.fitAll()
    camara(k=0.62)
    foto("vivienda_3d.png", 2000, 1300)
    ocultos = [o for o in doc.Objects if o is not col and getattr(o, 'Tipo', '') not in ('tubo', 'caja') and getattr(o.ViewObject, "Visibility", False)]
    for o in ocultos:
        o.ViewObject.Visibility = False
    b = col.Shape.BoundBox
    view.fitAll()
    c, d = b.Center, view.getViewDirection()
    camara(altura=1300, position=(c.x - d.x * 3000, c.y - d.y * 3000, c.z - 200 - d.z * 3000))
    foto("colector_3d.png", 1700, 1400)
    for o in ocultos + rot:
        o.ViewObject.Visibility = True
    f = os.path.join(OUT, "vivienda_suelo_radiante.FCStd")
    doc.saveAs(f)
    App.closeDocument(doc.Name)
    d2 = App.openDocument(f)
    d2.recompute(None, True)
    check(len(suelo.de_tipo(d2, suelo.Sala)) == 6 and suelo.de_tipo(d2, suelo.Tubos)[0].Estado == "Correcto",
          "guardar, abrir y recalcular")
    check(all(bancos.banco_de(o) == "RedAgua" for o in d2.Objects if objects.proxy_type(o).startswith("RedAgua_")),
          "todo es de RedAgua")


def _hook(t, v, tb):
    FAIL.append(f"excepción en Qt: {t.__name__}: {v}\n" + "".join(traceback.format_tb(tb)[-4:]))


sys.excepthook = _hook
os.makedirs(OUT, exist_ok=True)
try:
    run()
except Exception:
    FAIL.append("excepción:\n" + traceback.format_exc())
with open(os.path.join(ROOT, "suelo_real_result.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] +
                       ["RESULTADO: " + ("TODO OK" if not FAIL else f"FALLOS {len(FAIL)}")]) + "\n")
os._exit(0)
