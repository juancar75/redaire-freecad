# SPDX-License-Identifier: GPL-3.0-or-later
"""Los fancoils en FreeCAD real, sobre la casa inventada con su bomba de calor: botón, cuadro, piezas que no se pisan, cambios de sala, modelo y tabique, entrega
completa e IFC. Deja lo entregado en artefactos/fancoils/. La casa se reaprovecha de artefactos/generador/casa_base.FCStd (la hace generador_real.py).

    xvfb-run -a -s "-screen 0 2200x1400x24" freecad tests/freecad_real/fancoil_real.py        → fancoil_real_result.txt
"""
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
OUT = os.path.join(ROOT, "artefactos", "fancoils")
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
    from PySide import QtCore, QtWidgets
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    Gui.getMainWindow().showMaximized()
    doc = App.openDocument(os.path.join(ROOT, "artefactos", "generador", "casa_base.FCStd"))
    Gui.activateWorkbench("RedAguaWorkbench")
    pump(1500)
    from redaire.gui import floors
    dxf = os.path.join(OUT, "casa_inventada.dxf")
    with open(dxf, "w", encoding="utf-8") as fh:
        fh.write(ps.casa_grande())
    floors.floors(doc)[0].ArchivoDXF = dxf               # la casa se guardó con la ruta de quien la hizo
    from redagua.gui import fancoil, generador, suelo, suelo_auto, suelo_piezas
    dicho = []
    QtWidgets.QMessageBox.information = staticmethod(lambda *a, **k: dicho.append(a[2]))
    check("RedAgua_Fancoils" in Gui.listCommands(), "botón «Fancoils para refrescar»")
    for o in suelo.de_tipo(doc, generador.Generador):
        doc.removeObject(o.Name)
    Gui.runCommand("RedAgua_Fancoils")
    check(dicho and "Primero coloca la bomba de calor" in dicho[-1], "sin bomba de calor, dice que falta")
    m = generador.crear(doc, (21900.0, 6499.6, 0.0), (-1.0, 0.0), (22650.0, 5200.0, 0.0), (1.0, 0.0))
    vs = suelo_piezas.poner_al_dia(doc)
    antes = {o.Codigo for o in suelo.de_tipo(doc, suelo_piezas.Pieza)}

    def piezas(de="CF1"):
        return {o.Codigo: o for o in suelo.de_tipo(doc, suelo_piezas.Pieza) if o.Colector == de}
    # el cuadro
    ruta = os.path.join(OUT, "cargas_verano.csv")
    with open(ruta, "w", encoding="utf-8") as fh:
        fh.write(ps.CARGAS_VERANO)
    c = fancoil.Cuadro(doc, m, vs, Gui.getMainWindow())
    c.hacer()
    check("No hay ninguna sala" in c.texto.text(), "sin cargas no hace nada y lo dice")
    c.cargar(ruta)
    check(sum(s["lleva"] for s in c.salas) == 8 and c.sim.value() == 7457, "lee las ocho salas y la carga simultánea")
    c.show()
    pump(400)
    c.grab().save(os.path.join(OUT, "cuadro.png"))
    t0 = time.time()
    c.hacer()
    LOG.append(f"   calcular y dibujar: {time.time() - t0:.1f} s\n   " + dicho[-1].replace("\n", "\n   "))
    o = fancoil.de_maquina(doc, m)
    pz = piezas()
    check(len(pz) > 200 and all(p.Shape.isValid() and p.Shape.Solids for p in pz.values() if not p.Shape.isNull()) and not [k for k, p in pz.items() if p.Shape.isNull()], f"{len(pz)} piezas, con su código y su forma válida")
    check(sum(k.startswith("FC") for k in pz) == 8, "ocho fancoils")
    falta = antes - {p.Codigo for p in suelo.de_tipo(doc, suelo_piezas.Pieza)}
    check(not {k for k in falta if not k.startswith(("TG1", "AI1", "CD1", "AD1"))}, f"lo del suelo y la bomba de calor sigue {sorted(falta)[:5]}")
    # nada se pisa: tubos y desagües entre ellos, con los de la bomba de calor y con las máquinas
    todo = {**piezas("BC1"), **pz}
    clase = {k: p.Tipo.split("|")[0] for k, p in todo.items()}

    def vecinos(k):
        """Códigos a los que está unido, y las tes de sus extremos."""
        return {x.split("Conectado a ")[1].rsplit(".", 1)[0] for x in todo[k].Puertos if "Conectado a " in x} | {k}
    mios = [k for k in pz if clase[k] in ("tuberia", "desague", "fancoil", "cable", "mando")]
    otros = [k for k in todo if clase[k] in ("tuberia", "desague", "fancoil", "cable", "mando", "bomba", "interior", "vaso", "llenado", "llave", "anticongelante", "retencion", "reductora", "diferencial", "circulador")]
    malos = []
    for a in mios:
        for b in otros:
            if b == a or (b in pz and b < a and b in mios) or vecinos(a) & vecinos(b) or clase[a] == "cable" == clase[b]:
                continue
            if todo[a].Shape.BoundBox.intersect(todo[b].Shape.BoundBox):
                v = todo[a].Shape.common(todo[b].Shape).Volume
                if v > 500:
                    malos.append((a, b, round(v)))
    check(not malos, f"tubos, desagües y fancoils no se pisan {malos}")
    ais = [k for k in todo if clase[k] == "aislante"]
    tramo = {k: next(d.split(": ")[1] for d in todo[k].Datos if d.startswith("Tramo:")) for k in ais}
    roces = []
    for a in ais:
        for b in ais + [k for k in otros if clase[k] in ("tuberia", "interior", "fancoil")]:
            tb = tramo.get(b, b)
            if a not in pz or b == a or (b in pz and b in ais and b < a) or tramo[a] == tb or vecinos(tramo[a]) & vecinos(tb):
                continue
            if todo[a].Shape.BoundBox.intersect(todo[b].Shape.BoundBox):
                v = todo[a].Shape.common(todo[b].Shape).Volume
                if v > 1000 and not (a in ("AIF1.I01", "AIF1.R01") and b[:7] in ("AI1.I01", "AI1.I02")):        # junto a la unidad interior no caben: lo dice un aviso
                    roces.append((a, b, round(v)))
    check(not roces, f"ni el aislamiento con lo demás {roces}")
    g = doc.getObject("RedAgua_Grupo_" + o.Name)
    check(g is not None and g.Label == "CF1 · fancoils para refrescar" and len(g.Group) == len(pz), "en su grupo")
    # entrega
    t0 = time.time()
    rutas = suelo_auto.entregar(doc, OUT, {"obra": "Vivienda inventada"})
    LOG.append(f"   entregar: {time.time() - t0:.1f} s")
    for n in ("fancoils_planta_1.pdf", "esquema_de_fancoils_planta_1.pdf", "fancoils_planta_1.csv", "red_fancoils_planta_1.csv", "puertos_fancoils_planta_1.csv", "suelo_radiante_planta_1_sobre_plano.dxf",
              "mediciones.bc3", "memoria_de_calculo.pdf", "suelo_radiante.ifc"):
        r = os.path.join(OUT, n)
        check(r in rutas and os.path.getsize(r) > 100, f"entrega {n}")
    rev = open(os.path.join(OUT, "revision.txt"), encoding="utf-8").read()
    LOG.append("   " + rev.replace("\n", "\n   "))
    check("IFC" not in rev, "el IFC, la medición y la memoria dicen lo mismo")
    bc3 = open(os.path.join(OUT, "mediciones.bc3"), encoding="cp1252").read()
    check("SR3#" in bc3 and "P-FMM15DC-RNE" in bc3, "capítulo de fancoils en el BC3")
    # vistas
    v = Gui.ActiveDocument.ActiveView
    v.setAxisCross(False)
    for p in suelo.de_tipo(doc, suelo_piezas.Pieza):     # sin suelo ni salas delante
        if p.Colector.startswith("C") and p.Colector != "CF1":
            p.ViewObject.Visibility = False
    def rotulos(solo):
        for x in doc.Objects:
            if x.Name.startswith("RedAgua_Rotulo"):
                x.ViewObject.Visibility = x.LabelText[0].startswith(solo)
    v.viewIsometric()
    v.fitAll()
    pump(600)
    rotulos(("FC", "BC", "UI"))
    pump(200)
    v.saveImage(os.path.join(OUT, "casa_3d.png"), 2000, 1300, "White")
    Gui.Selection.clearSelection()
    for k in ("VF1", "TEF1.01", "FC8", "UI1"):
        Gui.Selection.addSelection(todo[k])
    v.setCameraOrientation(App.Rotation(App.Vector(0, 0, 1), -40).multiply(App.Rotation(App.Vector(1, 0, 0), 62)))
    Gui.runCommand("Std_ViewFitSelection")
    Gui.Selection.clearSelection()
    pump(600)
    rotulos("nada")
    pump(200)
    v.saveImage(os.path.join(OUT, "valvula_de_cambio_3d.png"), 2000, 1300, "White")
    doc.saveAs(os.path.join(OUT, "casa_fancoils.FCStd"))
    # cambiar salas, modelo y tabique desde el cuadro
    c = fancoil.Cuadro(doc, m, suelo_piezas.inventarios(doc), Gui.getMainWindow())
    fila = {s["sala"]: i for i, s in enumerate(c.salas)}
    check(c.sim.value() == 7457 and c.tabla.item(fila["Salón"], 2).text() == "2260", "al volver a abrirlo, está lo que se puso")
    for s in ("Despacho", "Cocina"):
        c.tabla.item(fila[s], 0).setCheckState(QtCore.Qt.Unchecked)
    c.tabla.cellWidget(fila["Dormitorio 3"], 5).setCurrentText("P-FMM15")
    c.tabla.cellWidget(fila["Dormitorio 3"], 6).setCurrentText("Junto a Dormitorio 2")
    c.hacer()
    pz = piezas()
    check(sum(k.startswith("FC") for k in pz) == 6 and "P-FMM15" in " ".join(pz["FC3"].Datos) and "no tiene un desagüe" in " ".join(o.Avisos), "quitar dos salas, cambiar un modelo y su tabique")
    check(not suelo.exportar_ifc(doc, os.path.join(OUT, "otra_vez.ifc"))["fallos"], "y el IFC sigue cuadrando")
    os.remove(os.path.join(OUT, "otra_vez.ifc"))
    o.TemperaturaSala = 24.0
    doc.recompute()
    pump(3000)
    check("24 °C" in " ".join(o.Avisos), "cambiar una hipótesis en sus propiedades lo recalcula")
    # mover la bomba de calor no pierde los fancoils; quitarlos deja todo como antes
    for i in range(c.tabla.rowCount()):
        c.tabla.item(i, 0).setCheckState(QtCore.Qt.Unchecked)
    c.hacer()
    check(not piezas() and {p.Codigo for p in suelo.de_tipo(doc, suelo_piezas.Pieza)} == antes, "sin salas marcadas se quitan, y lo demás queda como antes")


os.makedirs(OUT, exist_ok=True)
try:
    run()
except Exception:
    FAIL.append(traceback.format_exc())
with open(os.path.join(ROOT, "fancoil_real_result.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + ["RESULTADO: " + ("TODO OK" if not FAIL else "HAY FALLOS")]) + "\n")
os._exit(0 if not FAIL else 1)
