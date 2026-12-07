# SPDX-License-Identifier: GPL-3.0-or-later
"""Accesorios de montaje de ventiladores S&P: códigos y cotas por modelo, casillas y dibujo."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import bc3, fan_accessories as fa, fan_geom as fg  # noqa: E402


def _codes(accs):
    return {a.role: a.code for a in accs}


def test_cvht_tablas():
    accs = fa.accessories("S&P CVHT", "CVHT-9/9")
    c = _codes(accs)
    assert c["acop_asp"] == "ACOP RECT F400 9/9 ASP" and c["acop_imp"] == "ACOP RECT F400 9/9 IMP"
    assert c["visera_imp"] == "CVD-9" and c["visera_asp"] == "CVA-9" and c["antivib"] == "PAVZ-60 SH 75"
    imp = next(a for a in accs if a.role == "acop_imp")
    assert imp.dims == (305, 265, 143.0)
    box = fg.fan_box("S&P CVHT", "CVHT-9/9")
    assert abs(imp.dims[0] - box.outlet[0]) < 5 and abs(imp.dims[1] - box.outlet[1]) < 5   # cuadra con la boca
    pv = next(a for a in accs if a.role == "antivib")
    assert pv.qty == 4                                   # 105 kg / 45 kg por soporte → 3: mínimo 4
    big = next(a for a in fa.accessories("S&P CVHT", "CVHT-30/28") if a.role == "antivib")
    assert big.code == "PAVZ-100 SH 60" and big.qty == 4  # 648 / 180 → 4


def test_chgt_y_td():
    c = _codes(fa.accessories("S&P CHGT", "CHGT/4-800-6 (300ºC/2h)", {"diameter_mm": 800}))
    assert c["persiana"] == "PER-CR CHGT/CGT-800" and c["acop_imp"] == "ACOP RECT CHGT/CGT-800 F400"
    td = fa.accessories("S&P TD-SILENT", "TD-500/150-160 SILENT 3V", {"diameter_mm": 160})
    assert _codes(td)["antirretorno"] == "MCA - 500/160 S"
    assert _codes(fa.accessories("S&P TD-SILENT", "TD-1000/200 SILENT 3V"))["antirretorno"] == "MCA - 800-1000 S"
    assert _codes(fa.accessories("S&P TD-SILENT", "TD-2000/315 SILENT 3V"))["enderezador"] == "MPC-2000"
    assert fa.accessories("S&P TD-SILENT", "TD-160/100 N SILENT") == []        # el catálogo no le da accesorios
    assert fa.accessories("S&P TD-SILENT ECOWATT", "TD-350/125 SILENT ECOWATT") == []


def test_casillas_y_largo_en_linea():
    accs = fa.accessories("S&P CVHT", "CVHT-9/9")
    imp_net = fa.initial_flags(accs, positive=True)
    assert imp_net["AccAcoplamientoImp"] and not imp_net["AccAcoplamientoAsp"]   # solo en la boca con conducto
    assert not imp_net["AccViseraImp"] and imp_net["AccAntivibratorios"]
    ch = fa.chosen(accs, imp_net)
    assert fa.inline_length(ch, True) == pytest.approx(143.0)
    ext = fa.chosen(accs, fa.initial_flags(accs, positive=False))
    assert fa.inline_length(ext, False) == pytest.approx(143.0)
    # visera en la boca con conducto: aviso y no se dibuja
    vis = [a for a in accs if a.role == "visera_imp"]
    assert any("boca libre" in w for w in fa.problems(vis, True))
    assert fa.prims(fg.fan_box("S&P CVHT", "CVHT-9/9"), vis, True) == []
    assert any("pérdida de carga" in w for w in fa.problems(ch, True))


def test_dibujo_en_cadena():
    box = fg.fan_box("S&P TD-SILENT", "TD-500/150-160 SILENT 3V", {"size_mm": [568, 327, 264], "diameter_mm": 160})
    accs = [a for a in fa.accessories("S&P TD-SILENT", "TD-500/150-160 SILENT 3V", {"diameter_mm": 160})
            if a.role in ("antirretorno", "adaptador_imp")]
    pr = fa.prims(box, accs, True)
    cyl = next(d for a, k, d in pr if k == "cyl")
    plate = next(d for a, k, d in pr if k == "box")
    assert cyl[0] == pytest.approx(568 / 2) and cyl[2] == pytest.approx(121)
    assert plate[0] == pytest.approx(568 / 2 + 121)             # el adaptador va detrás de la antirretorno
    assert fa.inline_length(accs, True) == pytest.approx(121 + 37)


def test_bc3_accesorio():
    a = next(a for a in fa.accessories("S&P CVHT", "CVHT-9/9") if a.role == "antivib")
    it = bc3.accessory_item(a, "S&P CVHT CVHT-9/9")
    assert it.qty == 4 and "PAVZ-60 SH 75" in it.summary and "VERIFICAR" in it.text


def test_transicion_opcional():
    box = fg.fan_box("S&P CVHT", "CVHT-9/9")
    accs = fa.accessories("S&P CVHT", "CVHT-9/9")
    flags = fa.initial_flags(accs, True)
    # acoplamiento 305x265 → conducto Ø250: casilla de transición, sin marcar
    al, ch = fa.fan_set("S&P CVHT", "CVHT-9/9", None, True, flags, box, ("circular", 250.0, 0.0))
    tr = next(a for a in al if a.role == "transicion")
    assert tr.code == "TR 305x265/Ø250" and tr not in ch and not tr.default
    assert tr.length == pytest.approx(150.0)                       # 27,5 mm por cara a 15° → 103 → mínimo 150
    flags["AccTransicion"] = True
    _, ch = fa.fan_set("S&P CVHT", "CVHT-9/9", None, True, flags, box, ("circular", 250.0, 0.0))
    assert fa.inline_length(ch, True) == pytest.approx(143 + 150)
    loft = [d for a, k, d in fa.prims(box, ch, True) if k == "loft"]
    assert loft and loft[0][0] == pytest.approx(box.L / 2 + 143)  # detrás del acoplamiento
    # conducto igual a la boca: no hay transición
    al2, _ = fa.fan_set("S&P CVHT", "CVHT-9/9", None, True, flags, box, ("rectangular", 305.0, 265.0))
    assert not any(a.role == "transicion" for a in al2)
    # TD: boca circular Ø200 a conducto 400x200 → largo con 15°
    tdb = fg.fan_box("S&P TD-SILENT", "TD-1000/200 SILENT 3V", {"size_mm": [568, 327, 264], "diameter_mm": 200})
    t2 = fa.transition(tdb, [], True, ("rectangular", 400.0, 200.0))
    assert t2.code == "TR Ø200/400x200" and t2.length == pytest.approx(380)   # 100/tan15 = 373 → 380


def test_boca_libre():
    cv = fa.accessories("S&P CVHT", "CVHT-9/9")
    assert fa.free_options(cv, True) == ["libre", "conducto", "visera"]          # aspiración: sin persiana
    ch = fa.accessories("S&P CHGT", "x", {"diameter_mm": 400})
    assert fa.free_options(ch, False) == ["libre", "conducto", "persiana", "visera"]   # extracción: descarga
    td = fa.accessories("S&P TD-SILENT", "TD-1000/200 SILENT 3V")
    assert fa.free_options(td, False) == ["libre", "conducto", "rejilla"]
    flags = fa.initial_flags(ch, False)
    _, c1 = fa.fan_set("S&P CHGT", "x", {"diameter_mm": 400}, False, flags, free="conducto")
    assert [a.side for a in c1 if a.role.startswith("acop")] == ["asp", "imp"]   # acoplamiento a la expulsión
    _, c2 = fa.fan_set("S&P CHGT", "x", {"diameter_mm": 400}, False, {**flags, "AccViseraImp": True}, free="persiana")
    assert {a.role for a in c2} == {"acop_asp", "persiana"}                    # la opción manda sobre la casilla


def test_persiana_per_cr_perdida_de_carga():
    """Curva ΔP-velocidad de la PER-CR (catálogo S&P «Accesorios de montaje», p. 8).

    Ejemplo: CHGT-800 extrayendo 16.000 m³/h → v = 16000/3600/(π·0,8²/4) = 8,84 m/s en la boca Ø800;
    ΔP entre 8 m/s (52,2 Pa) y 9 m/s (65,9 Pa): 52,2 + 0,84·13,7 ≈ 63,7 Pa.
    """
    assert fa.per_cr_dp(5)[0] == pytest.approx(22.6)
    assert fa.per_cr_dp(20)[0] == pytest.approx(160.3 * (20 / 14) ** 2) and "EXTRAPOLADO" in fa.per_cr_dp(20)[1]
    accs = fa.accessories("S&P CHGT", "CHGT/4-800-6/-1,5", {"diameter_mm": 800})
    flags = fa.apply_free(fa.initial_flags(accs, False), False, "persiana")
    out = fa.accessory_dp(fa.chosen(accs, flags), False, 16000)
    assert len(out) == 1 and out[0][0] == "PER-CR CHGT/CGT-800"
    assert out[0][1] == pytest.approx(63.7, abs=0.2)
    assert fa.accessory_dp(fa.chosen(accs, fa.apply_free(flags, False, "libre")), False, 16000) == []
    assert not any("PER-CR" in p for p in fa.problems(fa.chosen(accs, flags), False))
