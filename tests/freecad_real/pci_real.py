# SPDX-License-Identifier: GPL-3.0-or-later
"""PCI con BIE en FreeCAD real, sobre un garaje inventado de dos sótanos: sector, salidas, BIE, mover, tubería, datos y cálculo. Deja imágenes en
artefactos/pci/. Las tablas de la UNE 23500 de esta prueba son inventadas (tests/pci_ayuda.py).

    xvfb-run -a -s "-screen 0 2200x1400x24" freecad tests/freecad_real/pci_real.py        → pci_real_result.txt
"""
import json
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
OUT = os.path.join(ROOT, "artefactos", "pci")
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
    from pci_ayuda import INVENTADAS
    from PySide import QtWidgets
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    import redagua
    from redagua.core import pci_normas as N
    from redaire.gui import bancos, floors
    une = os.path.join(OUT, "une_inventada.json")
    with open(une, "w", encoding="utf-8") as fh:
        json.dump(INVENTADAS, fh)
    N.rutas_tablas = lambda: [une]
    mw = Gui.getMainWindow()
    mw.showMaximized()
    doc = App.newDocument("Garaje")
    bancos.poner_ambiente(redagua, "pci", doc)
    Gui.activateWorkbench("RedAguaWorkbench")
    pump(1500)
    from redagua.gui import pci, pci_tools
    from redagua.gui.suelo import de_tipo
    dicho = []
    QtWidgets.QMessageBox.information = staticmethod(lambda *a, **k: dicho.append(a[2]))
    botones = ["RedAgua_PciSector", "RedAgua_Bie", "RedAgua_PciRed", "RedAgua_PciPaso", "RedAgua_PciGrupo", "RedAgua_PciCalcular"]
    check(all(b in Gui.listCommands() for b in botones), "los seis botones")
    for b in botones:
        Gui.runCommand(b)
    check(len(dicho) == 6 and all("Primero" in d for d in dicho), f"sin nada hecho, cada botón dice qué falta: {dicho}")
    dxf = os.path.join(OUT, "garaje_inventado.dxf")
    with open(dxf, "w", encoding="utf-8") as fh:
        fh.write(ps.garaje_bie())
    plantas = []
    for n, z in (("Sótano 1", -3200.0), ("Sótano 2", -6400.0)):
        f = floors.make_floor(doc, n)
        f.Cota = z
        floors.load_plan(f, dxf)
        floors.ensure_libre(f)
        f.AlturaLibre = 2900
        plantas.append(f)
    doc.recompute()
    Gui.activeDocument().activeView().viewTop()

    def foto(n, iso=False):
        v = Gui.activeDocument().activeView()
        v.viewIsometric() if iso else v.viewTop()
        v.fitAll()
        pump(400)
        v.saveImage(os.path.join(OUT, n), 1800, 1200, "White")
    # 1. sector, salidas y propuesta
    for f in plantas:
        floors.activate(f)
        h = pci_tools.SectorTool(doc, f)
        pump(150)
        h.clic((-9000.0, -9000.0))
        check(not h.recintos, f"{f.Label}: un clic fuera no vale")
        h.clic((12000.0, 20000.0))
        check(len(h.recintos) == 1 and len(h.recintos[0]["huecos"]) >= 15, f"{f.Label}: contorno con el núcleo y los pilares ({len(h.recintos and h.recintos[0]['huecos'])} huecos)")
        check(len(h.dudosas) == 3 and not h.salidas and not h.b_todas.isEnabled(), f"{f.Label}: tres puertas propuestas y ninguna dada por salida ({h.dudosas})")
        if f is plantas[0]:
            foto("1_salidas.png")
        for p in list(h.dudosas):
            h.clic(p)
        check(len(h.salidas) == 3 and h.b_todas.isEnabled(), f"{f.Label}: las tres confirmadas")
        h.proponer()
        pump(150)
    h = pci_tools.SectorTool(doc, plantas[1])
    h.a_mano()
    for p in ((0.0, 0.0), (60000.0, 0.0), (60000.0, 40000.0), (0.0, 40000.0), (100.0, 100.0)):
        h.clic(p)
    check(len(h.recintos) == 1 and len(h.recintos[0]["contorno"]) == 4 and not h.mano and len(h.dudosas) == 2, "contorno marcado a mano, con sus puertas")
    h.cerrar()
    secs = de_tipo(doc, pci.Sector)
    check(len(secs) == 2 and all(3 <= len(s.Bies) <= 5 for s in secs), f"BIE propuestas: {[len(s.Bies) for s in secs]}")
    check(all(not any(N.NO_CUMPLE in c for c in s.Comprobaciones) for s in secs), f"la propuesta cumple: {[c for s in secs for c in s.Comprobaciones]}")
    check(secs[0].Bies[0].Codigo == "BIE-S1.01" and len({b.Codigo for b in de_tipo(doc, pci.Bie)}) == len(de_tipo(doc, pci.Bie)), "códigos únicos por planta")
    check(all(o.BancoRed == "RedAgua" for o in de_tipo(doc, pci.Bie) + secs), "son de RedAgua")
    foto("2_propuesta.png")
    # 2. mover, quitar y deshacer
    floors.activate(plantas[0])
    h = pci_tools.BieTool(doc, plantas[0])
    b = secs[0].Bies[0]
    antes = tuple(b.Posicion)
    h.clic(pci.delante(b))
    check(h.bie is b, "elige la BIE pinchada")
    h.clic((8000.0, 39000.0))
    check(abs(b.Posicion.y - 40000) < 1 and b.Sentido.y < -.9 and h.bie is None, f"movida a la pared de enfrente: {tuple(b.Posicion)}")
    check(any(N.NO_CUMPLE in c for c in secs[0].Comprobaciones), "y dice lo que deja de cumplir")
    foto("3_mal_puesta.png")
    doc.undo()
    doc.recompute()
    check(tuple(b.Posicion) == antes and not any(N.NO_CUMPLE in c for c in secs[0].Comprobaciones), "deshacer la devuelve a su sitio")
    n = len(secs[0].Bies)
    h.clic((45000.0, 39500.0))
    check(len(secs[0].Bies) == n + 1, "un clic en la pared añade otra")
    h.clic((11000.0, 15000.0))
    check(h.pie is not None and len(secs[0].Bies) == n + 1, "lejos de las paredes, pide hacia dónde mira")
    h.clic((11000.0, 19000.0))
    suelta = secs[0].Bies[-1]
    check(len(secs[0].Bies) == n + 2 and abs(suelta.Posicion.y - 15000) < 1 and suelta.Sentido.y > .99, "y la pone justo ahí, mirando al segundo clic")
    h.clic(pci.delante(suelta))
    h.quitar()
    check(len(secs[0].Bies) == n + 1, "se quita")
    h.clic(pci.delante(secs[0].Bies[-1]))
    h.quitar()
    check(len(secs[0].Bies) == n, "y se quita con su botón")
    h.cerrar()
    # 3. cuarto de bombas y tubería
    h = pci_tools.RedTool(doc, plantas[0])
    h.clic((34000.0, 17000.0))
    check(not h.b_traza.isEnabled() and "Sótano 2" in h.paso.text(), "con dos plantas, pregunta por dónde baja")
    h.clic((33000.0, 23000.0))
    h.trazar()
    pump(200)
    red = de_tipo(doc, pci.Tuberia)[0]
    check(bool(red.Trazado) and len(red.Shape.Solids) > 20 and red.Shape.isValid(), f"tubería trazada; avisos: {list(red.Avisos)}")
    L0 = sum(t.largo for t in pci.red_de(red).tramos)
    h = pci_tools.PasoTool(doc, plantas[0])
    h.clic((40000.0, 27000.0))
    h.cerrar()
    check(not [a for a in red.Avisos if "punto de paso" in a] and any(abs(p[0] - 40000) < 1 for t in pci.red_de(red).tramos for p in t.pts), f"la tubería pasa por el punto pedido: {list(red.Avisos)}")
    red.Pasos = []
    doc.recompute()
    check(abs(sum(t.largo for t in pci.red_de(red).tramos) - L0) < .01, "y sin él, vuelve")
    # 4 y 5. cálculo sin datos, datos y cálculo completo
    k = pci.calcular(doc)
    check(k.r is not None and k.modelo.startswith("EBARA") and k.veredicto == N.PENDIENTE, f"sin datos del cuarto: {k.veredicto} con {k.modelo}")
    g = de_tipo(doc, pci.Grupo)[0]
    d = pci_tools.Datos(g, mw)
    d.w["toma_dn"].setText("70")
    d.guardar()
    check("DN70" in d.mal.text(), "un diámetro que no existe no se guarda")
    for c, v in {"eje_m": "0,5", "impulsion_dn": "65", "impulsion_leq_m": "5", "npshr_nominal_m": "2", "npshr_140_m": "3", "dep_superficie_m2": "8", "dep_nivel_m": "2", "toma_dn": "65",
                 "llenado_lmin": "20", "asp_dn": "65", "asp_longitud_m": "3", "asp_codos": "1", "asp_valvulas": "1", "altitud_m": "650", "temperatura_c": "20"}.items():
        d.w[c].setText(v)
    for c in ("toma_recta", "placa", "llenado_auto", "en_carga"):
        d.w[c].setCurrentIndex(1)
    d.guardar()
    check("calcular otra vez" in red.Estado, "al cambiar los datos, avisa de que hay que recalcular")
    k = pci.calcular(doc)
    check(k.veredicto == N.CUMPLE, f"completo: {k.veredicto} con {k.modelo}: {[c.fila() for c in k.lineas if c.veredicto != N.CUMPLE]}")
    check(all("bar" in b.Resultado for b in red.Bies) and len(k.probados) == 7, "resultado en cada BIE y bombas probadas")
    w = pci_tools.Ventana(k, mw)
    w.show()
    pump(300)
    w.grab().save(os.path.join(OUT, "5_calculo.png"))
    w.close()
    pci_tools.escribe_csv(k, os.path.join(OUT, "calculo.csv"))
    foto("4_red.png", True)
    # bomba demasiado alta: dice qué cambiar
    g.Modelo = "EBARA EVMS 15-9"
    k = pci.calcular(doc)
    check(k.veredicto == N.NO_CUMPLE and "en lugar de" in k.cambios[0], f"si falla, dice qué cambiar: {k.cambios}")
    g.Modelo = pci.AUTO
    # mover una BIE rehace la tubería
    t0 = red.Trazado
    pci.calcular(doc)
    red.Bies[0].Posicion.x += 0
    red.Bies[0].Altura = 1400
    doc.recompute()
    check(red.Trazado != t0 and "calcular otra vez" in red.Estado, "al mover una BIE, la tubería se rehace y pide calcular")
    # guardar y abrir
    ruta = os.path.join(OUT, "garaje.FCStd")
    doc.saveAs(ruta)
    App.closeDocument(doc.Name)
    doc = App.openDocument(ruta)
    pump(500)
    k = pci.calcular(doc)
    check(k.r is not None and not doc.findObjects("Part::Feature", "RedAgua_PciMarcas"), "se guarda, se abre y calcula; sin dibujos provisionales")
    # sectores de incendio ya hechos: se ofrecen en vez de pinchar; y el paso de la tubería por una pared de sector
    from redaire.gui import fire_tool, sectores_tool
    planta = next(f for f in floors.floors(doc) if f.Label == "Sótano 1")
    z = doc.addObject("Part::FeaturePython", "RedAire_FireZone")
    sectores_tool.FireZone(z)
    z.Label, z.Planta, z.Clase, z.Uso, z.Confirmado = "S-1 Aparcamiento", planta.Label, "sector", "Aparcamiento", True
    z.Recintos = json.dumps([{"contorno": [[0, 0], [60000, 0], [60000, 40000], [0, 40000]], "huecos": [], "z": -3200, "nombre": "Garaje"}])
    h = pci_tools.SectorTool(doc, planta)
    check(h.cual.count() == 1 and "sin confirmar" not in h.cual.itemText(0), "ofrece el sector de incendio hecho")
    h.usar_zona()
    check(len(h.recintos) == 1 and len(h.dudosas) == 2 and h.zona.startswith("S-1") and "OJO" not in h.paso.text(), "y usa su contorno, con sus puertas")
    h.cerrar()
    doc.removeObject(z.Name)
    notas = fire_tool.pipe_notes(doc, [("pared", [(20000.0, 0.0), (20000.0, 40000.0)], -3200.0, -300.0, "EI 120")], [])
    check(any("BIE T" in x or "50 cm²" in x for x in notas), f"el paso de la tubería por un sector sale en los avisos: {notas}")
    # plano conjunto con la arquitectura en gris
    from redaire.gui import conjunto
    rec = conjunto.recoge(doc)
    check(len(rec[0]) == 2 and not rec[1] and all({"RedAgua:pci_tubo", "RedAgua:pci_bie"} <= {x.clave for x in t} for t in rec[0].values())
          and sum(x.clave == "RedAgua:pci_grupo" for t in rec[0].values() for x in t) == 1, f"plano conjunto: {[[x.clave for x in t] for t in rec[0].values()]} {rec[1]}")
    check(len(conjunto.exporta(doc, OUT, recogido=rec)[0]) == 4, "DXF y PDF de las dos plantas")


def main():
    os.makedirs(OUT, exist_ok=True)
    try:
        run()
    except Exception:
        FAIL.append("EXCEPCIÓN " + traceback.format_exc())
    with open(os.path.join(ROOT, "pci_real_result.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + ["RESULTADO: " + ("TODO OK" if not FAIL else f"{len(FAIL)} fallo(s)")]) + "\n")
    os._exit(0)


from PySide import QtCore  # noqa: E402

QtCore.QTimer.singleShot(1500, main)
