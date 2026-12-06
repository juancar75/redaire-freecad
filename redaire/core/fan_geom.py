# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometría de los ventiladores de catálogo (sin FreeCAD): caja, bocas, lado de servicio y conexión
eléctrica, para dibujarlos, sacar su zona de mantenimiento y sus conexiones.

Datos (catálogos S&P que lleva RedAire):

* **S&P CVHT** (cajas de ventilación a transmisión), catálogo «Cajas de ventilación CVHT», Dimensiones
  (pp. 5 y 6), versión horizontal: ancho A, largo B (en el sentido del aire), alto C; boca de impulsión
  D x E centrada a lo ancho y a F1 de la cara superior; aspiración G x H. «Modelos horizontales: con
  transmisión a la derecha visto desde la boca de impulsión» (p. 1): motor y correa de ese lado.
  S&P no da distancia de mantenimiento: la zona del lado de la transmisión va por criterio (PENDIENTE).
* **S&P CHGT** (helicoidales tubulares de desenfumage), catálogo CHGT, Dimensiones (p. 329): caja de
  sección cuadrada □A, largo total E (bridas D incluidas), boca cuadrada □B, puerta de inspección de
  ancho F. «Incorporan puertas de inspección a ambos lados, para facilitar el acceso a las conexiones
  internas» (p. 327). La zona de mantenimiento es el barrido de esas puertas (su ancho F) a cada lado.

* **S&P TD-SILENT y TD-SILENT ECOWATT** (helicocentrífugos en línea), Dimensiones (pp. 24 y 37): largo A,
  ancho C (con la caja de bornes) y alto ØD (modelos 250 a 1000; en 1300 y 2000, ancho D y alto C).
  «Cuerpo-motor desmontable sin necesidad de tocar los conductos» (pp. 20-21 y 33): la zona de
  mantenimiento es la planta del equipo, a la que hay que llegar desde abajo (trampilla en el falso techo).

Las cotas que el catálogo no da (aspiración de la CVHT, que se pone centrada en la cara trasera; paso
de cables) se marcan VERIFICAR donde se usan.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Tuple

# CVHT horizontal: A, B, C, D, E, F1, G (mm)
CVHT = {
    "9/9": (759, 783, 592, 304, 264, 96, 400), "10/10": (821, 837, 618, 337, 293.5, 84, 450),
    "12/12": (945, 959, 680.5, 400, 345, 90.25, 500), "15/15": (1104, 1092, 776, 476, 407, 88, 600),
    "18/18": (1250, 1278, 882, 560, 485, 91, 700), "20/20": (1414, 1495, 1051, 636, 631, 125.5, 800),
    "22/22": (1542, 1638, 1142.5, 697.5, 705.5, 121.25, 900), "25/25": (1697, 1800, 1278, 801, 805, 139, 1000),
    "30/28": (1914, 2005, 1495.5, 874.5, 952.5, 147.75, 1200),
}
# CHGT por diámetro: □A, □B, E (largo total), F (ancho de la puerta de inspección) (mm)
CHGT = {
    400: (509, 423, 520, 304), 450: (567.6, 473, 563, 317), 500: (638, 523, 605, 331),
    560: (718.6, 583, 650, 370), 630: (808, 653, 650, 370), 710: (907.6, 750, 720, 438),
    800: (1007.6, 850, 720, 438), 900: (1126.5, 950, 700, 503), 1000: (1256.5, 1055, 700, 503),
    1250: (1476.5, 1275, 900, 310),
}
SRC_CVHT = "S&P CVHT, catálogo pp. 5-6 (Dimensiones, horizontal) y p. 1 (transmisión a la derecha)"
SRC_TD = ("S&P TD-SILENT, catálogo p. 24 (Dimensiones) y pp. 20-21 (cuerpo-motor desmontable sin tocar los "
          "conductos; caja de bornes orientable 360°)")
SRC_TD_ECO = ("S&P TD-SILENT ECOWATT, catálogo p. 37 (Dimensiones) y p. 33 (cuerpo-motor desmontable abriendo las "
              "bridas de ambas bocas)")
SRC_FICHA = ("S&P, ficha del selector EasyVent (Dimensiones: largo, ancho y alto de la caja y Ø de las bocas; "
             "VERIFICAR la orientación con el dibujo de la ficha)")
SRC_CHGT = "S&P CHGT, catálogo p. 329 (Dimensiones) y p. 327 (puertas de inspección a ambos lados)"
SRC_IRB = "S&P IRB/IRT, catálogo: tabla de dimensiones (A1 x A2 boca, L largo, H2 ancho, H1 alto)"


@dataclass
class FanBox:
    """Caja del ventilador en ejes propios: x a lo largo del aire (de la aspiración a la impulsión),
    y a la izquierda mirando en el sentido del aire, z arriba. Origen en el centro de la caja."""
    family: str
    model: str
    L: float                         # largo en el sentido del aire
    W: float
    H: float
    outlet: Tuple[float, float, float]    # (ancho, alto, z del centro respecto al centro de la caja)
    inlet: Tuple[float, float, float]
    service_sides: Tuple[str, ...]        # «+Y» / «-Y»
    service_depth: Optional[float]        # mm; None = sin dato del fabricante (criterio)
    service_purpose: str
    source: str
    note: str = ""

    def center_from_connection(self, p, ux, positive: bool):
        """Centro de la caja a partir del punto donde arranca la red (``p``, centro de la boca a la que
        se conecta) y del sentido del primer tramo ``ux`` (en planta, hacia fuera del equipo). En
        impulsión la red sale de la boca de impulsión; en extracción entra por la de aspiración."""
        dz = -(self.outlet[2] if positive else self.inlet[2])
        return (p[0] - ux[0] * self.L / 2, p[1] - ux[1] * self.L / 2, p[2] + dz)


def mouths(box: FanBox, center, air):
    """Bocas para el imán del trazado: [(nombre, centro de la boca, sentido hacia fuera)]: la de impulsión
    en la cara delantera (sentido del aire ``air``, en planta) y la de aspiración en la trasera."""
    n = (air[0] ** 2 + air[1] ** 2) ** 0.5 or 1.0
    a = (air[0] / n, air[1] / n)
    out_p = (center[0] + a[0] * box.L / 2, center[1] + a[1] * box.L / 2, center[2] + box.outlet[2])
    in_p = (center[0] - a[0] * box.L / 2, center[1] - a[1] * box.L / 2, center[2] + box.inlet[2])
    return [("impulsión", out_p, (a[0], a[1], 0.0)), ("aspiración", in_p, (-a[0], -a[1], 0.0))]


def _num_model(name: str) -> Optional[str]:
    m = re.search(r"(\d+/\d+)", name or "")
    return m.group(1) if m else None


def fan_box(family: str, model: str, data: Optional[dict] = None) -> Optional[FanBox]:
    """Caja del modelo de catálogo, o None si la familia no tiene geometría cargada."""
    fam = (family or "").upper()
    if "CVHT" in fam:
        k = _num_model(model)
        if k not in CVHT:
            return None
        A, B, C, D, E, F1, G = (float(v) for v in CVHT[k])
        z_out = C / 2 - F1 - E / 2
        return FanBox("S&P CVHT", model, B, A, C, (D, E, z_out), (G, G, 0.0), ("+Y",), None,
                      "transmisión: motor y correa", SRC_CVHT,
                      "aspiración centrada en la cara trasera: VERIFICAR (el catálogo da G x H sin situarla)")
    if "TD-SILENT" in fam or "TD EVO" in fam or "CAB" in fam:
        size = (data or {}).get("size_mm")
        if not size:
            return None
        L, W, H = (float(v) for v in size)
        d = float((data or {}).get("diameter_mm") or 0.0)
        src = SRC_TD_ECO if "TD-SILENT ECOWATT" in fam else SRC_TD if "TD-SILENT" in fam else SRC_FICHA
        return FanBox(family, model, L, W, H, (d, d, 0.0), (d, d, 0.0), ("bajo",), None,
                      "desmontaje del cuerpo-motor sin tocar los conductos (acceso desde abajo)", src,
                      "zona = planta del ventilador: el cuerpo-motor sale sin tocar los conductos")
    if fam.startswith("S&P IRB") or fam.startswith("S&P IRT"):
        size, duct = (data or {}).get("size_mm"), (data or {}).get("duct_mm")
        if not size or not duct:
            return None
        L, W, H = (float(v) for v in size)
        a, b = (float(v) for v in duct)
        src = SRC_FICHA if "ECOWATT" in fam else SRC_IRB
        return FanBox(family, model, L, W, H, (a, b, 0.0), (a, b, 0.0), ("bajo",), None,
                      "tapa de inspección y limpieza (acceso desde abajo)", src,
                      "in-line de bajo perfil: boca rectangular centrada en las dos caras (VERIFICAR la tapa en obra)")
    if "CHGT" in fam:
        d = (data or {}).get("diameter_mm")
        if d is None:
            m = re.search(r"-(\d{3,4})-", model or "")
            d = int(m.group(1)) if m else None
        if d not in CHGT:
            return None
        A, B, E, F = (float(v) for v in CHGT[d])
        return FanBox("S&P CHGT", model, E, A, A, (B, B, 0.0), (B, B, 0.0), ("+Y", "-Y"), F,
                      "puertas de inspección (barrido de la puerta)", SRC_CHGT,
                      f"fondo = ancho de la puerta F = {F:g} mm (criterio: lo que barre al abrirse)")
    return None
