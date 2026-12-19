# SPDX-License-Identifier: GPL-3.0-or-later
"""Usos del edificio: lo que el técnico elige al entrar en RedAire Conductos y las reglas que carga cada uno.

Sin FreeCAD. Al empezar se pregunta primero el **uso** (garaje, oficinas, gimnasio, colegio, viviendas…) y, si ese
uso tiene más de un tipo de proyecto (p. ej. viviendas: ventilación HS 3 o climatización RITE), cuál. Cada tipo de
proyecto es un *ambiente* (``gui/ambientes.py``), que deja el circuito, la sección, las barras y los pasos de ese
trabajo. Aquí van, además, las reglas de aire exterior de los usos climatizados (RITE):

* **Categoría de calidad del aire interior (IDA)**: RITE IT 1.1.4.2.2. IDA 2: oficinas, residencias (locales
  comunes de hoteles y similares, residencias de ancianos y de estudiantes), salas de lectura, museos, salas de
  tribunales, aulas de enseñanza y asimilables y piscinas. IDA 3: edificios comerciales, cines, teatros, salones
  de actos, habitaciones de hoteles y similares, restaurantes, cafeterías, bares, salas de fiestas, gimnasios,
  locales para el deporte (salvo piscinas) y salas de ordenadores.
* **Caudal de aire exterior por persona** (método A, RITE IT 1.1.4.2.3, tabla 1.4.2.1): IDA 2 12,5 l/s; IDA 3
  8 l/s (los mismos valores que ``core/locales.py``).
* **Ocupación de cálculo** cuando el proyecto no la da: densidad de ocupación del CTE DB-SI, SI 3, tabla 2.1
  (m² útiles por persona). Es la ocupación de evacuación: se avisa de que es un valor de partida y el técnico pone
  la real si la conoce («acompaña al técnico»: nunca en silencio).
* **Viviendas**: RITE IT 1.1.4.2.1: en viviendas se cumple la calidad de aire interior con el CTE DB-HS 3.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

SRC_IDA = "RITE IT 1.1.4.2.2 (categoría IDA)"
SRC_QPER = "RITE IT 1.1.4.2.3, tabla 1.4.2.1 (método A, l/s por persona)"
SRC_OCC = "CTE DB-SI, SI 3, tabla 2.1 (densidad de ocupación, m²/persona)"
SRC_VIV = "RITE IT 1.1.4.2.1 (en viviendas, CTE DB-HS 3)"

#: l/s por persona de cada categoría IDA (RITE tabla 1.4.2.1, método A)
LS_PERSONA = {2: 12.5, 3: 8.0}


@dataclass(frozen=True)
class Ocupacion:
    """Una densidad de ocupación del DB-SI (SI 3, tabla 2.1) que aplica al uso."""
    zona: str           # cómo la llama el DB-SI
    m2_persona: float


@dataclass(frozen=True)
class Reglas:
    """Reglas de aire exterior de un ambiente de climatización."""
    ida: int
    por_que: str                        # a qué parte de la lista del RITE pertenece el uso
    ocupaciones: Tuple[Ocupacion, ...]  # la primera, la de partida

    @property
    def ls_persona(self) -> float:
        return LS_PERSONA[self.ida]


#: ambiente de climatización → sus reglas (RITE y DB-SI)
REGLAS: Dict[str, Reglas] = {
    "clima_oficinas": Reglas(2, "oficinas", (Ocupacion("plantas o zonas de oficinas", 10.0),)),
    "clima_colegio": Reglas(2, "aulas de enseñanza y asimilables", (
        Ocupacion("aulas (excepto de escuelas infantiles)", 1.5),
        Ocupacion("aulas de escuelas infantiles y salas de lectura de bibliotecas", 2.0),
        Ocupacion("locales diferentes de aulas (laboratorios, talleres, gimnasios, salas de dibujo…)", 5.0),
        Ocupacion("conjunto de la planta o del edificio", 10.0))),
    "clima_gimnasio": Reglas(3, "gimnasios y locales para el deporte (salvo piscinas)", (
        Ocupacion("zonas de público en gimnasios con aparatos", 5.0),
        Ocupacion("zonas de público en gimnasios sin aparatos", 1.5))),
    "clima_residencias": Reglas(2, "residencias de ancianos y de estudiantes, locales comunes de hoteles y similares",
                                (Ocupacion("zonas de alojamiento (residencial público)", 20.0),)),
}


@dataclass(frozen=True)
class Uso:
    """Una línea de la primera pregunta: el uso y los tipos de proyecto (ambientes) que tiene."""
    key: str
    nombre: str
    ambientes: Tuple[Tuple[str, str], ...]     # (clave del ambiente, cómo se dice en la segunda pregunta)


#: lo que se pregunta al entrar, en este orden
USOS: List[Uso] = [
    Uso("garaje", "Garaje", (("garaje", "Proyecto nuevo de ventilación"),
                             ("asbuilt_garaje", "As-built: la red de un proyecto hecho, desde su DWG"))),
    Uso("oficinas", "Oficinas", (("clima_oficinas", "Climatización y aire exterior"),)),
    Uso("gimnasio", "Gimnasio", (("clima_gimnasio", "Climatización y aire exterior"),)),
    Uso("colegio", "Colegio", (("clima_colegio", "Climatización y aire exterior"),)),
    Uso("viviendas", "Viviendas", (("ventilacion_viviendas", "Ventilación de cada vivienda (VMC, HS 3)"),
                                   ("clima_viviendas", "Climatización de la vivienda"),
                                   ("zonas_comunes", "Zonas comunes del edificio (basuras, trasteros, cuartos "
                                                     "técnicos…)"))),
    Uso("residencias", "Residencias", (("clima_residencias", "Climatización y aire exterior"),)),
]


def uso_de(ambiente: str) -> Optional[Uso]:
    """El uso al que pertenece un ambiente (None si no está en la lista)."""
    for u in USOS:
        if any(a == ambiente for a, _ in u.ambientes):
            return u
    return None


def aire_exterior(ambiente: str, area_m2: float, personas: Optional[float] = None) -> Optional[dict]:
    """Aire exterior mínimo de un local de ese ambiente (método A del RITE).

    Con ``personas`` (la ocupación del proyecto) se usa esa; sin ella, la de partida del DB-SI sobre ``area_m2``,
    y se dice. Devuelve ``{"ls", "m3h", "personas", "estimada", "como", "fuentes"}`` o None si el ambiente no tiene
    reglas de aire exterior (garaje, viviendas, zonas comunes: van por el CTE DB-HS 3 en su ambiente).
    """
    r = REGLAS.get(ambiente)
    if r is None:
        return None
    estimada = personas is None or personas <= 0
    fuentes = [SRC_IDA, SRC_QPER]
    if estimada:
        occ = r.ocupaciones[0]
        personas = area_m2 / occ.m2_persona if occ.m2_persona > 0 and area_m2 > 0 else 0.0
        fuentes.append(SRC_OCC)
        como = (f"IDA {r.ida}: {r.ls_persona:g} l/s·persona × {personas:.1f} personas ESTIMADAS "
                f"({area_m2:g} m² / {occ.m2_persona:g} m²/persona, {occ.zona}; pon la ocupación real si la sabes)")
    else:
        como = f"IDA {r.ida}: {r.ls_persona:g} l/s·persona × {personas:g} personas (ocupación del proyecto)"
    ls = r.ls_persona * personas
    return {"ls": ls, "m3h": ls * 3.6, "personas": personas, "estimada": estimada, "como": como,
            "fuentes": fuentes}


def reglas_texto(ambiente: str) -> List[str]:
    """Las reglas que carga el ambiente, en frases para el aviso de inicio (vacío si no tiene reglas propias)."""
    if ambiente == "clima_viviendas":
        return [f"Aire exterior: el de la ventilación del CTE DB-HS 3 ({SRC_VIV})."]
    r = REGLAS.get(ambiente)
    if r is None:
        return []
    occ = "; ".join(f"{o.zona} {o.m2_persona:g} m²/persona" for o in r.ocupaciones)
    return [f"Calidad del aire interior: IDA {r.ida} ({r.por_que}; {SRC_IDA}).",
            f"Aire exterior: {r.ls_persona:g} l/s por persona ({SRC_QPER}).",
            f"Ocupación de partida si el proyecto no la da: {occ} ({SRC_OCC}). Es la de evacuación: "
            "pon la real si la sabes."]
