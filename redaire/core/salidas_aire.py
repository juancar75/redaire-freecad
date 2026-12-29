# SPDX-License-Identifier: GPL-3.0-or-later
"""Salidas de aire de ventilación por fachada (gimnasios y otros locales): distancias a ventanas según la ordenanza de
cada municipio y reparto del caudal en varias salidas. Sin FreeCAD.

Solo hay reglas de los municipios cuya ordenanza se ha leído; para el resto, PENDIENTE (nunca se supone que cumple).

* **Torrejón de Ardoz**: PGOU, Normas Urbanísticas, IV.4.2.10. Hasta 0,2 m³/s, 1 m a cualquier hueco de ventana en el
  plano vertical. De 0,2 a 1 m³/s, 2 m en el mismo paramento y 3,50 m a ventanas de otro paramento. Por encima,
  chimenea 1 m más alta que el edificio más alto en 15 m. OJO: en el texto publicado falta la cifra de ese último
  límite («caudales de aire superior a metros cúbico/segundo»); se toma 1 m³/s porque es donde acaba el tramo anterior:
  VERIFICAR. En fachada, a 2,25 m o más de la acera y con rejilla a 45° hacia arriba. El aire se depura antes de
  expulsarlo (no dice la clase de filtro). Salidas en fachadas distintas o a más de 5 m se consideran independientes.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

Item = Tuple[str, str, str, str]


@dataclass(frozen=True)
class Tope:
    """Tramo de caudal de la ordenanza: distancias mínimas a ventanas hasta ``q_m3s``."""
    q_m3s: float
    misma_m: float                # ventanas del mismo paramento
    otra_m: float                 # ventanas de otro paramento


@dataclass(frozen=True)
class Ordenanza:
    municipio: str
    fuente: str
    topes: Tuple[Tope, ...]       # de menor a mayor caudal; por encima del último, chimenea
    separacion_m: float           # a más de esto, dos salidas son independientes
    altura_min_m: float
    notas: Tuple[str, ...] = ()


ORDENANZAS: Dict[str, Ordenanza] = {
    "Torrejón de Ardoz": Ordenanza(
        "Torrejón de Ardoz", "PGOU de Torrejón de Ardoz, IV.4.2.10",
        (Tope(0.2, 1.0, 1.0), Tope(1.0, 2.0, 3.5)), 5.0, 2.25,
        ("Rejilla a 45° que lleve el aire hacia arriba.", "El aire se depura antes de expulsarlo (no fija clase de filtro).",
         "El límite de 1 m³/s para pedir chimenea se deduce: falta la cifra en el texto publicado. VERIFICAR.")),
}
OTRO = "otro"
MUNICIPIOS = [OTRO] + sorted(ORDENANZAS)


@dataclass
class Salida:
    """Rejilla de expulsión en fachada. Distancias en m; 0 = sin dato."""
    id: str
    q_m3h: float
    xy: Tuple[float, float] = (0.0, 0.0)      # mm
    ancho_mm: float = 0.0
    ventana_misma_m: float = 0.0
    ventana_otra_m: float = 0.0
    altura_m: float = 0.0


def tope(o: Ordenanza, q_m3h: float) -> Optional[Tope]:
    """Tramo que aplica a ese caudal (None: chimenea)."""
    return next((t for t in o.topes if q_m3h / 3600.0 <= t.q_m3s + 1e-9), None)


def repartir(q_m3h: float, municipio: str, ventana_misma_m: float, ventana_otra_m: float) -> Optional[dict]:
    """Menor número de salidas iguales con el que el caudal cumple las distancias que hay a las ventanas. None si no se
    conoce la ordenanza o ni repartiendo cumple."""
    o = ORDENANZAS.get(municipio)
    if o is None or q_m3h <= 0:
        return None
    for t in reversed(o.topes):                        # el tramo de más caudal pide menos salidas
        if ventana_misma_m >= t.misma_m and ventana_otra_m >= t.otra_m:
            n = max(1, math.ceil(q_m3h / 3600.0 / t.q_m3s - 1e-9))
            return {"n": n, "q": q_m3h / n, "separacion_m": o.separacion_m if n > 1 else 0.0, "fuente": o.fuente}
    return None


def comprobar(salidas: Sequence[Salida], municipio: str) -> List[Item]:
    """Comprueba las salidas de fachada con la ordenanza del municipio."""
    if not salidas:
        return []
    o = ORDENANZAS.get(municipio)
    if o is None:
        return [("Salidas de aire a la calle", "PENDIENTE", f"{len(salidas)} salida(s): RedAire no tiene la ordenanza de este "
                 "municipio; busca en su plan general la distancia a ventanas según el caudal", "ordenanza municipal")]
    out: List[Item] = []
    f = lambda v: f"{v:.2f}".replace(".", ",")      # noqa: E731
    # las que están a la distancia de «independientes» o menos (entre bordes) cuentan juntas
    grupo = list(range(len(salidas)))
    for i, a in enumerate(salidas):
        for j in range(i):
            b = salidas[j]
            if math.dist(a.xy, b.xy) - (a.ancho_mm + b.ancho_mm) / 2 <= o.separacion_m * 1000.0:
                g, h = grupo[i], grupo[j]
                grupo = [h if x == g else x for x in grupo]
    for i, s in enumerate(salidas):
        juntas = [salidas[k] for k in range(len(salidas)) if grupo[k] == grupo[i]]
        q = sum(x.q_m3h for x in juntas)
        con = f" (con {', '.join(x.id for x in juntas if x is not s)}, a {o.separacion_m:g} m o menos)" if len(juntas) > 1 else ""
        t = tope(o, q)
        if t is None:
            out.append((f"Salida {s.id}", "NO CUMPLE", f"{f(q / 3600)} m³/s{con}: pide chimenea por encima del edificio; "
                        f"reparte el caudal en salidas a más de {o.separacion_m:g} m", o.fuente))
            continue
        need = f"{f(q / 3600)} m³/s{con}: ventanas a {f(t.misma_m)} m en su fachada y {f(t.otra_m)} m en otra"
        falta = s.ventana_misma_m <= 0 or s.ventana_otra_m <= 0
        mal = 0 < s.ventana_misma_m < t.misma_m or 0 < s.ventana_otra_m < t.otra_m
        out.append((f"Salida {s.id}", "NO CUMPLE" if mal else "PENDIENTE" if falta else "CUMPLE",
                    need + (f"; hay {f(s.ventana_misma_m)} y {f(s.ventana_otra_m)}" if not falta or mal else
                            "; mide las distancias y escríbelas en la rejilla"), o.fuente))
        if s.altura_m and s.altura_m < o.altura_min_m:
            out.append((f"Altura de {s.id}", "NO CUMPLE", f"{f(s.altura_m)} m sobre la acera; mínimo {f(o.altura_min_m)}", o.fuente))
    out += [("Condiciones de la ordenanza", "NOTA", n, o.fuente) for n in o.notas]
    return out
