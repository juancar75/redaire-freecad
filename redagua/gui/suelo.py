# SPDX-License-Identifier: GPL-3.0-or-later
"""Suelo radiante en FreeCAD: colector con sus puertos, espiral de cada sala y tubos entre los dos.

Tres objetos que se recalculan solos al cambiar cualquier propiedad:

* **Sala con suelo radiante** (``RedAgua_SueloSala``): contorno, puerta, paso, muebles… Su forma es el tubo.
* **Colector** (``RedAgua_Colector``): tantas salidas como circuitos tengan sus salas, y sus puertos.
* **Tubos al colector** (``RedAgua_SueloTubos``): la ida y el retorno de cada circuito hasta su puerto.

Los **muebles y duchas** (``RedAgua_SueloZona``) son contornos sin tubo que la espiral rodea. Sobre ellos, ``suelo_piezas.py`` pone lo que se
identifica: un objeto por circuito, termostato, cable, caja y panel, con su código y sus datos.
"""
from __future__ import annotations

import json
import math
import os

import FreeCAD as App
import FreeCADGui as Gui
import Part

from redaire.gui import bancos, objects
from redaire.gui.qt import QtCore, QtWidgets
from redaire.gui.route_tool import plane_point

from ..core import suelo_calculo as calc
from ..core import suelo_codigo as cod
from ..core import suelo_medicion as med
from ..core import suelo_regulacion as reg
from ..core import suelo_trazado as tz

V = App.Vector
ROJO, AZUL, LATON, GRIS = (0.86, 0.16, 0.12), (0.10, 0.40, 0.85), (0.80, 0.68, 0.38), (0.55, 0.60, 0.65)
_ICONS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icons")
#: HIPÓTESIS: eje del tubo bajo el suelo acabado (mm)
Z_TUBO = -55.0


# ------------------------------------------------------------------ geometría
def tubo(pts, r: float, radio: float) -> list:
    """Sólidos de un tubo por ``pts`` (3D), con curvas de radio ``radio`` donde quepan."""
    out = []
    for t in tz.curvado(pts, radio, r):
        a, b = V(*t.a), V(*t.b)
        if t.radio:
            cara = Part.Face(Part.Wire(Part.Circle(a, V(*t.sentido), r).toShape()))
            out.append(cara.revolve(V(*t.centro), V(*t.eje), t.angulo))
        else:
            out.append(Part.makeCylinder(r, (b - a).Length, a, b - a))
    return out


def _pinta(obj, grupos) -> None:
    """Forma compuesta y color de cada grupo de sólidos."""
    solidos = [s for g, _ in grupos for s in g]
    obj.Shape = Part.makeCompound(solidos) if solidos else Part.Shape()
    if App.GuiUp and solidos:
        obj.ViewObject.DiffuseColor = [c for g, c in grupos for s in g for _ in s.Faces]


def _xy(pts):
    return [(p.x, p.y) for p in pts]


# ------------------------------------------------------------------ objetos
class Zona(objects._Proxy):
    """Mueble, ducha u otra zona sin tubo."""
    TYPE = "RedAgua_SueloZona"

    def __init__(self, obj):
        super().__init__(obj)
        obj.addProperty("App::PropertyVectorList", "Contorno", "Zona sin tubo", "Esquinas de la zona")

    def execute(self, obj):
        p = list(obj.Contorno)
        if len(p) > 2:
            obj.Shape = Part.Face(Part.makePolygon(p + [p[0]]))


class Sala(objects._Proxy):
    """Sala con suelo radiante: sus datos y el tubo de sus circuitos."""
    TYPE = "RedAgua_SueloSala"

    def __init__(self, obj):
        super().__init__(obj)
        g = "1. Sala"
        obj.addProperty("App::PropertyVectorList", "Contorno", g, "Esquinas de la sala")
        obj.addProperty("App::PropertyVector", "Entrada", g, "Por dónde entran los tubos (la puerta)")
        obj.addProperty("App::PropertyLinkList", "SinTubo", g, "Muebles, duchas… que la espiral rodea")
        g = "2. Tubo"
        obj.addProperty("App::PropertyFloat", "Paso", g, "Paso del tubo (mm)").Paso = 200.0
        obj.addProperty("App::PropertyEnumeration", "Ventanal", g, "Pared con el paso más junto, vista desde la puerta")
        obj.Ventanal = list(tz.FACHADAS)
        obj.addProperty("App::PropertyFloat", "PasoVentanal", g, "Paso junto al ventanal (mm)").PasoVentanal = 100.0
        obj.addProperty("App::PropertyFloat", "FranjaVentanal", g, "Ancho de esa franja (mm)").FranjaVentanal = 1000.0
        obj.addProperty("App::PropertyFloat", "Separacion", g, "Del tubo a paredes y muebles (mm)")
        obj.Separacion = tz.DEFAULTS["separacion"]
        obj.addProperty("App::PropertyInteger", "Circuitos", g, "Circuitos de la sala (0: los que hagan falta)")
        obj.addProperty("App::PropertyFloat", "TuboMaximo", g, "Metros máximos por circuito, según el fabricante")
        obj.TuboMaximo = 120.0
        obj.addProperty("App::PropertyFloat", "Diametro", g, "Diámetro exterior del tubo (mm)")
        obj.Diametro = calc.DEFAULTS["d_ext"]
        g = "3. Cálculo"
        obj.addProperty("App::PropertyFloat", "Carga", g, "Carga de calefacción de la sala (W)")
        obj.addProperty("App::PropertyFloat", "TemperaturaInterior", g, "°C").TemperaturaInterior = 20.0
        obj.addProperty("App::PropertyFloat", "ResistenciaAcabado", g, "Del acabado del suelo (m²K/W)")
        obj.ResistenciaAcabado = 0.10
        obj.addProperty("App::PropertyFloat", "Mortero", g, "Mortero por encima del tubo (mm)").Mortero = calc.DEFAULTS["mortero_m"] * 1000
        obj.addProperty("App::PropertyEnumeration", "Debajo", g, "Qué hay debajo: fija el aislante mínimo").Debajo = list(calc.DEBAJO)
        obj.addProperty("App::PropertyFloat", "ResistenciaAislante", g, "Bajo el tubo (m²K/W)").ResistenciaAislante = 0.75
        obj.addProperty("App::PropertyFloat", "TemperaturaDebajo", g, "Del local de debajo, o la exterior de proyecto (°C)").TemperaturaDebajo = 20.0
        obj.addProperty("App::PropertyBool", "Bano", g, "Baño: el suelo puede llegar a más temperatura")
        g = "4. Resultado"
        obj.addProperty("App::PropertyFloat", "AreaNeta", g, "Sala menos muebles (m²)")
        obj.addProperty("App::PropertyFloat", "SinCubrir", g, "Suelo que queda sin tubo (m²)")
        obj.addProperty("App::PropertyFloat", "MetrosTubo", g, "Tubo dentro de la sala (m)")
        obj.addProperty("App::PropertyString", "Estado", g, "Avisos del trazado")
        obj.addProperty("App::PropertyString", "Trazado", g, "Espirales (interno)")
        for p in ("AreaNeta", "SinCubrir", "MetrosTubo", "Estado"):
            obj.setEditorMode(p, 1)
        obj.setEditorMode("Trazado", 2)

    def execute(self, obj):
        if len(obj.Contorno) < 3:
            return
        z = obj.Contorno[0].z
        try:
            t = tz.circuitos(_xy(obj.Contorno), (obj.Entrada.x, obj.Entrada.y), obj.Paso,
                             [_xy(s.Contorno) for s in obj.SinTubo], obj.Ventanal, obj.PasoVentanal, obj.FranjaVentanal,
                             obj.Circuitos, obj.TuboMaximo, obj.Separacion)
        except tz.Duda as e:
            obj.Estado, obj.Trazado = str(e), "[]"
            obj.AreaNeta = obj.SinCubrir = obj.MetrosTubo = 0.0
            obj.Shape = Part.makePolygon(list(obj.Contorno) + [obj.Contorno[0]])
            App.Console.PrintWarning(f"RedAgua: {obj.Label}: {e}\n")
            return
        obj.AreaNeta, obj.SinCubrir = round(t.area_m2, 2), round(t.sin_cubrir_m2, 2)
        obj.MetrosTubo = round(sum(x.largo for e in t.espirales for x in tz.curvado(
            [(*q, z) for q in e.puntos], tz.DEFAULTS["radio"], obj.Diametro / 2)) / 1000, 1)
        obj.Estado = " ".join(t.avisos) or "Correcto"
        obj.Trazado = json.dumps([[e.puntos, e.entrada, e.sentido, e.area_m2, e.area_fachada_m2] for e in t.espirales])
        grupos = []
        for e in t.espirales:
            p = [(x, y, z + Z_TUBO) for x, y in e.puntos]
            m = _mitad(p)
            grupos += [(tubo(p[:m] + [_medio(p, m)], obj.Diametro / 2, tz.DEFAULTS["radio"]), ROJO),
                       (tubo([_medio(p, m)] + p[m:], obj.Diametro / 2, tz.DEFAULTS["radio"]), AZUL)]
        _pinta(obj, grupos)


def _mitad(p) -> int:
    """Índice del primer punto pasada la mitad del tubo."""
    L, acc = tz.largo(p) / 2, 0.0
    for i, (a, b) in enumerate(zip(p, p[1:]), 1):
        acc += math.dist(a, b)
        if acc >= L:
            return i
    return len(p) - 1


def _medio(p, i):
    return tuple((a + b) / 2 for a, b in zip(p[i - 1], p[i]))


def espirales(sala) -> list:
    """Espirales guardadas de una sala."""
    return [tz.Espiral([tuple(q) for q in p], tuple(e), tuple(s), a, f)
            for p, e, s, a, f in json.loads(sala.Trazado or "[]")]


class Colector(objects._Proxy):
    """Colector genérico (HIPÓTESIS de medidas, ``tz.COLECTOR``) con todos sus puertos."""
    TYPE = "RedAgua_Colector"

    def __init__(self, obj):
        super().__init__(obj)
        g = "Colector"
        obj.addProperty("App::PropertyVector", "Posicion", g, "En la pared, a la cota del suelo")
        obj.addProperty("App::PropertyVector", "Sentido", g, "Hacia dónde salen los tubos").Sentido = V(1, 0, 0)
        obj.addProperty("App::PropertyLinkList", "Salas", g, "Salas que alimenta")
        obj.addProperty("App::PropertyEnumeration", "Fabricante", g, "Catálogo del tubo, el colector y los paneles")
        obj.Fabricante = [med.SIN_ELEGIR] + list(med.fabricantes())
        obj.addProperty("App::PropertyInteger", "SalidasMinimas", g, "Salidas aunque haya menos circuitos (reserva)")
        obj.addProperty("App::PropertyInteger", "Salidas", g, "Circuitos que tiene")
        obj.addProperty("App::PropertyStringList", "Puertos", g, "Puntos de conexión: nombre y posición en el proyecto (mm)")
        obj.setEditorMode("Salidas", 1)
        obj.setEditorMode("Puertos", 1)
        al_dia(obj)

    def onDocumentRestored(self, obj):
        """Proyectos de antes de los códigos."""
        al_dia(obj)

    def execute(self, obj):
        al_dia(obj)
        n = max(2, obj.SalidasMinimas, sum(len(espirales(s)) for s in obj.Salas))
        obj.Salidas = n
        pos, sen = tuple(obj.Posicion), _sentido(obj)
        sale = {"ida": "salida", "retorno": "entrada"}
        obj.Puertos = ["{} ({}{}): {:.0f}, {:.0f}, {:.0f}".format(
            cod.puerto(obj.Codigo, p.clave), p.nombre, ", " + sale[p.barra] if p.clave.startswith("C") else "", *tz.al_mundo(p.pos, pos, sen))
            for p in tz.puertos(n, medidas(obj))]
        colores = {"gris": GRIS, "laton": LATON, "ida": ROJO, "retorno": AZUL}
        grupos = {k: [] for k in colores}
        for _, color, a, b, rad in tz.piezas_colector(n, medidas(obj)):
            grupos[color].append(cilindro(tz.al_mundo(a, pos, sen), tz.al_mundo(b, pos, sen), rad))
        _pinta(obj, [(g, colores[k]) for k, g in grupos.items()])


def cilindro(a, b, r):
    """Cilindro entre dos puntos."""
    a, b = V(*a), V(*b)
    return Part.makeCylinder(r, (b - a).Length, a, b - a)


def al_dia(col) -> None:
    """Pone a un colector las propiedades de código y regulación si no las tiene."""
    if not hasattr(col, "Codigo"):
        col.addProperty("App::PropertyString", "Codigo", "Colector", "Empieza los códigos de todo lo suyo: C1, C1.03…")
        col.Codigo = cod.siguiente([c.Codigo for c in de_tipo(col.Document, Colector) if hasattr(c, "Codigo")])
    if not hasattr(col, "Conexion"):
        g = "Regulación"
        col.addProperty("App::PropertyEnumeration", "Conexion", g, "Cómo van los termostatos a la caja de conexiones").Conexion = list(reg.CONEXIONES)
        col.addProperty("App::PropertyFloat", "AlturaCable", g, "Altura del recorrido del cable sobre el suelo (mm)")
        col.AlturaCable = reg.DEFAULTS["altura_cable"]
    if not hasattr(col, "Panel"):
        col.addProperty("App::PropertyEnumeration", "Panel", "Colector", "Panel aislante, con el tubo que pide")
        col.Panel = [med.MAS_BARATO]
    ops = med.paneles(col.Fabricante)
    if col.getEnumerationsOfProperty("Panel") != ops:    # ha cambiado de fabricante
        antes = col.Panel
        col.Panel = ops
        col.Panel = antes if antes in ops else ops[0]


def catalogo(col):
    """Catálogo del fabricante de un colector, con su panel: el elegido o el más barato que llegue al aislante de sus salas."""
    return med.catalogo(col.Fabricante, col.Panel, max([s.ResistenciaAislante for s in col.Salas] or [0.75]))


def medidas(col) -> dict:
    """Medidas del colector que da su fabricante, si las da."""
    return ((med.catalogo(col.Fabricante) or {}).get("colector") or {}).get("medidas") or {}


def _sentido(col):
    s = V(col.Sentido.x, col.Sentido.y, 0)
    s = s.normalize() if s.Length > 1e-6 else V(1, 0, 0)
    return (s.x, s.y)


class Tubos(objects._Proxy):
    """Ida y retorno de cada circuito, de su puerto del colector a su espiral."""
    TYPE = "RedAgua_SueloTubos"

    def __init__(self, obj):
        super().__init__(obj)
        g = "Tubos al colector"
        obj.addProperty("App::PropertyLink", "Colector", g, "Colector del que salen")
        obj.addProperty("App::PropertyLinkList", "Salas", g, "Salas a las que van")
        obj.addProperty("App::PropertyVectorList", "Muros", g, "Paredes de las salas sin tubo, de dos en dos puntos")
        obj.addProperty("App::PropertyLinkList", "Otros", g, "Lo de los demás colectores: sus salas y los tubos ya puestos, que no se pisan")
        obj.addProperty("App::PropertyString", "Estado", g, "Avisos")
        obj.addProperty("App::PropertyString", "Circuitos", g, "Reparto de salidas (interno)")
        obj.addProperty("App::PropertyString", "Paso", g, "Salas de paso y huecos con junta, leídos del plano (interno)")
        obj.setEditorMode("Estado", 1)
        obj.setEditorMode("Circuitos", 2)
        obj.setEditorMode("Paso", 2)

    def execute(self, obj):
        col, salas = obj.Colector, [s for s in obj.Salas if espirales(s)]
        obj.Circuitos = "[]"
        if col is None or not salas:
            obj.Estado, obj.Shape = "Sin circuitos todavía", Part.Shape()
            return
        pos, sen = tuple(col.Posicion), _sentido(col)

        def dato(s):
            return tz.Sala(_xy(s.Contorno), (s.Entrada.x, s.Entrada.y), espirales(s), [_xy(z.Contorno) for z in s.SinTubo])
        otros = list(getattr(obj, "Otros", []))
        puestos = [[q[:2] for q in d[k]] for t in otros if objects.proxy_type(t) == self.TYPE for d in json.loads(t.Circuitos or "[]")
                   for k in ("ida", "retorno")]
        datos = [dato(s) for s in salas]
        try:
            cs = tz.conectar(datos, pos[:2], sen, list(zip(_xy(obj.Muros[::2]), _xy(obj.Muros[1::2]))),
                             ajenas=[dato(s) for s in otros if objects.proxy_type(s) == Sala.TYPE], obstaculos=puestos)
        except tz.Duda as e:
            obj.Estado, obj.Shape = str(e), Part.Shape()
            App.Console.PrintWarning(f"RedAgua: {e}\n")
            return
        n, ida, ret, info = col.Salidas, [], [], []
        hueco = (n - len(cs)) // 2                   # con salidas de reserva, los circuitos van centrados
        for c in cs:
            z = pos[2] + Z_TUBO
            r = salas[c.sala].Diametro / 2
            dato = {"sala": salas[c.sala].Name, "espiral": c.espiral, "salida": c.salida + hueco + 1, "pasamuros": c.pasamuros}
            for lado, plano, dst in (("ida", c.ida, ida), ("retorno", c.retorno, ret)):
                p = tz.bajante(f"C{c.salida + hueco + 1}-{lado}", n, plano[0], z, pos, sen, medidas(col)) + [(x, y, z) for x, y in plano]
                dato[lado] = p
                dst += tubo(p, r, tz.DEFAULTS["radio"])
            info.append(dato)
        obj.Circuitos = json.dumps(info)             # de menor a mayor salida
        pm = sum(c.pasamuros for c in cs)
        obj.Estado = f"Atraviesan pared fuera de una puerta {pm} veces: hacen falta pasamuros" if pm else "Correcto"
        _pinta(obj, [(ida, ROJO), (ret, AZUL)])
        from .suelo_piezas import pide_poner_al_dia
        pide_poner_al_dia(obj.Document)


# ------------------------------------------------------------------ crear
def _nuevo(doc, cls, nombre, etiqueta):
    o = doc.addObject("Part::FeaturePython", nombre)
    cls(o)
    bancos.marcar(o, "RedAgua")
    o.Label = etiqueta
    if App.GuiUp:
        from redaire.gui.viewproviders import SimpleViewProvider
        SimpleViewProvider(o.ViewObject, os.path.join(_ICONS, f"{nombre}.svg"))
        if cls is not Zona:                          # sin aristas: a lo lejos taparían el rojo y el azul
            o.ViewObject.DisplayMode = "Shaded"
    return o


def de_tipo(doc, cls) -> list:
    """Objetos de una clase de este módulo."""
    return [o for o in doc.Objects if objects.proxy_type(o) == cls.TYPE] if doc else []


def crear_colector(doc, pos, sentido):
    """Colector en ``pos`` (pared, cota del suelo) mirando hacia ``sentido``, con los tubos a las salas que no tengan."""
    c = _nuevo(doc, Colector, "RedAgua_Colector", f"Colector {len(de_tipo(doc, Colector)) + 1}")
    c.Posicion, c.Sentido = V(*pos), V(*sentido, 0)
    con = {s.Name for o in de_tipo(doc, Colector) for s in o.Salas}
    libres = [s for s in de_tipo(doc, Sala) if s.Name not in con and abs(s.Contorno[0].z - pos[2]) < 1000]
    c.Salas = libres
    t = _nuevo(doc, Tubos, "RedAgua_SueloTubos", f"Tubos del {c.Label.lower()}")
    t.Colector, t.Salas = c, libres
    enlazar(doc)
    doc.recompute()
    return c


def enlazar(doc) -> None:
    """Dice a los tubos de cada colector cuáles son las salas de los demás de su planta y los tubos puestos antes, para no pisarlos."""
    ts = [t for t in de_tipo(doc, Tubos) if t.Colector]
    for i, t in enumerate(ts):
        if not hasattr(t, "Otros"):
            t.addProperty("App::PropertyLinkList", "Otros", "Tubos al colector", "Lo de los demás colectores")
        cerca = [(j, o) for j, o in enumerate(ts) if j != i and abs(o.Colector.Posicion.z - t.Colector.Posicion.z) < 1000]
        nuevo = [o for j, o in cerca if j < i] + [s for _, o in cerca for s in o.Salas if s not in t.Salas]
        if list(t.Otros) != nuevo:
            t.Otros = nuevo


def crear_zona(doc, contorno, z: float, nombre: str = "Mueble"):
    """Zona sin tubo; se apunta sola en las salas que la contienen."""
    o = _nuevo(doc, Zona, "RedAgua_SueloZona", nombre)
    o.Contorno = [V(x, y, z) for x, y in contorno]
    if App.GuiUp:
        o.ViewObject.ShapeColor, o.ViewObject.Transparency = (0.75, 0.75, 0.72), 40
    cx = sum(p[0] for p in contorno) / len(contorno), sum(p[1] for p in contorno) / len(contorno)
    for s in de_tipo(doc, Sala):
        if abs(s.Contorno[0].z - z) < 1000 and tz.dentro(cx, _xy(s.Contorno)):
            s.SinTubo = list(s.SinTubo) + [o]
    doc.recompute()
    return o


def crear_sala(doc, contorno, entrada, z: float, nombre: str = "Sala", **datos):
    """Sala con su espiral, enganchada al colector de su planta más cercano (si lo hay)."""
    s = _nuevo(doc, Sala, "RedAgua_SueloSala", nombre)
    s.Contorno = [V(x, y, z) for x, y in contorno]
    s.Entrada = V(*entrada, z)
    s.SinTubo = [o for o in de_tipo(doc, Zona) if abs(o.Contorno[0].z - z) < 1000 and tz.dentro(
        (sum(p.x for p in o.Contorno) / len(o.Contorno), sum(p.y for p in o.Contorno) / len(o.Contorno)), contorno)]
    for k, v in datos.items():
        setattr(s, k, v)
    cols = [c for c in de_tipo(doc, Colector) if abs(c.Posicion.z - z) < 1000]
    if cols:
        c = min(cols, key=lambda c: (c.Posicion - s.Entrada).Length)
        c.Salas = list(c.Salas) + [s]
        for t in de_tipo(doc, Tubos):
            if t.Colector == c:
                t.Salas = list(t.Salas) + [s]
        enlazar(doc)
    doc.recompute()
    return s


# ------------------------------------------------------------------ cálculo
def ejes(doc, t) -> list:
    """Eje completo de cada circuito de unos «Tubos», por salida: [(dato, sala, [ida, espiral hasta la mitad, espiral desde la
    mitad, retorno])], cada parte como lista de ``tz.Tramo`` en el sentido del agua."""
    out = []
    for d in sorted(json.loads(t.Circuitos or "[]"), key=lambda d: d["salida"]):
        s = doc.getObject(d["sala"])
        p = [(x, y, s.Contorno[0].z + Z_TUBO) for x, y in espirales(s)[d["espiral"]].puntos]
        m, r, rc = _mitad(p), s.Diametro / 2, tz.DEFAULTS["radio"]
        out.append((d, s, [tz.curvado(d["ida"], rc, r), tz.curvado(p[:m] + [_medio(p, m)], rc, r),
                           tz.curvado([_medio(p, m)] + p[m:], rc, r), tz.curvado(d["retorno"][::-1], rc, r)]))
    return out


def calcular(doc) -> list:
    """[(colector, Resultado)] de cada colector con circuitos, en el orden de sus salidas y todos con la misma impulsión."""
    cols, grupos = [], []
    for t in de_tipo(doc, Tubos):
        cs, van, es_ = [], {}, ejes(doc, t)
        if t.Colector:
            al_dia(t.Colector)
        for d, s, partes in es_:
            van[s.Name] = kn = van.get(s.Name, 0) + 1
            k, es, tramos = d["espiral"], espirales(s), [x for p in partes for x in p]
            e, total = es[k], sum(x.area_m2 for x in es)
            cs.append(calc.Circuito(
                cod.completo(cod.circuito(t.Colector.Codigo, d["salida"]), s.Label, kn, len(es)), e.area_m2, e.area_fachada_m2, s.Paso,
                s.PasoVentanal if s.Ventanal != "Ninguna" else 0.0, sum(x.largo for x in tramos) / 1000,
                s.Carga * e.area_m2 / total, s.TemperaturaInterior, s.ResistenciaAcabado, s.ResistenciaAislante,
                s.TemperaturaDebajo, s.Bano, [(x.angulo, x.radio) for x in tramos if x.radio],
                getattr(s, "Mortero", 0.0) / 1000, getattr(s, "Debajo", calc.DEBAJO[0])))
        if cs:
            al_dia(t.Colector)
            cat = catalogo(t.Colector)
            cols.append(t.Colector)
            grupos.append((cs, calc.del_catalogo(cat)))
    return list(zip(cols, calc.calcular_juntos(grupos)))


class Tabla(QtWidgets.QDialog):
    """Tabla de circuitos de cada colector."""

    def __init__(self, res, parent=None):
        super().__init__(parent)
        self.setWindowTitle("RedAgua · Circuitos del suelo radiante")
        self.resize(1120, 420)
        lay = QtWidgets.QVBoxLayout(self)
        for col, r in res:
            lay.addWidget(QtWidgets.QLabel(
                f"<b>{col.Label}</b>: impulsión {r.impulsion:.1f} °C (la fija {r.manda}), caudal {r.caudal_kg_h:.0f} kg/h, "
                f"pérdida del circuito más desfavorable {r.dp_mbar:.0f} mbar"))
            filas = calc.filas(r)
            t = QtWidgets.QTableWidget(len(filas), len(calc.CABECERA))
            t.setHorizontalHeaderLabels(calc.CABECERA)
            for i, f in enumerate(filas):
                for j, v in enumerate(f):
                    t.setItem(i, j, QtWidgets.QTableWidgetItem(v))
            t.verticalHeader().hide()
            t.setWordWrap(True)
            t.resizeColumnsToContents()
            t.horizontalHeader().setStretchLastSection(True)
            t.setColumnWidth(len(calc.CABECERA) - 1, 260)
            t.resizeRowsToContents()
            lay.addWidget(t)
        aviso = QtWidgets.QLabel(f"Cálculo según {calc.NORMA}. " + ". ".join(dict.fromkeys(r.aviso_dp for _, r in res)) + ".")
        aviso.setWordWrap(True)
        lay.addWidget(aviso)


# ------------------------------------------------------------------ mediciones e IFC
def obras(doc, vs=None, gs=None) -> list:
    """[(colector o bomba de calor, materiales, rollos, fuente)]. ``vs`` y ``gs``: sus inventarios y sus bombas de calor, si ya están."""
    from .suelo_piezas import con_generador, inventarios
    vs = inventarios(doc) if vs is None else vs
    gs = con_generador(doc, vs) if gs is None else gs
    return [(v.codigo, v.materiales, v.rollos, v.catalogo.get("fuente") or "sin fabricante elegido: faltan referencias y rollos")
            for v in [*vs, *gs]]


def _tabla(cabecera, filas, alto=None):
    """Tabla de solo lectura ajustada a su texto."""
    t = QtWidgets.QTableWidget(len(filas), len(cabecera))
    t.setHorizontalHeaderLabels(list(cabecera))
    t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
    for i, f in enumerate(filas):
        for j, v in enumerate(f):
            t.setItem(i, j, QtWidgets.QTableWidgetItem(v))
    t.verticalHeader().hide()
    t.setWordWrap(True)
    t.resizeColumnsToContents()
    for j in range(len(cabecera)):
        t.setColumnWidth(j, min(t.columnWidth(j), 330))
    t.horizontalHeader().setStretchLastSection(True)
    t.resizeRowsToContents()
    return t


class Mediciones(QtWidgets.QDialog):
    """Materiales y rollos de cada colector, con su CSV y su BC3."""

    def __init__(self, obras_, parent=None):
        super().__init__(parent)
        self.obras = obras_
        self.setWindowTitle("RedAgua · Mediciones y materiales")
        self.resize(1500, 760)
        lay = QtWidgets.QVBoxLayout(self)
        for nombre, ms, plan, fuente in obras_:
            lay.addWidget(QtWidgets.QLabel(f"<b>{nombre}</b>: materiales"))
            lay.addWidget(_tabla(med.CABECERA, med.filas(ms)), 3)
            if plan:
                lay.addWidget(QtWidgets.QLabel("Rollos: cada circuito, de una pieza"))
                lay.addWidget(_tabla(med.CABECERA_ROLLOS, med.filas_rollos(plan)), 2)
            f = QtWidgets.QLabel(f"Fuente: {fuente}")
            f.setWordWrap(True)
            lay.addWidget(f)
        lay.addWidget(QtWidgets.QLabel("<b>Cómo se ha medido</b>"))
        lay.addWidget(_tabla(med.CAB_CRITERIOS, med.filas_criterios([ms for _, ms, _, _ in obras_])), 2)
        from .suelo_piezas import con_generador, inventarios, revision
        vs = inventarios(App.ActiveDocument)
        lay.addWidget(QtWidgets.QLabel("<b>Identificación y conexiones</b>"))
        lay.addWidget(_tabla(("Revisa",), [(x,) for x in revision(vs, con_generador(App.ActiveDocument, vs))] or [("Todo identificado y conectado",)]), 1)
        fila = QtWidgets.QHBoxLayout()
        for txt, ext, hace in (("Guardar para Excel (CSV)…", "csv", med.escribe_csv), ("Guardar para Presto (BC3)…", "bc3", _bc3)):
            b = QtWidgets.QPushButton(txt)
            b.clicked.connect(lambda *_, e=ext, h=hace: self.guardar(e, h))
            fila.addWidget(b)
        lay.addLayout(fila)

    def guardar(self, ext, hace):
        """Pregunta dónde y escribe."""
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar mediciones", f"suelo_radiante.{ext}", f"*.{ext}")
        if ruta:
            hace(self.obras, ruta)


def _bc3(obras_, ruta):
    with open(ruta, "w", encoding="cp1252", errors="replace", newline="") as fh:
        fh.write(med.bc3(obras_))


def mostrar_mediciones():
    """Tabla de materiales; si no hay fabricante, lo pregunta antes."""
    doc = App.ActiveDocument
    cols = [t.Colector for t in de_tipo(doc, Tubos) if json.loads(t.Circuitos or "[]")]
    if not cols:
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua", "Faltan el colector o alguna sala.")
        return
    for c in cols:
        if c.Fabricante == med.SIN_ELEGIR:
            v, ok = QtWidgets.QInputDialog.getItem(Gui.getMainWindow(), "RedAgua", f"Fabricante para «{c.Label}»",
                                                   list(med.fabricantes()), 0, False)
            if ok:
                c.Fabricante = v
    doc.recompute()
    try:
        d = Mediciones(obras(doc), Gui.getMainWindow())
    except ValueError as e:
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua", str(e))
        return
    d.exec()


def exportar_ifc(doc, ruta: str, vs=None, gs=None, memoria: str = "") -> dict:
    """IFC con todo lo que hay en el inventario y sus cálculos, y su comprobación: en «fallos», lo que falte o no cuadre. ``memoria``: archivo de la memoria
    de cálculo que va con él."""
    from redaire.gui import openbim
    from ..ifc_suelo import comprobar, escribir
    from .suelo_piezas import con_generador, inventarios
    vs = inventarios(doc) if vs is None else vs
    gs = con_generador(doc, vs) if gs is None else gs
    if not vs:
        raise ValueError("Faltan el colector o alguna sala.")
    n = escribir(ruta, vs, {**openbim.export_context(doc), "memoria": memoria}, gs)
    n["fallos"] = comprobar(ruta, [*vs, *gs])
    return n


def guardar_ifc():
    """Pregunta dónde y exporta el IFC."""
    doc = App.ActiveDocument
    ruta, _ = QtWidgets.QFileDialog.getSaveFileName(Gui.getMainWindow(), "Guardar IFC", "suelo_radiante.ifc", "*.ifc")
    if not ruta:
        return
    try:
        n = exportar_ifc(doc, ruta)
        txt = (f"{n['piezas']} piezas de {n['colectores']} colector(es), cada una con su código, su sala, sus puertos y su medición.\n\n"
               + ("Comprobado: el IFC y la medición dicen lo mismo." if not n["fallos"] else "NO CUADRA:\n" + "\n".join(n["fallos"][:20]))
               + (f"\n\n{n['coordenadas']}" if n.get("coordenadas") else ""))
    except (ValueError, ImportError) as e:
        txt = str(e)
    QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua", txt)


# ------------------------------------------------------------------ herramientas
class _Clics:
    """Base de las herramientas que se manejan pinchando en la planta, con su panel de tarea."""
    TITULO = ""

    def __init__(self, doc, planta):
        self.doc, self.planta = doc, planta
        self.z = float(planta.Cota) if planta is not None else 0.0
        self.pts = []
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(self.TITULO)
        self.lay = QtWidgets.QFormLayout(self.form)
        self.paso = QtWidgets.QLabel()
        self.paso.setWordWrap(True)
        self.lay.addRow(self.paso)
        self.campos()
        self.view = Gui.ActiveDocument.ActiveView
        self.cb = self.view.addEventCallback("SoEvent", self.evento)
        Gui.Control.showDialog(self)
        self.pide()

    def campos(self):
        """Datos que se preguntan en el panel."""

    def di(self, txt):
        """Qué toca hacer ahora."""
        self.paso.setText(txt)
        Gui.getMainWindow().statusBar().showMessage("RedAgua · " + txt)

    def evento(self, info):
        t = info.get("Type")
        if t == "SoKeyboardEvent" and info.get("State") == "DOWN" and str(info.get("Key", "")).upper() == "ESCAPE":
            QtCore.QTimer.singleShot(0, self.cerrar)
        elif t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN":
            x, y, _ = plane_point(self.view, info["Position"], self.z)
            # fuera del aviso de la vista: crear objetos dentro de él no es seguro
            QtCore.QTimer.singleShot(0, lambda: self._clic((x, y)))

    def _clic(self, p):
        if self.cb is not None:
            self.clic(p)

    def cerrar(self):
        """Deja de escuchar la vista y quita el panel."""
        if self.cb is not None:
            self.view.removeEventCallback("SoEvent", self.cb)
            self.cb = None
            Gui.Control.closeDialog()

    def getStandardButtons(self):
        b = QtWidgets.QDialogButtonBox.Close
        return b if isinstance(b, int) else getattr(b, "value", b)

    def reject(self):
        self.cerrar()
        return True

    accept = reject


class ColectorTool(_Clics):
    """Dos clics: dónde va el colector y hacia dónde salen los tubos."""
    TITULO = "Colector de suelo radiante"

    def campos(self):
        self.reserva = QtWidgets.QSpinBox()
        self.reserva.setRange(0, 16)
        self.lay.addRow("Salidas mínimas (0: las justas)", self.reserva)
        self.marca = QtWidgets.QComboBox()
        self.marca.addItems([med.SIN_ELEGIR] + list(med.fabricantes()))
        self.lay.addRow("Fabricante", self.marca)

    def pide(self):
        self.di("Pincha en la pared donde va el colector." if not self.pts else
                "Ahora pincha hacia dónde salen los tubos (el pasillo).")

    def clic(self, p):
        self.pts.append(p)
        if len(self.pts) < 2:
            self.pide()
            return
        a, b = self.pts
        d = (b[0] - a[0], b[1] - a[1])
        if math.hypot(*d) < 50:
            self.pts.pop()
            return
        s = (math.copysign(1, d[0]), 0.0) if abs(d[0]) >= abs(d[1]) else (0.0, math.copysign(1, d[1]))
        n, marca = self.reserva.value(), self.marca.currentText()
        self.cerrar()
        objects.begin(self.doc, "Colector")
        c = crear_colector(self.doc, (*a, self.z), s)
        c.Fabricante = marca
        if n:
            c.SalidasMinimas = n
        self.doc.recompute()
        objects.end(self.doc)


class ZonaTool(_Clics):
    """Dos esquinas opuestas: un mueble, una ducha… Sigue con el siguiente hasta cerrar."""
    TITULO = "Zona sin tubo"

    def campos(self):
        self.nombre = QtWidgets.QComboBox()
        self.nombre.setEditable(True)
        self.nombre.addItems(["Mueble de cocina", "Isla de cocina", "Ducha", "Bañera", "Lavabo", "Inodoro", "Armario"])
        self.lay.addRow("Qué es", self.nombre)

    def pide(self):
        self.di("Pincha una esquina del mueble o la ducha." if not self.pts else "Pincha la esquina opuesta.")

    def clic(self, p):
        self.pts.append(p)
        if len(self.pts) == 2:
            (a, b), (c, d) = self.pts
            self.pts = []
            if min(abs(a - c), abs(b - d)) > 50:
                objects.begin(self.doc, "Zona sin tubo")
                crear_zona(self.doc, [(a, b), (c, b), (c, d), (a, d)], self.z, self.nombre.currentText())
                objects.end(self.doc)
        self.pide()


class SalaTool(_Clics):
    """Pinchar dentro de la sala y en su puerta: sale la espiral y se engancha al colector."""
    TITULO = "Suelo radiante de una sala"

    def campos(self):
        def num(txt, v, lo, hi, paso=1.0, dec=0):
            w = QtWidgets.QDoubleSpinBox()
            w.setRange(lo, hi)
            w.setDecimals(dec)
            w.setSingleStep(paso)
            w.setValue(v)
            self.lay.addRow(txt, w)
            return w
        self.nombre = QtWidgets.QLineEdit()
        self.lay.addRow("Nombre", self.nombre)
        self.sep = num("Paso del tubo (mm)", 200, 50, 350, 50)
        self.vent = QtWidgets.QComboBox()
        self.vent.addItems(list(tz.FACHADAS))
        self.lay.addRow("Pared del ventanal, desde la puerta", self.vent)
        self.sepv = num("Paso junto al ventanal (mm)", 100, 50, 350, 50)
        self.nc = num("Circuitos (0: los que hagan falta)", 0, 0, 12)
        self.carga = num("Carga de calefacción (W; 0: sin calcular)", 0, 0, 50000, 50)
        self.ti = num("Temperatura interior (°C)", 20, 10, 30)
        self.ra = num("Resistencia del acabado (m²K/W; 0,10 para diseñar)", 0.10, 0, calc.R_ACABADO_MAX, 0.01, 3)
        self.mortero = num("Mortero sobre el tubo (mm)", 45, 25, 95, 5)
        self.debajo = QtWidgets.QComboBox()
        self.debajo.addItems(list(calc.DEBAJO))
        self.lay.addRow("Qué hay debajo", self.debajo)
        self.td = num("Temperatura debajo (°C)", 20, -20, 30)
        self.rais = num("Aislante bajo el tubo (m²K/W)", 0.75, 0, 6, 0.05, 2)
        self.bano = QtWidgets.QCheckBox("Es un baño")
        self.lay.addRow(self.bano)

    def pide(self):
        if not self.pts:
            self.di("Pincha DENTRO de la sala: saco su contorno del plano. Revisa antes los datos de abajo.")
        else:
            self.di("Ahora pincha en la puerta: por ahí entran la ida y el retorno.")

    def clic(self, p):
        if self.pts:
            contorno, self.pts = self.pts, []
            q, _ = tz.pared_de(contorno, p)
            objects.begin(self.doc, "Suelo radiante")
            s = crear_sala(self.doc, contorno, q, self.z, self.nombre.text().strip() or "Sala",
                           Paso=self.sep.value(), Ventanal=self.vent.currentText(), PasoVentanal=self.sepv.value(),
                           Circuitos=int(self.nc.value()), Carga=self.carga.value(), TemperaturaInterior=self.ti.value(),
                           ResistenciaAcabado=self.ra.value(), Mortero=self.mortero.value(), Debajo=self.debajo.currentText(),
                           TemperaturaDebajo=self.td.value(), ResistenciaAislante=self.rais.value(), Bano=self.bano.isChecked())
            objects.end(self.doc)
            self.nombre.clear()
            col = "" if de_tipo(self.doc, Colector) else " Falta el colector: ponlo con su botón y los tubos salen solos."
            self.di(f"{s.Label}: {s.MetrosTubo:.0f} m de tubo, {s.Estado}.{col}\nPincha dentro de la siguiente sala, o Esc.")
            return
        from redaire.core import plano_locales
        from redaire.gui import arq_tool
        if self.planta is None or not arq_tool.has_plan(self.planta):
            self.di("Esta planta no tiene plano: carga su DXF o DWG en «Plantas y planos».")
            return
        reg, como = arq_tool.region_at(self.planta, *p)
        if reg is None:
            self.di(f"Ahí no hay una sala cerrada en el plano ({como}). Pincha en otro sitio.")
            return
        self.pts = plano_locales.limpia([tuple(q) for q in reg.outline])
        if not self.nombre.text().strip():
            self.nombre.setText(self._rotulo(self.pts))
        self.pide()

    def _rotulo(self, contorno) -> str:
        """Nombre de la sala escrito en el plano, si lo hay."""
        from redaire.core import plano_locales
        from redaire.gui import arq_tool
        try:
            d = arq_tool.drawing(self.planta)
            roles, _ = arq_tool.roles_of(self.planta, d)
            return plano_locales.nombre_en(arq_tool.to_dxf(self.planta, contorno), d.texts, roles).capitalize()
        except Exception as e:
            App.Console.PrintLog(f"RedAgua: sin rótulo de sala ({e})\n")
            return ""


# ------------------------------------------------------------------ botones
class _Cmd:
    def __init__(self, icono, texto, ayuda, hace):
        self.r = {"Pixmap": os.path.join(_ICONS, icono + ".svg"), "MenuText": texto, "ToolTip": ayuda}
        self.hace = hace

    def GetResources(self):
        return self.r

    def IsActive(self):
        return True

    def Activated(self):
        self.hace()


def _abrir(cls):
    from redaire.gui import floors
    doc = App.ActiveDocument
    if doc is None or not floors.floors(doc):
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua", "Primero crea la planta y carga su plano en «Plantas "
                                          "y planos».")
        return None
    planta = floors.work_floor(doc, what="suelo radiante")
    return cls(doc, planta) if planta is not None else None


def mostrar_calculo():
    """Calcula, pone los rótulos y enseña la tabla."""
    doc = App.ActiveDocument
    try:
        res = calcular(doc) if doc else []
    except ValueError as e:
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua", str(e))
        return
    if not res:
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua", "Faltan el colector o alguna sala.")
        return
    from .suelo_piezas import poner_al_dia
    poner_al_dia(doc)
    Tabla(res, Gui.getMainWindow()).exec()


def _auto():
    from .suelo_auto import start
    start()


def _generador():
    """La bomba de calor va después de los circuitos: de ellos salen el caudal, la temperatura y la potencia."""
    if not any(json.loads(t.Circuitos or "[]") for t in de_tipo(App.ActiveDocument, Tubos)) if App.ActiveDocument else True:
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua", "Primero traza el suelo radiante: de sus circuitos salen el caudal, la "
                                          "temperatura del agua y la potencia que se le pide a la bomba de calor.")
        return
    from .generador import GeneradorTool
    _abrir(GeneradorTool)


def _fancoils():
    from .fancoil import start
    start()


def _mover_termostato():
    from .suelo_piezas import TermostatoTool
    _abrir(TermostatoTool)


def register() -> list:
    """Registra los botones del suelo radiante, en el orden de trabajo."""
    cmds = {
        "RedAgua_SueloAuto": _Cmd("RedAgua_SueloAuto", "Del plano y las cargas, todo", "Lee las salas del plano y la lista de cargas, y "
                                  "propone, traza, calcula y saca planos, mediciones e IFC", _auto),
        "RedAgua_Colector": _Cmd("RedAgua_Colector", "Colector", "Coloca el colector con todos sus puertos: dos clics",
                                 lambda: _abrir(ColectorTool)),
        "RedAgua_SueloZona": _Cmd("RedAgua_SueloZona", "Mueble o zona sin tubo", "Marca muebles, duchas o islas: la espiral "
                                  "los rodea", lambda: _abrir(ZonaTool)),
        "RedAgua_SueloSala": _Cmd("RedAgua_SueloSala", "Espiral de una sala", "Pincha dentro de la sala y en su puerta: sale "
                                  "la espiral y sus tubos hasta el colector", lambda: _abrir(SalaTool)),
        "RedAgua_SueloTermostato": _Cmd("RedAgua_SueloTermostato", "Mover un termostato", "Pincha el termostato y luego la pared donde lo "
                                        "quieres: su cable y su medición se rehacen", _mover_termostato),
        "RedAgua_SueloCalcular": _Cmd("RedAgua_SueloCalcular", "Calcular circuitos", "Impulsión, caudal, pérdida de carga y "
                                      "equilibrado de cada circuito", mostrar_calculo),
        "RedAgua_BombaCalor": _Cmd("RedAgua_BombaCalor", "Bomba de calor y red general (en pruebas)", "Dos clics: dónde va la unidad interior con su depósito "
                                   "de ACS y dónde la exterior. Sale la red hasta los colectores", _generador),
        "RedAgua_Fancoils": _Cmd("RedAgua_Fancoils", "Fancoils para refrescar (en pruebas)", "Con la carga de verano de cada sala: elige los fancoils, los coloca, traza su "
                                 "agua fría, sus desagües y sus mandos, y los calcula. Púlsalo otra vez para cambiar marca, tipo, modelo o salas", _fancoils),
        "RedAgua_SueloMedir": _Cmd("RedAgua_SueloMedir", "Mediciones y materiales", "Materiales del fabricante, reparto de los "
                                   "circuitos en rollos, CSV y BC3", mostrar_mediciones),
        "RedAgua_SueloIFC": _Cmd("RedAgua_SueloIFC", "Exportar IFC", "Circuitos y colectores con todos los datos del cálculo",
                                 guardar_ifc)}
    for k, c in cmds.items():
        Gui.addCommand(k, c)
    return list(cmds)
