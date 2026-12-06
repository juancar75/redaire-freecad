# SPDX-License-Identifier: GPL-3.0-or-later
"""Barrido de todos los botones con la interfaz REAL de FreeCAD (sin pantalla: QT_QPA_PLATFORM=offscreen).

    freecad tests/freecad_real/gui_sweep.py

Abre los ejemplos guardados por build_example.py (los objetos de RedAire se recargan del .FCStd) y, en cada
uno, pulsa cada botón dos veces: cancelando sus cuadros y aceptando lo propuesto. Después de cada pulsación
recalcula, deshace (Ctrl+Z) y vuelve a recalcular. Apunta cualquier excepción, también las que salten dentro de
Qt, y escribe el resultado en gui_sweep_result.txt.
"""
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
ART = os.path.join(ROOT, "artefactos")
OUTF = os.path.join(ROOT, "gui_sweep_result.txt")
LOG = []


class _Fails(list):
    """Cada fallo se apunta también en el fichero de avance (por si el barrido se corta)."""

    def append(self, x):
        super().append(x)
        with open(OUTF + ".progress", "a", encoding="utf-8") as pf:
            pf.write("FALLO " + x + "\n")


FAIL = _Fails()
SKIP = {"RedAire_Update"}                     # descarga de internet
CURRENT = [""]


def _hook(t, v, tb):
    FAIL.append(f"{CURRENT[0]}: excepción en Qt: {t.__name__}: {v}\n" + "".join(traceback.format_tb(tb)[-3:]))


def patch_dialogs(accept, tmp):
    from PySide import QtGui
    W = QtGui
    try:
        from PySide import QtWidgets as W     # noqa: F811
    except Exception:
        pass
    code = 1 if accept else 0
    W.QDialog.exec = lambda self, *a: code
    W.QDialog.exec_ = lambda self, *a: code
    MB = W.QMessageBox
    yes = MB.StandardButton.Yes if accept else MB.StandardButton.No
    MB.question = staticmethod(lambda *a, **k: yes)
    for n in ("warning", "information", "critical", "about"):
        setattr(MB, n, staticmethod(lambda *a, **k: MB.StandardButton.Ok))
    MB.exec = lambda self, *a: yes
    MB.exec_ = lambda self, *a: yes
    cnt = [0]

    def save(*a, **k):
        if not accept:
            return "", ""
        cnt[0] += 1
        filt = next((x for x in a if isinstance(x, str) and "*." in x), "")
        ext = filt.split("*.")[1].split(")")[0].split(" ")[0].split(";")[0] if filt else "txt"
        return os.path.join(tmp, f"salida{cnt[0]}.{ext}"), filt
    FD = W.QFileDialog
    FD.getSaveFileName = staticmethod(save)
    FD.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))
    FD.getOpenFileNames = staticmethod(lambda *a, **k: ([], ""))
    FD.getExistingDirectory = staticmethod(lambda *a, **k: tmp if accept else "")
    ID = W.QInputDialog
    ID.getText = staticmethod(lambda *a, **k: ("", False))
    ID.getItem = staticmethod(lambda *a, **k: ("", False))
    ID.getInt = staticmethod(lambda *a, **k: (0, False))
    ID.getDouble = staticmethod(lambda *a, **k: (0.0, False))
    QtGui.QDesktopServices.openUrl = staticmethod(lambda *a, **k: True)


def pump(ms=30):
    from PySide import QtCore, QtGui
    app = QtGui.QApplication.instance() if hasattr(QtGui, "QApplication") else None
    if app is None:
        from PySide import QtWidgets
        app = QtWidgets.QApplication.instance()
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents(QtCore.QEventLoop.AllEvents, 10)


def open_states():
    import FreeCAD as App
    out = [("vacío", lambda: App.newDocument("Vacio"))]
    for f in ("garaje_ejemplo.FCStd", "ejemplo_recuperador.FCStd"):
        p = os.path.join(ART, f)
        if os.path.exists(p):
            out.append((f, (lambda p=p: App.openDocument(p))))
        else:
            LOG.append(f"(no está {f}: ejecuta antes build_example.py)")
    return out


def close_all():
    import FreeCAD as App
    import FreeCADGui as Gui
    try:
        Gui.Control.closeDialog()
    except Exception:
        pass
    for n in list(App.listDocuments()):
        App.closeDocument(n)
    pump(20)


def run():
    import tempfile
    import FreeCAD as App
    import FreeCADGui as Gui
    sys.excepthook = _hook
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    Gui.activateWorkbench("RedAireWorkbench")
    pump(200)
    from redaire.gui import commands
    tmp = tempfile.mkdtemp(prefix="redaire_sweep_")
    n_press = 0
    for accept in (False, True):
        patch_dialogs(accept, tmp)
        for label, opener in open_states():
            for name, cmd in commands.COMMANDS.items():
                if name in SKIP:
                    continue
                close_all()
                doc = opener()
                Gui.ActiveDocument.ActiveView.viewTop()
                doc.recompute()
                CURRENT[0] = f"{name} [{label}, {'aceptar' if accept else 'cancelar'}]"
                with open(OUTF + ".progress", "a", encoding="utf-8") as pf:
                    pf.write(CURRENT[0] + "\n")
                try:
                    if not cmd.IsActive():
                        continue
                    n0 = doc.UndoCount if hasattr(doc, "UndoCount") else 0
                    cmd.Activated()
                    n_press += 1
                    pump(40)
                    dlg = Gui.Control.activeDialog() if hasattr(Gui.Control, "activeDialog") else None
                    if dlg:
                        Gui.Control.closeDialog()
                        pump(20)
                    doc = App.ActiveDocument or doc
                    doc.recompute()
                    bad = [o.Name for o in doc.Objects if "Invalid" in o.State and "RedAire" in str(getattr(o, "Proxy", ""))]
                    if bad:
                        FAIL.append(f"{CURRENT[0]}: objetos con error tras recalcular: {bad[:5]}")
                    if getattr(doc, "UndoCount", 0) > n0:
                        doc.undo()
                        doc.recompute()
                        pump(10)
                except Exception as e:   # noqa: BLE001
                    tb = traceback.extract_tb(e.__traceback__)
                    where = "; ".join(f"{os.path.basename(f.filename)}:{f.lineno}" for f in tb[-3:])
                    FAIL.append(f"{CURRENT[0]}: {type(e).__name__}: {e} ({where})")
    close_all()
    LOG.append(f"{n_press} pulsaciones")


if not os.environ.get("REDAIRE_SWEEP_LIB"):      # zonas_sweep.py usa estas funciones sin barrer todo
    try:
        run()
    except Exception:
        FAIL.append("excepción del barrido:\n" + traceback.format_exc())
    with open(OUTF, "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + ["RESULTADO: " + ("TODO OK" if not FAIL else f"FALLOS {len(FAIL)}")]))
        fh.write("\n")
    os._exit(0)
