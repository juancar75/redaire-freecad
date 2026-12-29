# SPDX-License-Identifier: GPL-3.0-or-later
"""Registros de inspección y limpieza (paneles de acceso) según UNE-EN 12097:2007.

Referencias (UNE-EN 12097:2007, versión española de EN 12097:2006; se citan apartado y página):

* **4.1** (pág. 6): la documentación de diseño indica el emplazamiento, tamaño y tipo de todos los
  componentes de acceso.
* **4.2.3.2, tabla 1** (págs. 7-8): conducto circular rígido, abertura oval o rectangular A × B
  (A según el eje del conducto, figura 2) por diámetro D.
* **4.2.3.3** (pág. 8): el flexible se retira para limpiarlo; si se limpia in situ, acceso rígido.
* **4.2.3.4, tabla 2** (pág. 9): conducto rectangular, A × B por la anchura S del lado donde va el
  panel (figura 3).
* **4.3** (pág. 10): acceso por ambos lados de compuertas de regulación y cortafuegos, baterías,
  filtros, recuperadores, atenuadores... (o que el componente se pueda desmontar).
* **4.4** (pág. 10): ninguna parte de la red con más de un cambio de sección, más de un cambio de
  dirección de más de 45° o más de 7,5 m de conducto desde un panel; NOTA: arriba y abajo de los
  montantes; flexible: acceso rígido como mínimo cada 6 m.
* **4.5** (pág. 10): tornillos de 13 mm como máximo y nada puntiagudo a menos de 1 m de terminales
  y registros (remaches).

Criterios propios (no los fija la norma; marcados «criterio»):

* Colocación voraz aguas abajo desde el equipo: hay registro a la salida del equipo (4.3,
  recuperadores) y se pone otro en cuanto se pasaría de un límite de 4.4. Contando solo hacia
  aguas abajo queda del lado seguro (puede sobrar alguno).
* El registro se pone a ``OFFSET_M`` de la pieza (o de la compuerta), en el tramo.
* En rectangular el panel va en la cara inferior (S = ancho, accesible desde el falso techo,
  anexo A) y pasa a la lateral (S = alto) si B no cabe con ``MARGIN_MM`` a cada lado.
* Oval: se trata como rectangular con S = ancho (cara plana).
* Terminales (rejillas, difusores, tomas): cuentan como abertura de acceso, porque se desmontan y por
  su boca se limpia (4.2.1, p. 6: un componente desmontable vale como abertura si cumple los
  requisitos). Por eso, tras colocar los registros, se quitan los de 4.4 que sobran: los de un tramo
  al que ya se llega desde otro registro o desde una rejilla sin pasar de los límites de 4.4 en
  ningún sentido (camino único en el árbol). Los de 4.3 (equipo y componentes) y los de montante se
  quedan siempre. ``TERMINAL_ACCESS`` = False vuelve al criterio anterior (terminales no cuentan).
* Montantes (tramo vertical de más de ``RISER_MIN_M``): registro abajo y arriba (NOTA de 4.4).
"""
import math
from dataclasses import dataclass
from typing import Dict, List, Optional

NORMA = "UNE-EN 12097:2007"
MAX_M = 7.5            # 4.4 c)
MAX_CHANGES = 1        # 4.4 a)
MAX_TURNS = 1          # 4.4 b)
TURN_DEG = 45.0        # 4.4 b)
FLEX_MAX_M = 6.0       # 4.4, flexibles
OFFSET_M = 0.30        # criterio: distancia del registro a la pieza
MARGIN_MM = 25.0       # criterio: marco del panel a cada lado
RISER_MIN_M = 2.0      # criterio
TERMINAL_ACCESS = True # 4.2.1: el terminal desmontable vale como abertura (criterio de Juancar)
SAMPLE_M = 0.25        # paso para comprobar que todo el conducto queda a alcance de una abertura

# tabla 1 (pág. 8): (D desde, D hasta incluido) -> A x B. 100 ≤ D < 200 es abierto por arriba.
TABLE1 = ((100.0, 199.999, (180, 80)), (200.0, 315.0, (200, 100)), (315.001, 500.0, (300, 200)),
          (500.001, 1e9, (400, 300)))
# tabla 2 (pág. 9): S ≤ 200, 200 < S ≤ 500, 500 < S
TABLE2 = ((200.0, (300, 100)), (500.0, (400, 200)), (1e9, (500, 400)))


@dataclass
class Registro:
    id: str
    seg: str
    pos_m: float                 # desde el inicio (aguas arriba) del tramo
    reason: str                  # motivo con apartado de la norma
    a: Optional[float] = None    # mm, según el eje del conducto
    b: Optional[float] = None    # mm, transversal
    face: str = ""               # "inferior" | "lateral" | "circular"
    duct: str = ""               # medida del conducto
    insulated: bool = False      # 4.2.1: el panel mantiene el aislamiento
    note: str = ""

    @property
    def size(self) -> str:
        return f"{self.a:.0f}x{self.b:.0f}" if self.a else "PENDIENTE"


def size_for(section) -> tuple:
    """(A, B, cara, nota) mínimos del panel para una sección (tablas 1 y 2)."""
    if section is None:
        return None, None, "", "sin sección"
    if section.shape == "circular":
        d = section.a
        for lo, hi, ab in TABLE1:
            if lo <= d <= hi:
                return float(ab[0]), float(ab[1]), "circular", f"{NORMA} tabla 1 (pág. 8)"
        return None, None, "circular", (f"Ø{d:.0f} < 100 mm: fuera de la tabla 1 ({NORMA} pág. 8); "
                                        "pieza desmontable o tramo que se retire (4.2.1)")
    faces = [("inferior", section.a), ("lateral", section.b)]
    if section.shape == "oval":
        faces = [("inferior", section.a)]
    for face, s in faces:
        for smax, ab in TABLE2:
            if s <= smax:
                break
        if ab[1] + 2 * MARGIN_MM <= s + 1e-6:
            return float(ab[0]), float(ab[1]), face, f"{NORMA} tabla 2 (pág. 9), S = {s:.0f} mm"
    s = max(section.a, section.b)
    return None, None, "", (f"ningún lado admite el panel de la tabla 2 ({NORMA} pág. 9) con marco: "
                            f"S máx. {s:.0f} mm; pieza desmontable (4.2.1) o VERIFICAR")


def _unit(p, q):
    d = [q[i] - p[i] for i in range(3)]
    n = math.sqrt(sum(x * x for x in d)) or 1.0
    return [x / n for x in d]


def _angle(u, v) -> float:
    c = max(-1.0, min(1.0, sum(u[i] * v[i] for i in range(3))))
    return math.degrees(math.acos(c))


def _same(s1, s2) -> bool:
    if s1 is None or s2 is None:
        return True
    return s1.shape == s2.shape and abs(s1.a - s2.a) < 1 and abs((s1.b or 0) - (s2.b or 0)) < 1


def place(net, res, components: Optional[Dict[str, str]] = None, equipment_outlet: bool = True,
          clear_m: float = 0.0) -> tuple:
    """Registros de la red calculada ``res``. ``components``: {nudo: descripción} de compuertas y
    pérdidas fijas en línea (4.3). ``equipment_outlet``: registro a la salida del equipo (lectura RedAire del 4.3;
    no con fancoil: batería y filtro se registran por el propio aparato, regla de Juancar «solo normas»).
    ``clear_m``: sin registro a menos de esa distancia por el conducto de una rejilla o difusor (se quita la rejilla y
    se inspecciona por su hueco), si no hay una compuerta u otro componente por medio; 0 = no se aplica.
    Devuelve (registros, avisos)."""
    segs = {sid: s for sid, s in res.segments.items() if s.section is not None}
    out: List[Registro] = []
    warn: List[str] = []
    if not segs:
        return out, warn
    pos = {nid: n.xyz for nid, n in net.nodes.items()}
    children: Dict[str, List[str]] = {}
    ends = set()
    for sid, s in segs.items():
        children.setdefault(s.n_from, []).append(sid)
        ends.add(s.n_to)
    roots = [s for s in segs.values() if s.n_from not in ends]
    comps = components or {}
    flex = lambda s: (s.material or "") == "flexible"

    def add(s, at, reason):
        L = s.length or math.dist(pos[s.n_from], pos[s.n_to]) / 1000.0
        at = max(0.0, min(L, at))
        for r in out:                              # no repetir en el mismo sitio
            if r.seg == s.id and abs(r.pos_m - at) < 0.5:
                if reason not in r.reason:
                    r.reason += "; " + reason
                return
        a, b, face, note = size_for(s.section)
        r = Registro(f"RG{len(out) + 1}", s.id, round(at, 2), reason, a, b, face,
                     s.section.label() if hasattr(s.section, "label") else "",
                     (s.insulation_mm or 0) > 0, note)
        out.append(r)
        if a is None:
            warn.append(f"AVISO registro {r.id} en {s.id}: {note}")

    def walk(sid, parent, dist, chg, turn, fdist):
        s = segs[sid]
        L = s.length or math.dist(pos[s.n_from], pos[s.n_to]) / 1000.0
        reset_at = None
        if parent is not None:
            p = segs[parent]
            if not _same(p.section, s.section):
                chg += 1
            if _angle(_unit(pos[p.n_from], pos[p.n_to]), _unit(pos[s.n_from], pos[s.n_to])) > TURN_DEG:
                turn += 1
            if s.n_from in comps:                       # 4.3: después del componente
                if not flex(s):
                    reset_at = OFFSET_M
                    add(s, min(OFFSET_M, L / 2), f"aguas abajo de {comps[s.n_from]} (4.3)")
            elif chg > MAX_CHANGES or turn > MAX_TURNS:
                if not flex(s):
                    why = "cambio de sección" if chg > MAX_CHANGES else "cambio de dirección > 45°"
                    reset_at = min(OFFSET_M, L / 2)
                    add(s, reset_at, f"segundo {why} desde el registro anterior (4.4)")
        elif equipment_outlet:
            reset_at = min(OFFSET_M, L / 2)
            add(s, reset_at, "salida del equipo (4.3)")
        if reset_at is not None:
            dist, chg, turn = -reset_at, 0, 0
        if flex(s):
            fdist += L
            if fdist > FLEX_MAX_M:
                warn.append(f"AVISO {s.id}: más de {FLEX_MAX_M:g} m de flexible sin acceso rígido ({NORMA} 4.4)")
        else:
            fdist = 0.0
            # 4.4 c): cada 7,5 m
            while dist + L > MAX_M + 1e-6:
                at = MAX_M - dist
                add(s, at, f"{MAX_M:g}".replace(".", ",") + " m de conducto desde el registro anterior (4.4 c)")
                dist, chg, turn = -at, 0, 0
            # NOTA 4.4: montantes
            d = _unit(pos[s.n_from], pos[s.n_to])
            if abs(d[2]) > 0.9 and L >= RISER_MIN_M:
                add(s, min(OFFSET_M, L / 2), "pie/cabeza de montante (4.4 NOTA)")
                add(s, L - min(OFFSET_M, L / 2), "pie/cabeza de montante (4.4 NOTA)")
        dist += L
        kids = children.get(s.n_to, [])
        if s.n_to in comps and kids and not flex(s):   # 4.3: antes del componente
            add(s, L - min(OFFSET_M, L / 2), f"aguas arriba de {comps[s.n_to]} (4.3)")
        for k in kids:
            walk(k, sid, dist, chg, turn, fdist)

    for r in roots:
        walk(r.id, None, 0.0, 0, 0, 0.0)
    if TERMINAL_ACCESS:
        out = _prune(out, segs, pos, [t.node for t in res.terminals.values()], flex)
    if clear_m > 0:
        out = _clear_of_grilles(out, segs, pos, {t.node for t in res.terminals.values()}, set(comps), flex, clear_m)
    if TERMINAL_ACCESS or clear_m > 0:
        for k, r in enumerate(out, 1):
            r.id = f"RG{k}"
    return out, warn


def _clear_of_grilles(regs, segs, pos, term_nodes, comps, flex, clear_m):
    """Quita los registros con una rejilla desmontable a ``clear_m`` o menos por el conducto, sin componentes (se
    inspeccionan por sus dos lados, 4.3) ni flexibles por medio. Criterio de Juancar, gimnasios, 29-12-2026."""
    at: Dict[str, List[str]] = {}
    for sid, s in segs.items():
        at.setdefault(s.n_from, []).append(sid)
        at.setdefault(s.n_to, []).append(sid)
    largo = {sid: s.length or math.dist(pos[s.n_from], pos[s.n_to]) / 1000.0 for sid, s in segs.items()}

    def cerca(r) -> bool:
        s = segs[r.seg]
        cola, vistos = [(s.n_from, r.pos_m), (s.n_to, largo[r.seg] - r.pos_m)], {r.seg}
        while cola:
            n, d = cola.pop()
            if d > clear_m + 1e-6:
                continue
            if n in term_nodes:
                return True
            if n in comps:
                continue
            for k in at.get(n, []):
                if k not in vistos and not flex(segs[k]):
                    vistos.add(k)
                    cola.append((segs[k].n_to if segs[k].n_from == n else segs[k].n_from, d + largo[k]))
        return False
    return [r for r in regs if not cerca(r)]


def _prune(regs, segs, pos, term_nodes, flex):
    """Quita los registros de 4.4 que sobran contando los terminales como abertura (4.2.1)."""
    parent = {}
    into = {s.n_to: sid for sid, s in segs.items()}
    for sid, s in segs.items():
        parent[sid] = into.get(s.n_from)
    L = {sid: (s.length or math.dist(pos[s.n_from], pos[s.n_to]) / 1000.0) for sid, s in segs.items()}
    u = {sid: _unit(pos[s.n_from], pos[s.n_to]) for sid, s in segs.items()}

    def up(sid):
        ch = []
        while sid is not None:
            ch.append(sid)
            sid = parent.get(sid)
        return ch

    ups = {sid: up(sid) for sid in segs}

    def joint(a, b):
        """(cambio de sección, giro > 45°) al pasar del tramo a a su padre b (o entre hermanos)."""
        return (0 if _same(segs[a].section, segs[b].section) else 1,
                1 if _angle(u[a], u[b]) > TURN_DEG else 0)

    def path(a, ta, b, tb):
        """(m, cambios de sección, giros) entre dos puntos del árbol (camino único)."""
        if a == b:
            return abs(ta - tb), 0, 0
        ua, ub = ups[a], ups[b]
        if b in ua:                                   # b aguas arriba de a
            return _chain(ua[:ua.index(b) + 1], ta, L[b] - tb)
        if a in ub:
            return _chain(ub[:ub.index(a) + 1], tb, L[a] - ta)
        common = next(x for x in ua if x in ub) if set(ua) & set(ub) else None
        ca = ua[:ua.index(common)] if common else ua
        cb = ub[:ub.index(common)] if common else ub
        d1, c1, g1 = _chain(ca, ta, None)
        d2, c2, g2 = _chain(cb, tb, None)
        x, y = ca[-1], cb[-1]                          # hermanos que salen del mismo nudo
        cc = 0 if _same(segs[x].section, segs[y].section) else 1
        gg = 1 if _angle([-c for c in u[x]], u[y]) > TURN_DEG else 0
        return d1 + d2, c1 + c2 + cc, g1 + g2 + gg

    def _chain(ch, t0, t_last):
        """Recorre ch[0] (desde t0 hacia su inicio), los intermedios enteros y ch[-1] desde su final
        hasta t_last (None: ch[-1] también hasta su inicio)."""
        if len(ch) == 1:
            return (t0 if t_last is None else abs(t0 - (L[ch[0]] - t_last))), 0, 0
        d = t0
        c = g = 0
        for k in range(1, len(ch)):
            dc, dg = joint(ch[k - 1], ch[k])
            c, g = c + dc, g + dg
            if k < len(ch) - 1 or t_last is None:
                d += L[ch[k]]
            else:
                d += t_last
        return d, c, g

    def ok(d, c, g):
        return d <= MAX_M + 1e-6 and c <= MAX_CHANGES and g <= MAX_TURNS

    terms = [(into[n], L[into[n]]) for n in term_nodes if n in into]
    samples = []
    for sid in segs:
        if flex(segs[sid]):
            continue
        n = max(1, int(L[sid] / SAMPLE_M))
        samples += [(sid, L[sid] * k / n) for k in range(n + 1)]

    def covered(openings):
        return all(any(ok(*path(sid, t, o[0], o[1])) for o in openings) for sid, t in samples)

    prunable = lambda r: all("(4.4)" in p or "(4.4 c)" in p for p in r.reason.split("; "))
    keep = list(regs)
    for r in reversed(regs):
        if not prunable(r):
            continue
        trial = [x for x in keep if x is not r]
        if covered([(x.seg, x.pos_m) for x in trial] + terms):
            keep = trial
    return keep



def components_of(net) -> Dict[str, str]:
    """{nudo: descripción} de las pérdidas en línea (compuertas, baterías, filtros...) de la red."""
    out = {}
    for e in getattr(net, "extra_losses", {}).values():
        out[e.node] = e.kind if e.kind != "genérica" else (e.name if e.name and e.name != e.id else "componente en línea")
    return out
