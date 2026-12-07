# SPDX-License-Identifier: GPL-3.0-or-later
"""Garajes con ventilación natural (CTE DB-HS 3, 3.1.4.1) y aparcamientos robotizados.

Sin FreeCAD. Fuentes (solo apartados y valores):

* **HS 3, 3.1.4.1-1** (DB-HS con comentarios, feb. 2025, pág. 73): aberturas mixtas al menos en dos zonas
  opuestas de la fachada (el comentario: «fachadas opuestas»), reparto uniforme y, a lo largo del recorrido mínimo
  libre de obstáculos, ningún punto del local a más de 25 m de la abertura más próxima. Si las aberturas opuestas
  más próximas distan más de 30 m, otra equidistante de ambas, con tolerancia del 5 %.
* **HS 3, 3.1.4.1-2**: garajes de no más de 5 plazas ni de 100 m² útiles: en vez de mixtas, admisión en la parte
  inferior de un cerramiento y extracción en la parte superior del mismo, separadas verticalmente 1,5 m como
  mínimo, las dos directamente al exterior.
* **HS 3, tabla 4.1** y su nota (1): aberturas mixtas 8·qv cm²; el área de las mixtas de cada zona opuesta de
  fachada y de la equidistante es, cada una, como mínimo el área total exigida. Admisión y extracción 4·qv.
* **HS 3, tabla 2.2**: qv = 120 l/s por plaza (+ 0,7 l/s·m² de trasteros ventilados con el garaje).
* **DB-SI, SI 3-8**: los aparcamientos que no sean «abiertos» (DB-SI, anejo SI A) necesitan control de humo; con
  ventilación natural el técnico dice si el aparcamiento es abierto (RedAire no lo comprueba).
* Guía de comprobación de ventilación del Ayuntamiento de Madrid (uso residencial, ed. 01, enero de 2026),
  apartado «Aparcamientos»: lo anterior, y para **robotizados** el DB-SI, SI 5-2.2 (extracción mecánica de humo
  de 3 renovaciones/hora) y la Ordenanza de aparcamientos robotizados de Madrid (30-03-2011): art. 6
  (ventilación permanente ≥ 1 renovación/hora), arts. 16 y 18 (cuadro de mandos fuera del aparcamiento o en el
  acceso a la escalera compartimentada; inmisión por la parte inferior y extracción forzada por la superior) y
  art. 10 (escalera EI 120 con vestíbulos EI2 45-C5).

Criterios RedAire (se dicen en el informe): la distancia de 25 m se mide en línea recta (``core/cobertura``); la
tolerancia del 5 % es sobre la distancia entre las aberturas opuestas; la separación vertical de 1,5 m es entre el
borde superior de la admisión y el borde inferior de la extracción; en robotizados, «parte inferior» = mitad
inferior de la altura libre.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence

from . import cobertura

SRC_3141 = "CTE DB-HS 3, 3.1.4.1 (ventilación natural de garajes)"
SRC_T41_MIX = "CTE DB-HS 3, tabla 4.1 y su nota (1): mixtas 8·qv en cada zona opuesta y en la equidistante"
SRC_T41_AE = "CTE DB-HS 3, tabla 4.1: admisión y extracción 4·qv"
SRC_SI_ABIERTO = "CTE DB-SI, SI 3-8 y anejo SI A (aparcamiento abierto)"
SRC_ROBOT_SI = "CTE DB-SI, SI 5-2.2 (aparcamientos robotizados: extracción de humo de 3 ren/h)"
SRC_ROBOT_ORD = "Ordenanza de aparcamientos robotizados de Madrid (30-03-2011)"
SRC_GUIA = "Guía de comprobación de ventilación del Ayto. de Madrid (enero de 2026), «Aparcamientos»"

DIST_MAX_M = 25.0          # 3.1.4.1-1
OPUESTAS_MAX_M = 30.0      # 3.1.4.1-1
TOLERANCIA = 0.05          # 3.1.4.1-1: «tolerancia del 5 %»
PEQ_PLAZAS, PEQ_AREA = 5, 100.0   # 3.1.4.1-2
SEP_VERTICAL_MM = 1500.0   # 3.1.4.1-2
MIXTA_CM2_LS = 8.0         # tabla 4.1
AE_CM2_LS = 4.0            # tabla 4.1
REN_HUMO_ROBOT = 3.0       # SI 5-2.2
REN_PERMANENTE_ROBOT = 1.0  # ordenanza de robotizados, art. 6

#: función de cada abertura natural del garaje y zona de fachada (la pone el técnico al colocarla)
FUNCIONES = ("mixta", "admisión", "extracción")
FACHADAS = ("A", "B (opuesta a A)", "equidistante")
VENTILACION = ("mecánica", "natural")


@dataclass
class NatOpening:
    """Abertura natural de un garaje: posición (mm), centro en z, alto (mm), superficie útil (m²) y lo que dice
    el técnico: función (mixta, admisión o extracción) y zona de fachada (A, B o equidistante)."""
    name: str
    x: float
    y: float
    z: float
    alto: float
    area_m2: Optional[float]
    funcion: str = "mixta"
    fachada: str = ""


def small_garage(plazas: Optional[int], area_m2: Optional[float]) -> Optional[bool]:
    """¿Garaje de no más de 5 plazas ni de 100 m² útiles (3.1.4.1-2)? None si falta un dato."""
    if plazas is None or area_m2 is None:
        return None
    return plazas <= PEQ_PLAZAS and area_m2 <= PEQ_AREA


def equidistant_ok(a, b, c, tol: float = TOLERANCIA) -> bool:
    """¿El punto c está a la misma distancia de a y de b, con la tolerancia del 5 % de la distancia a-b?"""
    d = math.dist(a, b)
    return abs(math.dist(c, a) - math.dist(c, b)) <= tol * d + 1e-9


def _area_txt(ops) -> str:
    return f"{sum(o.area_m2 or 0 for o in ops) * 1e4:.0f} cm² en {len(ops)}"


def check(fd, openings: Sequence[NatOpening], zones_m=None, abierto: Optional[bool] = None) -> list:
    """Comprobaciones de una planta de garaje con ventilación natural. ``fd``: core.garage.FloorData (plazas,
    superficie, trasteros). ``zones_m``: contornos de la zona de garaje en m. ``abierto``: el técnico dice si es
    aparcamiento abierto (DB-SI); None = sin decir. Devuelve [core.garage.Check]."""
    from .garage import Check, admission_flow
    out: List = []
    C = out.append
    qv = admission_flow(fd)
    small = small_garage(fd.plazas, fd.area_m2)
    mix = [o for o in openings if o.funcion == "mixta"]
    adm = [o for o in openings if o.funcion == "admisión"]
    ext = [o for o in openings if o.funcion == "extracción"]
    C(Check("Ventilación natural", "aberturas mixtas en dos fachadas opuestas" + (
        "; o, por ser de ≤ 5 plazas y ≤ 100 m², admisión abajo y extracción arriba del mismo cerramiento"
        if small else ""), f"{len(mix)} mixtas, {len(adm)} de admisión, {len(ext)} de extracción",
        None if not openings else (bool(mix) or (bool(small) and bool(adm) and bool(ext))), SRC_3141,
        "" if openings else "pon las aberturas con «Rejilla de admisión natural» (te pregunta su función y fachada)"))
    if small is None:
        C(Check("Garaje pequeño (≤ 5 plazas y ≤ 100 m²)", "plazas y superficie útil de la planta", "sin dato", None,
                SRC_3141 + "-2", "pon las plazas y la superficie en «Datos del garaje»"))
    if not small and (adm or ext) and not mix:
        C(Check("Aberturas de admisión y extracción sin mixtas", "solo en garajes de ≤ 5 plazas y ≤ 100 m²",
                f"{fd.plazas} plazas, {fd.area_m2:g} m²", False, SRC_3141 + "-2",
                "cambia su función a «mixta» y ponlas en dos fachadas opuestas"))
    if mix:
        _check_mixed(fd, qv, mix, zones_m, C)
    elif small and (adm or ext):
        _check_small(qv, adm, ext, C)
    C(Check("Control de humo (DB-SI)", "con ventilación natural, solo si el aparcamiento es abierto (anejo SI A); "
            "si no, sistema de control de humo (SI 3-8)",
            {True: "abierto (lo dice el técnico)", False: "no es abierto", None: "sin decir"}[abierto],
            {True: True, False: False, None: None}[abierto], SRC_SI_ABIERTO,
            "marca «Aparcamiento abierto» en «Datos del garaje» si lo es" if abierto is None else
            ("hace falta control de humo mecánico: cambia la ventilación de la planta a «mecánica»" if abierto is False
             else "")))
    return out


def _check_mixed(fd, qv, mix, zones_m, C) -> None:
    """Mixtas: dos fachadas opuestas, área 8·qv en cada una, 25 m y la equidistante si distan más de 30 m."""
    from .garage import Check
    sin = [o.name for o in mix if o.fachada not in FACHADAS]
    if sin:
        C(Check("Fachada de cada abertura mixta", "A, B (opuesta a A) o equidistante", "sin decir: " + ", ".join(sin),
                None, SRC_3141 + "-1", "dila en la rejilla (propiedad Fachada) o vuelve a colocarla"))
    a = [o for o in mix if o.fachada == "A"]
    b = [o for o in mix if o.fachada == "B (opuesta a A)"]
    e = [o for o in mix if o.fachada == "equidistante"]
    C(Check("Aberturas mixtas en dos fachadas opuestas", "≥ 1 en A y ≥ 1 en B (opuesta)",
            f"{len(a)} en A, {len(b)} en B", (bool(a) and bool(b)) if not sin else None, SRC_3141 + "-1"))
    if qv is not None:
        need = MIXTA_CM2_LS * qv
        for tag, ops in (("A", a), ("B", b), ("equidistante", e)):
            if not ops:
                continue
            miss = [o.name for o in ops if o.area_m2 is None]
            have = sum(o.area_m2 or 0 for o in ops) * 1e4
            C(Check(f"Área de las mixtas de la fachada {tag}", f"≥ 8·qv = 8 × {qv:.0f} l/s = {need:.0f} cm²",
                    _area_txt(ops), None if miss else have >= need - 1e-6, SRC_T41_MIX,
                    ("falta la medida o el % libre de: " + ", ".join(miss)) if miss else ""))
    else:
        C(Check("Área de las aberturas mixtas", "8·qv cm² en cada fachada opuesta", "—", None, SRC_T41_MIX,
                "pon las plazas de la planta"))
    pts = [(o.x / 1000.0, o.y / 1000.0) for o in mix]
    if zones_m:
        d, p = cobertura.farthest_many(zones_m, pts)
        C(Check("Distancia a la abertura mixta más próxima", f"≤ {DIST_MAX_M:g} m desde cualquier punto",
                f"máx. {d:.1f} m" + (f" en ({p[0]:.1f}, {p[1]:.1f}) m" if p else ""), d <= DIST_MAX_M + 1e-9,
                SRC_3141 + "-1", cobertura.NOTA_RECTA))
    else:
        C(Check("Distancia a la abertura mixta más próxima", f"≤ {DIST_MAX_M:g} m desde cualquier punto",
                "sin zona de garaje", None, SRC_3141 + "-1", "marca la zona de garaje (botón Zona de garaje)"))
    if a and b:
        pa, pb = min(((x, y) for x in a for y in b), key=lambda t: math.dist((t[0].x, t[0].y), (t[1].x, t[1].y)))
        dab = math.dist((pa.x, pa.y), (pb.x, pb.y)) / 1000.0
        if dab > OPUESTAS_MAX_M:
            ok = [o for o in e if equidistant_ok((pa.x, pa.y), (pb.x, pb.y), (o.x, o.y))]
            C(Check("Abertura equidistante", f"opuestas a {dab:.1f} m > 30 m: otra equidistante de ambas (± 5 %)",
                    ", ".join(o.name for o in ok) if ok else (f"{len(e)} marcadas, ninguna equidistante" if e else
                                                              "ninguna"), bool(ok), SRC_3141 + "-1",
                    f"entre {pa.name} y {pb.name}; marca su fachada como «equidistante»"))
        else:
            C(Check("Separación entre aberturas opuestas más próximas", "≤ 30 m (si no, otra equidistante)",
                    f"{dab:.1f} m ({pa.name} – {pb.name})", True, SRC_3141 + "-1"))


def _check_small(qv, adm, ext, C) -> None:
    """Garaje pequeño: admisión abajo y extracción arriba del mismo cerramiento, separadas 1,5 m."""
    from .garage import Check
    C(Check("Admisión y extracción (≤ 5 plazas y ≤ 100 m²)", "≥ 1 de admisión abajo y ≥ 1 de extracción arriba",
            f"{len(adm)} y {len(ext)}", bool(adm) and bool(ext), SRC_3141 + "-2"))
    if adm and ext:
        fa = {o.fachada for o in adm + ext}
        C(Check("Mismo cerramiento", "admisión y extracción en el mismo cerramiento", ", ".join(sorted(fa)) or "—",
                len(fa) == 1 and "" not in fa, SRC_3141 + "-2", "pon la misma fachada en todas"))
        top_adm = max(o.z + o.alto / 2 for o in adm)
        low_ext = min(o.z - o.alto / 2 for o in ext)
        gap = low_ext - top_adm
        C(Check("Separación vertical admisión–extracción", "≥ 1,5 m (borde superior de la admisión a borde inferior "
                "de la extracción)", f"{gap / 1000:.2f} m", gap >= SEP_VERTICAL_MM - 1e-6, SRC_3141 + "-2"))
    if qv is not None:
        need = AE_CM2_LS * qv
        for what, ops in (("admisión", adm), ("extracción", ext)):
            if not ops:
                continue
            miss = [o.name for o in ops if o.area_m2 is None]
            have = sum(o.area_m2 or 0 for o in ops) * 1e4
            C(Check(f"Área de {what}", f"≥ 4·qv = 4 × {qv:.0f} l/s = {need:.0f} cm²", _area_txt(ops),
                    None if miss else have >= need - 1e-6, SRC_T41_AE,
                    ("falta la medida o el % libre de: " + ", ".join(miss)) if miss else ""))


def robot_checks(fd, q_ext_ls: float, adm_z: Sequence[float], floor_z: Optional[float],
                 cuadros_bomberos: int) -> list:
    """Aparcamiento robotizado: 3 ren/h de extracción de humo (SI 5-2.2), 1 ren/h permanente (ordenanza art. 6),
    inmisión abajo (art. 18) y cuadro de mandos (arts. 16 y 18). ``adm_z``: cotas (mm) de las aberturas de
    admisión; ``floor_z``: cota del suelo de la planta (mm)."""
    from .garage import Check
    out: List = []
    C = out.append
    vol = fd.area_m2 * fd.altura_libre / 1000.0 if fd.area_m2 and fd.altura_libre else None
    for ren, what, src in ((REN_HUMO_ROBOT, "Extracción de humo (robotizado)", SRC_ROBOT_SI),
                           (REN_PERMANENTE_ROBOT, "Ventilación permanente (robotizado)", SRC_ROBOT_ORD + ", art. 6")):
        if vol is None:
            C(Check(what, f"≥ {ren:g} ren/h del volumen", f"{q_ext_ls:.0f} l/s", None, src,
                    "pon la superficie útil y la altura libre de la planta"))
        else:
            need = ren * vol / 3.6
            C(Check(what, f"≥ {ren:g} ren/h × {vol:.0f} m³ = {need:.0f} l/s", f"{q_ext_ls:.0f} l/s",
                    q_ext_ls >= need - 1e-6, src))
    if adm_z and floor_z is not None and fd.altura_libre:
        mid = floor_z + fd.altura_libre / 2.0
        high = [z for z in adm_z if z > mid + 1e-6]
        C(Check("Inmisión por la parte inferior (robotizado)", "aberturas de admisión en la mitad inferior "
                "(criterio RedAire)", "todas" if not high else f"{len(high)} por encima de la mitad", not high,
                SRC_ROBOT_ORD + ", art. 18"))
    else:
        C(Check("Inmisión por la parte inferior (robotizado)", "aberturas de admisión abajo", "sin admisión dibujada",
                None, SRC_ROBOT_ORD + ", art. 18", "pon la admisión (rejillas naturales o impulsor)"))
    C(Check("Cuadro de mandos para bomberos (robotizado)", "fuera del aparcamiento o en el acceso a la escalera "
            "compartimentada", f"{cuadros_bomberos} dibujado(s)", None if cuadros_bomberos else False,
            SRC_ROBOT_ORD + ", arts. 16 y 18",
            "comprueba en el plano que está fuera o en el acceso a la escalera" if cuadros_bomberos else
            "pon el «Cuadro de bomberos» fuera del aparcamiento"))
    C(Check("Vía compartimentada de bomberos (robotizado)", "en cada sector, elementos EI 120 y puertas EI2 60-C5 "
            "hasta cada nivel; escalera EI 120 con vestíbulos EI2 45-C5", "de arquitectura", None,
            "CTE DB-SI, SI 5-2.2 y " + SRC_ROBOT_ORD + ", art. 10", "compruébalo en los planos de arquitectura"))
    return out
