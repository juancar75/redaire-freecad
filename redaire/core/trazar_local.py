# SPDX-License-Identifier: GPL-3.0-or-later
"""Trazar un local cuando el técnico lo dice: «impulsión por la pared de Musculación, retorno por la fachada».

Juancar (2026-12-30): el técnico dice, local por local, por dónde va cada cosa y RedAire dibuja los conductos y pone las
rejillas; él no pinta nada. **La ventilación va por el perímetro** (impulsión y retorno pegados a las paredes, soplando
hacia dentro) y **la climatización, del centro del local hacia las paredes**. Los conductos se cruzan lo menos posible.

Este módulo da una PROPUESTA de ejes y rejillas (``Trazado``); el cálculo de siempre pone después las medidas. Lo que el
técnico no ha dicho se resuelve con las reglas y queda escrito en ``supuestos``; lo que no se puede decidir (dos paredes
que valen, ninguna pared con ese nombre) lanza :class:`Duda` con las opciones, para preguntarlo.

- **Paredes** (:func:`paredes`): cada lado del contorno con lo que tiene al otro lado (los locales vecinos), su lado del
  plano (norte = arriba del plano) y su largo. :func:`buscar_pared` entiende «Musculación», «fachada», «norte», «3»…
  «Fachada» es la pared sin ningún local dibujado al otro lado: si faltan locales por dibujar, puede no serlo.
- **Ventilación** (:func:`ventilacion`): de la boca de la máquina al perímetro, por el perímetro hasta la pared pedida y
  a lo largo de ella, con las rejillas a distancias iguales. Prueba los recorridos posibles de las dos redes a la vez y
  se queda con el que menos se cruza y, a igualdad, el más corto.
- **Clima** (:func:`clima`): un tronco por el eje largo del local, con rejillas a los dos lados, al tresbolillo.

Caudal por rejilla, velocidad y holguras: HIPÓTESIS configurables (``gimnasio.*`` de la configuración).
Geometría en mm, en planta con la cota aparte; caudales en m³/h. Sin FreeCAD.
"""
from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .clash import point_in_poly, seg_intersection
from .data import DEFAULTS
from .grille_layout import stations

Pt = Tuple[float, float]
P3 = Tuple[float, float, float]

MURO_MAX = 1500.0           # mm: hasta esta distancia al otro lado de la pared se busca el local vecino
MIN_LADO = 300.0            # mm: un lado más corto (un pilar, un quiebro) no se ofrece como pared
COLA = 700.0                # mm de conducto pasada la última rejilla, hasta la tapa
RECTO = 300.0               # mm rectos antes y después de un cambio de cota
UN_LADO = 0.4               # si el conducto entra antes de esta parte de la pared, sigue solo hacia el lado largo, sin te
ENTRE = 600.0               # mm como mínimo entre un giro o una te y la rejilla siguiente
LADOS = {"norte": (0, 1), "sur": (0, -1), "este": (1, 0), "oeste": (-1, 0)}
SINONIMOS = {"arriba": "norte", "abajo": "sur", "derecha": "este", "izquierda": "oeste"}
VENTANA = ("ventana", "ventanas", "cristalera", "escaparate")
FACHADA = ("fachada", "calle", "exterior", "fuera")
OPUESTO = {"norte": "sur", "sur": "norte", "este": "oeste", "oeste": "este"}
NOMBRE = {"impulsion": "Impulsión", "retorno": "Retorno"}
VACIAS = {"la", "el", "los", "las", "de", "del", "por", "en", "a", "al", "pared", "lado", "muro", "con", "que", "da", "y",
          "junto", "pegado", "pegada"}


class Duda(ValueError):
    """Falta un dato o hay más de una respuesta: el texto es la pregunta para el técnico."""


@dataclass(frozen=True)
class Pared:
    """Un lado del contorno, de ``a`` a ``b`` con el local a la izquierda (contorno en sentido antihorario)."""
    n: int                            # número para nombrarla (1, 2…), en el orden del contorno
    a: Pt
    b: Pt
    lado: str                         # norte, sur, este u oeste del plano
    vecinos: Tuple[str, ...] = ()     # locales al otro lado
    ventanas: float = 0.0             # mm de ventana o carpintería, si se han leído del plano

    @property
    def largo(self) -> float:
        return math.dist(self.a, self.b)

    @property
    def dentro(self) -> Pt:
        """Normal que mira al interior del local."""
        return (-(self.b[1] - self.a[1]) / self.largo, (self.b[0] - self.a[0]) / self.largo)

    @property
    def texto(self) -> str:
        """Cómo se le enseña al técnico."""
        q = f"con {' y '.join(self.vecinos)}" if self.vecinos else "sin local al otro lado (¿fachada?)"
        v = f", {self.ventanas / 1000:.1f} m de ventana o carpintería" if self.ventanas else ""
        return f"{self.n}: lado {self.lado}, {self.largo / 1000:.1f} m, {q}{v}".replace(".", ",")


@dataclass
class Rejilla:
    """Rejilla propuesta: ``eje`` en el conducto, ``boca`` donde queda la rejilla, ``hacia`` dónde sopla."""
    circuito: str
    eje: P3
    boca: P3
    hacia: Pt
    q: float
    clima: bool = False


@dataclass
class Trazado:
    """Propuesta de un local: tramos de eje por circuito, rejillas, lo supuesto y lo que conviene mirar."""
    tramos: List[Tuple[str, P3, P3, bool]] = field(default_factory=list)      # (circuito, de, a, clima)
    rejillas: List[Rejilla] = field(default_factory=list)
    supuestos: List[str] = field(default_factory=list)
    avisos: List[str] = field(default_factory=list)
    cruces: int = 0

    def suma(self, otro: "Trazado") -> None:
        """Añade otro trazado (el clima al de ventilación)."""
        for k in ("tramos", "rejillas", "supuestos", "avisos"):
            getattr(self, k).extend(getattr(otro, k))


def _cfg(cfg: Optional[dict]) -> dict:
    return {**DEFAULTS["gimnasio"], **((cfg or {}).get("gimnasio") or {})}


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFD", str(t or "").lower())
    return "".join(c if c.isalnum() else " " for c in t if unicodedata.category(c) != "Mn").strip()


# ------------------------------------------------------------------ contorno y paredes
def contorno(poly: Sequence[Pt]) -> List[Pt]:
    """Contorno en sentido antihorario, sin puntos repetidos ni alineados."""
    p = [(float(q[0]), float(q[1])) for q in poly]
    p = [q for i, q in enumerate(p) if math.dist(q, p[i - 1]) > 1.0]
    out = []
    for i, q in enumerate(p):
        a, b = p[i - 1], p[(i + 1) % len(p)]
        cr = (q[0] - a[0]) * (b[1] - q[1]) - (q[1] - a[1]) * (b[0] - q[0])
        if abs(cr) > 0.005 * math.dist(a, q) * math.dist(q, b):
            out.append(q)
    if len(out) < 3:
        raise Duda("El contorno del local no es una superficie: dibújalo otra vez.")
    area = sum(out[i - 1][0] * q[1] - q[0] * out[i - 1][1] for i, q in enumerate(out))
    return out if area > 0 else out[::-1]


def _lado(n: Pt) -> str:
    """Lado del plano al que mira la normal exterior."""
    return max(LADOS, key=lambda k: LADOS[k][0] * n[0] + LADOS[k][1] * n[1])


def paredes(poly: Sequence[Pt], otros: Optional[Dict[str, Sequence[Pt]]] = None,
            ventanas: Sequence[Tuple[Pt, Pt]] = ()) -> List[Pared]:
    """Paredes del local. ``otros``: {nombre: contorno} de los demás locales de la planta; ``ventanas``: trozos de pared que lo
    son (``plano_locales.ventanas_en``)."""
    p, out = contorno(poly), []
    for i, a in enumerate(p):
        b = p[(i + 1) % len(p)]
        L = math.dist(a, b)
        if L < MIN_LADO:
            continue
        ext = ((b[1] - a[1]) / L, -(b[0] - a[0]) / L)
        cuenta: Dict[str, int] = {}
        for k in range(1, 20):
            m = (a[0] + (b[0] - a[0]) * k / 20, a[1] + (b[1] - a[1]) * k / 20)
            for d in range(50, int(MURO_MAX) + 1, 50):
                n = next((n for n, q in (otros or {}).items()
                          if point_in_poly((m[0] + ext[0] * d, m[1] + ext[1] * d), q)), None)
                if n:
                    cuenta[n] = cuenta.get(n, 0) + 1
                    break
        vec = tuple(sorted((n for n, c in cuenta.items() if c >= 2), key=lambda n: -cuenta[n]))
        vent = sum(math.dist(*v) for v in ventanas if all(abs((q[0] - a[0]) * ext[0] + (q[1] - a[1]) * ext[1]) < 700.0
                                                          and math.dist(a, q) + math.dist(q, b) < L + 1000.0 for q in v))
        out.append(Pared(len(out) + 1, a, b, _lado(ext), vec, min(vent, L)))
    return out


def _opciones(ps: Sequence[Pared]) -> str:
    return "; ".join(p.texto for p in ps)


def buscar_pared(texto: str, ps: Sequence[Pared], enfrente: Optional[Pared] = None) -> Pared:
    """La pared que nombra el técnico: por el local vecino, «fachada», el lado del plano o su número. Con varios trozos
    del mismo lado, el más largo. ``enfrente``: la pared de la otra red; si valen dos lados, se toma el que la mira. Lanza
    :class:`Duda` si no hay ninguna o si valen dos lados distintos."""
    pal = [SINONIMOS.get(w, w) for w in _norm(texto).split() if w not in VACIAS]
    if not pal:
        raise Duda(f"¿Qué pared? Hay estas: {_opciones(ps)}.")
    if len(pal) == 1 and pal[0].isdigit():
        c = [p for p in ps if p.n == int(pal[0])]
    else:
        lados, fach = [w for w in pal if w in LADOS], any(w in FACHADA for w in pal)
        vent = any(w in VENTANA for w in pal)
        nom = [w for w in pal if w not in LADOS and w not in FACHADA and w not in VENTANA]
        c = [p for p in ps if (not lados or p.lado in lados) and (not fach or not p.vecinos) and (not vent or p.ventanas > 0)
             and (not nom or any(all(w in _norm(v).split() for w in nom) for v in p.vecinos))]
    if not c:
        raise Duda(f"No encuentro la pared «{texto}». Hay estas: {_opciones(ps)}.")
    if len({p.lado for p in c}) > 1 and enfrente is not None:
        c = [p for p in c if p.lado == OPUESTO[enfrente.lado]] or c
    if len({p.lado for p in c}) > 1:
        raise Duda(f"«{texto}» puede ser más de una pared: {_opciones(c)}. ¿Cuál?")
    return max(c, key=lambda p: p.largo)


def de_enfrente(p: Pared, ps: Sequence[Pared]) -> Pared:
    """La pared más larga del lado contrario."""
    c = [q for q in ps if q.lado == OPUESTO[p.lado]]
    if not c:
        raise Duda(f"No hay pared enfrente de la {p.texto}. ¿Por cuál va? {_opciones(ps)}.")
    return max(c, key=lambda q: q.largo)


# ------------------------------------------------------------------ recorridos
def ancho_estimado(q: float, cfg: Optional[dict] = None) -> float:
    """Ancho (mm) del conducto antes de calcular, de 50 en 50 (HIPÓTESIS: velocidad y alto de la configuración)."""
    c = _cfg(cfg)
    a = q / 3600.0 / c["v_trazado_ms"] / c["alto_trazado_m"] * 1000.0
    return max(200.0, math.ceil(a / 50.0 - 1e-9) * 50.0)


def carril(poly: Sequence[Pt], d: float) -> List[Pt]:
    """Contorno metido ``d`` mm hacia dentro: por donde va el eje del conducto pegado a la pared. El vértice i es el del
    contorno; Duda si el local es demasiado estrecho para el conducto."""
    p = contorno(poly)
    out = []
    for i, q in enumerate(p):
        a, b = p[i - 1], p[(i + 1) % len(p)]
        u, v = _dir(a, q), _dir(q, b)
        n1, den = (-u[1], u[0]), u[0] * v[1] - u[1] * v[0]
        n2 = (-v[1], v[0])
        s = q[0] + n1[0] * d, q[1] + n1[1] * d
        w = (q[0] + n2[0] * d - s[0], q[1] + n2[1] * d - s[1])
        t = (w[0] * v[1] - w[1] * v[0]) / den
        out.append((s[0] + u[0] * t, s[1] + u[1] * t))
    for i, q in enumerate(out):
        j = (i + 1) % len(p)
        u, v = _dir(p[i], p[j]), (out[j][0] - q[0], out[j][1] - q[1])
        if u[0] * v[0] + u[1] * v[1] <= 0 or not point_in_poly(q, p):
            raise Duda("El local tiene un entrante o es tan estrecho que el conducto pegado a la pared no cabe: "
                       "simplifica el contorno o dibuja ese tramo con «Trazar conducto».")
    return out


def _dir(a: Pt, b: Pt) -> Pt:
    n = math.dist(a, b) or 1.0
    return ((b[0] - a[0]) / n, (b[1] - a[1]) / n)


def _pie(p: Pt, a: Pt, b: Pt) -> Pt:
    u = _dir(a, b)
    t = max(0.0, min(math.dist(a, b), (p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1]))
    return (a[0] + u[0] * t, a[1] + u[1] * t)


def _limpia(pts: Sequence[Pt]) -> List[Pt]:
    """Sin puntos repetidos ni alineados."""
    out: List[Pt] = []
    for q in pts:
        if out and math.dist(out[-1], q) < 1.0:
            continue
        if len(out) > 1:
            u, v = _dir(out[-2], out[-1]), _dir(out[-1], q)
            if u[0] * v[0] + u[1] * v[1] > 0.99999:
                out[-1] = q
                continue
        out.append(q)
    return out


def _vuelta(pts: Sequence[Pt]) -> bool:
    """¿El recorrido se da la vuelta sobre sí mismo (giro de más de 135°)?"""
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        u, v = _dir(a, b), _dir(b, c)
        if u[0] * v[0] + u[1] * v[1] < -0.7:
            return True
    return False


@dataclass
class _Ruta:
    """Un recorrido posible: polilíneas (la segunda, si sale una te hacia el otro lado) y dónde empieza la pared."""
    lineas: List[List[Pt]]
    largo: float
    est: List[Pt] = field(default_factory=list)      # puntos del conducto donde va cada rejilla


def _salida(dz: float, ancho: float, corta: bool = False) -> Tuple[float, float]:
    """(mm rectos al salir de la boca, mm totales antes de girar). Recto: 1,5 veces el ancho (manual de montaje CLIMAVER
    2026, p. 76); al final, otro ancho para que quepa el codo. El cambio de cota se hace inclinado a 45° en la dirección
    de la boca: con un tramo vertical entre dos direcciones, el codo giraría la sección y no se puede fabricar.
    ``corta``: lo mínimo, si con lo anterior no cabe en el local."""
    r1, r2 = (RECTO, RECTO) if corta else (1.5 * ancho, max(ancho, RECTO))
    return r1, r1 + r2 + (abs(dz) if abs(dz) > 1.0 else 0.0)


def _reparte(L: float, n: int, margen: float, t0: Optional[float] = None, entre: float = ENTRE) -> List[float]:
    """Posiciones de n rejillas en un lado de largo L. ``t0``: punto en el que entra el conducto; si está a menos de
    ``UN_LADO`` de un extremo, todas van hacia el otro lado; si no, sale una te y se aparta de ella la que quede encima."""
    m = min(margen, L / 4)
    if t0 is None:
        return [m + s for s in stations(L - 2 * m, n)]
    if min(t0, L - t0) < UN_LADO * L:
        lo, hi = (t0 + entre, L - m) if t0 < L / 2 else (m, t0 - entre)
        return [lo + s for s in stations(max(hi - lo, 1.0), n)]
    return [t0 + math.copysign(entre, s - t0) if abs(s - t0) < entre else s for s in _reparte(L, n, margen)]


def _rutas(boca: Pt, sentido: Pt, poly: Sequence[Pt], car: Sequence[Pt], k: int, nr: int, margen: float,
           salida: float, entre: float) -> List[_Ruta]:
    """Recorridos de la boca a ``nr`` rejillas repartidas en el lado ``k`` del carril: entra al perímetro por cada lado
    posible y lo sigue en los dos sentidos."""
    n, out = len(car), []
    ka, kb = car[k], car[(k + 1) % n]
    kl, ku = math.dist(ka, kb), _dir(ka, kb)
    pon = lambda ts: [(ka[0] + ku[0] * t, ka[1] + ku[1] * t) for t in ts]      # noqa: E731
    est = pon(_reparte(kl, nr, margen))
    ini = (boca[0] + sentido[0] * salida, boca[1] + sentido[1] * salida)
    muros = [(poly[i], poly[(i + 1) % n]) for i in range(n)]
    fuera = not point_in_poly(ini, poly)
    for e in range(n):
        a, b = car[e], car[(e + 1) % n]
        # se llega al carril siguiendo recto, o girando a escuadra hacia él
        pies = [_pie(ini, a, b)]
        x = seg_intersection(ini, (ini[0] + sentido[0] * 1e6, ini[1] + sentido[1] * 1e6), a, b)
        if x:
            pies.append(x)
        for pie in pies:
            corta = sum(1 for m in muros if seg_intersection(ini, pie, *m))
            if corta > (1 if fuera else 0):
                continue
            if e == k:
                t0 = math.dist(a, pie)
                ts = _reparte(kl, nr, margen, t0, entre)
                es = pon(ts)
                izq, der = [q for q, t in zip(es, ts) if t < t0], [q for q, t in zip(es, ts) if t >= t0]
                ramas = [[boca, ini, pie, r] for r in ([izq[0]] if izq else []) + ([der[-1]] if der else [])]
                lin = [_limpia(ramas[0])] + [_limpia([pie, r[-1]]) for r in ramas[1:]]
                if not _vuelta(lin[0]):
                    out.append(_Ruta(lin, sum(math.dist(p, q) for li in lin for p, q in zip(li, li[1:])), es))
                continue
            for paso in (1, -1):
                pts, i = [boca, ini, pie], e
                while i != k:
                    pts.append(car[(i + 1) % n] if paso > 0 else car[i])
                    i = (i + paso) % n
                pts.append(est[-1] if paso > 0 else est[0])
                pts = _limpia(pts)
                if not _vuelta(pts):
                    out.append(_Ruta([pts], sum(math.dist(p, q) for p, q in zip(pts, pts[1:])), est))
    return out


def _cruces(a: _Ruta, b: _Ruta) -> int:
    """Cruces en planta entre dos recorridos, contando también los tramos que van uno encima de otro."""
    c = 0
    for la in a.lineas:
        for lb in b.lineas:
            for p, q in zip(la, la[1:]):
                for r, s in zip(lb, lb[1:]):
                    if seg_intersection(p, q, r, s):
                        c += 1
                        continue
                    u, v = _dir(p, q), _dir(r, s)
                    if abs(u[0] * v[1] - u[1] * v[0]) < 0.05:                       # paralelos: ¿se pisan?
                        t = sorted((w[0] - p[0]) * u[0] + (w[1] - p[1]) * u[1] for w in (r, s))
                        sep = abs((r[0] - p[0]) * u[1] - (r[1] - p[1]) * u[0])
                        if sep < 250.0 and min(t[1], math.dist(p, q)) - max(t[0], 0.0) > 100.0:
                            c += 1
    return c


def _indice(poly: Sequence[Pt], w: Pared) -> int:
    return min(range(len(poly)), key=lambda i: math.dist(poly[i], w.a) + math.dist(poly[(i + 1) % len(poly)], w.b))


def _n(q: float, por: float, pedido: int) -> int:
    return int(pedido) if pedido else max(1, math.ceil(q / por - 1e-9))


def ventilacion(poly: Sequence[Pt], redes: Dict[str, dict], cota: float, cfg: Optional[dict] = None) -> Trazado:
    """Ventilación por el perímetro. ``redes``: {circuito: {"pared": Pared, "q": m³/h, "boca": (x, y, z), "sentido":
    (dx, dy), "n": rejillas (0 = según el caudal), "ancho": mm (0 = estimado)}}, con circuito impulsion o retorno.
    ``cota``: la del eje de los conductos."""
    c, tr, p = _cfg(cfg), Trazado(), contorno(poly)
    op, datos = {}, {}
    for circ, r in redes.items():
        ancho = r.get("ancho") or ancho_estimado(r["q"], cfg)
        z = r["cota"] = r["boca"][2] if abs(r["boca"][2] - cota) <= 50.0 else cota      # unos mm no son un cambio de cota
        d = ancho / 2 + c["holgura_pared_m"] * 1000.0
        n = _n(r["q"], c["q_rejilla_imp" if circ == "impulsion" else "q_rejilla_ret"], r.get("n", 0))
        if not r.get("n"):
            tr.supuestos.append(f"{NOMBRE[circ].lower()}: {n} rejilla(s) de {r['q'] / n:.0f} m³/h (HIPÓTESIS de caudal por rejilla)")
        car, k = carril(p, d), _indice(p, r["pared"])
        entre = max(ENTRE, ancho + 300.0)
        for corta in (False, True):                  # la salida corta, solo si la buena no cabe
            r["recto"], sal = _salida(r["boca"][2] - z, ancho, corta)
            op[circ] = _rutas(tuple(r["boca"][:2]), tuple(r["sentido"][:2]), p, car, k, n,
                              max(c["margen_esquina_m"] * 1000.0, entre), sal, entre)
            if op[circ]:
                break
        if op[circ] and corta:
            tr.avisos.append(f"{NOMBRE[circ]}: la máquina queda tan cerca de la pared que el conducto gira nada más salir.")
        if not op[circ]:
            raise Duda(f"No encuentro camino por el perímetro de la boca de {NOMBRE[circ].lower()} a la pared {r['pared'].texto}. ¿Muevo "
                       "la máquina o va por otra pared?")
        datos[circ] = (ancho, n)
    cs = list(op)
    if len(cs) == 2:
        mejor = min(((a, b) for a in op[cs[0]] for b in op[cs[1]]),
                    key=lambda t: (_cruces(*t), t[0].largo + t[1].largo))
        tr.cruces = _cruces(*mejor)
        if tr.cruces:
            tr.avisos.append(f"Impulsión y retorno se cruzan {tr.cruces} vez/veces a la misma cota: pasa uno por encima, "
                             "cambia de pared o la versión de bocas de la máquina.")
    else:
        mejor = [min(op[k], key=lambda r: r.largo) for k in cs]
    for circ, ruta in zip(cs, mejor):
        r, (ancho, n), est = redes[circ], datos[circ], ruta.est
        z = r["cota"]
        _pon(tr, circ, _colas(ruta.lineas, p, ancho), est, r["boca"][2], z, False, r["recto"])
        nx, ny = r["pared"].dentro
        L = ancho / 2 + c["cuello_m"] * 1000.0
        for x, y in est:
            tr.rejillas.append(Rejilla(circ, (x, y, z), (x + nx * L, y + ny * L, z), (nx, ny), round(r["q"] / n, 1)))
    return tr


def _colas(lineas, poly: Sequence[Pt], ancho: float) -> List[List[Pt]]:
    """Cada recorrido, alargado ``COLA`` pasada su última rejilla para acabar en tapa (Juancar, 2026-12-09), sin acercarse
    a la pared del fondo. La rejilla queda así en el lateral, soplando hacia el local, y no en la punta."""
    n, out = len(poly), []
    for li in lineas:
        a, b = li[-2], li[-1]
        u = _dir(a, b)
        fin = (b[0] + u[0] * 1e6, b[1] + u[1] * 1e6)
        ds = [math.dist(b, x) for x in (seg_intersection(b, fin, poly[i], poly[(i + 1) % n]) for i in range(n)) if x]
        L = max(min(COLA, min(ds, default=COLA) - ancho / 4), 200.0)
        out.append(list(li[:-1]) + [b, (b[0] + u[0] * L, b[1] + u[1] * L)])
    return out


def _pon(tr: Trazado, circ: str, lineas, est: Sequence[Pt], z_boca: float, cota: float, es_clima: bool,
         recto: float) -> None:
    """Pasa los recorridos a tramos 3D, partidos en cada rejilla; si la máquina está a otra cota, el primer tramo sube o
    baja inclinado (:func:`_salida`)."""
    dz = abs(z_boca - cota)
    for li in lineas:
        pts: List[P3] = [(*li[0], z_boca if li is lineas[0] else cota)]
        if li is lineas[0] and dz > 1.0:
            a, u = li[0], _dir(li[0], li[1])
            pts += [(a[0] + u[0] * recto, a[1] + u[1] * recto, z_boca),
                    (a[0] + u[0] * (recto + dz), a[1] + u[1] * (recto + dz), cota)]
        for a, b in zip(li, li[1:]):
            medio = sorted((q for q in est if math.dist(a, q) + math.dist(q, b) < math.dist(a, b) + 0.5
                            and math.dist(a, q) > 1.0 and math.dist(b, q) > 1.0), key=lambda q: math.dist(a, q))
            pts += [(*q, cota) for q in medio + [b]]
        for a, b in zip(pts, pts[1:]):
            if math.dist(a, b) > 1.0:
                tr.tramos.append((circ, a, b, es_clima))


def clima(poly: Sequence[Pt], q: float, boca: P3, sentido: Pt, cota: float, n: int = 0, ancho: float = 0.0,
          cfg: Optional[dict] = None) -> Trazado:
    """Clima del centro hacia las paredes: tronco por el eje largo del local y rejillas a los dos lados, al tresbolillo."""
    c, tr, p = _cfg(cfg), Trazado(), contorno(poly)
    if not n:
        n = _n(q, c["q_rejilla_clima"], 0)
        n += n % 2                                   # tantas a un lado como al otro
        tr.supuestos.append(f"clima: {n} rejillas de {q / n:.0f} m³/h (HIPÓTESIS de caudal por rejilla)")
    ancho = ancho or ancho_estimado(q, cfg)
    i = max(range(len(p)), key=lambda i: math.dist(p[i], p[(i + 1) % len(p)]))
    u = _dir(p[i], p[(i + 1) % len(p)])              # direcciones del local: las de su pared más larga
    v = (-u[1], u[0])
    su, sv = [x * u[0] + y * u[1] for x, y in p], [x * v[0] + y * v[1] for x, y in p]
    if max(sv) - min(sv) > max(su) - min(su):
        u, v, su, sv = v, (-v[1], v[0]), sv, [-s for s in su]
    cv = (max(sv) + min(sv)) / 2
    pt = lambda s, t=cv: (u[0] * s + v[0] * t, u[1] * s + v[1] * t)      # noqa: E731
    m = 0.15 * (max(su) - min(su))
    ss = [min(su) + m + s for s in stations(max(su) - min(su) - 2 * m, n)]
    est = [pt(s) for s in ss]
    if not all(point_in_poly(e, p) for e in est):
        raise Duda("El centro del local cae fuera de su contorno (tiene forma de L o de U): pártelo en dos locales para el "
                   "clima, o di por dónde va el tronco.")
    b = tuple(boca[:2])
    bs = b[0] * u[0] + b[1] * u[1]
    recto, sal = _salida(boca[2] - cota, ancho)
    ini = (b[0] + sentido[0] * sal, b[1] + sentido[1] * sal)
    if abs(b[0] * v[0] + b[1] * v[1] - cv) < 1.0 and abs(sentido[0] * v[0] + sentido[1] * v[1]) < 0.05:
        base, s0 = [b], bs                           # ya está en el eje y sopla a lo largo de él
    else:
        s0 = ini[0] * u[0] + ini[1] * u[1]
        base = [b, ini, pt(s0)]
    izq, der = [e for e, s in zip(est, ss) if s < s0 - 1.0], [e for e, s in zip(est, ss) if s >= s0 - 1.0]
    finales = ([izq[0]] if izq else []) + ([der[-1]] if der else [])
    lineas = [_limpia(base + [finales[0]])] + [_limpia([base[-1], f]) for f in finales[1:]]
    if _vuelta(lineas[0]):
        raise Duda("La unidad de clima sopla en sentido contrario al centro del local: gírala o muévela.")
    _pon(tr, "impulsion", _colas(lineas, p, ancho), est, boca[2], cota, True, recto)
    L = ancho / 2 + c["cuello_m"] * 1000.0
    for j, (x, y) in enumerate(est):
        s = 1 if j % 2 == 0 else -1
        d = (v[0] * s, v[1] * s)
        tr.rejillas.append(Rejilla("impulsion", (x, y, cota), (x + d[0] * L, y + d[1] * L, cota), d, round(q / n, 1), True))
    return tr


# ------------------------------------------------------------------ máquina
def sitio_maquina(p: Pared, size_mm, cara_local: int, libre: float = 700.0) -> Tuple[Pt, float]:
    """Centro y giro (grados) de una máquina puesta junto a la pared, con impulsión y retorno mirando al local.
    ``cara_local``: +1 o -1, la cara del equipo (en su X) donde están esas bocas."""
    L = float((size_mm or (1000.0,))[0])
    n = p.dentro
    m = ((p.a[0] + p.b[0]) / 2, (p.a[1] + p.b[1]) / 2)
    d = libre + L / 2
    return (m[0] + n[0] * d, m[1] + n[1] * d), math.degrees(math.atan2(n[1] * cara_local, n[0] * cara_local))


def comprobar(tr: Trazado, poly: Sequence[Pt]) -> List[str]:
    """Rejillas que quedan fuera del local (no debería haber ninguna)."""
    p = contorno(poly)
    return [f"una rejilla de {r.circuito} cae fuera del local" for r in tr.rejillas if not point_in_poly(r.boca[:2], p)]
