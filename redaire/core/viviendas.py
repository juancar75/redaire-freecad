# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventilación de viviendas (CTE DB-HS 3, versión de 2019): caudales por local, equilibrio de la vivienda,
aberturas y sección de los conductos de extracción.

Sin FreeCAD. Fuentes (solo valores y apartados):

* **HS 3, tabla 2.1** (caudal constante, l/s): según el número de dormitorios de la vivienda

  ==================  ===========  ==========  ==============  ======================
  dormitorios         principal    resto       estar/comedor   húmedos: total / local
  ==================  ===========  ==========  ==============  ======================
  0 ó 1               8            –           6               12 / 6
  2                   8            4           8               24 / 7
  3 o más             8            4           10              33 / 8
  ==================  ===========  ==========  ==============  ======================

  Notas: en un local seco de varios usos, el del uso que pida más; si un local junta zona seca y húmeda, cada
  zona con su caudal (cocina-comedor); otros locales parecidos (estudio, sala de juegos) como estar.
* **HS 3, 2.1.1 (cocinas)**: sistema de extracción de los contaminantes de la cocción independiente de la
  ventilación general, con 50 l/s como mínimo, y conducto propio (3.1.1).
* **HS 3, 3.1.1**: ventilación híbrida o mecánica; el aire va de los locales secos (dormitorios, estar,
  comedor) a los húmedos (cocina, baños, aseos); admisión en los secos (aireadores a más de 1,80 m del suelo,
  o aberturas fijas), paso en las particiones entre ellos y extracción en los húmedos (conectadas a conducto,
  a menos de 200 mm del techo y a más de 100 mm de un rincón).
* **HS 3, tabla 4.1** (área efectiva, cm², q en l/s): admisión 4·q, extracción 4·q, paso 70 cm² o 8·q
  (el mayor), mixtas 8·q.
* **HS 3, 4.2.2** (conductos de extracción mecánica): S ≥ 2,50·qvt cm² si el conducto es contiguo a un local
  habitable (salvo en cubierta, cuartos de instalaciones o patinillos que cumplan el DB-HR); S ≥ 1,50·qvt en
  los demás casos (qvt en l/s, el caudal del tramo).
* **HS 3, 3.2.1**: la boca de expulsión en cubierta, a 3 m como mínimo de toda toma de aire, abertura de
  admisión, puerta o ventana exterior y de las zonas de estancia (terrazas, balcones).

**Equilibrio (criterio RedAire, VERIFICAR con el técnico):** la extracción de la vivienda es el mayor de la suma
de los secos y del mínimo total de húmedos (y de n.º de húmedos · mínimo por local). Si sale más extracción que
admisión, el exceso se reparte en la admisión de los secos en proporción a su caudal de la tabla, para que entre
lo que sale (el aire va de secos a húmedos, 3.1.1). El exceso de extracción sobre los mínimos por local se
reparte en los húmedos en proporción a su mínimo. El paso de cada puerta lleva el caudal de su local.
"""
from __future__ import annotations

import json
import os

from dataclasses import dataclass, field
from typing import Dict, List, Optional

SRC_T21 = "CTE DB-HS 3, tabla 2.1"
SRC_COC = "CTE DB-HS 3, 2.1.1 y 3.1.1 (cocina: 50 l/s, conducto propio)"
SRC_T41 = "CTE DB-HS 3, tabla 4.1"
SRC_422 = "CTE DB-HS 3, 4.2.2"
SRC_311 = "CTE DB-HS 3, 3.1.1"
SRC_EQ = "Equilibrio de la vivienda: criterio RedAire (VERIFICAR)"

#: tipos de local de vivienda: (nombre, seco o húmedo)
KINDS: Dict[str, tuple] = {
    "dormitorio_principal": ("Dormitorio principal", "seco"),
    "dormitorio": ("Dormitorio", "seco"),
    "estar": ("Salón-comedor / estar / estudio", "seco"),
    "cocina": ("Cocina", "humedo"),
    "cocina_comedor": ("Cocina-comedor (seco y húmedo)", "mixto"),
    "bano": ("Baño", "humedo"),
    "aseo": ("Aseo", "humedo"),
    "lavadero": ("Lavadero / tendedero interior", "humedo"),
    "paso": ("Pasillo / distribuidor / vestíbulo", "paso"),
}
#: tabla 2.1: fila por número de dormitorios (0-1, 2, 3+): principal, resto, estar, húmedos total, por local
T21 = {1: (8.0, 0.0, 6.0, 12.0, 6.0), 2: (8.0, 4.0, 8.0, 24.0, 7.0), 3: (8.0, 4.0, 10.0, 33.0, 8.0)}
COCINA_LS = 50.0          # 2.1.1: extracción de la zona de cocción
PASO_MIN_CM2 = 70.0       # tabla 4.1


def row(n_dorm: int):
    """Fila de la tabla 2.1 para una vivienda de n dormitorios."""
    return T21[1 if n_dorm <= 1 else (2 if n_dorm == 2 else 3)]


def is_dry(kind: str) -> bool:
    return KINDS.get(kind, ("", ""))[1] in ("seco", "mixto")


def is_wet(kind: str) -> bool:
    return KINDS.get(kind, ("", ""))[1] in ("humedo", "mixto")


def ls_to_m3h(q: float) -> float:
    return q * 3.6


@dataclass
class Local:
    """Un local de la vivienda (lo que marca el técnico)."""
    name: str
    kind: str
    area: float = 0.0                 # m² (informativo)


@dataclass
class LocalResult:
    name: str
    kind: str
    q_table: float = 0.0              # l/s de la tabla 2.1 (seco) o mínimo por local (húmedo)
    q_adm: float = 0.0                # l/s de admisión de proyecto (secos)
    q_ext: float = 0.0                # l/s de extracción de proyecto (húmedos)
    adm_cm2: float = 0.0              # tabla 4.1: 4·q
    ext_cm2: float = 0.0
    paso_cm2: float = 0.0             # tabla 4.1: máx(70, 8·q)
    notes: List[str] = field(default_factory=list)


@dataclass
class Dwelling:
    """Resultado de una vivienda."""
    name: str
    n_dorm: int
    locales: List[LocalResult] = field(default_factory=list)
    q_dry: float = 0.0                # suma de los secos (tabla 2.1)
    q_wet_min: float = 0.0            # mínimo de húmedos (total o n · por local)
    q_total: float = 0.0              # caudal de la vivienda (admisión = extracción)
    q_cocina: float = 0.0             # 50 l/s si tiene cocina (extracción aparte)
    sources: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def m3h(self) -> float:
        return ls_to_m3h(self.q_total)


def count_dorms(locales: List[Local]) -> int:
    return sum(1 for x in locales if x.kind in ("dormitorio_principal", "dormitorio"))


def dwelling(name: str, locales: List[Local], n_dorm: Optional[int] = None) -> Dwelling:
    """Caudales HS 3 de una vivienda: tabla 2.1, equilibrio, aberturas (tabla 4.1) y cocina (2.1.1).

    ``n_dorm``: dormitorios que dice el técnico; None = los que haya marcado.
    """
    nd = count_dorms(locales) if n_dorm is None else int(n_dorm)
    p, r, e, wet_total, wet_local = row(nd)
    d = Dwelling(name, nd, sources=[SRC_T21, SRC_T41, SRC_311])
    res = [LocalResult(x.name, x.kind) for x in locales]
    principal_done = False
    # el principal: el marcado como tal o, si no hay, el primer dormitorio
    has_principal = any(x.kind == "dormitorio_principal" for x in locales)
    for x, lr in zip(locales, res):
        if x.kind == "dormitorio_principal" or (x.kind == "dormitorio" and not has_principal and not principal_done):
            if principal_done:
                d.warnings.append(f"{x.name}: hay más de un dormitorio principal; se toma como dormitorio ({r:g} l/s)")
                lr.q_table = r
            else:
                lr.q_table = p
                principal_done = True
                if x.kind == "dormitorio":
                    lr.notes.append("tomado como dormitorio principal (no había ninguno marcado)")
        elif x.kind == "dormitorio":
            lr.q_table = r
        elif x.kind in ("estar", "cocina_comedor"):
            lr.q_table = e
    if nd == 0 or not any(x.kind in ("dormitorio_principal", "dormitorio") for x in locales):
        if nd <= 1 and not any(is_dry(x.kind) for x in locales):
            d.warnings.append("No hay locales secos marcados: falta la admisión")
    wets = [lr for x, lr in zip(locales, res) if is_wet(x.kind)]
    if not wets:
        d.warnings.append("No hay locales húmedos marcados (cocina, baño, aseo): falta la extracción")
    d.q_dry = sum(lr.q_table for x, lr in zip(locales, res) if is_dry(x.kind))
    d.q_wet_min = max(wet_total, wet_local * len(wets)) if wets else 0.0
    d.q_total = max(d.q_dry, d.q_wet_min)
    # admisión: los secos, subidos en proporción si la extracción manda
    k_adm = d.q_total / d.q_dry if d.q_dry > 0 else 0.0
    for x, lr in zip(locales, res):
        if is_dry(x.kind):
            lr.q_adm = round(lr.q_table * k_adm, 1)
            if k_adm > 1.0001:
                lr.notes.append(f"admisión subida de {lr.q_table:g} a {lr.q_adm:g} l/s para igualar la extracción")
    # extracción: mínimo por local y el exceso en proporción
    if wets:
        base = wet_local * len(wets)
        k_ext = d.q_total / base if base > 0 else 1.0
        for lr in wets:
            lr.q_ext = round(wet_local * k_ext, 1)
            if lr.kind != "cocina_comedor":
                lr.q_table = wet_local
    for x, lr in zip(locales, res):
        lr.adm_cm2 = round(4.0 * lr.q_adm, 0) if lr.q_adm else 0.0
        lr.ext_cm2 = round(4.0 * lr.q_ext, 0) if lr.q_ext else 0.0
        q_door = 0.0 if x.kind in ("paso", "cocina_comedor") else (lr.q_adm or lr.q_ext)
        lr.paso_cm2 = round(max(PASO_MIN_CM2, 8.0 * q_door), 0) if q_door else 0.0
    if any(x.kind in ("cocina", "cocina_comedor") for x in locales):
        d.q_cocina = COCINA_LS
        d.sources.append(SRC_COC)
    if k_adm > 1.0001 or (wets and d.q_total > wet_local * len(wets) + 1e-6):
        d.sources.append(SRC_EQ)
    d.locales = res
    return d


def duct_section_cm2(qvt_ls: float, next_to_habitable: bool = True) -> float:
    """Sección mínima (cm²) del conducto de extracción mecánica, HS 3 4.2.2."""
    return (2.5 if next_to_habitable else 1.5) * qvt_ls


def duct_ok(qvt_ls: float, section_cm2: float, next_to_habitable: bool = True) -> bool:
    return section_cm2 + 1e-9 >= duct_section_cm2(qvt_ls, next_to_habitable)


def summary(d: Dwelling) -> str:
    """Una línea por vivienda, para la barra de estado o el cuadro de datos."""
    t = (f"{d.name}: {d.n_dorm} dorm., admisión = extracción = {d.q_total:g} l/s ({d.m3h:.0f} m³/h)")
    if d.q_cocina:
        t += f" + cocina {d.q_cocina:g} l/s aparte"
    return t


# ------------------------------------------------------------------ catálogos (Siber y S&P)
VMC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs", "vmc")
#: criterio de selección (VERIFICAR con el técnico): módulo autorregulable con caudal nominal ≥ el exigido; el
#: caudal de proyecto pasa a ser el del módulo (los aireadores, a 20 Pa).
SRC_SEL = "Selección: módulo autorregulable de caudal nominal ≥ el exigido (criterio RedAire, VERIFICAR)"


def vmc_catalogs() -> Dict[str, dict]:
    """Catálogos de bocas de extracción y aireadores (catalogs/vmc/*.json) por familia."""
    out = {}
    for fn in sorted(os.listdir(VMC_DIR)):
        if fn.endswith(".json"):
            with open(os.path.join(VMC_DIR, fn), encoding="utf-8") as f:
                c = json.load(f)
            out[c["family"]] = c
    return out


def families(kind: str) -> List[str]:
    """Familias de un tipo: 'boca_extraccion' o 'aireador'."""
    return [k for k, c in vmc_catalogs().items() if c["kind"] == kind]


def select(family: str, q_ls: float, prefix: str = ""):
    """Modelo más pequeño de la familia con caudal nominal ≥ q (l/s). None si ninguno llega.

    ``prefix``: solo los modelos cuya referencia empieza así (p. ej. 'EA ISO' para aireadores acústicos)."""
    if q_ls <= 0:
        return None
    ms = [m for m in vmc_catalogs()[family]["models"] if m["ref"].startswith(prefix)]
    ok = sorted((m for m in ms if m["q_m3h"] + 1e-9 >= ls_to_m3h(q_ls)), key=lambda m: m["q_m3h"])
    return ok[0] if ok else None


def select_aireadores(family: str, q_ls: float, prefix: str = "", max_units: int = 4):
    """Aireadores de un local: el menor número de unidades iguales (hasta ``max_units``) que dan q (l/s).

    Devuelve (modelo, unidades) o (None, 0)."""
    for n in range(1, max_units + 1):
        m = select(family, q_ls / n, prefix)
        if m:
            return m, n
    return None, 0


def balance_check(adm_m3h: float, ext_m3h: float) -> str:
    """Aviso si los aireadores elegidos dan menos que las bocas (el aire tiene que entrar por los secos)."""
    if adm_m3h + 1e-6 < ext_m3h:
        return (f"Los aireadores dan {adm_m3h:.0f} m³/h y las bocas {ext_m3h:.0f} m³/h: sube algún aireador "
                "(el aire que sale por los húmedos entra por los secos, HS 3 3.1.1)")
    return ""
