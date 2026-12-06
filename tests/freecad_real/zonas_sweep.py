# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente «Ventilación de zonas comunes» con la interfaz REAL de FreeCAD (sin pantalla).

    LANG=C.UTF-8 xvfb-run -a freecad tests/freecad_real/zonas_sweep.py

Monta un edificio (sótano, baja y dos plantas), un local de cada tipo con sus datos, rejillas V60 / 25-H-MI,
una vertical hasta cubierta y el informe; lo guarda y lo vuelve a abrir. Después pulsa cada botón de la barra
del ambiente cancelando y aceptando (como gui_sweep.py). Resultado en zonas_sweep_result.txt.
"""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["REDAIRE_SWEEP_LIB"] = "1"
import gui_sweep as gs  # noqa: E402

ROOT = gs.ROOT
OUTF = os.path.join(ROOT, "zonas_sweep_result.txt")
gs.OUTF = OUTF
LOG = gs.LOG
FAIL = gs.FAIL


def check(ok, msg):
    (LOG if ok else FAIL).append(("OK " if ok else "") + msg)


def build(path):
    import FreeCAD as App
    import Part
    from redaire.core import locales as L, plantas
    from redaire.gui import ambientes, floor_wizard, floors, objects, riser_tool, zonas
    doc = App.newDocument("ZonasComunes")
    ambientes.apply(doc, "zonas_comunes")
    floor_wizard.apply_plan(doc, plantas.plan(1, 2, baja=True, libre=2700.0))
    fls = floors.floors(doc)
    sot = fls[0]
    kinds = [("basuras", {"VentilacionNatural": False}), ("trasteros", {}), ("ct", {"PotenciaTrafoKVA": 630.0,
             "Compania": "i-DE", "VentilacionNatural": True}), ("cgbt", {"CalorW": 800.0}), ("contadores", {}),
             ("riti", {}), ("bombas", {"CalorW": 3000.0}), ("grupo", {"AireFabricante": 9000.0,
             "AireCombustion": 600.0}), ("reuniones", {"Personas": 20}), ("gimnasio", {}),
             ("presion_af", {"PotenciaKW": 11.0}), ("acs", {"PotenciaKW": 120.0, "CalorW": 1500.0})]
    rows = {}
    for i, (k, extra) in enumerate(kinds):
        x0 = (i % 4) * 6000
        y0 = (i // 4) * 5000
        r = zonas.make_room([(x0, y0), (x0 + 4000, y0), (x0 + 4000, y0 + 3000), (x0, y0 + 3000)], sot, doc, k)
        rows[r.Name] = dict({"Altura": 2.7}, **extra)
    zonas.apply_rows(doc, rows)
    rs = zonas.rooms(doc)
    check(len(rs) == len(kinds), f"{len(rs)} locales de {len(L.TYPES) - 1} tipos")
    for r in rs:
        nd = L.requirement(zonas.room_data(r))
        LOG.append(f"  {r.Label} {zonas.kind_of(r)}: {nd.how or '; '.join(nd.notes)[:80]}")
    ct = next(r for r in rs if zonas.kind_of(r) == "ct")
    check(ct.RejillaCTNatural > 0, f"CT natural: {ct.RejillaCTNatural} m² por rejilla")
    # rejillas en el muro: V60 en el CT y 25-H-MI en el basuras (fachada)
    objects.begin(doc, "rejillas")
    room, made, _e = zonas.make_v60_pair(doc, 12000 + 3950, 1500, [])
    check(room is ct and len(made) == 2, "V60 inferior y superior en el CT")
    bas = next(r for r in rs if zonas.kind_of(r) == "basuras")
    bas.VentilacionNatural = True
    room, made, _e = zonas.make_v60_pair(doc, 50, 1500, [], model=L.H25MI)
    check(room is bas and all(o.ModeloRejilla == L.H25MI and o.Medida for o in made), "25-H-MI en el basuras")
    objects.end(doc)
    # conducto en el sótano y vertical hasta cubierta
    z = float(sot.Cota) + float(sot.AlturaInstalacion)
    ln = doc.addObject("Part::Feature", "Linea")
    ln.Shape = Part.LineSegment(App.Vector(6000, 4000, z), App.Vector(9000, 4000, z)).toShape()
    objects.tag_line(ln, "extraccion")
    o, p, txt = riser_tool.make_roof(doc, sot, float(sot.AlturaInstalacion), (9000, 4000))
    check(len(p.slabs) == 4 and o.Forjados.endswith("Cubierta"), "vertical: " + txt[:120])
    doc.recompute()
    checks = zonas.check_all(doc)
    rep = zonas.report_html(doc, checks, os.path.join(ROOT, "artefactos", "zonas_comunes_CTE.html"))
    txt = open(rep, encoding="utf-8").read()
    check("Verticales hasta cubierta" in txt and "IDA 2" in txt, "informe con verticales y criterio RITE")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    d2 = App.openDocument(path)
    rs2 = zonas.rooms(d2)
    check(len(rs2) == len(kinds) and all(hasattr(r, "Personas") for r in rs2), "guardado y reabierto")
    App.closeDocument(d2.Name)


def sweep(path):
    import tempfile
    import FreeCAD as App
    import FreeCADGui as Gui
    from redaire.gui import commands, toolbars
    names = [n for n in toolbars.visible_commands("aire", "zonas_comunes") if n in commands.COMMANDS
             and n not in gs.SKIP]
    tmp = tempfile.mkdtemp(prefix="redaire_zonas_")
    n_press = 0
    for accept in (False, True):
        gs.patch_dialogs(accept, tmp)
        for name in names:
            gs.close_all()
            doc = App.openDocument(path)
            Gui.ActiveDocument.ActiveView.viewTop()
            gs.CURRENT[0] = f"{name} [{'aceptar' if accept else 'cancelar'}]"
            cmd = commands.COMMANDS[name]
            try:
                if not cmd.IsActive():
                    continue
                cmd.Activated()
                n_press += 1
                gs.pump(40)
                if hasattr(Gui.Control, "activeDialog") and Gui.Control.activeDialog():
                    Gui.Control.closeDialog()
                    gs.pump(20)
                doc = App.ActiveDocument or doc
                doc.recompute()
                bad = [o.Name for o in doc.Objects if "Invalid" in o.State and "RedAire" in str(getattr(o, "Proxy", ""))]
                if bad:
                    FAIL.append(f"{gs.CURRENT[0]}: objetos con error: {bad[:5]}")
            except Exception as e:   # noqa: BLE001
                tb = traceback.extract_tb(e.__traceback__)
                where = "; ".join(f"{os.path.basename(f.filename)}:{f.lineno}" for f in tb[-3:])
                FAIL.append(f"{gs.CURRENT[0]}: {type(e).__name__}: {e} ({where})")
    gs.close_all()
    LOG.append(f"{n_press} pulsaciones en {len(names)} botones del ambiente")


def run():
    import FreeCADGui as Gui
    sys.excepthook = gs._hook
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    Gui.activateWorkbench("RedAireWorkbench")
    gs.pump(200)
    os.makedirs(os.path.join(ROOT, "artefactos"), exist_ok=True)
    path = os.path.join(ROOT, "artefactos", "zonas_comunes.FCStd")
    build(path)
    sweep(path)


try:
    run()
except Exception:
    FAIL.append("excepción:\n" + traceback.format_exc())
with open(OUTF, "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + ["RESULTADO: " + ("TODO OK" if not FAIL else f"FALLOS {len(FAIL)}")]))
    fh.write("\n")
os._exit(0)
