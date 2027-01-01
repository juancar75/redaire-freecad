# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que se identifica del suelo radiante en FreeCAD: un objeto por circuito, termostato, cable, caja, panel, banda y mortero, con su código,
su zona, su colector y sus datos. Salen solos del inventario (``core/suelo_inventario.py``) y se ponen al día cuando cambia algo.

* **Pieza** (``RedAgua_SueloPieza``): lo derivado. No se edita: cambia al cambiar la sala, el colector o el termostato.
* **Termostato** (``RedAgua_SueloTermostato``): se propone solo, y el técnico lo mueve o le cambia la altura.
"""
from __future__ import annotations

import hashlib
import json
import math

import FreeCAD as App
import Part

from redaire.gui import bancos, floors, objects
from redaire.gui.qt import QtCore

from ..core import suelo_codigo as cod
from ..core import suelo_inventario as iv
from ..core import suelo_juntas as jun
from ..core import suelo_medicion as med
from ..core import suelo_regulacion as reg
from ..core import suelo_trazado as tz
from . import suelo

V = App.Vector
VERDE, CREMA, MORTERO = (0.10, 0.50, 0.25), (1.0, 0.98, 0.92), (0.72, 0.72, 0.70)
#: tipos con objeto propio; racores, llaves, cabezales, válvulas y caudalímetros van dibujados en el colector y salen en el IFC uno a uno
TIPOS = (iv.TUBO, iv.CAJA, iv.MODULO, iv.CABLE, iv.PANEL, iv.BANDA, iv.MORTERO, iv.JUNTA, iv.FUNDA, iv.CURVA, iv.ARMARIO,
         iv.MARCO)
_ICONO = {iv.TUBO: "RedAgua_SueloSala", iv.CAJA: "RedAgua_SueloTermostato", iv.MODULO: "RedAgua_SueloTermostato", iv.CABLE: "RedAgua_SueloTermostato"}


class Pieza(objects._Proxy):
    """Pieza del inventario, de solo lectura."""
    TYPE = "RedAgua_SueloPieza"

    def __init__(self, obj):
        super().__init__(obj)
        g = "Identificación"
        for p, txt in (("Codigo", "El mismo en plano, DXF, tablas, medición e IFC"), ("Tipo", ""), ("Colector", ""), ("Zona", "Código de la zona"),
                       ("Sala", ""), ("Unidad", "De la medición")):
            obj.addProperty("App::PropertyString", p, g, txt)
        obj.addProperty("App::PropertyFloat", "Medicion", g, "La misma cifra que en las mediciones y el IFC")
        obj.addProperty("App::PropertyStringList", "Datos", g, "Datos del cálculo y del fabricante")
        obj.addProperty("App::PropertyStringList", "Puertos", g, "Código, sentido y a qué va conectado cada uno")
        obj.addProperty("App::PropertyString", "Clave", g, "Interno")
        obj.addProperty("App::PropertyString", "Firma", g, "Interno")
        for p in ("Codigo", "Tipo", "Colector", "Zona", "Sala", "Unidad", "Medicion", "Datos", "Puertos"):
            obj.setEditorMode(p, 1)
        for p in ("Clave", "Firma"):
            obj.setEditorMode(p, 2)

    def execute(self, obj):
        """La forma la pone :func:`poner_al_dia`."""


class Termostato(objects._Proxy):
    """Termostato de una sala."""
    TYPE = "RedAgua_SueloTermostato"

    def __init__(self, obj):
        super().__init__(obj)
        g = "Termostato"
        obj.addProperty("App::PropertyLink", "Sala", g, "Sala que regula")
        obj.addProperty("App::PropertyVector", "Posicion", g, "En la pared, a la cota del suelo (muévelo con su botón)")
        obj.addProperty("App::PropertyFloat", "Altura", g, "Sobre el suelo (mm)").Altura = reg.DEFAULTS["altura_termostato"]
        for p, txt in (("Codigo", "T1.02: termostato de la zona 2 del colector C1"), ("Canal", "Canal de la caja de conexiones"),
                       ("Circuitos", "Circuitos que abre"), ("Cabezales", "Cabezales que mueve"), ("Cable", "Su cable y sus metros")):
            obj.addProperty("App::PropertyString", p, g, txt)
            obj.setEditorMode(p, 1)

    def execute(self, obj):
        if obj.Sala is None:
            return
        s = tz.pared_de(suelo._xy(obj.Sala.Contorno), (obj.Posicion.x, obj.Posicion.y))[1]
        c = Part.makeBox(85, 25, 85, V(-42.5, 0, -42.5))
        c.rotate(V(0, 0, 0), V(0, 0, 1), math.degrees(math.atan2(s[1], s[0])) - 90)
        c.translate(obj.Posicion + V(0, 0, obj.Altura))
        obj.Shape = c
        pide_poner_al_dia(obj.Document)


# ------------------------------------------------------------------ inventario
def _huecos(sala) -> dict:
    """Puertas y ventanas de la sala, si salió del plano entero."""
    return json.loads(getattr(sala, "Huecos", "") or "{}")


def termostatos(doc) -> dict:
    """Nombre de la sala → su termostato."""
    return {t.Sala.Name: t for t in suelo.de_tipo(doc, Termostato) if t.Sala}


def _propone_termostatos(doc) -> None:
    """Un termostato en cada sala con circuitos que no lo tenga, salvo que el técnico haya dicho que no lleva."""
    hay = termostatos(doc)
    for t in suelo.de_tipo(doc, suelo.Tubos):
        for s in t.Salas:
            if not hasattr(s, "SinTermostato"):
                s.addProperty("App::PropertyBool", "SinTermostato", "1. Sala", "Sí: esta sala no lleva termostato")
            if s.Name in hay or s.SinTermostato or not suelo.espirales(s):
                continue
            h = _huecos(s)
            p = reg.sitio_termostato(suelo._xy(s.Contorno), (s.Entrada.x, s.Entrada.y), [(tuple(c), a) for c, a in h.get("puertas", [])],
                                     [(tuple(a), tuple(b)) for a, b in h.get("ventanas", [])], [suelo._xy(z.Contorno) for z in s.SinTubo])
            if p is None:
                App.Console.PrintWarning(f"RedAgua: {s.Label}: no encuentro pared libre para el termostato\n")
                continue
            o = suelo._nuevo(doc, Termostato, "RedAgua_SueloTermostato", f"Termostato de {s.Label}")
            o.Sala, o.Posicion = s, V(*p[0], s.Contorno[0].z)
            if App.GuiUp:
                o.ViewObject.ShapeColor = (0.95, 0.95, 0.95)
            hay[s.Name] = o


def inventarios(doc) -> list:
    """Inventario de cada colector con circuitos."""
    hay, gs = termostatos(doc), []
    res = {c.Name: r for c, r in suelo.calcular(doc)}
    for t in suelo.de_tipo(doc, suelo.Tubos):
        c = t.Colector
        if c is None or c.Name not in res:
            continue
        cs, salas = [], []
        for (d, s, partes), k in zip(suelo.ejes(doc, t), res[c.Name].circuitos):
            e = suelo.espirales(s)[d["espiral"]].puntos
            xs, ys = [q[0] for q in e], [q[1] for q in e]
            cs.append({"id": f"{d['sala']}#{d['espiral']}", "salida": d["salida"], "sala": s.Name, "partes": partes, "calculo": k, "diametro": s.Diametro,
                       "estado": s.Estado, "centro": ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)})
            if s not in salas:
                salas.append(s)

        def sala(s):
            ter, z = hay.get(s.Name), s.Contorno[0].z
            if ter is not None and getattr(s, "SinTermostato", False):
                ter = None
            return {"id": s.Name, "nombre": s.Label, "contorno": suelo._xy(s.Contorno), "z": z, "carga": s.Carga,
                    "muebles": [suelo._xy(q.Contorno) for q in s.SinTubo], "mortero_mm": getattr(s, "Mortero", med.DEFAULTS["mortero_mm"]),
                    "termostato": {"pos": (ter.Posicion.x, ter.Posicion.y, z + ter.Altura),
                                   "sentido": tz.pared_de(suelo._xy(s.Contorno), (ter.Posicion.x, ter.Posicion.y))[1]} if ter else None}
        f = floors.floor_for_z(doc, c.Posicion.z + 1.0)
        paso = json.loads(getattr(t, "Paso", "") or "null")
        z0 = c.Posicion.z
        gs.append({
            "id": c.Name, "codigo": c.Codigo, "nombre": c.Label if not c.Label.startswith("Colector ") else c.Codigo, "planta": f.Label if f else "Planta",
            "pos": tuple(c.Posicion), "sentido": suelo._sentido(c), "salidas": c.Salidas, "resultado": res[c.Name],
            "catalogo": suelo.catalogo(c), "conexion": c.Conexion, "altura_cable": c.AlturaCable, "circuitos": cs,
            "salas": [sala(s) for s in salas] + [{**q, "z": z0, "carga": 0.0, "paso": True, "contorno": [tuple(x) for x in q["contorno"]],
                                                  "mortero_mm": getattr(salas[0], "Mortero", med.DEFAULTS["mortero_mm"])} for q in (paso or {}).get("salas", [])],
            "puertas": paso["puertas"] if paso else None,
            "pasos": [s.Paso for s in salas] + [s.PasoVentanal for s in salas if s.Ventanal != "Ninguna"]})
    jun.prepara(gs)
    return [iv.inventario(g) for g in gs]


def con_generador(doc, vs) -> list:
    """Bombas de calor del proyecto (``gui/generador.py``), con los puertos de ``vs`` ya conectados a su red general."""
    from . import generador
    return generador.generadores(doc, vs)


def revision(vs, gs=()) -> list:
    """Avisos de identificación, regulación y puertos."""
    vs = list(vs) + list(gs)
    return iv.revisa(vs) + [f"{v.codigo}: {a}" for v in vs for a in v.avisos] + [f"Sin conectar, {q}: {e}" for q, e in iv.sin_conectar(vs) if e != iv.LIBRE]


# ------------------------------------------------------------------ objetos
def _forma(p, obj) -> None:
    """Forma y color de una pieza."""
    vo = obj.ViewObject if App.GuiUp else None
    if "solidos" in p.geo:                               # banda, juntas, fundas, curvas guía y armario: lo mismo que en el IFC
        grupos = []
        for s in p.geo["solidos"]:
            if s[0] == "prisma":
                q = [V(x, y, s[2]) for x, y in s[1]]
                grupos.append(([Part.Face(Part.makePolygon(q + q[:1])).extrude(V(0, 0, s[3]))], iv.COLORES[s[4]]))
            else:
                grupos.append((_solidos(s[1], s[2]), iv.COLORES[s[3]]))
        claro = max([c[3] for _, c in grupos if len(c) > 3], default=0)
        grupos = [(g, c[:3]) for g, c in grupos]
        suelo._pinta(obj, grupos)
        if vo and claro:
            vo.Transparency = int(claro * 100)           # el aislamiento: que se vea su tubo
        if vo and grupos:
            vo.ShapeColor = grupos[0][1]
            if p.tipo in (iv.BANDA, iv.JUNTA):           # finas: con su borde grueso se ven de lejos
                vo.DisplayMode = "Flat Lines"
                vo.LineColor, vo.LineWidth = grupos[0][1], 4
            if p.tipo == iv.MARCO:
                vo.Transparency = 75                     # que se vea el colector
        return
    if p.tipo == iv.TUBO:
        g = p.geo["partes"]
        suelo._pinta(obj, [(_solidos(g[0] + g[1], p.geo["radio"]), suelo.ROJO), (_solidos(g[2] + g[3], p.geo["radio"]), suelo.AZUL)])
        return
    if p.tipo in (iv.CAJA, iv.MODULO):
        s, (x, y, z) = p.geo["sentido"], p.geo["pos"]
        a = iv.ANCHO_CAJA[p.tipo]
        c = Part.makeBox(a, 60, 90, V(-a / 2, -30, 0))
        c.rotate(V(0, 0, 0), V(0, 0, 1), math.degrees(math.atan2(s[1], s[0])) - 90)
        c.translate(V(x, y, z))
        obj.Shape, color = c, VERDE
    elif p.tipo == iv.CABLE:
        obj.Shape, color = Part.makePolygon([V(*q) for q in p.geo["ruta"]]), VERDE
        if vo:
            vo.LineColor, vo.LineWidth = VERDE, 3
            vo.DisplayMode = "Wireframe"
    else:
        c, z = [V(x, y, 0) for x, y in p.geo["contorno"]], p.geo["z"]
        cara = Part.Face(Part.makePolygon(c + c[:1]))
        bajo = z + suelo.Z_TUBO - 8.0                    # debajo del tubo
        if p.tipo == iv.PANEL:                           # su base, sin los tetones
            obj.Shape, color = Part.makeCompound([cara.extrude(V(0, 0, -p.geo["base"])).translate(V(0, 0, bajo))] + [
                Part.makeLine(V(*a, bajo + 0.5), V(*b, bajo + 0.5)) for a, b in iv.placas(p.geo["contorno"], p.geo["placa"])]), CREMA
        else:
            obj.Shape, color = cara.extrude(V(0, 0, p.geo["espesor"])).translate(V(0, 0, bajo)), MORTERO
            if vo:
                vo.Transparency = 60
    if vo:
        vo.ShapeColor = color


def _solidos(tramos, r):
    out = []
    for t in tramos:
        a, b = V(*t.a), V(*t.b)
        if t.radio:
            out.append(Part.Face(Part.Wire(Part.Circle(a, V(*t.sentido), r).toShape())).revolve(V(*t.centro), V(*t.eje), t.angulo))
        else:
            out.append(Part.makeCylinder(r, (b - a).Length, a, b - a))
    return out


def _datos(p, v) -> list:
    """Datos de una pieza, en texto."""
    out = [f"{k.replace('_', ' ')}: {x}" for k, x in p.datos.items()]
    if p.tipo == iv.TUBO:
        z = next(z for z in v.zonas if p.codigo in z.circuitos)
        f = dict(zip(iv.CAB_CIRCUITOS, next(f for f in iv.filas_circuitos(v) if f[0] == p.codigo)))
        out = [f"{k}: {f[k]}" for k in ("Impulsión", "Retorno", "Paso mm", "W", "l/h", "Tubo mbar", "Colector mbar", "Ajuste mbar")] + out
        out += [f"Termostato: {z.termostato or 'No tiene'}", f"Canal: {z.canal or 'No tiene'}"]
        if z.termostato:
            out.append(f"Cabezal: {cod.de('A', v.codigo, p.rel['salida'])}")
    return out


_en_marcha = {"pide": set(), "haciendo": False}


def pide_poner_al_dia(doc) -> None:
    """Lo pone al día en cuanto FreeCAD acabe de recalcular; solo si ya hay piezas (antes, no se dibuja nada por sorpresa)."""
    if not App.GuiUp or _en_marcha["haciendo"] or doc.Name in _en_marcha["pide"] or not suelo.de_tipo(doc, Pieza):
        return
    _en_marcha["pide"].add(doc.Name)

    nombre = doc.Name

    def hace():
        if nombre in App.listDocuments() and getattr(doc, "Recomputing", False):
            QtCore.QTimer.singleShot(200, hace)          # aún está recalculando
            return
        _en_marcha["pide"].discard(nombre)
        if nombre in App.listDocuments():
            try:
                poner_al_dia(doc)
            except (ValueError, RuntimeError) as e:
                App.Console.PrintWarning(f"RedAgua: {e}\n")
    QtCore.QTimer.singleShot(0, hace)


def poner_al_dia(doc) -> list:
    """Crea, cambia o quita los objetos de cada pieza para que digan lo del inventario, pone los rótulos y devuelve los inventarios."""
    from . import generador
    if _en_marcha["haciendo"]:
        return []
    _en_marcha["haciendo"] = True
    try:
        _propone_termostatos(doc)
        vs = inventarios(doc)
        gs = con_generador(doc, vs)
        hay = {o.Clave: o for o in suelo.de_tipo(doc, Pieza)}
        usados, de_col = set(), {}
        for v in vs + gs:
            for p in v.piezas:
                if p.tipo not in TIPOS and (v in vs or "solidos" not in p.geo):
                    continue
                clave = f"{p.tipo}|{p.id}"
                usados.add(clave)
                o = hay.get(clave)
                if o is None:
                    o = suelo._nuevo(doc, Pieza, "RedAgua_SueloPieza", p.nombre)
                    o.Clave = clave
                    if App.GuiUp and p.tipo in (iv.MORTERO, iv.PANEL):
                        o.ViewObject.DisplayMode = "Flat Lines"
                        o.ViewObject.LineColor, o.ViewObject.LineWidth = (0.80, 0.74, 0.58), 1
                        o.ViewObject.Visibility = p.tipo != iv.MORTERO    # taparía los tubos
                o.Label = p.nombre if p.nombre.startswith(p.codigo) else f"{p.codigo} · {p.nombre}"
                o.Codigo, o.Tipo, o.Colector, o.Zona, o.Sala = p.codigo, p.tipo, v.codigo, p.zona, p.sala
                o.Medicion, o.Unidad, o.Datos = p.medicion, p.unidad, _datos(p, v)
                o.Puertos = [f"{q.codigo} ({q.sentido.lower()}): {q.estado}" for q in p.puertos]
                firma = hashlib.md5(repr((p.tipo, p.geo)).encode()).hexdigest()
                if o.Firma != firma or o.Shape.isNull():
                    _forma(p, o)
                    o.Firma = firma
                de_col.setdefault(v.id, []).append(o)
        for k, o in hay.items():
            if k not in usados:
                doc.removeObject(o.Name)
        ts = termostatos(doc)
        for v in vs:
            for z in v.zonas:
                t = ts.get(z.id)
                if t is not None and z.termostato:
                    t.Label = f"{z.termostato} · {z.sala}"
                    t.Codigo, t.Canal, t.Circuitos, t.Cabezales = z.termostato, z.canal, ", ".join(z.circuitos), ", ".join(z.cabezales)
                    t.Cable = f"{z.cable}: {med._coma(z.cable_m)} m" if z.cable else "Por radio"
                    de_col[v.id].append(t)
            g = doc.getObject("RedAgua_Grupo_" + v.id) or doc.addObject("App::DocumentObjectGroup", "RedAgua_Grupo_" + v.id)
            g.Label = f"{v.codigo} · circuitos y regulación"
            if set(g.Group) != set(de_col[v.id]):
                g.Group = de_col[v.id]
        for v in gs:
            g = doc.getObject("RedAgua_Grupo_" + v.id) or doc.addObject("App::DocumentObjectGroup", "RedAgua_Grupo_" + v.id)
            g.Label = f"{v.codigo} · " + ("bomba de calor, ACS y red general" if v.pieza_de_rotulo[0] == "BC1" else "fancoils para refrescar")
            if set(g.Group) != set(de_col[v.id]):
                g.Group = de_col[v.id]
        for o in [o for o in doc.Objects if o.Name.startswith("RedAgua_Grupo_") and o.Name[14:] not in {v.id for v in vs + gs}]:
            doc.removeObject(o.Name)
        if App.GuiUp and vs:                             # lo que se ve es cada circuito; la sala y los tubos quedan para editar
            for o in suelo.de_tipo(doc, suelo.Tubos) + suelo.de_tipo(doc, suelo.Sala):
                o.ViewObject.Visibility = o.Shape.isNull() or not o.Estado.startswith(("Correcto", "Atraviesan", "Quedan", "Hay"))
        rotular(doc, vs, gs)
        generador.apunta(doc, gs)
        doc.recompute()
        return vs
    finally:
        _en_marcha["haciendo"] = False


def rotular(doc, vs, gs=()) -> None:
    """Solo códigos cortos sobre la planta; lo demás va en la tabla, para que el plano quede limpio."""
    for o in [o for o in doc.Objects if o.Name.startswith("RedAgua_Rotulo")]:
        doc.removeObject(o.Name)

    def pon(x, y, z, txt, color=(0.1, 0.1, 0.1), tam=16):
        a = doc.addObject("App::AnnotationLabel", "RedAgua_Rotulo")
        bancos.marcar(a, "RedAgua")
        a.BasePosition, a.TextPosition, a.LabelText = V(x, y, z), V(0, 0, 0), [txt]
        if App.GuiUp:
            a.ViewObject.FontSize = tam
            a.ViewObject.BackgroundColor, a.ViewObject.TextColor = (1.0, 1.0, 1.0), color
    for v in vs:
        for c in v.de(iv.TUBO):
            pon(*c.geo["centro"], v.zonas[0].z, c.codigo)
        for t in v.de(iv.TERMOSTATO):
            p, s = t.geo["pos"], t.geo["sentido"]
            pon(p[0] + s[0] * 700, p[1] + s[1] * 700, p[2], t.codigo, VERDE, 13)
        r = v.planta_colector
        s = (r[1][0] - r[2][0], r[1][1] - r[2][1])
        pon((r[0][0] + r[1][0]) / 2 + s[0], (r[0][1] + r[1][1]) / 2 + s[1], v.zonas[0].z + 1100, " + ".join([v.codigo] + [x.codigo for x in v.de(iv.CAJA) + v.de(iv.MODULO)]))
    for g in gs:                                         # las dos unidades y los fancoils; cada tramo lleva su código en el objeto y en su lámina
        for c in g.pieza_de_rotulo:
            p = g.pieza(c)
            q = p.geo["planta"]
            pon(sum(a[0] for a in q) / len(q), sum(a[1] for a in q) / len(q), max(k[2] + k[3] for k in p.geo["solidos"] if k[0] == "prisma") + 200, c)


class TermostatoTool(suelo._Clics):
    """Dos clics: qué termostato y a qué punto de la pared va."""
    TITULO = "Mover un termostato"

    def pide(self):
        self.di("Pincha el termostato que quieres mover, o dentro de su sala." if not self.pts else
                f"{self.t.Label}: pincha la pared donde lo quieres.")

    def clic(self, p):
        if self.pts:
            self.pts = []
            q, _ = tz.pared_de(suelo._xy(self.t.Sala.Contorno), p)
            objects.begin(self.doc, "Mover termostato")
            self.t.Posicion = V(*q, self.t.Posicion.z)
            self.doc.recompute()
            objects.end(self.doc)
        else:
            ts = [t for t in termostatos(self.doc).values() if abs(t.Posicion.z - self.z) < 1000]
            en = [t for t in ts if tz.dentro(p, suelo._xy(t.Sala.Contorno))] or \
                [t for t in ts if math.dist(p, (t.Posicion.x, t.Posicion.y)) < 600]
            if not en:
                self.di("Ahí no hay ningún termostato. Primero pulsa «Calcular circuitos», que los propone.")
                return
            self.t = min(en, key=lambda t: math.dist(p, (t.Posicion.x, t.Posicion.y)))
            self.pts = [p]
        self.pide()
