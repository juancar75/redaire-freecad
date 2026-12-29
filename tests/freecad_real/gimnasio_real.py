# SPDX-License-Identifier: GPL-3.0-or-later
"""Gimnasio inventado de principio a fin: sala de cardio y vestuario con un recuperador S&P y un fancoil.

Con FreeCAD real y pantalla: ``xvfb-run -a freecad tests/freecad_real/gimnasio_real.py`` (deja ``gimnasio_real.txt`` y las
vistas en ``artefactos/``). ``montar`` lo usa también ``tests/test_gimnasio_gui.py`` con el FreeCAD simulado."""
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "artefactos")
Z = 3200.0
CARDIO = [(0, 0), (14000, 0), (14000, 9000), (0, 9000)]
VESTUARIO = [(14200, 0), (20000, 0), (20000, 9000), (14200, 9000)]


def montar(doc):
    """Dibuja las salas, los equipos, los conductos y las rejillas. Devuelve (cardio, vestuario, recuperador)."""
    import FreeCAD as App
    import Part
    from redaire.gui import ambientes, clima_local, objects
    V = App.Vector
    ambientes.set_current(doc, "clima_gimnasio")
    cardio, vest = clima_local.make_local(CARDIO, None, doc), clima_local.make_local(VESTUARIO, None, doc)
    cardio.Label, vest.Label = "Sala A", "Sala B"
    cardio.Sala, cardio.Personas, cardio.CaudalCarga = "Cardio (cintas, elípticas, bicis)", 14, 1200.0
    cardio.Transferencia, vest.Transferencia = -120.0, 120.0
    vest.Sala, vest.Personas = "Vestuario", 8
    rec = objects.make_recovery(V(-2500, 4500, Z), doc)
    rec.Label, rec.Familia, rec.VersionBocas = "REC-01", "S&P CADB/T-HE-D PRO-REG", "LH"
    rec.Modelo = "CADB-HE-D 21"
    pt = {k: p.tip for k, p in objects.recovery_ports(rec).items()}

    def linea(system, *pts):
        for a, b in zip(pts, pts[1:]):
            o = doc.addObject("Part::Feature", system)
            o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
            objects.tag_line(o, system)

    def rejilla(system, p, kind, model, label):
        t = objects.make_terminal(V(*p), 300.0, doc, kind=kind)
        t.Modelo, t.Label = model, label

    # ventilación: impulsión por la pared de arriba y retorno por la de abajo, con las rejillas hacia dentro
    for system, y, s, model, n in (("impulsion", 8600.0, -1, "KOOLAIR 20-DH", "I"), ("retorno", 400.0, 1, "KOOLAIR 20-45-H", "R")):
        x0, y0, _ = pt[system]
        xs = (3000.0, 7000.0, 11000.0, 17000.0)
        linea(system, pt[system], (x0 + 700, y0, Z), (x0 + 700, y, Z), *((x, y, Z) for x in xs), (18500.0, y, Z))
        for i, x in enumerate(xs + (18500.0,)):
            linea(system, (x, y, Z), (x, y + s * 400, Z))
            rejilla(system, (x, y + s * 400, Z), "rejilla", model, f"{n}{i + 1}")
    for system, label in (("admision", "TOMA"), ("expulsion", "EXP")):
        x0, y0, _ = pt[system]
        linea(system, pt[system], (x0 - 2500, y0, Z))
        rejilla(system, (x0 - 2500, y0, Z), "toma exterior", "KOOLAIR 210-TA", label)
    # clima centrado: fancoil y tres difusores en la cara de abajo
    objects.make_fancoil(V(3000, 4500, Z), doc)
    xs = (5000.0, 7500.0, 10000.0)
    linea("impulsion", (3000.0, 4500.0, Z), *((x, 4500.0, Z) for x in xs))
    for i, x in enumerate(xs):
        linea("impulsion", (x, 4500.0, Z), (x, 4500.0, Z - 600))
        rejilla("impulsion", (x, 4500.0, Z - 600), "rejilla", "KOOLAIR 20-DH", f"D{i + 1}")
    doc.recompute()
    return cardio, vest, rec


def main():
    """Monta el gimnasio en FreeCAD real, lo comprueba y saca las vistas."""
    log, fail = [], []

    def check(ok, msg):
        log.append(("OK " if ok else "FALLO ") + msg)
        if not ok:
            fail.append(msg)
    try:
        import FreeCAD as App
        import FreeCADGui as Gui
        from PySide import QtWidgets
        from redaire.gui import gimnasio, objects
        import webbrowser
        webbrowser.open = lambda *a, **k: True
        os.makedirs(OUT, exist_ok=True)
        if App.GuiUp and "RedAire" not in " ".join(Gui.listCommands()):
            from redaire.gui import commands
            commands.register()
        doc = App.newDocument("Gimnasio")
        cardio, _vest, rec = montar(doc)
        checks = gimnasio.run_check(doc)
        for t, items in checks:
            log.append(f"  {t}: {gimnasio.estado(items)}")
            log += [f"    {s}: {q}: {d}" for q, s, d, _f in items]
        with open(os.path.join(OUT, "gimnasio.html"), "w", encoding="utf-8") as fh:
            fh.write(gimnasio.report_html(checks))
        nets = [n for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"]
        check(len(nets) == 5, f"cinco redes: {[(n.Label, n.Estado[:30]) for n in nets]}")
        check(all(not n.Shape.isNull() and n.Shape.isValid() and n.Shape.Solids for n in nets), "geometría válida en todas las redes")
        check(rec.Shape.isValid() and len(rec.Shape.Solids) == 5, "recuperador con sus cuatro bocas")
        d = {q: s for t, i in checks for q, s, _d, _f in i if t.startswith("Sala A")}
        check(d.get("Aire exterior") == "CUMPLE" and d.get("Equilibrio de aire") == "CUMPLE", f"sala de cardio: {d}")
        check(d.get("Conductos de ventilación pegados a la pared") == "CUMPLE", "conductos pegados a la pared")
        regs = [r for n in nets for r in objects.RESULTS[n.Name][1].registros]
        log.append(f"  registros: {len(regs)}")
        n0 = len(doc.Objects)
        doc.saveAs(os.path.join(OUT, "gimnasio.FCStd"))
        App.closeDocument(doc.Name)
        doc = App.openDocument(os.path.join(OUT, "gimnasio.FCStd"))
        r2 = next(o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Recovery")
        l2 = next(o for o in doc.Objects if o.Label == "Sala A")
        check(len(doc.Objects) == n0 and r2.VersionBocas == "LH" and l2.Sala.startswith("Cardio"), "se guarda y se reabre igual")
        if App.GuiUp:
            v = Gui.getDocument(doc.Name).ActiveView
            for name, how in (("planta", v.viewTop), ("iso", v.viewIsometric)):
                how()
                v.fitAll()
                for _ in range(20):
                    QtWidgets.QApplication.processEvents()
                v.saveImage(os.path.join(OUT, f"gimnasio_{name}.png"), 1800, 1000, "White")
    except Exception:
        fail.append("excepción:\n" + traceback.format_exc())
        log.append(fail[-1])
    with open(os.path.join(ROOT, "gimnasio_real.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(log + ["RESULTADO: " + ("TODO OK" if not fail else f"FALLOS {len(fail)}")]) + "\n")
    os._exit(0)


if __name__ in ("__main__", "gimnasio_real") and "pytest" not in sys.modules:
    main()
