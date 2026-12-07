# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco «RedAire VMC»: vivienda individual con ventilación mecánica de doble flujo y recuperación de calor.

Sin FreeCAD. Primera funcionalidad: **definir la vivienda y sus recintos** (lo que dibuja el técnico). Aquí no se
calcula ningún caudal: los caudales del CTE DB-HS 3 son la funcionalidad siguiente y saldrán de
``core/viviendas.py`` (tabla 2.1), que ya usa el ambiente «Ventilación de viviendas» de RedAire.

Lo que sí hay aquí:

* **Tipos de recinto**: los mismos de ``core/viviendas.KINDS`` (tabla 2.1 del HS 3 y sus notas: secos, húmedos,
  cocina-comedor con zona seca y húmeda, y pasos). Así una vivienda dibujada en un banco vale para el otro.
* **Función del recinto en el doble flujo** (HS 3, 3.1.1: el aire circula de los locales secos a los húmedos):
  en los secos van las bocas de **impulsión** (aire nuevo del recuperador), en los húmedos las de **extracción**
  (vuelven al recuperador) y los pasos solo dejan pasar el aire (abertura de paso en la puerta, sin boca).
* **Comprobación de la definición**: avisos de lo que falta para poder calcular (sin recintos secos o húmedos,
  sin altura libre, dormitorios fijados que no cuadran con los dibujados…). Nunca supone un dato en silencio.
* **Pasos** del banco (panel «RedAire VMC · Pasos»), solo con lo que ya existe.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import viviendas as V
from .guide import Step

SISTEMA = "Doble flujo con recuperación de calor (individual, una vivienda)"
SRC_TIPOS = "CTE DB-HS 3, tabla 2.1 y sus notas (tipos de local)"
SRC_FUNCION = "CTE DB-HS 3, 3.1.1 (el aire circula de los locales secos a los húmedos)"

#: tipos de recinto (clave → texto), en el orden en que se ofrecen
KINDS: Dict[str, str] = {k: v[0] for k, v in V.KINDS.items()}
LABEL_KIND: Dict[str, str] = {v: k for k, v in KINDS.items()}

#: función de cada clase de local en el doble flujo
FUNCION = {"seco": "Impulsión", "humedo": "Extracción", "mixto": "Impulsión y extracción",
           "paso": "Paso (sin boca)"}

#: área mínima (m²) de una polilínea seleccionada para tomarla como recinto: por debajo suele ser un pilar, un
#: patinillo o un hueco. HIPÓTESIS de RedAire (no es dato de norma); el técnico puede dibujar el recinto por clics.
MIN_RECINTO_M2 = 1.0


def clase(kind: str) -> str:
    """Clase del local según el HS 3: 'seco', 'humedo', 'mixto' o 'paso'."""
    return V.KINDS.get(kind, ("", "seco"))[1]


def funcion(kind: str) -> str:
    """Función del recinto en el doble flujo (impulsión, extracción, las dos o paso)."""
    return FUNCION.get(clase(kind), FUNCION["seco"])


def is_dorm(kind: str) -> bool:
    return kind in ("dormitorio_principal", "dormitorio")


@dataclass
class Recinto:
    """Un recinto de la vivienda tal como lo ha dibujado el técnico."""
    name: str
    kind: str
    area: float = 0.0              # m²
    altura: float = 0.0            # altura libre (mm); 0 = no dada (PENDIENTE)

    @property
    def volumen(self) -> float:
        """m³ (0 si falta la altura)."""
        return self.area * self.altura / 1000.0 if self.altura > 0 else 0.0


@dataclass
class Definicion:
    """Resumen de la vivienda definida: cuentas y avisos (nada calculado todavía)."""
    name: str
    recintos: List[Recinto] = field(default_factory=list)
    dorm_dibujados: int = 0
    dorm: int = 0                  # los que valen para la tabla 2.1 (fijados por el técnico o los dibujados)
    superficie: float = 0.0        # m², suma de los recintos
    impulsion: List[str] = field(default_factory=list)
    extraccion: List[str] = field(default_factory=list)
    paso: List[str] = field(default_factory=list)
    avisos: List[str] = field(default_factory=list)

    @property
    def completa(self) -> bool:
        """Lista para el paso siguiente (caudales): sin avisos."""
        return not self.avisos


def definicion(name: str, recintos: List[Recinto], dorm_fijados: Optional[int] = None) -> Definicion:
    """Cuentas y avisos de la vivienda. ``dorm_fijados``: dormitorios que dice el técnico (None = los dibujados)."""
    d = Definicion(name, list(recintos))
    d.dorm_dibujados = sum(1 for r in recintos if is_dorm(r.kind))
    d.dorm = d.dorm_dibujados if dorm_fijados is None or dorm_fijados < 0 else int(dorm_fijados)
    d.superficie = round(sum(r.area for r in recintos), 2)
    for r in recintos:
        c = clase(r.kind)
        if c in ("seco", "mixto"):
            d.impulsion.append(r.name)
        if c in ("humedo", "mixto"):
            d.extraccion.append(r.name)
        if c == "paso":
            d.paso.append(r.name)
    a = d.avisos
    if not recintos:
        a.append("Dibuja los recintos de la vivienda (botón «Recinto de la vivienda»)")
        return d
    if not d.impulsion:
        a.append("No hay ningún recinto seco (dormitorio, salón…): no habría dónde impulsar")
    if not d.extraccion:
        a.append("No hay ningún recinto húmedo (cocina, baño, aseo…): no habría dónde extraer")
    if d.dorm_dibujados == 0 and (dorm_fijados is None or dorm_fijados < 0):
        a.append("No hay dormitorios dibujados: di cuántos tiene la vivienda en «Datos de la vivienda» "
                 "(fila de la tabla 2.1) o dibújalos")
    if dorm_fijados is not None and dorm_fijados >= 0 and dorm_fijados != d.dorm_dibujados:
        a.append(f"Has fijado {dorm_fijados} dormitorio(s) y hay {d.dorm_dibujados} dibujado(s): revisa cuál vale")
    sin_altura = [r.name for r in recintos if r.altura <= 0]
    if sin_altura:
        a.append("Falta la altura libre de: " + ", ".join(sin_altura) + " (PENDIENTE: ponla en la planta o en "
                 "«Datos de la vivienda»)")
    if not any(r.kind == "dormitorio_principal" for r in recintos) and d.dorm_dibujados:
        a.append("Ningún dormitorio está marcado como principal (la tabla 2.1 le da su propio caudal)")
    names = [r.name for r in recintos]
    rep = sorted({n for n in names if names.count(n) > 1})
    if rep:
        a.append("Nombres repetidos: " + ", ".join(rep))
    return d


def resumen(d: Definicion) -> str:
    """Una línea: «Vivienda A: 7 recintos, 85,3 m², 3 dormitorios; impulsión en 4, extracción en 2»."""
    if not d.recintos:
        return f"Vivienda {d.name}: sin recintos"
    sup = f"{d.superficie:.1f}".replace(".", ",")
    return (f"Vivienda {d.name}: {len(d.recintos)} recintos, {sup} m², {d.dorm} dormitorio(s); "
            f"impulsión en {len(d.impulsion)}, extracción en {len(d.extraccion)}, paso en {len(d.paso)}")


def next_name(have: List[str]) -> str:
    """Nombre propuesto para una vivienda nueva: A, B, C…"""
    for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if c not in have:
            return c
    return f"V{len(have) + 1}"


def recinto_label(kind: str, vivienda: str, taken: List[str]) -> str:
    """Nombre propuesto: «Dormitorio A», «Baño A (2)»…"""
    base = f"{KINDS.get(kind, 'Recinto').split(' /')[0].split(' (')[0]} {vivienda}".strip()
    name, k = base, 2
    while name in taken:
        name, k = f"{base} ({k})", k + 1
    return name


# ------------------------------------------------------------------ dibujo guiado
def recinto_hint(n_points: int, vivienda: str, area_m2: float = 0.0) -> str:
    """Frase del recuadro amarillo mientras se dibuja el recinto."""
    if n_points == 0:
        return (f"Vivienda {vivienda} · 1 · Pincha las esquinas del recinto sobre el plano (dormitorio, salón, "
                "cocina, baño, pasillo…). O cancela, selecciona su polilínea cerrada del DXF y vuelve a pulsar "
                "«Recinto de la vivienda».")
    if n_points < 3:
        return f"Vivienda {vivienda} · 2 · Sigue por el contorno: {n_points} esquina(s). Hacen falta al menos 3."
    sup = f"{area_m2:.1f}".replace(".", ",")
    return (f"Vivienda {vivienda} · 3 · {n_points} esquinas, {sup} m². Pincha la primera esquina o Enter para "
            "cerrar: luego eliges qué recinto es.")


# ------------------------------------------------------------------ pasos del banco
STEPS: List[Step] = [
    Step("plantas", "Planta de la vivienda y su plano",
         "El asistente de plantas pregunta la cota y la altura libre de la planta y carga su plano (DXF, DWG, PDF o "
         "IFC) a esa cota. La altura libre pasa a los recintos.", "RedAireVMC_Plantas"),
    Step("vivienda", "Crea la vivienda",
         "Nombre, planta y cuántos dormitorios tiene (o los que dibujes). Sistema: doble flujo con recuperación "
         "de calor, una vivienda.", "RedAireVMC_Vivienda"),
    Step("recintos", "Dibuja los recintos",
         "Pincha las esquinas de cada recinto sobre el plano (o selecciona su polilínea cerrada) y di qué es: "
         "dormitorio, salón, cocina, baño, pasillo… Los secos llevarán impulsión y los húmedos extracción.",
         "RedAireVMC_Recinto"),
    Step("revisar", "Revisa la vivienda",
         "Nombre, tipo y altura de cada recinto y los dormitorios de la vivienda, con los avisos de lo que falta. "
         "Cuando no quede ningún aviso, la vivienda está lista para calcular los caudales.", "RedAireVMC_Datos"),
]


def done_steps(state: Dict) -> Dict[str, bool]:
    """Qué pasos están hechos según el estado del documento."""
    return {"plantas": state.get("plantas", 0) > 0,
            "vivienda": state.get("viviendas", 0) > 0,
            "recintos": state.get("recintos", 0) > 0 and state.get("sin_recintos", 1) == 0,
            "revisar": state.get("viviendas", 0) > 0 and state.get("con_avisos", 1) == 0}


def next_step(state: Dict) -> Step:
    """El primer paso sin hacer (el último si ya están todos)."""
    done = done_steps(state)
    return next((s for s in STEPS if not done[s.key]), STEPS[-1])
