# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente de gimnasios: salas tipo con su aire exterior, equilibrio de cada sala y reglas de trazado. Sin FreeCAD.

**Aire exterior de cada sala** (RITE IT 1.1.4.2.3, IDA 3):

* Método A: 8 l/s por persona (tabla 1.4.2.1). Es un valor para gente en reposo o con poca actividad.
* Método por concentración de CO2: el propio apartado lo admite para locales con mucha actividad metabólica, como
  los locales para el deporte. En IDA 3, 800 ppm sobre el aire exterior. Caudal por persona = CO2 que produce / 800 ppm.
  El CO2 por met (``gimnasio.co2_l_s_met``) y los met de cada sala son HIPÓTESIS, configurables.

Con las personas del proyecto se toma el mayor de los dos caudales por persona. Sin ellas, el mayor de: ocupación del
DB-SI (SI 3, tabla 2.1) por 8 l/s, y personas que entrenan a la vez (m²/persona de la sala tipo, HIPÓTESIS) por el
caudal del CO2. Se dice siempre cuál manda y qué es estimado.

**Locales de servicio** (vestuarios, aseos, duchas, almacenes): extracción mínima de 2 l/s·m² (IT 1.1.4.2.5) y siempre
en depresión respecto a las salas.

**Reglas de trazado** (Juancar, 29-12-2026, aprendidas en un gimnasio real; criterio de proyecto, no norma):

1. Los conductos de ventilación con rejillas van pegados a las paredes y soplan hacia dentro.
2. Los difusores de clima van centrados en la sala.
3. Impulsión y retorno no comparten pared con las rejillas juntas: el aire haría cortocircuito.
4. Los conductos se cruzan las menos veces posible: se elige la versión de bocas del recuperador que menos cruza.
5. Impulsión y retorno equilibrados en cada sala.
6. Sin registro junto a una rejilla: se quita la rejilla y se inspecciona por su hueco (``core/registros.py``).
7. Piezas fabricables: ningún codo que gire la sección del conducto.

Lo que no cumple una regla de trazado sale como REVISAR (decide el técnico); lo que no cumple el RITE, como NO CUMPLE.
Todas las longitudes de geometría, en mm; caudales en m³/h.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .clash import point_in_poly, seg_intersection
from .clima_locales import CaudalLocal
from .data import DEFAULTS
from .usos import REGLAS, SRC_IDA, SRC_OCC, SRC_QPER

SRC_CO2 = "RITE IT 1.1.4.2.3 (método por concentración de CO2, IDA 3: 800 ppm sobre el exterior)"
SRC_SERV = "RITE IT 1.1.4.2.5 (locales de servicio: extracción mínima de 2 l/s·m²)"
SRC_TRAZADO = "criterio de trazado de gimnasios (Juancar, 29-12-2026)"
SRC_HIP = "HIPÓTESIS RedAire (gimnasio.* de la configuración)"
CO2_IDA3_PPM = 800.0
LS_SERVICIO_M2 = 2.0

Pt = Tuple[float, float]
Item = Tuple[str, str, str, str]          # (qué, estado, detalle, fuente), como core/locales.py


@dataclass(frozen=True)
class SalaTipo:
    """Una sala de gimnasio: actividad y ocupación de partida (HIPÓTESIS salvo la densidad del DB-SI)."""
    nombre: str
    met: float = 1.2                     # actividad metabólica supuesta
    m2_persona: float = 0.0              # personas a la vez, para el CO2 (0 = no se estima)
    m2_dbsi: float = 0.0                 # DB-SI, SI 3, tabla 2.1 (0 = sin ocupación propia)
    servicio: bool = False               # extracción de 2 l/s·m² y en depresión
    ventila: bool = True                 # lleva impulsión de aire exterior


_AP, _SIN = (o.m2_persona for o in REGLAS["clima_gimnasio"].ocupaciones)
SALAS: Dict[str, SalaTipo] = {
    "cardio": SalaTipo("Cardio (cintas, elípticas, bicis)", 5.0, 8.0, _AP),
    "funcional": SalaTipo("Funcional o entrenamiento cruzado", 4.5, 15.0, _AP),
    "box": SalaTipo("Boxeo y artes marciales", 5.0, 10.0, _AP),
    "musculacion": SalaTipo("Musculación y peso libre", 3.0, 15.0, _AP),
    "clases": SalaTipo("Clases dirigidas con aparatos o material", 3.0, 10.0, _AP),
    "clases_sin": SalaTipo("Clases dirigidas sin aparatos", 3.0, 10.0, _SIN),
    "suave": SalaTipo("Estiramientos, yoga, pilates, abdominales", 2.5, 10.0, _AP),
    "recepcion": SalaTipo("Recepción, vestíbulo o descanso", 1.2, 10.0, _AP),
    "vestuario": SalaTipo("Vestuario", 2.0, 7.0, 3.0, servicio=True),
    "aseo": SalaTipo("Aseos o duchas", servicio=True, ventila=False),
    "almacen": SalaTipo("Almacén o cuarto de limpieza", servicio=True, ventila=False),
}
SRC_VEST = ("CTE DB-SI, SI 3, tabla 2.1: los vestuarios de gimnasio no tienen fila propia; se toma 3 m²/persona, la de "
            "vestuarios de piscinas públicas, por asimilación (VERIFICAR)")


def nombres() -> List[str]:
    """Nombres visibles de las salas tipo, en el orden del cuadro."""
    return [s.nombre for s in SALAS.values()]


def clave(nombre: str) -> str:
    """Clave de la sala por su nombre visible ("" si no es una sala de gimnasio)."""
    return next((k for k, s in SALAS.items() if s.nombre == nombre or k == nombre), "")


#: palabras de un rótulo (en mayúsculas y sin tildes) → sala tipo; la primera que encaja manda
_ROTULOS = (("vestuario", ("VESTUARIO", "TAQUILLA")), ("aseo", ("ASEO", "DUCHA", "WC", "BANO")),
            ("almacen", ("ALMACEN", "LIMPIEZA")), ("cardio", ("CARDIO",)),
            ("funcional", ("HYBRID", "HIBRID", "FUNCIONAL", "CROSS", "FUNCTIONAL")),
            ("box", ("BOX", "BOXEO", "MARCIAL", "KICK", "TATAMI")),
            ("suave", ("ABDOMINAL", "ESTIRAMIENTO", "YOGA", "PILATES", "STRETCH")),
            ("clases", ("DIRIGIDA", "CICLO", "SPINNING", "CYCLING")),
            ("musculacion", ("MUSCUL", "HAMMER", "PESO", "FUERZA", "PALANCA", "GLUTEO")),
            ("recepcion", ("RECEPCION", "VESTIBULO", "HALL", "RECIBIDOR", "DESCANSO")))


def sala_del_rotulo(texto: str) -> str:
    """Clave de la sala tipo que sugiere el nombre de un local ("" si no dice nada). Es una propuesta para el técnico."""
    from .arq import norm
    pal = norm(texto).split()
    return next((k for k, ws in _ROTULOS if any(p.startswith(w) for p in pal for w in ws)), "")


def _cfg(cfg: Optional[dict]) -> dict:
    """Criterios del gimnasio: los de partida más los de la configuración del proyecto."""
    return {**DEFAULTS["gimnasio"], **((cfg or {}).get("gimnasio") or {})}


def ls_persona_co2(met: float, cfg: Optional[dict] = None) -> float:
    """l/s de aire exterior por persona para no pasar de 800 ppm sobre el exterior con esa actividad."""
    return _cfg(cfg)["co2_l_s_met"] * met / (CO2_IDA3_PPM * 1e-6)


def caudal_sala(tipo: str, area_m2: float, personas: int = 0, carga_m3h: float = 0.0,
                cfg: Optional[dict] = None) -> CaudalLocal:
    """Aire de una sala tipo (ver el docstring del módulo). ``carga_m3h``: caudal por carga térmica, si se da."""
    s = SALAS[clave(tipo)]
    out = CaudalLocal()
    if not s.ventila:
        out.how = f"{s.nombre}: sin impulsión propia; el aire entra de las salas vecinas"
        out.sources.append(SRC_SERV)
        return out
    qa = REGLAS["clima_gimnasio"].ls_persona
    qc = ls_persona_co2(s.met, cfg)
    f = lambda v: f"{v:.1f}".replace(".", ",")      # noqa: E731
    out.sources = [SRC_IDA, SRC_QPER, SRC_CO2, SRC_HIP]
    if personas > 0:
        out.personas, q = int(personas), max(qa, qc)
        ls = personas * q
        out.how = (f"{int(personas)} personas (dato del proyecto) × {f(q)} l/s, el mayor de {f(qa)} (IDA 3, método A) y "
                   f"{f(qc)} (CO2 con {f(s.met)} met supuestos)")
    elif area_m2 > 0:
        n_si = math.ceil(area_m2 / s.m2_dbsi - 1e-9)
        n_ent = math.ceil(area_m2 / s.m2_persona - 1e-9)
        a, b = n_si * qa, n_ent * max(qa, qc)
        ls, out.personas, out.estimada = max(a, b), (n_si if a >= b else n_ent), True
        out.how = (f"ESTIMADO, el mayor de: {n_si} personas del DB-SI ({s.m2_dbsi:g} m²/persona) × {f(qa)} l/s = {f(a)} l/s; "
                   f"{n_ent} entrenando a la vez ({s.m2_persona:g} m²/persona, HIPÓTESIS) × {f(max(qa, qc))} l/s = {f(b)} l/s")
        out.sources.append(SRC_VEST if clave(tipo) == "vestuario" else SRC_OCC)
        out.notes.append("Ocupación estimada: escribe en «Personas» las que entrenan a la vez en esta sala")
    else:
        out.notes.append("Falta el área de la sala o sus personas")
        return out
    out.aire_exterior_m3h = round(ls * 3.6, 1)
    out.q_m3h = max(out.aire_exterior_m3h, carga_m3h)
    if carga_m3h > out.aire_exterior_m3h:
        out.how += f"; manda la carga térmica: {carga_m3h:.0f} m³/h"
    return out


def extraccion_minima(tipo: str, area_m2: float) -> float:
    """m³/h de extracción mínima del local de servicio (0 en las salas)."""
    s = SALAS[clave(tipo)]
    return round(area_m2 * LS_SERVICIO_M2 * 3.6, 1) if s.servicio else 0.0


def extraccion_sala(tipo: str, area_m2: float, impulsion_m3h: float, transferencia_m3h: float = 0.0) -> float:
    """m³/h que debe sacar la sala: lo que se impulsa más lo que entra de otras (``transferencia_m3h`` > 0) o menos lo
    que sale a otras (< 0). En los locales de servicio, además, al menos los 2 l/s·m²."""
    return max(impulsion_m3h + transferencia_m3h, extraccion_minima(tipo, area_m2), 0.0)


def equilibrio(tipo: str, area_m2: float, impulsion: float, extraccion: float, transferencia: float = 0.0,
               cfg: Optional[dict] = None) -> List[Item]:
    """Comprueba el balance de aire de la sala con lo dibujado."""
    s, out = SALAS[clave(tipo)], []
    tol = _cfg(cfg)["equilibrio_rel"]
    entra = impulsion + transferencia
    if entra <= 0 and extraccion <= 0:
        return [("Equilibrio de aire", "PENDIENTE", "sin rejillas de impulsión ni de retorno en la sala", SRC_TRAZADO)]
    txt = (f"entran {entra:.0f} m³/h ({impulsion:.0f} impulsados"
           + (f" y {transferencia:+.0f} de otras salas" if transferencia else "") + f") y salen {extraccion:.0f}")
    if abs(entra - extraccion) <= tol * max(entra, extraccion) + 10.0:      # 10 m³/h: el redondeo del reparto
        out.append(("Equilibrio de aire", "CUMPLE", txt, SRC_TRAZADO))
    else:
        out.append(("Equilibrio de aire", "REVISAR", txt + ": ajusta el retorno o escribe el aire que pasa a otra sala en "
                    "«Transferencia»", SRC_TRAZADO))
    if s.servicio:
        need = extraccion_minima(tipo, area_m2)
        out.append(("Extracción del local de servicio", "CUMPLE" if extraccion >= need - 1 else "NO CUMPLE",
                    f"{extraccion:.0f} m³/h frente a {need:.0f} (2 l/s·m² × {area_m2:.1f} m²)", SRC_SERV))
        if impulsion > 0:
            out.append(("Local en depresión", "CUMPLE" if extraccion > impulsion else "REVISAR",
                        f"extrae {extraccion:.0f} e impulsa {impulsion:.0f} m³/h: la humedad y el olor no deben salir a las "
                        "salas", SRC_TRAZADO))
    return out


# ------------------------------------------------------------------ trazado
@dataclass
class Tramo:
    """Tramo recto de conducto ya calculado."""
    red: str
    circuito: str                 # impulsion | retorno | extraccion | admision | expulsion
    clima: bool                   # sale de un fancoil o unidad de clima (si no, ventilación)
    p: Tuple[float, float, float]
    q: Tuple[float, float, float]
    ancho: float = 0.0            # en planta
    alto: float = 0.0

    @property
    def horizontal(self) -> bool:
        return math.dist(self.p[:2], self.q[:2]) > 50.0


@dataclass
class Boca:
    """Rejilla o difusor ya colocado."""
    id: str
    red: str
    circuito: str
    clima: bool
    xyz: Tuple[float, float, float]
    q: float = 0.0
    dir: Tuple[float, float, float] = (0.0, 0.0, -1.0)     # hacia dónde mira


def _dist_seg(p: Pt, a: Pt, b: Pt) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n)) if n else 0.0
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _lados(poly: Sequence[Pt]):
    n = len(poly)
    return [(poly[i], poly[(i + 1) % n]) for i in range(n) if math.dist(poly[i], poly[(i + 1) % n]) > 1.0]


def pared(p: Pt, poly: Sequence[Pt]) -> Tuple[int, float]:
    """(índice, distancia en mm) de la pared más próxima al punto."""
    return min(((i, _dist_seg(p, a, b)) for i, (a, b) in enumerate(_lados(poly))), key=lambda t: t[1])


def _hueco_pared(t: Tramo, poly: Sequence[Pt]) -> Optional[float]:
    """Hueco (mm) entre la cara del tramo y la pared paralela más próxima; None si no hay pared paralela."""
    d = (t.q[0] - t.p[0], t.q[1] - t.p[1])
    n = math.hypot(*d)
    m = ((t.p[0] + t.q[0]) / 2, (t.p[1] + t.q[1]) / 2)
    out = [_dist_seg(m, a, b) for a, b in _lados(poly)
           if abs(d[0] * (b[1] - a[1]) - d[1] * (b[0] - a[0])) < 0.1 * n * math.dist(a, b)]
    return max(0.0, min(out) - t.ancho / 2) if out else None


def _libre(p: Pt, d: Pt, poly: Sequence[Pt]) -> float:
    """Distancia (mm) desde p hasta el contorno en la dirección d (inf si no lo corta)."""
    far = (p[0] + d[0] * 1e6, p[1] + d[1] * 1e6)
    hits = [math.dist(p, x) for x in (seg_intersection(p, far, a, b) for a, b in _lados(poly)) if x]
    return min(hits, default=math.inf)


def _lleva_rejillas(t: Tramo, bocas: Sequence[Boca]) -> bool:
    return any(b.red == t.red and _dist_seg(b.xyz[:2], t.p[:2], t.q[:2]) <= t.ancho / 2 + 500.0 for b in bocas)


def trazado(poly: Sequence[Pt], tramos: Sequence[Tramo], bocas: Sequence[Boca], cfg: Optional[dict] = None) -> List[Item]:
    """Reglas 1, 2 y 3 en una sala (contorno en mm): conductos a la pared, rejillas hacia dentro, clima centrado y sin
    cortocircuito. ``tramos`` y ``bocas``: los de toda la planta; aquí se quedan los de la sala."""
    c, out = _cfg(cfg), []
    m = lambda v: f"{v / 1000:.2f}".replace(".", ",")      # noqa: E731
    dentro = [b for b in bocas if point_in_poly(b.xyz[:2], poly)]
    vent = [b for b in dentro if not b.clima]
    clima = [b for b in dentro if b.clima and b.circuito == "impulsion"]
    mios = [t for t in tramos if t.horizontal and not t.clima and math.dist(t.p[:2], t.q[:2]) >= 1000.0
            and point_in_poly(((t.p[0] + t.q[0]) / 2, (t.p[1] + t.q[1]) / 2), poly) and _lleva_rejillas(t, vent)]
    if mios:
        peor = max(((_hueco_pared(t, poly), t) for t in mios), key=lambda x: math.inf if x[0] is None else x[0])
        g = peor[0]
        ok = g is not None and g <= c["pared_max_m"] * 1000.0
        out.append(("Conductos de ventilación pegados a la pared", "CUMPLE" if ok else "REVISAR",
                    (f"el más separado ({peor[1].red}) queda a {m(g)} m" if g is not None else
                     f"{peor[1].red}: ninguna pared paralela") + f"; criterio, {m(c['pared_max_m'] * 1000)} m", SRC_TRAZADO))
    lat = [b for b in vent if abs(b.dir[2]) < 0.5]
    if lat:
        mal = [b.id for b in lat if _libre(b.xyz[:2], b.dir[:2], poly) < _libre(b.xyz[:2], (-b.dir[0], -b.dir[1]), poly)]
        out.append(("Rejillas hacia el interior", "REVISAR" if mal else "CUMPLE",
                    ("miran a la pared más próxima: " + ", ".join(mal)) if mal else
                    f"{len(lat)} rejilla(s) miran al lado largo de la sala", SRC_TRAZADO))
    imp = [b for b in vent if b.circuito == "impulsion"]
    ret = [b for b in vent if b.circuito in ("retorno", "extraccion")]
    if imp and ret:
        juntas = [(math.dist(a.xyz[:2], b.xyz[:2]), a.id, b.id) for a in imp for b in ret
                  if pared(a.xyz[:2], poly)[0] == pared(b.xyz[:2], poly)[0]]
        d, a, b = min(juntas, default=(math.inf, "", ""))
        ok = d >= c["cortocircuito_m"] * 1000.0
        out.append(("Sin cortocircuito entre impulsión y retorno", "CUMPLE" if ok else "REVISAR",
                    "en paredes distintas" if d == math.inf else
                    f"{a} y {b} están en la misma pared a {m(d)} m; criterio, {m(c['cortocircuito_m'] * 1000)} m", SRC_TRAZADO))
    if clima:
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        W, H = max(xs) - min(xs), max(ys) - min(ys)
        cx = sum(b.xyz[0] for b in clima) / len(clima) - (max(xs) + min(xs)) / 2
        cy = sum(b.xyz[1] for b in clima) / len(clima) - (max(ys) + min(ys)) / 2
        ok = abs(cx) <= c["clima_centro_rel"] * W and abs(cy) <= c["clima_centro_rel"] * H
        out.append(("Clima centrado en la sala", "CUMPLE" if ok else "REVISAR",
                    f"el centro de los difusores se desvía {m(math.hypot(cx, cy))} m del de la sala", SRC_TRAZADO))
        if vent:
            d, a, b = min((math.dist(a.xyz[:2], b.xyz[:2]), a.id, b.id) for a in vent for b in clima)
            out.append(("Rejillas lejos de los difusores de clima", "CUMPLE" if d >= c["boca_clima_m"] * 1000 else "REVISAR",
                        f"{a} y {b} a {m(d)} m; criterio, {m(c['boca_clima_m'] * 1000)} m", SRC_TRAZADO))
    return out


@dataclass
class Cruce:
    """Dos conductos de redes distintas que se cruzan en planta."""
    a: str
    b: str
    xy: Pt
    hueco: float                  # mm libres en vertical entre los dos (negativo: se tocan)

    @property
    def choque(self) -> bool:
        return self.hueco < 0

    @property
    def texto(self) -> str:
        return (f"{self.a} con {self.b} en ({self.xy[0] / 1000:.2f}; {self.xy[1] / 1000:.2f}) m: "
                + (f"se tocan, faltan {-self.hueco:.0f} mm" if self.choque else f"pasan con {self.hueco:.0f} mm libres"))


def cruces(tramos: Sequence[Tramo]) -> List[Cruce]:
    """Cruces en planta entre conductos horizontales de redes distintas, con el hueco vertical en el punto de cruce."""
    H, out = [t for t in tramos if t.horizontal], []

    def z(t, x):
        k = math.dist(t.p[:2], x) / math.dist(t.p[:2], t.q[:2])
        return t.p[2] + (t.q[2] - t.p[2]) * k
    for i, a in enumerate(H):
        for b in H[i + 1:]:
            if a.red == b.red:
                continue
            x = seg_intersection(a.p[:2], a.q[:2], b.p[:2], b.q[:2])
            if not x:
                continue
            out.append(Cruce(a.red, b.red, (x[0], x[1]), abs(z(a, x) - z(b, x)) - (a.alto + b.alto) / 2))
    return out


# ------------------------------------------------------------------ bocas del recuperador
@dataclass
class OpcionBocas:
    """Una versión del recuperador (LH, RH…) con los cruces que obliga a hacer."""
    version: str
    cruces: int
    pares: List[Tuple[str, str]] = field(default_factory=list)
    largo_m: float = 0.0


def elegir_bocas(layouts: Dict[str, dict], size_mm, connection, origin, angle_deg: float, destinos: Dict[str, Pt],
                 offset_mm: Optional[float] = None) -> List[OpcionBocas]:
    """Versiones del recuperador ordenadas de menos a más cruces. ``destinos``: circuito → punto en planta al que va
    cada red (el centro de sus rejillas). Une en recta cada boca con su destino y cuenta los cruces: sirve para elegir
    la versión antes de trazar, no sustituye al trazado."""
    from .recovery_geom import ports
    out = []
    for v, lay in layouts.items():
        pt = ports(size_mm, connection, origin, angle_deg, lay, offset_mm)
        L = [(k, pt[k].tip[:2], destinos[k]) for k in pt if k in destinos]
        pares = [(a[0], b[0]) for i, a in enumerate(L) for b in L[i + 1:] if seg_intersection(a[1], a[2], b[1], b[2])]
        out.append(OpcionBocas(v, len(pares), pares, sum(math.dist(a, b) for _, a, b in L) / 1000.0))
    return sorted(out, key=lambda o: (o.cruces, o.largo_m))


def codos_girados(plan3d, res) -> List[Tuple[str, str]]:
    """[(nudo, tramo)] de los codos rectangulares cuya salida no coincide con la sección del tramo siguiente (el ancho
    quedaría en el alto): esa pieza no se puede fabricar. Pasa al encadenar una subida entre dos direcciones en
    ángulo; se arregla con un tramo inclinado o girando antes de subir."""
    from .geom3d import _dot, _rotate
    out = []
    for f in plan3d.fittings:
        s = f.section_in
        if f.kind != "codo" or f.axis is None or s is None or s.shape != "rectangular" or abs(s.a - s.b) < 1.0:
            continue
        nxt = [sid for sid, g in res.segments.items() if g.n_from == f.node and sid in plan3d.segments]
        if len(nxt) != 1:
            continue
        x = _rotate(f.frame_in[0], f.axis, math.radians(f.angle_deg))
        if abs(_dot(x, plan3d.segments[nxt[0]].frame[0])) < 0.7:
            out.append((f.node, nxt[0]))
    return out
