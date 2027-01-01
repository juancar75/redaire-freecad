# SPDX-License-Identifier: GPL-3.0-or-later
"""Sectores de incendio **posibles** sobre la planta: propuesta que valida el técnico (CTE DB-SI, SI 1).

La sectorización es del proyecto de arquitectura o de incendios. Aquí solo se propone, a partir de los recintos del
plano, sus rótulos, las puertas y las plazas, y se dice por qué y qué queda en duda:

- **Sector**: aparcamiento de más de 100 m² integrado en un edificio y zonas de un mismo uso (tabla 1.1), con la EI de la
  tabla 1.2 y el límite de superficie.
- **Riesgo especial** (no es un sector): trasteros, residuos, contadores, grupo electrógeno… con el nivel de la tabla 2.1 y
  lo que pide la 2.2 (``core/locales.py`` ya las lleva para las zonas comunes).
- **Escalera** y **vestíbulo de independencia**: desde un aparcamiento, la escalera es especialmente protegida (SI 3, tabla
  5.1) y toda comunicación con otro uso va por vestíbulo.

Lo que el plano no dice (uso del edificio, altura de evacuación, rociadores, potencia, rótulos que faltan) no se supone:
sale en ``dudas``. Tablas cotejadas con el PDF del Ministerio el 2027-01-01 (texto con el RD 164/2025).

Los límites se dan como tramos de pared con su EI (:func:`limites`), listos para ``core/fire.crossings``. Las medidas para
reconocer puertas, trasteros y vestíbulos son criterio RedAire (HIPÓTESIS), no exigencias. Geometría en mm. Sin FreeCAD.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from . import arq
from . import locales as L

Pt = Tuple[float, float]
Seg = Tuple[Pt, Pt]

SRC_T11 = "CTE DB-SI, SI 1, tabla 1.1 (compartimentación en sectores de incendio)"
SRC_T12 = "CTE DB-SI, SI 1, tabla 1.2 (resistencia al fuego de paredes, techos y puertas)"
SRC_T21 = "CTE DB-SI, SI 1, tablas 2.1 y 2.2 (locales de riesgo especial)"
SRC_ASC = "CTE DB-SI, SI 1, 1-4 (escaleras y ascensores entre sectores)"
SRC_T51 = "CTE DB-SI, SI 3, tabla 5.1 (protección de las escaleras)"
SRC_VEST = "CTE DB-SI, anejo SI A (vestíbulo de independencia, escalera protegida)"
AVISO = ("Propuesta de RedAire: la sectorización la fija el proyecto de arquitectura o de protección contra incendios y la "
         "valida el técnico.")

# --- reconocimiento (criterio RedAire, HIPÓTESIS)
MURO_MM = 700.0              # lo más que se cruza de pared para saber qué hay al otro lado
PASO_MM = 60.0
TRASTERO_M2 = (1.5, 15.0)    # recinto sin rótulo que puede ser un trastero
TRASTEROS_MIN = 3            # puertas a recintos así para creer que es su pasillo
VESTIBULO_M2 = 25.0          # un recinto mayor no se propone como vestíbulo
PLAZAS_MIN = 2
GRUESO_MM = 500.0            # un recinto más estrecho de media es el grueso de una pared
CERCA = 0.10                 # a menos del 10 % de un umbral se avisa: la norma mide superficie construida
MALLA = (500.0, 0.6)         # contorno con otros recintos pegados por dentro (mm) en este tanto de su perímetro: son tabiques

USOS: Dict[str, str] = {
    "": "(sin decir)",
    "aparcamiento": "Aparcamiento",
    "vivienda": "Residencial Vivienda",
    "administrativo": "Administrativo",
    "docente": "Docente",
    "residencial_publico": "Residencial Público",
    "comercial": "Comercial",
    "publica_concurrencia": "Pública concurrencia",
    "hospitalario": "Hospitalario",
    "trasteros": "Trasteros de viviendas",
    "basuras": "Almacén de residuos",
    "contadores": "Contadores de electricidad o cuadros generales",
    "ct": "Centro de transformación",
    "grupo": "Grupo electrógeno",
    "maquinaria_ascensor": "Maquinaria de ascensores",
    "climatizacion": "Sala de máquinas de climatización",
    "calderas": "Sala de calderas",
    "cocina": "Cocina",
    "almacen": "Taller, archivo o almacén de combustibles",
    "lavanderia": "Lavandería, vestuario de personal o camerino",
    "bombas": "Sala de bombas contra incendios",
    "riti": "Recinto de telecomunicaciones",
    "extractores": "Sala de extractores",
    "escalera": "Escalera",
    "vestibulo": "Vestíbulo de independencia",
    "ascensor": "Ascensor o patinillo",
    "sin_riesgo": "Sin riesgo especial (del sector que lo rodea)",
}
#: usos que forman sector (tabla 1.1): m² construidos máximos; None = la tabla no da máximo o depende de otra cosa
SECTOR_MAX: Dict[str, Optional[float]] = {
    "aparcamiento": None, "vivienda": 2500.0, "administrativo": 2500.0, "docente": 4000.0,
    "residencial_publico": 2500.0, "comercial": 2500.0, "publica_concurrencia": 2500.0, "hospitalario": 2500.0}
#: tabla 1.2: uso → (bajo rasante, h ≤ 15, 15 < h ≤ 28, h > 28)
_A, _B = (120, 60, 90, 120), (120, 90, 120, 180)
SI_T12: Dict[str, Tuple[int, int, int, int]] = {
    "vivienda": _A, "residencial_publico": _A, "docente": _A, "administrativo": _A,
    "comercial": _B, "publica_concurrencia": _B, "hospitalario": _B, "aparcamiento": (120, 120, 120, 120)}
#: riesgo especial bajo en todo caso (tabla 2.1)
_BAJO_SIEMPRE = {"maquinaria_ascensor": "maquinaria de ascensores", "climatizacion": "sala de máquinas de climatización (RITE)"}
#: riesgo especial por superficie, volumen o potencia: (bajo desde, medio desde, alto desde, unidad)
_ESCALA = {"calderas": (70, 200, 600, "kW"), "cocina": (20, 30, 50, "kW"), "almacen": (100, 200, 400, "m³"),
           "lavanderia": (20, 100, 200, "m²")}
RIESGO = ("trasteros", "basuras", "contadores", "ct", "grupo") + tuple(_BAJO_SIEMPRE) + tuple(_ESCALA)
#: cuartos que el DB-SI no clasifica: el técnico dice si van dentro del sector que los rodea o aparte, y con qué EI
SIN_TABLA = ("bombas", "riti", "extractores")
EI_ELEGIBLES = (30, 45, 60, 90, 120, 180, 240)
#: qué puede haber al otro lado de una puerta que da a algo que el plano no deja reconocer
DETRAS: Dict[str, str] = {"": "(sin decir)", "vestibulo": "Vestíbulo de independencia", "escalera": "Escalera, sin vestíbulo",
                          "exterior": "Exterior", "otro": "Otro local"}

#: rótulo → uso; manda la primera que encaja
_RX = [(re.compile(rx), k) for rx, k in (
    (r"\bMAQUINARIA\b.*\bASCENSOR|\bASCENSOR\w*\b.*\bMAQUIN", "maquinaria_ascensor"),
    (r"\bVESTIBULO\b.*\bINDEPENDENCIA|\bVEST\.? ?IND", "vestibulo"),
    (r"\bESCALERA", "escalera"),
    (r"\bASCENSOR|\bPATINILLO", "ascensor"),
    (r"\bTRASTERO", "trasteros"),
    (r"\bBASURA|\bRESIDUO", "basuras"),
    (r"\bCONTADORES\b.*\b(ELEC|LUZ)|\bCGBT\b|\bCUADROS? GENERAL|\bCENTRALIZACION\b.*\bELEC", "contadores"),
    (r"\bCENTRO DE TRANSF|\bTRANSFORMADOR|\bC\.?T\.?\b$", "ct"),
    (r"\bGRUPO ELECTR|\bG\.? ?ELECTROGENO", "grupo"),
    (r"\bBOMBAS\b.*\b(INCENDIO|PCI)|\bPCI\b", "bombas"), (r"\bRIT[ISUM]\b|\bTELECOM", "riti"),
    (r"\bEXTRACTOR|\bSALA DE VENTILADOR|\bCUARTO DE VENTILA", "extractores"),
    (r"\bCALDERA", "calderas"),
    (r"\bCLIMATIZACION|\bSALA DE MAQUINAS\b", "climatizacion"),
    (r"\bALMACEN|\bARCHIVO|\bTALLER", "almacen"),
    (r"\bLAVANDERIA|\bVESTUARIO", "lavanderia"),
    (r"\bGARAJE|\bAPARCAMIENTO|\bPARKING", "aparcamiento"),
    (r"\bOFICINA", "administrativo"), (r"\bAULA", "docente"), (r"\bLOCAL COMERCIAL|\bTIENDA", "comercial"),
    (r"\bVIVIENDA", "vivienda"))]


def uso_rotulo(texto: str) -> str:
    """Uso que dice un rótulo (clave de :data:`USOS`); '' si no lo dice. Un cuarto de contadores de agua no es de riesgo."""
    t = arq.norm(texto or "")
    return next((k for rx, k in _RX if rx.search(t)), "")


@dataclass
class Datos:
    """Lo que hay que preguntar del edificio; None o '' = no se ha dicho."""
    uso_principal: str = ""
    bajo_rasante: Optional[bool] = None
    altura_evacuacion_m: Optional[float] = None
    rociadores: Optional[bool] = None
    altura_libre_m: float = 0.0


@dataclass
class Sala:
    """Un recinto del plano."""
    n: int
    contorno: List[Pt]
    nombre: str = ""
    uso: str = ""
    porque: str = ""
    bruta: float = 0.0           # m² del contorno
    neta: float = 0.0            # m² sin los recintos que contiene
    supuesto: bool = False       # el uso lo supone RedAire por la forma
    malla: bool = False          # no es un local: contorno exterior de los tabiques de un núcleo o de un bloque

    def __post_init__(self):
        xs, ys = [p[0] for p in self.contorno], [p[1] for p in self.contorno]
        self.caja = (min(xs), min(ys), max(xs), max(ys))

    def contiene(self, p: Pt) -> bool:
        """¿Está el punto dentro del contorno?"""
        c = self.caja
        return c[0] <= p[0] <= c[2] and c[1] <= p[1] <= c[3] and arq.point_in_polygon(p, self.contorno)


@dataclass
class Puerta:
    """Una puerta y los recintos que une (None: lo de ese lado no se ha reconocido)."""
    punto: Pt
    a: Optional[int]
    b: Optional[int]
    hacia: Pt = (0.0, 0.0)       # hacia el lado que no se reconoce
    dice: str = ""               # lo que dice el técnico que hay en ese lado (clave de DETRAS)

    @property
    def sala(self) -> Optional[int]:
        """La sala conocida de una puerta con un lado sin reconocer; None si se reconocen los dos."""
        return (self.a or self.b) if self.a is None or self.b is None else None


@dataclass
class Zona:
    """Un sector, local de riesgo especial, escalera o vestíbulo propuesto. ``dentro`` y ``ei_tecnico`` los elige el técnico."""
    n: int
    uso: str
    salas: List[int]
    clase: str = ""              # sector | riesgo | aparte | escalera | vestibulo | hueco | nada | duda
    nivel: str = ""              # bajo | medio | alto | PENDIENTE (riesgo especial)
    ei: int = 0                  # minutos; 0 = no se sabe o no se pide
    puertas: str = ""
    vestibulo: bool = False      # cada comunicación con el resto necesita vestíbulo
    util_m2: float = 0.0
    construida_m2: float = 0.0   # útil más los tabiques de dentro (aproximada)
    porque: str = ""
    fuente: str = ""
    dudas: List[str] = field(default_factory=list)
    dato: float = 0.0            # kW, kVA o m³ que escribe el técnico cuando la tabla los pide
    dentro: bool = False         # va dentro del sector que la rodea
    ei_tecnico: int = 0          # EI que pone el técnico; 0 = la de la norma
    parte_de: Optional[int] = None     # zona a la que pertenece si va dentro de otra

    @property
    def nombre(self) -> str:
        """«S-1 Aparcamiento», «R-2 Trasteros de viviendas»…"""
        letra = {"sector": "S", "riesgo": "R", "aparte": "C", "escalera": "E", "vestibulo": "V"}.get(self.clase, "Z")
        return f"{letra}-{self.n} {USOS.get(self.uso) if self.uso else 'Uso por decir'}"

    @property
    def resistencia(self) -> str:
        """«EI 120», o «PENDIENTE» si la zona la necesita y no se sabe."""
        return f"EI {self.ei}" if self.ei else ("PENDIENTE" if self.clase in ("sector", "riesgo", "escalera") else "")


@dataclass
class Limite:
    """Un tramo de pared entre dos zonas."""
    a: Pt
    b: Pt
    zona: int
    otra: Optional[int]          # None: al otro lado no hay nada reconocido
    ei: int                      # 0: hace falta y no se sabe cuál


# ------------------------------------------------------------------ recintos y puertas
def salas_de(contornos: Sequence[Sequence[Pt]], nombres: Sequence[str] = ()) -> List[Sala]:
    """Salas a partir de contornos que pueden contener otros (un garaje con los núcleos dentro). Descuenta de
    cada sala las que contiene y señala (``malla``) los contornos que son los tabiques de un núcleo o de un bloque."""
    from .plano_locales import punto_dentro
    todos = [(list(c), arq.polygon_area(c) / 1e6, punto_dentro(c)) for c in contornos]
    hijos: Dict[int, List[int]] = {i: [] for i in range(len(todos))}
    for i, (_c, a, p) in enumerate(todos):
        padres = [j for j, (d, b, _q) in enumerate(todos) if j != i and b > a and arq.point_in_polygon(p, d)]
        if padres:
            hijos[min(padres, key=lambda j: todos[j][1])].append(i)
    out = []
    for i, (c, a, _p) in enumerate(todos):
        dentro = sum(todos[k][1] for k in hijos[i])
        malla = bool(hijos[i]) and _es_malla(c, [todos[k][0] for k in hijos[i]])
        out.append(Sala(0, c, "" if malla or i >= len(nombres) else nombres[i], bruta=a, neta=a - dentro, malla=malla))
    out.sort(key=lambda s: s.malla)                        # las mallas, al final: los números son de los locales
    for i, s in enumerate(out):
        s.n = i + 1
    return out


def es_pared(c: Sequence[Pt]) -> bool:
    """¿Es el hueco entre las dos caras de una pared y no un local? (menos de GRUESO_MM de ancho medio)"""
    per = sum(math.dist(a, b) for a, b in zip(c, list(c[1:]) + [c[0]]))
    return per <= 0 or 2.0 * arq.polygon_area(c) / per < GRUESO_MM


def dibujos(contornos: Sequence[Sequence[Pt]], hueco: float = 5000.0) -> List[List[int]]:
    """Índices de los contornos de cada dibujo separado del plano (muchos planos traen la planta dos veces: arquitectura e
    instalación), de mayor a menor superficie. Los de menos de un quinto del mayor no cuentan."""
    grupos: List[Tuple[List[float], List[int]]] = []
    for i, c in enumerate(contornos):
        caja, idx = [min(p[0] for p in c), min(p[1] for p in c), max(p[0] for p in c), max(p[1] for p in c)], [i]
        otra = True
        while otra:                                        # al crecer la caja puede tocar otro grupo
            otra = False
            for g in list(grupos):
                b = g[0]
                if caja[0] - hueco <= b[2] and b[0] <= caja[2] + hueco and caja[1] - hueco <= b[3] and b[1] <= caja[3] + hueco:
                    caja = [min(caja[0], b[0]), min(caja[1], b[1]), max(caja[2], b[2]), max(caja[3], b[3])]
                    idx, otra = idx + g[1], True
                    grupos.remove(g)
        grupos.append((caja, idx))

    def m2(g):
        return max(arq.polygon_area(contornos[i]) for i in g[1])
    grupos.sort(key=m2, reverse=True)
    return [sorted(g[1]) for g in grupos if m2(g) >= 0.2 * m2(grupos[0])]


def locales(salas: Sequence[Sala]) -> List[Sala]:
    """Las salas que son locales (sin las mallas de tabiques)."""
    return [s for s in salas if not s.malla]


def _es_malla(c: List[Pt], dentro: Sequence[Sequence[Pt]]) -> bool:
    """¿Es el contorno exterior de un grupo de recintos (sus tabiques) y no un local que los rodea?"""
    pegado = total = 0.0
    for a, b, n in _tramos(Sala(0, c)):
        m, largo = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.dist(a, b)
        total += largo
        if any(arq.point_in_polygon((m[0] - n[0] * d, m[1] - n[1] * d), h) for h in dentro
               for d in (MALLA[0] / 4, MALLA[0] / 2, MALLA[0])):
            pegado += largo
    return pegado > MALLA[1] * total


def sala_en(p: Pt, salas: Sequence[Sala]) -> Optional[int]:
    """Número de la sala más pequeña que contiene el punto; None en la pared de un núcleo o de un bloque."""
    mejor = None
    for s in salas:
        if (mejor is None or s.bruta < mejor.bruta) and s.contiene(p):
            mejor = s
    return mejor.n if mejor and not mejor.malla else None


def _mira(p: Pt, n: Pt, salas: Sequence[Sala], desde: float = PASO_MM) -> Tuple[Optional[int], float]:
    """Primera sala que se encuentra desde ``p`` hacia ``n`` cruzando la pared, y a qué distancia."""
    d = desde
    while d <= MURO_MM:
        k = sala_en((p[0] + n[0] * d, p[1] + n[1] * d), salas)
        if k is not None:
            return k, d
        d += PASO_MM
    return None, MURO_MM


def puertas_de(polylines: Iterable[Sequence[Pt]], salas: Sequence[Sala]) -> List[Puerta]:
    """Puertas del plano (arcos) con las salas de cada lado. De las dos posiciones de la hoja vale la que separa dos salas
    cruzando menos pared; las que no separan nada se descartan."""
    out: List[Puerta] = []
    for pl in polylines:
        arco = arq._door_arc(pl)
        if not arco:
            continue
        c, r = arco
        mejor = None
        for e in (pl[0], pl[-1]):
            m, n = ((c[0] + e[0]) / 2, (c[1] + e[1]) / 2), (-(e[1] - c[1]) / r, (e[0] - c[0]) / r)
            a, da = _mira(m, n, salas)
            b, db = _mira(m, (-n[0], -n[1]), salas)
            if a == b:
                continue
            nota = (a is None or b is None, da + db)
            if mejor is None or nota < mejor[0]:
                mejor = (nota, Puerta(m, a, b, n if a is None else (-n[0], -n[1]) if b is None else (0.0, 0.0)))
        if mejor and not any(math.dist(mejor[1].punto, q.punto) < 200.0 for q in out):
            out.append(mejor[1])
    return out


def recupera(puertas: Sequence[Puerta], salas: Sequence[Sala], recinto_en: Callable[[Pt], Optional[Sequence[Pt]]]
             ) -> List[List[Pt]]:
    """Recintos pequeños que no estaban entre las salas y a los que da una puerta (vestíbulos previos sin su contorno de
    superficie). ``recinto_en(p)``: contorno cerrado alrededor de un punto, leído de los muros, o None."""
    from .plano_locales import punto_dentro
    out: List[List[Pt]] = []
    for p in puertas:
        if p.sala is None:
            continue
        for d in (500.0, 900.0, 1300.0):
            q = (p.punto[0] + p.hacia[0] * d, p.punto[1] + p.hacia[1] * d)
            if sala_en(q, salas) is not None or any(arq.point_in_polygon(q, c) for c in out):
                break
            c = recinto_en(q)
            if not c or not 1.0 <= arq.polygon_area(c) / 1e6 <= VESTIBULO_M2:
                continue
            if sala_en(punto_dentro(c), salas) is None and not any(arq.point_in_polygon(punto_dentro(s.contorno), c)
                                                                   for s in salas):
                out.append(list(c))
                break
    return out


# ------------------------------------------------------------------ usos y agrupación
def _vecinas(puertas: Sequence[Puerta]) -> Dict[int, List[Optional[int]]]:
    v: Dict[int, List[Optional[int]]] = {}
    for p in puertas:
        if p.a is not None:
            v.setdefault(p.a, []).append(p.b)
        if p.b is not None:
            v.setdefault(p.b, []).append(p.a)
    return v


def reconoce(salas: Sequence[Sala], puertas: Sequence[Puerta], plazas: Sequence[Pt] = (),
             nucleos: Sequence[Tuple[str, Pt]] = ()) -> None:
    """Pone ``uso`` a cada sala: por su rótulo, por las plazas y núcleos que tiene dentro o, sin rótulo, por su forma (y
    entonces queda ``supuesto``). ``nucleos``: [(«escalera» | «ascensor» | «patinillo», centro)]."""
    por, ve = {s.n: s for s in locales(salas)}, _vecinas(puertas)
    cuenta: Dict[int, int] = {}
    for p in plazas:
        k = sala_en(p, salas)
        if k:
            cuenta[k] = cuenta.get(k, 0) + 1
    for s in locales(salas):
        if s.uso:
            continue
        s.uso, s.porque = uso_rotulo(s.nombre), f"rótulo «{s.nombre}»"
        if not s.uso and cuenta.get(s.n, 0) >= PLAZAS_MIN:
            s.uso, s.porque = "aparcamiento", f"tiene {cuenta[s.n]} plazas"
        if not s.uso:
            s.porque = ""
    for tipo, c in nucleos:
        k = sala_en(c, salas)
        if k and not por[k].uso and por[k].neta <= 60.0:
            por[k].uso, por[k].supuesto = ("escalera" if tipo == "escalera" else "ascensor"), True
            por[k].porque = f"el plano tiene ahí: {tipo}"
    # pasillo con varias puertas a cuartos pequeños sin rótulo o a trasteros: un bloque de trasteros
    def chico(k):
        s = por.get(k)
        return s is not None and (s.uso == "trasteros" or (not s.uso and not s.nombre and len(ve.get(k, [])) == 1
                                                          and TRASTERO_M2[0] <= s.neta <= TRASTERO_M2[1]))
    for s in locales(salas):
        if s.uso and s.uso != "trasteros":
            continue
        cuartos = {k for k in ve.get(s.n, []) if k is not None and chico(k)}
        if len(cuartos) >= TRASTEROS_MIN:
            for k in cuartos | {s.n}:
                if not por[k].uso:
                    por[k].uso, por[k].supuesto, por[k].porque = "trasteros", True, "cuartos pequeños a un mismo pasillo"
    # recinto pequeño de paso entre el garaje y otra cosa, o entre un bloque de trasteros y otra zona
    for s in locales(salas):
        if s.uso or s.neta > VESTIBULO_M2:
            continue
        lados = {k for k in ve.get(s.n, [])}
        usos = {por[k].uso for k in lados if k is not None}
        if len(lados) >= 2 and usos & {"aparcamiento", "trasteros", "escalera"}:
            s.uso, s.supuesto, s.porque = "vestibulo", True, f"recinto de paso con {len(ve[s.n])} puertas"


def agrupa(salas: Sequence[Sala], puertas: Sequence[Puerta]) -> List[Zona]:
    """Zonas de una planta: los trasteros unidos por sus puertas, cada uso de sector junto y lo demás, sala a sala. Primero
    los sectores, luego el riesgo especial y al final escaleras, vestíbulos y lo que no se sabe qué es."""
    por = {s.n: s for s in locales(salas)}
    raiz = {s.n: s.n for s in locales(salas)}

    def r(k):
        while raiz[k] != k:
            k = raiz[k]
        return k
    for p in puertas:
        if p.a and p.b and por[p.a].uso == por[p.b].uso == "trasteros":
            raiz[r(p.a)] = r(p.b)
    primero: Dict[str, int] = {}
    for s in locales(salas):
        if s.uso in SECTOR_MAX and s.uso != "aparcamiento":
            raiz[r(s.n)] = r(primero.setdefault(s.uso, s.n))
    grupos: Dict[int, List[int]] = {}
    for s in locales(salas):
        grupos.setdefault(r(s.n), []).append(s.n)
    zs = [Zona(0, por[g[0]].uso, g) for g in grupos.values()]

    def orden(z):
        t = 0 if z.uso in SECTOR_MAX else 1 if z.uso in RIESGO + SIN_TABLA else 2 if z.uso == "escalera" else \
            3 if z.uso == "vestibulo" else 4
        return t, -sum(por[k].neta for k in z.salas)
    zs.sort(key=orden)
    for i, z in enumerate(zs):
        z.n = i + 1
    return zs


def une(zonas: Sequence[Zona], grupos: Dict[int, int]) -> List[Zona]:
    """Junta zonas: {número de zona: número de la zona con la que va}. Solo si tienen el mismo uso."""
    por = {z.n: z for z in zonas}
    fuera = set()
    for n, m in grupos.items():
        if n == m or n not in por or m not in por or n in fuera or m in fuera:
            continue
        if por[n].uso != por[m].uso:
            raise ValueError(f"La zona {n} y la {m} no tienen el mismo uso: no pueden ser la misma.")
        por[m].salas += por[n].salas
        fuera.add(n)
    return [z for z in zonas if z.n not in fuera]


# ------------------------------------------------------------------ lo que pide la norma
def _tramos(s: Sala, paso: float = 500.0) -> Iterable[Tuple[Pt, Pt, Pt]]:
    """Trozos de pared de la sala, de ``paso`` mm como mucho, con su normal hacia fuera."""
    c = s.contorno
    sgn = 1.0 if sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(c, c[1:] + c[:1])) > 0 else -1.0
    for p, q in zip(c, list(c[1:]) + [c[0]]):
        d = math.dist(p, q)
        if d < 1.0:
            continue
        n = ((q[1] - p[1]) / d * sgn, -(q[0] - p[0]) / d * sgn)
        k = max(1, math.ceil(d / paso))
        for i in range(k):
            yield ((p[0] + (q[0] - p[0]) * i / k, p[1] + (q[1] - p[1]) * i / k),
                   (p[0] + (q[0] - p[0]) * (i + 1) / k, p[1] + (q[1] - p[1]) * (i + 1) / k), n)


def _ei_t12(uso: str, d: Datos) -> Tuple[int, str]:
    """(EI de la tabla 1.2, lo que falta por saber)."""
    fila = SI_T12[uso]
    h = d.altura_evacuacion_m
    if d.bajo_rasante:
        if fila is _B and h is None:
            return 120, "altura de evacuación del edificio: si pasa de 28 m, EI 180 (tabla 1.2, nota 5)"
        return (180 if fila is _B and (h or 0) > 28 else 120), ""
    if len(set(fila)) == 1:
        return fila[0], ""
    if d.bajo_rasante is None or h is None:
        return 0, "altura de evacuación del edificio y si la planta está bajo rasante: de ellas sale la EI"
    return fila[1 if h <= 15 else 2 if h <= 28 else 3], ""


def _riesgo(z: Zona, d: Datos) -> None:
    """Nivel de la tabla 2.1 y condiciones de la 2.2."""
    if z.uso in _BAJO_SIEMPRE:
        nivel, porque = "bajo", _BAJO_SIEMPRE[z.uso] + ": en todo caso"
    elif z.uso in _ESCALA:
        lo, mid, hi, ud = _ESCALA[z.uso]
        x = z.dato
        if not x and ud == "m²":
            x = z.construida_m2
        if not x and ud == "m³" and d.altura_libre_m:
            x = z.construida_m2 * d.altura_libre_m
        if not x:
            nivel, porque = "PENDIENTE", f"depende de {'la potencia (kW)' if ud == 'kW' else 'el volumen (m³)'}"
            z.dudas.append("escribe " + ("la potencia, en kW" if ud == "kW" else "el volumen, en m³, o la altura libre"))
        else:
            nivel, porque = L._by(round(x, 1), (lo, mid, hi), ud, USOS[z.uso].lower() + ":")
    else:
        f = L.fire_risk(L.Room(z.nombre, z.uso, area=round(z.construida_m2, 1), kva=z.dato if z.uso == "ct" else 0.0))
        nivel, porque = f.level, f.why
        if nivel == "PENDIENTE":
            z.dudas.append(f.why)
        for u in {"trasteros": (50, 100, 500), "basuras": (5, 15, 30)}.get(z.uso, ()):
            if abs(z.construida_m2 - u) <= CERCA * u:
                z.dudas.append(f"está cerca del límite de {u} m²: compruébalo con la superficie construida del proyecto")
    z.nivel, z.porque, z.fuente = nivel, porque, SRC_T21
    if nivel in L.SI_T22:
        z.ei, z.puertas, z.vestibulo = L.SI_T22[nivel]
    z.clase = "riesgo" if nivel else "nada"


def _anfitrionas(zonas: Sequence[Zona], por: Dict[int, Sala], de: Dict[int, Zona], salas: Sequence[Sala],
                 puertas: Sequence[Puerta]) -> None:
    """Pone ``parte_de`` a las zonas que van dentro de otra: la de su puerta o, sin puerta, la que más pared comparte."""
    for z in zonas:
        z.parte_de = None
    sueltas = [z for z in zonas if z.dentro or z.uso == "sin_riesgo"]

    def vale(o):
        return o is not None and o not in sueltas and (o.uso in SECTOR_MAX or o.uso in RIESGO)
    for z in sueltas:
        peso: Dict[int, float] = {}
        for p in puertas:
            for a, b in ((p.a, p.b), (p.b, p.a)):
                if a in z.salas and vale(de.get(b)):
                    peso[de[b].n] = peso.get(de[b].n, 0.0) + 1e9 * (1 if de[b].uso in SECTOR_MAX else 0.5)
        if not peso:
            for k in z.salas:
                for a, b, n in _tramos(por[k]):
                    o, _g = _mira(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), n, salas)
                    if o is not None and vale(de.get(o)):
                        peso[de[o].n] = peso.get(de[o].n, 0.0) + math.dist(a, b)
        if peso:
            z.parte_de = max(peso, key=lambda k: peso[k])


def evalua(zonas: Sequence[Zona], salas: Sequence[Sala], puertas: Sequence[Puerta], d: Datos) -> List[Zona]:
    """Rellena clase, EI, puertas, motivo y dudas de cada zona según su uso. Se puede repetir al cambiar un uso o un dato."""
    por = {s.n: s for s in locales(salas)}
    de = {k: z for z in zonas for k in z.salas}
    _anfitrionas(zonas, por, de, salas, puertas)
    nombre_de = {z.n: z for z in zonas}
    for z in zonas:
        z.clase = z.nivel = z.puertas = z.porque = z.fuente = ""
        z.ei, z.vestibulo, z.dudas = 0, False, []
        z.util_m2 = sum(por[k].neta for k in z.salas)
        tab = 0.0
        if len(z.salas) > 1:
            for k in z.salas:
                for a, b, n in _tramos(por[k]):
                    o, g = _mira(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), n, salas)
                    if o != k and o in z.salas:
                        tab += math.dist(a, b) * g / 2e6
        metida = [o for o in zonas if o.parte_de == z.n]
        z.util_m2 += sum(por[k].neta for o in metida for k in o.salas)
        z.construida_m2 = z.util_m2 + tab
        if any(por[k].supuesto and por[k].uso == z.uso for k in z.salas):
            z.dudas.append(f"uso supuesto ({next(por[k].porque for k in z.salas if por[k].supuesto)}): confírmalo")
        m2 = z.construida_m2
        if z.dentro or z.uso == "sin_riesgo":
            z.clase = "nada"
            if z.parte_de is None:
                z.porque = "sin riesgo especial, lo dice el técnico"
                z.dudas.append("no encuentro el sector que lo rodea")
            else:
                z.porque = f"dentro de la zona {z.parte_de}, {USOS[nombre_de[z.parte_de].uso]}: lo dice el técnico"
            if z.uso in RIESGO:
                z.dudas.append("la tabla 2.1 puede darlo por local de riesgo especial, y entonces va aparte: compruébalo")
        elif z.uso == "aparcamiento" and m2 <= 100.0:
            z.clase, z.nivel, (z.ei, z.puertas, z.vestibulo) = "riesgo", "bajo", L.SI_T22["bajo"]
            z.porque, z.fuente = f"aparcamiento de {m2:.0f} m² ≤ 100", SRC_T21
        elif z.uso in SECTOR_MAX:
            z.clase, z.fuente = "sector", f"{SRC_T11}; {SRC_T12}"
            z.ei, falta = _ei_t12(z.uso, d)
            if falta:
                z.dudas.append(falta)
            if z.ei:
                z.puertas = f"EI2 {z.ei // 2}-C5, o 2 × EI2 {max(30, z.ei // 4)}-C5 con vestíbulo de independencia"
            if z.uso == "aparcamiento":
                z.porque, z.vestibulo = "aparcamiento de más de 100 m² integrado en un edificio con otros usos", True
                z.puertas = f"2 × EI2 {max(30, z.ei // 4)}-C5 con vestíbulo de independencia"
                if not d.uso_principal:
                    z.dudas.append("uso principal del edificio: si es solo aparcamiento, no hace falta separarlo de otros usos")
            else:
                mx = SECTOR_MAX[z.uso] * (2 if d.rociadores else 1)
                z.porque = f"{m2:.0f} m² en esta planta; un sector admite hasta {mx:.0f} m²"
                if m2 > mx:
                    z.dudas.append(f"pasa del máximo: al menos {math.ceil(m2 / mx)} sectores"
                                   + ("" if d.rociadores else ", o rociadores, que lo duplican"))
                z.dudas.append("el límite cuenta todas las plantas del sector, no solo esta")
        elif z.uso in RIESGO:
            _riesgo(z, d)
        elif z.uso in SIN_TABLA:
            z.clase = "aparte" if z.ei_tecnico else "duda"
            z.porque = f"{USOS[z.uso].lower()}: la tabla 2.1 no la incluye" if z.uso != "riti" else \
                "los recintos de telecomunicaciones no están en la tabla 2.1"
            z.fuente = SRC_T21
            if not z.ei_tecnico:
                z.dudas.append("no está en la tabla 2.1: di si va dentro del sector que lo rodea o aparte, y con qué EI")
        elif z.uso == "escalera":
            z.clase = "escalera"
        elif z.uso == "vestibulo":
            z.clase, z.ei, z.puertas = "vestibulo", 120, "EI2 30-C5 como mínimo en cada puerta"
            z.porque, z.fuente = "paso entre zonas separadas", SRC_VEST
        elif z.uso == "ascensor":
            z.clase, z.porque, z.fuente = "hueco", "hueco vertical", SRC_ASC
            z.dudas.append("si comunica sectores distintos, va compartimentado")
        else:
            z.clase = "duda"
            z.dudas.append("sin rótulo que diga qué es: elige su uso" if not por[z.salas[0]].nombre else
                           f"no sé qué uso es «{por[z.salas[0]].nombre}»: elígelo")
        if z.ei_tecnico and z.clase != "nada":
            if z.ei > z.ei_tecnico:
                z.dudas.append(f"has puesto EI {z.ei_tecnico} y la norma pide EI {z.ei}")
            z.ei = z.ei_tecnico
            if z.clase == "duda" and z.uso:
                z.clase = "aparte"
            z.porque = (z.porque + "; " if z.porque else "") + f"EI {z.ei} puesta por el técnico"
    for z in zonas:                                        # puertas entre zonas
        toca = [(de.get(a), de.get(b)) for p in puertas for a, b in ((p.a, p.b), (p.b, p.a))
                if a in z.salas and b not in z.salas]
        otras = [o for _z, o in toca if o is not None]
        if z.uso == "escalera":
            garaje = any(o.uso == "aparcamiento" for o in otras) or any(
                o.uso == "vestibulo" and any(de[k].uso == "aparcamiento" for p in puertas for h, k in ((p.a, p.b), (p.b, p.a))
                                             if h in o.salas and k in de) for o in otras)
            if garaje:
                z.ei, z.vestibulo, z.fuente = z.ei_tecnico or 120, True, f"{SRC_T51}; {SRC_VEST}"
                z.porque = "sirve a un aparcamiento: especialmente protegida"
                z.puertas = "vestíbulo de independencia en cada acceso"
            else:
                z.porque, z.fuente = "depende del uso, la altura de evacuación y las personas", SRC_T51
                z.dudas.append("tipo de protección de la escalera: dilo tú con la tabla 5.1")
        if z.vestibulo and z.clase in ("riesgo", "escalera", "sector"):
            directas = sorted({o.n for o in otras if o.uso != "vestibulo" and o.parte_de != z.n})
            if z.clase != "sector" and directas:
                z.dudas.append("necesita vestíbulo y veo puerta directa a la zona " + ", ".join(map(str, directas)))
            if z.clase == "sector" and directas:
                z.dudas.append("veo puerta directa, sin vestíbulo, a la zona " + ", ".join(map(str, directas))
                               + ": si es de otro uso, la tabla 1.1 pide vestíbulo de independencia")
            if z.clase != "sector" and not toca:
                z.dudas.append("no encuentro su puerta en el plano")
            sin = [p for p in puertas if p.sala in z.salas]
            n = sum(1 for p in sin if p.dice in ("", "otro"))
            if n:
                z.dudas.append(("una de sus puertas da" if n == 1 else f"{n} de sus puertas dan")
                               + " a algo que no reconozco: ¿es un vestíbulo de independencia?")
            if any(p.dice == "escalera" for p in sin):
                z.dudas.append("una puerta da a una escalera sin vestíbulo, y lo necesita")
        if z.uso == "vestibulo":
            sirve = sorted({o.n for o in otras})
            if len(sirve) > 2:
                z.dudas.append("sirve a las zonas " + ", ".join(map(str, sirve)) + ": comprueba que puede compartirse")
            elif len(sirve) < 2:
                z.dudas.append("solo le veo puerta a una zona reconocida")
    sueltos = {}
    for z in zonas:
        if z.uso == "trasteros":
            sueltos.setdefault("trasteros", []).append(z)
    for zs in sueltos.values():                            # bloques de trasteros que comparten vestíbulo
        for z in zs:
            for v in zonas:
                if v.uso != "vestibulo":
                    continue
                con = {de[k].n for p in puertas for h, k in ((p.a, p.b), (p.b, p.a)) if h in v.salas and k in de}
                junto = sorted(o.n for o in zs if o is not z and {o.n, z.n} <= con)
                if junto:
                    z.dudas.append("comparte vestíbulo con la zona " + ", ".join(map(str, junto))
                                   + ": ¿es la misma zona de trasteros? Cambia el nivel si se suman")
    return list(zonas)


def limites(zonas: Sequence[Zona], salas: Sequence[Sala]) -> List[Limite]:
    """Tramos de pared que separan zonas, una sola vez cada uno (los da la sala más pequeña), con la EI mayor de las dos."""
    por, num = {s.n: s for s in locales(salas)}, {z.n: z for z in zonas}
    de = {k: num.get(z.parte_de, z) for z in zonas for k in z.salas}      # lo que va dentro de un sector es ese sector
    out: List[Limite] = []
    for y in zonas:
        for k in y.salas:
            s, z = por[k], de[k]
            for a, b, n in _tramos(s):
                o, _g = _mira(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), n, salas)
                if o == k:
                    continue
                w = de.get(o) if o is not None else None
                if w is z or (w is not None and (por[o].bruta, o) < (s.bruta, k)):
                    continue
                ei = max(z.ei, w.ei if w else 0)
                if not ei and "PENDIENTE" not in (z.resistencia, w.resistencia if w else ""):
                    continue
                u = out[-1] if out else None
                if u and u.zona == z.n and u.otra == (w.n if w else None) and u.ei == ei and math.dist(u.b, a) < 1.0 and \
                        abs((u.b[0] - u.a[0]) * (b[1] - a[1]) - (u.b[1] - u.a[1]) * (b[0] - a[0])) \
                        < 1e-3 * math.dist(u.a, u.b) * math.dist(a, b):
                    u.b = b
                else:
                    out.append(Limite(a, b, z.n, w.n if w else None, ei))
    return out


def propone(contornos: Sequence[Sequence[Pt]], nombres: Sequence[str], hojas: Iterable[Sequence[Pt]], d: Datos,
            plazas: Sequence[Pt] = (), nucleos: Sequence[Tuple[str, Pt]] = ()
            ) -> Tuple[List[Sala], List[Puerta], List[Zona]]:
    """La propuesta entera de una planta: salas, puertas y zonas ya evaluadas. ``hojas``: líneas de las capas de puertas."""
    salas = salas_de(contornos, nombres)
    puertas = puertas_de(hojas, salas)
    reconoce(salas, puertas, plazas, nucleos)
    return salas, puertas, evalua(agrupa(salas, puertas), salas, puertas, d)


def texto(zonas: Sequence[Zona]) -> str:
    """La propuesta en palabras, con lo que queda en duda."""
    out = [AVISO]
    for z in zonas:
        t = f"{z.nombre}: {z.util_m2:.0f} m² útiles"
        if z.clase == "riesgo":
            t += f", riesgo especial {z.nivel}"
        if z.resistencia:
            t += f", {z.resistencia}"
        out.append(t + (f" ({z.porque})" if z.porque else "") + ".")
        out += [f"    ? {x}" for x in z.dudas]
    return "\n".join(out)
