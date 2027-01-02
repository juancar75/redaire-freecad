# SPDX-License-Identifier: GPL-3.0-or-later
"""Del plano y las cargas a la entrega, en FreeCAD real, con una casa inventada de dos colectores y un salón de cuatro circuitos. Deja lo entregado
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
    from redagua.gui import suelo, suelo_auto, suelo_piezas
    check("RedAgua_SueloAuto" in Gui.listCommands(), "botón «Del plano y las cargas, todo»")
    dxf, csv = os.path.join(OUT, "casa_inventada.dxf"), os.path.join(OUT, "cargas.csv")
    for r, t in ((dxf, ps.casa_grande()), (csv, ps.CARGAS_CASA)):
        with open(r, "w", encoding="utf-8") as fh:
            fh.write(t)
    planta = floors.make_floor(doc, "Planta 1")
    floors.load_plan(planta, dxf)
    floors.activate(planta)
    doc.recompute()
    c = suelo_auto.Cuadro(doc, planta, mw)
    check(not c.b_traza.isEnabled(), "sin cargas no se traza")
    c.cargar(csv)
    c.marca.setCurrentText("Uponor")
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
    check("Neorol G EPS DES 40-2" in c.texto.toPlainText() and c.panel.count() == 6, "propone el panel más barato que llega a 1,25 m²K/W, y deja elegir otro")
    dicho = []
    QtWidgets.QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: OUT)
    QtWidgets.QMessageBox.information = staticmethod(lambda *a, **k: dicho.append(a[2]))
    t0 = time.time()
    c.trazar()
    LOG.append(f"   trazar, calcular y entregar: {time.time() - t0:.1f} s\n   " + (dicho or ["nada"])[0].replace("\n", "\n   "))
    salas, ts = suelo.de_tipo(doc, suelo.Sala), suelo.de_tipo(doc, suelo.Tubos)
    cols, ters = suelo.de_tipo(doc, suelo.Colector), suelo.de_tipo(doc, suelo_piezas.Termostato)
    check(len(salas) == 10 and all(s.Estado == "Correcto" for s in salas), f"salas: {[(s.Label, s.Estado) for s in salas]}")
    check([c.Codigo for c in cols] == ["C1", "C2"], f"dos colectores: {[(c.Label, c.Salidas) for c in cols]}")
    LOG.append(f"   tubos: {[t.Estado for t in ts]}")
    check(all(o.Shape.isValid() for o in salas + ts), "sólidos válidos")
    check(ts[0].Shape.distToShape(ts[1].Shape)[0] > 5, "los tubos de los dos colectores no se tocan")

    def piezas(tipo):
        return {o.Codigo: o for o in suelo.de_tipo(doc, suelo_piezas.Pieza) if o.Tipo == tipo}
    tubo, cable = piezas("tubo"), piezas("cable")
    check(len(tubo) == 18 and all(o.Label.startswith(k + " · ") for k, o in tubo.items()), f"un objeto por circuito: {[o.Label for o in tubo.values()]}")
    check(sum(o.Sala == "Salón" for o in tubo.values()) == 5, "el salón, con cinco circuitos por el criterio de Uponor")
    check(sorted(piezas("modulo")) == ["MX1", "MX2"], f"módulo que amplía cada caja: {sorted(piezas('modulo'))}")
    check(len(ters) == 10 and len(cable) == 10 and len(piezas("caja")) == 2, "termostato y cable por sala, y una caja por colector")
    cuantas = {t: len(piezas(t)) for t in ("banda", "junta", "funda", "curva", "armario", "marco")}
    check(cuantas["banda"] == 11 and cuantas["curva"] == 36 and cuantas["armario"] == cuantas["marco"] == 2 and cuantas["junta"] >= 11
          and cuantas["funda"] >= 36, f"banda, juntas, fundas, curvas guía y armarios: {cuantas}")
    check(all(o.Shape.Solids for t in cuantas for o in piezas(t).values()), "y todos con su forma")
    LOG.append("   " + " | ".join(tubo["C1.03"].Datos))
    LOG.append("   " + " | ".join(tubo["C1.03"].Puertos))
    LOG.append("   " + " | ".join(piezas("caja")["CX1"].Puertos))
    hay = set(os.listdir(OUT))
    for n in ("suelo_radiante_planta_1.pdf", "suelo_radiante_planta_1_lamina.dxf", "suelo_radiante_planta_1_sobre_plano.dxf", "panel_aislante_planta_1.pdf",
              "esquema_C1.pdf", "esquema_C2.pdf", "plano_de_juntas_planta_1.pdf", "seccion_del_suelo_planta_1.pdf", "circuitos.csv", "zonas.csv", "conexiones.csv", "puertos.csv", "materiales.csv", "mediciones.bc3",
              "suelo_radiante.ifc", "revision.txt"):
        check(n in hay and os.path.getsize(os.path.join(OUT, n)) > 100, f"entrega {n}")
    rev = open(os.path.join(OUT, "revision.txt"), encoding="utf-8").read()
    LOG.append("   " + rev.replace("\n", "\n   "))
    check("IFC" not in rev, "el IFC, la medición y el modelo dicen lo mismo")
    # mover un termostato
    t = next(x for x in ters if x.Sala.Label == "Salón")
    antes = cable[t.Codigo.replace("T", "W")].Medicion
    t.Posicion = t.Posicion + App.Vector(2000, 0, 0)
    doc.recompute()
    pump(1500)
    ahora = piezas("cable")[t.Codigo.replace("T", "W")].Medicion
    check(ahora != antes, f"mover el termostato rehace su cable: {antes} → {ahora} m ({t.Cable})")
    t.Posicion = t.Posicion - App.Vector(2000, 0, 0)
    # cambiar el paso de una sala
    s = next(x for x in salas if x.Label == "Despacho")
    n0 = sum(o.Medicion for o in piezas("tubo").values())
    s.Paso = 225.0
    doc.recompute()
    pump(2500)
    n1 = sum(o.Medicion for o in piezas("tubo").values())
    check(n1 < n0 - 20, f"cambiar el paso pone al día los circuitos solo: {n0:.0f} → {n1:.0f} m")
    s.Paso = 150.0
    # otro panel, con su tubo
    cols[0].Panel = "Panel Nubos PLUS IB de 40 mm, 1450 x 850 mm"
    doc.recompute()
    pump(2500)
    check(all("Referencia: 1135104" in o.Datos for k, o in piezas("panel").items() if k.startswith("PA1.")), "elegir otro panel lo pone al día")
    cols[0].Panel = suelo.med.MAS_BARATO
    # radio y vuelta al cable
    cols[0].Conexion = "Radio"
    doc.recompute()
    pump(2500)
    check(not [k for k in piezas("cable") if k.startswith("W1.")], "por radio no hay cable")
    cols[0].Conexion = "Cable"
    doc.recompute()
    pump(2500)
    check(len(piezas("cable")) == 10 and abs(sum(o.Medicion for o in piezas("tubo").values()) - n0) < 0.1, "y al volver, todo como estaba")
    view = Gui.ActiveDocument.ActiveView
    view.setAxisCross(False)
    view.viewTop()
    view.fitAll()
    pump(600)
    view.saveImage(os.path.join(OUT, "planta.png"), 2000, 1300, "White")
    view.viewIsometric()
    view.fitAll()
    pump(400)
    view.saveImage(os.path.join(OUT, "casa_3d.png"), 2000, 1300, "White")
    f = os.path.join(OUT, "casa_suelo_radiante.FCStd")
    doc.saveAs(f)
    App.closeDocument(doc.Name)
    d2 = App.openDocument(f)
    pump(800)
    t0 = time.time()
    vs = suelo_piezas.poner_al_dia(d2)
    n = len(suelo.de_tipo(d2, suelo_piezas.Pieza))
    check(len(vs) == 2 and n == sum(p.tipo in suelo_piezas.TIPOS for v in vs for p in v.piezas) >= 100, f"guardar y abrir: {n} piezas, al día en {time.time() - t0:.1f} s")
    check(not suelo.exportar_ifc(d2, os.path.join(OUT, "otra_vez.ifc"), vs)["fallos"], "y su IFC sigue cuadrando")
    os.remove(os.path.join(OUT, "otra_vez.ifc"))


os.makedirs(OUT, exist_ok=True)
try:
    run()
except Exception:
    FAIL.append(traceback.format_exc())
with open(os.path.join(ROOT, "suelo_auto_real_result.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + ["RESULTADO: " + ("TODO OK" if not FAIL else "HAY FALLOS")]) + "\n")
os._exit(0 if not FAIL else 1)
