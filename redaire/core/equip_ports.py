# SPDX-License-Identifier: GPL-3.0-or-later
"""Puertos de conexión de los equipos que no son de aire: agua, condensados, refrigerante y eléctrica.

Cada equipo (fancoil, recuperador) tiene, además de sus bocas de conducto (core/recovery_geom.py y
core/ports.py), los puntos donde el instalador de tuberías o el electricista tiene que llegar. Aquí se
calcula dónde están, en coordenadas del documento, para:

- dibujarlos en la lámina (capa RA_PUERTOS, símbolo con su código y tabla en la leyenda);
- exportarlos al IFC como IfcDistributionPort con su tipo (PIPE, CABLE) y su sistema (CHILLEDWATER,
  HEATING, DRAINAGE, ELECTRICAL, REFRIGERATION), para que otros oficios los encuentren;
- engancharse a ellos con el imán (las bocas de conducto) al trazar.

Fuentes y grado de exactitud (``exact``):

- **Daikin FWD**: bocas de la batería principal (4) y de la adicional (4DF, solo FWD-AF) y desagüe
  horizontal (2, Ø17) acotados en las vistas laterales del plano dimensional 4TW60224-1A (hoja A para
  04-10, hoja B para 12-18); rosca macho 3/4" en 04-10 y 1" en 12-18. La batería viene con las
  conexiones a la izquierda y se puede girar 180° (manual 4PW17549-1 p. 1): propiedad LadoAgua, que
  elige la vista del plano. El plano no dice qué boca es la entrada: se toma la inferior, como recomienda
  Daikin para sus fancoils FWV/FWL/FWM (manual 4PW17548: «water inlet from the bottom side of the heat
  exchanger and the outlet on the upper side»), y se anota. Cables por el paso de membrana del panel lateral **opuesto** (manual p. 3), sin cota:
  centro del panel, VERIFICAR.
- **Recuperadores**: conexión eléctrica en el lateral largo del cuadro eléctrico (propiedad
  LadoCuadroElectrico; Luymar UR-EC, manual de instalación ap. 10 y catálogo 2020 p. 34). Desagüe de
  condensados de la bandeja del intercambiador: diámetro y posición VERIFICAR en el plano del modelo.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

Pt3 = Tuple[float, float, float]

# tipo de puerto -> (código en el plano, nombre, IfcDistributionPortTypeEnum, IfcDistributionSystemEnum, sentido)
KINDS = {
    "agua_ida": ("AI", "Agua fría · entrada", "PIPE", "CHILLEDWATER", "SINK"),
    "agua_retorno": ("AR", "Agua fría · salida", "PIPE", "CHILLEDWATER", "SOURCE"),
    "agua_calor_ida": ("CI", "Agua caliente · entrada", "PIPE", "HEATING", "SINK"),
    "agua_calor_retorno": ("CR", "Agua caliente · salida", "PIPE", "HEATING", "SOURCE"),
    "agua_ida_2t": ("AI", "Agua (frío/calor) · entrada", "PIPE", "CHILLEDWATER", "SINK"),
    "agua_retorno_2t": ("AR", "Agua (frío/calor) · salida", "PIPE", "CHILLEDWATER", "SOURCE"),
    "condensados": ("C", "Desagüe de condensados", "PIPE", "DRAINAGE", "SOURCE"),
    "refrigerante_liquido": ("RL", "Refrigerante · línea de líquido", "PIPE", "REFRIGERATION", "SOURCEANDSINK"),
    "refrigerante_gas": ("RG", "Refrigerante · línea de gas", "PIPE", "REFRIGERATION", "SOURCEANDSINK"),
    "electrica": ("E", "Alimentación eléctrica y control", "CABLE", "ELECTRICAL", "SINK"),
}
LAYER = "RA_PUERTOS"
VERIFY = "posición en la cara: VERIFICAR"


@dataclass
class EqPort:
    """Conexión de un equipo: tipo, medida, punto (mm, documento) y sentido hacia fuera de la cara."""
    owner: str
    kind: str
    size: str
    point: Pt3
    normal: Pt3
    source: str
    exact: bool = False          # True: la posición sale del plano; False: cara conocida, cota a verificar
    note: str = ""

    @property
    def code(self) -> str:
        return KINDS[self.kind][0]

    @property
    def name(self) -> str:
        return KINDS[self.kind][1]

    def ifc(self) -> str:
        """Elemento de la propiedad Puertos para el IFC: nombre,sentido,x,y,z,tipo,sistema."""
        _, _, ptype, system, direction = KINDS[self.kind]
        x, y, z = self.point
        return f"{self.kind},{direction},{x:.1f},{y:.1f},{z:.1f},{ptype},{system}"


def _at(center: Pt3, ux, lx: float, ly: float, lz: float) -> Pt3:
    """Punto local (lx a lo largo de ux, ly a la izquierda, lz arriba) en coordenadas del documento."""
    uy = (-ux[1], ux[0])
    return (center[0] + ux[0] * lx + uy[0] * ly, center[1] + ux[1] * lx + uy[1] * ly, center[2] + lz)


def _dir(ux, lx: float, ly: float) -> Pt3:
    uy = (-ux[1], ux[0])
    return (ux[0] * lx + uy[0] * ly, ux[1] * lx + uy[1] * ly, 0.0)


def _side_sign(side: str) -> float:
    return 1.0 if side.upper().startswith("+") else -1.0


def fancoil_thread(conn: str) -> str:
    """'3/4" macho' -> '3/4" macho' (tal cual del catálogo; '-' si no hay)."""
    return (conn or "-").strip()


# Daikin FWD, plano dimensional 4TW60224-1A (hoja A: FWD04-10, alto 280 y fondo 559; hoja B: FWD12-18,
# alto 352 y fondo 718). Cotas de las vistas laterales: (distancia desde el extremo de admisión, desde la
# cara superior) en mm. La vista inferior del plano es el lateral izquierdo visto desde fuera (bandeja abajo,
# admisión a la derecha); la superior, el derecho girado 180° (bandeja arriba). Batería principal «4»
# (dos bocas), adicional «4DF» (dos bocas, solo AF), desagüe horizontal «2» Ø17 a 28 mm de la base.
FWD_SIDE = {
    "A": {"alto": 280.0, "fondo": 559.0, "desague": 319.0, "fuente": "Daikin 4TW60224-1A_A (FWD04-10)",
          "+Y": {"4": [(481.0, 101.0), (363.0, 166.0)], "4DF": [(409.0, 49.0), (312.0, 164.0)]},
          "-Y": {"4": [(444.0, 69.0), (400.0, 197.0)], "4DF": [(409.0, 49.0), (312.0, 164.0)]}},
    "B": {"alto": 352.0, "fondo": 718.0, "desague": 392.0, "fuente": "Daikin 4TW60224-1A_B (FWD12-18)",
          "+Y": {"4": [(617.0, 135.0), (473.0, 204.0)], "4DF": [(523.0, 74.0), (365.0, 188.0)]},
          "-Y": {"4": [(579.0, 98.0), (506.0, 241.0)], "4DF": [(510.0, 57.0), (382.0, 215.0)]}},
}
FWD_DRAIN_FROM_BASE = 28.0
FWD_DRAIN_D = 17.0
INOUT = ("entrada por la boca inferior y salida por la superior: recomendación de Daikin en sus fancoils "
         "FWV/FWL/FWM (manual 4PW17548); el manual del FWD (4PW17549-1) y su plano no lo indican")


def fwd_sheet(model: dict) -> str:
    """Hoja del plano 4TW60224-1A de un modelo FWD: «A» (04-10) o «B» (12-18)."""
    alto = float((model.get("medidas_mm") or {}).get("alto", 0) or 0)
    return "B" if alto > 300 else "A"


def daikin_fwd(owner: str, model: dict, center: Pt3, ux, water_side: str) -> List[EqPort]:
    """Conexiones de un Daikin FWD. ``center``: centro del cuerpo (mm); ``ux``: sentido del aire (de la
    admisión a la boca de impulsión); ``water_side``: '+Y' (izquierda mirando hacia la impulsión) o '-Y'.

    Posición de las bocas de agua y del desagüe: plano 4TW60224-1A (vistas laterales, cotas desde el
    extremo de admisión y desde la cara superior). Cables: panel lateral opuesto (manual 4PW17549-1 p. 3);
    el plano no acota el paso de membrana."""
    dims = model.get("medidas_mm") or {}
    L, W, H = (float(dims.get(k, 0.0) or 0.0) for k in ("fondo", "ancho", "alto"))
    side = "+Y" if _side_sign(water_side) > 0 else "-Y"
    s = _side_sign(side)
    sheet = FWD_SIDE[fwd_sheet(model)]
    src = sheet["fuente"] + (", vista lateral inferior (izquierda)" if side == "+Y" else
                             ", vista lateral superior (derecha, girada 180°)")
    four = int(model.get("tubos", 2) or 2) == 4
    thread = fancoil_thread(model.get("conexion_agua", ""))
    face = s * W / 2
    n = _dir(ux, 0.0, s)

    def at(d_intake, from_top):
        return _at(center, ux, -L / 2 + d_intake, face, H / 2 - from_top)
    out = []
    coils = [("4", "agua_ida" if four else "agua_ida_2t", "agua_retorno" if four else "agua_retorno_2t", thread)]
    if four:
        coils.append(("4DF", "agua_calor_ida", "agua_calor_retorno",
                      fancoil_thread(model.get("conexion_agua_calor", thread))))
    for key, ida, ret, size in coils:
        low, high = sorted(sheet[side][key], key=lambda c: -c[1])      # la más baja: entrada (4PW17548)
        for kind, (d, t) in ((ida, low), (ret, high)):
            out.append(EqPort(owner, kind, size, at(d, t), n, f"{src}, boca {key}", True, INOUT))
    dr = model.get("desague_mm")
    out.append(EqPort(owner, "condensados", f"Ø{FWD_DRAIN_D:g} mm (plano; Ø{dr:g} en la tabla web)" if dr else
                      f"Ø{FWD_DRAIN_D:g} mm", at(sheet["desague"], H - FWD_DRAIN_FROM_BASE), n,
                      f"{src}, desagüe 2 (horizontal); lado hidráulico según 4PW17549-1 p. 2", True))
    out.append(EqPort(owner, "electrica", "fuerza y control", _at(center, ux, 0.0, -face, 0.0), _dir(ux, 0.0, -s),
                      "Daikin 4PW17549-1 p. 3: paso de membrana del panel lateral opuesto a las conexiones "
                      "hidráulicas; regleta tras el panel inferior", False,
                      "posición en el panel: VERIFICAR (el plano 4TW60224-1A no la acota)"))
    return out


# S&P CAD-COMPACT: cota K de las dos salidas de condensados 1/2" desde cada extremo (catálogo pp. 56-57)
CAD_COMPACT_K = {"500": 256.0, "900": 328.0, "1300": 403.0, "1800": 393.0, "2500": 385.0, "3200": 552.0,
                 "4500": 594.0}


def recovery(owner: str, family: Optional[str], center: Pt3, ux, L: float, W: float, H: float,
             electric_side: str, model: str = "") -> List[EqPort]:
    """Conexión eléctrica (cuadro) y desagüe de condensados de un recuperador, por familia:

    - S&P CAD-COMPACT (catálogo pp. 55-57): armario eléctrico en el lateral de acceso a filtros; dos
      salidas de condensados 1/2" abajo en ese mismo lateral, a la cota K de cada extremo.
    - Luymar UR-EC (catálogo 2020 p. 46, distribución horizontal): desagüe Ø12 mm abajo en una cara de
      bocas, entre las dos bocas; el plano no dice cuál de las dos caras ni lo acota.
    - ARFIT ECOEVO 3 H (catálogo CTA26B1 p. 135): cuadro eléctrico QE en un lateral largo, arriba, en el
      módulo central; desagüe Ø22 abajo en el lateral opuesto.

    Lo que el fabricante no acota se pone en el centro de la cara y se marca VERIFICAR."""
    s = _side_sign(electric_side)
    n = _dir(ux, 0.0, s)
    face = s * W / 2
    out = []
    if family == "sp_cad_compact":
        src = "S&P CAD-COMPACT, catálogo pp. 55-57"
        out.append(EqPort(owner, "electrica", "armario eléctrico", _at(center, ux, 0.0, face, 0.0), n, src, False,
                          "lateral de acceso a filtros; posición a lo largo: VERIFICAR (no acotada)"))
        m = re.search(r"(\d{3,4})\s*$", model or "")
        k = CAD_COMPACT_K.get(m.group(1)) if m else None
        for sx in (-1.0, 1.0):
            if k is not None:
                out.append(EqPort(owner, "condensados", '1/2"', _at(center, ux, sx * (L / 2 - k), face, -H / 2), n,
                                  src + f" (cota K = {k:g} mm)", True))
        if k is None:
            out.append(EqPort(owner, "condensados", '1/2"', _at(center, ux, 0.0, face, -H / 2), n, src, False,
                              "dos salidas a la cota K de cada extremo: modelo sin cota, VERIFICAR"))
        return out
    if family == "luymar_ur_ec":
        src = "Luymar UR-EC, catálogo 2020 p. 46 (desagüe Ø12) y manual de instalación ap. 10 (cuadro)"
        out.append(EqPort(owner, "electrica", "fuerza y control", _at(center, ux, 0.0, face, 0.0), n, src, False,
                          VERIFY + " (lado: propiedad LadoCuadroElectrico)"))
        out.append(EqPort(owner, "condensados", "Ø12 mm", _at(center, ux, -L / 2, 0.0, -H / 2), _dir(ux, -1.0, 0.0),
                          src, False, "cara de bocas y posición: VERIFICAR (el plano no dice cuál ni lo acota)"))
        return out
    if family == "arfit_ecoevo3":
        src = "ARFIT ECOEVO 3 H, catálogo CTA26B1 p. 135"
        out.append(EqPort(owner, "electrica", "cuadro eléctrico QE", _at(center, ux, 0.0, face, H / 2 - 100.0), n, src,
                          False, "módulo central, arriba; cota: VERIFICAR (no acotada)"))
        out.append(EqPort(owner, "condensados", "Ø22 mm", _at(center, ux, 0.0, -face, -H / 2), _dir(ux, 0.0, -s), src,
                          False, "lateral opuesto al cuadro, abajo; posición a lo largo: VERIFICAR (no acotada)"))
        return out
    out.append(EqPort(owner, "electrica", "fuerza y control", _at(center, ux, 0.0, face, 0.0), n,
                      "lateral del cuadro eléctrico", False, VERIFY + " (lado: propiedad LadoCuadroElectrico)"))
    out.append(EqPort(owner, "condensados", "VERIFICAR", _at(center, ux, L / 4, face, -H / 2), n,
                      "bandeja del intercambiador", False, "diámetro y posición: VERIFICAR en el plano del modelo"))
    return out


def fan(owner: str, box, center: Pt3, air) -> List[EqPort]:
    """Conexión eléctrica de un ventilador de catálogo (core/fan_geom.FanBox): del lado de servicio
    (motor y transmisión de la CVHT; puerta de la CHGT). El catálogo no la acota: VERIFICAR."""
    side = box.service_sides[0]
    s = _side_sign(side) if side != "bajo" else 1.0        # TD: caja de bornes orientable 360° (VERIFICAR)
    return [EqPort(owner, "electrica", "motor (fuerza)", _at(center, air, 0.0, s * box.W / 2, 0.0), _dir(air, 0.0, s),
                   box.source, False, "lado del motor; posición en el panel: VERIFICAR (no acotada)")]


def legend_rows(ports: Sequence[EqPort]) -> List[List[str]]:
    rows = []
    for p in ports:
        rows.append([p.code, p.owner, p.name, p.size, p.source + ("" if p.exact else " · " + p.note)])
    return rows


LEGEND_HEAD = ["Cód.", "Equipo", "Conexión", "Medida", "Fuente"]


def text(ports: Sequence[EqPort]) -> str:
    """Texto para la propiedad PuertosEquipo del objeto."""
    return " | ".join(f"{p.code} {p.name}: {p.size} en ({p.point[0]:.0f}, {p.point[1]:.0f}, {p.point[2]:.0f})"
                      + ("" if p.exact else " (VERIFICAR)") for p in ports)


def parse_ifc(item: str):
    """'nombre,sentido,x,y,z[,tipo,sistema]' -> (nombre, sentido, (x,y,z), tipo o None, sistema o None)."""
    f = item.split(",")
    if len(f) not in (5, 7):
        raise ValueError(f"Puerto mal escrito: {item!r}")
    pt = tuple(float(v) for v in f[2:5])
    return f[0], f[1], pt, (f[5] if len(f) == 7 else None), (f[6] if len(f) == 7 else None)

