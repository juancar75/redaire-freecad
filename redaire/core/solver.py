# SPDX-License-Identifier: GPL-3.0-or-later
"""Cálculo completo de la red: topología, caudales, dimensionado, presiones,
camino crítico, ventilador y mediciones."""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import fabrication as fab
from .data import load_config
from .fittings import Fitting, GenericLibrary
from .smacna_fittings import SmacnaLibrary
from .friction import dynamic_pressure, pressure_gradient
from .model import POSITIVE_SYSTEMS, SYSTEM_LABELS, Network, Segment
from .section import Section
from .sizing import candidates, select


OUTLET_KIND = "salida exterior"     # boca de expulsión de la descarga del extractor (vertical hasta cubierta)


class NetworkError(Exception):
    """Error de topología que impide calcular."""


@dataclass
class SegmentResult:
    """Resultado de un tramo: caudal, sección, velocidades, pérdidas, chapa, espesor, cuelgues."""
    id: str
    n_from: str
    n_to: str
    q: float = 0.0
    n_terminals: int = 0
    length: float = 0.0
    section: Optional[Section] = None
    size_ok: bool = True
    v_max: float = 0.0                       # m/s, límite aplicado al dimensionar
    v_max_src: str = ""                      # de dónde sale ese límite
    v: float = 0.0
    v_eq: float = 0.0
    r: float = 0.0
    dp_friction: float = 0.0
    dp_fittings: Optional[float] = 0.0      # None = pendiente
    dp_cum: Optional[float] = 0.0           # acumulada desde el ventilador al final del tramo
    material: str = ""
    sheet_m2: float = 0.0
    thickness: Optional[float] = None       # espesor comercial adoptado (mm)
    thickness_nominal: Optional[float] = None  # espesor nominal SMACNA (mm)
    thickness_src: str = ""
    reinforcement_code: str = ""          # rectangular con refuerzo: clase SMACNA (A…L) en las uniones
    hangers: Optional[int] = None
    hanger_rod: object = None
    hanger_info: Optional[dict] = None     # soportes: tabla SMACNA, perfil, comprobaciones UNE-EN 12236
    insulation_mm: float = 0.0              # espesor de aislamiento del tramo (mm)
    insulation_m2: float = 0.0              # m² de aislamiento exterior (superficie del conducto)
    insulation_src: str = ""
    flex_pdcf: float = 0.0                  # flexible: factor de compresión aplicado (0 = no es flexible)
    flex_src: str = ""
    climaver_m2: float = 0.0                # CLIMAVER: medición UNE 92315 (cara exterior)
    panel_m2: float = 0.0                   # CLIMAVER: panel necesario (con pliegues y solapa)
    reinforcement_mm: Optional[float] = None  # CLIMAVER: separación de refuerzos (None = sin refuerzo)
    section_free: object = None             # sección libre (aislado por dentro); None = la nominal

    @property
    def flow_section(self):
        """Sección por la que pasa el aire: la libre si el conducto va aislado por dentro."""
        return self.section_free or self.section
    tubes: Optional[int] = None             # tubos helicoidales de largo comercial
    kg: float = 0.0
    fittings: List[str] = field(default_factory=list)
    locked: bool = False                    # medida fijada por el usuario
    lock: str = ""                          # qué fijó: "medida", "ancho" o "alto" (bloquear cota, como EasyDuct)
    size_src: str = ""                      # por qué tiene esa medida si no es el dimensionado
    clear_height: Optional[float] = None    # mm libres del suelo a la cara inferior (tramos horizontales)

    @property
    def dp_total(self) -> Optional[float]:
        """Pérdida del tramo (fricción + piezas) en Pa; None si alguna pieza está PENDIENTE."""
        if self.dp_fittings is None:
            return None
        return self.dp_friction + self.dp_fittings


@dataclass
class TerminalResult:
    """Resultado de un terminal: selección de catálogo, ΔP, ruido, alcance y regulación necesaria."""
    id: str
    name: str
    node: str
    q: float
    dp_terminal: Optional[float]
    dp_total: Optional[float] = None
    imbalance: Optional[float] = None
    critical: bool = False
    route: List[str] = field(default_factory=list)
    model: str = "manual"
    size: str = ""
    lwa: Optional[float] = None
    throw: Optional[float] = None
    vk: Optional[float] = None
    dp_source: str = "manual"
    fit_note: str = ""                  # regla de colocación aplicada (rejillas en conducto rectangular)
    # embocadura (core/embocadura.py): cara del conducto -> boca de la rejilla
    emb_face: str = ""
    emb_size: str = ""                  # boca de la rejilla en la cara (ancho x alto, ya girada si va girada)
    emb_len: float = 0.0                # mm
    emb_k: Optional[float] = None
    emb_dp: Optional[float] = None
    emb_src: str = ""


@dataclass
class Result:
    """Resultado completo del cálculo de una red (lo que muestran las pestañas)."""
    segments: Dict[str, SegmentResult]
    fittings: Dict[str, Fitting]
    terminals: Dict[str, TerminalResult]
    q_total: float = 0.0
    dp_critical: Optional[float] = None
    critical_terminal: Optional[str] = None
    fan_dp_required: Optional[float] = None
    fan_point: Optional[tuple] = None
    fan_selection: Optional[object] = None   # core.equipment.FanSelection si hay ventilador de catálogo
    fan_sound: Optional[object] = None       # core.fan_sound.FanSound: potencia sonora del ventilador por bandas
    fan_power_w: Optional[float] = None      # W absorbidos (dato del usuario): SFP de la UNE-EN 16798-3
    warnings: List[str] = field(default_factory=list)
    library: str = ""
    une: object = None
    ins_lines: list = field(default_factory=list)   # UNE 92315: piezas sobre la medición por ejes
    registros: list = field(default_factory=list)   # core/registros.py (UNE-EN 12097)
    machine_mouth: Optional[dict] = None    # embocadura de la boca del equipo al primer tramo (_machine_mouth)
    flex: list = field(default_factory=list)        # conexiones flexibles: {terminal, d, m, tramos}                      # medición UNE 100716 / 100717
    settings: object = None
    system: str = ""
    pressure: float = 0.0
    seal_class: str = ""

    @property
    def fabrication_issues(self) -> List[str]:
        """Tramos sin espesor de tabla (requieren refuerzo o fuera de rango)."""
        return [f"{s.id} {s.section.label()}: {s.thickness_src}" for s in self.segments.values()
                if s.section and s.thickness is None and s.thickness_src]

    @property
    def complete(self) -> bool:
        """True si se pudo calcular el camino crítico (ninguna pieza PENDIENTE en él)."""
        return self.dp_critical is not None

    @property
    def validated(self) -> bool:
        """Completo, todo dimensionado dentro de límites y sin coeficientes genéricos."""
        if not self.complete:
            return False
        if any(not s.size_ok for s in self.segments.values()):
            return False
        if any("EXTRAPOLADO" in t.dp_source or "AVISO" in t.dp_source for t in self.terminals.values()):
            return False
        return not any("genérico" in f.source or "FUERA DE RANGO" in f.source
                       for f in self.fittings.values())

    @property
    def status(self) -> str:
        """Texto de estado: VALIDADO / COMPLETO NO VALIDADO / INCOMPLETO."""
        if not self.complete:
            return "CÁLCULO INCOMPLETO (hay piezas PENDIENTES)"
        return "CÁLCULO VALIDADO" if self.validated else "CÁLCULO COMPLETO, NO VALIDADO"


# ---------------------------------------------------------------- utilidades
def _vec(net: Network, a: str, b: str):
    """Vector unitario del nudo a al nudo b."""
    pa, pb = net.nodes[a].xyz, net.nodes[b].xyz
    return [pb[i] - pa[i] for i in range(3)]


def _angle(u, v) -> float:
    """Ángulo (grados) entre dos direcciones: 0 = sigue recto."""
    nu = math.sqrt(sum(c * c for c in u))
    nv = math.sqrt(sum(c * c for c in v))
    if nu == 0 or nv == 0:
        return 0.0
    c = max(-1.0, min(1.0, sum(u[i] * v[i] for i in range(3)) / (nu * nv)))
    return math.degrees(math.acos(c))


# ---------------------------------------------------------------- cálculo
def _plenum_branches(net, st, cfg, term_at, parent_seg, oriented, node_nt, warnings):
    """Tramos del ramal exclusivo de cada difusor con plenum de catálogo (rotacional o lineal) y de cada
    boca -> (Ø nominal, motivo).

    El ramal que solo alimenta a ese difusor se hace del Ø de la boca del plenum (C de la guía
    KOOLAIR) redondeado al diámetro comercial UNE-EN 1506 igual o mayor (199 -> 200), como se
    monta en obra: sin reducción en la boca. Los tramos con medida fijada por el usuario no se tocan.
    """
    from . import terminals as tcat
    out = {}
    series = sorted(cfg["circular_diameters"])
    for t in net.terminals.values():
        cat = tcat.catalogs().get(t.model) if t.model and t.model != "manual" else None
        if not cat or cat.get("type") not in ("difusor rotacional", "difusor lineal", "boca"):
            continue
        try:
            sel = tcat.select(t.model, t.flow, t.size, t.lwa_max)
        except ValueError:
            sel = None
        if sel is None:
            continue
        grp = next((g for g in cat.get("groups", []) if sel.size.lower() in [x.lower() for x in g["sizes"]]), {})
        plen = grp.get("plenum") or ({"C": grp["duct"]} if grp.get("duct") else None)   # bocas: su Ø de conducto
        if not plen:
            continue
        c = float(plen["C"])
        d = next((x for x in series if x >= c - 2.0), None)
        if d is None:
            warnings.append(f"{t.name}: boca Ø{c:.0f} mayor que la serie de diámetros")
            continue
        why = f"Ø boca plenum {t.model} {sel.size} (C={c:.0f} mm) -> Ø{d:.0f} comercial"
        node = t.node
        while True:
            sid = parent_seg.get(node)
            if sid is None or node_nt.get(node, 0) != 1 or len(term_at.get(node, [])) > 1:
                break
            seg = net.segments[sid]
            if seg.fixed_d or (seg.fixed_w and seg.fixed_h):
                break
            out[sid] = (float(d), why)
            node = oriented[sid][0]
            if term_at.get(node) or node_nt.get(node, 0) != 1:
                break
    return out


#: largo máximo (m) del tramo final de una rejilla de pared para tratarlo como su cuello
GRILLE_NECK_MAX_M = 1.0
# Pantalón: nº de conductos en paralelo cuando bajo una viga o por altura libre ninguna medida de la
# serie lleva el caudal (criterio RedAire, petición de Juancar: «hacer un pantalón»)
PANT_N = 2
PANT_ANGLE = 45.0          # ángulo de cada pierna en la bifurcación y en la unión (criterio RedAire)


def _grille_necks(net, st, cfg, term_at, parent_seg, oriented, node_nt, warnings):
    """Cuello de las rejillas de pared de catálogo en redes rectangulares -> (ancho, alto, motivo).

    El tramo corto (<= GRILLE_NECK_MAX_M), perpendicular al tramo del que sale, que acaba en una
    rejilla de pared rectangular (KOOLAIR
    20-DH, 20-SH...) se hace de la medida nominal L×H de la rejilla, como se monta en obra (cuello
    sobre el lateral del conducto, sin reducción): ancho L, alto H.
    Criterio RedAire: la medida nominal es la del hueco del cuello; VERIFICAR con la ficha.
    """
    from . import terminals as tcat
    out = {}
    for t in net.terminals.values():
        cat = tcat.catalogs().get(t.model) if t.model and t.model != "manual" else None
        if not cat or cat.get("type") != "rejilla":
            continue
        sid = parent_seg.get(t.node)
        if sid is None or len(term_at.get(t.node, [])) > 1:
            continue
        seg = net.segments[sid]
        if (seg.shape or st.shape) != "rectangular" or seg.fixed_d or (seg.fixed_w and seg.fixed_h):
            continue
        if net.length_m(seg) > GRILLE_NECK_MAX_M:
            continue
        # solo si sale del lateral de un conducto: de una te (el nudo tiene más salidas) y
        # perpendicular al tramo del que cuelga (en línea = rejilla frontal; tras un codo = frontal)
        a0 = oriented[sid][0]
        up = parent_seg.get(a0)
        if up is None or sum(1 for x in oriented.values() if x[0] == a0) < 2:
            continue
        def _dir(k):
            p0, p1 = (net.nodes[n].xyz for n in oriented[k])
            v = [b - a for a, b in zip(p0, p1)]
            m = math.sqrt(sum(c * c for c in v)) or 1.0
            return [c / m for c in v]
        if abs(sum(x * y for x, y in zip(_dir(sid), _dir(up)))) > 0.3:
            continue
        try:
            sel = tcat.select(t.model, t.flow, t.size, t.lwa_max)
        except ValueError:
            sel = None
        if sel is None:
            continue
        try:
            L, H = (float(x) for x in sel.size.lower().split("x"))
        except ValueError:
            continue
        out[sid] = (L, H, f"cuello de rejilla {t.model} {sel.size} (medida nominal, criterio)")
    return out


#: largo máximo (m) de la punta tras la última rejilla que sigue con la medida del conducto (criterio RedAire)
TAIL_MAX_M = 1.5

#: holgura (mm) entre el alto de una rejilla lateral y el alto del conducto (criterio RedAire)
GRILLE_SIDE_MARGIN_MM = 50.0


def _grille_fit(net, res) -> Dict[str, tuple]:
    """Reglas de colocación de rejillas de pared de catálogo en conductos rectangulares.

    Devuelve {terminal: (medida o None, nota, transformación)}; solo terminales sin medida fija.

    * **Lateral** (rejilla al final de un cuello corto que sale del lateral del conducto): el alto
      H de la rejilla ≤ alto del conducto − GRILLE_SIDE_MARGIN_MM.
    * **Frontal** (rejilla al final de un tramo): la medida que cumple caudal y LwA y **mejor
      encaja en la cara** del conducto (mayor área que quepa). Si ninguna cabe, se deja la de
      catálogo y hace falta una transformación (se mide y se avisa).
    Criterios RedAire: ninguna norma fija dónde va una rejilla en el conducto.
    """
    from . import terminals as tcat
    out = {}
    by_end = {s.n_to: s for s in res.segments.values()}
    for t in net.terminals.values():
        cat = tcat.catalogs().get(t.model) if t.model and t.model != "manual" else None
        if not cat or cat.get("type") != "rejilla" or t.size:
            continue
        tr = res.terminals.get(t.id)
        feed = by_end.get(t.node)
        if tr is None or feed is None or feed.section is None or feed.section.shape != "rectangular":
            continue
        if any(sg.n_from == t.node for sg in res.segments.values()):
            # nudo de paso: rejilla sobre el lateral del conducto que sigue (garajes): H ≤ alto − holgura
            hmax = feed.section.b - GRILLE_SIDE_MARGIN_MM
            lmax = _inline_room(net, res, t.node)
            sel = tcat.fit_size(t.model, t.flow, t.lwa_max, max_h=hmax, max_l=lmax) or \
                tcat.longer(t.model, t.flow, t.lwa_max, max_h=hmax, max_l=lmax)          # Juancar: alargarla
            room = f" y L ≤ {lmax:.0f} mm de cara recta" if lmax is not None else ""
            if sel is None:
                out[t.id] = (None, f"AVISO: ninguna medida de {t.model} con marco H ≤ {hmax:.0f} mm (alto del conducto "
                                   f"{feed.section.label()} − {GRILLE_SIDE_MARGIN_MM:.0f}){room} da {t.flow:.0f} m3/h. "
                                   "Mueve la rejilla, pon dos o sube el alto del conducto", None)
            else:
                out[t.id] = (sel.size, f"en línea, sobre el lateral: con marco, H ≤ alto del conducto "
                                       f"{feed.section.label()} − {GRILLE_SIDE_MARGIN_MM:.0f} mm{room} (criterio; marco: "
                                       f"{tcat.exterior_note(t.model)})", None)
            continue
        if "cuello de rejilla" in (feed.size_src or ""):
            main = by_end.get(feed.n_from)
            if main is None or main.section is None or main.section.shape != "rectangular":
                continue
            # cuello vertical: rejilla en la cara de arriba o de abajo → manda el ancho del conducto
            p0, p1 = net.nodes[feed.n_from].xyz, net.nodes[feed.n_to].xyz
            dz = abs(p1[2] - p0[2]) / (math.dist(p0, p1) or 1.0)
            vert = dz > 0.7
            side, what = (main.section.a, "ancho") if vert else (main.section.b, "alto")
            face = ("arriba" if p1[2] > p0[2] else "abajo") if vert else "lateral"
            hmax = side - GRILLE_SIDE_MARGIN_MM
            lmax = _inline_room(net, res, feed.n_from)
            room = f" y L ≤ {lmax:.0f} mm de cara recta" if lmax is not None else ""
            sel = tcat.fit_size(t.model, t.flow, t.lwa_max, max_h=hmax, max_l=lmax) or \
                tcat.longer(t.model, t.flow, t.lwa_max, max_h=hmax, max_l=lmax)          # Juancar: alargarla
            if sel is None:
                out[t.id] = (None, f"AVISO: ninguna medida de {t.model} con marco H ≤ {hmax:.0f} mm ({what} del conducto "
                                   f"{main.section.label()} − {GRILLE_SIDE_MARGIN_MM:.0f}){room} da {t.flow:.0f} m3/h. "
                                   "Mueve la rejilla o cambia el conducto", None)
            else:
                out[t.id] = (sel.size, f"{face}: con marco, H ≤ {what} del conducto {main.section.label()} − "
                                       f"{GRILLE_SIDE_MARGIN_MM:.0f} mm{room} (criterio; marco: "
                                       f"{tcat.exterior_note(t.model)})", None)
        else:
            sec = feed.section
            sel = tcat.fit_size(t.model, t.flow, t.lwa_max, face=(sec.a, sec.b))
            if sel is None:
                out[t.id] = (None, f"AVISO: ninguna medida de {t.model} cabe en la cara del conducto "
                                   f"{sec.label()}: transformación a la rejilla medida aparte", sec)
            else:
                out[t.id] = (sel.size, f"frontal: la que mejor encaja en la cara del conducto {sec.label()} "
                                       "(criterio)", None)
    return out


def _inline_room(net, res, node) -> Optional[float]:
    """Largo de cara recta (mm) disponible para una rejilla en línea centrada en ``node``: 2 × la menor
    distancia, por el conducto recto que pasa por el nudo, hasta lo que corta la cara (extremo, codo o
    te: menos medio ancho del conducto que llega allí) o hasta la mitad de la distancia a la rejilla
    en línea siguiente (una frontal en la tapa del extremo no corta la cara). None si el nudo no está en un tramo recto."""
    segs = list(res.segments.values())
    at = {}
    for sg in segs:
        at.setdefault(sg.n_from, []).append(sg)
        at.setdefault(sg.n_to, []).append(sg)
    tnodes = {t.node for t in net.terminals.values()}
    xyz = lambda n: net.nodes[n].xyz

    def unit(a, b):
        v = [q - p for p, q in zip(xyz(a), xyz(b))]
        m = math.sqrt(sum(c * c for c in v)) or 1.0
        return [c / m for c in v]

    def walk(start, nxt):
        u, dist, cur, prev = unit(start, nxt), 0.0, nxt, start   # mm
        dist += math.dist(xyz(start), xyz(nxt))
        while True:
            others = [sg for sg in at.get(cur, []) if prev not in (sg.n_from, sg.n_to)]
            if cur in tnodes and others:       # otra rejilla en línea: la mitad para cada una
                return dist / 2.0
            straight = [sg for sg in others
                        if abs(sum(x * y for x, y in zip(u, unit(cur, sg.n_to if sg.n_from == cur else sg.n_from))))
                        > 0.98]
            side = [sg for sg in others if sg not in straight]
            if side or not straight:
                cut = max((sg.section.a for sg in side if sg.section is not None), default=0.0) / 2.0
                return max(dist - cut, 0.0)
            sg = straight[0]
            n2 = sg.n_to if sg.n_from == cur else sg.n_from
            d = math.dist(xyz(cur), xyz(n2))
            dist += d
            prev, cur = cur, n2

    nb = at.get(node, [])
    if len(nb) < 2:
        return None
    a = next((sg for sg in nb if sg.n_to == node), nb[0])     # el conducto que llega (no un cuello)
    pa = a.n_to if a.n_from == node else a.n_from
    ua = unit(node, pa)
    b = next((sg for sg in nb[1:] if sum(x * y for x, y in
              zip(ua, unit(node, sg.n_to if sg.n_from == node else sg.n_from))) < -0.98), None)
    if b is None:
        return None
    pb = b.n_to if b.n_from == node else b.n_from
    return 2.0 * min(walk(node, pa), walk(node, pb))


def _fixed_grille_check(net, res) -> Dict[str, str]:
    """Rejillas de pared con medida fija (puesta a mano o por «Repartir caudal») en la cara lateral, de arriba o
    de abajo de un conducto rectangular: aviso si su alto **con marco** pasa del alto (o ancho) del conducto
    menos la holgura (``GRILLE_SIDE_MARGIN_MM``, criterio RedAire) o, en línea, si su largo con marco se sale
    de la cara recta (``_inline_room``). {terminal: aviso}."""
    from . import terminals as tcat
    out = {}
    by_end = {s.n_to: s for s in res.segments.values()}
    for t in net.terminals.values():
        cat = tcat.catalogs().get(t.model) if t.model and t.model != "manual" else None
        if not cat or cat.get("type") != "rejilla" or not t.size:
            continue
        try:
            L, H = tcat.exterior(t.model, t.size)
        except ValueError:
            continue
        feed = by_end.get(t.node)
        if feed is None or feed.section is None or feed.section.shape != "rectangular":
            continue
        lmax = None
        if any(sg.n_from == t.node for sg in res.segments.values()):
            sec, side, what = feed.section, feed.section.b, "alto"
            lmax = _inline_room(net, res, t.node)
        elif "cuello de rejilla" in (feed.size_src or ""):
            main = by_end.get(feed.n_from)
            if main is None or main.section is None or main.section.shape != "rectangular":
                continue
            p0, p1 = net.nodes[feed.n_from].xyz, net.nodes[feed.n_to].xyz
            vert = abs(p1[2] - p0[2]) / (math.dist(p0, p1) or 1.0) > 0.7
            sec = main.section
            side, what = (sec.a, "ancho") if vert else (sec.b, "alto")
            lmax = _inline_room(net, res, feed.n_from)
        else:
            continue
        hmax = side - GRILLE_SIDE_MARGIN_MM
        bad = []
        if H > hmax + 1e-6:
            bad.append(f"más alta que el conducto {sec.label()}: H con marco {H:.0f} > {what} − "
                       f"{GRILLE_SIDE_MARGIN_MM:.0f} = {hmax:.0f} mm (criterio RedAire)")
        if lmax is not None and L > lmax + 1e-6:
            bad.append(f"se sale del tramo recto: L con marco {L:.0f} > {lmax:.0f} mm de cara libre hasta el "
                       "extremo, codo, te o rejilla de al lado")
        if bad:
            tip = "Quita la medida fija, muévela o cambia el conducto"
            if H > hmax + 1e-6:                      # Juancar: no una más pequeña (barrido): alargarla
                ak = tcat.effective_area_cm2(t.model, t.size)
                lg = tcat.longer(t.model, t.flow, t.lwa_max, max_h=hmax, max_l=lmax, min_ak=ak)
                if lg is not None:
                    tip = f"Alárgala con la misma área efectiva: {lg.size} (cabe con marco). " + tip
            out[t.id] = (f"rejilla {t.size} " + "; ".join(bad) + f" (marco: {tcat.exterior_note(t.model)}). " + tip)
    return out


def _grille_raise(net, res, cfg) -> Dict[str, float]:
    """Tramos que tienen que subir de alto para que quepa una rejilla lateral de medida fija (Juancar,
    2026-12-20: «Subir el alto del tramo»): {tramo: alto mínimo en mm}. Rejilla en línea sobre el lateral del
    conducto (garajes): el tramo que llega a su nudo y el que sigue; rejilla al final de un cuello horizontal: el
    tramo del conducto donde está la te y el que sigue. Alto = H de la rejilla con marco + ``GRILLE_SIDE_MARGIN_MM``
    (criterio RedAire), redondeado al lado comercial siguiente; nunca baja un alto fijado a mano. Las caras de
    arriba y de abajo (manda el ancho) y los conductos no rectangulares no cambian."""
    from . import terminals as tcat
    if net.settings.fixed_height:
        return {}                                     # alto fijo de la red (falso techo): manda el técnico
    if cfg.get("rect_series", "UNE-EN 1505") == "UNE-EN 1505":
        from .une_en1506 import RECT_PAIRS
        sides = sorted({x for big, smalls in RECT_PAIRS.items() for x in (big,) + smalls})
    else:
        sides = sorted(cfg["rect_sides"])
    by_end = {sg.n_to: sg for sg in res.segments.values()}
    out: Dict[str, float] = {}
    for t in net.terminals.values():
        cat = tcat.catalogs().get(t.model) if t.model and t.model != "manual" else None
        if not cat or cat.get("type") != "rejilla" or not t.size:
            continue
        try:
            _L, H = tcat.exterior(t.model, t.size)
        except ValueError:
            continue
        feed = by_end.get(t.node)
        if feed is None or feed.section is None or feed.section.shape != "rectangular":
            continue
        if any(sg.n_from == t.node for sg in res.segments.values()):
            node, main = t.node, feed
        elif "cuello de rejilla" in (feed.size_src or ""):
            main = by_end.get(feed.n_from)
            if main is None or main.section is None or main.section.shape != "rectangular":
                continue
            p0, p1 = net.nodes[feed.n_from].xyz, net.nodes[feed.n_to].xyz
            if abs(p1[2] - p0[2]) / (math.dist(p0, p1) or 1.0) > 0.7:
                continue                              # cara de arriba o de abajo: manda el ancho
            node = feed.n_from
        else:
            continue
        need = H + GRILLE_SIDE_MARGIN_MM
        if main.section.b + 1e-6 >= need:
            continue
        h = next((x for x in sides if x + 1e-6 >= need), None)
        if h is None:
            continue                                  # más que el mayor lado: queda el aviso
        segs = [main] + [sg for sg in res.segments.values() if sg.n_from == node
                         and "cuello de rejilla" not in (sg.size_src or "")]
        for sg in segs:
            if sg.id not in net.segments or sg.section is None or sg.section.shape != "rectangular":
                continue
            own = net.segments[sg.id].fixed_h
            if own:
                continue                              # alto puesto a mano: manda el técnico (queda el aviso)
            out[sg.id] = max(out.get(sg.id, 0.0), float(h))
    return out


#: piezas que perturban el flujo antes de una rejilla (para la distancia mínima)
_DISTURB = {"codo": "codo", "reduccion": "reducción", "derivacion": "te", "pantalon": "pantalón"}


def _grille_clearance(net, res, cfg) -> Dict[str, str]:
    """Distancia mínima de cada rejilla a la pieza anterior (codo, te, reducción o compuerta).

    Recto previo, por eje, ≥ k × lado mayor del conducto (k = ``rejillas.dist_min_piezas``, 1,5
    por defecto). Criterio RedAire: ninguna norma lo fija; con menos recto el aire llega a la
    rejilla con el perfil deformado y el caudal real se aparta del de cálculo. Es un aviso: no
    cambia el estado del cálculo.

    * Rejilla lateral (al final de un cuello): recto del tramo del conducto donde está la te.
    * Rejilla frontal o de conducto circular (21-SVC): recto del tramo que acaba en la rejilla.
    Solo en impulsión y expulsión: en retorno, extracción y admisión la rejilla aspira y el aire
    apenas nota la pieza que tiene detrás. Devuelve {terminal: aviso} solo para las que no cumplen.
    """
    from . import terminals as tcat
    if net.settings.system not in POSITIVE_SYSTEMS:
        return {}          # en aspiración el aire apenas nota la pieza anterior: solo impulsión/expulsión
    k = float((cfg.get("rejillas") or {}).get("dist_min_piezas", 1.5))
    by_end = {s.n_to: s for s in res.segments.values()}
    out = {}
    for t in net.terminals.values():
        cat = tcat.catalogs().get(t.model) if t.model and t.model != "manual" else None
        if not cat or cat.get("type") not in ("rejilla", "rejilla para conducto circular"):
            continue
        feed = by_end.get(t.node)
        if feed is None or feed.section is None:
            continue
        run = by_end.get(feed.n_from) if "cuello de rejilla" in (feed.size_src or "") else feed
        if run is None or run.section is None:
            continue
        prev = [f for f in res.fittings.values() if f.node == run.n_from and f.seg_out == run.id and
                (f.kind in _DISTURB or (f.kind == "adicional" and f.subtype not in ("", "genérica")))]
        if not prev:
            continue
        sec = run.section
        side = max(sec.a, sec.b or 0.0) / 1000
        need = k * side
        if run.length + 1e-6 < need:
            f = prev[0]
            what = _DISTURB.get(f.kind) or f.subtype or f.kind
            c = lambda x: f"{x:.2f}".replace(".", ",")
            kk = f"{k:g}".replace(".", ",")
            out[t.id] = (f"recto previo {c(run.length)} m desde {what} {f.id} < {kk} × lado mayor "
                         f"{sec.label()} = {c(need)} m (criterio)")
    return out


def _medir_puntas(segs, parent_seg, st):
    """Puntas sin caudal con medida (el conducto sigue pasada la última rejilla hasta su tapa): se dibujan, así que
    también se miden por UNE 92315, el conducto CLIMAVER o el aislamiento exterior del tramo que llega."""
    from .une92315 import ext_perimeter_m
    for sr in segs.values():
        if sr.q > 0 or sr.section is None:
            continue
        sec = sr.section
        if st.duct_type == "climaver" and sec.shape == "rectangular":
            from . import climaver as cv
            pr = cv.product(st.climaver)
            sr.insulation_mm, sr.insulation_src = pr["e"], pr["label"]
            sr.climaver_m2 = cv.measured_m2(sec.a, sec.b, pr["e"], sr.length) * sec.n
            sr.panel_m2 = cv.panel_m2(sec.a, sec.b, pr["e"], sr.length) * sec.n
            continue
        par = segs.get(parent_seg.get(sr.n_from))
        while par is not None and par.q <= 0:            # punta en varios tramos: el último con caudal
            par = segs.get(parent_seg.get(par.n_from))
        if par is not None and par.insulation_m2 > 0:
            sr.insulation_mm, sr.insulation_src = par.insulation_mm, par.insulation_src
            sr.insulation_m2 = ext_perimeter_m(sec, sr.insulation_mm) * sr.length * sec.n


def solve(net: Network, cfg: Optional[dict] = None, library=None) -> Result:
    """Calcula la red y aplica las reglas de colocación de rejillas (``_grille_fit``).

    Si una regla cambia la medida de alguna rejilla, se vuelve a calcular con esas medidas (en una
    copia de la red: la red del usuario no se toca).
    """
    import copy
    res = _solve(net, cfg, library)
    fit = _grille_fit(net, res)
    change = {tid: sz for tid, (sz, _, _) in fit.items() if sz and sz != res.terminals[tid].size}
    if change:
        net2 = copy.deepcopy(net)
        for tid, sz in change.items():
            net2.terminals[tid].size = sz
        res = _solve(net2, cfg, library)
    else:
        net2 = net
    # Juancar (2026-12-20, «Subir el alto del tramo»): si una rejilla lateral de medida fija no cabe con su marco
    # en el alto del conducto, el tramo donde va sube de alto (rejilla + holgura) en vez de avisar solo
    raise_h = _grille_raise(net2, res, cfg or load_config())
    if raise_h:
        net2 = copy.deepcopy(net2)
        for sid, h in raise_h.items():
            net2.segments[sid].fixed_h = h
            net2.segments[sid].raised = True          # no es del técnico: puede abrirse en pantalón
        res = _solve(net2, cfg, library)
        res.warnings.append("Alto del conducto subido para que quepan las rejillas: " + ", ".join(
            f"{sid} a {h:.0f} mm" for sid, h in sorted(raise_h.items())) +
            f" (alto de la rejilla con marco + {GRILLE_SIDE_MARGIN_MM:.0f} mm, criterio RedAire)")
    # codos de radio que no caben entre los nudos: de tacón (con su K de inglete, SMACNA 14-10D)
    from .geom3d import plan as _plan
    pl3 = _plan(net2, res, cfg or load_config())
    tac = set(pl3.tacon)
    if tac - set(getattr(net2, "_tacon", ()) or ()):
        net3 = copy.deepcopy(net2)
        net3._tacon = tac
        res = _solve(net3, cfg, library)
        res.warnings.append(f"Codos de tacón en {', '.join(sorted(tac))}: no cabe el codo de radio entre los nudos")
    # curvas del propio flexible: el RITE pide radio ≥ diámetro nominal (core/flexible.py)
    from . import flexible as _flx
    for f in pl3.fittings:
        if f.kind == "codo" and f.subtype == "flexible" and f.section_in is not None and \
                f.section_in.shape == "circular" and 0 < f.radius < f.section_in.a - 0.5:
            res.warnings.append(f"Curva del flexible en {f.node}: radio {f.radius:.0f} mm < Ø{f.section_in.a:.0f} "
                                f"({_flx.RITE}: radio ≥ diámetro). No cabe entre los nudos: separa la bajada de la "
                                "boca o baja el difusor")
    # flexible que llega en horizontal a un terminal con la boca hacia arriba (lineal, boca, difusor sin plenum
    # lateral): le falta la curva de radio ≥ Ø que pide el RITE para entrar en la boca
    from . import termgeo as _tg
    for tid, tr in res.terminals.items():
        t = net2.terminals.get(tid)
        last = tr.route[-1] if getattr(tr, "route", None) else None
        if t is None or last not in res.segments or res.segments[last].material != "flexible":
            continue
        if not _tg.boca_arriba(tr.model or t.model, tr.size or t.size or ""):
            continue
        sg = net2.segments[last]
        other = sg.n1 if sg.n2 == t.node else sg.n2
        p0, p1 = net2.nodes[other].xyz, net2.nodes[t.node].xyz
        if abs(p1[2] - p0[2]) < 0.5 * math.dist(p0, p1):
            res.warnings.append(f"{tr.name}: el flexible llega en horizontal y la boca del {tr.model} mira hacia "
                                f"arriba; necesita una curva de radio ≥ Ø ({_flx.RITE}). Baja la cara del difusor "
                                "por debajo del conducto para que le llegue una bajada")
    for tid, (sz, note, face) in fit.items():
        tr = res.terminals[tid]
        tr.fit_note = note
        if note.startswith("AVISO"):
            tr.dp_source += f" — {note}"
            res.warnings.append(f"{tr.name}: {note[7:]}")
    for tid, note in _fixed_grille_check(net2, res).items():
        tr = res.terminals[tid]
        tr.fit_note = "AVISO: " + note
        res.warnings.append(f"{tr.name}: {note}")
    trans = [tr for tr in res.terminals.values() if tr.emb_size]
    for tid, note in _grille_clearance(net, res, cfg or load_config()).items():
        tr = res.terminals[tid]
        tr.fit_note = (tr.fit_note + "; " if tr.fit_note else "") + note
        res.warnings.append(f"{tr.name}: {note}")
    if trans and res.une is not None and res.settings.duct_type != "climaver":
        from .measure_une import grille_transformation
        cfg = cfg or load_config()
        by_end = {s.n_to: s for s in res.segments.values()}
        for tr in trans:
            seg = by_end[tr.node]
            res.une.pieces.append(grille_transformation(seg.id, seg.section, tr.emb_size, cfg,
                                                        tr.emb_len / 1000.0))
    return res


def _chosen_k(ch, f, lib):
    """(K, fuente, aplica) de la pieza especial ``ch`` elegida a mano para la pieza automática ``f``."""
    from . import smacna_fittings as sm
    if ch.piece == "K manual":
        if ch.k is None:
            return None, "Pieza especial con K manual sin valor: PENDIENTE", True
        return float(ch.k), f"K del catálogo del fabricante (dato del proyectista: {ch.k:g})", True
    if ch.piece.startswith("codo") != (f.kind == "codo"):
        return None, "", False
    if not isinstance(lib, sm.SmacnaLibrary):
        return None, "Pieza especial: solo con la librería SMACNA (PENDIENTE con la genérica)", True
    if ch.piece == "transición":
        old = lib.contraction_angle
        lib.contraction_angle = float(ch.theta or old)
        try:
            k, src = lib.k(f)
        finally:
            lib.contraction_angle = old
        return k, src, True
    kth, _ = sm.interp1(sm.ANGLE_THETA, sm.ANGLE_K, f.angle)
    if ch.piece == "codo de radio":
        if f.shape == "rectangular":
            old = lib.rect_rw
            lib.rect_rw = float(ch.rd or old)
            sub, f.subtype = f.subtype, ""
            try:
                k, src = lib.k(f)
            finally:
                lib.rect_rw, f.subtype = old, sub
            return k, src, True
        c, cl = sm.interp1(sm.SMOOTH_RD, sm.SMOOTH_C, ch.rd or 1.5)
        return c * kth, sm._src("14-10A", cl, f" (codo de radio liso, R/D {ch.rd or 1.5:g})"), True
    if ch.piece == "codo de gajos":
        if f.shape == "rectangular":
            return None, "Codo de gajos: solo en circular (en rectangular, elige codo de radio o a inglete)", True
        f.gores, f.rd = int(ch.gores or 5), float(ch.rd or 1.5)
        k, src = lib.k(f)
        return k, src, True
    # codo a inglete
    if f.shape == "rectangular":
        sub, f.subtype = f.subtype, "tacón"
        try:
            k, src = lib.k(f)
        finally:
            f.subtype = sub
        return k, src.replace("codo de tacón como codo a inglete, lado seguro: el talón achaflanado pierde menos; ",
                              "codo a inglete; "), True
    f.gores, f.rd = 2, 0.5
    k, src = lib.k(f)
    return k, src + " — codo a inglete circular como codo de 2 gajos (HIPÓTESIS)", True


def _sigue_recto(net, oriented, children, segs, sid: str) -> float:
    """Metros que el conducto sigue recto y con la misma sección pasado el tramo ``sid`` (un nudo a mitad de una recta no la
    acaba)."""
    tot = 0.0
    while True:
        a, b = (net.nodes[n].xyz for n in oriented[sid])
        hijos = children.get(oriented[sid][1], [])
        if len(hijos) != 1 or segs.get(hijos[0]) is None or segs[hijos[0]].section is None or segs[sid].section is None:
            return tot
        c = net.nodes[oriented[hijos[0]][1]].xyz
        L, M = math.dist(a, b), math.dist(b, c)
        if L * M == 0 or sum((y - x) * (z - y) for x, y, z in zip(a, b, c)) / (L * M) < 0.9999 or \
                segs[hijos[0]].section.label() != segs[sid].section.label():
            return tot
        sid = hijos[0]
        tot += segs[sid].length


def _embocadura(tr, t, feed, lib, st):
    """Embocadura entre la cara del conducto y la rejilla de frente (core/embocadura.py): medida,
    largo y ΔP con la tabla de transiciones de la librería (como una reducción de la cara a la
    boca de la rejilla, en el sentido del aire)."""
    from . import embocadura as emb
    from . import terminals as tcat
    cat = tcat.catalogs().get(t.model) if t.model and t.model != "manual" else None
    if not cat or cat.get("type") not in emb.TYPES or not tr.size or feed is None or feed.section is None:
        return
    try:
        L, H = (float(x) for x in tr.size.lower().split("x"))
    except ValueError:
        return
    wh = emb.needed(feed.section, L, H)
    if wh is None:
        return
    w, h = wh
    theta = getattr(lib, "contraction_angle", 30.0)
    tr.emb_face, tr.emb_size = feed.section.label(), f"{w:.0f}x{h:.0f}"
    tr.emb_len = emb.length_mm(feed.section, w, h, theta)
    a_in, a_out = feed.section.area_m2, w * h / 1e6
    q = t.flow / 3600.0
    f = Fitting(f"E{t.id}", "reduccion", t.node, feed.id, feed.id, "rectangular", q_in=t.flow, q_out=t.flow,
                v_in=q / a_in, v_out=q / a_out, size_in=tr.emb_face, size_out=tr.emb_size,
                shape_in=feed.section.shape, a_in=a_in, a_out=a_out)
    k, src = lib.k(f)
    tr.emb_k, tr.emb_src = k, f"embocadura (criterio RedAire: θ {theta:.0f}°, L ≥ {emb.MIN_MM:.0f} mm): {src}"
    tr.emb_dp = None if k is None else k * dynamic_pressure(q / a_out, st.air_temp)


MOUTH_ANGLE_DEG = 15.0     # manual de montaje CLIMAVER 3.1: reducciones tras la salida, inclinación máxima 15°
MOUTH_STRAIGHT = 1.5       # manual de montaje CLIMAVER 3.1: tramo recto de 1,5 a 2,5 veces el lado mayor de la boca


def _machine_mouth(net, res, segs, first, lib, st):
    """Embocadura de la boca de impulsión del equipo (fancoil) al primer tramo: reducción a dos caras (manual de
    montaje CLIMAVER 2.5.2 «embocaduras y salidas de máquina»; en chapa, transformación UNE 100716). Largo con
    cada cara a 15° como máximo (manual 3.1), y al menos el mínimo de las embocaduras. ΔP con la tabla de
    transiciones de la librería (de la boca al conducto, en el sentido del aire) sumada a la que pide el equipo.
    None si el equipo no da su boca o la boca ya es la del conducto."""
    from . import embocadura as emb
    if not getattr(st, "machine_mouth", "") or len(first) != 1:
        return None
    sg = segs.get(first[0])
    if sg is None or sg.section is None:
        return None
    try:
        W, H = (float(x) for x in st.machine_mouth.lower().split("x"))
    except ValueError:
        return None
    a, b = emb.face_dims(sg.section)
    if sg.section.shape == "rectangular" and abs(a - W) <= emb.TOL_MM and abs(b - H) <= emb.TOL_MM:
        return None
    L = emb.length_mm(sg.section, W, H, 2 * MOUTH_ANGLE_DEG)
    a_in, a_out = W * H / 1e6, sg.section.area_m2
    q = sg.q / 3600.0
    f = Fitting("EM", "reduccion", sg.n_from, sg.id, sg.id, "rectangular", q_in=sg.q, q_out=sg.q,
                v_in=q / a_in, v_out=q / a_out, size_in=f"{W:.0f}x{H:.0f}", size_out=sg.section.label(),
                shape_in="rectangular", a_in=a_in, a_out=a_out)
    k, src = lib.k(f)
    dp = None if k is None else k * dynamic_pressure(q / a_out, st.air_temp)     # K referido a la salida
    avisos = []
    if dp is None:
        avisos.append(f"Embocadura del equipo ({W:.0f}x{H:.0f} → {sg.section.label()}): ΔP PENDIENTE ({src})")
    big = max(W, H)
    recto = sg.length * 1000.0 - L
    if recto < MOUTH_STRAIGHT * big:
        avisos.append(f"Salida del equipo: {max(recto, 0):.0f} mm de tramo recto tras la embocadura; el manual de "
                      f"montaje CLIMAVER (3.1) recomienda de 1,5 a 2,5 veces el lado mayor de la boca "
                      f"({MOUTH_STRAIGHT * big:.0f} mm) antes de codos o derivaciones (recomendación del fabricante)")
    return {"seg": sg.id, "node": sg.n_from, "size": f"{W:.0f}x{H:.0f}", "face": sg.section.label(), "len": L,
            "k": k, "dp": dp, "src": f"embocadura a máquina (cada cara a {MOUTH_ANGLE_DEG:.0f}° como máximo, manual "
            f"de montaje CLIMAVER 3.1): {src}", "boca_src": getattr(st, "machine_mouth_src", ""),
            "perimetro_m": 2 * (W + H) / 1000.0, "avisos": avisos}


def _solve(net: Network, cfg: Optional[dict] = None, library=None) -> Result:
    """Calcula la red completa (sin reglas de colocación de rejillas). Pasos (cada uno comentado en el cuerpo):

    1. Árbol desde el ventilador (error si hay anillos o terminales sueltos).
    2. Caudales: se suman de los terminales hacia el ventilador.
    3. Dimensionado por tramo (fricción objetivo o velocidad máxima) y fricción Darcy-Colebrook;
       chapa, espesor SMACNA DCS, tubos y cuelgues.
    4. Piezas especiales por geometría (codo, reducción, derivación) con K de la librería, y
       pérdidas fijas del usuario.
    5. Presiones acumuladas, terminales de catálogo, camino crítico y punto de trabajo.
    6. Medición UNE 100716/100717 y comprobación UNE-EN 1507/12237.
    """
    cfg = cfg or load_config()
    if library is None:
        library = SmacnaLibrary(cfg) if cfg.get("library", "smacna") == "smacna" else GenericLibrary(cfg)
    lib = library
    st = net.settings
    tacon = set(getattr(net, "_tacon", ()) or ())        # codos que no caben con radio: de tacón
    if isinstance(lib, SmacnaLibrary):
        # retorno, extracción y admisión: uniones convergentes y ampliaciones (SMACNA 14-13 y 14-11)
        lib.converging = st.system not in POSITIVE_SYSTEMS
    warnings: List[str] = []

    if net.source is None:
        raise NetworkError("Falta el origen (ventilador/climatizador)")
    if not net.terminals:
        raise NetworkError("No hay terminales (rejillas/difusores)")

    # 1) Árbol desde el ventilador -------------------------------------------
    adj = net.adjacency()
    root = net.source.node
    parent_seg: Dict[str, Optional[str]] = {root: None}
    children: Dict[str, List[str]] = {nid: [] for nid in net.nodes}
    oriented: Dict[str, tuple] = {}
    queue = deque([root])
    while queue:
        n = queue.popleft()
        for sid in adj[n]:
            if sid == parent_seg[n]:
                continue
            seg = net.segments[sid]
            other = seg.n2 if seg.n1 == n else seg.n1
            if other in parent_seg:
                raise NetworkError(f"La red tiene un anillo (tramo {sid}). Debe ser un árbol.")
            parent_seg[other] = sid
            oriented[sid] = (n, other)
            children[n].append(sid)
            queue.append(other)

    for sid in net.segments:
        if sid not in oriented:
            warnings.append(f"Tramo {sid} no conectado al ventilador: se ignora")

    term_at: Dict[str, List[str]] = {}
    for t in net.terminals.values():
        if t.node not in parent_seg:
            raise NetworkError(f"Terminal {t.name} no conectado al ventilador")
        if t.node == root:
            raise NetworkError(f"Terminal {t.name} está en el nudo del ventilador")
        term_at.setdefault(t.node, []).append(t.id)

    for n, segs in children.items():
        if n in parent_seg and n != root and not segs and n not in term_at:
            warnings.append(f"Extremo {n} sin terminal (fondo de saco)")

    # salida exterior (boca de expulsión en cubierta, al final de la descarga del extractor): lleva todo el
    # caudal de las rejillas y su pérdida se suma a la del camino crítico (criterio RedAire)
    dis = [t for t in net.terminals.values() if t.kind == OUTLET_KIND]
    if dis and len(dis) == len(net.terminals):
        raise NetworkError("Solo está la boca de expulsión: faltan las rejillas de extracción del local")
    q_suct = sum(t.flow for t in net.terminals.values() if t.kind != OUTLET_KIND)
    for t in dis:
        t.flow = q_suct / len(dis)

    # 2) Caudales (de terminales hacia el ventilador) ------------------------
    order: List[str] = []  # nudos en orden BFS
    queue = deque([root])
    while queue:
        n = queue.popleft()
        order.append(n)
        for sid in children[n]:
            queue.append(oriented[sid][1])

    node_q: Dict[str, float] = {}
    node_nt: Dict[str, int] = {}
    for n in reversed(order):
        q = sum(net.terminals[t].flow for t in term_at.get(n, []))
        nt = len(term_at.get(n, []))
        for sid in children[n]:
            c = oriented[sid][1]
            q += node_q[c]
            nt += node_nt[c]
        node_q[n], node_nt[n] = q, nt

    # 2b) Ramales de difusores con plenum de catálogo: Ø de la boca -------------
    boca = _plenum_branches(net, st, cfg, term_at, parent_seg, oriented, node_nt, warnings)
    # 2c) Cuello de rejillas de pared en redes rectangulares: medida nominal L×H ---------
    cuello = _grille_necks(net, st, cfg, term_at, parent_seg, oriented, node_nt, warnings)
    # 2d) Conexión flexible a difusores (RITE IT 1.3.4.2.10.3, core/flexible.py) -------------
    from . import flexible as flx
    fcfg = cfg.get("flexible", {})
    flex_of: Dict[str, str] = {}                          # tramo -> terminal
    lmax_f = float(fcfg.get("long_max_m", 1.5))
    # las bocas de extracción/impulsión van siempre con flexible (tipo Biflex); los difusores, si se pide
    always = ("boca", "difusor lineal")
    kinds = always + ("difusor rotacional",) if getattr(st, "flex_terminals", False) else always
    for tid, sids in flx.branches(net, term_at, parent_seg, oriented, node_nt, kinds=kinds, max_m=lmax_f).items():
        for sid in sids:
            flex_of[sid] = tid

    # 3) Dimensionado y fricción --------------------------------------------
    from . import acoustic
    role = acoustic.roles(root, children, oriented, node_q, set(term_at)) if st.nc else {}
    mats = cfg["materials"]
    sheet = cfg["sheet"]
    segs: Dict[str, SegmentResult] = {}
    cand_cache: Dict[tuple, list] = {}
    limits = {}                                           # tramo -> (alto máx. bajo viga, nombre)
    struct = getattr(net, "structure", None) or []
    if struct:
        from . import structure as stc
        for sid0, seg0 in net.segments.items():
            p1, p2 = net.nodes[seg0.n1].xyz, net.nodes[seg0.n2].xyz
            if abs(p1[2] - p2[2]) > 1.0:                   # montante
                continue
            for e, room in stc.crossings(p1, p2, p1[2], struct):
                if e.kind == "pilar":
                    warnings.append(f"Tramo {sid0}: atraviesa el pilar {e.name}; desvía el conducto")
                elif room is None:
                    warnings.append(f"Tramo {sid0}: el eje choca con la viga {e.name} (cara inferior a "
                                    f"{e.z0:.0f} mm); baja el conducto")
                elif sid0 not in limits or room < limits[sid0][0]:
                    limits[sid0] = (room, e.name)
    fclear = getattr(net, "floors_clear", None) or []     # [(cota del suelo, altura libre mínima)]
    if fclear:
        from . import structure as stc
        for sid0, seg0 in net.segments.items():
            p1, p2 = net.nodes[seg0.n1].xyz, net.nodes[seg0.n2].xyz
            if abs(p1[2] - p2[2]) > 1.0:
                continue
            fl_ = stc.floor_for(fclear, p1[2])
            if fl_ is None:
                continue
            room = 2 * (p1[2] - fl_[0] - fl_[1])
            if room < stc.MIN_DUCT_H:
                continue                                  # eje por debajo: lo dice el aviso tras dimensionar
            if sid0 not in limits or room < limits[sid0][0]:
                limits[sid0] = (room, f"altura libre {fl_[1] / 1000:.2f} m")
    for sid, (a, b) in oriented.items():
        seg: Segment = net.segments[sid]
        sr = SegmentResult(sid, a, b, q=node_q[b], n_terminals=node_nt[b], length=net.length_m(seg))
        shape = seg.shape or st.shape
        mat = seg.material or st.material
        if st.duct_type == "climaver":          # panel de lana de vidrio: sin chapa (core/climaver.py)
            mat = "panel_lana_vidrio"
        if sid in flex_of:                      # conexión flexible al difusor: circular
            mat, shape = "flexible", "circular"
        if mat not in mats:
            raise NetworkError(f"Material desconocido '{mat}' en tramo {sid}")
        rough = mats[mat]["roughness_mm"]
        if st.duct_type == "climaver" and sid not in flex_of:
            from . import climaver as cv
            rough = cv.product(st.climaver).get("roughness_mm", rough)
        sr.material = mat
        # aislado por dentro: el aire pasa por la sección libre (nominal − 2·espesor) y roza con
        # el aislante (core/insulation.py; rugosidad de la configuración, VERIFICAR)
        lining = 0.0
        if st.duct_type == "aislado_interior":
            from . import insulation as ins_
            lining = st.insulation_mm if st.insulation_mm > 0 else ins_.MIN_INTERIOR_MM
            rough = mats.get(ins_.LINING_MATERIAL.get(st.insulation_material, ""), {}).get("roughness_mm", rough)
        vmax = st.vmax_main if sr.n_terminals > 1 else st.vmax_branch
        sr.v_max_src = "velocidad máxima de la red (" + ("tronco" if sr.n_terminals > 1 else "ramal") + ")"
        if st.nc:
            va, src = acoustic.vmax(st.nc, st.duct_zone, shape, role.get(sid, "ramal"))
            if va is not None and va < vmax:
                vmax, sr.v_max_src = va, src
        sr.v_max = vmax

        if sr.q <= 0:
            warnings.append(f"Tramo {sid} sin caudal")
            # punta con medida fijada (p. ej. as-built: el conducto sigue hasta su tapa pasada la última
            # rejilla): se dibuja y se mide con esa medida, sin caudal ni pérdida
            if shape == "circular" and seg.fixed_d:
                sr.section, sr.locked, sr.lock = Section("circular", seg.fixed_d), True, "medida"
            elif shape != "circular" and seg.fixed_w and seg.fixed_h:
                sr.section, sr.locked, sr.lock = Section(shape, seg.fixed_w, seg.fixed_h), True, "medida"
            segs[sid] = sr
            continue

        if shape == "circular" and seg.fixed_d:
            sec, ok = Section("circular", seg.fixed_d), True
            sr.locked, sr.lock = True, "medida"
        elif sid in boca:
            d, why = boca[sid]
            sec, ok = Section("circular", d), True
            sr.size_src = why
            if sec.velocity(sr.q) > vmax:
                warnings.append(f"Tramo {sid}: con el Ø{d:.0f} de la boca del plenum la velocidad supera "
                                f"{vmax:g} m/s; revisa la medida del difusor")
        elif shape != "circular" and seg.fixed_w and seg.fixed_h:
            sec, ok = Section(shape, seg.fixed_w, seg.fixed_h), True
            sr.locked, sr.lock = True, "medida"
        elif sid in cuello:
            w, h, why = cuello[sid]
            sec, ok = Section("rectangular", w, h), True
            sr.size_src = why
            if sec.velocity(sr.q) > vmax:
                warnings.append(f"Tramo {sid}: en el cuello de la rejilla ({sec.label()}) la velocidad "
                                f"supera {vmax:g} m/s; revisa la medida de la rejilla")
        else:
            fh = seg.fixed_h or st.fixed_height
            fw = seg.fixed_w if shape == "rectangular" else None
            lim = limits.get(sid)
            flat_used = False
            if lim and shape == "circular" and not any(d <= lim[0] for d in cfg["circular_diameters"]
                                                        if Section("circular", d).velocity(sr.q) <= vmax):
                shape = "rectangular"                     # no cabe un circular bajo la viga: rectangular plano
                sr.size_src = f"rectangular para pasar bajo la viga {lim[1]}"
            key = (shape, fh, st.max_aspect, fw)
            if key not in cand_cache:
                cand_cache[key] = candidates(shape, cfg, fh, st.max_aspect, fw)
            if lim:                                       # bajo una viga: alto máximo (criterio RedAire)
                hk = (key, lim[0])
                if hk not in cand_cache:
                    vert = (lambda c: c.a) if shape == "circular" else (lambda c: c.b)
                    flat = [c for c in candidates(shape, cfg, fh, st.max_aspect, fw)
                            if vert(c) <= lim[0]]
                    cand_cache[hk] = flat
                if cand_cache[hk]:
                    key = hk
                    flat_used = True
                    where = lim[1] if lim[1].startswith("altura libre") else f"bajo la viga {lim[1]}"
                    sr.size_src = (sr.size_src + "; " if sr.size_src else "") + f"alto ≤ {lim[0]:.0f} mm ({where})"
                else:
                    warnings.append(f"Tramo {sid}: no cabe ninguna medida con alto ≤ {lim[0]:.0f} mm "
                                    f"({lim[1]})")
            if (seg.fixed_h and not getattr(seg, "raised", False)) or fw:
                sr.locked = True                      # una cota fijada por el usuario: la otra la calcula
                sr.lock = "alto" if seg.fixed_h else "ancho"
            if lining:
                from .insulation import free_section
                pairs = [(c, free_section(c, lining)) for c in cand_cache[key]]
                pairs = [(c, f) for c, f in pairs if f is not None]
                fsec, ok = select(sr.q, [f for _, f in pairs], st.method, st.target_friction, vmax, rough,
                                  st.air_temp)
                sec = next(c for c, f in pairs if f is fsec)
            else:
                sec, ok = select(sr.q, cand_cache[key], st.method, st.target_friction, vmax, rough, st.air_temp)
                if not ok and flat_used and not sr.locked and shape == "rectangular":
                    # «pantalón» (petición de Juancar): bajo la viga o la altura libre ninguna medida de la serie
                    # (UNE-EN 1505 y relación de aspecto de la red) lleva todo el caudal: se abre en 2 conductos
                    # iguales en paralelo, cada uno con Q/2, y se vuelven a unir pasado el obstáculo
                    two = [Section(c.shape, c.a, c.b, PANT_N) for c in cand_cache[key]]
                    s2, ok2 = select(sr.q, two, st.method, st.target_friction, vmax, rough, st.air_temp)
                    if ok2:
                        sec, ok = s2, True
                        sr.size_src += (f"; PANTALÓN: {PANT_N} conductos en paralelo (no cabe uno de la serie "
                                        f"con alto ≤ {lim[0]:.0f} mm)")
                        warnings.append(f"Tramo {sid}: pantalón {sec.label()} para pasar con alto ≤ {lim[0]:.0f} mm "
                                        f"({lim[1]}); revisa el espacio a lo ancho")
            if not ok:
                warnings.append(f"Tramo {sid}: ninguna medida cumple los límites; se usa la mayor ({sec.label()})")
        sr.section, sr.size_ok = sec, ok
        if lining:
            from .insulation import free_section
            sr.section_free = free_section(sec, lining)
            if sr.section_free is None:
                warnings.append(f"Tramo {sid}: {sec.label()} demasiado pequeño para aislar por dentro con {lining:g} mm")
                sr.section_free = None
        if mat == "flexible":
            # UNE-EN 13180 tabla 1: flexibles circulares de Ø63 a Ø630 (la norma no da pérdidas de carga)
            if sec.shape != "circular" or not 63 <= sec.a <= 630:
                warnings.append(f"Tramo {sid}: flexible {sec.label()} fuera de la UNE-EN 13180 (circular Ø63–Ø630)")
        if fclear and sec is not None:                    # altura libre de paso bajo el conducto (DB-SUA 2)
            from . import structure as stc
            pa, pb = net.nodes[seg.n1].xyz, net.nodes[seg.n2].xyz
            fl_ = stc.floor_for(fclear, min(pa[2], pb[2]))
            vert = sec.a if sec.shape == "circular" else sec.b
            if fl_ is not None and abs(pa[2] - pb[2]) <= 1.0:
                floor_z, slope = fl_[0], None
                if getattr(net, "slopes", None):          # suelo en pendiente (core/slope.py): solo aviso
                    from .slope import floor_under
                    floor_z, slope = floor_under(pa, pb, fl_[0], net.slopes)
                free = pa[2] - vert / 2 - floor_z
                sr.clear_height = free
                if free + 1e-6 < fl_[1]:
                    where = (f" sobre «{slope.name}» (pendiente {slope.percent:.1f} %, suelo a "
                             f"{(floor_z - fl_[0]) / 1000:+.2f} m de la cota de la planta)") if slope else ""
                    warnings.append(f"Tramo {sid}: bajo el conducto quedan {free / 1000:.2f} m libres{where}; mínimo "
                                    f"{fl_[1] / 1000:.2f} m (CTE DB-SUA 2, 1.1)")
        if st.duct_type == "climaver" and mat == "panel_lana_vidrio" and sec.shape != "rectangular":
            # CLIMAVER solo es rectangular: un tramo que sale circular (p. ej. a la boca Ø de un plenum) es
            # helicoidal de chapa galvanizada, con su espesor y su rozamiento
            mat = sr.material = "galvanizado"
            rough = mats[mat]["roughness_mm"]
        fs = sr.flow_section
        sr.v = fs.velocity(sr.q)
        sr.r, sr.v_eq, _, _ = pressure_gradient(fs.q_one(sr.q), fs.de_mm, rough, st.air_temp)
        if mat == "flexible":                   # compresión del flexible (ASHRAE, fig. 2-3)
            comp = float(getattr(st, "flex_compression", fcfg.get("compresion_pct", 4.0)))
            sr.flex_pdcf = flx.pdcf(fs.de_mm, comp)
            sr.r *= sr.flex_pdcf
            c = lambda x, f="g": format(x, f).replace(".", ",")
            sr.flex_src = (f"flexible ε {c(rough)} mm × PDCF {c(sr.flex_pdcf, '.2f')} ({c(comp)} % de compresión; "
                           f"{flx.SRC}, fig. 2-3 pág. 34)")
        sr.dp_friction = sr.r * sr.length

        # medición de chapa: perímetro x longitud por eje (sin descontar piezas)
        if mats[mat].get("sheet"):
            sr.sheet_m2 = sec.perimeter_m * sr.length * (1 + sheet["overlap_pct"] / 100)
            p = st.signed_pressure
            if shape == "circular":
                sr.thickness_nominal, sr.thickness_src = fab.round_thickness(sec.a, p, spiral=True)
                sr.hangers, _, sr.hanger_rod = fab.round_hangers(sec.a, sr.length, st.hanger_spacing)
                sr.hangers *= sec.n                       # pantalón: cuelgues de cada conducto
            elif shape == "oval":
                sr.thickness_nominal, sr.thickness_src = fab.oval_thickness(sec.major_mm, p, spiral=True)
            else:
                sr.thickness_nominal, sr.thickness_src = fab.rect_thickness(sec.major_mm, p)
                if sr.thickness_nominal is None and sr.thickness_src.startswith("REQUIERE REFUERZO"):
                    from .measure_une import piece_length       # uniones cada pieza recta (UNE 100716)
                    from .smacna_reinf import reinforced
                    t_r, sr.reinforcement_code, src_r = reinforced(sec.major_mm, p, piece_length(cfg))
                    if t_r is not None:
                        sr.thickness_nominal, sr.thickness_src = t_r, src_r
            sr.thickness = fab.commercial(sr.thickness_nominal, sheet["commercial_thickness"])
            sup = cfg.get("soportes", {})
            extra = float(sup.get("carga_adicional_kg", 0.0) or 0.0)
            # tipo de conducto y aislamiento (core/insulation.py)
            from . import insulation as ins
            sr.insulation_mm, sr.insulation_src = ins.insulation_mm(
                st.duct_type, st.insulation_mm, st.location, st.insulation_material, sec)
            w = ins.weights(sec.single(), sr.thickness, st.duct_type, sr.insulation_mm, st.insulation_material,
                            sheet["steel_density"])
            insul_kg_m = w["insulation"] + w["outer_sheet"]
            if st.duct_type == "aislado_exterior" and sr.insulation_mm > 0:
                from .une92315 import ext_perimeter_m        # UNE 92315 cap. 4: cara exterior del aislamiento
                sr.insulation_m2 = ext_perimeter_m(sec, sr.insulation_mm) * sr.length * sec.n
            if shape == "rectangular":
                info = fab.rect_hangers(sec.a, sec.b, sr.length, sr.thickness, st.hanger_spacing,
                                        sheet["steel_density"], extra, insul_kg_m)
                sr.hangers, sr.hanger_rod, sr.hanger_info = info["n"] * sec.n, info["rod"], info
                if info["note"]:
                    warnings.append(f"Tramo {sid} soportes: {info['note']}")
                chk = info.get("en12236")
                if chk and not chk["ok"]:
                    warnings.append(f"Tramo {sid} soportes ({fab.EN12236}): " + "; ".join(chk["notes"]))
            elif shape == "circular" and sr.hangers and sr.thickness is not None:
                s_used = fab.round_hangers(sec.a, sr.length, st.hanger_spacing)[1]
                load = s_used * (sec.one_perimeter_m * sr.thickness / 1000 * sheet["steel_density"] + insul_kg_m)
                rod = sr.hanger_rod if isinstance(sr.hanger_rod, (int, float)) else 9.5
                n_pts = 2 if isinstance(sr.hanger_rod, str) else 1
                chk = fab.en12236_checks(load, n_pts, rod, None, extra_kg=extra)
                sr.hanger_info = {"src": "SMACNA IG 2000 Tabla C-10", "n": sr.hangers, "spacing": s_used,
                                  "rod": sr.hanger_rod, "load_kg": round(load, 1), "en12236": chk}
                if not chk["ok"]:
                    warnings.append(f"Tramo {sid} soportes ({fab.EN12236}): " + "; ".join(chk["notes"]))
            if sr.thickness is not None:
                sr.kg = sr.sheet_m2 * sr.thickness / 1000 * sheet["steel_density"]
            if shape in ("circular", "oval"):
                sr.tubes = math.ceil(sr.length / st.tube_length - 1e-9) * sec.n
        else:
            sr.sheet_m2 = sec.perimeter_m * sr.length
        if st.duct_type == "climaver" and sec.shape == "rectangular":
            from . import climaver as cv
            pr = cv.product(st.climaver)
            e = pr["e"]
            sr.insulation_mm, sr.insulation_src = e, pr["label"]
            sr.climaver_m2 = cv.measured_m2(sec.a, sec.b, e, sr.length) * sec.n
            sr.panel_m2 = cv.panel_m2(sec.a, sec.b, e, sr.length) * sec.n
            sr.reinforcement_mm = cv.reinforcement(sec.a, sec.b, st.signed_pressure)
            n, s = cv.supports(sec.a, sec.b, sr.length)
            n *= sec.n
            sr.hangers, sr.hanger_rod = n, "M4"
            sr.hanger_info = {"src": cv.SRC + " p. 91-92", "n": n, "spacing": s, "rod": "M4",
                              "climaver": True}
            vt = pr.get("v_tested")
            if vt and vt < sr.v <= cv.MAX_VELOCITY:
                warnings.append(f"Tramo {sid}: {sr.v:.1f} m/s, por encima de los {vt:g} m/s ensayados de "
                                f"{pr['label']} ({cv.ROUGHNESS_SRC}); rozamiento como chapa galvanizada fuera de ensayo")
            if sr.v > cv.MAX_VELOCITY:
                warnings.append(f"Tramo {sid}: {sr.v:.1f} m/s, más de {cv.MAX_VELOCITY:g} m/s de CLIMAVER")
        segs[sid] = sr

    # 3b) RITE IT 1.2.4.2.2: aislamiento de la impulsión de aire tratado ----------
    from . import insulation as ins
    if st.duct_type == "climaver":
        from . import climaver as cv
        pr = cv.product(st.climaver)
        if st.shape != "rectangular":
            warnings.append("CLIMAVER es conducto rectangular: cambia la forma de la red a rectangular")
        if abs(st.pressure_class) > cv.MAX_PRESSURE_PA:
            warnings.append(f"CLIMAVER admite {cv.MAX_PRESSURE_PA:g} Pa (fabricante; {cv.NORM} 4.2 lo ensaya a 2,5 veces): la clase de presión "
                            f"{st.pressure_class:g} Pa la supera")
        if st.location == "exterior" and not pr["exterior"]:
            warnings.append(f"{pr['label']} no es para exterior: usa CLIMAVER STAR")
        if pr.get("note"):
            warnings.append(pr["note"])
        if not (cv.MIN_AIR_TEMP_C <= st.air_temp <= cv.MAX_AIR_TEMP_C):
            warnings.append(f"AVISO: aire a {st.air_temp:g} °C fuera de {cv.MIN_AIR_TEMP_C:g} a {cv.MAX_AIR_TEMP_C:g} °C "
                            f"para conducto de lana mineral ({cv.NORM} apartado 5, p. 11)")
        if st.system == "extraccion":
            warnings.append(f"CLIMAVER en extracción: no apto para humos de cocinas, laboratorios, partículas sólidas "
                            f"ni gases corrosivos ({cv.NORM} apartado 5, pp. 10-11)")
        vert: Dict[str, float] = {}                    # montantes: tramos verticales seguidos
        for sid, (a_, b_) in oriented.items():
            if abs(net.nodes[b_].z - net.nodes[a_].z) > 0.9 * net.length_m(net.segments[sid]) * 1000.0:
                up = parent_seg.get(a_)
                vert[sid] = vert.get(up, 0.0) + net.length_m(net.segments[sid]) if up in vert else \
                    net.length_m(net.segments[sid])
        if vert and max(vert.values()) > cv.MAX_VERTICAL_M:
            warnings.append(f"AVISO: montante de {max(vert.values()):.1f} m en lana mineral: más de "
                            f"{cv.MAX_VERTICAL_M:g} m necesita soporte adicional ({cv.NORM} apartado 5, p. 11)")
        if net.source is not None:                     # p. 76: tramo recto a la salida del equipo
            for sid in children.get(root, []):
                sr0 = segs.get(sid)
                while (sr0 is not None and sr0.section is not None and sr0.section.shape != "rectangular"
                       and len(children.get(oriented[sr0.id][1], [])) == 1):   # boca circular de chapa: la siguiente
                    sr0 = segs.get(children[oriented[sr0.id][1]][0])
                if sr0 is None or sr0.section is None or sr0.section.shape != "rectangular":
                    continue
                sid = sr0.id
                need_m = cv.FAN_STRAIGHT[0] * max(sr0.section.a, sr0.section.b or 0) / 1000.0
                recto = sr0.length + _sigue_recto(net, oriented, children, segs, sid)
                if recto + 1e-6 < need_m:
                    warnings.append(f"AVISO {sid}: CLIMAVER a la salida del equipo con {recto:.2f} m de tramo "
                                    f"recto; el manual pide de 1,5 a 2,5 veces el lado mayor ({need_m:.2f} m) y "
                                    f"reducciones de 15° como máximo ({cv.SRC} p. 76)")
        if st.system not in POSITIVE_SYSTEMS:
            warnings.append("CLIMAVER en depresión: fijación interior tipo sándwich cada 400 mm como máximo "
                            f"({cv.SRC} p. 90)")
    if st.system == "impulsion" and st.treated_air and st.duct_type == "climaver":
        from . import climaver as cv
        pr = cv.product(st.climaver)
        need, note = ins.rite_min_mm(st.location, pr["lambda"])
        if need is not None and pr["e"] + 1e-6 < need:
            warnings.append(f"{ins.RITE}: {pr['label']} ({pr['e']:g} mm) no llega a {need:g} mm en {st.location} "
                            f"(λ {pr['lambda']:g}): usa un panel de 40 mm")
    elif st.system == "impulsion" and st.treated_air:
        if st.duct_type == "sin_aislar":
            warnings.append(f"{ins.RITE}: la impulsión de aire tratado tiene que ir aislada "
                            "(elige el tipo de conducto o desmarca «aire tratado»)")
        elif st.insulation_mm and st.insulation_mm > 0:
            lam = ins.MATERIALS.get(st.insulation_material, {}).get("lambda", ins.LAMBDA_REF)
            short = []
            for sr in segs.values():
                if sr.section is None:
                    continue
                need, note = ins.rite_min_mm(st.location, lam, sr.section.a if sr.section.shape == "circular" else None)
                if need is not None and st.insulation_mm + 1e-6 < need:
                    short.append(f"{sr.id} ({need:.0f} mm)")
            if short:
                warnings.append(f"{ins.RITE}: {st.insulation_mm:g} mm no llega al mínimo en " + ", ".join(short[:8])
                                + (" …" if len(short) > 8 else "") + f" (ramales < 5 m: {ins.MIN_SHORT_BRANCH_MM:g} mm "
                                "solo con impedimento físico demostrable)")

    # 3c) longitud de cada conexión flexible (RITE IT 1.3.4.2.10.3: ≤ 1,5 m) --------------
    if flex_of:
        lmax = float(fcfg.get("long_max_m", 1.5))
        per: Dict[str, float] = {}
        for sid, tid in flex_of.items():
            per[tid] = per.get(tid, 0.0) + segs[sid].length
        for tid, L in per.items():
            if L > lmax + 1e-6:
                c = lambda x: f"{x:.2f}".replace(".", ",")
                warnings.append(f"{net.terminals[tid].name}: conexión flexible de {c(L)} m > {c(lmax)} m "
                                f"({flx.RITE}); acerca la derivación al difusor")

    # 4) Accesorios ----------------------------------------------------------
    fits: Dict[str, Fitting] = {}
    min_ang = cfg["fittings"]["min_angle_deg"]
    chosen = {c.node: c for c in getattr(net, "fitting_choices", {}).values()}   # piezas especiales a mano
    used: set = set()

    def add_fit(**kw):
        """Crea la pieza, añade datos de fabricación (gajos C-7), pide K a la librería y calcula su ΔP."""
        fid = f"A{len(fits) + 1}"
        f = Fitting(fid, **kw)
        if f.kind == "codo" and f.shape in ("circular", "oval"):
            rd, gores, _ = fab.mitered_elbow(f.v_out, f.angle)
            src_rd = "SMACNA IG C-7"
            sec_o = segs[f.seg_out].section
            if f.shape == "circular" and cfg["fittings"].get("round_elbow_radius", "UNE-EN 1506") == "UNE-EN 1506" \
                    and sec_o is not None:
                from .une_en1506 import elbow_radius_mm
                rd = round(elbow_radius_mm(sec_o.a) / sec_o.a, 2)
                src_rd = "UNE-EN 1506 tabla 3"
            f.rd = rd
            if f.shape == "circular":
                f.gores = gores
                f.detail = f"R/D {rd} ({src_rd}), {gores} gajos (SMACNA IG C-7)"
            else:
                f.detail = f"R/D {rd} (SMACNA IG C-7)"
        if f.kind == "codo" and f.node in tacon and f.shape == "rectangular":
            f.subtype = "tacón"                                # no cabe el codo de radio (core/geom3d.py)
            f.detail = "codo de tacón: garganta en escuadra y talón achaflanado (no cabe el de radio)"
        k, src = lib.k(f)
        ch = chosen.get(f.node)
        if ch is not None and f.kind in ("codo", "reduccion"):
            k2, src2, ok = _chosen_k(ch, f, lib)
            if ok:
                used.add(ch.id)
                f.subtype = ch.piece
                f.detail = f"PIEZA ESPECIAL elegida: {ch.name} — {f.detail}".rstrip(" —") if f.detail else \
                    f"PIEZA ESPECIAL elegida: {ch.name}"
                f.k, f.source = k2, src2
                if k2 is not None:
                    f.dp = k2 * dynamic_pressure(f.v_out, st.air_temp)
                fits[fid] = f
                segs[f.seg_out].fittings.append(fid)
                return
        if f.kind == "codo" and f.subtype == "tacón" and not isinstance(lib, SmacnaLibrary):
            k, src = None, "codo de tacón: sin K en la librería genérica (PENDIENTE)"
        if f.kind == "codo" and st.duct_type == "climaver" and f.shape == "rectangular" and f.seg_out not in flex_of \
                and f.subtype != "tacón":
            from . import climaver as cv                       # codo MTR ensayado por Isover
            k, src = cv.elbow_k(f.angle, st.climaver_elbow, cfg["fittings"].get("angle_factor"))
            f.detail = f"codo CLIMAVER MTR {st.climaver_elbow}"
            f.subtype = st.climaver_elbow
        if f.kind == "codo" and f.seg_out in flex_of:          # la curva la hace el propio flexible
            k = float(fcfg.get("k_curva", 3.3))
            src = (f"curva en flexible: K {k:g} ({flx.SRC} pág. 35: de 0,9 a 3,3 sin tendencia; lado seguro); "
                   f"radio ≥ Ø ({flx.RITE})")
            f.detail = "curva del propio flexible"
        f.k, f.source = k, src
        if k is not None:
            f.dp = k * dynamic_pressure(f.v_out, st.air_temp)
        fits[fid] = f
        segs[f.seg_out].fittings.append(fid)

    def _y_symmetric(n, branches, angs):
        """Te sin paso recto que se abre en dos ramales rectangulares a 90° (la derivación de 1 a 2): coeficiente de
        la «Y simétrica de sección rectangular» del Manual de conductos CLIMAVER (Isover, nov. 2021, 6.3.1.2, de
        ASHRAE: válido también en chapa). En chapa solo sustituye a la te de SMACNA si esta no tiene dato."""
        from . import climaver as cv
        conv = getattr(lib, "converging", st.system not in POSITIVE_SYSTEMS)
        for b in branches:
            f = next((x for x in fits.values() if x.node == n and x.seg_out == b and x.kind == "derivacion"), None)
            if f is None or f.shape != "rectangular" or f.shape_in != "rectangular" or not 75 <= angs[b] <= 105:
                return
            if st.duct_type != "climaver" and f.k is not None:
                return
        for b in branches:
            f = next(x for x in fits.values() if x.node == n and x.seg_out == b and x.kind == "derivacion")
            c, note = cv.y_symmetric_c(f.a_out / f.a_in if f.a_in else 1.0, conv)
            ratio = (f.v_in / f.v_out) ** 2 if f.v_out > 0 else 0.0      # C sobre la Pv del común (lado seguro)
            f.k = c * ratio
            f.source = note
            f.detail = "derivación de 1 a 2 (Y simétrica)"
            f.dp = f.k * dynamic_pressure(f.v_out, st.air_temp)

    def _zapatos(n, u_in, branches):
        """CLIMAVER: el ramal más bajo que el principal es un zapato (manual de montaje 2.4.4, como lo dibuja
        core/geom3d): C de la derivación a bisel de 45° del manual de conductos (climaver.zapato_c)."""
        from . import climaver as cv
        from .termgeo import neck_along
        for b in branches:
            f = next((x for x in fits.values() if x.node == n and x.seg_out == b and x.kind == "derivacion"), None)
            sb, si = segs[b].section, segs[f.seg_in].section if f is not None else None
            if f is None:
                continue
            dv = _vec(net, segs[b].n_from, segs[b].n_to)
            zd = cv.zapato_dims(si, sb, u_in, dv, neck_along(net, segs, b))
            if zd is None:
                continue
            f.subtype = "zapato"
            f.detail = ("zapato MTR (manual de montaje CLIMAVER 2.4.4)" if sb.shape != "circular" else
                        f"zapato {zd[0]:.0f}x{zd[1]:.0f} y transformación excéntrica a Ø{sb.a:.0f} (el Ø no cabe en el "
                        "alto del principal)" if cv.zapato_transforma(sb, zd) else
                        "zapato con tapa y manguito corona (manual de montaje CLIMAVER 3.3)")
            if getattr(lib, "converging", st.system not in POSITIVE_SYSTEMS):
                # retorno, extracción y admisión: el aire se junta. La tabla del bisel es de flujo que se reparte (con
                # flujo que se junta da de menos), así que queda la te convergente de la librería, sin contar el bisel
                if f.source:
                    f.source += "; zapato con flujo que se junta: el manual CLIMAVER no lo da, te convergente sin bisel"
                continue
            c, note = cv.zapato_c(f.v_out / f.v_in if f.v_in else 1.0)
            f.k = c * max(1.0, (f.v_in / f.v_out) ** 2 if f.v_out > 0 else 1.0)
            f.source = note
            f.dp = f.k * dynamic_pressure(f.v_out, st.air_temp)

    for n in order:
        sin = parent_seg[n]
        outs = [s for s in children[n] if segs[s].section is not None]
        if sin is None or not outs or segs[sin].section is None:
            continue
        a_in = segs[sin]
        u = _vec(net, a_in.n_from, a_in.n_to)
        base = dict(node=n, seg_in=sin, q_in=a_in.q, v_in=a_in.v, size_in=a_in.section.label(),
                    shape_in=a_in.section.shape, a_in=a_in.flow_section.area_m2)
        if len(outs) == 1:
            o = segs[outs[0]]
            ang = _angle(u, _vec(net, o.n_from, o.n_to))
            common = dict(base, seg_out=o.id, shape=o.section.shape, q_out=o.q, v_out=o.v,
                          size_out=o.section.label(), a_out=o.flow_section.area_m2)
            if ang >= min_ang:
                w_out = _vec(net, o.n_from, o.n_to)
                horizontal = abs(u[2]) < 1e-6 and abs(w_out[2]) < 1e-6
                sec = o.section
                bw, bh = (sec.a, sec.b) if horizontal else (sec.b, sec.a)
                add_fit(kind="codo", angle=round(ang, 1), bend_w=bw, bend_h=bh, **common)
            if o.section != a_in.section and o.section.n == a_in.section.n:   # pantalón: piezas aparte
                add_fit(kind="reduccion", **common)
        else:
            angs = {s: _angle(u, _vec(net, segs[s].n_from, segs[s].n_to)) for s in outs}
            straight = min(angs, key=angs.get)
            if angs[straight] > 45:
                straight = None
            branches = [x for x in outs if x != straight]
            if len(branches) >= 2 and straight is not None:
                warnings.append(f"Nudo {n}: cruz ({len(branches)} ramales en el mismo punto, p. ej. rejillas "
                                "enfrentadas); cada ramal con la tabla de te de SMACNA (criterio: no hay tabla de cruz)")
            big = max(branches, key=lambda x: segs[x].flow_section.area_m2) if branches else None
            for s in outs:
                o = segs[s]
                extra = dict(a_branch=segs[big].flow_section.area_m2, branch_angle=round(angs[big], 1)) \
                    if s == straight and big else {}
                add_fit(kind="derivacion", seg_out=s, shape=o.section.shape, angle=round(angs[s], 1),
                        path="recto" if s == straight else "ramal", q_out=o.q, v_out=o.v,
                        size_out=o.section.label(), a_out=o.flow_section.area_m2, **base, **extra)
            if straight is None and len(branches) == 2:
                _y_symmetric(n, branches, angs)
            if st.duct_type == "climaver" and (straight is not None or len(branches) > 1):
                _zapatos(n, u, branches)          # también en la te al final del principal (acaba en tapa)

    # pantalón: bifurcación y unión de las piernas (cargan en el propio tramo, sobre la Pv de cada pierna)
    supply = not getattr(lib, "converging", st.system not in POSITIVE_SYSTEMS)
    lib_rev = SmacnaLibrary(cfg, converging=supply) if isinstance(lib, SmacnaLibrary) else lib
    for sid in list(segs):
        S = segs[sid]
        if S.section is None or S.section.n <= 1:
            continue
        leg = S.flow_section
        n_leg = S.section.n
        ends = []
        par = parent_seg.get(S.n_from)
        if par is not None and segs[par].section is not None:
            ends.append((S.n_from, segs[par], lib, "bifurcación" if supply else "unión"))
        kids = [c for c in children.get(S.n_to, []) if segs[c].section is not None]
        if kids:
            ends.append((S.n_to, segs[max(kids, key=lambda c: segs[c].q)], lib_rev,
                         "unión" if supply else "bifurcación"))
        for node_, other, lb, what in ends:
            fid = f"A{len(fits) + 1}"
            f = Fitting(fid, kind="derivacion", node=node_, seg_in=other.id, seg_out=sid, shape=leg.shape,
                        angle=PANT_ANGLE, path="ramal", q_in=other.q, q_out=S.q / n_leg, v_in=other.v,
                        v_out=S.v, size_in=other.section.label(), size_out=S.section.label(),
                        shape_in=other.section.shape, a_in=other.flow_section.area_m2,
                        a_out=leg.area_m2 / n_leg)
            # pantalón simétrico en Y: tablas de Y a 45° de SMACNA (14-14A / 14-13A), que son de sección circular
            f.shape = f.shape_in = "circular"
            k, src = lb.k(f)
            f.shape, f.shape_in = leg.shape, other.section.shape
            f.kind, f.subtype = "pantalon", what
            f.detail = (f"pantalón: {what} de {other.section.label()} en {n_leg} piernas "
                        f"{S.section.single().label()} a {PANT_ANGLE:.0f}°")
            f.k = k
            f.source = (src + " — HIPÓTESIS (criterio RedAire): cada pierna como ramal de una Y a "
                        f"{PANT_ANGLE:.0f}° con Q/{n_leg} y sección equivalente; VERIFICAR con la ficha del fabricante")
            if k is not None:
                f.dp = k * dynamic_pressure(f.v_out, st.air_temp)
            fits[fid] = f
            S.fittings.append(fid)

    for c in chosen.values():
        if c.id not in used:
            warnings.append(f"Pieza especial {c.name} ({c.piece}): en ese nudo no hay {c.piece.split()[0]} "
                            "en el cálculo (no cambia de dirección o de sección): no se aplica")

    # pérdidas fijas del usuario: las carga el tramo que llega al punto
    for e in getattr(net, "extra_losses", {}).values():
        if e.node == root:
            raise NetworkError(f"La pérdida '{e.name}' está en el equipo: ponla en sus pérdidas internas")
        sid = parent_seg.get(e.node)
        if sid is None:
            warnings.append(f"Pérdida '{e.name}' no conectada al ventilador: se ignora")
            continue
        sr = segs[sid]
        fid = f"A{len(fits) + 1}"
        k, dp, src = None, e.dp, "Pérdida fija del usuario (catálogo)"
        method = getattr(e, "method", "catálogo")
        detail = e.name
        if method == "catálogo" and getattr(e, "kind", "") == "compuerta cortafuegos" and (e.dp or 0.0) <= 0.0 \
                and sr.section is not None:
            from . import fire_dampers as fdm                  # KOOLAIR FDR-3G / FDS-3G a la medida del conducto
            sec = sr.section
            dm = fdm.select(sec.shape, sec.a, sec.b or 0.0, sr.q)
            dp, src = dm.dp, dm.source
            detail = f"{e.name}: {dm.label}" if e.name else dm.label
            if dm.warning:
                warnings.append(f"{e.name or e.id}: {dm.warning}")
        elif method == "catálogo" and getattr(e, "kind", "") in ("compuerta cortafuegos", "compuerta cortahumos") \
                and (e.dp or 0.0) <= 0.0:
            dp, src = None, "ΔP de la ficha del fabricante de la compuerta: PENDIENTE"
            warnings.append(f"{e.name or e.id}: {e.kind} sin ΔP de catálogo (PENDIENTE): ponla en su Pérdida")
        if method == "silenciador" and getattr(e, "silencer", None):
            from . import silencers as sil
            fam, dn, ld = e.silencer
            sec = sr.section
            dd = sec.a if sec is not None and sec.shape == "circular" else (
                math.sqrt(4 * sec.area_m2 / math.pi) * 1000 if sec is not None else None)
            sel = sil.select(fam, sr.q, dn, ld, dd)
            dp, src = sel.dp, sel.source
            detail = f"{e.name}: {sel.label}" if e.name and sel.label not in e.name else sel.label
            if dp is None:
                warnings.append(f"{e.name or e.id}: {sel.label} fuera de catálogo a {sr.q:.0f} m³/h")
        elif method != "catálogo":
            from .smacna_fittings import damper_k
            sec = sr.section
            k, src = damper_k(method, sec.shape if sec else "", e.angle,
                              w=sec.a if sec else 0.0, h=sec.b if sec else 0.0, blades=e.blades)
            dp = k * dynamic_pressure(sr.v, st.air_temp) if k is not None else None
        fits[fid] = Fitting(fid, "adicional", e.node, None, sid, sr.section.shape if sr.section else "",
                            q_in=sr.q, q_out=sr.q, v_in=sr.v, v_out=sr.v, detail=detail,
                            size_in=sr.section.label() if sr.section else "",
                            size_out=sr.section.label() if sr.section else "",
                            k=k, source=src, dp=dp,
                            subtype=getattr(e, "kind", "genérica"), length=getattr(e, "length", None))
        sr.fittings.append(fid)

    if getattr(net, "plenum", None):                    # sala-plenum: el aire va por la sala (core/plenum.py)
        from . import plenum as _plenum
        _plenum.apply(net.plenum, segs, fits, children, warnings, st.air_temp)
    if getattr(net, "fan_body", None):                  # descarga: el tramo que cruza la caja del ventilador
        from . import plenum as _plenum
        _plenum.apply_body(net.fan_body, segs, fits)

    for sr in segs.values():
        dps = [fits[f].dp for f in sr.fittings]
        sr.dp_fittings = None if any(d is None for d in dps) else sum(dps)

    # 5) Presiones acumuladas y camino crítico -------------------------------
    node_dp: Dict[str, Optional[float]] = {root: 0.0}
    for n in order:
        for sid in children[n]:
            sr = segs[sid]
            prev = node_dp[n]
            sr.dp_cum = None if (prev is None or sr.dp_total is None) else prev + sr.dp_total
            node_dp[sr.n_to] = sr.dp_cum

    from . import terminals as tcat
    terms: Dict[str, TerminalResult] = {}
    for t in net.terminals.values():
        tr = TerminalResult(t.id, t.name, t.node, t.flow, t.dp, model=t.model)
        if t.kind == OUTLET_KIND:                        # salida libre: se pierde la presión dinámica (ζ = 1)
            feed = segs.get(parent_seg.get(t.node) or "")
            v = feed.v if feed is not None else 0.0
            tr.dp_terminal = 0.5 * 1.2 * v * v
            tr.dp_source = (f"salida libre a la atmósfera, ζ = 1 sobre la presión dinámica a {v:.1f} m/s "
                            "(ASHRAE Fundamentals, cap. 21); con sombrerete o deflector, la ΔP de su ficha")
        elif t.model != "manual":
            try:
                feed = segs.get(parent_seg.get(t.node) or "")
                duct_d = feed.section.a if feed and feed.section and feed.section.shape == "circular" else None
                sel = tcat.select(t.model, t.flow, t.size, t.lwa_max, duct_d=duct_d,
                                  direction="expulsion" if st.system in POSITIVE_SYSTEMS else "toma")
            except (KeyError, ValueError) as e:
                sel, why = None, str(e)
            else:
                why = (f"PENDIENTE: ninguna medida de {t.model} da {t.flow:.0f} m3/h con LwA ≤ {t.lwa_max:.0f} dB(A)"
                       if not t.size else f"PENDIENTE: {t.flow:.0f} m3/h por encima de la tabla de {t.model} {t.size}")
            if sel is None:
                tr.dp_terminal, tr.dp_source = None, why
            else:
                tr.dp_terminal, tr.size, tr.lwa, tr.throw, tr.vk = sel.dp, sel.size, sel.lwa, sel.x, sel.vk
                tr.dp_source = sel.source
                op = getattr(t, "opening", "")
                if op:                                   # apertura de regulación (equilibrado)
                    from .balance import openings
                    ops = openings(t.model, sel.size, t.flow)
                    if op in ops:
                        tr.dp_terminal, tr.lwa = ops[op]
                        tr.dp_source += f"; apertura {op} (curva de regulación del catálogo)"
                        if tr.lwa is not None and tr.lwa > t.lwa_max:
                            warnings.append(f"{t.name}: con la apertura {op} el LwA ({tr.lwa:.0f} dB(A)) supera "
                                            f"{t.lwa_max:.0f} dB(A)")
                    else:
                        warnings.append(f"{t.name}: la apertura «{op}» no está en las curvas de {t.model} "
                                        f"{sel.size} a {t.flow:.0f} m3/h; se usa abierta")
                # catálogo de impulsión en red de retorno/extracción/admisión, o al revés: la ΔP y el
                # LwA de la tabla no corresponden -> AVISO (el cálculo sale NO VALIDADO)
                csys = (tcat.catalogs().get(t.model) or {}).get("system", "")
                if csys in ("impulsion", "retorno"):
                    pos = st.system in POSITIVE_SYSTEMS
                    if (csys == "impulsion") != pos:
                        tr.dp_source += (f" — AVISO: {t.model} es de {csys}, la red es de "
                                         f"{SYSTEM_LABELS.get(st.system, st.system).lower()}")
        if t.kind != OUTLET_KIND and not any(sg.n_from == t.node for sg in segs.values()):
            # rejilla al final de un tramo: embocadura si no cabe en la cara. En un nudo de paso (el
            # conducto sigue) la rejilla va sobre el lateral del conducto, sin embocadura (criterio RedAire)
            _embocadura(tr, t, segs.get(parent_seg.get(t.node) or ""), lib, st)
        base_dp = node_dp.get(t.node)
        tr.dp_total = None if (base_dp is None or tr.dp_terminal is None or (tr.emb_size and tr.emb_dp is None)) \
            else base_dp + tr.dp_terminal + (tr.emb_dp or 0.0)
        route, n = [], t.node
        while parent_seg[n] is not None:
            route.append(parent_seg[n])
            n = segs[parent_seg[n]].n_from
        tr.route = list(reversed(route))
        terms[t.id] = tr

    res = Result(segs, fits, terms, q_total=node_q[root] - sum(t.flow for t in dis), warnings=warnings, library=lib.name,
                 system=st.system, pressure=st.signed_pressure, seal_class=fab.seal_class(st.pressure_class),
                 settings=st)
    # tapa tras la última rejilla (regla de Juancar, 2026-12-09: el conducto sigue ~0,7 m pasada la última
    # rejilla y acaba en tapa): la punta sin caudal de hasta TAIL_MAX_M que sale de un nudo con rejilla lleva la
    # medida del tramo que llega, para que la rejilla quede entera sobre la chapa (criterio RedAire). Al final, para que no
    # cambie el cálculo: solo dibujo, medición y BIM
    for sid, sr in segs.items():
        if sr.section is not None or sr.q > 0 or sr.length > TAIL_MAX_M + 1e-6:
            continue
        a = sr.n_from
        par = segs.get(parent_seg.get(a))
        if par is None or par.section is None or children.get(sr.n_to):
            continue
        if a not in term_at and not any(n in term_at for c in children.get(a, [])
                                        for n in [oriented[c][1]] if c != sid):
            continue
        sr.section, sr.size_src = par.section, "tapa tras la última rejilla: medida del tramo que llega (criterio RedAire)"
        sr.thickness, sr.thickness_src = par.thickness, par.thickness_src      # misma chapa
        warnings[:] = [w for w in warnings if w != f"Tramo {sid} sin caudal" and w != f"Extremo {sr.n_to} sin terminal (fondo de saco)"]
    _medir_puntas(segs, parent_seg, st)

    out_ids = {t.id for t in dis}
    suct = [t for t in terms.values() if t.id not in out_ids]
    if all(t.dp_total is not None for t in terms.values()):
        crit = max(suct, key=lambda t: t.dp_total)
        crit.critical = True
        res.dp_critical, res.critical_terminal = crit.dp_total, crit.id
        for t in suct:
            t.imbalance = crit.dp_total - t.dp_total
        dp_out = max((terms[i].dp_total for i in out_ids), default=0.0)
        res.fan_dp_required = crit.dp_total + dp_out + net.source.extra_dp
        mm = _machine_mouth(net, res, segs, children.get(root, []), lib, st)
        if mm is not None:
            res.machine_mouth = mm
            if mm["dp"] is not None:
                res.fan_dp_required += mm["dp"]
            for w in mm["avisos"]:
                warnings.append(w)
        if net.source.fan_curve:
            res.fan_point = fan_operating_point(net.source.fan_curve, res.q_total, res.fan_dp_required)
            if res.fan_point is None:
                warnings.append("La curva del ventilador no corta la curva de la red")
    # conexiones flexibles a difusores: una por terminal (para medición y presupuesto)
    per: Dict[str, list] = {}
    for sid, sr in segs.items():
        if sr.material == "flexible" and sr.section is not None:
            tid = next((t.id for t in terms.values() if sid in t.route), None)
            per.setdefault(tid or sid, []).append(sr)
    for tid, srs in per.items():
        tr = terms.get(tid)
        res.flex.append({"terminal": tr.name if tr else tid, "d": max(x.section.a for x in srs),
                         "m": round(sum(x.length for x in srs), 2), "tramos": [x.id for x in srs]})
    from .une92315 import fitting_lines
    res.ins_lines = fitting_lines(res, st.duct_type, cfg, net) if st.ins_measure == "une92315" else []
    from .measure_une import measure
    res.une = measure(net, res, cfg)
    if st.duct_type == "climaver":       # la UNE 100716 es de chapa: CLIMAVER se mide por UNE 92315
        # salvo las transformaciones de cuadrado a redondo, que son de chapa (UNE 100716 3.13)
        res.une.pieces = [p for p in res.une.pieces if p.unit != "m2" or p.kind == "transformacion"]
    mm = res.machine_mouth
    if mm is not None:                   # embocadura a máquina: se mide como reducción
        sg = res.segments[mm["seg"]]
        if st.duct_type == "climaver" and st.ins_measure == "une92315":
            from .une92315 import Line, UNE, ext_perimeter_m
            e = sg.insulation_mm or 25.0
            W, H = (float(x) for x in mm["size"].split("x"))
            Pi, P = ext_perimeter_m(Section("rectangular", W, H), e), ext_perimeter_m(sg.section, e)
            Lm = mm["len"] / 1000.0
            c = lambda x: f"{x:.2f}".replace(".", ",")      # noqa: E731
            res.ins_lines.append(Line("EM", sg.id, "embocadura", max(0.0, Pi - P) * Lm,
                                      f"{UNE} 3.3: embocadura a máquina (reducción a dos caras, manual de montaje "
                                      f"CLIMAVER 2.5.2) {mm['size']} → {mm['face']}, sección mayor en L = {c(Lm)} m"))
        elif res.une is not None:
            from .measure_une import grille_transformation
            pc = grille_transformation(sg.id, sg.section, mm["size"], cfg, mm["len"] / 1000.0)
            pc.size = f"{mm['size']}→{sg.section.label()} (embocadura a máquina)"
            pc.note = pc.note.replace("embocadura de rejilla", "embocadura a máquina")
            res.une.pieces.append(pc)
    res.warnings.extend(res.une.warnings)
    if getattr(st, "access_panels", True):          # UNE-EN 12097: registros de inspección y limpieza
        from . import registros as rg
        res.registros, w = rg.place(net, res, rg.components_of(net),
                                    equipment_outlet=getattr(st, "source_kind", "") != "fancoil",
                                    clear_m=float(getattr(st, "panel_clear_m", 0.0) or 0.0))
        res.warnings.extend(w)
    if getattr(net, "plenum", None) or getattr(net, "fan_body", None):   # sala-plenum, caja: no es conducto (BC3)
        from . import plenum as _plenum
        _plenum.strip_measure(res)
    return res


def fan_operating_point(curve, q_design: float, dp_design: float):
    """Corte de la curva del ventilador con la de la red dp = k·Q² (interpolación lineal)."""
    pts = sorted(curve)
    if q_design <= 0 or dp_design <= 0 or len(pts) < 2:
        return None
    k = dp_design / q_design ** 2
    for (q0, p0), (q1, p1) in zip(pts, pts[1:]):
        fan = lambda q: p0 + (p1 - p0) * (q - q0) / (q1 - q0)
        g = lambda q: fan(q) - k * q * q
        if g(q0) >= 0 >= g(q1):
            lo, hi = q0, q1
            for _ in range(60):  # bisección sobre el tramo de curva
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if g(mid) > 0 else (lo, mid)
            q = (lo + hi) / 2
            return (q, k * q * q)
    return None
