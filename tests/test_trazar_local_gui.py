# SPDX-License-Identifier: GPL-3.0-or-later
"""«Locales del plano» y «Trazar local» con el FreeCAD simulado, de principio a fin, desde el asistente. Plano inventado."""
import os
import sys

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "fake_freecad")):
    sys.path.insert(0, _p)

from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _dxf():
    """Nave de 46 x 16 m con dos tabiques abiertos en parte, cerchas, una ventana y dos rótulos."""
    out = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]

    def rect(capa, x0, y0, x1, y1):
        out.extend(["0", "LWPOLYLINE", "8", capa, "90", "4", "70", "1"])
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            out.extend(["10", str(x), "20", str(y)])
    rect("MUROS", 0, 0, 46000, 16000)
    for x in (12000, 34000):
        rect("MUROS", x - 50, 0, x + 50, 6000)
        rect("MUROS", x - 50, 11000, x + 50, 16000)
    rect("VENTANAS", 20000, -200, 26000, 0)
    for x in (6000, 17000, 23000, 29000, 40000):
        rect("CERCHAS", x - 100, 0, x + 100, 16000)
    for t, x in (("CARDIO", 6000), ("FUNCIONAL", 23000)):
        out.extend(["0", "TEXT", "8", "ROTULOS", "10", str(x + 500), "20", "8000", "40", "300", "1", t])
    return "\n".join(out + ["0", "ENDSEC", "0", "EOF"]) + "\n"


@pytest.fixture
def doc(tmp_path, monkeypatch):
    import FreeCAD as App
    from redaire.gui import ambientes, floors
    d = App.newDocument("trazar_gui")
    App.ActiveDocument = d
    ambientes.set_current(d, "clima_gimnasio")
    f = floors.make_floor(d, "Baja", 0.0)
    p = tmp_path / "gimnasio.dxf"
    p.write_text(_dxf())
    floors.load_plan(f, str(p), "mm")
    return d


def _run(name, **args):
    from redaire.gui import assistant
    return assistant.RUN[name](args)


def _marcados(doc):
    return [o.Name for o in doc.Objects if getattr(o, "TrazadoDe", "")]


def test_del_plano_al_local_trazado(doc):
    from redaire.gui import clima_local, objects
    txt = _run("leer_plano")
    assert "3 locales" in txt and "CARDIO" in txt and "sin nombre" in txt and "altura libre bajo vigas" in txt
    assert "5 franjas" in txt and "abierto en 5,0 m" in txt
    assert "Pregunta al técnico" in _run("crear_locales", locales="9 Sala")
    assert not clima_local.locales(doc)                       # con una duda no se crea nada
    txt = _run("crear_locales", locales="1 Cardio, 2 Funcional, 3 Pesas", altura_libre_m=6, altura_vigas_m=5)
    assert "Cardio" in txt and "5 vigas" in txt
    assert [round(clima_local.area_util(o)) for o in clima_local.locales(doc)] == [191, 351, 191]
    assert "ya hay un local" in _run("crear_locales", locales="1 Cardio")

    assert "¿Por qué pared" in _run("trazar_local", local="Funcional")
    assert "¿De qué recuperador" in _run("trazar_local", local="Funcional", pared_impulsion="Pesas")
    assert not _marcados(doc)
    orden = dict(local="Funcional", pared_impulsion="Pesas", pared_retorno="Cardio", modelo="CADB-HE-D 33", junto_a="norte",
                 altura_m=3.8, personas=30)
    txt = _run("trazar_local", **orden)
    assert "Impulsión: 6 rejillas" in txt and "Retorno: 4 rejillas" in txt and "toma y la expulsión" in txt
    assert "HIPÓTESIS" in txt and "viga" not in txt and "único extremo" not in txt and "salida del equipo" not in txt
    recs = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Recovery"]
    assert len(recs) == 1
    from redaire.core import guide
    from redaire.gui import guide_panel
    done = guide.done_steps(guide_panel.state(doc))
    assert done["locales_plano"] and done["trazar_local"]
    n = len(doc.Objects)

    txt = _run("trazar_local", local="Funcional", pared_impulsion="Pesas", rejillas_impulsion=5, altura_m=3.8)
    assert "Impulsión: 5 rejillas" in txt and "Supuesto: retorno por la pared de enfrente" in txt
    assert len(doc.Objects) == n - 3                          # una rejilla menos: sustituye, no suma
    assert "toca" in _run("trazar_local", local="Funcional", pared_impulsion="Pesas", altura_m=4.9)      # cercha a 5 m


def test_un_dato_desconocido_no_se_ignora(doc):
    assert "No conozco" in _run("trazar_local", local="x", color="azul")
