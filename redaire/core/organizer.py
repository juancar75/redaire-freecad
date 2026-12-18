# SPDX-License-Identifier: GPL-3.0-or-later
"""Organizador del proyecto (como el Esquema de SketchUp, ordenado como el IFC) y estilos de color del 3D.

Dos vistas, las dos del IFC:
  - Plantas: estructura espacial (IfcBuildingStorey) → red → clase IFC → elementos.
  - Sistemas: IfcDistributionSystem (un circuito puede cruzar plantas) → red → clase IFC → elementos.

Estilos del 3D (como los de SketchUp): por tipo de elemento, por circuito, por velocidad respecto a la
máxima aplicada al dimensionar, y por estado del cálculo. Rayos X: transparencia aparte.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from .report import critical_name

RGB = Tuple[float, float, float]

STYLES = ["tipo", "circuito", "velocidad", "estado"]
STYLE_LABELS = {"tipo": "Por tipo de elemento", "circuito": "Por circuito",
                "velocidad": "Por velocidad (verde / ámbar / rojo)", "estado": "Por estado del cálculo"}
GREEN, AMBER, RED, GREY = (0.20, 0.66, 0.32), (0.96, 0.66, 0.12), (0.86, 0.18, 0.15), (0.62, 0.64, 0.66)
VEL_AMBER = 0.85             # criterio RedAire: ámbar desde el 85 % de la velocidad máxima, rojo por encima
XRAY_TRANSPARENCY = 70       # %

# clase IFC de cada grupo del organizador (orden en que salen)
IFC_GROUPS: List[Tuple[str, str]] = [
    ("IfcFan", "Ventiladores"),
    ("IfcUnitaryEquipment", "Fancoils"),
    ("IfcAirToAirHeatRecovery", "Recuperadores"),
    ("IfcAirTerminal", "Terminales"),
    ("IfcDamper", "Compuertas"),
    ("IfcDuctSegment", "Tramos"),
    ("IfcDuctFitting", "Piezas"),
    ("IfcCovering", "Aislamiento"),
    ("", "Otros (sin clase IFC)"),
]
GROUP_LABEL = dict(IFC_GROUPS)


def key_ifc_class(key: tuple, fit_kind: str = "") -> str:
    """Clase IFC de un elemento de la red por su clave de geom3d ('seg', 'fit', 'term', 'fan', 'rec'...)."""
    k = key[0]
    if k == "seg":
        return "IfcDuctSegment"
    if k == "fit":
        return "IfcDamper" if fit_kind == "compuerta" else "IfcDuctFitting"
    if k == "term":
        return "IfcAirTerminal"
    if k == "fan":
        return "IfcFan"
    if k == "rec":
        return "IfcAirToAirHeatRecovery"
    if k == "ins":
        return "IfcCovering"
    if k in ("reg", "tapa"):
        return "IfcDuctFitting"            # registro de limpieza o tapa del extremo: pieza del conducto
    return ""


def object_ifc_class(proxy: str, tipo_equipo: str = "", extra_kind: str = "") -> str:
    """Clase IFC de un objeto de RedAire (equipos, terminales, pérdidas)."""
    if proxy == "RedAire_Source":
        return "IfcUnitaryEquipment" if tipo_equipo == "fancoil" else "IfcFan"
    if proxy == "RedAire_Recovery":
        return "IfcAirToAirHeatRecovery"
    if proxy == "RedAire_Terminal":
        return "IfcAirTerminal"
    if proxy == "RedAire_ExtraLoss":
        return "IfcDamper" if "compuerta" in (extra_kind or "").lower() else ""
    return ""


def velocity_color(v: Optional[float], vmax: Optional[float]) -> RGB:
    """Verde por debajo del 85 % de la velocidad máxima, ámbar hasta el 100 %, rojo por encima; gris sin dato."""
    if not v or not vmax:
        return GREY
    r = v / vmax
    return GREEN if r < VEL_AMBER else (AMBER if r <= 1.0 + 1e-9 else RED)


def estado_color(estado: str) -> RGB:
    """VALIDADO verde, COMPLETO NO VALIDADO ámbar, INCOMPLETO o error rojo."""
    e = (estado or "").upper()
    if "NO VALIDADO" in e:
        return AMBER
    if "VALIDADO" in e:
        return GREEN
    return RED if e else GREY


def element_color(style: str, key: tuple, base: RGB, circuit: RGB, estado: str, res=None) -> RGB:
    """Color de un elemento de la red con el estilo elegido (``base`` = su color por tipo)."""
    if style == "circuito":
        return circuit if key[0] in ("seg", "fit", "ins", "reg") else base
    if style == "estado":
        return estado_color(estado)
    if style == "velocidad":
        if key[0] == "seg" and res is not None:
            s = getattr(res, "segments", {}).get(key[1])
            if s is not None:
                return velocity_color(getattr(s, "v", None), getattr(s, "v_max", None))
        return GREY if key[0] in ("fit", "ins", "reg") else base
    return base


@dataclass
class Node:
    """Nodo del árbol del organizador."""
    label: str
    kind: str                                  # planta | sistema | red | grupo | objeto | parte | etiqueta
    obj: str = ""                              # nombre del objeto de FreeCAD (si lo hay)
    sub: Tuple[str, ...] = ()                  # caras del objeto (para seleccionar un tramo o una pieza)
    info: str = ""                             # 2.ª columna: estado, medida, caudal...
    children: List["Node"] = field(default_factory=list)
    ref: tuple = ()                            # (red, clave del cálculo o None = toda la red): ficha e informe

    def find(self, text: str) -> bool:
        """¿Coincide este nodo o alguno de sus hijos con el texto buscado?"""
        t = (text or "").lower()
        return not t or t in self.label.lower() or t in self.info.lower() or any(c.find(t) for c in self.children)


def group_children(items: List[Node], classes: Dict[int, str]) -> List[Node]:
    """Agrupa nodos por clase IFC (``classes``: id(nodo) → clase), en el orden de IFC_GROUPS, sin grupos vacíos."""
    out = []
    for cls, label in IFC_GROUPS:
        kids = [n for n in items if classes.get(id(n), "") == cls]
        if kids:
            out.append(Node(f"{label} ({len(kids)})", "grupo", info=cls or "—", children=kids))
    return out


# ------------------------------------------------------------------ ficha del elemento (como «Info. de la entidad»)
def _n(x, fmt="{:.0f}", unit=""):
    return "PENDIENTE" if x is None else (fmt.format(x).replace(".", ",") + (f" {unit}" if unit else ""))


LOCK_WORDS = {"medida": "medida bloqueada", "ancho": "ancho bloqueado", "alto": "alto bloqueado"}


def segment_card(sr) -> List[Tuple[str, str]]:
    """Datos de un tramo calculado."""
    sec = sr.section.label() if getattr(sr, "section", None) is not None else "PENDIENTE"
    out = [("Tramo", sr.id), ("Medida", sec + (f" ({LOCK_WORDS.get(getattr(sr, 'lock', ''), 'fijada')})"
                                     if getattr(sr, "locked", False) else "")),
           ("Caudal", _n(sr.q, unit="m³/h")), ("Velocidad", _n(sr.v, "{:.2f}", "m/s")),
           ("Velocidad máxima", _n(sr.v_max or None, "{:.1f}", "m/s") + (f" ({sr.v_max_src})" if sr.v_max_src else "")),
           ("Longitud", _n(sr.length / 1000 if sr.length else None, "{:.2f}", "m")),
           ("Pérdida unitaria", _n(sr.r, "{:.2f}", "Pa/m")), ("Fricción", _n(sr.dp_friction, "{:.1f}", "Pa")),
           ("Piezas", _n(sr.dp_fittings, "{:.1f}", "Pa")), ("Acumulada", _n(sr.dp_cum, "{:.1f}", "Pa")),
           ("Material", sr.material or "—")]
    if sr.thickness:
        out.append(("Espesor", _n(sr.thickness, "{:.1f}", "mm")))
    if sr.insulation_mm:
        out.append(("Aislamiento", _n(sr.insulation_mm, unit="mm")))
    if sr.size_src:
        out.append(("Origen de la medida", sr.size_src))
    return out


def terminal_card(tr) -> List[Tuple[str, str]]:
    """Datos de un terminal calculado."""
    out = [("Terminal", tr.name or tr.id), ("Modelo", tr.model), ("Medida", tr.size or "—"),
           ("Caudal", _n(tr.q, unit="m³/h")), ("ΔP terminal", _n(tr.dp_terminal, "{:.1f}", "Pa")),
           ("ΔP desde el ventilador", _n(tr.dp_total, "{:.1f}", "Pa")),
           ("Regulación necesaria", _n(tr.imbalance, "{:.1f}", "Pa")),
           ("LwA", _n(tr.lwa, "{:.0f}", "dB(A)")), ("Alcance", _n(tr.throw, "{:.1f}", "m"))]
    if tr.emb_size:
        out.append(("Embocadura", f"{tr.emb_face} → {tr.emb_size}, {tr.emb_len:.0f} mm, ΔP {_n(tr.emb_dp, '{:.1f}', 'Pa')}"))
    if tr.critical:
        out.append(("Camino crítico", "sí"))
    return out


def network_card(res, label: str, estado: str = "") -> List[Tuple[str, str]]:
    """Datos de una red calculada."""
    out = [("Red", label), ("Estado", estado or "—"), ("Caudal total", _n(res.q_total, unit="m³/h")),
           ("Presión crítica", _n(res.dp_critical, "{:.0f}", "Pa")),
           ("Terminal crítico", critical_name(res) or "—"),
           ("Presión necesaria del ventilador", _n(res.fan_dp_required, "{:.0f}", "Pa")),
           ("Tramos", str(len(res.segments))), ("Terminales", str(len(res.terminals))),
           ("Avisos", str(len(res.warnings)))]
    fs = getattr(res, "fan_selection", None)
    if fs is not None and getattr(fs, "model", ""):
        out.insert(5, ("Ventilador", f"{fs.family} {fs.model}"))
    return out


def card_html(rows: List[Tuple[str, str]]) -> str:
    """Ficha en HTML sencillo para el panel."""
    body = "".join(f"<tr><td style='color:#666;padding-right:8px'>{k}</td><td><b>{v}</b></td></tr>" for k, v in rows)
    return f"<table>{body}</table>"


# ------------------------------------------------------------------ informe filtrado (CSV para Excel)
def report_rows(items) -> Dict[str, List[List[str]]]:
    """``items`` = [(red, res, claves o None)] (claves: ('seg', id) / ('term', id); None = toda la red).
    Devuelve {sección: filas} con cabecera: Tramos, Terminales, Redes."""
    segs = [["Red", "Tramo", "Medida", "Caudal (m³/h)", "v (m/s)", "v máx. (m/s)", "L (m)", "R (Pa/m)",
             "ΔP fricción (Pa)", "ΔP piezas (Pa)", "ΔP acumulada (Pa)", "Material"]]
    terms = [["Red", "Terminal", "Modelo", "Medida", "Caudal (m³/h)", "ΔP terminal (Pa)", "ΔP total (Pa)",
              "Regulación (Pa)", "LwA dB(A)"]]
    nets = [["Red", "Caudal (m³/h)", "Presión crítica (Pa)", "Terminal crítico", "Presión ventilador (Pa)"]]

    def num(x, f="{:.1f}"):
        return "PENDIENTE" if x is None else f.format(x).replace(".", ",")
    for label, res, keys in items:
        ks = set(keys) if keys is not None else None
        if ks is None:
            nets.append([label, num(res.q_total, "{:.0f}"), num(res.dp_critical, "{:.0f}"),
                         critical_name(res), num(res.fan_dp_required, "{:.0f}")])
        for sid, s in sorted(res.segments.items(), key=lambda kv: _natural(kv[0])):
            if ks is not None and ("seg", sid) not in ks:
                continue
            segs.append([label, sid, s.section.label() if s.section is not None else "PENDIENTE",
                         num(s.q, "{:.0f}"), num(s.v, "{:.2f}"), num(s.v_max or None), num(s.length / 1000, "{:.2f}"),
                         num(s.r, "{:.2f}"), num(s.dp_friction), num(s.dp_fittings), num(s.dp_cum), s.material])
        for tid, t in res.terminals.items():
            if ks is not None and ("term", tid) not in ks and ("term", t.name) not in ks:
                continue
            terms.append([label, t.name or tid, t.model, t.size, num(t.q, "{:.0f}"), num(t.dp_terminal),
                          num(t.dp_total), num(t.imbalance), num(t.lwa, "{:.0f}")])
    return {k: v for k, v in (("Redes", nets), ("Tramos", segs), ("Terminales", terms)) if len(v) > 1}


def _natural(s: str):
    import re
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s)]


def write_csv(path: str, sections: Dict[str, List[List[str]]], title: str = "") -> str:
    """CSV para Excel en español (punto y coma, coma decimal, UTF-8 con BOM), una sección tras otra."""
    import csv
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        if title:
            w.writerow([title])
            w.writerow([])
        for name, rows in sections.items():
            w.writerow([name.upper()])
            w.writerows(rows)
            w.writerow([])
    return path


def scope(node: Node) -> Dict[str, Optional[set]]:
    """Redes y elementos bajo un nodo: {red: None (toda) o {claves}} para el informe filtrado."""
    out: Dict[str, Optional[set]] = {}

    def walk(n):
        if n.ref:
            net, key = n.ref
            if key is None:
                out[net] = None
            elif out.get(net, set()) is not None:
                out.setdefault(net, set()).add(key)
        for c in n.children:
            walk(c)
    walk(node)
    return out


# ------------------------------------------------------------------ cortes horizontales (planos de sección)
def floor_slab(cotas: List[Tuple[str, float]], floor: str, below: float = 50.0,
               default_height: float = 3500.0) -> Optional[Tuple[float, float]]:
    """Franja de una planta para aislarla con dos planos de corte: de su suelo (menos ``below``) al suelo de la
    planta de encima (o suelo + ``default_height`` si es la última). None si la planta no existe."""
    cs = sorted(cotas, key=lambda kv: kv[1])
    for i, (name, z) in enumerate(cs):
        if name == floor:
            top = cs[i + 1][1] if i + 1 < len(cs) else z + default_height
            return (z - below, top - 1.0)
    return None
