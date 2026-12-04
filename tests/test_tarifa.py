# SPDX-License-Identifier: GPL-3.0-or-later
"""Tarifa MetalAir 2026 y BC3 valorado a PVP con descuento visible (factor en ~D)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from redaire.core import bc3, load_config, tarifa  # noqa: E402
from test_core import _demo_result  # noqa: E402


@pytest.fixture(scope="module")
def ma():
    return tarifa.load("metalair_2026", 40)


def test_tablas_contra_pdf(ma):
    """Valores leídos a mano del PDF (págs. 4, 5, 7, 8, 13 y 14)."""
    t = ma.tables
    assert t["tubo_helicoidal"]["200"] == {"0.5": 25.0, "0.6": 29.11, "0.7": 33.62, "0.8": 39.23, "1.0": 50.47}
    assert t["tubo_helicoidal"]["80"] == {"0.5": 12.37}
    assert t["tubo_helicoidal"]["1250"] == {"0.8": 257.62, "1.0": 322.03}
    assert t["codo_90"]["1250"] == 690.05 and t["codo_45"]["560"] == 100.71
    assert t["te_45"]["1250"] == 1128.40 and t["injerto_90"]["400"] == 59.43
    assert "400" not in t["manguito_fibra"] and t["compuerta_regulacion"]["400"] == 116.47
    assert "600" not in t["caperuza"] and t["gorro_chino"]["600"] == 162.30
    assert t["tapa"]["900"] == 105.47 and t["abrazadera_jabalcon"]["1250"] == 387.65
    assert t["reduccion"]["560"]["112"] == 105.64 and "100" not in t["reduccion"]["560"]
    assert t["reduccion"]["1250"] == {"630": 352.99, "710": 344.52, "800": 325.73, "900": 302.89,
                                      "1000": 277.47, "1120": 249.04}
    assert t["te_reduccion_90"]["1000"]["355"] == 200.50 and t["te_reduccion_90"]["1250"]["1120"] == 792.10


def test_serie_en1506_tarifada(ma):
    """Todos los Ø de la serie de RedAire (UNE-EN 1506) tienen tubo en la tarifa."""
    for d in load_config()["circular_diameters"]:
        assert str(d) in ma.tables["tubo_helicoidal"], d


def test_tubo_espesor(ma):
    p = ma.tube(200, 0.6)
    assert (p.pvp, p.thickness, p.note) == (29.11, 0.6, "")
    p = ma.tube(500, 0.5)                       # 0,5 no tarifado en Ø500: inmediato superior
    assert (p.pvp, p.thickness) == (75.66, 0.6) and "se toma 0,6 mm" in p.note
    assert ma.tube(500, 1.2) is None and ma.tube(210, 0.6) is None and ma.tube(200, None) is None


def test_piezas(ma):
    assert ma.piece("codo", 200, 88).pvp == 31.95
    assert ma.piece("codo", 200, 47).pvp == 24.88
    assert ma.piece("codo", 200, 75) is None
    p = ma.piece("compuerta", 80)
    assert p.pvp == 48.09 and "Ø80" in p.note        # Ø80 de accesorio = Ø100
    assert ma.piece("abrazadera", 315).pvp == 17.15
    assert ma.factor == 0.6


def test_erratas(ma):
    assert ma.tables["reduccion"]["315"]["300"] == 53.37          # PDF: 553,37
    assert ma.piece("codo", 200, 30) is None and ma.piece("codo", 160, 60) is None
    assert ma.piece("codo", 224, 30).pvp == 28.02 and ma.piece("codo", 200, 45).pvp == 24.88


def test_config_por_defecto():
    t = tarifa.from_config(load_config())
    assert t.fabricante == "METALAIR" and t.descuento_pct == 0 and t.factor == 1
    assert tarifa.from_config({"tarifa": {"archivo": ""}}) is None
    assert "metalair_2026" in tarifa.available()


def _records(text, kind):
    return [r.split("|") for r in text.split("\r\n") if r.startswith(kind + "|")]


def test_bc3_valorado(ma):
    net, res = _demo_result()
    text = bc3.to_bc3(res, "Obra", net.settings, tarifa=ma)
    assert text.encode("cp1252")
    rec = {r[1]: r for r in _records(text, "~C") if r[6] == "3"}
    assert rec, "sin recursos de tarifa"
    for code, r in rec.items():
        assert code.startswith("MET") and len(code) <= 12
        assert float(r[4]) > 0 and "METALAIR" in r[3]       # PVP, no neto
    # cada partida valorada descompone en su recurso con factor 0,6 (40 % visible)
    dec = {r[1]: r[2] for r in _records(text, "~D") if r[1].startswith("RA") and "." in r[1]}
    assert any(k.startswith("RA2.") for k in dec)
    for parent, field in dec.items():
        child, factor, rend = field.split("\\")[:3]
        assert child in rec and factor == "0.6" and rend == "1"
    # el PVP del tubo coincide con la tarifa para su Ø y espesor
    for code, r in rec.items():
        if code.startswith("METT"):
            d, e = code[4:].split("E")
            assert float(r[4]) == pytest.approx(ma.tables["tubo_helicoidal"][d][f"{int(e) / 10:.1f}"])
    # notas internas solo en los recursos: los textos de partida los ve el cliente
    txt = {r[1]: r[2] for r in _records(text, "~T")}
    for code, t in txt.items():
        if code in rec:
            assert "PVP" in t and "pág." in t
        else:
            assert "PVP" not in t and "METALAIR" not in t and "descuento" not in t and "criterio" not in t


def test_bc3_sin_tarifa_igual_que_antes():
    net, res = _demo_result()
    text = bc3.to_bc3(res, "Obra", net.settings)
    assert not [r for r in _records(text, "~C") if r[6] == "3"]
    assert not [r for r in _records(text, "~D") if "." in r[1]]


def test_preaislados(ma):
    """Pared doble (fila Ø interior-Ø exterior por cámara) y aislado por dentro (10/20 mm)."""
    p = ma.insulated_tube("doble_pared", 200, 25)                  # 200-250: cámara 25 mm
    assert p.row == "200-250" and p.pvp == ma.tables["doble_pared_galva_galva_manguitos"]["200-250"]["tubo_ml"]
    assert ma.insulated_tube("doble_pared", 200, 10).row == "200-224"
    p = ma.insulated_tube("doble_pared", 100, 30)                  # no llega: la mayor y aviso
    assert p.row == "100-150" and "no llega" in p.note
    p = ma.insulated_tube("doble_pared", 300, 25, "inox_inox", "cierre_rapido")   # €/ml del helicoidal
    assert p.row == "300-355" and p.pvp == 399.88
    assert ma.insulated_tube("doble_pared", 1000, 25) is None
    p = ma.insulated_tube("aislado_interior", 160, 10)              # Ø < 200: precio de Ø200
    assert p.pvp == 63.59 and "Ø200" in p.note
    assert ma.insulated_tube("aislado_interior", 400, 20).pvp == 169.13
    assert "20 mm" in ma.insulated_tube("aislado_interior", 400, 15).note
    assert ma.insulated_tube("aislado_interior", 200, 20) is None   # 20 mm solo desde Ø250
    assert ma.insulated_tube("aislado_interior", 400, 30) is None   # no hay de 30 mm


def test_bc3_preaislado(ma):
    net, res0 = _demo_result()
    from redaire.core import solve
    for dt, e, start in (("doble_pared", 25, "METDGM"), ("aislado_interior", 20, "METAI20")):
        net.settings.duct_type, net.settings.insulation_mm = dt, e
        res = solve(net)
        text = bc3.to_bc3(res, "Obra", net.settings, tarifa=ma)
        rec = {r[1]: r for r in _records(text, "~C") if r[6] == "3"}
        ins = [c for c in rec if c.startswith(start)]
        assert ins and not [c for c in rec if c.startswith("METT")], rec.keys()
        assert all(len(c) <= 12 for c in rec)
        summ = [r[3] for r in _records(text, "~C") if r[1].startswith("RA2.")]
        assert all(("pared doble" if dt == "doble_pared" else "aislado interior") in s for s in summ)
        assert "RA7#" not in text                      # el aislamiento va en el conducto
