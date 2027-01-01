# SPDX-License-Identifier: GPL-3.0-or-later
"""Cálculo de los fancoils para refrescar: modelo, caudal, aislamiento del agua fría, condensados y bomba de calor en frío. Sin FreeCAD ni Qt.

* **Modelo**: el más pequeño que da la carga total y la sensible de la sala, con la tabla del fabricante; en los dormitorios, sin pasar de la velocidad media.
* **Aislamiento**: el mayor de dos mínimos, el del RITE para agua fría y el que evita la condensación en la superficie según la UNE-EN ISO 12241.
* **Condensados**: el agua que corresponde a la parte latente de lo que da cada fancoil.

Lo que no fija una norma ni el fabricante está en :data:`DEFAULTS`, como HIPÓTESIS editable.
"""
from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from redaire.core import arq

from . import generador_calculo as gc
from . import suelo_auto as auto
from . import suelo_trazado as tz

DEFAULTS = {"t_ida_frio": 7.0, "t_sala": 25.0, "factor_aire": 0.9, "margen_velocidad": 0.25,
            # aire alrededor de los tubos: dentro y fuera (°C y humedad), y acabado del aislante
            "t_aire": 27.0, "hr_aire": 0.85, "t_fuera": 30.0, "hr_fuera": 0.80, "emisividad": 0.94, "lambda_aislante": 0.040}
#: espesores comerciales de coquilla (mm)
ESPESORES = (20, 25, 30, 40, 50, 60)
#: RITE, IT 1.2.4.2.1: mínimo (mm) con agua de 0 a 10 °C y 0,040 W/(m·K); diámetro hasta, dentro, fuera
RITE_FRIO = ((35.0, 20.0, 40.0), (60.0, 30.0, 50.0), (90.0, 30.0, 50.0))
NORMAS = "RITE (IT 1.1.4.1, IT 1.2.4.2.1) y UNE-EN ISO 12241"
VELOCIDADES = ("mínima", "media", "máxima")


def catalogos() -> Dict[str, dict]:
    """Catálogos de fancoils: fabricante → datos."""
    return gc._todos("fancoil")


# ------------------------------------------------------------------ cargas
@dataclass
class CargaFrio:
    """Carga de verano de una sala."""
    sala: str
    total_W: float
    sensible_W: Optional[float] = None
    hora: str = ""


def lee_cargas(ruta: str) -> Tuple[List[CargaFrio], Optional[float]]:
    """(cargas de refrigeración de un CSV, TXT o XLSX, carga simultánea de la vivienda si la trae en una fila «Simultánea»). Hacen falta una columna con la
    sala y otra de refrigeración total; la sensible y la hora, si están."""
    if str(ruta).lower().endswith(".xlsx"):
        filas = auto._hoja_xlsx(ruta)
    else:
        with open(ruta, "rb") as fh:
            b = fh.read()
        try:
            t = b.decode("utf-8-sig")
        except UnicodeDecodeError:
            t = b.decode("cp1252")
        filas = list(csv.reader(io.StringIO(t), delimiter=max(";\t,", key=t.count)))
    filas = [[str(c).strip() for c in f] for f in filas if any(str(c).strip() for c in f)]
    for i, f in enumerate(filas):
        cab = [arq.norm(c) for c in f]
        frio = [j for j, c in enumerate(cab) if re.search(r"REFRIG|FRIO|COOL", c) and not re.search(r"/ ?M|LATENTE", c)]
        if frio:
            break
    else:
        raise tz.Duda("En la lista no hay ninguna columna de refrigeración: hace falta la carga de verano de cada sala.")
    sens = next((j for j in frio if "SENSIBLE" in cab[j]), None)
    tot = [j for j in frio if j != sens and "HORA" not in cab[j]]
    if len(tot) != 1:
        raise tz.Duda("No sé qué columna es la carga total de refrigeración (candidatas: " + (", ".join(f"«{f[j]}»" for j in tot) or "ninguna") + ").")
    hora, kw = next((j for j, c in enumerate(cab) if "HORA" in c), None), bool(re.search(r"\bKW\b", cab[tot[0]]))
    out, sim = [], None

    def num(f, j):
        v = auto._numero(f[j], kw) if j is not None and j < len(f) and f[j] else None
        return v * (1000.0 if kw else 1.0) if v is not None else None
    for f in filas[i + 1:]:
        v = num(f, tot[0])
        if v is None:
            continue
        n = arq.norm(f[0])
        if n.startswith("SIMULT"):
            sim = v
        elif v > 0 and not re.match(r"(SUB)?TOTAL|SUMA", n):
            out.append(CargaFrio(f[0], v, num(f, sens), f[hora] if hora is not None and hora < len(f) else ""))
    if not out:
        raise tz.Duda("No he encontrado ninguna sala con carga de refrigeración en la lista.")
    return out, sim


# ------------------------------------------------------------------ elección
def capacidad(m: dict, v: float, a=None) -> Tuple[float, float]:
    """(W total, W sensible) de un modelo a una velocidad de 0 (mínima) a 2 (máxima), con la rebaja por el aire de la sala."""
    k = {**DEFAULTS, **(a or {})}["factor_aire"]
    i = min(int(v), 1)
    return tuple(k * (m[q][i] + (m[q][i + 1] - m[q][i]) * (v - i)) for q in ("total_W", "sensible_W"))


def velocidad_necesaria(m: dict, c: CargaFrio, a=None) -> Optional[float]:
    """Velocidad, de 0 a 2, con la que un modelo da la carga; ``None`` si ni a la máxima llega."""
    def basta(v):
        t, s = capacidad(m, v, a)
        return t >= c.total_W - 1e-6 and s >= (c.sensible_W or 0.0) - 1e-6
    if not basta(2.0):
        return None
    lo, hi = 0.0, 2.0
    if basta(lo):
        return 0.0
    for _ in range(30):
        x = (lo + hi) / 2
        lo, hi = (lo, x) if basta(x) else (x, hi)
    return hi


def elige(cat: dict, c: CargaFrio, tipo: str = "pared", modelo: str = "", a=None) -> Tuple[dict, Optional[float]]:
    """(modelo, velocidad que necesita el día peor). El más pequeño que llega sin pasar mucho de la velocidad media (``margen_velocidad``); en un dormitorio,
    sin pasar nada. ``modelo``: el que ha elegido el técnico. Si ninguno llega, el mayor y ``None``."""
    a = {**DEFAULTS, **(a or {})}
    ms = [m for m in cat["modelos"] if m["tipo"] == tipo]
    if not ms:
        raise tz.Duda(f"{cat['fabricante']} no tiene fancoils de tipo «{tipo}» en el catálogo de RedAgua.")
    if modelo:
        m = next((m for m in ms if m["modelo"] == modelo), None)
        if m is None:
            raise tz.Duda(f"{c.sala}: {cat['fabricante']} no tiene el modelo «{modelo}» entre los de tipo «{tipo}».")
        return m, velocidad_necesaria(m, c, a)
    tope = 1.0 + (0.0 if arq.norm(c.sala).startswith(("DORM", "HABITAC")) else a["margen_velocidad"])
    for m in ms:
        v = velocidad_necesaria(m, c, a)
        if v is not None and v <= tope + 1e-6:
            return m, v
    return ms[-1], velocidad_necesaria(ms[-1], c, a)


def condensado_l_h(total_W: float, sensible_W: float) -> float:
    """Agua que condensa, l/h: la parte latente entre el calor de condensación a unos 10 °C (2 478 kJ/kg)."""
    return max(0.0, total_W - sensible_W) * 3.6 / 2478.0


def frio_maquina(cat: dict, ref: str, pide_W: float) -> dict:
    """Lo que da la bomba de calor en frío en cada modo y el que hace falta. Sin datos de esa máquina, ``{}``."""
    d = cat.get("maquinas_frio", {}).get(ref)
    if not d:
        return {}
    modo = next((k for k in ("eficiencia", "confort") if d[k][0] * 1000 >= pide_W), "")
    return {"modo": modo, "kW": d[modo or "confort"][0], "EER": d[modo or "confort"][1], "eficiencia_kW": d["eficiencia"][0], "confort_kW": d["confort"][0], "nota": d["nota"], "pagina": d["pagina"]}


# ------------------------------------------------------------------ aislamiento
def rocio(t: float, hr: float) -> float:
    """Temperatura de rocío (°C) del aire a ``t`` °C y humedad relativa ``hr`` (0 a 1)."""
    x = math.log(hr) + 17.269 * t / (237.3 + t)
    return 237.3 * x / (17.269 - x)


def h_superficie(ts: float, ta: float, eps: float, l_: float, a: float = 0.752, b: float = 0.303) -> Tuple[float, float]:
    """Coeficientes de radiación y de convección natural (W/(m²·K)) de una superficie, con las fórmulas de la UNE-EN ISO 12241 (4.1.3). Sin más datos, tubo horizontal."""
    tm = (ts + ta) / 2
    tk = tm + 273.15
    nu, k = 4.2113e-9 * tk ** 2.5 / (112 + tk), 0.0243 + 7.8421e-5 * tm - 2.0755e-8 * tm * tm
    gr = 9.81 * l_ ** 3 * abs(ta - ts) / (nu * nu * tk)
    return eps * 5.67e-8 * 4 * tk ** 3, (a + b * gr ** (1 / 6)) ** 2 * k / l_


def t_superficie(d_ext: float, e: float, t_agua: float, t_aire: float, eps: float, lam: float) -> float:
    """Temperatura (°C) de la superficie del aislante de un tubo horizontal, con el aire quieto y sin contar la pared del tubo. Medidas en mm."""
    d, dd = d_ext / 1000, (d_ext + 2 * e) / 1000
    ts = t_aire - 1
    for _ in range(200):
        rs = 1 / (sum(h_superficie(ts, t_aire, eps, math.pi * dd / 2)) * math.pi * dd)
        otra = t_aire - (t_aire - t_agua) * rs / (math.log(dd / d) / (2 * math.pi * lam) + rs)
        if abs(otra - ts) < 1e-5:
            break
        ts = (ts + otra) / 2
    return ts


def aislante_frio(d_ext: float, fuera: bool = False, a=None) -> dict:
    """Espesor del aislamiento de un tubo con agua fría: el del RITE, el que evita la condensación, cuál manda y el comercial que se pone."""
    a = {**DEFAULTS, **(a or {})}
    t, hr = (a["t_fuera"], a["hr_fuera"]) if fuera else (a["t_aire"], a["hr_aire"])
    td, e = rocio(t, hr), 1.0
    while t_superficie(d_ext, e, a["t_ida_frio"], t, a["emisividad"], a["lambda_aislante"]) <= td and e < 150:
        e += 0.5
    r = next((x for x in RITE_FRIO if d_ext <= x[0]), RITE_FRIO[-1])[2 if fuera else 1]
    pone = next((x for x in ESPESORES if x >= max(r, e)), ESPESORES[-1])
    return {"rite_mm": r, "condensa_mm": e, "rocio_C": td, "manda": "RITE" if r >= e else "Condensación", "pone_mm": float(pone), "t_aire": t, "hr": hr,
            "superficie_C": t_superficie(d_ext, pone, a["t_ida_frio"], t, a["emisividad"], a["lambda_aislante"])}
