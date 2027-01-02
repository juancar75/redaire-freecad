# SPDX-License-Identifier: GPL-3.0-or-later
"""Del plano de arquitectura y la lista de cargas a la propuesta completa de suelo radiante. Sin FreeCAD ni Qt.

Juancar (2026-12-31): «si ves un plano de arquitectura y te doy las cargas te encargas de todo». El recorrido:

1. :func:`leer`: salas, puertas (y a qué dos salas dan), ventanas y muebles fijos de cocinas y baños.
2. :func:`lee_cargas`: la lista de cargas (CSV o Excel) y :func:`casa`: cada carga con su sala.
3. :func:`propon`: qué salas llevan tubo, paso, por dónde entra y dónde va el colector.
4. :func:`ajusta`: más circuitos en las salas cuyo tubo pierda más de lo que recomienda el fabricante.

Nada se supone en silencio: lo que falta para seguir sale en ``Propuesta.dudas`` y lo que se ha decidido, en ``avisos``. Los
criterios (``DEFAULTS``) son HIPÓTESIS editables, no exigencias de norma. Coordenadas del plano, en mm.
"""
from __future__ import annotations

import csv
import dataclasses
import io
import itertools
import math
import re
import zipfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple
from xml.etree import ElementTree

from redaire.core import arq, plano_locales

from . import suelo_calculo as calc
from . import suelo_regulacion as reg
from . import suelo_trazado as tz

Pt = Tuple[float, float]
MOJADOS = ("bano", "aseo")
#: salas que no llevan circuito propio aunque salgan en las cargas: las calientan los tubos que pasan
DE_PASO = ("paso",)
SIN_SUELO = ("", "lavadero")                       # terrazas, trasteros…
DEFAULTS = {"pasos": (100.0, 150.0, 200.0), "paso": 150.0, "paso_mojado": 100.0, "ventana_min": 2000.0, "salidas_max": 12,
            "separa_mueble": 40.0, "t_interior": 20.0, "t_bano": 24.0, "candidatos": 5}


@dataclass
class Puerta:
    """Una puerta: su centro y las dos salas que une (número, o ``None`` si es el exterior)."""
    centro: Pt
    ancho: float
    lados: Tuple[Optional[int], ...]


@dataclass
class SalaPlano:
    """Una sala leída del plano y lo que se propone para ella."""
    n: int
    nombre: str
    tipo: Optional[str]
    contorno: List[Pt]
    area_m2: float
    puertas: List[Puerta] = field(default_factory=list)
    ventanas: List[Tuple[Pt, Pt]] = field(default_factory=list)
    muebles: List[List[Pt]] = field(default_factory=list)
    carga_W: Optional[float] = None
    t_interior: Optional[float] = None
    # propuesta
    r_acabado: Optional[float] = None
    con_suelo: bool = False
    entrada: Optional[Pt] = None
    paso: float = 0.0
    ventanal: str = "Ninguna"
    paso_ventanal: float = 0.0
    termostato: Optional[Tuple[Pt, Pt]] = None           # punto de la pared y sentido hacia dentro
    circuitos: int = 0                                   # 0: los que hagan falta por longitud de tubo


@dataclass
class Carga:
    """Una fila de la lista de cargas."""
    nombre: str
    W: float
    por_m2: bool = False
    t_interior: Optional[float] = None


@dataclass
class ColectorPlano:
    """Un colector propuesto y las salas que lleva (su número)."""
    punto: Pt
    sentido: Pt
    salas: List[int] = field(default_factory=list)


@dataclass
class Propuesta:
    """Lo que se va a dibujar."""
    salas: List[SalaPlano]
    colector: Optional[Pt] = None                        # el primero de ``colectores``
    sentido: Pt = (1.0, 0.0)
    colectores: List[ColectorPlano] = field(default_factory=list)
    muros: List[Tuple[Pt, Pt]] = field(default_factory=list)
    dudas: List[str] = field(default_factory=list)
    avisos: List[str] = field(default_factory=list)


# ------------------------------------------------------------------ plano
def _puertas(polilineas) -> List[Tuple[Pt, Pt]]:
    """Hueco de cada puerta, de jamba a jamba; las de dos hojas, juntas."""
    rectas = [pl for pl in polilineas if not arq._door_arc(pl)]
    nuevas = arq.close_doors(polilineas)[0][len(arq._segments(rectas)):]
    por_bisagra: Dict[Pt, List] = {}
    for a, b in nuevas:
        por_bisagra.setdefault((round(a[0]), round(a[1])), []).append((a, b))
    out = [v[0] for v in por_bisagra.values() if len(v) == 1]       # sin hoja dibujada no se sabe cuál es: no se inventa
    i = 0
    while i < len(out):
        for j in range(i + 1, len(out)):
            if math.dist(out[i][1], out[j][1]) < 120.0:            # dos hojas que se encuentran en el centro
                out[i] = (out[i][0], out[j][0])
                del out[j]
                break
        i += 1
    return out


def _sala_en(p: Pt, salas) -> Optional[int]:
    return next((s.n for s in salas if tz.dentro(p, s.contorno)), None)


def _muebles(d, capas) -> List[Tuple[float, float, float, float]]:
    """Cajas de lo dibujado en las capas de mobiliario: líneas que se tocan, juntas."""
    cajas = [[min(p[0] for p in pl), min(p[1] for p in pl), max(p[0] for p in pl), max(p[1] for p in pl)]
             for c in capas for pl in d.layers.get(c, [])]
    i = 0
    while i < len(cajas):
        a, unido = cajas[i], False
        for j in range(len(cajas) - 1, i, -1):
            b = cajas[j]
            # se juntan si una está dentro de otra (el seno en la encimera); dos muebles en L siguen siendo dos rectángulos
            x, y = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
            menor = min((c[2] - c[0]) * (c[3] - c[1]) for c in (a, b))
            if x >= -20 and y >= -20 and max(x, 1) * max(y, 1) >= 0.6 * max(menor, 1):
                a[:] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                del cajas[j]
                unido = True
        i = 0 if unido else i + 1
    return [tuple(c) for c in cajas if min(c[2] - c[0], c[3] - c[1]) >= 150.0]


def leer(d, roles: Dict[str, str]) -> List[SalaPlano]:
    """Salas del plano con sus puertas, ventanas y muebles fijos. ``d``: ``redaire.core.dxf.Drawing``."""
    capas, _ = arq.boundary_layers(d, roles)
    pls = [pl for c in capas for pl in d.layers.get(c, [])]
    salas = []
    for r in plano_locales.recintos(pls, hueco=0, min_m2=1.5):
        nombre = plano_locales.nombre_en(r.contorno, d.texts, roles)
        ancho = 2e6 * r.area_m2 / tz.largo(list(r.contorno) + [r.contorno[0]])
        if not nombre and (r.area_m2 < 2.5 or ancho < 400):            # patinillo, armario o grueso de muro
            continue
        salas.append(SalaPlano(len(salas) + 1, nombre, arq.room_kind(nombre) if nombre else None, r.contorno, r.area_m2))
    ventanas = [pl for c in d.layers if roles.get(c) == "ventanas" for pl in d.layers[c]]
    cajas = _muebles(d, [c for c in d.layers if roles.get(c) == "mobiliario"])
    for a, b in _puertas(pls):
        m, L = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.dist(a, b)
        u = (-(b[1] - a[1]) / L, (b[0] - a[0]) / L)
        lados = []
        for s in (1, -1):
            lados.append(next((n for k in range(1, 13) if (n := _sala_en((m[0] + s * u[0] * 50 * k, m[1] + s * u[1] * 50 * k),
                                                                       salas)) is not None), None))
        if lados[0] == lados[1]:
            continue
        for s in salas:
            if s.n in lados:
                s.puertas.append(Puerta(m, L, tuple(lados)))
    for s in salas:
        s.ventanas = plano_locales.ventanas_en(s.contorno, ventanas)
        if s.tipo in MOJADOS + ("cocina", "cocina_comedor"):
            x0, y0, x1, y1 = min(p[0] for p in s.contorno), min(p[1] for p in s.contorno), max(p[0] for p in s.contorno), \
                max(p[1] for p in s.contorno)
            for c in cajas:
                if tz.dentro(((c[0] + c[2]) / 2, (c[1] + c[3]) / 2), s.contorno):
                    a, b, e, f = max(c[0], x0), max(c[1], y0), min(c[2], x1), min(c[3], y1)
                    s.muebles.append([(a, b), (e, b), (e, f), (a, f)])
    return salas


# ------------------------------------------------------------------ cargas
def _numero(txt, kw: bool = False) -> Optional[float]:
    """Número escrito a la española o a la inglesa. «1.250» son mil doscientos cincuenta, salvo en kW."""
    s = re.sub(r"[^\d.,\-]", "", str(txt).strip())
    if not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s) and not kw:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _hoja_xlsx(ruta: str) -> List[List[str]]:
    """Primera hoja de un .xlsx como texto, sin depender de ninguna librería."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(ruta) as z:
        comunes = []
        if "xl/sharedStrings.xml" in z.namelist():
            comunes = ["".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t"))
                       for si in ElementTree.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns)]
        hoja = min((n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
                   key=lambda n: int(re.search(r"\d+", n.rsplit("/", 1)[1]).group()))
        filas = []
        for r in ElementTree.fromstring(z.read(hoja)).iter(f"{{{ns['m']}}}row"):
            fila: List[str] = []
            for c in r.findall("m:c", ns):
                col = 0
                for ch in re.match(r"[A-Z]+", c.get("r", "A")).group():
                    col = col * 26 + ord(ch) - 64
                fila += [""] * (col - 1 - len(fila))
                v = c.find("m:v", ns)
                if c.get("t") == "inlineStr":
                    fila.append("".join(t.text or "" for t in c.iter(f"{{{ns['m']}}}t")))
                elif c.get("t") == "s" and v is not None:
                    fila.append(comunes[int(v.text)])
                else:
                    # en Excel el número va con punto decimal: con coma, «1.250» no se lee como mil doscientos cincuenta
                    fila.append((v.text or "").replace(".", ",") if v is not None else "")
            filas.append(fila)
    return filas


_CARGA = re.compile(r"CARGA|CALEF|CALOR|POTENCIA|DEMANDA|PERDIDA|HEAT|^\W*K?W\W*$")
_NO_CARGA = re.compile(r"REFRIG|FRIO|COOL|SENSIBLE|LATENTE")


def lee_cargas(ruta: str) -> List[Carga]:
    """Lista de cargas de calefacción de un CSV, TXT o XLSX: una columna con la sala y otra con la carga (W, kW o W/m²).
    :class:`tz.Duda` si no se sabe qué columna es."""
    if str(ruta).lower().endswith(".xlsx"):
        filas = _hoja_xlsx(ruta)
    else:
        with open(ruta, "rb") as fh:
            b = fh.read()
        try:
            t = b.decode("utf-8-sig")
        except UnicodeDecodeError:
            t = b.decode("cp1252")
        sep = max(";\t,", key=lambda s: sum(1 for x in t.splitlines() if s in x) + (0.5 if s == ";" else 0))
        filas = list(csv.reader(io.StringIO(t), delimiter=sep))
    filas = [[str(c).strip() for c in f] for f in filas if any(str(c).strip() for c in f)]
    if not filas:
        raise tz.Duda("La lista de cargas está vacía.")
    cab_i, cols = None, []
    for i, f in enumerate(filas):                    # la cabecera es la primera fila con una columna de carga y otra de texto
        cols = [j for j, c in enumerate(f) if _CARGA.search(arq.norm(c)) and not _NO_CARGA.search(arq.norm(c))]
        if cols and len([c for c in f if c]) > 1 and not any(_numero(c) is not None and not re.search("[A-Za-z]", c) for c in f):
            cab_i = i
            break
    datos = filas if cab_i is None else filas[cab_i + 1:]
    cab = [arq.norm(c) for c in filas[cab_i]] if cab_i is not None else []
    if cab_i is None:
        ancho = max(len(f) for f in filas)
        cols = [j for j in range(ancho) if sum(1 for f in datos if j < len(f) and _numero(f[j]) is not None
                                               and not re.search("[A-Za-z]{3}", f[j])) >= 0.6 * len(datos)]
    if len(cols) > 1:
        totales = [j for j in cols if cab and not re.search(r"/ ?M", cab[j])]
        cal = [j for j in totales if re.search("CALEF|HEAT", cab[j])]
        cols = cal if len(cal) == 1 else totales if len(totales) == 1 else cols
    if len(cols) != 1:
        que = ", ".join(f"«{filas[cab_i][j]}»" if cab_i is not None else f"la {j + 1}.ª" for j in cols) or "ninguna"
        raise tz.Duda(f"No sé qué columna es la carga de calefacción (candidatas: {que}).")
    j = cols[0]
    kw = bool(cab and re.search(r"\bKW\b", cab[j]))
    por_m2 = bool(cab and re.search(r"/ ?M", cab[j]))
    ti = next((i for i, c in enumerate(cab) if re.search(r"TEMP|^T\W|T\.? ?INT|°C|ºC|CONSIGNA", c)), None)
    texto = [i for i in range(max(len(f) for f in datos)) if i != j]
    k = max(texto, key=lambda i: (sum(1 for f in datos if i < len(f) and re.search(r"[A-Za-z]{2}", f[i])), -i))
    out = []
    for f in datos:
        if len(f) <= max(j, k) or not f[k] or re.match(r"(SUB)?TOTAL|SUMA", arq.norm(f[k])):
            continue
        v = _numero(f[j], kw)
        if v is None:
            continue
        t = _numero(f[ti]) if ti is not None and ti < len(f) else None
        out.append(Carga(f[k], v * (1000.0 if kw or re.search(r"\bKW\b", arq.norm(f[j])) else 1.0), por_m2, t))
    if not out:
        raise tz.Duda("No he encontrado ninguna sala con carga en la lista.")
    return out


_ABREV = ((r"\bDORM\b\.?|\bHABITACION\b|\bHAB\b\.?|\bALCOBA\b", "DORMITORIO"), (r"\bPPAL\b\.?|\bMATRIMONIO\b|\bSUITE\b", "PRINCIPAL"),
          (r"\bBANOS?\b|\bWC\b", "BANO"), (r"\bCOC\b\.?", "COCINA"), (r"\bSALA DE ESTAR\b|\bESTAR\b|\bLIVING\b", "SALON"),
          (r"\bDISTRIBUIDOR\b|\bDIST\b\.?|\bDISTRIB\b\.?", "PASILLO"), (r"\bUNO\b|\bI\b", "1"), (r"\bDOS\b|\bII\b", "2"), (r"\bTRES\b|\bIII\b", "3"))


def _clave(nombre: str) -> frozenset:
    """Palabras de un nombre de sala, sin tildes, abreviaturas ni ceros a la izquierda."""
    s = arq.norm(nombre).replace("Ñ", "N")
    for rx, r in _ABREV:
        s = re.sub(rx, r, s)
    s = re.sub(r"([A-Z])(\d)", r"\1 \2", s)
    return frozenset(str(int(w)) if w.isdigit() else w for w in re.findall(r"[A-Z]+|\d+", s)
                     if w not in ("DE", "LA", "EL", "Y", "DEL", "PLANTA", "SALA"))


def casa(salas: Sequence[SalaPlano], cargas: Sequence[Carga]) -> List[str]:
    """Pone a cada sala su carga. Solo casa lo que no tiene duda: mismo nombre, o la única sala que cuadra. Devuelve las dudas."""
    libres, dudas = list(cargas), []

    def pon(s, c):
        s.carga_W = c.W * s.area_m2 if c.por_m2 else c.W
        s.t_interior = c.t_interior
        libres.remove(c)
    for prueba in (lambda a, b: a == b, lambda a, b: bool(a) and bool(b) and (a <= b or b <= a)):
        for c in list(libres):
            k = _clave(c.nombre)
            mias = [s for s in salas if s.nombre and s.carga_W is None and prueba(_clave(s.nombre), k)]
            suyas = [x for x in libres if prueba(_clave(x.nombre), k)]
            if len(mias) == 1 and len(suyas) == 1:
                pon(mias[0], c)
    if libres:
        faltan = [f"{s.nombre or 'sin nombre'} (sala {s.n}, {s.area_m2:.1f} m²)" for s in salas if s.carga_W is None
                  and s.tipo not in SIN_SUELO]
        dudas.append("Cargas que no sé de qué sala son: " + ", ".join(f"{c.nombre} ({c.W:.0f} W{'/m²' if c.por_m2 else ''})"
                     for c in libres) + (". Salas del plano sin carga: " + ", ".join(faltan) if faltan else "") + ".")
    return dudas


# ------------------------------------------------------------------ propuesta
def _huecos(salas) -> List[Puerta]:
    return list({p.centro: p for s in salas for p in s.puertas}.values())


def _pasillos(salas) -> List[SalaPlano]:
    """Las salas de paso sin tubo comunicadas entre sí por puertas que dan servicio a más salas."""
    libres = {s.n: s for s in salas if not s.con_suelo and s.tipo in DE_PASO + ("lavadero",)}
    grupos: List[set] = []
    for n in libres:
        g, cola = {n}, [n]
        while cola:
            for q in libres[cola.pop()].puertas:
                for m in q.lados:
                    if m in libres and m not in g:
                        g.add(m)
                        cola.append(m)
        if g not in grupos:
            grupos.append(g)
    if not grupos:
        return []
    g = max(grupos, key=lambda g: sum(1 for s in salas if s.con_suelo and any(set(q.lados) & g for q in s.puertas)))
    return [libres[n] for n in sorted(g)]


def _muros(salas, puertas) -> List[Tuple[Pt, Pt]]:
    """Paredes de las salas sin tubo, con el hueco de sus puertas."""
    out = []
    for s in salas:
        for a, b in tz._lados(s.contorno):
            L = math.dist(a, b)
            if L < 1:
                continue
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            cortes = []
            for p in puertas:
                x = (p.centro[0] - a[0]) * u[0] + (p.centro[1] - a[1]) * u[1]
                y = abs((p.centro[1] - a[1]) * u[0] - (p.centro[0] - a[0]) * u[1])
                if y < 450 and s.n in p.lados and -p.ancho < x < L + p.ancho:
                    cortes.append((x - p.ancho / 2, x + p.ancho / 2))
            t = 0.0
            for c0, c1 in sorted(cortes):
                if c0 > t:
                    out.append(((a[0] + u[0] * t, a[1] + u[1] * t), (a[0] + u[0] * c0, a[1] + u[1] * c0)))
                t = max(t, c1)
            if t < L:
                out.append(((a[0] + u[0] * t, a[1] + u[1] * t), b))
    return out


def _pared_comun(s: SalaPlano, otras: Sequence[SalaPlano], grueso: float = 450.0, minimo: float = 500.0) -> Optional[Pt]:
    """Punto medio del trozo más largo de pared que ``s`` comparte con alguna de ``otras``, o ``None``."""
    mejor = (minimo, None)
    for a, b in tz._lados(s.contorno):
        L = math.dist(a, b)
        if L < minimo:
            continue
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        for o in otras:
            for c, d in tz._lados(o.contorno):
                if abs(u[0] * (d[1] - c[1]) - u[1] * (d[0] - c[0])) > 0.05 * math.dist(c, d):
                    continue
                if abs((c[1] - a[1]) * u[0] - (c[0] - a[0]) * u[1]) > grueso:
                    continue
                x = sorted((q[0] - a[0]) * u[0] + (q[1] - a[1]) * u[1] for q in (c, d))
                lo, hi = max(0.0, x[0]), min(L, x[1])
                if hi - lo > mejor[0]:
                    m = (lo + hi) / 2
                    mejor = (hi - lo, (a[0] + u[0] * m, a[1] + u[1] * m))
    return mejor[1]


def _ventanal(s: SalaPlano, minimo: float) -> str:
    """Pared del ventanal vista desde la entrada, si suma al menos ``minimo`` mm de ventana."""
    _, n = tz.pared_de(s.contorno, s.entrada)
    suma: Dict[str, float] = {}
    for a, b in s.ventanas:
        L = math.dist(a, b)
        _, m = tz.pared_de(s.contorno, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
        de, lado = m[0] * n[0] + m[1] * n[1], m[0] * n[1] - m[1] * n[0]        # m: hacia dentro desde la ventana
        donde = "Enfrente" if de < -0.7 else ("Izquierda" if lado > 0.7 else "Derecha" if lado < -0.7 else "Ninguna")
        suma[donde] = suma.get(donde, 0.0) + L
    suma.pop("Ninguna", None)
    if not suma:
        return "Ninguna"
    k = max(suma, key=suma.get)
    return k if suma[k] >= minimo else "Ninguna"


def _espirales(s: SalaPlano, longitud_max: float):
    return tz.circuitos(s.contorno, s.entrada, s.paso, s.muebles, s.ventanal, s.paso_ventanal, n=s.circuitos,
                        longitud_max_m=longitud_max).espirales


def _candidatos(salas, puertas, ancho: float) -> List[Tuple[Pt, Pt]]:
    """(punto, sentido) de los sitios de pared donde cabe el colector sin estorbar una puerta."""
    out = []
    for s in salas:
        for a, b in tz._lados(s.contorno):
            L = math.dist(a, b)
            if L < ancho:
                continue
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            n = max(1, int((L - ancho) // 250))
            for i in range(n + 1):
                x = ancho / 2 + (L - ancho) * i / n
                p = (a[0] + u[0] * x, a[1] + u[1] * x)
                if all(math.dist(p, q.centro) > (ancho + q.ancho) / 2 + 100 for q in puertas if s.n in q.lados):
                    out.append((p, tz.pared_de(s.contorno, p)[1]))
    return out


def propon(salas: List[SalaPlano], modulo_mm: float = 0.0, colector: Optional[Tuple[Pt, Pt]] = None, longitud_max: float = 120.0,
           ajustes=None, quiere: Optional[Dict[int, bool]] = None, n_colectores: int = 0, pasos: Sequence[float] = ()) -> Propuesta:
    """Qué salas llevan tubo, su paso y su entrada, y el sitio del colector con menos tubo y sin atravesar paredes. ``modulo_mm``: el de
    los tetones del panel (los pasos serán múltiplos). ``colector``: (punto, sentido) si ya lo ha dicho el técnico. ``quiere``: sala →
    si lleva suelo radiante, cuando lo ha dicho el técnico. ``n_colectores``: 0, los que hagan falta. ``pasos``: los que admite el panel, si
    no son múltiplos de un módulo."""
    a = {**DEFAULTS, **(ajustes or {})}
    if modulo_mm:
        a.update(pasos=tuple(modulo_mm * k for k in (1, 2, 3)), paso=modulo_mm * 2, paso_mojado=modulo_mm)
    elif pasos:
        a.update(pasos=tuple(pasos[:3]), paso=pasos[1], paso_mojado=pasos[0])
    p = Propuesta(salas)
    for s in salas:
        s.con_suelo = bool(s.carga_W) and s.tipo not in DE_PASO + SIN_SUELO
        s.entrada, s.ventanal, s.paso_ventanal, s.circuitos = None, "Ninguna", 0.0, 0
        dicho = (quiere or {}).get(s.n)
        if dicho is not None and dicho != s.con_suelo and s.carga_W:
            s.con_suelo = dicho
            continue
        if s.carga_W and s.tipo in DE_PASO:
            p.avisos.append(f"{s.nombre}: sin circuito propio; sus {s.carga_W:.0f} W los darían los tubos que pasan, pero la UNE-EN 1264-4 "
                            "pide al menos un circuito por sala calefactada. Decide si lo aceptas.")
        elif s.carga_W and not s.con_suelo:
            p.avisos.append(f"{s.nombre}: tiene carga ({s.carga_W:.0f} W) pero no lleva suelo radiante.")
        elif s.carga_W is None and s.nombre and s.tipo not in DE_PASO + SIN_SUELO:
            p.dudas.append(f"{s.nombre} ({s.area_m2:.1f} m²) no tiene carga: escríbela, o pon 0 si no lleva suelo radiante.")
        elif s.carga_W is None and not s.nombre and s.area_m2 > 3:
            p.dudas.append(f"La sala {s.n} ({s.area_m2:.1f} m²) no tiene nombre en el plano: di cuál es y su carga, o pon 0 si no lleva suelo radiante.")
    mias, paso_ = [s for s in salas if s.con_suelo], _pasillos(salas)
    if not mias:
        p.dudas.append("Ninguna sala tiene carga: hace falta la lista de cargas.")
        return p
    puertas = _huecos(salas)
    libres = {s.n for s in paso_}
    if not paso_:
        p.dudas.append("No reconozco ningún pasillo ni recibidor por donde llevar los tubos: ¿por dónde van y dónde pongo el colector?")
        return p
    for s in mias:
        s.t_interior = s.t_interior or (a["t_bano"] if s.tipo in MOJADOS else a["t_interior"])
        s.paso = a["paso_mojado"] if s.tipo in MOJADOS else a["paso"]
        buenas = [q for q in s.puertas if set(q.lados) & libres]
        if buenas:
            s.entrada = tz.pared_de(s.contorno, max(buenas, key=lambda q: q.ancho).centro)[0]
        else:
            s.entrada = _pared_comun(s, paso_)
            if s.entrada is None:
                p.dudas.append(f"{s.nombre} no da a ningún pasillo: ¿por qué sala paso sus tubos?")
                continue
            puertas.append(Puerta(s.entrada, 300.0, (s.n, *[x.n for x in paso_])))
            p.avisos.append(f"{s.nombre}: su puerta no da al pasillo, así que los tubos entran por la pared común (hace falta pasamuros).")
        if s.tipo not in MOJADOS:
            s.ventanal = _ventanal(s, a["ventana_min"])
            s.paso_ventanal = a["pasos"][0] if s.ventanal != "Ninguna" else 0.0
    p.muros = _muros([s for s in salas if not s.con_suelo], puertas)
    if any(s.entrada is None for s in mias):
        return p
    datos = []
    for s in mias:
        try:
            datos.append(tz.Sala(s.contorno, s.entrada, _espirales(s, longitud_max), s.muebles))
        except tz.Duda as e:
            p.dudas.append(f"{s.nombre}: {e}")
    if len(datos) < len(mias):
        return p
    for s in mias:
        mojado = s.tipo in MOJADOS
        s.termostato = reg.sitio_termostato(s.contorno, s.entrada, [(q.centro, q.ancho) for q in s.puertas], s.ventanas, s.muebles)
        if s.termostato is None:
            p.avisos.append(f"{s.nombre}: no encuentro pared libre para el termostato. Colócalo tú.")
        elif mojado:
            p.avisos.append(f"{s.nombre}: el termostato queda propuesto dentro. Comprueba los volúmenes de baño del REBT (ITC-BT-27) o ponlo fuera con sonda.")
    n, tope = sum(len(x.espirales) for x in datos), int(a["salidas_max"])
    nc = max(n_colectores, math.ceil(n / tope))
    if colector:
        if nc > 1:
            p.dudas.append(f"Salen {n} circuitos y un colector lleva como mucho {tope}: ¿dónde pongo el segundo?")
            return p
        p.colectores = [ColectorPlano(*colector, [s.n for s in mias])]
    else:
        p.colectores = _colectores(p, mias, datos, puertas, paso_, nc, a)
    if p.colectores:
        p.colector, p.sentido = p.colectores[0].punto, p.colectores[0].sentido
        if nc > 1 and n_colectores < nc:
            p.avisos.append(f"Salen {n} circuitos y un colector lleva como mucho {tope}: reparto las salas en {nc} colectores.")
    return p


def _ancho(n: int) -> float:
    """Pared que ocupa un colector de ``n`` salidas (mm)."""
    return (max(n, 2) - 1) * tz.COLECTOR["entre_salidas"] + 2 * tz.COLECTOR["extremo"] + 160


def _reparte(datos, sitios, tope: int) -> Optional[List[List[int]]]:
    """Salas (índices) de cada sitio: cada una al más cercano mientras quepan sus circuitos; primero, las que más pierden si cambian."""
    dist = [[abs(x.entrada[0] - q[0]) + abs(x.entrada[1] - q[1]) for q, _ in sitios] for x in datos]
    libre, out = [tope] * len(sitios), [[] for _ in sitios]

    def pierde(i):
        d = sorted(dist[i])
        return -(d[1] - d[0]) if len(d) > 1 else 0.0
    for i in sorted(range(len(datos)), key=pierde):
        k = len(datos[i].espirales)
        for j in sorted(range(len(sitios)), key=lambda j: dist[i][j]):
            if libre[j] >= k:
                libre[j] -= k
                out[j].append(i)
                break
        else:
            return None
    return [sorted(x) for x in out] if all(out) else None


def tubos_de(conexiones) -> List[List[Pt]]:
    """Los tubos ya trazados, como obstáculos para el colector siguiente."""
    return [list(q) for c in conexiones for q in (c.ida, c.retorno)]


def _colectores(p: Propuesta, mias, datos, puertas, paso_, nc: int, a) -> List[ColectorPlano]:
    """Los ``nc`` colectores con menos pasamuros y menos tubo: tantea sitios por distancia a las puertas y traza de verdad los mejores."""
    n, tope = sum(len(x.espirales) for x in datos), int(a["salidas_max"])
    ancho = _ancho(n if nc == 1 else min(tope, math.ceil(n / nc) + 2))
    cand = _candidatos(paso_, puertas, ancho)
    if not cand:
        p.dudas.append(f"No hay en los pasillos una pared libre de {ancho / 1000:.2f} m para el colector: ¿dónde lo pongo?")
        return []
    if nc > 1:                                       # que las combinaciones no se disparen
        tam = {2: 60, 3: 24}.get(nc, 12)
        cand = cand[::max(1, math.ceil(len(cand) / tam))]
    pesos = []
    for sitios in itertools.combinations(cand, nc):
        if any(math.dist(x[0], y[0]) < ancho + 400 for x, y in itertools.combinations(sitios, 2)):
            continue
        rep = _reparte(datos, sitios, tope)
        if rep:
            pesos.append((sum(len(datos[i].espirales) * (abs(datos[i].entrada[0] - q[0]) + abs(datos[i].entrada[1] - q[1]))
                              for (q, _), ii in zip(sitios, rep) for i in ii), sitios, rep))
    elegidos: List[tuple] = []
    for w in sorted(pesos, key=lambda w: w[0]):
        if all(any(math.dist(x[0], y[0]) > 700 or x[1] != y[1] for x, y in zip(w[1], e[1])) for e in elegidos):
            elegidos.append(w)
            if len(elegidos) == int(a["candidatos"]):
                break
    mejor = None
    for _, sitios, rep in elegidos:
        puestos, cs = [], []
        try:
            for (q, v), ii in zip(sitios, rep):
                c = tz.conectar([datos[i] for i in ii], q, v, p.muros, ajenas=[x for i, x in enumerate(datos) if i not in ii], obstaculos=puestos)
                puestos += tubos_de(c)
                cs += c
        except tz.Duda:
            continue
        nota = (sum(c.pasamuros for c in cs), sum(tz.largo(c.ida) + tz.largo(c.retorno) for c in cs))
        if mejor is None or nota < mejor[0]:
            mejor = (nota, sitios, rep)
        if nc > 1 and not nota[0]:                   # sin pasamuros y es el más corto de los tanteados: no hace falta más
            break
    if mejor is None:
        p.dudas.append("Desde ningún sitio del pasillo llegan todos los tubos sin cruzarse: ¿dónde pongo el colector?")
        return []
    if mejor[0][0]:
        p.avisos.append(f"Los tubos atraviesan pared fuera de una puerta {mejor[0][0]} veces: hacen falta pasamuros.")
    return [ColectorPlano(q, v, [mias[i].n for i in ii]) for (q, v), ii in zip(mejor[1], mejor[2])]


# ------------------------------------------------------------------ circuitos según el criterio de diseño del fabricante
def traza(p: Propuesta, medidas: Optional[dict] = None, z: float = -55.0, longitud_max: float = 120.0, reserva: int = 0) -> List[List[tuple]]:
    """Los circuitos de cada colector de una propuesta: [(sala, conexión, espiral, tramos)], con los tramos en cuatro partes (bajada y ida,
    media espiral, la otra media, y retorno y subida). ``medidas``: las del colector del fabricante; ``reserva``: salidas libres."""
    por_n, puestos, out = {s.n: s for s in p.salas}, [], []
    datos = {s.n: tz.Sala(s.contorno, s.entrada, _espirales(s, longitud_max), s.muebles) for s in p.salas if s.con_suelo}
    for c in p.colectores:
        ds = [datos[n] for n in c.salas]
        cs = tz.conectar(ds, c.punto, c.sentido, p.muros, ajenas=[x for n, x in datos.items() if n not in c.salas], obstaculos=puestos)
        puestos, filas = puestos + tubos_de(cs), []
        for x in cs:
            e = ds[x.sala].espirales[x.espiral]
            q, r = [(a, b, z) for a, b in e.puntos], tz.DEFAULTS["radio"]
            m = max(1, len(q) // 2)                      # se parte a mitad de un tramo recto, no en una esquina: ahí quedaría sin curvar
            c_ = tuple((u + w) / 2 for u, w in zip(q[m - 1], q[m]))
            ida, ret = (tz.bajante(f"C{x.salida + 1}-{k}", len(cs) + reserva, t[0], z, (*c.punto, 0.0), c.sentido, medidas) + [(a, b, z) for a, b in t]
                        for k, t in (("ida", x.ida), ("retorno", x.retorno)))
            filas.append((por_n[c.salas[x.sala]], x, e, [tz.curvado(ida, r, 8), tz.curvado(q[:m] + [c_], r, 8), tz.curvado([c_] + q[m:], r, 8),
                                                        tz.curvado(ret[::-1], r, 8)]))
        out.append(filas)
    return out


def paso_y_puertas(p: Propuesta) -> List[Tuple[List[SalaPlano], List[Puerta]]]:
    """Por colector: las salas de paso que llevan panel, banda y mortero aunque no tengan circuito (por ellas van los tubos), cada una con el colector que
    tiene dentro o el más cercano; y los huecos entre dos salas con suelo radiante o de paso, que piden junta."""
    out = [([], []) for _ in p.colectores]
    if not out:
        return out
    paso = [s for s in _pasillos(p.salas)]
    de = {n: i for i, c in enumerate(p.colectores) for n in c.salas}
    for s in paso:
        i = min(range(len(out)), key=lambda i: (not tz.dentro(tuple(p.colectores[i].punto[k] + p.colectores[i].sentido[k] * 50 for k in (0, 1)), s.contorno),
                                                min(tz._dist_seg(p.colectores[i].punto, a, b) for a, b in tz._lados(s.contorno))))
        de[s.n] = i
        out[i][0].append(s)
    for q in _huecos(p.salas):
        if all(n in de for n in q.lados):
            con = [n for n in q.lados if n not in {s.n for s in paso}] or list(q.lados)
            out[de[con[0]]][1].append(q)
    return out


def calculo_de(s: SalaPlano, e, partes, total_m2: float, nombre: str = "", **suelo) -> calc.Circuito:
    """Circuito de cálculo de una espiral de la sala ``s``. ``suelo``: lo que pisa y lo que hay debajo (campos de ``Circuito``)."""
    tr = [t for r in partes for t in r]
    return calc.Circuito(nombre or s.nombre, e.area_m2, e.area_fachada_m2, s.paso, s.paso_ventanal, sum(t.largo for t in tr) / 1000,
                         s.carga_W * e.area_m2 / total_m2, s.t_interior, bano=s.tipo in MOJADOS, curvas=[(t.angulo, t.radio) for t in tr if t.radio], **suelo)


def ajusta(p: Propuesta, cat: Optional[dict], acabado=lambda s: 0.10, suelo: Optional[dict] = None, longitud_max: float = 120.0, ajustes=None,
           vueltas: int = 6) -> Propuesta:
    """Añade circuitos a las salas cuyo tubo pierde más de lo que recomienda el fabricante (``diseno`` del catálogo), sin mover los colectores,
    y lo dice en los avisos. Sin ese dato, o si no caben más circuitos, deja la propuesta como está: la norma no lo exige.
    ``acabado``: sala → resistencia de su acabado; ``suelo``: debajo, t_debajo, r_aislante y mortero_m."""
    tope = calc.dp_diseno(cat)
    if not tope or not p.colectores or p.dudas:
        return p
    p = dataclasses.replace(p, avisos=list(p.avisos))
    por_n, k, primera = {s.n: s for s in p.salas}, calc.del_catalogo(cat), {}
    salidas = int({**DEFAULTS, **(ajustes or {})}["salidas_max"])
    for s in p.salas:
        s.circuitos = 0

    def peores():
        """Sala → (circuitos, mbar del peor)."""
        out, grupos, de = {}, [], []
        for filas in traza(p, ((cat or {}).get("colector") or {}).get("medidas"), longitud_max=longitud_max):
            areas = {}
            for s, _, e, _ in filas:
                areas[s.n] = areas.get(s.n, 0.0) + e.area_m2
            grupos.append(([calculo_de(s, e, partes, areas[s.n], r_acabado=acabado(s), **(suelo or {})) for s, _, e, partes in filas], k))
            de.append([s.n for s, *_ in filas])
        for ns, r in zip(de, calc.calcular_juntos(grupos)):
            for n, c in zip(ns, r.circuitos):
                a = out.get(n, (0, 0.0))
                out[n] = (a[0] + 1, max(a[1], c.dp_mbar))
        return out
    hay, no_cabe = peores(), set()
    for _ in range(vueltas):
        mal = [n for n, (_, dp) in hay.items() if dp > tope and n not in no_cabe]
        if not mal:
            break
        for n in mal:
            antes = por_n[n].circuitos
            por_n[n].circuitos = hay[n][0] + 1
            col = next(c for c in p.colectores if n in c.salas)
            try:
                if sum(hay[x][0] for x in col.salas) + 1 > salidas:
                    raise tz.Duda("el colector no tiene más salidas")
                nuevo = peores()
            except tz.Duda as e:
                por_n[n].circuitos = antes
                no_cabe.add(n)
                p.avisos.append(f"{por_n[n].nombre}: su peor circuito pierde {hay[n][1]:.0f} mbar en el tubo y {cat['fabricante']} diseña con {tope:.0f}, pero no "
                                f"cabe un circuito más ({e}). No es un incumplimiento de la norma.")
                continue
            primera.setdefault(n, hay[n])
            hay = nuevo
    for n, (cuantos, dp) in primera.items():
        p.avisos.append(f"{por_n[n].nombre}: {hay[n][0]} circuitos en vez de {cuantos}, para que su tubo pierda {hay[n][1]:.0f} mbar y no {dp:.0f}. "
                        f"{cat['fabricante']} diseña con {tope:.0f} como mucho; es criterio suyo, no de la norma.")
    return p
