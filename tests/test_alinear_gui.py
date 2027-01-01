# SPDX-License-Identifier: GPL-3.0-or-later
"""Cuadro «Alinear solas las plantas» (gui/alinear_tool.py) con FreeCAD simulado y planos inventados."""
import os
import sys

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "fake_freecad")):
    sys.path.insert(0, p)

from PySide6 import QtWidgets  # noqa: E402

from planos_sinteticos import PILARES, planta_dxf  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def edificio(tmp_path, monkeypatch):
    """Tres plantas: la 1 desplazada y la 2 con las mismas coordenadas."""
    import FreeCAD as App
    from redaire.gui import floors
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Ok))
    doc = App.newDocument("Edificio")
    App.ActiveDocument = doc
    fs = []
    for k, (n, txt) in enumerate((("Planta baja", planta_dxf()), ("Planta 1", planta_dxf(60000, -700, PILARES[:-4])),
                                  ("Planta 2", planta_dxf()))):
        f = floors.make_floor(doc, n, 3000.0 * k)
        ruta = tmp_path / f"p{k}.dxf"
        ruta.write_text(txt)
        floors.load_plan(f, str(ruta))
        fs.append(f)
    return doc, fs


def _esquina(f):
    """Dónde queda en el modelo el pilar (0, 0) de la planta baja."""
    from redaire.core import dxf
    from redaire.gui import floors
    d = (60000, -700) if f.Label == "Planta 1" else (0, 0)
    return dxf.place_point(d, **floors.placement_args(f))


def test_alinea_lo_apunta_y_se_marca_el_paso(edificio, monkeypatch):
    from redaire.core import guide
    from redaire.gui import alinear_tool, guide_panel
    doc, (pb, p1, p2) = edificio
    assert "Planta 1" in alinear_tool.hace_falta(doc) and "Planta 2" not in alinear_tool.hace_falta(doc)
    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self, *a: 0)
    assert alinear_tool.run(doc) is None and p1.OrigenX == 0                     # cancelar no mueve nada
    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self, *a: 1)
    msg = alinear_tool.run(doc)
    assert msg == "Plantas alineadas con Planta baja: Planta 1. Ya cuadraban: Planta 2."
    assert _esquina(p1) == pytest.approx((0, 0), abs=0.01) and (p2.OrigenX, p2.DesplazamientoX) == (0, 0)
    assert p1.Alineada.startswith("con Planta baja: coinciden 28 de 28 pilares")
    assert guide.done_steps(guide_panel.state(doc))["alinear"] and alinear_tool.hace_falta(doc) == ""
    from redaire.gui import floors                                          # otro plano: hay que volver a mirarlo
    floors.load_plan(p1, p2.ArchivoDXF)
    assert p1.Alineada == ""


def test_lo_ya_dibujado_avisa_y_no_se_marca(edificio):
    from redaire.gui import alinear_tool
    doc, fs = edificio

    class _V:
        class Point:
            x = y = 0.0
            z = 5800.0
    o = doc.addObject("Part::Feature", "Conducto")
    o.Shape = type("S", (), {"Vertexes": [_V()]})()
    assert [alinear_tool.dibujado_en(f) for f in fs] == [0, 1, 0]
    dlg = alinear_tool.AlinearDialog(doc, fs)
    assert dlg.base == 1                                                    # la referencia, la que tiene cosas
    dlg.ref.setCurrentIndex(0)
    assert not dlg.marcada(1) and dlg.ok.text() == "Aceptar sin mover nada"
    dlg.tabla.setCurrentCell(dlg._fila(1), 1)
    assert "no se mueven con el plano" in dlg.texto.text()
    dlg.marca_mover(1)
    assert dlg.marcada(1) and dlg.ok.text() == "Mover 1 planta"


def test_dudosa_se_elige_y_punto_marcado(edificio, tmp_path):
    from redaire.gui import alinear_tool, floors
    doc, fs = edificio
    ruta = tmp_path / "otra.dxf"                                            # pilares movidos 140 mm; el ascensor no
    ruta.write_text(planta_dxf(pilares=[(x + 140, y) for x, y in PILARES]))
    floors.load_plan(fs[2], str(ruta))
    dlg = alinear_tool.AlinearDialog(doc, fs)
    assert dlg.base == 0 and dlg.prop[2].estado == "dudosa" and not dlg.marcada(2) and dlg.seleccionada() == 2
    cb = dlg.tabla.cellWidget(dlg._fila(2), 4)
    assert "ascensores a 140 mm" in cb.itemText(0) and "Que cuadren los ascensores" in cb.itemText(1)
    cb.setCurrentIndex(1)
    assert dlg.marcada(2) and dlg.tabla.item(dlg._fila(2), 3).text() == "nada"
    cb.setCurrentIndex(0)
    assert dlg.tabla.item(dlg._fila(2), 3).text() == "140 mm"
    # dos clics: el pilar (40000, 20000) de la referencia y el mismo, 140 mm más allá, en la planta 2 sin mover
    cb.setCurrentIndex(1)
    dlg.empieza_punto()
    dlg.clic(40030, 20020, 100)
    dlg.clic(40150, 19990, 60)
    assert dlg.opcion(2).con == "punto" and (dlg.opcion(2).dx, dlg.opcion(2).dy) == pytest.approx((-140, 0), abs=0.01)
    assert dlg.marcada(2) and dlg.marcada(1) and not dlg.marcando
    dlg.aplica()
    assert _esquina(fs[2]) == pytest.approx((-140, 0), abs=0.01) and _esquina(fs[1]) == pytest.approx((0, 0), abs=0.01)


def test_una_sola_planta_avisa(tmp_path, monkeypatch):
    import FreeCAD as App
    from redaire.gui import alinear_tool, floors
    dicho = []
    monkeypatch.setattr(floors, "_wt_message", lambda p, t, x, *a: dicho.append(x))
    doc = App.newDocument("Una")
    floors.make_floor(doc, "Planta baja", 0.0)
    assert alinear_tool.run(doc) is None and "al menos dos plantas" in dicho[0]


def test_boton_en_el_panel_de_plantas(edificio, monkeypatch):
    from redaire.gui import floors
    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self, *a: 1)
    doc, fs = edificio
    panel = floors.FloorsPanel(doc)
    b = next(b for b in panel.form.findChildren(QtWidgets.QPushButton) if b.text() == "Alinear solas las plantas…")
    b.click()
    assert panel.status.text().startswith("Plantas alineadas con Planta baja")
