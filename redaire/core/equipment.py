# SPDX-License-Identifier: GPL-3.0-or-later
"""Equipos con dos ventiladores: recuperadores de calor (catálogos en redaire/catalogs/equipos).

Un recuperador une cuatro redes:

    ventilador de impulsión:  ADMISIÓN (aire exterior) ──▶ equipo ──▶ IMPULSIÓN (locales)
    ventilador de extracción: RETORNO / EXTRACCIÓN     ──▶ equipo ──▶ EXPULSIÓN (exterior)

Cada ventilador tiene que vencer las dos redes que mueve, en serie. La curva del catálogo es
la **presión estática disponible** fuera del equipo con la filtración elegida (las pérdidas
internas de filtros e intercambiador ya están descontadas; en Luymar es HIPÓTESIS, ver el
JSON). Por tanto:

    ΔP necesaria = ΔP crítica de la red de entrada + ΔP crítica de la red de salida
    margen       = presión disponible a ese caudal − ΔP necesaria   (≥ 0: cumple)

Las curvas son puntos (caudal m³/h, presión Pa) leídos del catálogo; entre puntos se
interpola linealmente. Fuera del tramo dibujado no se extrapola: FUERA DE CURVA.
"""
from __future__ import annotations

import json
import re
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

EQUIP_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs", "equipos")
_CACHE: Dict[str, dict] = {}

# Caudal expulsado a partir del cual el RITE (IT 1.2.4.5.2) exige recuperar calor: 0,28 m³/s desde el
# RD 178/2021 (antes 0,5 m³/s)
RITE_RECOVERY_M3S = 0.28
RITE_RECOVERY_Q = RITE_RECOVERY_M3S * 3600.0     # 1008 m³/h
RITE_RECOVERY_TXT = "0,28 m³/s (1008 m³/h, RITE IT 1.2.4.5.2 según RD 178/2021)"
RITE_TABLE_NOTE = ("RITE consolidado tras el RD 178/2021: la tabla 2.4.5.1 solo es exigible en piscinas "
                   "climatizadas (IT 1.2.4.5.2.3, > 6.000 h); en el resto, la unidad cumple el Reglamento (UE) "
                   "1253/2014 (IT 1.2.4.5.2.1 y 2)")
# RITE IT 1.2.4.5.2, tabla 2.4.5.1 (consolidado tras el RD 178/2021, mismos valores que en 2007; desde 2021 solo
# se exige en piscinas climatizadas, IT 1.2.4.5.2.3, con la fila de > 6.000 h): eficiencia mínima en calor
# sensible sobre el aire exterior (%) / pérdida de presión máxima (Pa), por horas anuales de
# funcionamiento (filas) y caudal de aire exterior en m³/s (columnas >0,28-1,5, >1,5-3, >3-6, >6-12, >12)
RITE_HOURS = (2000, 4000, 6000, float("inf"))
RITE_Q = (1.5, 3.0, 6.0, 12.0, float("inf"))
RITE_TABLE = (
    ((40, 100), (44, 120), (47, 140), (55, 160), (60, 180)),
    ((44, 140), (47, 160), (52, 180), (58, 200), (64, 220)),
    ((47, 160), (50, 180), (55, 200), (64, 220), (70, 240)),
    ((50, 180), (55, 200), (60, 220), (70, 240), (75, 260)),
)
# Reglamento (UE) 1253/2014, anexo III, UVNR bidireccionales desde 2018: eficiencia térmica mínima
# y SFPint_limit = base + E - 300·qnom/2 - F (qnom < 2 m³/s) o base2 + E - F (qnom >= 2 m³/s),
# con E = (ηt - η_min)·3000 si ηt >= η_min. «doble_circuito» = batería de doble circuito.
ERP_NRVU = {"otro": (0.73, 1100, 800), "doble_circuito": (0.68, 1600, 1300)}
# Desequilibrio entre impulsión y extracción a partir del cual se avisa (criterio propio)

SIDES = {  # lado del equipo -> (tipo de red de entrada, tipo de red de salida)
    "impulsion": ("admision", "impulsion"),
    "extraccion": (("retorno", "extraccion"), "expulsion"),
}


def families() -> Dict[str, dict]:
    """Catálogos de equipos por familia ('Luymar UR-EC', 'ARFIT ECOEVO 3'...), leídos una vez, con los ventiladores
    de la biblioteca propia (core/userlib): una familia propia que se llama como una de serie suma sus modelos a
    ella, y un modelo propio con el mismo nombre que uno de serie lo sustituye (su curva manda)."""
    if not _CACHE:
        for fn in sorted(os.listdir(EQUIP_DIR)):
            if fn.endswith(".json"):
                with open(os.path.join(EQUIP_DIR, fn), encoding="utf-8") as f:
                    c = json.load(f)
                _CACHE[c["family"]] = c
        from . import userlib
        for path in userlib.files("ventiladores"):
            try:
                c = userlib.read(path)
            except (OSError, ValueError):
                continue
            fam, models = c.get("family"), {m: md for m, md in (c.get("models") or {}).items() if "settings" in md}
            if not fam or not models:
                continue
            base = _CACHE.get(fam)
            if base is None:
                _CACHE[fam] = dict(c, models=models, user=True)
            elif base.get("adjust") != "rpm":
                base["models"] = dict(base["models"], **models)
    return _CACHE


def available_pressure(curve: List[List[float]], q: float) -> Optional[float]:
    """Presión disponible (Pa) a caudal q interpolando la curva; None fuera del tramo dibujado."""
    pts = sorted(curve)
    if not pts or q < pts[0][0] - 1e-6 or q > pts[-1][0] + 1e-6:
        return None
    for (q0, p0), (q1, p1) in zip(pts, pts[1:]):
        if q0 <= q <= q1:
            return p0 if q1 == q0 else p0 + (p1 - p0) * (q - q0) / (q1 - q0)
    return pts[-1][1]


@dataclass
class FanCheck:
    """Comprobación de un ventilador del equipo frente a sus dos redes."""
    side: str                         # impulsion | extraccion
    filters: str
    q: Optional[float] = None         # m³/h que mueve (el de la red de salida)
    q_in: Optional[float] = None      # m³/h de la red de entrada (debería coincidir)
    dp_in: Optional[float] = None     # Pa de la red de entrada (crítico)
    dp_out: Optional[float] = None    # Pa de la red de salida (crítico)
    available: Optional[float] = None
    status: str = "PENDIENTE"
    notes: List[str] = field(default_factory=list)

    @property
    def required(self) -> Optional[float]:
        """ΔP que tiene que dar el ventilador: suma de las dos redes (None si falta alguna)."""
        if self.dp_out is None:
            return None
        return (self.dp_in or 0.0) + self.dp_out

    @property
    def margin(self) -> Optional[float]:
        """Presión disponible menos necesaria (Pa); None si no se puede calcular."""
        if self.available is None or self.required is None:
            return None
        return self.available - self.required


@dataclass
class RecoveryResult:
    """Resultado de un recuperador: modelo, los dos ventiladores, equilibrado y RITE."""
    family: str
    model: Optional[str]
    fans: Dict[str, FanCheck]
    notes: List[str] = field(default_factory=list)
    source: str = ""

    @property
    def status(self) -> str:
        """CUMPLE si los dos ventiladores cumplen; si no, el peor estado."""
        st = [f.status for f in self.fans.values()]
        for bad in ("PENDIENTE", "FUERA DE CURVA", "NO CUMPLE"):
            if bad in st:
                return bad
        return "CUMPLE"


def _check_fan(model_data: dict, side: str, filters: str, net_in, net_out) -> FanCheck:
    """Rellena un FanCheck con las redes (q_total, dp_critical) y la curva del modelo."""
    fc = FanCheck(side, filters)
    if net_out is None:
        fc.notes.append(f"Falta la red de {SIDES[side][1]}")
        return fc
    fc.q, fc.dp_out = net_out.q_total, net_out.dp_critical
    if net_in is not None:
        fc.q_in, fc.dp_in = net_in.q_total, net_in.dp_critical
        if net_in.dp_critical is None:
            fc.notes.append("La red de entrada está INCOMPLETA")
            return fc
        if fc.q and abs(fc.q_in - fc.q) > 0.02 * fc.q:
            fc.notes.append(f"Caudal de entrada {fc.q_in:.0f} ≠ salida {fc.q:.0f} m³/h: se usa el de salida")
    else:
        fc.notes.append("Sin red de entrada: se cuenta 0 Pa (toma o descarga directa en el equipo)")
    if fc.dp_out is None:
        fc.notes.append("La red de salida está INCOMPLETA")
        return fc
    curve = model_data["curves"].get(filters)
    if curve is None:
        fc.status = "PENDIENTE"
        fc.notes.append(f"El catálogo no tiene curva con filtración {filters}")
        return fc
    fc.available = available_pressure(curve, fc.q)
    if fc.available is None:
        fc.status = "FUERA DE CURVA"
        fc.notes.append(f"{fc.q:.0f} m³/h fuera del tramo de curva ({curve[0][0]}–{curve[-1][0]} m³/h)")
    else:
        fc.status = "CUMPLE" if fc.margin >= 0 else "NO CUMPLE"
        speeds = model_data.get("speed_curves", {}).get(filters)
        if speeds and fc.status == "CUMPLE":   # velocidad mínima de consigna que basta
            for sp, cv in speeds.items():       # en el JSON van de menor a mayor
                a = available_pressure(cv, fc.q)
                if a is not None and a >= fc.required:
                    fc.notes.append(f"Basta con la consigna {sp} ({a:.0f} Pa disponibles)")
                    break
    if model_data.get("note"):
        fc.notes.append(model_data["note"])
    return fc


def check(family: str, model: Optional[str], filt_sup: str, filt_ext: str, nets: dict,
          hours: Optional[float] = None) -> RecoveryResult:
    """Comprueba un recuperador con sus redes.

    ``nets``: {'impulsion': Result|None, 'admision': ..., 'retorno': ..., 'expulsion': ...}
    (la de extracción puede venir como 'retorno' o 'extraccion'). ``model`` None o 'auto' =
    elegir el modelo más pequeño (por caudal nominal) que cumpla los dos ventiladores.
    """
    cat = families()[family]
    ext_in = nets.get("retorno") or nets.get("extraccion")
    if not model or model == "auto":
        res = None
        for name in sorted(cat["models"], key=lambda m: cat["models"][m]["q_nominal"]):
            res = check(family, name, filt_sup, filt_ext, nets, hours)
            if res.status == "CUMPLE":
                res.notes.insert(0, "Modelo elegido automáticamente: el más pequeño que cumple")
                return res
        if res is not None:
            res.notes.insert(0, "Ningún modelo cumple: se muestra el mayor")
            return res
    md = cat["models"][model]
    fans = {"impulsion": _check_fan(md, "impulsion", filt_sup, nets.get("admision"), nets.get("impulsion")),
            "extraccion": _check_fan(md, "extraccion", filt_ext, ext_in, nets.get("expulsion"))}
    out = RecoveryResult(family, model, fans, source=cat["source"])
    q_sup, q_ext = fans["impulsion"].q, fans["extraccion"].q
    from .une_en16798 import BALANCE_TEXT, balance_category
    ab, ratio = balance_category(q_sup, q_ext)
    if ratio is not None:
        out.notes.append(f"Equilibrado de caudales (UNE-EN 16798-3, tabla 15): {ab}, {BALANCE_TEXT[ab]}; "
                         f"extracción/impulsión = {ratio:.2f}".replace(".", ","))
    out.notes += regulation_notes(md, cat, q_sup, q_ext, hours)
    out.notes.append(cat.get("curve_basis", ""))
    return out


def rite_recovery_min(hours: float, q_outdoor_m3h: float):
    """(eficiencia mínima %, ΔP máxima Pa) de la tabla 2.4.5.1 del RITE, o None fuera de su rango (la tabla empieza
    en > 0,5 m³/s)."""
    q = q_outdoor_m3h / 3600.0
    if q <= 0.5 or hours is None or hours <= 0:
        return None
    i = next(k for k, h in enumerate(RITE_HOURS) if hours <= h)
    j = next(k for k, lim in enumerate(RITE_Q) if q <= lim)
    return RITE_TABLE[i][j]


def erp_sfp_limit(eta: float, q_m3s: float, hrs: str = "otro", f: float = 0.0) -> float:
    """SFPint_limit (W/(m³/s)) del Reglamento 1253/2014 desde 2018 para una UVNR bidireccional."""
    eta_min, base, base2 = ERP_NRVU[hrs]
    e = (eta - eta_min) * 3000 if eta >= eta_min else 0.0
    return (base + e - 300 * q_m3s / 2 - f) if q_m3s < 2 else (base2 + e - f)


def regulation_notes(md: dict, cat: dict, q_out: Optional[float], q_exp: Optional[float],
                     hours: Optional[float]) -> List[str]:
    """Comprobaciones de RITE IT 1.2.4.5.2 y ErP 1253/2014 con los datos del fabricante."""
    notes = []
    eff = md.get("efficiency_rite_pct")
    basis = cat.get("efficiency_basis", "")
    if q_exp and q_exp > RITE_RECOVERY_Q:
        notes.append(f"Expulsión {q_exp:.0f} m³/h > {RITE_RECOVERY_TXT}: exige recuperar calor")
    elif q_exp:
        notes.append(f"Expulsión {q_exp:.0f} m³/h ≤ {RITE_RECOVERY_TXT}: no obliga a recuperar (se recupera igual)")
    if q_out and q_out > RITE_RECOVERY_Q:
        notes.append("RITE IT 1.2.4.5.2.2: la unidad de ventilación bidireccional cumple el diseño ecológico "
                     "(Reglamento (UE) 1253/2014, abajo) y el proyecto indica su clase energética y su ficha de producto")
        if hours and rite_recovery_min(hours, q_out) is not None:
            emin, dpmax = rite_recovery_min(hours, q_out)
            qs = f"{q_out / 3600:.2f}".replace(".", ",")
            head = (f"RITE tabla 2.4.5.1, de referencia ({hours:.0f} h/año, aire exterior {qs} m³/s): "
                    f"eficiencia ≥ {emin} %, ΔP del recuperador ≤ {dpmax} Pa ({RITE_TABLE_NOTE})")
            if eff is None:
                notes.append(head + "; eficiencia del fabricante PENDIENTE")
            else:
                ok = "CUMPLE" if eff >= emin else "NO CUMPLE"
                notes.append(head + f"; fabricante {eff:g} % → {ok}".replace(".", ","))
            notes.append(f"RITE: ΔP del recuperador ≤ {dpmax} Pa: el catálogo no la da por separado "
                         "(va dentro de la curva de presión disponible); pedir al fabricante")
    if eff is not None and basis:
        notes.append("Eficiencia usada: " + basis)
    eta = md.get("efficiency_pct")
    hrs = cat.get("hrs_type", "otro")
    if eta is not None and hrs in ERP_NRVU:
        emin = ERP_NRVU[hrs][0] * 100
        notes.append(f"ErP 1253/2014 (UVNR bidireccional, 2018): eficiencia térmica {eta:g} % "
                     f"{'≥' if eta >= emin else '<'} {emin:g} % → {'CUMPLE' if eta >= emin else 'NO CUMPLE'}"
                     .replace(".", ","))
    if md.get("sfp_int") is not None and md.get("erp_q_nom_m3s") and eta is not None:
        lim = erp_sfp_limit(eta / 100, md["erp_q_nom_m3s"], hrs)
        ok = md["sfp_int"] <= lim
        notes.append(f"ErP SFPint declarado {md['sfp_int']:.0f} W/(m³/s) {'≤' if ok else '>'} límite "
                     f"{lim:.0f} (filtros de la configuración de referencia, F = 0) → "
                     + ("CUMPLE" if ok else "AVISO: no cuadra con el límite; consultar al fabricante"))
    return notes


def summary_rows(r: RecoveryResult) -> List[List[str]]:
    """Filas (concepto, valor) para mostrar el resultado del recuperador."""
    def f(x, nd=0):
        """Número redondeado o PENDIENTE."""
        return "PENDIENTE" if x is None else f"{x:.{nd}f}"
    rows = [["Equipo", f"{r.family} {r.model or '-'}"], ["Estado", r.status]]
    for side, fc in r.fans.items():
        name = "Impulsión" if side == "impulsion" else "Extracción"
        rows += [[f"{name}: filtración", fc.filters],
                 [f"{name}: caudal (m³/h)", f(fc.q)],
                 [f"{name}: ΔP red de entrada + salida (Pa)", f"{f(fc.dp_in)} + {f(fc.dp_out)} = {f(fc.required)}"],
                 [f"{name}: presión disponible (Pa)", f(fc.available)],
                 [f"{name}: margen (Pa)", f(fc.margin)],
                 [f"{name}: estado", fc.status]]
        rows += [[f"{name}: nota", n] for n in fc.notes]
    rows += [["Nota", n] for n in r.notes if n]
    rows.append(["Fuente", r.source])
    return rows


# ================================================================= ventiladores de catálogo
@dataclass
class FanSelection:
    """Ventilador de catálogo de una red: modelo, ajuste (ángulo o rpm) y su punto."""
    family: str
    model: Optional[str]
    setting: Optional[str]          # '24°' (CHGT) o '1300 rpm' (CVHT)
    q: float
    required: Optional[float]
    available: Optional[float] = None
    motor_kw: Optional[float] = None
    status: str = "PENDIENTE"
    notes: List[str] = field(default_factory=list)
    source: str = ""

    @property
    def margin(self) -> Optional[float]:
        """Presión disponible menos necesaria (Pa)."""
        if self.available is None or self.required is None:
            return None
        return self.available - self.required


def fan_families(kind: str = "ventilador") -> List[str]:
    """Familias de catálogo de un tipo ('ventilador' o 'recuperador')."""
    return sorted(k for k, c in families().items() if c.get("kind") == kind)


def _rpm_pressure(md: dict, n: float, q: float) -> Optional[float]:
    """Presión estática a n rpm y caudal q.

    Usa la curva dibujada de rpm más cercana (o la de referencia) y la lleva a n rpm por
    semejanza: Q ∝ n, p ∝ n². Si n coincide con una curva dibujada, es esa curva tal cual.
    """
    drawn = {float(k): v for k, v in md.get("rpm_curves", {}).items()} or {float(md["rpm_ref"]): md["curve"]}
    n0 = min(drawn, key=lambda k: abs(k - n))
    p0 = available_pressure(drawn[n0], q * n0 / n)
    return None if p0 is None else p0 * (n / n0) ** 2


def _select_rpm(md: dict, q: float, dp: float):
    """rpm mínimas (de 50 en 50) que dan dp a caudal q dentro del tramo dibujado; None si no hay."""
    lo, hi = md["rpm_range"]
    n = int(lo // 50 * 50)
    while n <= hi:
        if n >= lo:
            p = _rpm_pressure(md, n, q)
            if p is not None and p >= dp:
                return n, p
        n += 50
    return None


def _check_one(cat: dict, name: str, setting: Optional[str], q: float, dp: float) -> FanSelection:
    """Comprueba un modelo concreto (ajuste fijo o 'auto' = el menor que cumple)."""
    md = cat["models"][name]
    fs = FanSelection(cat["family"], name, None, q, dp, source=cat["source"])
    if cat.get("adjust") == "rpm":
        if setting and setting != "auto":
            n = float(setting.split()[0])
            fs.setting, fs.available = f"{n:.0f} rpm", _rpm_pressure(md, n, q)
        else:
            sel = _select_rpm(md, q, dp)
            if sel:
                fs.setting, fs.available = f"{sel[0]} rpm", sel[1]
            else:
                fs.setting, fs.available = f"{md['rpm_range'][1]} rpm", _rpm_pressure(md, md["rpm_range"][1], q)
        if cat.get("pending"):
            fs.notes.append(cat["pending"] + f" Motores del modelo: {md['motor_kw_range'][0]}–{md['motor_kw_range'][1]} kW.")
    else:
        angles = list(md["settings"])
        cands = angles if not setting or setting == "auto" else [setting]
        for a in cands:
            p = available_pressure(md["settings"][a], q)
            fs.setting, fs.available, fs.motor_kw = a, p, md.get("motor_kw", {}).get(a)
            if p is not None and p >= dp:
                break
    if fs.available is None:
        fs.status = "FUERA DE CURVA"
        fs.notes.append(f"{q:.0f} m³/h fuera del tramo dibujado de la curva a {fs.setting}")
    else:
        fs.status = "CUMPLE" if fs.margin >= 0 else "NO CUMPLE"
    if md.get("note"):
        fs.notes.append(md["note"])
    return fs


def _temp_ok(have: str, want: str) -> bool:
    """¿La certificación de la ficha («300ºC/2h - 400ºC/2h», «400ºC/2h») cubre la pedida? Un ventilador de 400 ºC
    sirve donde se pide 300 ºC (F400 ⊃ F300, UNE-EN 12101-3) con el mismo tiempo o más."""
    import re
    def parse(t):
        return [(int(a), float(b.replace(",", "."))) for a, b in re.findall(r"(\d{3})\s*º?\s*C\s*/\s*(\d+(?:[.,]\d+)?)\s*h", t)]
    w = parse(want)
    if not w:
        return want in have
    return any(t >= w[0][0] and h >= w[0][1] for t, h in parse(have))


def check_fan(family: str, model: Optional[str], setting: Optional[str], q: float,
              dp: Optional[float], temperature: Optional[str] = None) -> FanSelection:
    """Ventilador de catálogo para una red de caudal q (m³/h) y ΔP necesaria dp (Pa).

    ``model`` 'auto' = el primero que cumple, de menor a mayor tamaño (y, en CHGT, con la
    temperatura de desenfumado pedida). ``setting`` 'auto' = el menor ángulo o rpm que cumple.
    """
    cat = families()[family]
    if dp is None:
        return FanSelection(family, model, setting, q, None, notes=["La red está INCOMPLETA"], source=cat["source"])
    names = list(cat["models"])
    if temperature and temperature != "-":
        names = [n for n in names if _temp_ok(cat["models"][n].get("temperature", temperature), temperature)]
    if model and model != "auto":
        return _check_one(cat, model, setting, q, dp)
    def size(n):
        """Clave de tamaño: diámetro (CHGT) o caudal máximo de catálogo (CVHT)."""
        md = cat["models"][n]
        return (md.get("diameter_mm") or md.get("q_range_catalog", [0, 0])[1], md.get("poles", 0) * -1)
    last = None
    for n in sorted(names, key=size):
        last = _check_one(cat, n, "auto", q, dp)
        if last.status == "CUMPLE":
            last.notes.insert(0, "Modelo elegido automáticamente: el más pequeño que cumple")
            return last
    if last is None:
        return FanSelection(family, None, None, q, dp, notes=["Ningún modelo con esa temperatura"], source=cat["source"])
    last.notes.insert(0, "Ningún modelo cumple: se muestra el mayor")
    return last


def fan_max_pressure(family: str, model: Optional[str], setting: Optional[str]) -> Optional[float]:
    """Presión estática máxima (Pa) de la curva del ventilador elegido (a caudal nulo o el primer punto dibujado):
    la mayor que puede ver la red, para elegir su clase de presión de construcción. Sin ajuste conocido, la
    mayor de todas sus curvas (del lado seguro). None si no hay datos."""
    md = ((families().get(family) or {}).get("models") or {}).get(model or "")
    if not md:
        return None
    if (families().get(family) or {}).get("adjust") == "rpm":
        try:
            n = float(str(setting).split()[0])
        except (TypeError, ValueError):
            n = float(md.get("rpm_range", [0, md.get("rpm_ref", 0)])[1] or md.get("rpm_ref", 0))
        drawn = {float(k): v for k, v in md.get("rpm_curves", {}).items()} or {float(md["rpm_ref"]): md["curve"]}
        n0 = min(drawn, key=lambda k: abs(k - n))
        return max(p for _q, p in drawn[n0]) * (n / n0) ** 2
    curves = md.get("settings", {})
    pts = curves.get(setting) if setting in curves else [x for c in curves.values() for x in c]
    return max((p for _q, p in pts), default=None)


def fan_rows(fs: FanSelection) -> List[List[str]]:
    """Filas (concepto, valor) del ventilador de catálogo para el Resumen."""
    def f(x):
        """Número redondeado o PENDIENTE."""
        return "PENDIENTE" if x is None else f"{x:.0f}"
    rows = [["Ventilador de catálogo", f"{fs.family} {fs.model or '-'} {fs.setting or ''}".strip()],
            ["Ventilador: estado", fs.status],
            ["Ventilador: Pa necesarios / disponibles / margen", f"{f(fs.required)} / {f(fs.available)} / {f(fs.margin)}"]]
    if fs.motor_kw is not None:
        rows.append(["Ventilador: motor (kW, tabla ErP)", f"{fs.motor_kw:g}"])
        from .une_en16798 import sfp, sfp_category
        p = sfp(fs.q, fs.motor_kw * 1000)
        if p is not None:
            rows.append(["Ventilador: SFP con la potencia nominal del motor (UNE-EN 16798-3)",
                         f"≤ {p:.0f} W/(m³/s) → {sfp_category(p)} como máximo (cota: la potencia absorbida "
                         "real es menor)"])
    rows += [["Ventilador: nota", n] for n in fs.notes]
    rows.append(["Ventilador: fuente", fs.source])
    return rows


# ---------------------------------------------------------------- fancoil
@dataclass
class FancoilCheck:
    speed: str
    q_nom: Optional[float]
    esp: Optional[float]
    q: float
    dp: Optional[float]
    ok: Optional[bool]
    text: str
    water: str = ""            # agua de la batería (catálogo) a esa velocidad
    cooling: Optional[dict] = None   # frío al caudal de la red (tablas del fabricante), ver fancoil_cooling
    heating: Optional[dict] = None   # calor al caudal de la red, ver fancoil_heating


def fancoil_catalogs() -> Dict[str, dict]:
    """Catálogos de fancoils (catalogs/fancoils/*.json): {modelo: datos + fabricante y serie}."""
    import glob
    import json
    import os
    out = {}
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs", "fancoils")
    for p in sorted(glob.glob(os.path.join(base, "*.json"))):
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        for k, m in d.get("models", {}).items():
            out[k] = dict(m, fabricante=d.get("fabricante", ""), serie=d.get("serie", ""),
                          fuente=next(iter(d.get("fuentes", {}).values()), ""),
                          condiciones=d.get("condiciones", {}))
    return out


FANCOIL_AIR = ("27/19", "25/18", "22/16")          # aire a la entrada, °C BS/BH (tablas del fabricante)
FANCOIL_WATER = ("7/12", "6/11", "8/13", "9/14")   # agua entrada/salida, °C


# aire a la entrada en calor, °C: «tabla» = la de la tabla del fabricante (FWD-AT 22 °C, FWD-AF 20 °C)
FANCOIL_HEAT_AIR = ("tabla", "20", "22")
FANCOIL_HEAT_WATER = ("50/45", "60/50", "70/60", "90/70")


def _tables(kind: str):
    """Tablas de capacidad de catalogs/fancoils/<kind>/*.json (kind: frio | calor)."""
    import glob
    import json
    import os
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs", "fancoils", kind)
    out = []
    for p in sorted(glob.glob(os.path.join(base, "*.json"))):
        with open(p, encoding="utf-8") as fh:
            out.append(json.load(fh))
    return out


def _interp(kind: str, model: str, q: float, air: str, water: str):
    """(valores interpolados al caudal q, tabla, nota) o None. Sin extrapolar: fuera de rango, el extremo."""
    m = re.match(r"(FWD\d+)(A[FT])?", model or "")
    for t in _tables(kind):
        if t.get("aplica") and (not m or m.group(2) != t["aplica"]):
            continue
        rows = t.get("tablas", {}).get(m.group(1) if m else model, {}).get(air, {}).get(water)
        if not rows:
            continue
        rows = sorted(rows)
        note = ""
        if q <= rows[0][0] or q >= rows[-1][0]:
            r = rows[0] if q <= rows[0][0] else rows[-1]
            vals = list(r[1:])
            if abs(q - r[0]) > 1e-6:
                note = f"caudal fuera de la tabla ({rows[0][0]}-{rows[-1][0]} m3/h): valores a {r[0]} m3/h, sin extrapolar"
        else:
            for a, b in zip(rows, rows[1:]):
                if a[0] <= q <= b[0]:
                    k = (q - a[0]) / (b[0] - a[0])
                    vals = [x + k * (y - x) for x, y in zip(a[1:], b[1:])]
                    break
        return vals, t, note
    return None


def fancoil_cooling(model: str, q: float, air: str = "27/19", water: str = "7/12") -> Optional[dict]:
    """Frío del fancoil de catálogo al caudal de aire ``q`` (m3/h), interpolando en las tablas de
    capacidad del fabricante (catalogs/fancoils/frio/*.json; Daikin FWD-AT/AF: 4TW60222-1 hojas A-C).

    Devuelve {total_kw, sensible_kw, agua_l_h, dp_kpa, q, aire, agua, fuente, nota} o None si el modelo
    no tiene tabla. Fuera del rango de caudales de la tabla no se extrapola: se da el extremo y la nota
    lo dice."""
    got = _interp("frio", model, q, air, water)
    if got is None:
        return None
    vals, t, note = got
    return {"total_kw": vals[0] / 1000.0, "sensible_kw": vals[1] / 1000.0, "agua_l_h": vals[2],
            "dp_kpa": vals[3], "q": q, "aire": air, "agua": water,
            "fuente": f"{t.get('fabricante', '')} {t.get('hojas', {}).get(air, '')}".strip(), "nota": note}


def fancoil_heating(model: str, q: float, air: str = "tabla", water: str = "50/45") -> Optional[dict]:
    """Calor del fancoil al caudal ``q`` (tablas catalogs/fancoils/calor; Daikin FWD-AT: 4TW60222-1_B,
    hoja 5/7, aire 22 °C; FWD-AF, batería adicional: 4TW60222-1_C, hoja 6/7, aire 20 °C). Cada tabla es a
    una sola temperatura de aire: si la pedida no está, se usa la de la tabla. None si no hay tabla."""
    got = None if air == "tabla" else _interp("calor", model, q, air, water)
    if got is None:                               # la temperatura de aire de la tabla del modelo
        for a in ("22", "20"):
            got = _interp("calor", model, q, a, water)
            if got is not None:
                air = a
                break
    if got is None:
        return None
    vals, t, note = got
    return {"kw": vals[0] / 1000.0, "agua_l_h": vals[1], "dp_kpa": vals[2], "q": q, "aire": air, "agua": water,
            "fuente": f"{t.get('fabricante', '')} {t.get('hojas', {}).get(air, '')}".strip(), "nota": note}


def heating_text(c: Optional[dict]) -> str:
    if not c:
        return ""
    f = lambda x, d=2: f"{x:.{d}f}".replace(".", ",")
    out = (f"calor a {c['q']:.0f} m3/h (aire {c['aire']} °C, agua {c['agua']} °C): {f(c['kw'])} kW, "
           f"{c['agua_l_h']:.0f} l/h, {f(c['dp_kpa'], 1)} kPa ({c['fuente']})")
    return out + (f"; {c['nota']}" if c["nota"] else "")


def cooling_text(c: Optional[dict]) -> str:
    if not c:
        return ""
    f = lambda x, d=2: f"{x:.{d}f}".replace(".", ",")
    out = (f"frío a {c['q']:.0f} m3/h (aire {c['aire']} °C, agua {c['agua']} °C): {f(c['total_kw'])} kW total, "
           f"{f(c['sensible_kw'])} kW sensible, {c['agua_l_h']:.0f} l/h, {f(c['dp_kpa'], 1)} kPa ({c['fuente']})")
    return out + (f"; {c['nota']}" if c["nota"] else "")


def fancoil_speeds(model: str):
    """[(nombre, caudal m3/h, presión disponible Pa)] del modelo de catálogo."""
    m = fancoil_catalogs().get(model)
    return [(v["nombre"], v.get("q"), v.get("esp")) for v in (m or {}).get("velocidades", [])]


def fancoil_water(model: str, speed: str) -> str:
    """Caudal de agua y ΔP de la batería a esa velocidad (o PENDIENTE)."""
    m = fancoil_catalogs().get(model)
    if not m:
        return ""
    if "frio" not in m:
        return f"{m.get('tubos', '?')} tubos; agua de la batería PENDIENTE ({m.get('pendiente', 'sin datos')})"
    c = lambda x: f"{x:g}".replace(".", ",")
    f, h = m["frio"], m.get("calor", {})
    out = (f"{m['tubos']} tubos; frío {c(f['kw_total'][speed])} kW, {c(f['agua_l_h'][speed])} l/h, "
           f"{c(f['dp_kpa'][speed])} kPa")
    if h:
        t = f" (agua {h['agua_c']} °C)" if h.get("agua_c") else ""
        out += f"; calor{t} {c(h['kw'][speed])} kW, {c(h['agua_l_h'][speed])} l/h, {c(h['dp_kpa'][speed])} kPa"
    con = m.get("conexion_agua", "?")
    if m.get("conexion_agua_calor"):
        con = f"frío {con}, calor {m['conexion_agua_calor']}"
    return out + f"; conexión {con} ({m['fabricante']} {m['serie']})"


def check_fancoil(q: float, dp: Optional[float], speeds, chosen: str = "auto") -> FancoilCheck:
    """Fancoil con presión disponible del fabricante por velocidad: [(nombre, caudal nominal, Pa)].

    Comprueba a caudal nominal de la velocidad (criterio: el fabricante da la presión estática
    disponible a ese caudal): la red pide ``q`` (m3/h) y ``dp`` (Pa). ``auto`` = la velocidad más
    baja que cumple. Sin datos: PENDIENTE (no se inventan).
    """
    sp = [(n, float(qn or 0), float(p or 0)) for n, qn, p in speeds if (qn or 0) > 0 and (p or 0) > 0]
    if not sp:
        return FancoilCheck(chosen, None, None, q, dp, None,
                            "PENDIENTE: faltan caudal nominal y presión disponible del fabricante por velocidad")
    if dp is None:
        return FancoilCheck(chosen, None, None, q, dp, None, "PENDIENTE: presión necesaria de la red sin calcular")
    pool = sp if chosen == "auto" else [s for s in sp if s[0] == chosen]
    if not pool:
        return FancoilCheck(chosen, None, None, q, dp, None, f"PENDIENTE: sin datos de la velocidad {chosen}")
    fit = [s for s in pool if s[1] >= q - 1e-6 and s[2] >= dp - 1e-6]
    n, qn, p = (fit[0] if fit else pool[-1])
    ok = bool(fit)
    c = lambda x: f"{x:.0f}"
    if ok:
        text = (f"Fancoil a velocidad {n}: {c(qn)} m3/h y {c(p)} Pa disponibles ≥ red {c(q)} m3/h y "
                f"{c(dp)} Pa (comparado a caudal nominal, criterio)")
    else:
        text = (f"AVISO: el fancoil no llega ni a la velocidad {n}: {c(qn)} m3/h y {c(p)} Pa disponibles; "
                f"la red pide {c(q)} m3/h y {c(dp)} Pa. Reduce pérdidas o elige un modelo mayor")
    return FancoilCheck(n, qn, p, q, dp, ok, text)
