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
* **HS 3, 4.2.2** (conductos de extracción mecánica): S ≥ 2,5·qvt cm² (fórmula 4.1) si el conducto es contiguo a
  un local habitable, salvo que esté en cubierta, en locales de instalaciones o en patinillos que cumplan el DB-HR;
  S ≥ 1,5·qvt (fórmula 4.2) si está en la cubierta; en los demás casos el apartado no fija sección mínima
  (qvt en l/s, el caudal del tramo).
* **HS 3, 3.2.1**: la boca de expulsión en cubierta, a 3 m como mínimo de toda toma de aire, abertura de
  admisión, puerta o ventana exterior y de las zonas de estancia (terrazas, balcones).

**Equilibrio** (DB-HS con comentarios, feb. 2025, comentario a la tabla 4.1, y apéndice A «Equilibrado de
caudales»): el caudal total de la vivienda es único, el mayor de la suma de admisiones y de la de extracciones de la
tabla 2.1; los caudales menores se incrementan hasta igualar a los mayores, de forma proporcional a los de la tabla
2.1 y nunca por debajo de ellos. RedAire toma como extracción de partida de los húmedos el mayor del mínimo total y
de n.º de húmedos · mínimo por local. El paso de cada puerta lleva el caudal de su local (hipótesis de circulación
directa de cada local seco o húmedo al pasillo).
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
SRC_EQ = ("Equilibrado de caudales: DB-HS con comentarios (2025), comentario a la tabla 4.1 (proporcional a la "
          "tabla 2.1, nunca por debajo)")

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


#: situación del conducto de extracción mecánica (4.2.2) → factor de la sección mínima (None = sin mínimo)
DUCT_PLACES = {"habitable": 2.5, "cubierta": 1.5, "otro": None}
DUCT_PLACE_LABELS = {"habitable": "Junto a un local habitable (S ≥ 2,5·q)", "cubierta": "En cubierta (S ≥ 1,5·q)",
                     "otro": "Patinillo DB-HR, cuarto de instalaciones u otro (sin mínimo en 4.2.2)"}


def duct_section_cm2(qvt_ls: float, place: str = "habitable") -> Optional[float]:
    """Sección mínima (cm²) del conducto de extracción mecánica, HS 3 4.2.2; None si el apartado no la fija."""
    k = DUCT_PLACES.get(place)
    return None if k is None else k * qvt_ls


def duct_ok(qvt_ls: float, section_cm2: float, place: str = "habitable") -> bool:
    need = duct_section_cm2(qvt_ls, place)
    return need is None or section_cm2 + 1e-9 >= need


# ------------------------------------------------------------------ condiciones de obra (3.1.1 y 4.4)
SRC_311E = "CTE DB-HS 3, 3.1.1-1 e) (aireadores a más de 1,80 m del suelo)"
SRC_311F = "CTE DB-HS 3, 3.1.1-1 f) (local compartimentado: extracción en el compartimento más contaminado)"
SRC_3112 = "CTE DB-HS 3, 3.1.1-2 (ventana exterior practicable o puerta exterior en cocinas, comedores, dormitorios y salas)"
SRC_3113 = "CTE DB-HS 3, 3.1.1-3 (conducto de campanas compartido: válvula automática o antirrevoco en cada extractor)"
SRC_44 = "CTE DB-HS 3, 4.4 (superficie practicable de ventanas y puertas exteriores ≥ 1/20 de la útil)"
AIR_MIN_H_MM = 1800.0                    # 3.1.1-1 e): «mayor que 1,80 m»
WINDOW_FRACTION = 1.0 / 20.0             # 4.4
#: locales con ventilación natural complementaria obligatoria (3.1.1-2)
NEEDS_WINDOW = ("dormitorio_principal", "dormitorio", "estar", "cocina", "cocina_comedor")
COMPART = ["No está compartimentado", "Sí: boca en el compartimento del inodoro / de la zona de cocción",
           "Sí: boca en otro compartimento"]
KITCHEN_DUCT = ["Sin indicar", "Propio de esta cocina (un solo extractor)",
                "Compartido con otras cocinas, con válvula automática o antirrevoco",
                "Compartido con otras cocinas, sin antirrevoco"]


def room_works(kind: str, area_m2: float, h_air_mm: float = -1.0, window_m2: float = -1.0,
               compart: str = COMPART[0]):
    """Condiciones de obra de un local: (estado, [notas]). -1 = dato sin indicar (PENDIENTE, no se supone).

    - aireador (secos): a más de 1,80 m del suelo (3.1.1-1 e);
    - cocinas, comedores, dormitorios y salas: ventana o puerta exterior practicable (3.1.1-2), de al menos 1/20 de
      la superficie útil (4.4). En los demás locales 4.4 se comprueba solo si se indica ventana (criterio RedAire:
      3.1.1-2 no exige ventana en baños, aseos ni pasillos);
    - húmedo compartimentado: la boca va en el compartimento del inodoro o de la zona de cocción, con aberturas de
      paso entre compartimentos (3.1.1-1 f).
    """
    status, notes = "CUMPLE", []

    def worse(s):
        nonlocal status
        order = ["CUMPLE", "PENDIENTE", "NO CUMPLE"]
        status = s if order.index(s) > order.index(status) else status

    if is_dry(kind):
        if h_air_mm is None or h_air_mm < 0:
            worse("PENDIENTE")
            notes.append("falta la altura del aireador sobre el suelo (debe ser mayor que 1,80 m, 3.1.1-1 e)")
        elif h_air_mm <= AIR_MIN_H_MM:
            worse("NO CUMPLE")
            notes.append(f"aireador a {h_air_mm:.0f} mm del suelo: debe estar a más de 1800 mm (3.1.1-1 e)")
    need = WINDOW_FRACTION * float(area_m2 or 0)
    if kind in NEEDS_WINDOW:
        if window_m2 is None or window_m2 < 0:
            worse("PENDIENTE")
            notes.append(f"falta la superficie practicable de ventanas y puertas exteriores (al menos {need:.2f} m², "
                         "3.1.1-2 y 4.4)")
        elif window_m2 <= 0:
            worse("NO CUMPLE")
            notes.append("sin ventana exterior practicable ni puerta exterior (3.1.1-2)")
        elif window_m2 + 1e-9 < need:
            worse("NO CUMPLE")
            notes.append(f"practicable {window_m2:.2f} m² < 1/20 de {area_m2:.1f} m² = {need:.2f} m² (4.4)")
    elif window_m2 is not None and window_m2 > 0 and window_m2 + 1e-9 < need:
        worse("NO CUMPLE")
        notes.append(f"practicable {window_m2:.2f} m² < 1/20 de {area_m2:.1f} m² = {need:.2f} m² (4.4)")
    if is_wet(kind) and compart == COMPART[2]:
        worse("NO CUMPLE")
        notes.append("compartimentado: la boca debe ir en el compartimento del inodoro o de la zona de cocción "
                     "(3.1.1-1 f)")
    elif is_wet(kind) and compart == COMPART[1]:
        notes.append("compartimentado: pon aberturas de paso entre compartimentos y la de paso al resto de la "
                     "vivienda en el menos contaminado (3.1.1-1 f)")
    return status, notes


def kitchen_duct_check(choice: str, has_kitchen: bool):
    """Conducto de la campana de la cocina (3.1.1-3): (estado, nota)."""
    if not has_kitchen:
        return "CUMPLE", ""
    if choice not in KITCHEN_DUCT or choice == KITCHEN_DUCT[0]:
        return "PENDIENTE", ("falta decir si el conducto de la campana es propio o compartido con otras cocinas "
                             "(3.1.1-3)")
    if choice == KITCHEN_DUCT[3]:
        return "NO CUMPLE", ("conducto de campanas compartido sin válvula automática ni antirrevoco en cada "
                             "extractor (3.1.1-3)")
    if choice == KITCHEN_DUCT[1]:
        return "CUMPLE", ("conducto de la campana propio; el DB-HS comentado recomienda antirrevoco también con un "
                          "solo extractor")
    return "CUMPLE", "conducto de campanas compartido con válvula automática o antirrevoco en cada extractor"


def summary(d: Dwelling) -> str:
    """Una línea por vivienda, para la barra de estado o el cuadro de datos."""
    t = (f"{d.name}: {d.n_dorm} dorm., admisión = extracción = {d.q_total:g} l/s ({d.m3h:.0f} m³/h)")
    if d.q_cocina:
        t += f" + cocina {d.q_cocina:g} l/s aparte"
    return t


# ------------------------------------------------------------------ catálogos (Siber y S&P)
VMC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs", "vmc")
#: selección de módulos autorregulables, como la justificación CTE HS 3 de Siber (simple flujo autorregulable): cada
#: boca ≥ la extracción equilibrada del húmedo; cada aireador ≥ el caudal de la tabla 2.1 del seco; si los aireadores
#: dan menos que las bocas, se suben (el seco más corto respecto a su parte proporcional primero) hasta igualar. El
#: caudal de proyecto es el de los módulos (aireadores a 20 Pa) y admisión = extracción.
SRC_SEL = ("Selección de módulos: boca ≥ extracción equilibrada; aireador ≥ tabla 2.1, subidos hasta Σ admisión ≥ "
           "Σ extracción (como la justificación CTE de Siber; caudal del aireador a 20 Pa)")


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


@dataclass
class Pick:
    """Módulo elegido para un local: modelo, unidades y caudal total (m³/h)."""
    ref: str = ""
    n: int = 0
    q_m3h: float = 0.0
    kind: str = ""                      # boca | aireador

    @property
    def text(self) -> str:
        if not self.ref:
            return ""
        return f"{self.n} × aireador {self.ref}" if self.kind == "aireador" else f"boca {self.ref}"


def select_dwelling(d: Dwelling, boca_family: str, air_family: str, air_prefix: str = "", max_units: int = 4):
    """Bocas y aireadores de la vivienda: ({local: (boca o None, aireador o None)}, Σ admisión, Σ extracción, avisos).

    Bocas: la más pequeña ≥ la extracción equilibrada. Aireadores: ≥ el caudal de la tabla 2.1 del local; si en total
    dan menos que las bocas, se sube el del seco que más se queda corto frente a su parte proporcional (qva) hasta
    que Σ admisión ≥ Σ extracción."""
    warns = []
    bocas, airs = {}, {}
    for lr in d.locales:
        if lr.q_ext:
            m = select(boca_family, lr.q_ext)
            if m is None:
                warns.append(f"{lr.name}: no hay boca de {ls_to_m3h(lr.q_ext):.0f} m³/h en {boca_family}: pon dos")
                bocas[lr.name] = Pick("", 0, 0.0, "boca")
            else:
                bocas[lr.name] = Pick(m["ref"], 1, float(m["q_m3h"]), "boca")
    ms = sorted((m for m in vmc_catalogs()[air_family]["models"] if m["ref"].startswith(air_prefix)),
                key=lambda m: m["q_m3h"])
    steps = [(m, n) for n in range(1, max_units + 1) for m in ms]
    steps.sort(key=lambda x: (x[1], x[0]["q_m3h"]))          # menos unidades primero, luego el más pequeño
    dry = [lr for lr in d.locales if lr.q_adm]
    idx = {}
    for lr in dry:
        need = ls_to_m3h(lr.q_table or lr.q_adm)
        i = next((k for k, (m, n) in enumerate(steps) if m["q_m3h"] * n + 1e-9 >= need), None)
        if i is None:
            warns.append(f"{lr.name}: no hay aireadores para {need:.0f} m³/h")
            continue
        idx[lr.name] = i
    ext = sum(p.q_m3h for p in bocas.values())
    tot = lambda: sum(steps[i][0]["q_m3h"] * steps[i][1] for i in idx.values())  # noqa: E731
    while idx and tot() + 1e-6 < ext:
        cand = [lr for lr in dry if lr.name in idx and idx[lr.name] + 1 < len(steps)]
        if not cand:
            break
        lr = max(cand, key=lambda x: ls_to_m3h(x.q_adm) - steps[idx[x.name]][0]["q_m3h"] * steps[idx[x.name]][1])
        cur = steps[idx[lr.name]][0]["q_m3h"] * steps[idx[lr.name]][1]
        idx[lr.name] = next(k for k in range(idx[lr.name] + 1, len(steps))
                            if steps[k][0]["q_m3h"] * steps[k][1] > cur + 1e-9)
    for name, i in idx.items():
        m, n = steps[i]
        airs[name] = Pick(m["ref"], n, float(m["q_m3h"]) * n, "aireador")
    out = {lr.name: (bocas.get(lr.name), airs.get(lr.name)) for lr in d.locales}
    adm = sum(p.q_m3h for p in airs.values())
    msg = balance_check(adm, ext)
    if msg:
        warns.append(msg)
    return out, adm, ext, warns


def balance_check(adm_m3h: float, ext_m3h: float) -> str:
    """Aviso si los aireadores elegidos dan menos que las bocas (el aire tiene que entrar por los secos)."""
    if adm_m3h + 1e-6 < ext_m3h:
        return (f"Los aireadores dan {adm_m3h:.0f} m³/h y las bocas {ext_m3h:.0f} m³/h: sube algún aireador "
                "(el aire que sale por los húmedos entra por los secos, HS 3 3.1.1)")
    return ""


# ------------------------------------------------------------------ higrorregulable (por DIT, varios fabricantes)
ZONAS = ["A", "B", "C", "D", "E"]       # zona climática de invierno (CTE DB-HE)


def higro_systems() -> List[str]:
    """Sistemas higrorregulables con DIT en catalogs/vmc (uno por fabricante)."""
    return families("higro")


def higro_config(system: str, n_hab: int, n_banos: int, zona: str):
    """Fila de la tabla de configuraciones del DIT: dict con 'cocina', 'bano', 'entradas' o None si el DIT no
    recoge esa vivienda. ``n_hab``: locales secos sin contar el salón (dormitorios, estudios…)."""
    c = vmc_catalogs()[system]
    z = (zona or "").strip().upper()[:1]
    for row in c["configs"]:
        if row["hab"][0] <= n_hab <= row["hab"][1] and row["banos"][0] <= n_banos <= row["banos"][1]:
            if z not in row["zonas"]:
                return None
            k, b = row["zonas"][z]
            return {"cocina": k, "bano": b, "entradas": row["entradas"], "entrada_tipo": row.get("entrada_tipo", "")}
    return None


@dataclass
class HigroPick:
    """Boca o entradas higrorregulables de un local: modelo, unidades y caudales de diseño (m³/h)."""
    ref: str = ""
    n: int = 0
    q_min: float = 0.0
    q_max: float = 0.0
    kind: str = ""                      # boca | entrada

    @property
    def text(self) -> str:
        if not self.ref:
            return ""
        rng = f"{self.q_min:g}-{self.q_max:g} m³/h"
        return (f"{self.n} × entrada {self.ref} ({rng})" if self.kind == "entrada"
                else f"boca {self.ref} ({rng})")


def select_higro(d: Dwelling, system: str, zona: str, n_banos: Optional[int] = None):
    """Bocas y entradas higrorregulables de la vivienda según la tabla del DIT: ({local: HigroPick}, Σ q_max de
    extracción m³/h, avisos). La red se dimensiona con el caudal máximo de las bocas (DIT, dimensionado)."""
    c = vmc_catalogs()[system]
    warns = []
    n_hab = sum(1 for lr in d.locales if lr.kind in ("dormitorio_principal", "dormitorio"))
    banos = [lr for lr in d.locales if lr.kind == "bano"]
    nb = len(banos) if n_banos is None else n_banos
    cfg = higro_config(system, n_hab, nb, zona)
    out = {}
    if cfg is None:
        warns.append(f"{c['family']}: el DIT no recoge una vivienda de {n_hab} habitaciones y {nb} baño(s) en zona "
                     f"{zona or '?'}: PENDIENTE (consulta al fabricante o usa la autorregulable)")
        return out, 0.0, warns
    bocas = c["bocas"]

    def boca(ref):
        lo, hi = bocas[ref]
        return HigroPick(ref, 1, float(lo), float(hi), "boca")
    ent = c["entrada"]
    for lr in d.locales:
        if lr.kind in ("cocina", "cocina_comedor"):
            out[lr.name] = boca(cfg["cocina"])
        elif lr.kind == "bano":
            out[lr.name] = boca(cfg["bano"])
        elif lr.kind == "aseo":
            ref = c.get("aseo") or cfg["bano"]
            out[lr.name] = boca(ref)
        elif lr.kind == "lavadero":
            ref = c.get("lavadero")
            if ref:
                out[lr.name] = boca(ref)
            else:
                warns.append(f"{lr.name}: el DIT de {c['brand']} no da boca para lavaderos: PENDIENTE")
        if lr.kind in ("dormitorio_principal", "dormitorio", "estar"):
            n = cfg["entradas"]["salon" if lr.kind == "estar" else "habitacion"]
            if n:
                tipo = cfg.get("entrada_tipo") == "EA" and c.get("entrada_unica")
                if tipo:
                    out[lr.name] = HigroPick(tipo["ref"], n, 0.0, 0.0, "entrada")
                else:
                    out[lr.name] = HigroPick(ent["ref"], n, float(ent["q_m3h"][0]) * n, float(ent["q_m3h"][1]) * n,
                                             "entrada")
    ext = sum(p.q_max for p in out.values() if p.kind == "boca")
    return out, ext, warns
