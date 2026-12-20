# SPDX-License-Identifier: GPL-3.0-or-later
"""Conducto EI (foseado / Jeremias SV-FT) en lugar de compuerta cortafuegos: core/fire_duct.py."""
from redaire.core import fire_duct as fd


def test_catalogo_y_por_defecto():
    cat = fd.catalog()
    assert {"jeremias_sv_ft_ei60", "jeremias_sv_ft_ei120", "placa_yeso"} <= set(cat)
    assert all(v.get("source") for v in cat.values())               # cada dato con su fuente
    assert fd.DEFAULT == {"interior": "placa_yeso", "exterior": "jeremias_sv_ft_ei60"}
    assert fd.products("exterior")[0].startswith("jeremias")
    assert fd.products("interior")[0] == "placa_yeso"
    assert cat["jeremias_sv_ft_ei60"]["insulation_mm"] == 50 and cat["jeremias_sv_ft_ei120"]["insulation_mm"] == 100


def test_exigencia_sector_humos_y_otras_redes():
    n = fd.need_sector("EI 90", smoke=True)
    assert (n.ei, n.direction) == (90, "i↔o") and "SI 3" in n.source
    assert fd.need_sector("EI 30", smoke=True).ei == 60                  # SI 3-8 c: EI 60 como mínimo
    assert fd.need_sector("PENDIENTE", smoke=True).ei == 60
    assert fd.need_sector("EI 120", smoke=False).ei == 120
    assert fd.need_sector("PENDIENTE", smoke=False).ei == 0


def test_fachada_1_50_m():
    assert fd.need_facade(1200).ei == 30
    assert fd.need_facade(1500).ei == 0
    assert fd.need_facade(None).ei == 30                                 # sin medir: lo exigente
    assert "CU 58/13" in fd.need_facade(1000).source
    assert round(fd.dist_to_segment((0, 0, 0), (0, 0, 10000), (1000, 0, 5000))) == 1000


def test_jeremias_en_fachada_y_en_sector():
    pr = fd.Protection("jeremias_sv_ft_ei60", 30, "fachada", dist_mm=1000)
    c = fd.check(pr, fd.need_facade(1000), "circular", 500, 500)
    assert c.status == "ok" and c.outer.startswith("Ø602")             # 500 + 2·(50 + 0,8)
    assert any("o→i" in x for x in c.lines)                              # dato, no fallo
    c = fd.check(pr, fd.need_facade(1000), "rectangular", 600, 400)
    assert c.status == "aviso"                                           # solo circular
    c = fd.check(fd.Protection("jeremias_sv_ft_ei60", 90), fd.need_sector("EI 90", True), "circular", 400, 400)
    assert c.status == "mal"                                             # no llega a EI 90
    c = fd.check(fd.Protection("jeremias_sv_ft_ei60", 60), fd.need_sector("EI 60", True), "circular", 400, 400)
    assert c.status == "aviso"                                           # i→o frente a i↔o: a confirmar


def test_foseado_placa_rosa():
    need = fd.need_sector("EI 60", True)
    c = fd.check(fd.Protection("placa_yeso", 60), need, "rectangular", 800, 400)
    assert c.status == "aviso" and any("PENDIENTE" in x for x in c.lines)
    c = fd.check(fd.Protection("placa_yeso", 60, layers="2 x 15 mm", rating="EI 60 (ho i↔o)"), need,
                 "rectangular", 800, 400)
    assert c.status == "ok" and c.outer.startswith("860x460")
    c = fd.check(fd.Protection("placa_yeso", 60, layers="1 x 15", rating="EI 30 (ho i↔o)"), need,
                 "rectangular", 800, 400)
    assert c.status == "mal"


def test_guardar_y_leer_y_bc3():
    pr = fd.Protection("placa_yeso", 60, "sector", "2 x 15 mm", "EI 60 (ho i↔o)", None)
    assert fd.Protection.decode(pr.encode()) == pr
    pr2 = fd.Protection("jeremias_sv_ft_ei60", 30, "fachada", dist_mm=1200.0)
    assert fd.Protection.decode(pr2.encode()) == pr2
    assert fd.Protection.decode("nada|1") is None
    s, t = fd.bc3_text(pr, "800x400", 3.0)
    assert "placa rosa" in s and "2 x 15 mm" in t and "UNE-EN 1366-1" in t
    s, t = fd.bc3_text(pr2, "Ø500", 12.0)
    assert "Jeremias SV-FT EI 60" in s and "i→o" in t
    assert pr.short == "EI 60 placa rosa" and pr2.short == "EI 30 Jeremias SV-FT"
