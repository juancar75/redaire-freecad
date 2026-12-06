# SPDX-License-Identifier: GPL-3.0-or-later
"""Curva del ventilador con el punto de trabajo en el informe (core/fan_chart.py)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import equipment, fan_chart  # noqa: E402


def test_curvas_de_los_modelos_sp():
    for fam in ("S&P CHGT", "S&P CVHT", "S&P TD-SILENT", "S&P TD-SILENT ECOWATT"):
        cat = equipment.families()[fam]
        model = next(iter(cat["models"]))
        assert fan_chart.model_curves(fam, model), fam


def test_svg_con_punto_de_trabajo_y_rpm_escaladas():
    fs = equipment.check_fan("S&P CVHT", "auto", "auto", 9000.0, 250.0)
    assert fs.model and fs.setting
    s = fan_chart.svg(fs.family, fs.model, fs.setting, fs.q, fs.required)
    assert s.startswith("<svg") and "9000 m³/h · 250 Pa" in s and fs.setting in s
    assert fan_chart.svg("S&P CHGT", "no existe", None, 1, 1) == ""


def test_curvas_comprobadas_con_el_selector_sp():
    """Puntos de trabajo de fichas del selector EasyVent de S&P (caudal, presión estática): la curva de RedAire
    da la misma presión (±2 %)."""
    puntos = [("S&P CHGT", "CHGT/4-560-6 (300ºC/2h - 400ºC/2h)", "14°", 3228, 248),
              ("S&P CHGT", "CHGT/4-710-5 (400ºC/2h)", "18°", 9069, 279),
              ("S&P CHGT", "CHGT/4-710-5 (400ºC/2h)", "20°", 11158, 280),
              ("S&P CHGT", "CHGT/4-800-3 (400ºC/2h)", "24°", 19680, 247),
              ("S&P CHAT", "CHAT/4-630-N 3kW (400ºC/2h)", "50 Hz", 11405, 359),
              ("S&P CHAT", "CHAT/6-800-N 3kW (400ºC/2h)", "50 Hz", 13119, 424)]
    for fam, model, setting, q, p in puntos:
        fs = equipment.check_fan(fam, model, setting, q, p)
        assert abs(fs.available - p) <= 0.02 * p, (model, setting, fs.available, p)


def test_serie_chat_n_completa_del_catalogo():
    """CHAT-N completa (catálogo S&P): 4 y 6 polos con curvas a 30-50 Hz, 4/8 polos con dos velocidades; el caudal
    máximo de cada curva de 50 Hz es el de la tabla del catálogo (±3 %), y la 4-630 y la 6-800 siguen con la ficha
    EasyVent."""
    cat = equipment.families()["S&P CHAT"]["models"]
    qmax = {"CHAT/4-400-N": 3380, "CHAT/4-450-N": 4770, "CHAT/4-500-N": 6940, "CHAT/4-710-N": 19570,
            "CHAT/6-560-N": 6370, "CHAT/6-710-N": 13320}     # (4-560 y 6-630: la tabla da más que la curva dibujada)
    for pre, q in qmax.items():
        name = next(n for n in cat if n.startswith(pre + " "))
        last = cat[name]["settings"]["50 Hz"][-1]
        assert last[1] == 0 and abs(last[0] - q) <= 0.03 * q, (name, last)
    assert len(cat) == 15 and sum(1 for m in cat.values() if m.get("two_speed")) == 5
    assert cat["CHAT/4-630-N 3kW (400ºC/2h)"]["page"] == "ficha EasyVent"
    dos = cat["CHAT/4/8-710-N 5,5/1,1kW (400ºC/2h)"]["settings"]
    alta, baja = dos["Alta (1475 rpm)"], dos["Baja (735 rpm)"]
    assert abs(baja[0][1] - alta[0][1] * (735 / 1475) ** 2) < 1          # semejanza p ∝ n²
    fs = equipment.check_fan("S&P CHAT", "auto", "auto", 5000, 300)
    assert fs.status == "CUMPLE" and fs.model.startswith("CHAT/")


def test_casals_box_rlf_comprobado_con_sus_fichas():
    """Casals BOX-RLF (fichas que pasó el proyectista): el punto ErP de cada ficha cae en la curva (±1 %)."""
    erp = {"BOX RLF 500 T4 1,5kW (400ºC/2h)": (5819, 503.9), "BOX RLF 560 T4 2,2kW (400ºC/2h)": (8151, 633.6),
           "BOX RLF 630 T4 4kW (400ºC/2h)": (11638, 799.3), "BOX RLF 710 T4 7,5kW (400ºC/2h)": (16654, 1016.9),
           "BOX RLF 710 T6 2,2kW (400ºC/2h)": (10795, 426.7), "BOX RLF 800 T6 4kW (400ºC/2h)": (15437, 541.5)}
    for model, (q, p) in erp.items():
        fs = equipment.check_fan("Casals BOX-RLF", model, "50 Hz", q, p * 0.98)
        assert fs.status == "CUMPLE" and abs(fs.available - p) <= 0.01 * p, (model, fs.available, p)
    assert equipment.check_fan("Casals BOX-RLF", "auto", "auto", 9000, 500, "400ºC/2h").model.startswith("BOX RLF")


def test_casals_box_rlf_serie_completa():
    """Serie completa: 16 modelos; los derivados llegan al caudal máximo de Casals y lo dicen en su nota."""
    fam = equipment.families()["Casals BOX-RLF"]["models"]
    assert len(fam) == 16
    qmax = {"400 T4 0,75kW": 4890, "450 T4 1,1kW": 6960, "450 T6 0,55kW": 4510, "500 T6 0,55kW": 6300,
            "560 T6 0,75kW": 8680, "630 T6 1,5kW": 12360}
    for k, q in qmax.items():
        md = fam[f"BOX RLF {k} (400ºC/2h)"]
        pts = md["settings"]["50 Hz"]
        assert abs(pts[-1][0] - q) <= 0.01 * q and pts[-1][1] == 0 and "Pida la ficha" in md["note"]
    # dos velocidades: alta = la curva de la ficha; baja por semejanza (Q ∝ n, p ∝ n²)
    md = fam["BOX RLF 560 T4/T8 2,2/0,45kW (400ºC/2h)"]
    hi, lo = md["settings"]["Alta (1430 rpm)"], md["settings"]["Baja (720 rpm)"]
    assert hi == fam["BOX RLF 560 T4 2,2kW (400ºC/2h)"]["settings"]["50 Hz"]
    k = 720 / 1430
    assert abs(lo[0][0] - hi[0][0] * k) <= 1 and abs(lo[0][1] - hi[0][1] * k * k) <= 0.2
    fs = equipment.check_fan("Casals BOX-RLF", "BOX RLF 560 T6 0,75kW (400ºC/2h)", "50 Hz", 5793, 230)
    assert fs.status == "CUMPLE"


def test_fichas_easyvent_zonas_comunes_pasan_por_su_punto_erp():
    """TD EVO 150/200, CAB-150 y CVAB-315 ECOWATT (fichas EasyVent que subió el proyectista): a 10 V la curva
    pasa por el punto ErP de la ficha (±6 %: la CAB-150 da Qnom redondeado a 0,07 m³/s)."""
    from redaire.core import equipment as eq
    from redaire.core import fan_chart
    n = 0
    for fam in ("S&P TD EVO ECOWATT", "S&P CAB ECOWATT", "S&P CVAB ECOWATT"):
        for model, md in eq.families()[fam]["models"].items():
            cur = sorted(fan_chart.model_curves(fam, model, "10 V")["10 V"])
            q, ps = md["erp"]["q_nom_m3h"], md["erp"]["ps"]
            p = next(p0 + (p1 - p0) * (q - q0) / (q1 - q0) for (q0, p0), (q1, p1) in zip(cur, cur[1:]) if q0 <= q <= q1)
            assert abs(p / ps - 1) < 0.06, (model, p, ps)
            assert md["sound"][0]["lwa"]["descarga"]
            n += 1
    assert n == 4


def test_serie_irb_irt_del_catalogo_y_irb_355_ecowatt():
    """IRB/IRT (catálogo S&P, ventilador del centro de transformación): la curva más alta llega al caudal máximo
    de la tabla del catálogo (±2 %) y la potencia máxima coincide (±1,5 %). El IRB-355 ECOWATT pasa a 9,8 V por el
    punto de su ficha (4.924 m³/h a 80 Pa) y la selección automática toma la menor tensión que cumple."""
    from redaire.core import equipment as eq
    from redaire.core import fan_geom as fg
    table = {"IRB/2-180": (510, 63), "IRB/4-355": (5600, 845), "IRB/6-450": (8930, 1416),
             "IRT/4-315 A": (2550, 244), "IRT/4-400 B": (9580, 2142), "IRT/4-450": (10720, 2379)}
    fams = eq.families()
    assert len(fams["S&P IRB"]["models"]) == 11 and len(fams["S&P IRT"]["models"]) == 9
    for model, (qmax, w) in table.items():
        md = fams["S&P " + model[:3]]["models"][model]
        top = list(md["settings"])[-1]
        assert abs(md["q_free"][top] / qmax - 1) < 0.02, model
        assert abs(md["motor_kw"][top] * 1000 / w - 1) < 0.015, model
        assert len(md["sound"]) in (9, 12)
    cur = sorted(fan_chart.model_curves("S&P IRB ECOWATT", "IRB-355 ECOWATT", "9,8 V")["9,8 V"])
    p = next(p0 + (p1 - p0) * (4924 - q0) / (q1 - q0) for (q0, p0), (q1, p1) in zip(cur, cur[1:]) if q0 <= 4924 <= q1)
    assert abs(p - 80) < 12
    fs = eq.check_fan("S&P IRB ECOWATT", "IRB-355 ECOWATT", "auto", 3000, 150)
    assert fs.setting == "6 V" and fs.status == "CUMPLE"
    md = fams["S&P IRB"]["models"]["IRB/4-355"]
    box = fg.fan_box("S&P IRB", "IRB/4-355", md)
    assert box.outlet[:2] == (700.0, 400.0) and box.L == 790.0


def test_ecowatt_eligen_la_menor_tension_que_cumple():
    from redaire.core import equipment as eq
    fs = eq.check_fan("S&P CVAB ECOWATT", "CVAB-315 ECOWATT 4-2450", "auto", 500, 50)
    assert fs.setting == "4 V"
