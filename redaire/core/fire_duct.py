# SPDX-License-Identifier: GPL-3.0-or-later
"""Conducto protegido EI (foseado o conducto EI de fabricante) en lugar de la compuerta cortafuegos. Sin FreeCAD.

Cuándo hace falta y qué EI pide:

* **Paso por un elemento de sector** (CTE DB-SI SI 1, apartado 3, punto 2 b): elemento pasante que aporte la
  resistencia del elemento atravesado, «conducto EI t (i↔o)». En **redes de control de humos de garaje** la compuerta
  no vale (cerraría la extracción de humos): DB-SI SI 3, apartado 8, punto 2 c), los conductos que atraviesan
  elementos separadores de sectores de incendio deben ser **EI 60** (los que van por un único sector, E300 60). Se
  pide la mayor de las dos.
* **Vertical por fachada cerca de huecos**: Ayuntamiento de Madrid, consulta urbanística CU 58/13 (26-11-2013), sobre
  chimeneas de ventilación y control de humos de garaje adosadas a fachada: por analogía con los conductos de
  extracción de cocinas (DB-SI SI 1, tabla 2.1), los que discurran por fachada **a menos de 1,50 m** de zonas que no
  sean al menos EI 30 o de balcones, terrazas o huecos practicables tendrán una clasificación **EI 30** (o bien
  aislamiento adecuado o la separación horizontal necesaria).

Qué se pone (catalogs/conductos_ei/conductos_ei.json; el técnico puede elegir otro fabricante):

* **Interior**: foseado con placa de yeso resistente al fuego («placa rosa»). RedAire no tiene la ficha de un
  sistema ensayado: capas, espesor y clasificación PENDIENTE, los escribe el técnico.
* **Exterior** (verticales por fachada): conducto de doble pared Jeremias SV-FT (EI 60 con 50 mm de aislamiento;
  EI 120-240 con 100 mm), solo circular de Ø 130 a 800.
"""
from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field
from typing import List, Optional

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs", "conductos_ei",
                    "conductos_ei.json")
SRC_PASO = "CTE DB-SI (2025), SI 1, apartado 3, punto 2 b) (página: VERIFICAR)"
SRC_HUMOS = ("CTE DB-SI (2025), SI 3, apartado 8, punto 2 c) (página: VERIFICAR); recogido en la Guía de "
             "comprobaciones de ventilación del Ayuntamiento de Madrid (dic-2025)")
SRC_FACHADA = ("Ayuntamiento de Madrid, consulta urbanística CU 58/13 (26-11-2013), por analogía con los conductos de "
               "extracción de cocinas del CTE DB-SI SI 1, tabla 2.1")
FACADE_MM = 1500.0            # CU 58/13: a menos de 1,50 m de huecos o zonas no EI 30
FACADE_EI = 30
SMOKE_EI = 60                 # SI 3-8 c: conductos de humos que atraviesan otros sectores
REASONS = ("sector", "fachada", "otro")
REASON_TEXT = {"sector": "paso por un elemento de sector", "fachada": "vertical por fachada cerca de huecos",
               "otro": "otro motivo (lo indica el técnico)"}
DEFAULT = {"interior": "placa_yeso", "exterior": "jeremias_sv_ft_ei60"}
_CAT: dict = {}


def catalog() -> dict:
    if not _CAT:
        with open(PATH, encoding="utf-8") as f:
            _CAT.update({k: v for k, v in json.load(f).items() if not k.startswith("_")})
    return _CAT


def products(where: str = "") -> List[str]:
    """Claves del catálogo, primero las de ``where`` (interior / exterior)."""
    keys = list(catalog())
    return sorted(keys, key=lambda k: (catalog()[k].get("where") != where, keys.index(k)))


def minutes(text: str) -> int:
    """«EI 90 (i↔o)» → 90; sin número → 0."""
    m = re.search(r"EI\s*-?\s*(\d{2,3})", text or "", re.I)
    return int(m.group(1)) if m else 0


@dataclass
class Need:
    ei: int                                   # minutos exigidos (0 = no hace falta)
    direction: str                            # «i↔o» o «» (la norma no fija el sentido)
    why: str
    source: str

    @property
    def text(self) -> str:
        if not self.ei:
            return "no hace falta EI"
        return f"EI {self.ei}" + (f" ({self.direction})" if self.direction else "")


def need_sector(rating: str, smoke: bool) -> Need:
    """EI del conducto que cruza un elemento de sector de resistencia ``rating`` («EI 90» o «PENDIENTE»)."""
    t = minutes(rating)
    if smoke:
        ei = max(t, SMOKE_EI)
        why = (f"red de humos de garaje: conducto EI {SMOKE_EI} al atravesar otros sectores (sin compuerta)"
               + (f"; el elemento es EI {t}" if t > SMOKE_EI else "")
               + ("; resistencia del elemento PENDIENTE" if not t else ""))
        return Need(ei, "i↔o", why, f"{SRC_HUMOS}; {SRC_PASO}")
    return Need(t, "i↔o", "elemento pasante con la resistencia del elemento atravesado"
                + ("" if t else ": resistencia del elemento PENDIENTE"), SRC_PASO)


def need_facade(dist_mm: Optional[float]) -> Need:
    """EI de una vertical por fachada a ``dist_mm`` del hueco más cercano (None = sin medir)."""
    if dist_mm is None:
        return Need(FACADE_EI, "", "distancia al hueco sin medir: se toma la exigencia de menos de 1,50 m",
                    SRC_FACHADA)
    if dist_mm >= FACADE_MM:
        return Need(0, "", f"a {dist_mm / 1000:.2f} m del hueco (≥ 1,50 m)".replace(".", ","), SRC_FACHADA)
    return Need(FACADE_EI, "", f"a {dist_mm / 1000:.2f} m del hueco (< 1,50 m)".replace(".", ","), SRC_FACHADA)


def dist_to_segment(p, q, x) -> float:
    """Distancia 3D del punto x al tramo p-q (mm)."""
    d = [q[i] - p[i] for i in range(3)]
    L2 = sum(c * c for c in d)
    t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, sum((x[i] - p[i]) * d[i] for i in range(3)) / L2))
    return math.dist(x, [p[i] + t * d[i] for i in range(3)])


@dataclass
class Protection:
    """Protección de un tramo, como se guarda en la propiedad ConductosEI de la red."""
    product: str                              # clave del catálogo
    ei: int                                   # EI exigida (min)
    reason: str = "sector"                    # sector | fachada | otro
    layers: str = ""                          # foseado: «2 x 15 mm» (lo escribe el técnico)
    rating: str = ""                          # foseado: clasificación del sistema («EI 60 (ho i↔o)»)
    dist_mm: Optional[float] = None           # fachada: distancia al hueco

    def encode(self) -> str:
        d = "" if self.dist_mm is None else f"{self.dist_mm:.0f}"
        return "|".join((self.product, str(self.ei), self.reason, self.layers.replace("|", "/"),
                         self.rating.replace("|", "/"), d))

    @staticmethod
    def decode(text: str) -> Optional["Protection"]:
        parts = (text or "").split("|")
        if len(parts) < 3 or parts[0] not in catalog():
            return None
        parts += [""] * (6 - len(parts))
        try:
            ei = int(parts[1] or 0)
            dist = float(parts[5]) if parts[5] else None
        except ValueError:
            return None
        return Protection(parts[0], ei, parts[2] if parts[2] in REASONS else "otro", parts[3], parts[4], dist)

    @property
    def data(self) -> dict:
        return catalog()[self.product]

    @property
    def name(self) -> str:
        return self.data["name"]

    @property
    def short(self) -> str:
        """Rótulo corto para la vista y el plano: «EI 60 placa rosa» / «EI 60 Jeremias SV-FT»."""
        what = "placa rosa" if self.data["kind"] == "foseado" else self.data["name"].replace(" EI 120-240", "")\
            .replace(" EI 60", "")
        return f"EI {self.ei} {what}" if self.ei else what


@dataclass
class Check:
    status: str                               # ok (verde) | aviso (ámbar) | mal (rojo: no llega a la EI de la norma)
    lines: List[str] = field(default_factory=list)
    outer: str = ""                           # medida exterior con la protección (para huecos y choques)

    @property
    def text(self) -> str:
        return " · ".join(self.lines)


def _dir_ok(have: str, want: str) -> Optional[bool]:
    """¿El sentido de la clasificación cubre el pedido? None = no se sabe (VERIFICAR)."""
    if not want or "↔" in have:
        return True
    if "VERIFICAR" in have or have.strip().startswith("io"):
        return None
    return False


def check(prot: Protection, need: Need, shape: str, a: float, b: float) -> Check:
    """¿La protección elegida cubre lo que pide la norma? Rojo solo si no llega a los minutos exigidos."""
    d = prot.data
    c = Check("ok")
    c.lines.append(f"Exige {need.text}: {need.why} ({need.source})")
    if not need.ei:
        c.status = "aviso"
        c.lines.append("Según esto no hace falta protección EI; quítala si no la pide otra cosa")
        return c
    if d["kind"] == "foseado":
        c.lines.append(f"{d['name']}: {d['source']}")
        if not prot.rating:
            c.status = "aviso"
            c.lines.append("Clasificación del sistema PENDIENTE: escríbela (p. ej. «EI 60 (ho i↔o)») con su n.º de "
                           "capas y espesor, de la ficha del fabricante")
        else:
            have = minutes(prot.rating)
            if have < need.ei:
                c.status = "mal"
                c.lines.append(f"El sistema es EI {have}: no llega a EI {need.ei}")
            if need.direction and "↔" not in prot.rating:
                c.status = "mal" if c.status == "mal" else "aviso"
                c.lines.append(f"La norma pide ({need.direction}); la clasificación escrita no lo dice")
        if not prot.layers:
            c.lines.append("Capas y espesor de placa PENDIENTE")
        elif shape:
            t = _layers_mm(prot.layers)
            if t:
                c.outer = (f"{a + 2 * t:.0f}x{b + 2 * t:.0f}" if shape != "circular"
                           else f"{a + 2 * t:.0f}x{a + 2 * t:.0f}") + " (placa sin cámara ni perfiles)"
        return c
    # conducto EI de fabricante
    c.lines.append(f"{d['name']}: {d['source']}")
    if d.get("shape") == "circular" and shape != "circular":
        c.status = "aviso"
        c.lines.append(f"{d['name']} solo es circular: para este conducto {shape} usa otro fabricante o el foseado")
    elif d.get("shape") == "circular" and not (d.get("d_min", 0) <= a <= d.get("d_max", 1e9)):
        c.status = "aviso"
        c.lines.append(f"Ø {a:.0f} fuera de la gama Ø {d['d_min']}-{d['d_max']}")
    best = [k for k in d.get("classes", []) if minutes(k[0]) >= need.ei]
    if not best:
        c.status = "mal"
        top = max((minutes(k[0]) for k in d.get("classes", [])), default=0)
        c.lines.append(f"Llega a EI {top}: no cubre EI {need.ei}")
    else:
        oks = [_dir_ok(k[2], need.direction) for k in best]
        if need.direction and not any(o is True for o in oks):
            c.status = "aviso" if c.status != "mal" else "mal"
            c.lines.append(f"La norma pide ({need.direction}); la ficha da {', '.join(sorted({k[2] for k in best}))}: "
                           "confírmalo con el fabricante")
    if prot.reason == "fachada" and not any("o→i" in k[2] or "↔" in k[2] for k in d.get("classes", [])):
        c.lines.append("Dato: el fuego de un hueco actúa desde fuera del conducto (o→i) y la ficha solo da i→o; "
                       "la CU 58/13 no fija el sentido, compruébalo con el fabricante")
    if shape == "circular" and d.get("insulation_mm"):
        w = max(d.get("wall_mm", [0.0]))
        c.outer = f"Ø{a + 2 * (d['insulation_mm'] + w):.0f} exterior (aislamiento {d['insulation_mm']} mm)"
    return c


def _layers_mm(text: str) -> float:
    """«2 x 15 mm» → 30; «15+12,5» → 27,5; sin números → 0."""
    t = (text or "").replace(",", ".")
    m = re.match(r"\s*(\d+)\s*[x×]\s*(\d+(?:\.\d+)?)", t)
    if m:
        return int(m.group(1)) * float(m.group(2))
    return sum(float(v) for v in re.findall(r"\d+(?:\.\d+)?", t)) if "+" in t else \
        (float(re.findall(r"\d+(?:\.\d+)?", t)[0]) if re.findall(r"\d+(?:\.\d+)?", t) else 0.0)


def bc3_text(prot: Protection, size: str, length_m: float, where: str = "") -> tuple:
    """(resumen, texto) de la partida en ml del tramo protegido."""
    d = prot.data
    why = REASON_TEXT.get(prot.reason, "")
    if d["kind"] == "foseado":
        lay = prot.layers or "capas PENDIENTE"
        cls = prot.rating or f"EI {prot.ei} (clasificación PENDIENTE)"
        summary = f"Foseado EI {prot.ei} placa rosa conducto {size}"
        text = (f"Foseado de conducto {size} mm con placa de yeso laminado resistente al fuego (placa rosa), "
                f"{lay}, sobre estructura metálica, sistema ensayado según UNE-EN 1366-1 con clasificación {cls} "
                f"(UNE-EN 13501-3), incluso perfilería, tornillería, sellado de juntas y remates. Motivo: {why}"
                + (f" ({where})" if where else "") + ".")
    else:
        summary = f"Conducto {d['name']} {size}"
        cls = ", ".join(f"{k[0]} ({k[1]} {k[2]})" for k in d.get("classes", []))
        text = (f"Conducto {d['name']} {size} mm, {d['desc']}, clasificación {cls} (UNE-EN 13501-3), "
                f"estanqueidad {d.get('tightness', '')}, incluso piezas, abrazaderas y fijaciones. "
                f"Motivo: {why}" + (f" ({where})" if where else "") + ".")
    return summary[:60], text


def help_text() -> str:
    return ("Conducto EI: paso por sector en redes de humos de garaje, sin compuerta (" + SRC_HUMOS + "); paso por "
            "sector en otras redes, elemento pasante EI t (i↔o) (" + SRC_PASO + "); vertical por fachada a menos de "
            "1,50 m de huecos, EI 30 (" + SRC_FACHADA + ").")
