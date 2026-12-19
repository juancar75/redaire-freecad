# SPDX-License-Identifier: GPL-3.0-or-later
"""Sala de ventiladores: las piezas de la sala en cadena, desde el ventilador, con su medida real (sin FreeCAD).

En una sala pequeña las piezas especiales (codos, reducciones, tes, compuertas, silenciador, accesorios del
ventilador) quedan muy juntas. La herramienta «Sala de ventiladores» (``gui/fan_room_tool.py``) toma el contorno y
la altura libre de la sala, dibuja cada pieza a su medida (las del 3D de RedAire: ``core/geom3d.py``) y marca:

* **No cabe** (rojo): la pieza se mete en un muro, el techo o el suelo de la sala, o choca con otra pieza, un
  pilar o una viga. Es un choque físico: no se puede montar (no es una norma).
* **Achicada** (ámbar): RedAire ha tenido que reducir la pieza para que quepa entre los nudos (radio de codo
  reducido, codo de tacón, compuerta que no cabe entera, tramo más corto que sus piezas). Es un dato para que el
  técnico decida (otra pieza con «Pieza especial» o mover el trazado).
* El **recto libre** entre piezas sale como dato.

Aquí va lo que no necesita FreeCAD: las piezas de la red con sus nudos (para saber qué piezas se tocan por
construcción), su texto, el orden desde el ventilador y el resumen. La GUI añade los sólidos, la sala y los
choques.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple

#: volumen mínimo de solape que cuenta como choque (mm³): 10 cm³, para no contar redondeos de caras que se tocan
TOL_MM3 = 1.0e4
#: parte del volumen de la pieza más pequeña que, además, debe solaparse para contar (criterio de dibujo)
TOL_REL = 1.0e-3

SRC = ("Criterio geométrico de RedAire (no es una norma): una pieza que se mete en un muro, el techo o el suelo de "
       "la sala, o que choca con otra pieza, un pilar o una viga, no se puede montar. Medidas de las piezas: las "
       "del 3D de RedAire (codo: radio de SMACNA IG C-7 o R/W 1,0 en rectangular, UNE-EN 1506; reducción: UNE-EN "
       "1506 o largo de la configuración; cuerpo de te: UNE 100717; ventilador y accesorios: su catálogo).")

KIND_NAME = {"codo": "Codo", "reduccion": "Reducción", "derivacion": "Te", "compuerta": "Compuerta",
             "embocadura": "Embocadura", "tramo": "Tramo recto", "terminal": "Rejilla",
             "ventilador": "Ventilador", "silenciador": "Silenciador", "pilar": "Pilar", "viga": "Viga",
             "equipo": "Equipo"}

#: piezas que pueden cruzar el contorno de la sala sin ser un fallo: el conducto recto pasa el muro o el forjado
CAN_LEAVE = ("tramo",)


@dataclass
class Piece:
    """Una pieza de la sala: su clave (la del sólido de la GUI), tipo, texto y nudos que toca."""
    key: tuple
    kind: str
    name: str
    desc: str = ""
    nodes: FrozenSet[str] = frozenset()
    net: str = ""                      # red a la que pertenece ('' = obstáculo: pilar, viga, otro equipo)
    length: float = 0.0                # mm, a lo largo del eje
    note: str = ""                     # aviso de RedAire al dibujarla (radio reducido, no cabe entera…)
    at: Optional[Tuple[float, float, float]] = None   # punto (nudo) para «Pieza especial»
    status: str = "ok"                 # ok | achicada | no cabe
    why: List[str] = field(default_factory=list)

    @property
    def title(self) -> str:
        return f"{KIND_NAME.get(self.kind, self.kind)} {self.desc}".strip()


def _sec(s) -> str:
    try:
        return s.label()
    except Exception:
        return "?"


def fitting_length(f) -> float:
    """Largo de la pieza a lo largo del eje (mm): arco R·θ en codos; de la boca de entrada a la de salida en el
    resto."""
    if f.kind == "codo":
        return f.radius * math.radians(f.angle_deg)
    if f.end is not None:
        return math.dist(f.start, f.end)
    return 0.0


def fitting_desc(f) -> str:
    """Texto corto de la pieza: «90° 800x400, R 400 mm (de tacón)», «800x400 → 600x400, L 300 mm»…"""
    if f.kind == "codo":
        t = f"{f.angle_deg:.0f}° {_sec(f.section_in)}, R {f.radius:.0f} mm"
        if f.subtype == "tacón":
            t += " (de tacón)"
        elif f.subtype:
            t += f" ({f.subtype})"
        return t
    if f.kind in ("reduccion", "embocadura"):
        return f"{_sec(f.section_in)} → {_sec(f.section_out)}, L {fitting_length(f):.0f} mm"
    if f.kind == "derivacion":
        return f"cuerpo {_sec(f.section_in)}, L {fitting_length(f):.0f} mm"
    if f.kind == "compuerta":
        return f"{f.name or f.subtype} {_sec(f.section_in)}, L {fitting_length(f):.0f} mm"
    return _sec(f.section_in)


def pieces(net, res, pl, tag: str = "") -> Dict[tuple, Piece]:
    """Piezas de una red calculada con su plan 3D (``core.geom3d.plan``): {clave: Piece}. Las claves son las de
    ``gui.objects.element_solids``: ('seg', tramo), ('fit', índice del plan), ('term', terminal)."""
    out: Dict[tuple, Piece] = {}
    pos = {nid: n.xyz for nid, n in net.nodes.items()}
    short = {n.split(" ")[1].rstrip(":") for n in pl.notes if n.startswith("Tramo ")}
    for sid, sg in pl.segments.items():
        s = res.segments.get(sid)
        if s is None:
            continue
        total = math.dist(pos[s.n_from], pos[s.n_to])
        free = max(0.0, total - sg.trim_start - sg.trim_end)
        note = (f"más corto que sus piezas ({total:.0f} mm entre nudos; las de los dos extremos se pisan "
                f"{sg.trim_start + sg.trim_end - total:.0f} mm)") if sid in short else ""
        out[("seg", sid)] = Piece(("seg", sid), "tramo", f"{tag} {sid}".strip(),
                                  f"{_sec(sg.section)} {sid}, recto libre {free:.0f} mm",
                                  frozenset((s.n_from, s.n_to)), tag, free, note)
    for i, f in enumerate(pl.fittings):
        out[("fit", i)] = Piece(("fit", i), f.kind, f"{tag} {f.node}".strip(), fitting_desc(f) + f" ({f.node})",
                                frozenset((f.node,)), tag, fitting_length(f), f.note, at=pos.get(f.node))
    for tid, tr in res.terminals.items():
        out[("term", tid)] = Piece(("term", tid), "terminal", tr.name, f"{tr.name} {tr.size or ''}".strip(),
                                   frozenset((tr.node,)), tag, 0.0, "", at=pos.get(tr.node))
    return out


def adjacent(a: Piece, b: Piece) -> bool:
    """Dos piezas de la misma red que comparten nudo se tocan por construcción (no es un choque)."""
    return bool(a.net) and a.net == b.net and bool(a.nodes & b.nodes)


def order_from(net, res, pl, ps: Dict[tuple, Piece], start: Optional[str] = None) -> List[Piece]:
    """Piezas en el orden del aire desde el ventilador (``start``: nudo de arranque; por defecto el de la red):
    en cada nudo, sus piezas; luego el tramo que sale; las ramas, una detrás de otra."""
    start = start or (net.source.node if getattr(net, "source", None) else None)
    by_node: Dict[str, List[Piece]] = {}
    for p in ps.values():
        if p.kind != "tramo":
            for n in p.nodes:
                by_node.setdefault(n, []).append(p)
    kids: Dict[str, List[str]] = {}
    for sid, s in res.segments.items():
        kids.setdefault(s.n_from, []).append(sid)
    out, seen = [], set()
    stack = [start] if start else []
    while stack:
        n = stack.pop()
        if n in seen:
            continue
        seen.add(n)
        out += [p for p in by_node.get(n, []) if p.key not in {q.key for q in out}]
        for sid in reversed(kids.get(n, [])):
            p = ps.get(("seg", sid))
            if p is not None:
                out.append(p)
            stack.append(res.segments[sid].n_to)
    out += [p for p in ps.values() if p.key not in {q.key for q in out}]
    return out


def judge(p: Piece, outside_mm3: float, clashes: Iterable[str]) -> Piece:
    """Pone el estado de la pieza: «no cabe» si se sale de la sala (salvo un tramo recto, que pasa el muro) o
    choca; «achicada» si RedAire la redujo al dibujarla."""
    why = []
    if outside_mm3 > TOL_MM3 and p.kind not in CAN_LEAVE:
        why.append(f"se mete en el muro, el techo o el suelo ({outside_mm3 / 1e6:.1f} dm³ fuera de la sala)")
    why += [f"choca con {c}" for c in clashes]
    if why:
        p.status = "no cabe"
    elif p.note:
        p.status = "achicada"
        why.append(p.note)
    p.why = why
    return p


def overlap_counts(vol_common: float, vol_a: float, vol_b: float) -> bool:
    """¿El solape de dos sólidos es un choque? Más de ``TOL_MM3`` y más de ``TOL_REL`` de la pieza menor."""
    return vol_common > max(TOL_MM3, TOL_REL * min(vol_a, vol_b))


def row_text(p: Piece) -> str:
    mark = {"ok": "✔", "achicada": "⚠", "no cabe": "✗"}.get(p.status, "·")
    t = f"{mark} {p.title}"
    if p.why:
        t += ": " + "; ".join(p.why)
    return t


def summary(ps: Sequence[Piece]) -> str:
    bad = [p for p in ps if p.status == "no cabe"]
    warn = [p for p in ps if p.status == "achicada"]
    if not ps:
        return "No hay piezas de ninguna red calculada dentro de la sala."
    if not bad and not warn:
        return f"Todo cabe: {len(ps)} piezas dentro de la sala, ninguna choca ni se mete en el muro o el techo."
    parts = []
    if bad:
        parts.append(f"{len(bad)} no caben (rojo)")
    if warn:
        parts.append(f"{len(warn)} achicadas por RedAire (ámbar)")
    return (f"{len(ps)} piezas en la sala: " + " y ".join(parts) + ". Cambia la pieza («Pieza especial»: codo de "
            "gajos, a inglete, de tacón…), mueve el trazado o el ventilador y pulsa «Repasar».")


def room_hint(n_points: int, area_m2: float = 0.0) -> str:
    """Frase guía al dibujar el contorno de la sala."""
    if n_points == 0:
        return ("1 · Pincha las esquinas de la sala de ventiladores (por dentro de sus muros), o I y un clic dentro "
                "para sacar el contorno del plano. También vale seleccionar antes una polilínea cerrada.")
    if n_points < 3:
        return f"2 · Sigue por el contorno: llevas {n_points} esquina(s); hacen falta al menos 3."
    return (f"3 · {n_points} esquinas, {area_m2:.1f} m². Sigue o TERMINA (Enter o clic en la primera esquina): "
            "luego te pregunto la altura libre, si es sector y si el ventilador aspira de la sala, y reviso "
            "las piezas.")


STEPS_TEXT = ("Rojo: no cabe (se mete en el muro, el techo o el suelo, o choca con otra pieza, un pilar o una "
              "viga). Ámbar: RedAire la ha achicado para que quepa entre los nudos (radio reducido, codo de "
              "tacón…). Pincha una fila para verla. Cámbiala con «Pieza especial», o mueve el trazado o el "
              "ventilador, y pulsa «Repasar». «Detalle DXF» saca la planta y el corte de la sala con las marcas. Sala-plenum: "
              "las filas ◆ comprueban la sala (ámbar = aviso, nunca rojo) y «CFD de la sala» calcula su aire.")


# ------------------------------------------------------------------ pasos por los muros y el techo de la sala
SRC_PASO = ("Hueco de paso: medida exterior del conducto (con su aislamiento) + holgura de 50 mm por lado "
            "(core/clash.WALL_CLEARANCE, criterio RedAire, VERIFICAR con la constructora). Sala sector de incendio: "
            "CTE DB-SI (2025), SI 1, apartado 3, punto 2 (página: VERIFICAR): el paso mantiene la resistencia del "
            "elemento con una compuerta cortafuegos EI t (i↔o) o con elementos pasantes EI t (i↔o); se excluyen los "
            "pasos de sección ≤ 50 cm².")
SECTOR_CHOICES = ("No es sector de incendio", "EI 60", "EI 90", "EI 120", "EI 180")


@dataclass
class WallPass:
    """Paso de un conducto por un muro, el techo o el suelo de la sala."""
    net: str
    seg: str
    where: str                         # muro | techo | suelo
    point: Tuple[float, float, float]
    duct: str                          # medida del conducto
    hole: str                          # hueco necesario (con aislamiento y holgura)
    fire: str = ""                     # lo que pide el DB-SI si la sala es sector

    @property
    def title(self) -> str:
        return f"Paso por el {self.where}: {self.net} {self.seg}".strip()

    def text(self) -> str:
        x, y, z = self.point
        t = (f"{self.title}: conducto {self.duct}, hueco {self.hole} mm, eje en ({x:.0f}, {y:.0f}) a "
             f"{z:.0f} mm")
        return t + (f". {self.fire}" if self.fire else "")


def ei_of(choice: str) -> int:
    """'EI 90' → 90; 'No es sector…' → 0."""
    import re
    m = re.search(r"(\d{2,3})", choice or "")
    return int(m.group(1)) if m else 0


def passes(poly: Sequence[Tuple[float, float]], z0: float, h: float, net, res, tag: str = "",
           ei: int = 0, smoke: bool = False, protected=()) -> List[WallPass]:
    """Pasos de los tramos de una red calculada por el contorno de la sala (muros, en planta) y por su techo o su
    suelo (tramos verticales o inclinados). El hueco lleva el aislamiento y la holgura (``SRC_PASO``).
    ``smoke``: red de humos de garaje (sin compuertas: conducto EI, DB-SI SI 3-8 c); ``protected``: tramos que ya
    llevan conducto EI o foseado."""
    from .clash import WALL_CLEARANCE, hole_text, point_in_poly, seg_intersection
    from .fire import MIN_AREA_CM2, NEAR_MM
    from .model import DAMPER_TYPES
    out: List[WallPass] = []
    pos = {nid: n.xyz for nid, n in net.nodes.items()}
    dampers = [pos[f.node] for f in res.fittings.values()
               if f.kind == "adicional" and getattr(f, "subtype", "") in DAMPER_TYPES and "cortafueg" in
               (f.subtype + " " + (f.detail or "")).lower()]
    top = z0 + h

    def fire(p, a, b, shape, sid=None):
        if not ei:
            return ""
        area = (math.pi * a * a / 4 if shape == "circular" else a * b) / 100.0
        if area <= MIN_AREA_CM2:
            return f"Sección {area:.0f} cm² ≤ 50 cm²: el DB-SI no pide compuerta (SI 1, 3.2)."
        if sid in protected:
            return f"Sector EI {ei}: el tramo ya lleva conducto EI o foseado."
        if smoke:
            from .fire_duct import SMOKE_EI
            t = max(ei, SMOKE_EI)
            return (f"Sector EI {ei}: red de humos, sin compuerta: conducto EI {t} (foseado de placa rosa) en el "
                    "tramo (DB-SI SI 3-8 c). Ponlo con «Compuertas cortafuegos» (sectorización) o con «Conducto EI».")
        if any(math.dist(p, d) <= NEAR_MM for d in dampers):
            return f"Sector EI {ei}: ya hay compuerta cortafuegos en el paso."
        return (f"Sector EI {ei}: compuerta cortafuegos EI {ei} (i↔o) en el paso, o conducto EI {ei} (i↔o) "
                "(DB-SI SI 1, 3.2). Ponla con «Compuertas cortafuegos» (sectorización) o con el imán.")

    for sid, s in res.segments.items():
        sec = s.section
        if sec is None:
            continue
        ins = float(getattr(s, "insulation_mm", 0.0) or 0.0)
        st = getattr(res, "settings", None)
        if getattr(st, "duct_type", "sin_aislar") in ("sin_aislar",):
            ins = 0.0
        a, b = sec.a + 2 * ins, (sec.b if sec.shape != "circular" else sec.a) + 2 * ins
        duct = sec.label() + (f" + aislamiento {ins:.0f} mm" if ins else "")
        hole = hole_text(sec.label(), sec.shape, a, b, WALL_CLEARANCE)
        p, q = pos[s.n_from], pos[s.n_to]
        # muros: cruce en planta con el contorno, a una cota dentro de la sala
        L2 = math.dist(p[:2], q[:2])
        if L2 > 1.0:
            for i in range(len(poly)):
                c = seg_intersection(p[:2], q[:2], poly[i], poly[(i + 1) % len(poly)])
                if c is None:
                    continue
                t = math.dist(p[:2], c) / L2
                z = p[2] + t * (q[2] - p[2])
                if z0 - 1.0 <= z <= top + 1.0:
                    pt = (c[0], c[1], z)
                    if not any(math.dist(pt, w.point) < 1.0 for w in out):
                        out.append(WallPass(tag, sid, "muro", pt, duct, hole,
                                            fire(pt, sec.a, sec.b, sec.shape, sid)))
        # techo y suelo: el tramo cruza su cota dentro del contorno
        for zc, where in ((top, "techo"), (z0, "suelo")):
            if (p[2] - zc) * (q[2] - zc) < 0:
                t = (zc - p[2]) / (q[2] - p[2])
                c = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
                if point_in_poly(c, poly):
                    pt = (c[0], c[1], zc)
                    out.append(WallPass(tag, sid, where, pt, duct, hole, fire(pt, sec.a, sec.b, sec.shape, sid)))
    return out


def needs_fire(text: str) -> bool:
    """¿El paso pide protección que aún no tiene? (compuerta en otras redes, conducto EI en las de humos)."""
    return "compuerta cortafuegos EI" in (text or "") or "sin compuerta: conducto EI" in (text or "")


# ------------------------------------------------------------------ reconocer el cuarto de extracción en el plano
import re as _re  # noqa: E402

#: rótulos que dicen que el cuarto es la sala de ventiladores o que el conducto descarga en ella (plenum)
PLENUM_WORDS = _re.compile(r"plenum|pleno\b|c[aá]mara de aspiraci[oó]n", _re.I)
ROOM_WORDS = _re.compile(r"extracci[oó]n\s+forzada|ext\.?\s*forzada|(cuarto|sala|recinto)\s+(de\s+)?"
                         r"(ventilaci[oó]n|ventiladores|extracci[oó]n|extractores)|ventiladores", _re.I)
#: un cuarto de ventiladores es pequeño frente al garaje: más grande, el clic ha caído en el garaje (criterio RedAire)
ROOM_MAX_M2 = 200.0
TEXT_MARGIN_MM = 1500.0       # rótulos dentro del cuarto o a menos de esto de su contorno (criterio RedAire)


def _dist_poly(p, poly) -> float:
    best = float("inf")
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, ((p[0] - x1) * dx + (p[1] - y1) * dy) / L2))
        best = min(best, math.hypot(p[0] - x1 - t * dx, p[1] - y1 - t * dy))
    return best


def _inside(poly, p) -> bool:
    ins = False
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 > p[1]) != (y2 > p[1]) and p[0] < x1 + (p[1] - y1) * (x2 - x1) / (y2 - y1):
            ins = not ins
    return ins


def room_texts(texts, outline, margin: float = TEXT_MARGIN_MM):
    """Rótulos del plano que señalan el cuarto: [(texto, «plenum» o «sala»)], los de dentro del contorno o a menos
    de ``margin`` de él. ``texts``: [(texto, (x, y))] en coordenadas del contorno."""
    out = []
    for txt, pos in texts:
        kind = "plenum" if PLENUM_WORDS.search(txt or "") else "sala" if ROOM_WORDS.search(txt or "") else ""
        if kind and (_inside(outline, pos) or _dist_poly(pos, outline) <= margin):
            out.append((" ".join(str(txt).split()), kind))
    return out


def offer_text(fan: str, area_m2: float, how: str, hits) -> str:
    """Pregunta al técnico, con lo que ha visto RedAire (acompañar al técnico: no se marca nada en silencio)."""
    t = (f"El {fan} ha caído dentro de un cuarto cerrado de {area_m2:.1f} m² ({how}).\n\n")
    if hits:
        t += "El plano dice " + ", ".join(f"«{h}»" for h, _ in hits[:4]) + " en el cuarto o junto a él"
        t += (": parece la sala de ventiladores y que el conducto descarga en ella (plenum).\n\n"
              if any(k == "plenum" for _, k in hits) else ": parece la sala de ventiladores.\n\n")
    return t + ("¿Es la sala de ventiladores?\nSí: la marco con ese contorno y te pregunto su altura libre, si es "
                "sector y si el ventilador aspira de ella. Cuando dibujes la red, «Sala de ventiladores» revisa las "
                "piezas y la sala-plenum.\nNo: sigo sin sala.")


def plenum_ends(texts, ends, tol: float = 3000.0):
    """As-built: puntas de conducto con un rótulo de plenum cerca (el conducto descarga en el cuarto).
    ``texts``: [(texto, (x, y))]; ``ends``: [(id del tramo, (x, y))]. Devuelve [(id, texto)] sin repetir tramo."""
    out, seen = [], set()
    for txt, pos in texts:
        if not PLENUM_WORDS.search(txt or ""):
            continue
        best = min(((math.hypot(pos[0] - p[0], pos[1] - p[1]), i) for i, p in ends), default=None)
        if best is not None and best[0] <= tol and best[1] not in seen:
            seen.add(best[1])
            out.append((best[1], " ".join(str(txt).split())))
    return out
