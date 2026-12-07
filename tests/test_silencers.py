# SPDX-License-Identifier: GPL-3.0-or-later
"""Silenciadores circulares S&P SIL-CZ / SIL-CZO: ficha, selección, cálculo y BC3."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import Network, solve  # noqa: E402
from redaire.core import silencers as sil  # noqa: E402
from redaire.core.bc3 import silencer_item  # noqa: E402
from redaire.core.model import Settings  # noqa: E402


def test_catalogo_y_seleccion():
    assert sil.families() == ["S&P SIL-CZ", "S&P SIL-CZO", "Casals SIL-C", "Casals SIL-CN"]
    s = sil.select("S&P SIL-CZ", 8100)
    assert s.dn == 630 and s.length == pytest.approx(945) and 10 < s.dp < 20
    assert s.label == "S&P SIL-CZ 630 L=945" and len(s.attenuation) == 7
    big = sil.select("S&P SIL-CZ", 8100, dn=1000)          # Ø fijo mayor -> menos ΔP
    assert big.dp < s.dp
    assert sil.select("S&P SIL-CZ", 8100, duct_d=800).dn >= 800   # nunca menor que el conducto
    assert sil.select("S&P SIL-CZ", 1e7, dn=400).dp is None       # fuera de ficha


def _net(sil_t=None, dp=0.0):
    st = Settings(shape="circular", circuit_name="EXT-01")
    net = Network.from_lines([((0, 0, 0), (3000, 0, 0)), ((3000, 0, 0), (9000, 0, 0))], st)
    net.set_source((0, 0, 0))
    net.add_terminal((9000, 0, 0), 2250, 20)
    net.add_extra_loss((3000, 0, 0), dp, "Silenciador", "genérica", None, "catálogo", 0.0, None, sil_t)
    return solve(net)


def test_silenciador_entra_en_el_calculo():
    r0 = _net()
    r = _net(("S&P SIL-CZ", None, 1.5))
    fit = [f for f in r.fittings.values() if f.kind == "adicional"][0]
    assert "S&P SIL-CZ" in fit.detail and fit.source.startswith("S&P") and fit.dp > 0
    assert r.fan_dp_required == pytest.approx(r0.fan_dp_required + fit.dp)


def test_partida_bc3():
    it = silencer_item("S&P SIL-CZ 630 L=945", "2/7/20/14/12/8/6")
    assert it.chapter == "RA5" and "630" in it.text and "atenuación" in it.text


def test_atenuacion_por_etiqueta():
    assert sil.attenuation_text("S&P SIL-CZ 630 L=945") == "2/7/20/14/12/8/6"
    assert sil.attenuation_text("otra cosa") == ""


def test_casals_sil_c_y_sil_cn():
    """Fichas Casals SIL-C / SIL-CN que subió el proyectista: atenuación por L/D y ΔP por metro según la velocidad."""
    assert sil.sizes("Casals SIL-C")[0] == 250 and sil.sizes("Casals SIL-CN")[0] == 315
    s = sil.select("Casals SIL-CN", 2000, dn=315, ld=1.5)
    assert s.attenuation[1000] == 23 and s.length == pytest.approx(472.5)
    v = sil.face_velocity(315, 2000)                       # 7,1 m/s
    assert 7.0 < v < 7.2
    assert s.dp == pytest.approx(0.4725 * 10.2, rel=0.08)  # ≈ 10 Pa/m a 7,1 m/s
    assert sil.select("Casals SIL-C", 2000).dn == 315      # automático: el menor con v ≤ 10 m/s
    assert sil.dp_at("Casals SIL-C", 250, 5000)[0] is None  # 28 m/s: fuera de la gráfica
    assert sil.attenuation_text("Casals SIL-C 630 L=1260") == "2/9/25/17/14/10/7"


def test_sil_czo_dp_por_longitud_catalogo_accesorios():
    """Catálogo S&P «Accesorios de montaje» (PDF pp. 18-19): ΔP del SIL-CZO con L = Ø×1 y Ø×2.

    Ejemplo: SIL-CZO 630 a 8.800 m³/h (10 m/s): 18 Pa con L = 630 y 29 Pa con L = 1.260; con L = 945 la media
    (HIPÓTESIS), 23,5 Pa.
    """
    assert sil.dp_at("S&P SIL-CZO", 630, 8800, 1.0)[0] == pytest.approx(18)
    assert sil.dp_at("S&P SIL-CZO", 630, 8800, 2.0)[0] == pytest.approx(29)
    assert sil.dp_at("S&P SIL-CZO", 630, 8800, 1.5)[0] == pytest.approx(23.5)
    assert 1120 in sil.sizes("S&P SIL-CZO") and 1600 in sil.sizes("S&P SIL-CZ")
    dp, note = sil.dp_at("S&P SIL-CZ", 630, 8800, 1.0)      # sin ΔP propia: la del SIL-CZO, avisada
    assert dp == pytest.approx(18) and "HIPÓTESIS" in note
