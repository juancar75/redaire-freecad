# SPDX-License-Identifier: GPL-3.0-or-later
"""Plantillas DXF, DWG, PDF e IFC con la interfaz REAL de FreeCAD (sin pantalla):

    LANG=C.UTF-8 xvfb-run -a -s "-screen 0 1600x1000x24" freecad tests/freecad_real/plantillas_real.py

Pulsa «Plantas» → «Cargar plano…» como el técnico con cada formato: los cuadros reales de Qt (planta y cota,
página y escala del PDF, planta del IFC y altura de corte, conversor DWG) se aceptan con lo propuesto y se apunta
lo que dicen. Para el DWG hace falta LibreDWG (``dwg2dxf`` en el PATH) y un DWG: el de REDAIRE_DWG_PRUEBA (p. ej.
test/test-data/example_2018.dwg de LibreDWG) o uno creado con ``dxf2dwg``; RedAire lo pasa a DXF y lo carga. Guarda una imagen de cada planta en artefactos/. Resultado en
plantillas_real_result.txt.
"""
import importlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import types

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
OUTF = os.path.join(ROOT, "plantillas_real_result.txt")
LOG, FAIL, SEEN = [], [], []


def check(ok, msg):
    (LOG if ok else FAIL).append(("OK " if ok else "") + msg)


def pump(ms=60):
    from PySide import QtWidgets
    end = time.time() + ms / 1000
    while time.time() < end:
        QtWidgets.QApplication.processEvents()


def _fake_pytest():
    """Lo justo de pytest para importar los generadores de tests/test_plantillas.py dentro de FreeCAD."""
    if "pytest" in sys.modules:
        return
    m = types.ModuleType("pytest")
    m.importorskip = importlib.import_module
    m.fixture = lambda *a, **k: (lambda f: f)
    m.mark = types.SimpleNamespace(skipif=lambda *a, **k: (lambda f: f))
    m.approx = lambda v, **k: v
    sys.modules["pytest"] = m


def patch_dialogs(files):
    """Cuadros aceptados con lo propuesto (apuntando su título y su texto); el de archivo da el siguiente plano."""
    from PySide6 import QtWidgets as W

    def _texts(dlg):
        return " | ".join(x.text()[:200] for x in dlg.findChildren(W.QLabel) if x.text().strip())[:500]

    def ex(self, *a):
        pump(30)
        SEEN.append(("cuadro", self.windowTitle(), _texts(self)))
        return 1
    W.QDialog.exec = ex
    W.QDialog.exec_ = ex

    def mbexec(self, *a):
        SEEN.append(("mensaje", self.windowTitle(), self.text()[:400]))
        return W.QMessageBox.StandardButton.Ok
    W.QMessageBox.exec = mbexec
    W.QMessageBox.exec_ = mbexec
    W.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (files.pop(0) if files else "", ""))


def make_inputs(tmp):
    """DXF, PDF e IFC de prueba (y DWG si hay LibreDWG)."""
    _fake_pytest()
    from test_dxf import ent, make
    import test_plantillas as tp
    dxf_p = os.path.join(tmp, "planta.dxf")
    with open(dxf_p, "w") as fh:
        fh.write(make(ent("LINE", (8, "MUROS"), (10, 0), (20, 0), (11, 12), (21, 0))
                      + ent("LINE", (8, "MUROS"), (10, 12), (20, 0), (11, 12), (21, 8))
                      + ent("CIRCLE", (8, "PILARES"), (10, 6), (20, 4), (40, 0.2)), units=6))
    pdf_p = os.path.join(tmp, "planta.pdf")
    with open(pdf_p, "wb") as fh:
        fh.write(tp.make_pdf(b"0.5 w 0 0 m 340 0 l 340 227 l 0 227 l h S 0 0 1 rg 170 100 10 10 re f "
                             b"0 0 m 0 100 100 100 100 0 c S"))
    ifc_p = str(tp.make_ifc(os.path.join(tmp, "edificio.ifc")))
    dwg_p = os.environ.get("REDAIRE_DWG_PRUEBA", "")      # un DWG real (p. ej. de los datos de prueba de LibreDWG)
    exe = shutil.which("dxf2dwg")
    if not dwg_p and exe:
        dwg_p = os.path.join(tmp, "planta_dwg.dwg")
        r = subprocess.run([exe, "-y", "-o", dwg_p, dxf_p], capture_output=True, text=True)
        if not os.path.exists(dwg_p):
            FAIL.append(f"dxf2dwg no creó el DWG: {r.stderr[-300:]}")
            dwg_p = ""
    return dxf_p, dwg_p, pdf_p, ifc_p


def shot(doc, name):
    import FreeCADGui as Gui
    try:
        v = Gui.getDocument(doc.Name).ActiveView
        v.viewTop()
        v.fitAll()
        pump(200)
        v.saveImage(os.path.join(ROOT, "artefactos", name), 1200, 800, "White")
    except Exception as e:
        LOG.append(f"  (sin imagen {name}: {e})")


def run():
    import FreeCAD as App
    import FreeCADGui as Gui
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    patch_dialogs([])                          # (el cuadro de inicio del proyecto se acepta sin elegir)
    Gui.activateWorkbench("RedAireWorkbench")
    Gui.getMainWindow().showMaximized()
    pump(400)
    os.makedirs(os.path.join(ROOT, "artefactos"), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="redaire_plantillas_")
    dxf_p, dwg_p, pdf_p, ifc_p = make_inputs(tmp)
    from redaire.gui import floors, objects, structure_tool, zonas
    doc = App.newDocument("Plantillas")
    pump(200)
    names = [("Planta DXF", 0, dxf_p), ("Planta DWG", 3500, dwg_p), ("Planta PDF", 7000, pdf_p),
             ("Sótano IFC", -3200, ifc_p)]
    fl = {n: floors.make_floor(doc, n, z) for n, z, p in names if p}
    doc.recompute()
    floors._DOCK = None
    panel = floors.start(doc)
    pump(300)
    for n, z, p in names:
        if not p:
            LOG.append(f"  {n}: sin LibreDWG (dxf2dwg) no se prueba el DWG")
            continue
        f = fl[n]
        row = floors.floors(doc).index(f)
        panel.table.setCurrentCell(row, 0)
        files = [p]
        patch_dialogs(files)
        before = len(SEEN)
        d = panel.import_dialog()
        pump(200)
        st = panel.status.text()
        check(d is not None and floors.template_of(f) is not None,
              f"{n}: plano {os.path.basename(p)} cargado · {st[:220]}")
        check(f.TipoPlano == floors.plan_kind(p), f"{n}: TipoPlano {f.TipoPlano}")
        tpl = floors.template_of(f)
        if tpl is not None:
            zs = {round(v.Point.z) for v in tpl.Shape.Vertexes}
            check(zs == {round(f.Cota)}, f"{n}: plantilla a la cota {f.Cota:.0f} ({len(tpl.Shape.Edges)} aristas)")
        for kind, title, text in SEEN[before:]:
            LOG.append(f"    {kind} «{title}»: {text}")
        if n == "Sótano IFC":
            els = [o for o in doc.Objects if objects.proxy_type(o) == structure_tool.TYPE]
            check(sorted(o.Tipo for o in els) == ["pilar", "viga"], f"{n}: vigas y pilares de RedAire {len(els)}")
            check([r.Label for r in zonas.rooms(doc)] == ["L1 Cuarto de basuras"], f"{n}: local del IfcSpace")
            floors.reload(f)
            check(len(zonas.rooms(doc)) == 1, f"{n}: recargar no duplica locales")
        if n == "Planta PDF":
            bb = tpl.Shape.BoundBox
            check(abs(bb.XLength - 340 * 25.4 / 72 * 100) < 1, f"{n}: ancho a 1:100 {bb.XLength:.0f} mm")
        floors.activate(f)
        doc.recompute()
        shot(doc, "plantilla_" + floors.plan_kind(p).lower() + ".png")
    # Capas… del PDF (relee con su escala y página)
    f = fl["Planta PDF"]
    d, _ = floors.read_plan(f.ArchivoDXF, f.Unidades, floors.plan_options(f))
    check(set(d.layers) == {"PDF trazo #000000", "PDF relleno #0000FF"}, f"capas del PDF: {sorted(d.layers)}")
    panel.table.setCurrentCell(floors.floors(doc).index(f), 0)
    panel.do_import(f, f.ArchivoDXF, ["PDF trazo #000000"])
    check(f.Capas == ["PDF trazo #000000"], "PDF: apagar la capa de rellenos")
    # asistente de plantas con un PDF en su paso 3
    from redaire.gui import floor_wizard
    from redaire.core import plantas as pc
    rows = [pc.Planta("Planta 1", 10500, 2700, pdf_p, False, {"pagina": 1, "escala": 50})]
    msgs = floor_wizard.apply_plan(doc, rows)
    check(any("cargado" in m for m in msgs), "asistente: " + " ".join(msgs)[:200])
    doc.saveAs(os.path.join(ROOT, "artefactos", "plantillas_real.FCStd"))


def _hook(t, v, tb):
    FAIL.append(f"excepción en Qt: {t.__name__}: {v}\n" + "".join(traceback.format_tb(tb)[-4:]))


sys.excepthook = _hook
import faulthandler  # noqa: E402
_FH = open(OUTF + ".pila", "w")
faulthandler.dump_traceback_later(int(os.environ.get("REDAIRE_PILA_S", "120")), repeat=True, file=_FH)
try:
    run()
except Exception:
    FAIL.append("excepción:\n" + traceback.format_exc())
with open(OUTF, "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL]
                       + ["RESULTADO: " + ("TODO OK" if not FAIL else f"FALLOS {len(FAIL)}")]) + "\n")
os._exit(0)
