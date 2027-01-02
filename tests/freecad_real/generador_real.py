# SPDX-License-Identifier: GPL-3.0-or-later
"""La bomba de calor en FreeCAD real, sobre la casa inventada de ``suelo_auto_real.py``: botón, dos clics, piezas, entrega completa e IFC. Deja lo
entregado en artefactos/generador/.

    xvfb-run -a -s "-screen 0 2200x1400x24" freecad tests/freecad_real/generador_real.py        → generador_real_result.txt
"""
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
OUT = os.path.join(ROOT, "artefactos", "generador")
LOG, FAIL = [], []


def check(ok, msg):
    (LOG if ok else FAIL).append(("OK " if ok else "") + msg)


def pump(ms=300):
    from PySide import QtWidgets
    end = time.time() + ms / 1000
    while time.time() < end:
        QtWidgets.QApplication.processEvents()


T0 = time.time()


def marca(que):
    LOG.append(f"   [{time.time() - T0:.0f} s] {que}")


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
    from redagua.gui import generador, suelo, suelo_auto, suelo_piezas
    dicho = []
    QtWidgets.QMessageBox.information = staticmethod(lambda *a, **k: dicho.append(a[2]))
    QtWidgets.QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: "")
    check("RedAgua_BombaCalor" in Gui.listCommands(), "botón «Bomba de calor y red general»")
    Gui.runCommand("RedAgua_BombaCalor")
    check(dicho and "Primero traza" in dicho[-1], "sin suelo radiante, dice que falta")
    base = os.path.join(OUT, "casa_base.FCStd")          # el suelo radiante tarda; si ya está hecho, se reaprovecha (bórralo si cambia su código)
    if not os.path.exists(base):
        dxf, csv = os.path.join(OUT, "casa_inventada.dxf"), os.path.join(OUT, "cargas.csv")
        for r, t in ((dxf, ps.casa_grande()), (csv, ps.CARGAS_CASA)):
            with open(r, "w", encoding="utf-8") as fh:
                fh.write(t)
        planta = floors.make_floor(doc, "Planta 1")
        floors.load_plan(planta, dxf)
        floors.activate(planta)
        doc.recompute()
        c = suelo_auto.Cuadro(doc, planta, mw)
        c.cargar(csv)
        c.marca.setCurrentText("Uponor")
        c.debajo.setCurrentText("Local sin calefactar o terreno")
        c.td.setValue(10)
        c.rais.setValue(1.25)
        c.trazar()
        doc.saveAs(base)
    App.closeDocument(doc.Name)
    doc = App.openDocument(base)
    pump(800)
    planta = floors.floors(doc)[0]
    suelo_piezas.poner_al_dia(doc)
    n_suelo = len(suelo.de_tipo(doc, suelo_piezas.Pieza))

    marca("base")
    # el botón: un clic malo y los dos buenos
    h = generador.GeneradorTool(doc, planta)
    pump(200)
    h.clic((-5000.0, -5000.0))
    check(not h.pts, "un clic fuera de las salas no vale")
    h.clic((21900.0, 6500.0))
    check(len(h.pts) == 1, "primer clic: unidad interior")
    h.clic((20000.0, 6500.0))
    check(not h.pts, "la exterior no puede quedar dentro")
    h.clic((21900.0, 6500.0))
    t0 = time.time()
    h.clic((23000.0, 5200.0))
    LOG.append(f"   colocar y dibujar: {time.time() - t0:.1f} s\n   " + dicho[-1].replace("\n", "\n   "))
    pump(1500)
    os_ = suelo.de_tipo(doc, generador.Generador)
    check(len(os_) == 1 and any("WH-WXG16ME8" in x for x in os_[0].Calculo), "una bomba de calor, de 16 kW")
    mias = [o for o in suelo.de_tipo(doc, suelo_piezas.Pieza) if o.Colector == "BC1"]
    check(len(mias) > 100 and all(o.Shape.isValid() and o.Shape.Solids for o in mias), f"{len(mias)} piezas, cada una con su código y su forma válida")
    check(len(suelo.de_tipo(doc, suelo_piezas.Pieza)) == n_suelo + len(mias), "y el suelo radiante, como estaba")
    clases = sorted({o.Tipo.split("|")[0] for o in mias})
    LOG.append(f"   {clases}")
    por = {o.Codigo: o for o in mias}
    LOG.append("   " + " | ".join(por["BC1"].Datos + por["BC1"].Puertos))
    # nada atraviesa los equipos ni se cruzan ida y retorno
    tubos = [o for o in mias if o.Tipo.startswith("tuberia")]
    malos = []
    for i, a in enumerate(tubos):
        for b in tubos[i + 1:]:
            tes = [{x.split("Conectado a ")[1].rsplit(".", 1)[0] for x in o.Puertos if "Conectado a TE" in x} for o in (a, b)]
            if not tes[0] & tes[1] and a.Shape.BoundBox.intersect(b.Shape.BoundBox) and a.Shape.common(b.Shape).Volume > 1000:
                malos.append((a.Codigo, b.Codigo))
    check(not malos, f"los tubos no se pisan entre ellos {malos}")
    # ni el aislamiento del agua caliente toca lo de los demás tramos
    ais = [o for o in mias if o.Tipo.startswith("aislante")]
    roces = [(a.Codigo, b.Codigo, round(a.Shape.common(b.Shape).Volume)) for a in ais if a.Codigo[4] in "CH" for b in ais + tubos if b.Codigo[4:7] != a.Codigo[4:7] and b.Codigo[4] not in "CH"
             and a.Shape.BoundBox.intersect(b.Shape.BoundBox) and a.Shape.common(b.Shape).Volume > 1000]
    roces = [r for r in roces if not (r[0] == "AI1.H02" and r[1] in ("TG1.F02", "TG1.F04"))]     # donde se une al agua fría
    check(not roces, f"ni el aislamiento del agua caliente con los otros tubos {roces}")
    check("BR1" in por and "Conectado a WB4.B" in " ".join(por["BR1"].Puertos), "retorno de agua caliente con su bomba, mandada por la unidad interior")
    pasantes = {t.Codigo: round(t.Shape.common(por["UI1"].Shape).Volume) for t in tubos if t.Shape.common(por["UI1"].Shape).Volume > 1000}
    check(not pasantes, f"ni atraviesan la unidad interior {pasantes}")
    g = doc.getObject("RedAgua_Grupo_" + os_[0].Name)
    check(g is not None and len(g.Group) == len(mias), "todas en su grupo")

    t0 = time.time()
    rutas = suelo_auto.entregar(doc, OUT)
    LOG.append(f"   entregar: {time.time() - t0:.1f} s")
    for n in ("red_general_planta_1.pdf", "bomba_de_calor_detalle_planta_1.pdf", "esquema_de_principio_planta_1.pdf", "red_general_planta_1.csv", "bomba_de_calor_planta_1.csv",
              "equipos_planta_1.csv", "puertos_red_general_planta_1.csv", "suelo_radiante_planta_1.pdf", "suelo_radiante_planta_1_sobre_plano.dxf", "mediciones.bc3", "memoria_de_calculo.pdf", "memoria_de_calculo.csv", "suelo_radiante.ifc"):
        r = os.path.join(OUT, n)
        check(r in rutas and os.path.getsize(r) > 100, f"entrega {n}")
    rev = open(os.path.join(OUT, "revision.txt"), encoding="utf-8").read()
    LOG.append("   " + rev.replace("\n", "\n   "))
    check("IFC" not in rev and "C1.IG" not in rev, "el IFC y la medición dicen lo mismo, y los colectores ya no están por conectar")

    marca("entregado")
    # cambiar la máquina, y deshacer la colocación
    os_[0].Maquina = "WH-WXG12ME8"
    doc.recompute()
    pump(3000)
    check(any("WH-WXG12ME8" in x for x in os_[0].Calculo) and any("no llega" in a for a in os_[0].Avisos), "elegir la de 12 kW la cambia y avisa")
    LOG.append("   " + " | ".join(os_[0].Avisos))
    os_[0].Maquina = generador.AUTO
    doc.recompute()
    pump(3000)
    marca("máquinas")
    v = Gui.ActiveDocument.ActiveView
    v.setAxisCross(False)
    v.viewTop()
    v.fitAll()
    pump(600)
    v.saveImage(os.path.join(OUT, "planta.png"), 2000, 1300, "White")
    v.viewIsometric()
    v.fitAll()
    pump(400)
    v.saveImage(os.path.join(OUT, "casa_3d.png"), 2000, 1300, "White")
    Gui.Selection.clearSelection()
    por = {o.Codigo: o for o in suelo.de_tipo(doc, suelo_piezas.Pieza) if o.Colector == "BC1"}
    for k in ("BC1", "UI1", "TE1.06"):
        Gui.Selection.addSelection(por[k])
    v.setCameraOrientation(App.Rotation(App.Vector(0, 0, 1), -40).multiply(App.Rotation(App.Vector(1, 0, 0), 62)))
    for o in doc.Objects:
        if o.Name.startswith("RedAgua_Rotulo"):
            o.ViewObject.Visibility = False
    Gui.runCommand("Std_ViewFitSelection")
    Gui.Selection.clearSelection()
    pump(600)
    v.saveImage(os.path.join(OUT, "maquina_3d.png"), 2000, 1300, "White")
    marca("imágenes")
    f = os.path.join(OUT, "casa_bomba_de_calor.FCStd")
    doc.saveAs(f)
    App.closeDocument(doc.Name)
    d2 = App.openDocument(f)
    pump(800)
    vs = suelo_piezas.poner_al_dia(d2)
    check(len([o for o in suelo.de_tipo(d2, suelo_piezas.Pieza) if o.Colector == "BC1"]) == len(mias), "guardar y abrir: las mismas piezas")
    check(not suelo.exportar_ifc(d2, os.path.join(OUT, "otra_vez.ifc"), vs)["fallos"], "y su IFC sigue cuadrando")
    os.remove(os.path.join(OUT, "otra_vez.ifc"))
    d2.removeObject(suelo.de_tipo(d2, generador.Generador)[0].Name)
    suelo_piezas.poner_al_dia(d2)
    check(not [o for o in suelo.de_tipo(d2, suelo_piezas.Pieza) if o.Colector == "BC1"], "al borrarla, se van sus piezas")
    check("Por conectar: red general" in "".join(suelo_piezas.revision(suelo_piezas.inventarios(d2))), "y los colectores vuelven a estar por conectar")


os.makedirs(OUT, exist_ok=True)
try:
    run()
except Exception:
    FAIL.append(traceback.format_exc())
with open(os.path.join(ROOT, "generador_real_result.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + ["RESULTADO: " + ("TODO OK" if not FAIL else "HAY FALLOS")]) + "\n")
os._exit(0 if not FAIL else 1)
