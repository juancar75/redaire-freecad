# SPDX-License-Identifier: GPL-3.0-or-later
"""Accesorios de montaje de los ventiladores de catálogo S&P (CVHT, CHGT, TD-SILENT), con su código por
modelo y sus cotas, sacados de las tablas de accesorios de cada catálogo.

Cada accesorio es opcional (casilla en el ventilador). Los que van en línea con el conducto
(acoplamiento elástico, compuerta antirretorno, enderezador, adaptador rectangular) alargan la boca a
la que se conecta la red: la caja se retira lo que miden, para que el conducto arranque donde acaban.
Viseras, rejillas y persianas solo tienen sentido en la boca libre (la que no lleva conducto).

La pérdida de carga de estos accesorios no viene en los catálogos de cada serie: no se suma al cálculo y se
avisa. Excepción: la persiana de sobrepresión PER-CR, cuya curva ΔP-velocidad trae el catálogo general de
accesorios de montaje de S&P (``PER_CR_DP``): esa sí se suma a la presión que pide la red.
Los accesorios eléctricos (REGUL-2, REB, CONTROL ECOWATT, sondas…) no se ponen: los catálogos no
los asignan por modelo (dependen de la intensidad del motor y del control que se elija).

Fuentes (página impresa del catálogo; entre paréntesis, la del PDF):
  - S&P CVHT: accesorios de montaje, PDF pp. 7-8 (sin número impreso); peso, PDF p. 2.
  - S&P CHGT: accesorios de montaje, pág. 330 (PDF p. 5).
  - S&P TD-SILENT: accesorios de montaje, págs. 30-31 (PDF pp. 11-12).
  - S&P TD-SILENT ECOWATT: su catálogo solo trae accesorios eléctricos (pág. 11 del PDF): sin accesorios.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

#: papel de cada accesorio → (propiedad del ventilador, texto de la casilla)
ROLES: Dict[str, Tuple[str, str]] = {
    "acop_asp": ("AccAcoplamientoAsp", "Acoplamiento elástico en la aspiración"),
    "acop_imp": ("AccAcoplamientoImp", "Acoplamiento elástico en la descarga"),
    "antirretorno": ("AccAntirretorno", "Compuerta antirretorno en la descarga"),
    "enderezador": ("AccEnderezador", "Enderezador / toma de presión en la aspiración"),
    "adaptador_asp": ("AccAdaptadorRectAsp", "Acoplamiento a conducto rectangular en la aspiración"),
    "adaptador_imp": ("AccAdaptadorRectImp", "Acoplamiento a conducto rectangular en la descarga"),
    "visera_asp": ("AccViseraAsp", "Visera con malla en la aspiración (boca libre)"),
    "visera_imp": ("AccViseraImp", "Visera con malla en la descarga (boca libre)"),
    "rejilla_asp": ("AccRejillaAsp", "Rejilla de protección en la aspiración (boca libre)"),
    "rejilla_imp": ("AccRejillaImp", "Rejilla de protección en la descarga (boca libre)"),
    "persiana": ("AccPersiana", "Persiana de sobrepresión en la descarga (boca libre)"),
    "antivib": ("AccAntivibratorios", "Soportes antivibratorios"),
    "tapa": ("AccTapaIntemperie", "Tapa intemperie (instalación en el exterior)"),
    "transicion": ("AccTransicion", "Transición de la boca al primer tramo de conducto"),
}
INLINE = ("acop_asp", "acop_imp", "antirretorno", "enderezador", "adaptador_asp", "adaptador_imp", "transicion")
FREE_ONLY = ("visera_asp", "visera_imp", "rejilla_asp", "rejilla_imp", "persiana")

SRC_CVHT = "S&P CVHT, accesorios de montaje (PDF pp. 7-8)"
SRC_CHGT = "S&P CHGT, accesorios de montaje, pág. 330"
SRC_TD = "S&P TD-SILENT, accesorios de montaje, págs. 30-31"
SRC_PER_CR = ("S&P, catálogo «Accesorios de montaje» (fichero FLEXIREC_FLEXICIR que pasó el técnico, 2026-12-07), "
              "persianas PER-CR, gráfica «Pérdida de carga» (PDF p. 8), digitalizada del trazo vectorial (±1 Pa)")

#: persiana de sobrepresión PER-CR: (velocidad del aire m/s, ΔP Pa), una curva para toda la serie (SRC_PER_CR).
#: La gráfica no dice en qué sección se mide la velocidad: RedAire la toma en la boca circular del ventilador
#: (Ø nominal), que da la mayor velocidad y la mayor ΔP (criterio RedAire, VERIFICAR con S&P).
PER_CR_DP = [(0.0, 0.0), (1.0, 8.2), (2.0, 12.2), (3.0, 14.6), (4.0, 17.7), (5.0, 22.6), (6.0, 29.8), (7.0, 40.0),
             (8.0, 52.2), (9.0, 65.9), (10.0, 82.2), (11.0, 99.5), (12.0, 117.8), (13.0, 138.5), (14.0, 160.3)]


def per_cr_dp(v: float):
    """(ΔP Pa, nota) de la persiana PER-CR a la velocidad v (m/s): interpolación lineal en la curva; por encima
    de 14 m/s (fin de la gráfica), ∝ v² desde el último punto, EXTRAPOLADO."""
    if v <= 0:
        return 0.0, ""
    vs = [p[0] for p in PER_CR_DP]
    if v > vs[-1]:
        return PER_CR_DP[-1][1] * (v / vs[-1]) ** 2, " — EXTRAPOLADO por encima de 14 m/s (ΔP ∝ v²)"
    for (v0, p0), (v1, p1) in zip(PER_CR_DP, PER_CR_DP[1:]):
        if v0 <= v <= v1:
            return p0 + (p1 - p0) * (v - v0) / (v1 - v0), ""
    return PER_CR_DP[-1][1], ""


def accessory_dp(accs: List["Accessory"], positive: bool, q_m3h: float, d_mm: Optional[float] = None):
    """[(código, ΔP Pa, nota)] de los accesorios marcados con ΔP de catálogo (hoy, la persiana PER-CR en la boca
    libre), al caudal q (m³/h) por la boca de Ø d (mm) del ventilador."""
    out = []
    side = connected_side(positive)
    for a in accs:
        if a.role == "persiana" and a.code.startswith("PER-CR") and a.side != side:
            m = re.search(r"-(\d+)$", a.code)
            d = d_mm or (float(m.group(1)) if m else None)       # «PER-CR CHGT/CGT-560» → Ø 560
            if not d:
                continue
            d_mm = d
            v = q_m3h / 3600.0 / (math.pi * (d_mm / 1000.0) ** 2 / 4.0)
            dp, note = per_cr_dp(v)
            out.append((a.code, dp, f"{v:.1f} m/s en la boca Ø{d_mm:.0f}{note}; {SRC_PER_CR}"))
    return out


@dataclass
class Accessory:
    """Un accesorio de un modelo concreto.

    ``side``: «asp», «imp» o «base». ``shape`` y ``dims`` (mm) para dibujarlo:
      - «marco»: marco rectangular ancho × alto × largo (en el sentido del aire); largo None = sin dato.
      - «cilindro»: Ø × largo.
      - «visera»: ancho × alto de la boca, fondo abajo y fondo arriba (caja en cuña).
      - «placa»: placa ancho × alto × espesor (acoplamiento a rectangular).
      - «soporte»: Ø base × alto, ``qty`` unidades bajo la caja.
      - «tapa»: largo × ancho × alto sobre la caja.
      - «»: sin cotas en el catálogo (solo medición).
    """
    role: str
    code: str
    name: str
    side: str
    shape: str
    dims: Tuple[Optional[float], ...]
    default: bool
    source: str
    qty: int = 1
    note: str = ""
    conn: Optional[Tuple[str, float, float]] = None   # boca que deja para el conducto (forma, a, b)

    @property
    def prop(self) -> str:
        return ROLES[self.role][0]

    @property
    def length(self) -> float:
        """Lo que alarga la boca (en línea); 0 si no va en línea o no hay dato."""
        if self.role not in INLINE:
            return 0.0
        if self.shape == "marco":
            return float(self.dims[2] or 0.0)
        if self.shape == "cilindro":
            return float(self.dims[1] or 0.0)
        if self.shape == "placa":
            return float(self.dims[2] or 0.0)
        if self.shape == "transicion":
            return float(self.dims[2])
        return 0.0


# ------------------------------------------------------------------ CVHT (PDF pp. 7-8)
# caja: (ACOP ASP □A, ACOP IMP A (ancho), B (alto), CVD A (alto), B (ancho), CVA □A, PAVZ, peso máx./soporte kg)
CVHT = {
    "9/9": (402, 305, 265, 263, 303, 403, "PAVZ-60 SH 75", 45),
    "10/10": (452, 338, 294, 292, 336, 453, "PAVZ-60 SH 75", 45),
    "12/12": (502, 401, 346, 344, 399, 503, "PAVZ-80 SH 60", 80),
    "15/15": (602, 477, 408, 406, 476, 603, "PAVZ-80 SH 60", 80),
    "18/18": (702, 561, 486, 482, 559, 703, "PAVZ-80 SH 60", 80),
    "20/20": (802, 637, 632, 633, 633, 803, "PAVZ-100 SH 45", 105),
    "22/22": (902, 698, 706, 698, 703, 903, "PAVZ-100 SH 45", 105),
    "25/25": (1002, 802, 806, 799, 803, 1003, "PAVZ-100 SH 60", 105),
    "30/28": (1202, 875, 953, 873, 948, 1203, "PAVZ-100 SH 60", 180),
}
CVHT_ACOP_L = 143.0                      # largo del acoplamiento (cota 143 del plano)
CVHT_VISERA = (275.0, 75.0)              # fondo abajo y arriba (cotas 275 y 75 del plano)
# PAVZ: A (Ø superior), B (largo de la base), C (alto)
PAVZ = {"PAVZ-60 SH 75": (60, 90, 24), "PAVZ-80 SH 60": (80, 120, 27),
        "PAVZ-100 SH 45": (100, 148, 28), "PAVZ-100 SH 60": (100, 148, 28)}
# peso con el motor mayor (kg), características técnicas (PDF p. 2)
CVHT_PESO = {"9/9": 105, "10/10": 132, "12/12": 176, "15/15": 216, "18/18": 294, "20/20": 342,
             "22/22": 360, "25/25": 515, "30/28": 648}
# CHTI (tapa intemperie, solo CVHT-H de descarga horizontal): A × B, alto 44
CHTI = {"9/9": (787, 763), "10/10": (841, 825), "12/12": (963, 949), "15/15": (1096, 1108),
        "18/18": (1284, 1254), "20/20": (1499.5, 1418.5), "22/22": (1642.5, 1546.5),
        "25/25": (1804.5, 1701.5), "30/28": (2009.5, 1918.5)}

# ------------------------------------------------------------------ CHGT (pág. 330)
# Ø: (PER-CR □A, CVD □A, CVD B (fondo abajo), ACOP □A)
CHGT = {
    400: (430, 424, 313.5, 424), 450: (480, 474, 341.5, 474), 500: (530, 524, 369.5, 524),
    560: (587, 584, 403.5, 584), 630: (657, 654, 422.5, 654), 710: (754, 751, 503.8, 751),
    800: (854, 851.5, 560.2, 851), 900: (954, 951.5, 616.2, 951), 1000: (1059, 1056.5, 675, 1056),
    1250: (1279, 1276.5, 798.3, 1276),
}
CHGT_ACOP_L = 130.0                      # cota 130 del plano del ACOP RECT CHGT/CGT F400
CHGT_VISERA_TOP = 70.0                   # cota 70 del plano de la CVD

# ------------------------------------------------------------------ TD-SILENT (págs. 30-31)
# tipo → (MCA código, A largo, ØB) ; MPC (código, ØA, H largo) ; MAR (código, A, B, C) ; MRJ código
TD_MCA = {"250": ("MCA - 250 S", 107, 109), "350": ("MCA - 350 S", 107, 136),
          "500/150": ("MCA - 500/150 S", 121, 163.5), "500/160": ("MCA - 500/160 S", 121, 173.5),
          "800": ("MCA - 800-1000 S", 131.5, 214), "1000": ("MCA - 800-1000 S", 131.5, 214),
          "1300": ("MCA - 1000", 167, 264.5), "2000": ("MCA - 2000", 205, 330)}
TD_MPC = {"250": ("MPC-250 S", 108, 105.5), "350": ("MPC-350 S", 136, 107),
          "500/150": ("MPC-500/150 S", 164, 121), "500/160": ("MPC-500/160 S", 174, 121),
          "800": ("MPC-800-1000 S", 214, 132), "1000": ("MPC-800-1000 S", 214, 132),
          "1300": ("MPC-1000", 265, 164), "2000": ("MPC-2000", 329, 204)}
TD_MAR = {"250": ("MAR - 250-350 S", 264, 180, 33.3, "224 x 140"),
          "350": ("MAR - 250-350 S", 264, 180, 33.3, "224 x 140"),
          "500/150": ("MAR - 500 S", 320, 220, 37, "280 x 180"),
          "500/160": ("MAR - 500 S", 320, 220, 37, "280 x 180"),
          "800": ("MAR - 800-1000 S", 355, 240, 37, "315 x 200"),
          "1000": ("MAR - 800-1000 S", 355, 240, 37, "315 x 200"),
          "1300": ("MAR - 1000", 440, 290, 42, "400 x 250"), "2000": ("MAR - 2000", 540, 355, 52, "500 x 315")}
TD_MRJ = {"250": "MRJ - 250-350 S", "350": "MRJ - 250-350 S", "500/150": "MRJ - 500/150-160 S",
          "500/160": "MRJ - 500/150-160 S", "800": "MRJ - 800-1000 S", "1000": "MRJ - 800-1000 S",
          "1300": "MRJ - 1000", "2000": "MRJ - 2000"}


def _rect(txt: str) -> Tuple[str, float, float]:
    a, b = (float(v) for v in txt.lower().split("x"))
    return ("rectangular", a, b)


def _cvht_key(model: str) -> Optional[str]:
    m = re.search(r"(\d+/\d+)", model or "")
    return m.group(1) if m and m.group(1) in CVHT else None


def _chgt_d(model: str, data: Optional[dict]) -> Optional[int]:
    d = (data or {}).get("diameter_mm")
    if d is None:
        m = re.search(r"-(\d{3,4})-", model or "")
        d = int(m.group(1)) if m else None
    return int(d) if d in CHGT else None


def _td_key(model: str, data: Optional[dict]) -> Optional[str]:
    """«TD-500/150-160 SILENT 3V» + Ø de la boca → «500/150» o «500/160»; «TD-800/200…» → «800»."""
    m = re.match(r"TD-(\d+)/", (model or "").upper())
    if not m:
        return None
    size = m.group(1)
    if size == "500":
        d = int((data or {}).get("diameter_mm") or 150)
        return "500/160" if d == 160 else "500/150"
    return size if size in TD_MCA else None


def accessories(family: str, model: str, data: Optional[dict] = None) -> List[Accessory]:
    """Accesorios de montaje del modelo (lista vacía si la serie no los trae en su catálogo)."""
    fam = (family or "").upper()
    out: List[Accessory] = []
    if "CVHT" in fam:
        k = _cvht_key(model)
        if k is None:
            return out
        asp, iw, ih, vh, vw, va, pavz, pmax = CVHT[k]
        n = k.split("/")[0]
        out += [
            Accessory("acop_asp", f"ACOP RECT F400 {k} ASP", "Acoplamiento elástico rectangular", "asp", "marco",
                      (asp, asp, CVHT_ACOP_L), True, SRC_CVHT),
            Accessory("acop_imp", f"ACOP RECT F400 {k} IMP", "Acoplamiento elástico rectangular", "imp", "marco",
                      (iw, ih, CVHT_ACOP_L), True, SRC_CVHT),
            Accessory("visera_imp", f"CVD-{n}", "Visera con malla de protección (descarga)", "imp", "visera",
                      (vw, vh) + CVHT_VISERA, False, SRC_CVHT),
            Accessory("visera_asp", f"CVA-{n}", "Visera con malla de protección (aspiración)", "asp", "visera",
                      (va, va) + CVHT_VISERA, False, SRC_CVHT),
        ]
        peso = CVHT_PESO[k]
        qty = max(4, math.ceil(peso / pmax))
        out.append(Accessory("antivib", pavz, "Soporte antivibratorio de goma con base metálica", "base", "soporte",
                             PAVZ[pavz], True, SRC_CVHT, qty,
                             f"{qty} ud: criterio RedAire, una por esquina y al menos peso/peso máx. por soporte "
                             f"({peso} kg con el motor mayor / {pmax} kg); VERIFICAR con el peso real"))
        a, b = CHTI[k]
        out.append(Accessory("tapa", f"CHTI-{k}", "Tapa intemperie (CVHT-H, descarga horizontal)", "base", "tapa",
                             (a, b, 44.0), False, SRC_CVHT))
        return out
    if "CHGT" in fam:
        d = _chgt_d(model, data)
        if d is None:
            return out
        per, cvd, cvd_b, acop = CHGT[d]
        return [
            Accessory("acop_asp", f"ACOP RECT CHGT/CGT-{d} F400", "Acoplamiento elástico rectangular", "asp", "marco",
                      (acop, acop, CHGT_ACOP_L), True, SRC_CHGT),
            Accessory("acop_imp", f"ACOP RECT CHGT/CGT-{d} F400", "Acoplamiento elástico rectangular", "imp", "marco",
                      (acop, acop, CHGT_ACOP_L), True, SRC_CHGT),
            Accessory("visera_asp", f"CVD CHGT/CGT-{d}", "Visera con malla (aspiración)", "asp", "visera",
                      (cvd, cvd, cvd_b, CHGT_VISERA_TOP), False, SRC_CHGT),
            Accessory("visera_imp", f"CVD CHGT/CGT-{d}", "Visera con malla (descarga)", "imp", "visera",
                      (cvd, cvd, cvd_b, CHGT_VISERA_TOP), False, SRC_CHGT),
            Accessory("persiana", f"PER-CR CHGT/CGT-{d}", "Persiana de sobrepresión (instalación en paralelo)",
                      "imp", "marco", (per, per, None), False, SRC_CHGT,
                      note="fondo no dado en el catálogo: se dibuja de 50 mm, representativo"),
        ]
    if "TD-SILENT" in fam and "ECOWATT" not in fam:
        k = _td_key(model, data)
        if k is None:
            return out
        mca, a, b = TD_MCA[k]
        mpc, pa, ph = TD_MPC[k]
        mar, ma, mb, mc, duct = TD_MAR[k]
        mrj = TD_MRJ[k]
        return [
            Accessory("antirretorno", mca, "Compuerta antirretorno", "imp", "cilindro", (b, a), True, SRC_TD),
            Accessory("enderezador", mpc, "Enderezador con tomas de presión", "asp", "cilindro", (pa, ph), False, SRC_TD),
            Accessory("adaptador_asp", mar, f"Acoplamiento a conducto rectangular {duct}", "asp", "placa",
                      (ma, mb, mc), False, SRC_TD, conn=_rect(duct)),
            Accessory("adaptador_imp", mar, f"Acoplamiento a conducto rectangular {duct}", "imp", "placa",
                      (ma, mb, mc), False, SRC_TD, conn=_rect(duct)),
            Accessory("rejilla_asp", mrj, "Rejilla de protección (aspiración)", "asp", "", (), False, SRC_TD,
                      note="sin cotas en el catálogo: solo medición"),
            Accessory("rejilla_imp", mrj, "Rejilla de protección (descarga)", "imp", "", (), False, SRC_TD,
                      note="sin cotas en el catálogo: solo medición"),
        ]
    return out


def chosen(accs: List[Accessory], flags: Dict[str, bool]) -> List[Accessory]:
    """Los marcados (``flags``: propiedad → bool; si falta, el valor por defecto del accesorio)."""
    return [a for a in accs if flags.get(a.prop, a.default)]


def connected_side(positive: bool) -> str:
    """Boca con conducto: en impulsión (red positiva) la descarga; en extracción la aspiración."""
    return "imp" if positive else "asp"


def inline_length(accs: List[Accessory], positive: bool) -> float:
    """Lo que alargan la boca conectada los accesorios en línea marcados (mm)."""
    side = connected_side(positive)
    return sum(a.length for a in accs if a.side == side)


def problems(accs: List[Accessory], positive: bool) -> List[str]:
    """Avisos: accesorio de boca libre en la boca con conducto, y ΔP sin dato de catálogo."""
    side = connected_side(positive)
    out = [f"{a.code}: {ROLES[a.role][1].lower()} va en la boca libre, pero esa boca lleva conducto: "
           "no se dibuja" for a in accs if a.role in FREE_ONLY and a.side == side]
    dp = [a.code for a in accs if a.role in INLINE + ("persiana", "visera_asp", "visera_imp", "rejilla_asp", "rejilla_imp")
          and not (a.role in FREE_ONLY and a.side == side) and not a.code.startswith("PER-CR")]
    if dp:
        out.append("Accesorios sin pérdida de carga en el catálogo (" + ", ".join(dict.fromkeys(dp)) +
                   "): no se suman al cálculo; añádela como pérdida adicional si la conoces")
    return out


def initial_flags(accs: List[Accessory], positive: bool) -> Dict[str, bool]:
    """Casillas al elegir el modelo: las de catálogo marcadas por defecto, pero en línea solo en la boca con
    conducto (un acoplamiento en la boca libre no conecta nada)."""
    side = connected_side(positive)
    return {a.prop: bool(a.default and (a.role not in INLINE or a.side == side)) for a in accs}


FRAME_WALL = 20.0          # espesor con el que se dibuja el marco de un acoplamiento (representativo)
PERSIANA_REPR = 50.0       # fondo representativo de la persiana (el catálogo no lo da)


def prims(box, accs: List[Accessory], positive: bool):
    """Sólidos de los accesorios en los ejes de la caja (core.fan_geom.FanBox: x del aire, de la aspiración a la
    descarga; origen en el centro de la caja). Devuelve [(accesorio, tipo, datos)]:
      ("box", (x0, y0, z0, dx, dy, dz)) · ("hollow", (x0, w, h, L, zc)) marco hueco a lo largo de x ·
      ("cyl", (x0, r, L, zc)) cilindro a lo largo de x (L con signo) · ("wedge", (x0, sign, w, h, d_bajo, d_alto, zc)).
    Los de boca libre que caen en la boca con conducto no se dibujan (ver ``problems``)."""
    side_conn = connected_side(positive)
    out = []
    run = {"asp": 0.0, "imp": 0.0}                     # avance desde cada boca hacia fuera
    order = sorted(accs, key=lambda a: (a.role == "transicion", a.role in ("adaptador_asp", "adaptador_imp"),
                                        a.role in FREE_ONLY))
    for a in order:
        if a.side in ("asp", "imp"):
            if a.role in FREE_ONLY and a.side == side_conn:
                continue
            sign = 1.0 if a.side == "imp" else -1.0
            x0 = sign * (box.L / 2 + run[a.side])
            zc = box.outlet[2] if a.side == "imp" else box.inlet[2]
            if a.shape == "marco":
                w, h, L = a.dims
                L = float(L if L is not None else PERSIANA_REPR)
                out.append((a, "hollow", (x0, float(w), float(h), sign * L, zc)))
                run[a.side] += L
            elif a.shape == "cilindro":
                d, L = a.dims
                out.append((a, "cyl", (x0, float(d) / 2, sign * float(L), zc)))
                run[a.side] += float(L)
            elif a.shape == "placa":
                w, h, t = a.dims
                x = x0 if sign > 0 else x0 - t
                out.append((a, "box", (x, -w / 2, zc - h / 2, float(t), float(w), float(h))))
                run[a.side] += float(t)
            elif a.shape == "transicion":
                m, d, L = a.dims
                out.append((a, "loft", (x0, sign, m, d, L, zc)))
                run[a.side] += L
            elif a.shape == "visera":
                w, h, d1, d2 = a.dims
                out.append((a, "wedge", (x0, sign, float(w), float(h), float(d1), float(d2), zc)))
                run[a.side] += float(d1)
        elif a.shape == "soporte":
            dA, dB, c = (float(v) for v in a.dims)
            ins = dB / 2 + 20.0                          # dentro de la huella de la caja (criterio de dibujo)
            pts = [(sx * (box.L / 2 - ins), sy * (box.W / 2 - ins)) for sx in (-1, 1) for sy in (-1, 1)]
            extra = a.qty - 4
            for i in range(max(0, extra)):               # los que pasan de 4, repartidos a lo largo
                t = (i + 1) / (extra + 1)
                pts.append((-box.L / 2 + ins + t * (box.L - 2 * ins), (-1) ** i * (box.W / 2 - ins)))
            for x, y in pts[:a.qty]:
                out.append((a, "box", (x - dB / 2, y - dB / 2, -box.H / 2 - c, dB, dB, c)))
        elif a.shape == "tapa":
            A, B, t = (float(v) for v in a.dims)
            out.append((a, "box", (-A / 2, -B / 2, box.H / 2, A, B, t)))
    return out


# ------------------------------------------------------------------ transición boca → conducto
TRANSITION_ANGLE = 15.0      # grados por cara: criterio RedAire para el largo de la transición (VERIFICAR)
TRANSITION_MIN = 150.0       # mm, largo mínimo (criterio RedAire)


def mouth_section(box, accs: List[Accessory], positive: bool) -> Tuple[str, float, float]:
    """Boca que ve el conducto: la del último accesorio en línea marcado (acoplamiento: su marco; adaptador:
    su conducto rectangular) o la de la caja (TD: circular Ø; cajas: rectangular)."""
    side = connected_side(positive)
    w, h, _ = box.outlet if side == "imp" else box.inlet
    fam = box.family.upper()
    out = ("circular", w, 0.0) if ("TD-SILENT" in fam or "TD EVO" in fam or "CAB" in fam) else ("rectangular", w, h)
    order = sorted((a for a in accs if a.side == side and a.role in INLINE and a.role != "transicion"),
                   key=lambda a: a.role in ("adaptador_asp", "adaptador_imp"))
    for a in order:
        if a.conn is not None:
            out = a.conn
        elif a.shape == "marco":
            out = ("rectangular", float(a.dims[0]), float(a.dims[1]))
    return out


def _span(sec) -> Tuple[float, float]:
    shape, a, b = sec
    return (a, a) if shape == "circular" else (a, b)


def transition(box, accs: List[Accessory], positive: bool, duct) -> Optional[Accessory]:
    """Transición de la boca (``mouth_section``) al primer tramo (``duct``: (forma, a, b) o Section). None si
    la boca y el conducto ya coinciden (misma forma y medida ±5 mm) o no hay conducto."""
    if duct is None:
        return None
    if not isinstance(duct, tuple):
        duct = (duct.shape, float(duct.a), float(duct.b or 0.0))
    if duct[0] == "oval":
        duct = ("rectangular", duct[1], duct[2])     # se dibuja como su rectángulo envolvente
    m = mouth_section(box, accs, positive)
    (mw, mh), (dw, dh) = _span(m), _span(duct)
    if m[0] == duct[0] and abs(mw - dw) <= 5 and abs(mh - dh) <= 5:
        return None
    dmax = max(abs(mw - dw), abs(mh - dh)) / 2
    L = max(TRANSITION_MIN, math.ceil(dmax / math.tan(math.radians(TRANSITION_ANGLE)) / 10) * 10)
    fmt = lambda s: f"Ø{s[1]:.0f}" if s[0] == "circular" else f"{s[1]:.0f}x{s[2]:.0f}"   # noqa: E731
    side = connected_side(positive)
    return Accessory("transicion", f"TR {fmt(m)}/{fmt(duct)}",
                     f"Transición de {fmt(m)} a {fmt(duct)}, largo {L:.0f} mm", side, "transicion",
                     (m, duct, float(L)), False, "criterio RedAire",
                     note=f"largo con {TRANSITION_ANGLE:g}° por cara y {TRANSITION_MIN:.0f} mm como mínimo "
                          "(criterio RedAire, VERIFICAR); chapa del primer tramo")


def fan_set(family: str, model: str, data: Optional[dict], positive: bool, flags: Dict[str, bool],
            box=None, duct=None, free: Optional[str] = None) -> Tuple[List[Accessory], List[Accessory]]:
    """(todos, marcados): los del catálogo y, si hay caja y conducto, la transición (casilla aparte).
    ``free``: lo que lleva la boca libre (``FREE_CHOICES``), que manda sobre sus casillas."""
    accs = accessories(family, model, data)
    if free is not None:
        flags = apply_free(flags, positive, free)
    chosen_ = chosen(accs, flags)
    if box is not None:
        tr = transition(box, chosen_, positive, duct)
        if tr is not None:
            accs.append(tr)
            if flags.get(tr.prop, tr.default):
                chosen_.append(tr)
    return accs, chosen_


# ------------------------------------------------------------------ boca libre: qué lleva
#: opción de la boca libre → papel del accesorio en esa boca («conducto» = acoplamiento a otro conducto)
FREE_CHOICES = ("libre", "conducto", "persiana", "visera", "rejilla")


def free_side(positive: bool) -> str:
    """Boca sin la red: en impulsión/admisión la aspiración; en extracción la descarga."""
    return "asp" if positive else "imp"


def _free_role(choice: str, side: str) -> Optional[str]:
    return {"conducto": f"acop_{side}", "persiana": "persiana" if side == "imp" else None,
            "visera": f"visera_{side}", "rejilla": f"rejilla_{side}"}.get(choice)


def free_options(accs: List[Accessory], positive: bool) -> List[str]:
    """Opciones de la boca libre para este modelo: libre y conducto siempre; persiana (solo descarga),
    visera y rejilla si el catálogo las tiene para esa boca."""
    side = free_side(positive)
    roles = {a.role for a in accs if a.side == side}
    out = ["libre", "conducto"]
    out += [c for c in ("persiana", "visera", "rejilla") if _free_role(c, side) in roles]
    return out


def controlled_props(positive: bool) -> List[str]:
    """Casillas que manda la opción de la boca libre (no se enseñan sueltas)."""
    side = free_side(positive)
    roles = [f"acop_{side}", f"visera_{side}", f"rejilla_{side}"] + (["persiana"] if side == "imp" else [])
    return [ROLES[r][0] for r in roles]


def apply_free(flags: Dict[str, bool], positive: bool, choice: str) -> Dict[str, bool]:
    """Casillas con la opción de la boca libre aplicada (solo el accesorio de esa opción)."""
    out = dict(flags)
    side = free_side(positive)
    for p in controlled_props(positive):
        out[p] = False
    r = _free_role(choice, side)
    if r:
        out[ROLES[r][0]] = True
    return out
