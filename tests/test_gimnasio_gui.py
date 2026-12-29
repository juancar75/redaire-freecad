# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente de gimnasios con el FreeCAD simulado: gimnasio inventado, reparto, comprobación y cuadro de datos."""
import os
import sys

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tests", "fake_freecad"), os.path.join(ROOT, "tests", "freecad_real")):
    sys.path.insert(0, _p)

from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def gym(monkeypatch):
    import webbrowser
    import FreeCAD as App
    from gimnasio_real import montar
    monkeypatch.setattr(webbrowser, "open", lambda *a, **k: True)
    doc = App.newDocument("gimnasio_gui")
    App.ActiveDocument = doc
    return (doc, *montar(doc))


def _dic(checks, sala):
    return {q: s for t, items in checks if t.startswith(sala) for q, s, _d, _f in items}


def test_gimnasio_de_principio_a_fin(gym):
    from redaire.gui import gimnasio, objects
    doc, cardio, vest, _rec = gym
    checks = gimnasio.run_check(doc)
    por = {o.Label: float(o.Caudal) for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"}
    # cardio: 14 × 26,06 l/s = 1313,6 m³/h en tres rejillas (440 redondeado); retorno = 1320 − 120 que pasan al vestuario
    assert [por[k] for k in ("I1", "I2", "I3")] == [440.0] * 3
    assert sum(por[k] for k in ("R1", "R2", "R3")) == pytest.approx(1200)
    assert [por[k] for k in ("D1", "D2", "D3")] == [400.0] * 3                # la carga, a los difusores del fancoil
    # vestuario: 8 × 2 met × 0,00417/0,0008 = 10,4 l/s·persona = 300 m³/h; saca 300 + 120, y al menos 2 l/s·m² = 376
    assert sum(por[k] for k in ("R4", "R5")) == pytest.approx(sum(por[k] for k in ("I4", "I5")) + 120)
    a, b = _dic(checks, "Sala A"), _dic(checks, "Sala B")
    assert set(a.values()) == {"CUMPLE"}, checks
    assert b["Extracción del local de servicio"] == "CUMPLE" and b["Local en depresión"] == "CUMPLE"
    conj = _dic(checks, "Conjunto")
    assert conj["Bocas de REC-01"] == "CUMPLE" and conj["Codos fabricables"] == "CUMPLE", checks
    assert "Aire entre salas" not in conj                                    # suman cero
    assert _dic(checks, "Salidas")["Salidas de aire a la calle"] == "PENDIENTE"
    assert "Sala A" in gimnasio.report_html(checks)


def test_version_de_bocas_equivocada(gym):
    from redaire.gui import gimnasio, objects
    doc, _c, _v, rec = gym
    gimnasio.reparto(doc)
    antes = objects.recovery_ports(rec)["impulsion"].tip
    rec.VersionBocas = "RH"
    assert objects.recovery_ports(rec)["impulsion"].tip[1] == pytest.approx(2 * 4500 - antes[1])
    assert _dic(gimnasio.check_all(doc), "Conjunto")["Bocas de REC-01"] == "REVISAR"


def test_datos_del_gimnasio(gym, monkeypatch):
    from redaire.gui import gimnasio, objects
    doc, cardio, _v, _rec = gym
    gimnasio.reparto(doc)

    def ex(self, *a):
        t, t2 = self.findChildren(QtWidgets.QTableWidget)
        t.cellWidget(0, 3).setValue(10)
        next(c for c in self.findChildren(QtWidgets.QComboBox) if c.findText("Torrejón de Ardoz") >= 0).setCurrentText(
            "Torrejón de Ardoz")
        for k, v in ((2, 2.5), (3, 4.0), (4, 3.0)):
            t2.cellWidget(0, k).setValue(v)
        return 1
    monkeypatch.setattr(QtWidgets.QDialog, "exec", ex)
    assert gimnasio.ask_setup(doc)
    assert cardio.Personas == 10 and gimnasio.municipio(doc) == "Torrejón de Ardoz"
    exp = next(o for o in doc.Objects if o.Label == "EXP")
    assert exp.VentanaOtraFachada == 4.0
    assert _dic(gimnasio.check_all(doc), "Salidas")["Salida EXP"] == "CUMPLE"
    assert objects.proxy_type(exp) == "RedAire_Terminal"


def test_registros_y_uso_fuera_del_gimnasio(gym):
    import FreeCAD as App
    from redaire.gui import ambientes, clima_local, gimnasio, objects
    doc, *_ = gym
    gimnasio.reparto(doc)
    assert all(n.RegistroLejosRejilla == 2.5 for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network")
    otro = App.newDocument("oficina_sin_sala")
    ambientes.set_current(otro, "clima_oficinas")
    lc = clima_local.make_local([(0, 0), (5000, 0), (5000, 4000), (0, 4000)], None, otro)
    assert not hasattr(lc, "Sala") and not gimnasio.is_gym(otro)


def test_dos_recuperadores_cada_uno_con_sus_redes(gym):
    """Un gimnasio lleva un recuperador por zona: cada boca recoge sus conductos y no los del otro."""
    import FreeCAD as App
    import Part
    from redaire.gui import commands, objects
    doc, _c, _v, rec = gym
    dos = objects.make_recovery(App.Vector(-2500, 24500, 3200), doc)
    dos.Label, dos.Familia = "REC-02", "S&P CADB/T-HE-D PRO-REG"
    for k, p in objects.recovery_ports(dos).items():
        o = doc.addObject("Part::Feature", k)
        fin = App.Vector(p.tip[0] + p.direction[0] * 6000, p.tip[1], p.tip[2])
        o.Shape = Part.LineSegment(App.Vector(*p.tip), fin).toShape()
        objects.tag_line(o, k)
        objects.make_terminal(fin, 600, doc, kind="rejilla").Label = f"2{k}"
    commands.auto_calculate(doc, show=False)
    nets = [n for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"]
    assert len(nets) == 9                                     # cuatro por recuperador y la del fancoil
    for p, _k in objects.NET_LINKS:
        a, b = getattr(rec, p), getattr(dos, p)
        assert a is not None and b is not None and a.Name != b.Name, p
        assert a.CaudalTotal != b.CaudalTotal and b.CaudalTotal == 600
