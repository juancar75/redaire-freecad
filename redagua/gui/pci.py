# SPDX-License-Identifier: GPL-3.0-or-later
"""PCI con BIE en FreeCAD: los objetos del documento y lo que los une. El cálculo está en ``core/pci_*.py`` y los botones, en ``pci_tools.py``.

* **Sector** (``RedAgua_PciSector``): su suelo, sus salidas y lo que las BIE dejan sin cubrir, en rojo. Se rehace solo al mover una BIE.
* **BIE** (``RedAgua_Bie``): en su pared, con su tipo y su código (BIE-S1.01).
* **Grupo de presión** (``RedAgua_PciGrupo``): dónde está, qué modelo es y los datos del depósito y la aspiración.
* **Red** (``RedAgua_PciRed``): toda la tubería, del grupo a cada BIE, con el resultado del cálculo.
"""
from __future__ import annotations

import json
import math
import re

import FreeCAD as App
import Part

from redaire.core import arq
from redaire.gui import arq_tool, floors, objects

from ..core import pci_colocar as col
from ..core import pci_comprobar as com
from ..core import pci_normas as N
from ..core import pci_red as R
from ..core import pci_trazado as tz
from .suelo import _nuevo, _pinta, cilindro, de_tipo

V = App.Vector
ROJO, ROJO_OSCURO, VERDE, GRIS = (0.80, 0.08, 0.08), (0.55, 0.05, 0.05), (0.10, 0.60, 0.25), (0.60, 0.62, 0.65)
AUTO, A_MANO = "El de menos altura que cumpla", "Otro: escribir su curva"
TIPOS = ("BIE de 25 mm", "BIE de 45 mm")
#: HIPÓTESIS: armario de la BIE (ancho, alto, fondo) y bancada del grupo (largo, ancho, alto), en mm, hasta tener la ficha del fabricante
ARMARIO, BANCADA = (680.0, 600.0, 215.0), (1200.0, 800.0, 1300.0)


def _solo_lectura(obj, *props):
    for p in props:
        obj.setEditorMode(p, 1)


def _json(txt, si_no):
    try:
        return json.loads(txt or "") or si_no
    except ValueError:
        return si_no


# ------------------------------------------------------------------ objetos
class Bie(objects._Proxy):
    """Boca de incendio equipada, en su pared."""
    TYPE = "RedAgua_Bie"

    def __init__(self, obj):
        super().__init__(obj)
        g = "1. Situación"
        obj.addProperty("App::PropertyVector", "Posicion", g, "Punto de la pared, a la cota del suelo")
        obj.addProperty("App::PropertyVector", "Sentido", g, "Hacia dónde mira").Sentido = V(0, 1, 0)
        obj.addProperty("App::PropertyFloat", "Altura", g, "De la válvula sobre el suelo (mm). La boquilla y la válvula, a 1,50 m como mucho (RIPCI, 5.3)").Altura = N.DEFAULTS["altura_bie"]
        g = "2. Modelo"
        obj.addProperty("App::PropertyString", "Codigo", g, "El mismo en plano, tablas y cálculo")
        obj.addProperty("App::PropertyEnumeration", "Tipo", g, "Diámetro de la manguera").Tipo = list(TIPOS)
        obj.addProperty("App::PropertyString", "Modelo", g, "Marca y modelo").Modelo = "PENDIENTE"
        obj.addProperty("App::PropertyFloat", "K", g, "Factor K de la ficha (l/min y bar), con válvula y manguera. De partida, el mínimo del RIPCI").K = N.BIE[25]["K"]
        obj.addProperty("App::PropertyFloat", "Manguera", g, "Metros de manguera").Manguera = 20.0
        g = "3. Resultado"
        obj.addProperty("App::PropertyString", "Resultado", g, "Presión y caudal en la peor y la mejor situación")
        _solo_lectura(obj, "Resultado")

    def onChanged(self, obj, prop):
        """Al cambiar de tipo, su K de partida."""
        if prop == "Tipo" and hasattr(obj, "K") and not getattr(obj.Document, "Restoring", False):
            ks = {x["K"] for x in N.BIE.values()}
            if obj.K in ks:
                obj.K = N.BIE[tipo(obj)]["K"]

    def execute(self, obj):
        a, h, f = ARMARIO
        n = V(obj.Sentido.x, obj.Sentido.y, 0)
        n = n.normalize() if n.Length > 1e-6 else V(0, 1, 0)
        t = V(-n.y, n.x, 0)
        p = obj.Posicion + V(0, 0, obj.Altura - h / 2) - t * (a / 2)
        caja = Part.Face(Part.makePolygon([p, p + t * a, p + t * a + n * f, p + n * f, p])).extrude(V(0, 0, h))
        q = obj.Posicion + V(0, 0, obj.Altura) + n * f
        _pinta(obj, [([caja], ROJO), ([cilindro(tuple(q), tuple(q + n * 12), 190.0)], (0.95, 0.95, 0.95))])


def tipo(b) -> int:
    """25 o 45."""
    return 45 if b.Tipo == TIPOS[1] else 25


def delante(b):
    """Punto del suelo delante de la BIE, desde el que se mide."""
    return b.Posicion.x + b.Sentido.x * 300, b.Posicion.y + b.Sentido.y * 300


class Sector(objects._Proxy):
    """Sector que se protege con BIE, con sus salidas y lo que queda sin cubrir."""
    TYPE = "RedAgua_PciSector"

    def __init__(self, obj):
        super().__init__(obj)
        g = "1. Sector"
        obj.addProperty("App::PropertyString", "Planta", g, "Planta a la que pertenece")
        obj.addProperty("App::PropertyVectorList", "Salidas", g, "Salidas del sector: cada una, con una BIE a 5 m o menos (RIPCI, 5.3)")
        obj.addProperty("App::PropertyLinkList", "Bies", g, "BIE que lo cubren")
        obj.addProperty("App::PropertyString", "Zona", g, "Sector de incendio del que sale, si se ha leído de «Sectores de incendio»")
        obj.addProperty("App::PropertyString", "Recintos", g, "Contornos (interno)")
        obj.addProperty("App::PropertyString", "Puertas", g, "Puertas de dentro (interno)")
        obj.addProperty("App::PropertyString", "Plazas", g, "Plazas de aparcamiento (interno)")
        g = "2. Resultado"
        obj.addProperty("App::PropertyFloat", "SinCubrir", g, "Suelo al que no llega ninguna BIE (m²)")
        obj.addProperty("App::PropertyStringList", "Comprobaciones", g, "Colocación según el RIPCI, 5.3")
        _solo_lectura(obj, "Planta", "Zona", "SinCubrir", "Comprobaciones")
        for p in ("Recintos", "Puertas", "Plazas"):
            obj.setEditorMode(p, 2)

    def execute(self, obj):
        rs = _json(obj.Recintos, [])
        if not rs:
            return
        z = rs[0]["z"] + 15.0
        formas, rojo = [Part.makePolygon([V(x, y, z) for x, y in [*q, q[0]]]) for r in rs for q in [r["contorno"], *r["huecos"]]], []
        try:
            rev = revision(obj)
            obj.SinCubrir = round(rev.sin_cubrir_m2, 1)
            obj.Comprobaciones = [f"{c.titulo}: {c.valor} ({c.limite}). {c.veredicto}" + (f". {c.nota}" if c.nota and c.veredicto != N.CUMPLE else "") for c in rev.lineas]
            rojo = [Part.Face(Part.makePolygon([V(a, b, z), V(c, b, z), V(c, d, z), V(a, d, z), V(a, b, z)])) for a, b, c, d in rev.sin_cubrir]
        except N.Duda as e:
            obj.Comprobaciones = [str(e)]
        formas += rojo
        for s in obj.Salidas:
            formas.append(Part.makeCylinder(250.0, 20.0, V(s.x, s.y, z), V(0, 0, 1)))
        obj.Shape = Part.makeCompound(formas)
        if App.GuiUp:
            vo = obj.ViewObject
            vo.LineColor, vo.LineWidth, vo.Transparency = VERDE, 3.0, 45
            # DiffuseColor, una por cara: primero lo que falta, en rojo; después, las salidas, en verde
            vo.DiffuseColor = [(0.95, 0.15, 0.15)] * len(rojo) + [VERDE] * (3 * len(obj.Salidas)) or [VERDE]
            if rojo and hasattr(vo, "LineColorArray"):       # sin rayas verdes en medio de lo rojo
                n = len(obj.Shape.Edges) - 4 * len(rojo) - 3 * len(obj.Salidas)
                vo.LineColorArray = [VERDE] * n + [(0.95, 0.15, 0.15)] * (4 * len(rojo)) + [VERDE] * (3 * len(obj.Salidas))
            elif hasattr(vo, "LineColorArray"):
                vo.LineColorArray = [VERDE]


_SUELOS = {}                                 # lo que se ha leído de un sector: dividirlo en celdas cuesta


def suelo_de(sec) -> col.Suelo:
    """La cuadrícula del sector."""
    k = (sec.Recintos, sec.Puertas)
    if k not in _SUELOS:
        if len(_SUELOS) > 20:
            _SUELOS.clear()
        _SUELOS[k] = col.Suelo([(r["contorno"], r["huecos"]) for r in _json(sec.Recintos, [])], (), [(tuple(p), a) for p, a in _json(sec.Puertas, [])])
    return _SUELOS[k]


def revision(sec) -> col.Revision:
    """Comprobación de las BIE de un sector."""
    bs = [b for b in sec.Bies if b is not None]
    de_otro = [delante(b) for o in de_tipo(sec.Document, Sector) if o is not sec and o.Planta == sec.Planta for b in o.Bies if b not in bs]
    return col.revisa(suelo_de(sec), [(p.x, p.y) for p in sec.Salidas], {b.Codigo: (delante(b), (b.Manguera + N.CHORRO_M) * 1000) for b in bs}, {b.Codigo: b.Altura for b in bs}, de_otro)


class Grupo(objects._Proxy):
    """Grupo de presión con su depósito y su aspiración."""
    TYPE = "RedAgua_PciGrupo"

    def __init__(self, obj):
        super().__init__(obj)
        g = "1. Situación"
        obj.addProperty("App::PropertyVector", "Posicion", g, "De donde sale la tubería, a la cota del suelo del cuarto")
        g = "2. Bomba"
        obj.addProperty("App::PropertyEnumeration", "Modelo", g, "Bomba principal, de los catálogos")
        obj.Modelo = [AUTO] + [nombre(x) for x in N.grupos()] + [A_MANO]
        obj.addProperty("App::PropertyStringList", "Curva", g, "Curva de la ficha, un punto por línea: caudal en m³/h ; altura en m. Solo con «Otro»")
        obj.addProperty("App::PropertyFloat", "CaudalNominal", g, "m³/h. Solo con «Otro»")
        obj.addProperty("App::PropertyString", "Datos", g, "Depósito, aspiración e impulsión (interno)").Datos = "{}"
        obj.setEditorMode("Datos", 2)
        g = "3. Resultado"
        obj.addProperty("App::PropertyString", "Elegido", g, "Bomba con la que se ha calculado")
        obj.addProperty("App::PropertyStringList", "Resumen", g, "Datos del cuarto de bombas")
        _solo_lectura(obj, "Elegido", "Resumen")

    def execute(self, obj):
        L, a, h = BANCADA
        p = obj.Posicion
        out = [Part.makeBox(L, a, 100.0, p - V(L / 2, a / 2, 0))]
        rojas = [Part.makeCylinder(110.0, h - 300.0, p + V(x, 0, 100.0), V(0, 0, 1)) for x in (-250.0, 250.0)]
        _pinta(obj, [(out, GRIS), (rojas, ROJO_OSCURO)])


def nombre(g: dict) -> str:
    """«EBARA EVMS 15-5»."""
    return f"{g['fabricante']} {g['modelo']}"


def datos_de(grupo) -> dict:
    """Los datos del cuarto de bombas: lo que no se ha dicho es None."""
    d = {**N.datos_vacios(), **_json(grupo.Datos, {})}
    return {**d, "suelo_m": grupo.Posicion.z / 1000}


def curva_de(grupo) -> list:
    """La curva escrita a mano."""
    out = []
    for x in grupo.Curva:
        ns = re.findall(r"\d+(?:[.,]\d+)?", x)
        if len(ns) != 2:
            if x.strip():
                raise N.Duda(f"En la curva del grupo no entiendo «{x}». Escribe caudal ; altura, por ejemplo «12 ; 65».")
            continue
        out.append([float(n.replace(",", ".")) for n in ns])
    R.comprueba_curva(out)
    return out


class Tuberia(objects._Proxy):
    """La tubería, del grupo a cada BIE. Se vuelve a trazar sola si cambia lo que une."""
    TYPE = "RedAgua_PciRed"

    def __init__(self, obj):
        super().__init__(obj)
        g = "1. Recorrido"
        obj.addProperty("App::PropertyLink", "Grupo", g, "Grupo de presión")
        obj.addProperty("App::PropertyLinkList", "Bies", g, "BIE que alimenta")
        obj.addProperty("App::PropertyVectorList", "Subidas", g, "Puntos por los que cambia de planta")
        obj.addProperty("App::PropertyVectorList", "Pasos", g, "Puntos por los que tiene que pasar; la Z dice la planta")
        obj.addProperty("App::PropertyFloat", "AlturaTubo", g, "Del eje sobre el suelo de cada planta (mm). 0: 150 mm por debajo del techo, con la altura libre de la planta")
        obj.addProperty("App::PropertyInteger", "DNRamal", g, "Diámetro del tubo de una sola BIE").DNRamal = N.DEFAULTS["dn_ramal"]
        obj.addProperty("App::PropertyInteger", "DNPrincipal", g, "Diámetro mínimo del tubo común").DNPrincipal = N.DEFAULTS["dn_principal"]
        obj.addProperty("App::PropertyString", "Trazado", g, "Tramos (interno)")
        g = "2. Resultado"
        obj.addProperty("App::PropertyString", "Estado", g, "Último cálculo, o que hay que repetirlo")
        obj.addProperty("App::PropertyStringList", "Avisos", g, "Lo que hay que mirar del recorrido")
        obj.addProperty("App::PropertyStringList", "Comprobaciones", g, "Cálculo: comprobaciones")
        _solo_lectura(obj, "Estado", "Avisos", "Comprobaciones")
        obj.setEditorMode("Trazado", 2)

    def execute(self, obj):
        try:
            t = traza(obj)
        except N.Duda as e:
            obj.Trazado, obj.Avisos, obj.Estado, obj.Comprobaciones = "", [str(e)], "Sin trazar", []
            obj.Shape = Part.Shape()
            return
        nuevo = json.dumps({"nudos": t.red.nudos, "bies": t.red.bies, "tramos": [[x.a, x.b, x.dn, x.pts, t.planta_de.get(k, "")] for k, x in enumerate(t.red.tramos)]})
        if nuevo != obj.Trazado:
            obj.Trazado, obj.Estado, obj.Comprobaciones = nuevo, "Ha cambiado: hay que calcular otra vez", []
        obj.Avisos = t.avisos
        solidos = []
        for x in t.red.tramos:
            r = N.EN10255_M[x.dn][0] / 2
            solidos += [cilindro(a, b, r) for a, b in zip(x.pts, x.pts[1:]) if math.dist(a, b) > 1.0]
            solidos += [Part.makeSphere(r, V(*p)) for p in x.pts[1:-1]]
        _pinta(obj, [(solidos, ROJO)])


# ------------------------------------------------------------------ leer la planta
def planta_de(doc, rotulo: str):
    """La planta con ese rótulo."""
    return next((f for f in floors.floors(doc) if f.Label == rotulo), None)


def zonas_incendio(doc, planta) -> list:
    """[(rótulo, recintos, confirmada, uso)] de los sectores y cuartos de «Sectores de incendio» de una planta, si están hechos."""
    try:
        from redaire.gui import sectores_tool as st
    except ImportError:                          # todavía no está en esta versión
        return []
    return [(o.Label, st.recintos(o), bool(o.Confirmado) and not list(o.Dudas), o.Uso) for o in st.zonas_de(doc, planta) if o.Clase == "sector"]


def puertas_plano(planta) -> list:
    """Puertas del plano: [(las dos posiciones posibles de su hueco, ancho)], en coordenadas del modelo."""
    d = arq_tool.drawing(planta)
    roles, _ = arq_tool.roles_of(planta, d)
    out = []
    for c, r in roles.items():
        if r not in ("puertas", "ventanas"):
            continue
        for pl in d.layers.get(c, []):
            pl = arq_tool.to_model(planta, pl) if len(pl) > 2 else []
            a = arq._door_arc(pl) if pl else None
            if a:
                (x, y), ancho = a
                out.append(([((x + e[0]) / 2, (y + e[1]) / 2) for e in (pl[0], pl[-1])], ancho))
    return out


def _al_contorno(p, poly) -> float:
    def d(a, b):
        L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
        t = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L2)) if L2 else 0.0
        return math.dist(p, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    return min(d(a, b) for a, b in zip(poly, [*poly[1:], poly[0]]))


def puertas_de(recintos, puertas) -> tuple:
    """(salidas posibles, puertas de dentro [(punto, ancho)]) de un sector: la puerta que toca dos de sus recintos es de dentro; la que toca uno, puede ser
    una salida. Una salida posible no es una salida: lo dice el técnico."""
    fuera, dentro = [], []
    for huecos, ancho in puertas:
        mejor = None
        for p in huecos:
            ds = sorted(min(_al_contorno(p, q) for q in [r["contorno"], *r["huecos"]]) for r in recintos)
            if mejor is None or ds[0] < mejor[0][0]:
                mejor = (ds, p)
        ds, p = mejor
        if ds[0] > 450.0:
            continue
        if len(ds) > 1 and ds[1] <= 450.0:
            dentro.append((p, ancho))
        elif not any(math.dist(p, q) < 400.0 for q in fuera):        # las dos hojas de una puerta doble son una salida
            fuera.append(p)
    return fuera, dentro


def plazas_de(planta) -> list:
    """Centros de las plazas de aparcamiento del plano."""
    d = arq_tool.drawing(planta)
    roles, _ = arq_tool.roles_of(planta, d)
    return arq_tool.to_model(planta, arq.count_parking(d, roles).plazas)


# ------------------------------------------------------------------ crear
def prefijo(planta) -> str:
    """Lo que identifica a la planta en los códigos: «Sótano 1» → S1, «Planta 2» → P2, «Planta baja» → PB."""
    t = arq.norm(planta.Label)
    n = re.search(r"\d+", t)
    letra = "S" if "SOT" in t or t.startswith("S-") else "P"
    return letra + (n.group() if n else "B" if "BAJA" in t else re.sub(r"\W", "", t)[:3] or "0")


def codigo_libre(doc, planta) -> str:
    """El siguiente código de BIE de la planta."""
    ya = {b.Codigo for b in de_tipo(doc, Bie)}
    return next(c for c in (f"BIE-{prefijo(planta)}.{k:02d}" for k in range(1, 1000)) if c not in ya)


def crear_sector(doc, planta, recintos, salidas, puertas=(), plazas=(), zona="", etiqueta=""):
    """Sector sin BIE todavía."""
    s = _nuevo(doc, Sector, "RedAgua_PciSector", etiqueta or f"Sector con BIE, {planta.Label}")
    s.Planta, s.Zona = planta.Label, zona
    s.Recintos = json.dumps([{"contorno": [list(p) for p in r["contorno"]], "huecos": [[list(p) for p in h] for h in r["huecos"]], "z": float(planta.Cota)} for r in recintos])
    s.Puertas, s.Plazas = json.dumps([[list(p), a] for p, a in puertas]), json.dumps([list(p) for p in plazas])
    s.Salidas = [V(x, y, float(planta.Cota)) for x, y in salidas]
    if App.GuiUp:
        s.ViewObject.DisplayMode = "Flat Lines"
    return s


def crear_bie(doc, planta, p, n, mm=25, manguera=20.0, codigo=""):
    """BIE en un punto de la pared."""
    c = codigo or codigo_libre(doc, planta)
    b = _nuevo(doc, Bie, "RedAgua_Bie", c)
    b.Codigo, b.Posicion, b.Sentido = c, V(p[0], p[1], float(planta.Cota)), V(n[0], n[1], 0)
    b.Tipo, b.K, b.Manguera = TIPOS[mm == 45], N.BIE[mm]["K"], manguera
    return b


def completar(sec, mm=25, manguera=20.0) -> list:
    """Añade al sector las BIE que le faltan y las devuelve."""
    doc, f = sec.Document, planta_de(sec.Document, sec.Planta)
    faltan = col.propone(suelo_de(sec), [(p.x, p.y) for p in sec.Salidas], (manguera + N.CHORRO_M) * 1000, [tuple(p) for p in _json(sec.Plazas, [])],
                         [delante(b) for b in sec.Bies])
    # numeradas de izquierda a derecha y de arriba abajo, por franjas de 5 m
    nuevas = [crear_bie(doc, f, x.p, x.n, mm, manguera) for x in sorted(faltan, key=lambda x: (-round(x.p[1] / 5000), x.p[0]))]
    sec.Bies = list(sec.Bies) + nuevas
    enganchar(doc)
    return nuevas


def sitio_cercano(doc, planta, p):
    """(punto, sentido, sectores que toca) de la pared más próxima a un clic; None si no hay ninguna a menos de 1,5 m."""
    mejor = None
    for s in de_tipo(doc, Sector):
        if s.Planta != planta.Label:
            continue
        for r in _json(s.Recintos, []):
            for k, q in enumerate([r["contorno"], *r["huecos"]]):
                giro = 1.0 if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, [*q[1:], q[0]])) > 0 else -1.0
                giro = giro if k == 0 else -giro
                for a, b in zip(q, [*q[1:], q[0]]):
                    L = math.dist(a, b)
                    if L < col.PILAR_MIN:
                        continue
                    t = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L / L
                    m = min(.5, ARMARIO[0] / 2 / L)
                    t = max(m, min(1 - m, t))
                    x = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                    n = (-(b[1] - a[1]) / L * giro, (b[0] - a[0]) / L * giro)
                    d = math.dist(p, x) + (200.0 if (p[0] - x[0]) * n[0] + (p[1] - x[1]) * n[1] < 0 else 0.0)        # la cara del lado del clic
                    if d <= 1500.0 and (mejor is None or d < mejor[0]):
                        mejor = (d, x, n, s)
    return mejor and mejor[1:]


def sector_en(doc, planta, p):
    """El sector con BIE de la planta que contiene el punto, o None."""
    for s in de_tipo(doc, Sector):
        if s.Planta == planta.Label and any(arq.point_in_polygon(p, r["contorno"]) for r in _json(s.Recintos, [])):
            return s
    return None


def sitio_libre(pie, mira):
    """(punto, sentido, sector) de una BIE en una pared que no está en el contorno: dónde y hacia dónde mira. None si no apunta a ningún lado."""
    s, p = pie
    d = math.dist(p, mira)
    return None if d < 300.0 else (p, ((mira[0] - p[0]) / d, (mira[1] - p[1]) / d), s)


def enganchar(doc) -> None:
    """Todas las BIE de los sectores, en la red, si ya la hay."""
    bs = list(dict.fromkeys(b for s in de_tipo(doc, Sector) for b in s.Bies))
    for r in de_tipo(doc, Tuberia):
        if list(r.Bies) != bs:
            r.Bies = bs


def crear_grupo(doc, planta, p):
    """El grupo del proyecto: si ya hay uno, lo mueve."""
    g = next(iter(de_tipo(doc, Grupo)), None) or _nuevo(doc, Grupo, "RedAgua_PciGrupo", "Grupo de presión contra incendios")
    g.Posicion = V(p[0], p[1], float(planta.Cota))
    return g


def crear_red(doc, grupo, subidas=()):
    """La tubería del proyecto; si ya la hay, cambia sus subidas."""
    r = next(iter(de_tipo(doc, Tuberia)), None) or _nuevo(doc, Tuberia, "RedAgua_PciRed", "Tubería de las BIE")
    r.Grupo, r.Subidas = grupo, [V(x, y, 0) for x, y in subidas]
    enganchar(doc)
    return r


# ------------------------------------------------------------------ trazar y calcular
def _conductos(doc) -> tuple:
    """(huellas de los conductos de RedAire [(polígono, z bajo, z alto, nombre)], aviso si hay redes sin calcular)."""
    from redaire.gui import clash_tool
    redes = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Network"]
    if not redes:
        return [], ""
    ds, _ = clash_tool._ducts(doc)
    sin = [o.Label for o in redes if o.Name not in {d.group for d in ds}]
    return [(d.poly, d.z0, d.z1, f"el conducto {d.name} ({d.size})") for d in ds], \
        ("No he podido mirar si la tubería choca con " + ", ".join(sin) + ": calcula esa red en RedAire y vuelve a calcular aquí." if sin else "")


def altura_tubo(red, planta) -> float:
    """Cota del eje del tubo en una planta."""
    if red.AlturaTubo > 0:
        return float(planta.Cota) + red.AlturaTubo
    h = floors.altura_libre(planta)
    if h <= 0:
        raise N.Duda(f"Falta la altura libre de «{planta.Label}»: dila en «Plantas y planos», o escribe la altura del tubo (AlturaTubo) en la red.")
    return float(planta.Cota) + h - N.DEFAULTS["bajo_techo"]


def traza(red) -> tz.Trazado:
    """Recorrido de la red con lo que hay en el documento."""
    doc, g = red.Document, red.Grupo
    if g is None:
        raise N.Duda("Falta el grupo de presión.")
    bs = [b for b in red.Bies if b is not None]
    con, aviso = _conductos(doc)
    plantas, datos = [], {}
    suya = floors.floor_for_z(doc, g.Posicion.z + 1.0)
    for f in floors.floors(doc):
        suyas = [b for b in bs if floors.floor_for_z(doc, b.Posicion.z + 1.0) is f]
        if not suyas and f is not suya:
            continue
        datos.update({b.Codigo: {"tipo": tipo(b), "K": b.K} for b in suyas})
        recintos = [(r["contorno"], r["huecos"]) for s in de_tipo(doc, Sector) if s.Planta == f.Label for r in _json(s.Recintos, [])]
        z = altura_tubo(red, f)
        plantas.append(tz.Planta(f.Label, z, {b.Codigo: ((b.Posicion.x, b.Posicion.y), (b.Sentido.x, b.Sentido.y), b.Posicion.z + b.Altura) for b in suyas}, recintos, con,
                                 [(p.x, p.y) for p in red.Pasos if floors.floor_for_z(doc, p.z + 1.0) is f]))
    if len(datos) < len(bs):
        raise N.Duda("Hay dos BIE con el mismo código: cambia uno.")
    sim = datos_de(g)["simultaneas"]
    t = tz.traza(plantas, ((g.Posicion.x, g.Posicion.y), suya.Label if suya else "", g.Posicion.z + BANCADA[2] - 500.0), datos, [(p.x, p.y) for p in red.Subidas],
                 red.DNRamal, red.DNPrincipal, sim)
    if aviso:
        t.avisos.append(aviso)
    return t


def trazada(obj) -> bool:
    """Si la tubería ya tiene su trazado."""
    return bool(_json(obj.Trazado, None))


def red_de(obj) -> R.Red:
    """La red guardada, lista para calcular."""
    d = _json(obj.Trazado, None)
    if not d:
        raise N.Duda(" ".join(obj.Avisos) or "Falta trazar la tubería.")
    return R.Red({k: tuple(p) for k, p in d["nudos"].items()}, [R.Tramo(a, b, dn, [tuple(p) for p in pts]) for a, b, dn, pts, _ in d["tramos"]], d["bies"])


class Calculo:
    """Todo lo que enseña la ventana del cálculo."""

    def __init__(self, obj, red, datos, resultado, modelo, q_nominal, fuente, probados, cambios):
        self.obj, self.red, self.datos, self.r, self.modelo, self.q_nominal = obj, red, datos, resultado, modelo, q_nominal
        self.fuente, self.probados, self.cambios = fuente, probados, cambios
        self.colocacion = [(s.Label, c) for s in de_tipo(obj.Document, Sector) for c in revision(s).lineas]
        self.lineas = com.comprobar(red, datos, resultado, q_nominal) if resultado else []
        self.veredicto = com.resumen([*self.lineas, *(c for _, c in self.colocacion)]) if resultado else N.NO_CUMPLE


def calcular(doc) -> Calculo:
    """Calcula la red del proyecto, elige el grupo si está en automático y lo apunta en los objetos."""
    obj = next(iter(de_tipo(doc, Tuberia)), None)
    if obj is None or obj.Grupo is None:
        raise N.Duda("Falta la tubería: pulsa «Cuarto de bombas y tubería».")
    g, red = obj.Grupo, red_de(obj)
    d, todos = datos_de(g), [{**x, "modelo": nombre(x)} for x in N.grupos()]
    probados, cambios, r, q, fuente = {}, [], None, None, ""
    if g.Modelo == A_MANO:
        modelo, curva, q, fuente = "Grupo de la ficha", curva_de(g), g.CaudalNominal or None, "curva escrita por el técnico"
        r = R.calcular(red, d, curva)
    elif g.Modelo == AUTO:
        res = com.elige_grupo(red, d, todos)
        probados = {m: x if isinstance(x, str) else "cumple" for m, x in res.items()}
        modelo = next((m for m, x in res.items() if not isinstance(x, str)), "")
        r = res.get(modelo)
    else:
        modelo = g.Modelo
        r = R.calcular(red, d, next(x for x in todos if x["modelo"] == modelo)["curva"])
    de_catalogo = next((x for x in todos if x["modelo"] == modelo), None)
    if de_catalogo:
        q, fuente = de_catalogo["q_nominal"], de_catalogo["fuente"]
    if r is None or any(c.veredicto == N.NO_CUMPLE for c in com._bies(red, r)):
        cambios = com.que_cambiar(red, d, modelo, todos)
    k = Calculo(obj, red, d, r, modelo, q, fuente, probados, cambios)
    g.Elegido = modelo or "Ninguno del catálogo cumple"
    g.Resumen = [f"{c[1]}: {'sin dato' if d[c[0]] is None else 'sí' if d[c[0]] is True else 'no' if d[c[0]] is False else d[c[0]]}" for c in N.CAMPOS]
    obj.Comprobaciones = [f"{c.titulo}: {c.valor}. {c.veredicto}" for c in k.lineas]
    obj.Estado = f"{k.veredicto} con {modelo}" if modelo else "NO CUMPLE: ningún grupo del catálogo vale"
    filas = {x[0]: x for x in R.filas_bies(r)} if r else {}
    for b in obj.Bies:
        x = filas.get(b.Codigo)
        b.Resultado = f"De {x[1]} a {x[3]} bar; {x[4]} l/min como mínimo" if x else "Sin calcular"
    return k


def siguiente(doc) -> str:
    """Qué toca hacer ahora."""
    secs, r = de_tipo(doc, Sector), next(iter(de_tipo(doc, Tuberia)), None)
    if not secs:
        return "Empieza por «Sector y BIE»: pincha dentro del garaje o del local."
    mal = [s for s in secs if any(N.NO_CUMPLE in c or N.PENDIENTE in c for c in s.Comprobaciones)]
    if mal:
        return f"En «{mal[0].Label}» falta algo de la colocación: mira sus Comprobaciones, o añade y mueve las BIE con «Poner o mover una BIE»."
    if r is None:
        return "Siguiente: «Cuarto de bombas y tubería». Si hay más plantas con BIE, haz antes su sector."
    if not _json(r.Trazado, None):
        return " ".join(r.Avisos)
    g = r.Grupo
    if g is not None and any(v is None for v in datos_de(g).values()):
        return "Siguiente: «Depósito, aspiración y bomba». Lo que no sepas todavía sale como PENDIENTE."
    return "Siguiente: «Calcular la red de BIE»."
