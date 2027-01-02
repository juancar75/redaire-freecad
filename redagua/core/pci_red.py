# SPDX-License-Identifier: GPL-3.0-or-later
"""Red de BIE: geometría, modelo de EPANET y cálculo de todas las parejas abiertas. Sin FreeCAD.

La red es una lista de tramos en 3D (mm) con su diámetro, entre nudos. Cada BIE abierta es un emisor en su entrada: Q = K·√P. Se calcula:

* cada pareja de BIE con el depósito en su nivel más bajo (presión mínima) y en el normal (presión máxima);
* cada BIE abierta sola: el máximo de 9 bar se mide con el agua abierta y vale para todas.

Los accesorios salen de la geometría: un codo por cada giro y una te en cada derivación, con sus longitudes equivalentes.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import pci_normas as N
from .pci_epanet import CAUDAL, Epanet

P3 = Tuple[float, float, float]
GRUPO = "GRUPO"
LMIN = 60.0                                  # de l/s a l/min


@dataclass
class Tramo:
    """Tubo de un nudo a otro. ``pts``: su eje, con los dos extremos (mm)."""
    a: str
    b: str
    dn: int
    pts: List[P3]
    n: str = ""
    leq: float = 0.0                         # m equivalentes de sus accesorios
    accesorios: List[str] = field(default_factory=list)

    @property
    def largo(self) -> float:
        """Metros de tubo."""
        return sum(math.dist(p, q) for p, q in zip(self.pts, self.pts[1:])) / 1000

    @property
    def d(self) -> float:
        """Diámetro interior (mm)."""
        return N.interior_mm(self.dn)


@dataclass
class Red:
    """Nudos (mm), tramos y BIE (código → tipo y K)."""
    nudos: Dict[str, P3] = field(default_factory=dict)
    tramos: List[Tramo] = field(default_factory=list)
    bies: Dict[str, dict] = field(default_factory=dict)

    def patas(self, n: str) -> list:
        """[(tramo, dirección en la que sale del nudo)]"""
        out = []
        for t in self.tramos:
            p = [q for i, q in enumerate(t.pts) if not i or math.dist(q, t.pts[i - 1]) > 1e-6]
            if len(p) < 2:
                continue
            if t.a == n:
                out.append((t, tuple(y - x for x, y in zip(p[0], p[1]))))
            if t.b == n:
                out.append((t, tuple(y - x for x, y in zip(p[-1], p[-2]))))
        return out

    def revisa(self) -> List[str]:
        """Lo que impide calcular: BIE sin tubo hasta el grupo, falta de grupo…"""
        if GRUPO not in self.nudos:
            return ["Falta el grupo de presión."]
        mal = [f"{b} no tiene tubería." for b in self.bies if b not in self.nudos]
        vec: Dict[str, set] = {}
        for t in self.tramos:
            vec.setdefault(t.a, set()).add(t.b)
            vec.setdefault(t.b, set()).add(t.a)
        vistos, cola = {GRUPO}, [GRUPO]
        while cola:
            for x in vec.get(cola.pop(), ()):
                if x not in vistos:
                    vistos.add(x)
                    cola.append(x)
        mal += [f"{b} no está unida al grupo de presión." for b in self.bies if b in self.nudos and b not in vistos]
        return mal


def accesorios(red: Red, C: float) -> None:
    """Numera los tramos y les pone sus codos y tes."""
    for k, t in enumerate(red.tramos, 1):
        t.n, t.leq, t.accesorios = f"T{k:02d}", 0.0, []
        for a, b, c in zip(t.pts, t.pts[1:], t.pts[2:]):
            g = N.giro([x - y for x, y in zip(a, b)], [x - y for x, y in zip(c, b)])
            if g > 5:
                t.leq += N.leq_codo(t.dn, g, C)
                t.accesorios.append(f"codo {g:.0f}°")
    for n in red.nudos:
        L = red.patas(n)
        if n in red.bies and L:                  # codo de entrada a la válvula
            for t, _ in L:
                t.leq += N.leq_codo(t.dn, 90, C)
                t.accesorios.append("codo 90°")
        elif len(L) == 2:
            g = N.giro(L[0][1], L[1][1])
            if g > 5:                            # medio codo a cada lado, con su diámetro
                for t, _ in L:
                    t.leq += N.leq_codo(t.dn, g, C) / 2
                L[0][0].accesorios.append(f"codo {g:.0f}°")
        elif len(L) > 2:                         # las dos patas más rectas son el paso; las demás, ramales
            par = min(itertools.combinations(range(len(L)), 2), key=lambda p: N.giro(L[p[0]][1], L[p[1]][1]))
            for k, (t, _) in enumerate(L):
                if k not in par:
                    t.leq += N.leq_te(t.dn, C)
                    t.accesorios.append("te")


# ------------------------------------------------------------------ cuarto de bombas
def nivel_minimo(d: dict) -> Tuple[Optional[float], str]:
    """Nivel más bajo aprovechable, en m sobre el fondo del depósito (UNE 23500, 4.2.3), y de dónde sale. None: faltan datos."""
    dn = d.get("toma_dn")
    if dn is None or d.get("toma_recta") is None or d.get("placa") is None:
        return None, "Falta saber cómo es la toma del depósito"
    t = N.tablas()

    def fila(tabla):
        return tabla[min((x for x in tabla if x >= dn), default=max(tabla))]
    fondo = fila(t["toma_fondo_mm"])
    agua = t["toma_con_placa_mm"] if d["placa"] else fila(t["toma_sin_placa_mm"])
    tubo = N.interior_mm(dn) if d["toma_recta"] else 0.0
    return (fondo + agua + tubo) / 1000, (f"{fondo:.0f} mm hasta el fondo, {agua:.0f} mm de agua sobre la toma"
                                          + (f" y {tubo:.0f} mm del propio tubo" if tubo else ""))


@dataclass
class Cuarto:
    """Cotas (m) y tubos del cuarto de bombas."""
    z_eje: float
    z_bajo: float
    z_normal: float
    asp: Optional[dict] = None               # {dn, d, L, leq}
    imp: Optional[dict] = None               # {dn, d, L}


def cuarto(red: Red, d: dict) -> Cuarto:
    """Lo que falte no se inventa: sin depósito, el agua está a la altura de la bomba, y las comprobaciones lo dicen."""
    z0 = d.get("suelo_m", red.nudos[GRUPO][2] / 1000)
    C, eje, base = d["C"], d.get("eje_m") or 0.0, d.get("dep_base_m") or 0.0
    nmin, _ = nivel_minimo(d)
    nor, dn, asp, imp = d.get("dep_nivel_m"), d.get("asp_dn"), None, None
    if dn and d.get("asp_longitud_m") is not None:
        leq = (d.get("asp_codos") or 0) * N.leq_codo(dn, 90, C) + (d.get("asp_valvulas") or 0) * N.leq_compuerta(dn, C) + N.leq_te(dn, C)
        asp = {"dn": dn, "d": N.interior_mm(dn), "L": d["asp_longitud_m"], "leq": leq}
    if d.get("impulsion_dn") and d.get("impulsion_leq_m"):
        imp = {"dn": d["impulsion_dn"], "d": N.interior_mm(d["impulsion_dn"]), "L": d["impulsion_leq_m"]}
    return Cuarto(z0 + eje, z0 + base + nmin if nmin is not None else z0 + eje, z0 + base + nor if nor is not None else z0 + eje, asp, imp)


def coef(K: float) -> float:
    """K (l/min y bar) como coeficiente de emisor de EPANET (l/s y m)."""
    return K / LMIN / math.sqrt(N.MCA_POR_BAR)


def inp(red: Red, d: dict, c: Cuarto, nivel: float, curva, abiertas: Sequence[str] = (), titulo: str = "Red de BIE") -> str:
    """Archivo de EPANET, que también se puede abrir con su programa."""
    clave = _claves(red)
    C = d["C"]
    f = ["[TITLE]", titulo, "", "[JUNCTIONS]"] + [f"{clave[i]} {p[2] / 1000:.3f} 0 ;{i}" for i, p in red.nudos.items()]
    f += [f"BASP {c.z_eje:.3f} 0 ;aspiracion", f"BIMP {c.z_eje:.3f} 0 ;impulsion", "", "[RESERVOIRS]", f"DEPOSITO {nivel:.3f}", "", "[PIPES]"]
    f += [f"{t.n} {clave[t.a]} {clave[t.b]} {max(t.largo + t.leq, .01):.4f} {t.d:.2f} {C} 0 Open ;DN{t.dn}" for t in red.tramos]
    # lo que no se sabe del cuarto va como un tubo sin pérdida
    f.append(f"ASP DEPOSITO BASP {c.asp['L'] + c.asp['leq']:.3f} {c.asp['d']:.2f} {C} 0 Open" if c.asp else "ASP DEPOSITO BASP 0.01 155 150 0 Open")
    f.append(f"IMP BIMP {clave[GRUPO]} {c.imp['L']:.3f} {c.imp['d']:.2f} {C} 0 Open" if c.imp else f"IMP BIMP {clave[GRUPO]} 0.01 155 150 0 Open")
    if len(curva) == 3:                          # con tres puntos justos EPANET no interpola: ajusta una parábola suya
        (qa, ha), (qb, hb) = curva[0], curva[1]
        curva = [curva[0], [(qa + qb) / 2, (ha + hb) / 2], *curva[1:]]
    f += ["", "[PUMPS]", "BOMBA BASP BIMP HEAD CURVA", "", "[CURVES]"] + [f"CURVA {q / 3.6:.5f} {h:.3f}" for q, h in curva]
    f += ["", "[EMITTERS]"] + [f"{clave[b]} {coef(red.bies[b]['K']):.6f} ;{b}" for b in abiertas]
    # ACCURACY: con ramales sin caudal, EPANET no baja de 0,001; son unos 3 mm de agua
    f += ["", "[OPTIONS]", "UNITS LPS", "HEADLOSS H-W", "EMITTER EXPONENT 0.5", "TRIALS 200", "ACCURACY 0.001", "", "[TIMES]", "DURATION 0", "", "[COORDINATES]"]
    f += [f"{clave[i]} {p[0] / 1000:.3f} {p[1] / 1000:.3f}" for i, p in red.nudos.items()]
    return "\n".join(f + ["", "[END]", ""])


def _claves(red: Red) -> Dict[str, str]:
    return {i: f"N{k}" for k, i in enumerate(red.nudos, 1)}


# ------------------------------------------------------------------ cálculo
@dataclass
class Caso:
    """Resultado con unas BIE abiertas: presión en la entrada (bar), caudal (l/min) y punto de la bomba."""
    abiertas: Tuple[str, ...]
    p: Dict[str, float]
    q: Dict[str, float]
    q_bomba: float
    caudal: Dict[str, float] = field(default_factory=dict)       # de cada tramo, solo en el caso peor
    presion: Dict[str, float] = field(default_factory=dict)      # de cada nudo (m.c.a.), solo en el caso peor

    @property
    def peor(self) -> str:
        """La BIE abierta con menos presión."""
        return min(self.abiertas, key=lambda b: self.p[b])

    @property
    def p_min(self) -> float:
        """Menor presión de las abiertas."""
        return self.p[self.peor]

    @property
    def p_max(self) -> float:
        """Mayor presión de las abiertas."""
        return max(self.p[b] for b in self.abiertas)


@dataclass
class Resultado:
    """Todos los casos, de menos a más presión."""
    bajo: List[Caso]
    normal: List[Caso]
    solas: List[Caso]
    peor: Caso
    cuarto: Cuarto
    curva: list
    inp: str


def _caso(red, ep, clave, abiertas, todo=False) -> Caso:
    p = {b: ep.nudo(clave[b]) / N.MCA_POR_BAR for b in abiertas}
    c = Caso(tuple(abiertas), p, {b: red.bies[b]["K"] * math.sqrt(max(p[b], 0.0)) for b in abiertas}, ep.tramo("BOMBA", CAUDAL) * LMIN)
    if todo:
        c.caudal = {t.n: ep.tramo(t.n, CAUDAL) * LMIN for t in red.tramos}
        c.presion = {i: ep.nudo(clave[i]) for i in red.nudos}
    return c


def comprueba_curva(curva) -> None:
    """La curva del grupo, de caudal 0 al final, con el caudal subiendo y la altura bajando."""
    if len(curva) < 3 or curva[0][0] != 0 or any(b[0] <= a[0] or b[1] >= a[1] for a, b in zip(curva, curva[1:])):
        raise N.Duda("La curva del grupo necesita al menos tres puntos: el primero con caudal 0, el caudal subiendo y la altura bajando.")


def calcular(red: Red, d: dict, curva, avance: Optional[Callable[[int, int], None]] = None) -> Resultado:
    """Calcula la red con esa bomba. ``d``: los datos de ``pci_normas.CAMPOS``. ``avance(hechos, total)``."""
    mal = red.revisa()
    if mal:
        raise N.Duda("\n".join(mal))
    if not red.bies:
        raise N.Duda("No hay ninguna BIE.")
    comprueba_curva(curva)
    accesorios(red, d["C"])
    c, clave = cuarto(red, d), _claves(red)
    grupos = list(itertools.combinations(red.bies, min(int(d["simultaneas"]), len(red.bies))))
    solas = [(b,) for b in red.bies]
    fin, total, hechos, out = curva[-1][0], 2 * len(grupos) + len(solas), 0, {}
    for cual, nivel, lista in (("bajo", c.z_bajo, grupos), ("normal", c.z_normal, grupos), ("solas", c.z_normal, solas)):
        with Epanet(inp(red, d, c, nivel, curva)) as ep:
            def resuelve(ab, todo=False):
                for b in ab:
                    ep.emisor(clave[b], coef(red.bies[b]["K"]))
                try:
                    aviso = ep.calcular()
                except RuntimeError as e:
                    aviso = e
                if not aviso:
                    x = _caso(red, ep, clave, ab, todo)
                for b in ab:
                    ep.emisor(clave[b], 0.0)
                if aviso or x.q_bomba * LMIN / 1000 > fin + 0.03:
                    raise N.Duda(f"Con {' y '.join(ab)} abiertas, este grupo no puede dar el caudal que piden: se sale de su curva. Hace falta uno mayor."
                                 + (f" (EPANET, aviso {aviso})" if aviso else ""))
                return x
            casos = []
            for ab in lista:
                casos.append(resuelve(ab))
                hechos += 1
                if avance and hechos % 20 == 0:
                    avance(hechos, total)
            casos.sort(key=lambda x: x.p_min)
            out[cual] = casos
            if cual == "bajo":
                peor = resuelve(casos[0].abiertas, True)
    return Resultado(out["bajo"], out["normal"], out["solas"], peor, c, [list(x) for x in curva],
                     inp(red, d, c, c.z_bajo, curva, peor.abiertas, "Red de BIE: " + " y ".join(peor.abiertas)))


def recorrido(red: Red, caso: Caso, bie: str) -> List[Tuple[Tramo, str, str]]:
    """Tramos del grupo a una BIE, en el sentido del agua: [(tramo, de, a)]."""
    ruta, n = [], bie
    while n != GRUPO and len(ruta) <= len(red.tramos):
        ent = [(abs(caso.caudal[t.n]), t) for t in red.tramos
               if (t.b == n and caso.caudal[t.n] > .01) or (t.a == n and caso.caudal[t.n] < -.01)]
        if not ent:
            break
        t = max(ent, key=lambda e: e[0])[1]
        o = t.a if t.b == n else t.b
        ruta.append((t, o, n))
        n = o
    return ruta[::-1]


# ------------------------------------------------------------------ resultado de la red, a una tabla
CAB_TRAMOS = ("Tramo", "De", "A", "DN", "Interior mm", "Largo m", "Accesorios", "Leq m", "Caudal l/min", "Velocidad m/s", "Pérdida m.c.a.")


def _n(x: float, d: int = 2) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def filas_tramos(red: Red, caso: Caso, C: float) -> List[tuple]:
    """Los tramos del caso peor, con su caudal y su pérdida."""
    return [(t.n, t.a, t.b, f"DN{t.dn}", _n(t.d, 1), _n(t.largo), ", ".join(t.accesorios), _n(t.leq), _n(abs(caso.caudal[t.n]), 1),
             _n(N.velocidad(abs(caso.caudal[t.n]), t.d)), _n(N.perdida_mca(t.largo + t.leq, abs(caso.caudal[t.n]), t.d, C))) for t in red.tramos]


CAB_BIES = ("BIE", "Presión mínima bar", "Con", "Presión máxima bar", "Caudal mínimo l/min")


def filas_bies(r: Resultado) -> List[tuple]:
    """La presión más baja y la más alta de cada BIE en todos los casos."""
    out = []
    for b in sorted({b for c in r.solas for b in c.abiertas}):
        lo = min((c for c in r.bajo if b in c.abiertas), key=lambda c: c.p[b])
        hi = max(c.p[b] for c in r.normal + r.solas if b in c.abiertas)
        out.append((b, _n(lo.p[b]), " y ".join(x for x in lo.abiertas if x != b), _n(hi), _n(lo.q[b], 1)))
    return out
