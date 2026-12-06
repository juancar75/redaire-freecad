# SPDX-License-Identifier: GPL-3.0-or-later
"""Barrido de todos los botones: cada comando se pulsa en un documento vacío, en el ejemplo de oficina y en un
garaje, cancelando y aceptando sus cuadros. Ninguno puede romper (excepción), dejar el documento sin poder
recalcularse ni dejar pasos de deshacer abiertos."""
import os
import sys

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))

from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

# comandos que abren programas o páginas fuera de RedAire, o descargan: no se pulsan aquí
SKIP = {"RedAire_Update",
        "RedAire_ExportView"}     # necesita la cámara real: se prueba con FreeCAD real (tests/freecad_real)


def _patch_dialogs(monkeypatch, tmp_path, accept):
    """Todos los cuadros responden solos: cancelar (accept=False) o aceptar lo propuesto (accept=True)."""
    QD, QMB, QFD, QID = QtWidgets.QDialog, QtWidgets.QMessageBox, QtWidgets.QFileDialog, QtWidgets.QInputDialog
    code = 1 if accept else 0
    monkeypatch.setattr(QD, "exec", lambda self, *a: code)
    monkeypatch.setattr(QD, "exec_", lambda self, *a: code, raising=False)
    monkeypatch.setattr(QD, "show", lambda self, *a: None)
    yes = QMB.StandardButton.Yes if accept else QMB.StandardButton.No
    for name in ("question", "warning", "information", "critical"):
        monkeypatch.setattr(QMB, name, staticmethod(lambda *a, **k: yes if name == "question" else QMB.StandardButton.Ok))
    monkeypatch.setattr(QMB, "exec", lambda self, *a: yes)
    n = [0]

    def _save(*a, **k):
        if not accept:
            return "", ""
        n[0] += 1
        filt = next((x for x in a if isinstance(x, str) and "*." in x), "")
        ext = filt.split("*.")[1].split(")")[0].split(" ")[0] if filt else "txt"
        return str(tmp_path / f"salida{n[0]}.{ext}"), filt
    monkeypatch.setattr(QFD, "getSaveFileName", staticmethod(_save))
    monkeypatch.setattr(QFD, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
    monkeypatch.setattr(QFD, "getOpenFileNames", staticmethod(lambda *a, **k: ([], "")))
    monkeypatch.setattr(QFD, "getExistingDirectory", staticmethod(lambda *a, **k: str(tmp_path) if accept else ""))
    monkeypatch.setattr(QID, "getText", staticmethod(lambda *a, **k: ("", False)))
    monkeypatch.setattr(QID, "getItem", staticmethod(lambda *a, **k: ("", False)))
    monkeypatch.setattr(QID, "getInt", staticmethod(lambda *a, **k: (0, False)))
    monkeypatch.setattr(QID, "getDouble", staticmethod(lambda *a, **k: (0.0, False)))
    from PySide6 import QtGui
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", staticmethod(lambda *a, **k: True))


class _View:
    """Vista en planta simulada: 1 píxel = 10 mm."""

    def __init__(self):
        self.cbs = []

    def getPoint(self, x, y):
        from FreeCAD import Vector
        return Vector(x * 10.0, y * 10.0, 10000.0)

    def getViewDirection(self):
        from FreeCAD import Vector
        return Vector(0, 0, -1)

    def getCameraNode(self):
        raise RuntimeError("sin cámara")

    def getCameraOrientation(self):
        raise RuntimeError("sin cámara")

    def addEventCallback(self, kind, cb):
        self.cbs.append(cb)
        return cb

    def removeEventCallback(self, kind, cb):
        if cb in self.cbs:
            self.cbs.remove(cb)

    def __getattr__(self, name):                  # el resto (fitAll, viewTop…) no hace nada
        return lambda *a, **k: None


class _GuiDoc:
    def __init__(self):
        self.ActiveView = _View()

    def setEdit(self, *a):
        return True

    def resetEdit(self):
        pass

    def getObject(self, name):
        return None


def _garage():
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.gui import ambientes, commands, floors, objects
    doc = App.newDocument("garaje_barrido")
    ambientes.apply(doc, "garaje")
    f = floors.make_floor(doc, "Sótano 1", -3000.0)
    f.Plazas, f.SuperficieUtil = 20, 600.0
    ex = objects.make_source(Vector(0, 0, -500), doc, "extractor")
    commands.apply_fan_setup(ex, "S&P CHGT", "400ºC/2h", "apoyado en el suelo")
    import Part
    o = doc.addObject("Part::Feature", "Eje0")
    o.Shape = Part.LineSegment(Vector(0, 0, -500), Vector(20000, 0, -500)).toShape()
    for x in (5000, 10000, 15000, 20000):
        t = objects.make_terminal(Vector(x, 0, -500), 1000, doc)
    objects.make_natural_opening(Vector(1000, 8000, -500), doc)
    objects.make_co_detector(Vector(3000, 4000, -1300), doc)
    commands.auto_calculate(doc, show=False)
    doc.recompute()
    return doc


def _zonas():
    """Zonas comunes: sótano y cubierta, basuras con extractor, conducto, rejilla y vertical; CT natural; gimnasio."""
    import FreeCAD as App
    import Part
    from FreeCAD import Vector
    from redaire.core import locales as L
    from redaire.gui import ambientes, commands, floors, objects, riser_tool, zonas
    doc = App.newDocument("zonas_barrido")
    ambientes.apply(doc, "zonas_comunes")
    sot = floors.make_floor(doc, "Sótano 1", -3000.0)
    roof = floors.make_floor(doc, "Cubierta", 3300.0)
    floors.mark_roof(roof)
    bas = zonas.make_room([(0, 0), (3000, 0), (3000, 2500), (0, 2500)], sot, doc, "basuras")
    ct = zonas.make_room([(6000, 0), (10000, 0), (10000, 4000), (6000, 4000)], sot, doc, "ct")
    zonas.make_room([(0, 6000), (8000, 6000), (8000, 12000), (0, 12000)], sot, doc, "gimnasio")
    zonas.apply_rows(doc, {ct.Name: {"PotenciaTrafoKVA": 630.0, "VentilacionNatural": True}})
    z = float(sot.Cota) + float(sot.AlturaInstalacion)
    zonas.make_extractor(doc, bas, (3500, 1250, z))
    o = doc.addObject("Part::Feature", "Eje0")
    o.Shape = Part.LineSegment(Vector(3500, 1250, z), Vector(1500, 1250, z)).toShape()
    objects.tag_line(o, "extraccion")
    objects.make_terminal(Vector(1500, 1250, z), 270.0, doc)
    riser_tool.make_roof(doc, sot, float(sot.AlturaInstalacion), (3500, 1250), dest="roof", origin=bas.Label)
    zonas.make_v60_pair(doc, 1500, 2500, [], model=L.V60)
    commands.auto_calculate(doc, show=False)
    doc.recompute()
    return doc


def _states():
    import FreeCAD as App
    from redaire.gui.demo import build_demo

    def empty():
        return App.newDocument("vacio")
    return {"sin documento": lambda: None, "vacío": empty, "oficina": build_demo, "garaje": _garage,
            "zonas comunes": _zonas}


@pytest.mark.parametrize("accept", [False, True], ids=["cancelar", "aceptar"])
@pytest.mark.parametrize("state", ["sin documento", "vacío", "oficina", "garaje", "zonas comunes"])
def test_cada_boton_en_cada_estado(state, accept, monkeypatch, tmp_path):
    import FreeCAD as App
    import FreeCADGui as Gui
    from redaire.gui import commands, objects
    _patch_dialogs(monkeypatch, tmp_path, accept)
    params = {}

    class _P:
        def __getattr__(self, name):
            if name.startswith("Get"):
                return lambda k, d=None: params.get(k, d)
            if name.startswith("Set"):
                return lambda k, v: params.__setitem__(k, v)
            return lambda *a, **k: None
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    failures = []
    for name, cmd in commands.COMMANDS.items():
        if name in SKIP:
            continue
        for d in list(getattr(App, "listDocuments", lambda: {})().values()):
            App.closeDocument(d.Name)
        doc = _states()[state]()
        App.ActiveDocument = doc
        monkeypatch.setattr(Gui, "ActiveDocument", _GuiDoc() if doc is not None else None, raising=False)
        if hasattr(App, "setActiveDocument") and doc is not None:
            App.setActiveDocument(doc.Name)
        try:
            if not cmd.IsActive():
                continue
            cmd.Activated()
            dlg = Gui.Control.dialog
            if dlg is not None:                       # panel de tarea abierto: se cierra como el técnico
                for m in ("reject", "accept") if not accept else ("accept", "reject"):
                    if hasattr(dlg, m):
                        try:
                            getattr(dlg, m)()
                        except Exception as e:   # noqa: BLE001
                            failures.append(f"{name} [{state}] panel.{m}: {type(e).__name__}: {e}")
                        break
                Gui.Control.closeDialog()
            if doc is not None:
                doc.recompute()
                assert not objects._UNDO_DEPTH[0] if hasattr(objects, "_UNDO_DEPTH") else True
        except Exception as e:   # noqa: BLE001
            import traceback
            tb = traceback.extract_tb(e.__traceback__)[-1]
            failures.append(f"{name} [{state}]: {type(e).__name__}: {e} ({os.path.basename(tb.filename)}:{tb.lineno})")
    assert not failures, "\n".join(failures)
