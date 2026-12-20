# SPDX-License-Identifier: GPL-3.0-or-later
"""Salida al exterior del aire de ventilación de un garaje (Madrid, OCAS art. 20 y anexo I; CTE DB-HS 3, 3.2.1).

Sin FreeCAD. Fuentes (solo apartados y valores; Ordenanza 4/2021 de Calidad del Aire y Sostenibilidad de Madrid,
BOCM 16-04-2021, corrección de errores BOAM 11-05-2021):

* **Art. 20.1**: los conductos de evacuación de la ventilación forzada de garajes cumplen el art. 12 (exclusivos,
  continuos y estancos) y el anexo I (desembocadura en cubierta), salvo los casos de 20.2 y 20.3.
* **Art. 20.2** (desemboca en zona pisable accesible al público): conducto de flujo vertical, boca a ≥ 2,5 m sobre
  la zona pisable y a ≥ 15 m de hueco receptor; conducto protegido en un radio de 2,5 m.
* **Art. 20.3** (locales bajo rasante): a calzada de circulación de vehículos por rejilla, con velocidad de salida
  ≤ 4 m/s.
* **Anexo I.1** (cubierta plana o de menos de 20°): la boca sobrepasa en ≥ 1 m la altura del edificio propio y la de
  cualquier otro en un radio de 15 m (el radio de 50 m es para potencias de combustión > 700 kW: no aplica a la
  ventilación de un garaje, criterio RedAire). **Anexo I.3**: un obstáculo no habitable en la cubierta (torreón,
  recinto de instalaciones…) obliga a separarse ≥ 2 veces su altura o a superarlo en 1 m. Cubiertas de 20° o más:
  gráficos del anexo I.2 (no digitalizados: PENDIENTE en el plano).
* **CTE DB-HS 3, 3.2.1.4**: la boca de expulsión en cubierta, a ≥ 3 m de tomas, aberturas de admisión, puertas,
  ventanas y zonas con personas.

Lo que el modelo no sabe (alturas de los edificios del entorno, huecos receptores, zona pisable) lo dice el técnico
en el cuadro «Salida del aire»; si falta, PENDIENTE.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

SRC_20 = "OCAS Madrid (2021), art. 20"
SRC_AI = "OCAS Madrid (2021), art. 20.1 y anexo I"
SRC_HS = "CTE DB-HS 3, 3.2.1.4"
TIPOS = ("", "cubierta", "zona pisable", "calzada")
TIPO_TXT = {"": "sin decir", "cubierta": "en cubierta (anexo I)",
            "zona pisable": "a zona pisable accesible al público (art. 20.2)",
            "calzada": "a la calzada por rejilla (art. 20.3, garaje bajo rasante)"}
SOBRE_EDIF_M = 1.0         # anexo I.1
RADIO_EDIF_M = 15.0        # anexo I.1 (≤ 700 kW)
PISABLE_ALTURA_M = 2.5     # art. 20.2 a)
PISABLE_HUECO_M = 15.0     # art. 20.2 a)
PISABLE_RADIO_M = 2.5      # art. 20.2 b)
CALZADA_V_MAX = 4.0        # art. 20.3
HS_GAP_M = 3.0             # HS 3 3.2.1.4


@dataclass
class Outlet:
    """Salida al exterior del aire de un extractor de garaje, con lo que dice el técnico."""
    name: str                       # extractor
    tipo: str = ""                  # TIPOS
    q_m3h: float = 0.0              # caudal del extractor
    sobre_edificios_m: float = 0.0  # cubierta: boca sobre el edificio más alto en 15 m (m); 0 = sin dato
    obst_h_m: float = 0.0           # cubierta: altura del obstáculo de cubierta más desfavorable (m); 0 = ninguno
    obst_d_m: float = 0.0           # cubierta: distancia de la boca a ese obstáculo (m)
    sobre_obst_m: float = 0.0       # cubierta: boca sobre ese obstáculo (m), negativo si queda por debajo
    dist_hueco_m: float = 0.0       # distancia a la toma, ventana o hueco receptor más próximo (m); 0 = sin dato
    altura_m: float = 0.0           # zona pisable: boca sobre la zona pisable (m)
    vertical: bool = False          # zona pisable: flujo vertical
    proteccion: bool = False        # zona pisable: protegido en radio de 2,5 m
    bajo_rasante: bool = False      # calzada: el garaje está bajo rasante
    rejilla_m2: float = 0.0         # calzada: área libre de la rejilla de salida (m²)
    inclinada: bool = False         # cubierta de 20° o más (anexo I.2)


def velocity(q_m3h: float, area_m2: float) -> Optional[float]:
    """Velocidad de salida (m/s) por la rejilla; None sin área."""
    return q_m3h / 3600.0 / area_m2 if area_m2 > 0 else None


def check(o: Outlet, madrid: bool = True) -> list:
    """[core.garage.Check] de la salida ``o``. Fuera de Madrid solo el HS 3 (boca en cubierta a 3 m)."""
    from .garage import Check
    out: List = []
    C = out.append
    n = o.name
    if o.tipo not in TIPOS[1:]:
        C(Check(f"Salida del aire de {n}", "en cubierta, a zona pisable o a la calzada (OCAS art. 20)" if madrid else
                "en la cubierta (HS 3, 3.2.1.4)", "sin decir", None, SRC_20 if madrid else SRC_HS,
                "pulsa «Salida del aire» (barra Garaje) y dila"))
        return out
    if not madrid and o.tipo != "cubierta":
        C(Check(f"Salida del aire de {n}", "en la cubierta del edificio", TIPO_TXT[o.tipo], False, SRC_HS,
                "fuera de Madrid, la expulsión va a cubierta salvo que la ordenanza local diga otra cosa"))
        return out
    if o.tipo == "cubierta":
        C(Check(f"{n}: distancia a tomas, ventanas y zonas con personas", f"≥ {HS_GAP_M:g} m",
                f"{o.dist_hueco_m:g} m" if o.dist_hueco_m else "sin dato",
                (o.dist_hueco_m >= HS_GAP_M - 1e-9) if o.dist_hueco_m else None, SRC_HS))
        if not madrid:
            return out
        if o.inclinada:
            C(Check(f"{n}: desembocadura en cubierta inclinada (≥ 20°)", "según los gráficos del anexo I.2",
                    "a comprobar en el plano", None, SRC_AI))
        else:
            C(Check(f"{n}: altura sobre los edificios", f"≥ {SOBRE_EDIF_M:g} m sobre el propio y los de un radio de "
                    f"{RADIO_EDIF_M:g} m", f"{o.sobre_edificios_m:g} m" if o.sobre_edificios_m else "sin dato",
                    (o.sobre_edificios_m >= SOBRE_EDIF_M - 1e-9) if o.sobre_edificios_m else None, SRC_AI + ".1"))
        if o.obst_h_m > 0:
            ok = o.obst_d_m >= 2 * o.obst_h_m - 1e-9 or o.sobre_obst_m >= SOBRE_EDIF_M - 1e-9
            C(Check(f"{n}: obstáculo en la cubierta", f"a ≥ 2 × {o.obst_h_m:g} m = {2 * o.obst_h_m:g} m o superarlo en "
                    "≥ 1 m", f"a {o.obst_d_m:g} m, {o.sobre_obst_m:+g} m sobre él", ok, SRC_AI + ".3"))
    elif o.tipo == "zona pisable":
        C(Check(f"{n}: conducto de flujo vertical", "sí", "sí" if o.vertical else "no", o.vertical, SRC_20 + ".2 a)"))
        C(Check(f"{n}: altura sobre la zona pisable", f"≥ {PISABLE_ALTURA_M:g} m",
                f"{o.altura_m:g} m" if o.altura_m else "sin dato",
                (o.altura_m >= PISABLE_ALTURA_M - 1e-9) if o.altura_m else None, SRC_20 + ".2 a)"))
        C(Check(f"{n}: distancia al hueco receptor", f"≥ {PISABLE_HUECO_M:g} m",
                f"{o.dist_hueco_m:g} m" if o.dist_hueco_m else "sin dato",
                (o.dist_hueco_m >= PISABLE_HUECO_M - 1e-9) if o.dist_hueco_m else None, SRC_20 + ".2 a)"))
        C(Check(f"{n}: protección contra el paso de personas", f"radio de {PISABLE_RADIO_M:g} m",
                "sí" if o.proteccion else "no", o.proteccion, SRC_20 + ".2 b)"))
    else:                                                   # calzada
        C(Check(f"{n}: garaje bajo rasante", "sí (solo así se admite la salida a la calzada)",
                "sí" if o.bajo_rasante else "no", o.bajo_rasante, SRC_20 + ".3"))
        v = velocity(o.q_m3h, o.rejilla_m2)
        C(Check(f"{n}: velocidad de salida por la rejilla", f"≤ {CALZADA_V_MAX:g} m/s",
                f"{v:.2f} m/s ({o.q_m3h:.0f} m³/h en {o.rejilla_m2:g} m²)" if v is not None else "sin área de rejilla",
                (v <= CALZADA_V_MAX + 1e-9) if v is not None else None, SRC_20 + ".3",
                "" if v is not None else "pon el área libre de la rejilla de salida"))
    return out


def min_grille_m2(q_m3h: float) -> float:
    """Área libre mínima (m²) de la rejilla a la calzada para no pasar de 4 m/s."""
    return q_m3h / 3600.0 / CALZADA_V_MAX


def hint(o: Outlet, madrid: bool = True) -> str:
    """Frase en vivo para el cuadro «Salida del aire»: qué falta o qué no cumple."""
    cks = check(o, madrid)
    bad = [c for c in cks if c.ok is False]
    pend = [c for c in cks if c.ok is None]
    if o.tipo == "calzada" and o.q_m3h > 0:
        extra = f" Rejilla de al menos {min_grille_m2(o.q_m3h):.2f} m² libres para {o.q_m3h:.0f} m³/h a 4 m/s."
    else:
        extra = ""
    if bad:
        return "✗ " + "; ".join(f"{c.item}: {c.actual} (exige {c.required})" for c in bad) + "." + extra
    if pend:
        return "Falta: " + "; ".join(f"{c.item} ({c.required})" for c in pend) + "." + extra
    return "✓ Cumple." + extra
