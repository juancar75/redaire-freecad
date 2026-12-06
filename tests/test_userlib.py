# SPDX-License-Identifier: GPL-3.0-or-later
"""Biblioteca propia de rejillas y ventiladores (core/userlib)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pytest  # noqa: E402

from redaire.core import equipment, terminals, userlib  # noqa: E402

ROWS = [dict(medida="400x150", ak=300, qmin=200, qmax=600, dpmax=20, lwa=35, x=6),
        dict(medida="500 x 200", ak=520, qmin=300, qmax=1000, dpmax=18)]


@pytest.fixture
def lib(tmp_path, monkeypatch):
    monkeypatch.setenv(userlib.ENV, str(tmp_path))
    userlib.reload()
    yield tmp_path
    userlib.reload()


def test_numeros_y_tablas_pegadas():
    assert userlib.number("1.234,5") == 1234.5 and userlib.number("1,234.5") == 1234.5
    assert userlib.number("13.900") == 13900 and userlib.number("12,5") == 12.5 and userlib.number("") is None
    rows = userlib.parse_table("Medida\tAk\n400x150\t300\n\n500x200;520\n630 x 300  700")
    assert rows == [["Medida", "Ak"], ["400x150", "300"], ["500x200", "520"], ["630", "x", "300", "700"]]


def test_comprobaciones_de_rejilla():
    err, warn = userlib.check_grille("", [], ["KOOLAIR 20-DH"])
    assert any("nombre" in e for e in err) and any("medida" in e for e in err)
    err, _ = userlib.check_grille("KOOLAIR 20-DH", ROWS, ["KOOLAIR 20-DH"])
    assert any("de serie" in e for e in err)
    bad = [dict(medida="40x15", ak=300, qmin=600, qmax=200, dpmax=20), dict(medida="400", ak=1, qmin=1, qmax=2,
                                                                           dpmax=1)]
    err, _ = userlib.check_grille("X", bad)
    assert any("no cabe" in e for e in err) and any("menor que el máximo" in e for e in err)
    assert any("LxH" in e for e in err)
    err, warn = userlib.check_grille("Mi rejilla", ROWS)
    assert not err and any("sin LwA" in w for w in warn)


def test_rejilla_propia_se_elige_como_las_de_serie(lib):
    cat = userlib.grille_catalog("Mi rejilla", "rejilla", "retorno", "ficha X p. 3", ROWS)
    userlib.save_grille(cat)
    assert "Mi rejilla" in terminals.models() and terminals.catalogs()["Mi rejilla"]["user"]
    sel = terminals.select("Mi rejilla", 600, "400x150")
    assert abs(sel.dp - 20) < 1e-6 and abs(sel.lwa - 35) < 1e-6 and abs(sel.x - 6) < 1e-6
    assert abs(sel.vk - 600 / 3600 / 0.03) < 0.01                     # Vk = Q / Ak
    assert abs(terminals.effective_area_cm2("Mi rejilla", "400x150") - 300) < 0.5
    s2 = terminals.select("Mi rejilla", 300 * 2, "500x200")           # sin LwA: se calcula igual
    assert s2.lwa is None and abs(s2.dp - 18 * (600 / 1000) ** 2) < 0.01
    auto = terminals.select("Mi rejilla", 450)
    assert auto.size == "400x150" and "Biblioteca propia" in auto.source
    back = userlib.grille_rows(terminals.catalogs()["Mi rejilla"])
    assert back[0]["medida"] == "400x150" and back[1]["ak"] == 520
    assert userlib.delete("rejillas", "Mi rejilla") and "Mi rejilla" not in terminals.models()


def test_ventilador_propio_nuevo_y_sustituyendo_uno_de_serie(lib):
    curves = {"50 Hz": [[0, 500], [5000, 400], [9000, 0]], "40 Hz": [[0, 320], [4000, 256], [7200, 0]]}
    err, warn = userlib.check_curve("50 Hz", curves["50 Hz"])
    assert not err and not warn
    assert userlib.check_curve("x", [[0, 1], [2, 3]])[0]
    assert any("al revés" in w for w in userlib.check_curve("x", [[0, 1], [100, 2], [200, 3]])[1])
    md = userlib.fan_model(curves, 1.1, "400ºC/2h", 400, 1420, source="ficha")
    assert list(md["settings"]) == ["40 Hz", "50 Hz"]                  # de menos a más presión: «auto» elige la menor
    userlib.save_fan("Sodeca CJBD", "CJBD-1 1kW", md, "fichas Sodeca")
    assert "Sodeca CJBD" in equipment.fan_families("ventilador")
    fs = equipment.check_fan("Sodeca CJBD", "auto", "auto", 3000, 200)
    assert fs.status == "CUMPLE" and fs.setting == "40 Hz" and "biblioteca propia" in " ".join(fs.notes)
    # mismo nombre que uno de serie: su curva manda
    name = "CHAT/4-630-N 3kW (400ºC/2h)"
    serie = equipment.check_fan("S&P CHAT", name, "50 Hz", 11405, 300).available
    err, warn = userlib.check_fan("S&P CHAT", name, equipment.families())
    assert not err and any("SUSTITUIRÁ" in w for w in warn)
    userlib.save_fan("S&P CHAT", name, userlib.fan_model({"50 Hz": [[0, 900], [11405, 500], [14000, 0]]}))
    nueva = equipment.check_fan("S&P CHAT", name, "50 Hz", 11405, 300).available
    assert abs(nueva - 500) < 1e-6 and abs(serie - 500) > 1
    assert len(equipment.families()["S&P CHAT"]["models"]) == 15
    assert userlib.check_fan("S&P CVHT", "x", equipment.families())[0]        # familias por rpm: no
    # borrar: vuelve la de serie
    assert userlib.delete("ventiladores", "S&P CHAT", name)
    assert abs(equipment.check_fan("S&P CHAT", name, "50 Hz", 11405, 300).available - serie) < 1e-6


def test_exportar_e_importar(lib, tmp_path_factory):
    userlib.save_grille(userlib.grille_catalog("Mi rejilla", "rejilla", "impulsion", "", ROWS))
    userlib.save_fan("Sodeca CJBD", "CJBD-1", userlib.fan_model({"50 Hz": [[0, 300], [1000, 200], [2000, 0]]}))
    out = tmp_path_factory.mktemp("fuera")
    g = userlib.export("rejillas", "Mi rejilla", str(out / "r.json"))
    f = userlib.export("ventiladores", "Sodeca CJBD", str(out / "v.json"), "CJBD-1")
    assert json.load(open(f, encoding="utf-8"))["models"].keys() == {"CJBD-1"}
    userlib.delete("rejillas", "Mi rejilla")
    userlib.delete("ventiladores", "Sodeca CJBD", "CJBD-1")
    assert userlib.import_file(g) == ("rejillas", ["Mi rejilla"])
    assert userlib.import_file(f) == ("ventiladores", ["CJBD-1"])
    assert "Mi rejilla" in terminals.models() and "Sodeca CJBD" in equipment.families()
    with pytest.raises(ValueError):
        userlib.import_file(g, ["Mi rejilla"])
    (out / "otro.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        userlib.import_file(str(out / "otro.json"))
