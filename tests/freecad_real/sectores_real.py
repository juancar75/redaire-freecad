# SPDX-License-Identifier: GPL-3.0-or-later
"""Sectores de incendio con FreeCAD de verdad, sobre un sótano inventado: lee el DXF, abre el cuadro, crea las zonas, exporta DXF e
IFC y cruza un conducto.

``xvfb-run -a freecad tests/freecad_real/sectores_real.py`` (deja ``sectores_real_result.txt`` y las imágenes en ``artefactos/``)."""
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
OUT = os.path.join(ROOT, "artefactos")


def main():
    """Recorrido entero; apunta OK o FALLO de cada cosa."""
    log, fail = [], []

    def check(ok, msg):
        log.append(("OK " if ok else "FALLO ") + msg)
        if not ok:
            fail.append(msg)
    try:
        import FreeCAD as App
        import FreeCADGui as Gui
        from PySide import QtWidgets
        import planos_sinteticos as P
        from redaire.gui import ambientes, bim, commands, fire_tool, floors, objects, plan_extras
        from redaire.gui import sectores_tool as T
        os.makedirs(OUT, exist_ok=True)
        if "RedAire_FireSectors" not in Gui.listCommands():
            commands.register()
        doc = App.newDocument("Sectores")
        ambientes.set_current(doc, "garaje")
        fs = []
        for n, cota in (("Sótano 1", -3000.0), ("Sótano 2", -6000.0)):
            f = floors.make_floor(doc, n, cota)
            ruta = os.path.join(OUT, f"{n}.dxf".replace(" ", "_").replace("ó", "o"))
            with open(ruta, "w", encoding="utf-8") as fh:
                fh.write(P.sotano_sectores())
            floors.load_plan(f, ruta, "mm")
            floors.ensure_libre(f)
            f.AlturaLibre = 2500.0
            fs.append(f)
        doc.recompute()
        for f in fs:
            lec = T.leer(doc, f)
            tmp = T._en_vista(doc, lec)
            c = T.Cuadro(doc, lec, Gui.getMainWindow())
            c.show()
            for w, v in ((c.uso, "vivienda"), (c.sigue, True)):
                w.setCurrentIndex(w.valores.index(v))
            c.evac.setValue(15.0)
            for x in c.filas:
                if x[0].uso == "bombas":
                    x[3].setCurrentIndex(x[3].valores.index((False, 120)))
                elif x[0].uso == "extractores":
                    x[3].setCurrentIndex(x[3].valores.index((True, 0)))
            QtWidgets.QApplication.processEvents()
            if f is fs[0]:
                c.grab().save(os.path.join(OUT, "sectores_cuadro.png"))
            c.close()
            for n in tmp:
                doc.removeObject(n)
            log.append(T.crear(doc, lec))
        zs = T.zonas_de(doc, fs[0])
        g = next(o for o in zs if o.Uso == "Aparcamiento")
        check(len(zs) >= 6 and g.Resistencia == "EI 120", f"{len(zs)} zonas en la planta")
        check(abs(g.Shape.Area / 1e6 - 800.0) < 0.5, f"la cara del garaje mide {g.Shape.Area / 1e6:.1f} m²")
        check(all(o.Shape.isValid() and o.ViewObject.Visibility for o in zs), "caras válidas y a la vista")
        nombres = {o.Name for o in T.zonas_de(doc)}
        doc.undo()
        check(len(T.zonas_de(doc, fs[1])) == 0, "deshacer quita las zonas de una vez")
        doc.redo()
        check({o.Name for o in T.zonas_de(doc)} == nombres, "rehacer las devuelve")
        ruta = os.path.join(OUT, "sectores.FCStd")
        doc.saveAs(ruta)
        App.closeDocument(doc.Name)
        doc = App.openDocument(ruta)
        fs = floors.floors(doc)
        check(len(T.zonas_de(doc)) == len(nombres) and T.recintos(T.zonas_de(doc)[0]), "se guardan y se vuelven a abrir")
        l2 = T.leer(doc, next(f for f in fs if f.Label == "Sótano 1"))
        check(any(z.ei_tecnico == 120 for z in l2.zonas) and l2.datos.uso_principal == "vivienda", "se acuerda de lo elegido")
        # cruce: un conducto del garaje a la sala de bombas
        walls, _s = fire_tool.find_walls(doc, [])
        cs = fire_tool.fire.sin_repetir(fire_tool.fire.crossings(
            [("A", ("r", "a"), (30000, 8000, -1000), (42000, 8000, -1000), "rectangular", 400, 300, "400x300")], walls, []))
        check(len(cs) == 1 and cs[0].rating == "EI 120", f"un conducto a la sala de bombas: {[c.element for c in cs]}")
        # plano y vista
        ex = [e for e in plan_extras.collect(doc) if e.kind == "sector"]
        from redaire.core import dxf_out
        dxf_out.write(os.path.join(OUT, "sectores_plano.dxf"), [], extras=[e for e in ex if -3100 < e.z < -2900])
        check(len(ex) >= 12, f"{len(ex)} zonas en el plano DXF")
        Gui.activateWorkbench("PartWorkbench")
        for o in T.zonas_de(doc, next(f for f in fs if f.Label == "Sótano 2")):
            o.ViewObject.Visibility = False
        v = Gui.activeDocument().activeView()
        v.viewTop()
        v.fitAll()
        v.saveImage(os.path.join(OUT, "sectores_planta.png"), 1600, 1000, "White")
        # IFC
        import ifcopenshell
        import ifcopenshell.util.element as ue
        import ifcopenshell.validate
        bim.make_bim(doc)
        ifc = os.path.join(OUT, "sectores.ifc")
        info = bim.export_ifc(doc, ifc)
        m = ifcopenshell.open(ifc)
        z = m.by_type("IfcSpatialZone")
        check(len(z) == len(nombres) == info["sectores_incendio"], f"{len(z)} IfcSpatialZone")
        check(all(x.PredefinedType == "FIRESAFETY" and x.ReferencedBySystems is not None if hasattr(x, "ReferencedBySystems")
                  else x.PredefinedType == "FIRESAFETY" for x in z), "todas FIRESAFETY")
        ps = {ue.get_psets(x)["RedAire_Calculo"]["Uso"]: ue.get_psets(x)["RedAire_Calculo"] for x in z}
        check(ps["Aparcamiento"]["FireRating"] == "EI 120" and ps["Aparcamiento"]["Estado"].startswith("Propuesta"),
              "el garaje lleva su EI y dice que es una propuesta")
        refs = {r.RelatingStructure.Name: len(r.RelatedElements) for r in m.by_type("IfcRelReferencedInSpatialStructure")}
        check(set(refs) == {"Sótano 1", "Sótano 2"} and sum(refs.values()) == len(z), f"referidas a su planta: {refs}")
        gz = {x.Name: [q for r in x.IsGroupedBy for q in r.RelatedObjects] for x in m.by_type("IfcZone")}
        check(len(gz.get("Sector Aparcamiento", [])) == 2, f"un solo sector de garaje en las dos plantas: {list(gz)}")
        vol = [x for x in z if x.Representation]
        check(len(vol) == len(z), "con su volumen")
        antes = {x.Name + str(ue.get_psets(x)["RedAire_Calculo"]["Planta"]): x.GlobalId for x in z}
        lg = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(m, lg)
        check(not lg.statements, f"IFC válido: {[s['message'][:150] for s in lg.statements[:3]]}")
        bim.make_bim(doc)
        bim.export_ifc(doc, ifc)
        m = ifcopenshell.open(ifc)
        check({x.Name + str(ue.get_psets(x)["RedAire_Calculo"]["Planta"]): x.GlobalId for x in m.by_type("IfcSpatialZone")} == antes,
              "mismos GlobalId al volver a exportar")
        check(objects.proxy_type(T.zonas_de(doc)[0]) == T.TYPE, "tipo del objeto")
    except Exception:
        fail.append("excepción")
        log.append(traceback.format_exc())
    log.append("RESULTADO: " + ("TODO OK" if not fail else f"{len(fail)} FALLOS"))
    with open(os.path.join(ROOT, "sectores_real_result.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(log) + "\n")
    os._exit(1 if fail else 0)


main()
