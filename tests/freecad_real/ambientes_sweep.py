# SPDX-License-Identifier: GPL-3.0-or-later
"""Barras por ambiente con la interfaz REAL de FreeCAD (sin pantalla):

    LANG=C.UTF-8 xvfb-run -a freecad tests/freecad_real/ambientes_sweep.py [ambiente ...]

Para cada ambiente (por defecto climatización de oficinas; ventilación de viviendas aún no se puede elegir): proyecto nuevo con ese
ambiente, comprueba qué barras se ven de verdad en la ventana (las de Pasos y sus equipos; no las generales) y
pulsa cada botón que se ve (barras y menú) cancelando y aceptando, como gui_sweep.py. Resultado en
ambientes_sweep_result.txt.
"""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["REDAIRE_SWEEP_LIB"] = "1"
import gui_sweep as gs  # noqa: E402

ROOT = gs.ROOT
OUTF = os.path.join(ROOT, "ambientes_sweep_result.txt")
gs.OUTF = OUTF
LOG, FAIL = gs.LOG, gs.FAIL


def check(ok, msg):
    (LOG if ok else FAIL).append(("OK " if ok else "") + msg)


def run(ambs):
    import tempfile
    import FreeCAD as App
    import FreeCADGui as Gui
    from PySide import QtWidgets
    from redaire.gui import commands, start, toolbars
    sys.excepthook = gs._hook
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    Gui.activateWorkbench("RedAireWorkbench")
    gs.pump(200)
    tmp = tempfile.mkdtemp(prefix="redaire_amb_")
    gs.patch_dialogs(True, tmp)                     # antes de nada: el cuadro de inicio sale al cerrar documentos
    for amb in ambs:
        gs.close_all()
        gs.patch_dialogs(True, tmp)
        start.start(None, amb)
        gs.pump(1500)
        mw = Gui.getMainWindow()
        shown = sorted(tb.objectName() or tb.windowTitle() for tb in mw.findChildren(QtWidgets.QToolBar)
                       if tb.isVisible() and (tb.objectName() or tb.windowTitle()).startswith("RedAire"))
        want = sorted(toolbars.visible("aire", amb))
        check(shown == want, f"{amb}: barras a la vista {shown}")
        names = [n for n in toolbars.visible_commands("aire", amb) if n in commands.COMMANDS and n not in gs.SKIP]
        n_press = 0
        for accept in ((False, True) if not os.environ.get("REDAIRE_SOLO_BARRAS") else ()):
            gs.patch_dialogs(accept, tmp)
            for name in names:
                gs.close_all()
                doc = start.start(None, amb)
                Gui.ActiveDocument.ActiveView.viewTop()
                gs.CURRENT[0] = f"{amb} {name} [{'aceptar' if accept else 'cancelar'}]"
                try:
                    cmd = commands.COMMANDS[name]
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
                except Exception as e:   # noqa: BLE001
                    tb = traceback.extract_tb(e.__traceback__)
                    where = "; ".join(f"{os.path.basename(f.filename)}:{f.lineno}" for f in tb[-3:])
                    FAIL.append(f"{gs.CURRENT[0]}: {type(e).__name__}: {e} ({where})")
        LOG.append(f"{amb}: {n_press} pulsaciones en {len(names)} botones "
                   f"({len(toolbars.toolbar_commands('aire', amb))} en las barras)")
    gs.close_all()


import faulthandler  # noqa: E402
_FH = open(OUTF + ".pila", "w")
faulthandler.dump_traceback_later(120, repeat=True, file=_FH)
try:
    run([a for a in sys.argv[1:] if not a.endswith(".py")] or ["clima_oficinas"])
except Exception:
    FAIL.append("excepción:\n" + traceback.format_exc())
with open(OUTF, "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + ["RESULTADO: " + ("TODO OK" if not FAIL else f"FALLOS {len(FAIL)}")]))
    fh.write("\n")
os._exit(0)
