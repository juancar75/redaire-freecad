# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelo de datos de la red de conductos.

Coordenadas en mm (como FreeCAD). Caudales en m3/h. Presiones en Pa.
No depende de FreeCAD: se puede usar y testear con Python puro.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

Point = Tuple[float, float, float]

SHAPES = ("circular", "rectangular", "oval")

# Velocidades de partida por tipo de red: (v máx tronco, v máx ramal final).
# Impulsión, retorno y extracción: criterio HVACDUCT4 (4-6, 3-4 y 4-5 m/s).
# Admisión y expulsión de aire exterior: criterio propio de partida (VERIFICAR), como retorno
# y extracción respectivamente.
SYSTEM_VELOCITIES = {"impulsion": (6.0, 4.0), "retorno": (4.0, 3.0), "extraccion": (5.0, 4.0),
                     "admision": (4.0, 3.0), "expulsion": (5.0, 4.0)}

# Nombre de cada tipo de red en mediciones y listados
SYSTEM_LABELS = {"impulsion": "Impulsión", "retorno": "Retorno", "extraccion": "Extracción",
                 "admision": "Admisión", "expulsion": "Expulsión"}

# Redes que trabajan en sobrepresión (el resto, en depresión): signo de la presión de diseño
POSITIVE_SYSTEMS = ("impulsion", "expulsion")


@dataclass
class Node:
    """Nudo de la red (extremo o cruce de tramos), coordenadas en mm."""
    id: str
    x: float
    y: float
    z: float = 0.0

    @property
    def xyz(self) -> Point:
        """Coordenadas (x, y, z) en mm."""
        return (self.x, self.y, self.z)


@dataclass
class Segment:
    """Tramo recto entre dos nudos."""
    id: str
    n1: str
    n2: str
    shape: Optional[str] = None          # None = la forma por defecto de la red
    fixed_d: Optional[float] = None      # mm, fuerza diámetro (circular)
    fixed_w: Optional[float] = None      # mm, fuerza ancho (rect/oval)
    fixed_h: Optional[float] = None      # mm, fuerza alto (rect/oval)
    material: Optional[str] = None       # None = material por defecto


@dataclass
class Terminal:
    """Rejilla / difusor / boca. Va en un nudo extremo."""
    id: str
    node: str
    flow: float                          # m3/h
    dp: float = 20.0                     # Pa, pérdida propia del terminal
    kind: str = "difusor"
    name: str = ""
    model: str = "manual"                # "manual" o un catálogo de redaire/catalogs
    size: Optional[str] = None           # medida fija (p. ej. "400x150"); None = selección automática
    lwa_max: float = 35.0                # dB(A), límite para la selección automática
    opening: str = ""                    # apertura de regulación del catálogo («5 mm»...); '' = abierta


@dataclass
class Source:
    """Ventilador / climatizador / recuperador: raíz de la red."""
    id: str
    node: str
    name: str = "Ventilador"
    fan_curve: List[Tuple[float, float]] = field(default_factory=list)  # (m3/h, Pa)
    extra_dp: float = 0.0                # Pa, pérdidas fijas (filtros, baterías...)


# Compuertas: tipo en RedAire → PredefinedType de IfcDamper (IFC4)
DAMPER_TYPES = {
    "compuerta de regulación": "BALANCINGDAMPER",
    "compuerta motorizada": "CONTROLDAMPER",
    "compuerta cortafuegos": "FIREDAMPER",
    "compuerta cortahumos": "SMOKEDAMPER",
    "compuerta antirretorno": "BACKDRAFTDAMPER",
}
EXTRA_KINDS = ("genérica",) + tuple(DAMPER_TYPES)
# Compuertas cuya ΔP puede calcularse con SMACNA 1990 Tabla 14-18 (las demás: catálogo)
REGULATING_DAMPERS = ("compuerta de regulación", "compuerta motorizada")


@dataclass
class ExtraLoss:
    """Pérdida de carga fija en un punto de la red (batería, filtro, compuerta...).

    ``kind``: "genérica" o un tipo de compuerta de DAMPER_TYPES (se dibuja en línea con el
    conducto y va al modelo BIM como IfcDamper). ``length``: largo de la compuerta en mm según
    catálogo; None = largo de dibujo representativo. ``method``: "catálogo" usa ``dp``; en
    compuertas de regulación y motorizadas puede ser mariposa, mariposa perfil aerodinámico,
    lamas paralelas u opuestas: la ΔP sale de SMACNA 1990 Tabla 14-18 con ``angle``/``blades``.
    """
    id: str
    node: str
    dp: float                            # Pa (del catálogo del fabricante)
    name: str = ""
    kind: str = "genérica"
    length: Optional[float] = None
    method: str = "catálogo"             # catálogo (dp del fabricante) o un método de la Tabla 14-18
    angle: float = 0.0                   # grados de cierre (0 = abierta)
    blades: Optional[int] = None         # nº de lamas (lamas paralelas/opuestas)
    silencer: Optional[tuple] = None     # silenciador de catálogo: (familia, Ø o None = auto, L/D)

    @property
    def is_damper(self) -> bool:
        return self.kind in DAMPER_TYPES


#: piezas especiales que el proyectista elige a mano en un nudo (sustituyen a la automática del cálculo)
FITTING_PIECES = ["codo de radio", "codo de gajos", "codo a inglete", "transición", "K manual"]


@dataclass
class FittingChoice:
    """Pieza especial elegida por el proyectista en un nudo de la ruta (p. ej. en la sala de ventiladores).

    Sustituye en el cálculo al codo o a la reducción/transición automática de ese nudo:
      - «codo de radio»: R/D (circular, SMACNA 14-10A) o R/W (rectangular, 14-10F);
      - «codo de gajos»: circular, nº de gajos y R/D (14-10B);
      - «codo a inglete»: sin radio (rectangular 14-10D; circular como codo de 2 gajos);
      - «transición»: ángulo total θ de la reducción/ampliación (14-11 / 14-12);
      - «K manual»: K del catálogo del fabricante sobre la velocidad de salida.
    """
    id: str
    node: str
    piece: str
    rd: Optional[float] = None          # R/D (circular) o R/W (rectangular)
    gores: Optional[int] = None
    theta: Optional[float] = None       # grados
    k: Optional[float] = None
    name: str = ""


@dataclass
class Settings:
    """Criterios de cálculo de una red (equivalen a las propiedades de RedConductos en FreeCAD)."""
    shape: str = "circular"
    method: str = "friccion"             # "friccion" | "velocidad"
    target_friction: float = 1.0         # Pa/m
    vmax_main: float = 6.0               # m/s tramos con varias salidas aguas abajo (impulsión)
    vmax_branch: float = 4.0             # m/s ramales finales (impulsión)
    nc: float = 0.0                      # ruido admisible en la sala (NC/RC); 0 = sin criterio acústico
    flex_terminals: bool = False         # conexión flexible a los difusores (core/flexible.py)
    panel_clear_m: float = 0.0           # sin registro a menos de estos m de una rejilla desmontable (0 = no se mira)
    access_panels: bool = True           # registros de inspección y limpieza UNE-EN 12097 (core/registros.py)
    flex_compression: float = 4.0        # % de compresión del flexible (criterio, ASHRAE: máx. 4 %)
    duct_zone: str = "techo_registrable" # dónde va el conducto: core.acoustic.LOCATIONS
    fixed_height: Optional[float] = None  # mm, altura fija rect/oval (falso techo)
    max_aspect: float = 4.0              # relación lado mayor/menor máxima
    material: str = "galvanizado"
    air_temp: float = 20.0               # °C
    snap_tol: float = 5.0                # mm, tolerancia para unir extremos
    system: str = "impulsion"            # impulsion | retorno | extraccion | admision | expulsion
    pressure_class: float = 500.0        # Pa (valor absoluto); el signo lo da `system`
    hanger_spacing: Optional[float] = None  # m, criterio propio (<= SMACNA C-10)
    tube_length: float = 3.0             # m, largo comercial del tubo helicoidal
    leak_class: str = "B"                # UNE-EN 1507 / 12237: A, B, C, D
    floor: str = ""                      # etiqueta de planta o zona (p. ej. "Sótano 1")
    circuit_name: str = ""               # nombre del circuito (p. ej. "UTA-01")
    duct_type: str = "sin_aislar"        # core.insulation.DUCT_TYPES
    insulation_mm: float = 0.0           # mm; 0 = mínimo RITE (si el tipo lleva aislamiento)
    insulation_material: str = "lana_mineral_manta"
    location: str = "interior"           # interior | exterior (RITE IT 1.2.4.2.2)
    treated_air: bool = True             # aire tratado (calor/frío): se comprueba el RITE en impulsión
    double_wall: str = "galva_galva"     # pared doble: core.insulation.DOUBLE_WALL
    union: str = "manguitos"             # preaislados: core.insulation.UNIONS
    climaver: str = "neto"               # producto CLIMAVER: core.climaver.PRODUCTS
    guide: str = "centro"                # eje guía del trazado: centro | arriba | abajo (cara que se mantiene)
    climaver_elbow: str = "tres piezas"      # codo MTR: "redondo" o "tres piezas" (core.climaver.ELBOW_K90)
    ins_measure: str = "une92315"        # medición de aislamiento/CLIMAVER: une92315 (con piezas) | ejes (CYPE)
    panel_waste_pct: float = 10.0        # % de merma del panel CLIMAVER (al rendimiento, no a la medición)
    source_kind: str = ""                # «fancoil» si el origen es un fancoil (sin registro a su salida)
    machine_mouth: str = ""              # boca de impulsión del equipo (fancoil) «ancho x alto» mm: embocadura
    machine_mouth_src: str = ""          # de dónde sale esa medida (catálogo, plano, VERIFICAR)

    @property
    def signed_pressure(self) -> float:
        """Presión de diseño con signo: + en impulsión, − en retorno/extracción."""
        return self.pressure_class if self.system in POSITIVE_SYSTEMS else -self.pressure_class

    @property
    def circuit_label(self) -> str:
        """Etiqueta del circuito para mediciones: 'Impulsión · Sótano 1 · UTA-01' (sin partes vacías)."""
        parts = [SYSTEM_LABELS.get(self.system, self.system), self.floor.strip(), self.circuit_name.strip()]
        return " · ".join(p for p in parts if p)


class Network:
    """Red de conductos: nudos, tramos, terminales, origen y pérdidas adicionales.

    Es un grafo no dirigido; el solver lo orienta en árbol desde el origen (ventilador).
    """
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or Settings()
        self.nodes: Dict[str, Node] = {}
        self.segments: Dict[str, Segment] = {}
        self.terminals: Dict[str, Terminal] = {}
        self.source: Optional[Source] = None
        self.extra_losses: Dict[str, ExtraLoss] = {}
        self.fitting_choices: Dict[str, FittingChoice] = {}
        self.structure: list = []          # vigas y pilares (core.structure.Element): alto máximo bajo viga

    # ------------------------------------------------------------ construcción
    def add_node(self, x: float, y: float, z: float = 0.0, nid: Optional[str] = None) -> Node:
        """Añade un nudo o devuelve el existente dentro de la tolerancia."""
        found = self.find_node((x, y, z))
        if found is not None:
            return found
        nid = nid or f"N{len(self.nodes) + 1}"
        node = Node(nid, float(x), float(y), float(z))
        self.nodes[nid] = node
        return node

    def find_node(self, p: Point, tol: Optional[float] = None) -> Optional[Node]:
        """Nudo más cercano a p dentro de la tolerancia (mm); None si no hay."""
        tol = self.settings.snap_tol if tol is None else tol
        best, best_d = None, tol
        for n in self.nodes.values():
            d = math.dist(n.xyz, p)
            if d <= best_d:
                best, best_d = n, d
        return best

    def add_segment(self, p1: Point, p2: Point, **kw) -> Optional[Segment]:
        """Añade el tramo p1-p2 (crea o reutiliza nudos). Ignora longitud nula y duplicados."""
        a = self.add_node(*p1)
        b = self.add_node(*p2)
        if a.id == b.id:
            return None  # tramo de longitud nula
        for s in self.segments.values():
            if {s.n1, s.n2} == {a.id, b.id}:
                return s  # duplicado
        sid = f"T{len(self.segments) + 1}"
        seg = Segment(sid, a.id, b.id, **kw)
        self.segments[sid] = seg
        return seg

    def add_terminal(self, p: Point, flow: float, dp: float = 20.0, kind: str = "difusor",
                     name: str = "", model: str = "manual", size: Optional[str] = None,
                     lwa_max: float = 35.0) -> Terminal:
        """Coloca una rejilla/difusor en el nudo de p (error si p no está en la red)."""
        node = self.find_node(p)
        if node is None:
            raise ValueError(f"El terminal {name or p} no está sobre ningún extremo de tramo "
                             f"(tolerancia {self.settings.snap_tol} mm)")
        tid = f"R{len(self.terminals) + 1}"
        t = Terminal(tid, node.id, float(flow), float(dp), kind, name or tid, model, size, lwa_max)
        self.terminals[tid] = t
        return t

    def add_extra_loss(self, p: Point, dp: float, name: str = "", kind: str = "genérica",
                       length: Optional[float] = None, method: str = "catálogo", angle: float = 0.0,
                       blades: Optional[int] = None, silencer: Optional[tuple] = None) -> ExtraLoss:
        """Coloca una pérdida fija (Pa) en el nudo de p: batería, filtro, compuerta..."""
        node = self.find_node(p)
        if node is None:
            raise ValueError(f"La pérdida adicional {name or p} no está sobre la ruta")
        eid = f"P{len(self.extra_losses) + 1}"
        if kind not in EXTRA_KINDS:
            raise ValueError(f"Tipo de pérdida desconocido: {kind}")
        if silencer is not None:
            method = "silenciador"
        elif method != "catálogo" and kind not in REGULATING_DAMPERS:
            raise ValueError(f"{name or eid}: la Tabla 14-18 solo vale para compuertas de regulación o "
                             f"motorizadas; para '{kind}' usa la ΔP del catálogo")
        e = ExtraLoss(eid, node.id, float(dp), name or eid, kind, float(length) if length else None,
                      method, float(angle or 0.0), int(blades) if blades else None, silencer)
        self.extra_losses[eid] = e
        return e

    def add_fitting_choice(self, p: Point, piece: str, rd: Optional[float] = None, gores: Optional[int] = None,
                           theta: Optional[float] = None, k: Optional[float] = None, name: str = "",
                           tol: float = 500.0) -> FittingChoice:
        """Pieza especial elegida a mano en el nudo más cercano a p (hasta ``tol`` mm): ver FittingChoice."""
        if piece not in FITTING_PIECES:
            raise ValueError(f"Pieza especial desconocida: {piece}")
        node = self.find_node(p, max(tol, self.settings.snap_tol))
        if node is None:
            raise ValueError(f"La pieza especial {name or p} no está en un nudo de la ruta (codo o cambio de sección)")
        cid = f"E{len(self.fitting_choices) + 1}"
        c = FittingChoice(cid, node.id, piece, rd, gores, theta, k, name or cid)
        self.fitting_choices[cid] = c
        return c

    def lock_sizes(self, locks: Dict[tuple, str]) -> int:
        """Fija la sección de los tramos cuyo par de extremos está en ``locks`` (ver seg_key)."""
        from .section import parse_lock
        n = 0
        for seg in self.segments.values():
            lab = locks.get(seg_key(self.nodes[seg.n1].xyz, self.nodes[seg.n2].xyz))
            if not lab:
                continue
            try:
                shape, a, b = parse_lock(lab)
            except ValueError:
                continue
            if not shape:                           # una sola cota bloqueada (EasyDuct): la otra la calcula
                if (seg.shape or self.settings.shape) not in ("rectangular", "oval"):
                    seg.shape = "rectangular"            # una red circular: el tramo bloqueado pasa a rectangular
                seg.fixed_w, seg.fixed_h, seg.fixed_d = a, b, None
                n += 1
                continue
            seg.shape = shape
            if shape == "circular":
                seg.fixed_d = a
            else:
                seg.fixed_w, seg.fixed_h = a, b
            n += 1
        return n

    def apply_line_sizes(self, rules) -> int:
        """Forma y cotas fijadas al dibujar cada línea (como EasyDuct): ``rules`` = [(a, b, regla)] con a, b los
        extremos de la línea y regla {"forma": "rectangular|circular|oval" o "", "ancho", "alto", "diametro"}
        (0 o ausente = libre, la calcula RedAire). Se aplica a los tramos que caen sobre esa línea."""
        import math
        n = 0

        def on(p, a, b, tol=1.0):
            ab = [b[i] - a[i] for i in range(3)]
            L2 = sum(x * x for x in ab)
            if L2 <= 0:
                return math.dist(p, a) <= tol
            t = max(0.0, min(1.0, sum((p[i] - a[i]) * ab[i] for i in range(3)) / L2))
            return math.dist(p, [a[i] + t * ab[i] for i in range(3)]) <= tol
        for seg in self.segments.values():
            p1, p2 = self.nodes[seg.n1].xyz, self.nodes[seg.n2].xyz
            rule = next((r for a, b, r in rules if on(p1, a, b) and on(p2, a, b)), None)
            if not rule:
                continue
            shape = rule.get("forma") or None
            d, w, h = (float(rule.get(k) or 0) for k in ("diametro", "ancho", "alto"))
            if shape:
                seg.shape = shape
            if (shape or seg.shape) == "circular":
                seg.fixed_d = d or None
            else:
                seg.fixed_w, seg.fixed_h = (w or None), (h or None)
            n += 1
        return n

    def set_source(self, p: Point, name: str = "Ventilador", fan_curve=None, extra_dp: float = 0.0) -> Source:
        """Fija el origen (ventilador/UTA) en el nudo de p, con su curva y pérdidas internas."""
        node = self.find_node(p)
        if node is None:
            raise ValueError("El origen (ventilador) no está sobre ningún extremo de tramo")
        self.source = Source("V1", node.id, name, list(fan_curve or []), float(extra_dp))
        return self.source

    @classmethod
    def from_lines(cls, lines: List[Tuple[Point, Point]], settings: Optional[Settings] = None,
                   split_points: Optional[List[Point]] = None) -> "Network":
        """Crea la red a partir de segmentos rectos sueltos (p.ej. aristas de FreeCAD).

        Parte los tramos donde otro tramo termina en su interior (T dibujada sin cortar)
        y en los ``split_points`` (rejillas colocadas a mitad de un tramo).
        """
        net = cls(settings)
        lines = _split_at_t_junctions(lines, net.settings.snap_tol, split_points)
        for p1, p2 in lines:
            net.add_segment(p1, p2)
        return net

    # ------------------------------------------------------------ utilidades
    def length_m(self, seg: Segment) -> float:
        """Longitud del tramo en metros."""
        return math.dist(self.nodes[seg.n1].xyz, self.nodes[seg.n2].xyz) / 1000.0

    def free_ends(self, exclude=()) -> List[str]:
        """Nudos de un solo tramo (extremos libres), salvo los de ``exclude``."""
        adj = self.adjacency()
        return [n for n, segs in adj.items() if len(segs) == 1 and n not in exclude]

    def adjacency(self) -> Dict[str, List[str]]:
        """Diccionario nudo -> lista de tramos que llegan a él."""
        adj: Dict[str, List[str]] = {nid: [] for nid in self.nodes}
        for s in self.segments.values():
            adj[s.n1].append(s.id)
            adj[s.n2].append(s.id)
        return adj


def seg_key(p1: Point, p2: Point) -> tuple:
    """Clave de un tramo por sus extremos (mm redondeados, sin sentido)."""
    a = tuple(round(c) for c in p1)
    b = tuple(round(c) for c in p2)
    return (a, b) if a <= b else (b, a)


def _point_on_segment(p: Point, a: Point, b: Point, tol: float) -> Optional[float]:
    """Devuelve t en (0,1) si p está en el interior del segmento ab, o None."""
    ab = [b[i] - a[i] for i in range(3)]
    ap = [p[i] - a[i] for i in range(3)]
    L2 = sum(c * c for c in ab)
    if L2 == 0:
        return None
    t = sum(ap[i] * ab[i] for i in range(3)) / L2
    L = math.sqrt(L2)
    if t * L <= tol or (1 - t) * L <= tol:
        return None
    proj = [a[i] + t * ab[i] for i in range(3)]
    if math.dist(proj, p) <= tol:
        return t
    return None


def _split_at_t_junctions(lines, tol, extra=None):
    """Parte cada línea por los extremos de otras (T dibujadas sin cortar) y por los puntos `extra`."""
    endpoints = [p for ln in lines for p in ln] + [tuple(p) for p in (extra or [])]
    out = []
    for a, b in lines:
        cuts = []
        for p in endpoints:
            t = _point_on_segment(p, a, b, tol)
            if t is not None:
                cuts.append((t, p))
        cuts.sort()
        pts = [a] + [p for _, p in cuts] + [b]
        for i in range(len(pts) - 1):
            if math.dist(pts[i], pts[i + 1]) > tol:
                out.append((tuple(pts[i]), tuple(pts[i + 1])))
    return out
