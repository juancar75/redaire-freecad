# SPDX-License-Identifier: GPL-3.0-or-later
"""La bomba de calor en FreeCAD: un objeto con sus datos, que coloca el técnico con dos clics, y todas sus piezas, que salen solas de
``core/generador.py`` como las del suelo radiante (``gui/suelo_piezas.py``).
"""
from __future__ import annotations

import math
import os

import FreeCAD as App
import FreeCADGui as Gui

from redaire.gui import floors, objects
from redaire.gui.qt import QtWidgets

from ..core import generador as gn
from ..core import generador_calculo as gc
from ..core import generador_plano as gplano
from ..core import suelo_plano as plano
from ..core import suelo_trazado as tz
from . import suelo

V = App.Vector
AUTO = "La que haga falta"
#: mm entre la trasera de cada unidad y su pared: la interior, lo que pide el fabricante; la exterior, algo más para que quepan los tubos (HIPÓTESIS)
SEPARA_INT, SEPARA_EXT = 100.0, 400.0


class Generador(objects._Proxy):
    """Bomba de calor con su unidad interior y la red general hasta los colectores."""
    TYPE = "RedAgua_Generador"

    def __init__(self, obj):
        super().__init__(obj)
        g = "1. Situación"
        for p, txt in (("PosInterior", "Centro de la trasera de la unidad interior, en el suelo"), ("SentidoInterior", "Hacia dónde mira"),
                       ("PosExterior", "Centro de la trasera de la unidad exterior, en el suelo"), ("SentidoExterior", "Hacia dónde echa el aire")):
            obj.addProperty("App::PropertyVector", p, g, txt)
        obj.addProperty("App::PropertyFloat", "GruesoFachada", g, "Muro que atraviesan los tubos (mm)").GruesoFachada = gn.DEFAULTS["pared_ext"]
        obj.addProperty("App::PropertyFloat", "AlturaIda", g, "Ida general sobre el suelo (mm)").AlturaIda = gn.DEFAULTS["alto_ida"]
        obj.addProperty("App::PropertyFloat", "AlturaRetorno", g, "Retorno general sobre el suelo (mm)").AlturaRetorno = gn.DEFAULTS["alto_retorno"]
        g = "2. Datos"
        obj.addProperty("App::PropertyEnumeration", "Fabricante", g, "De la bomba de calor").Fabricante = list(gc.generadores())
        obj.addProperty("App::PropertyEnumeration", "FabricanteRed", g, "Del tubo de la red general").FabricanteRed = list(gc.redes())
        obj.addProperty("App::PropertyEnumeration", "Maquina", g, "Unidad exterior")
        obj.Maquina = [AUTO] + [m["ref"] for d in gc.generadores().values() for m in d["maquinas"]]
        obj.addProperty("App::PropertyInteger", "Dormitorios", g, "Para el ACS (CTE DB-HE, anejo F). 0: los que se reconozcan por el nombre de las salas")
        obj.addProperty("App::PropertyFloat", "AguaFria", g, "Temperatura del agua de la red (°C)").AguaFria = gc.DEFAULTS["t_fria"]
        obj.addProperty("App::PropertyFloat", "TemperaturaACS", g, "Del agua del depósito (°C)").TemperaturaACS = gc.DEFAULTS["t_acs"]
        obj.addProperty("App::PropertyFloat", "SondaDeposito", g, "Altura de la sonda del depósito, de 0 (abajo) a 1 (arriba). Del fabricante; la mitad es una hipótesis").SondaDeposito = gc.DEFAULTS["sonda"]
        obj.addProperty("App::PropertyStringList", "AparatosACS", g, "Aparatos con agua caliente, un local por línea: «Baño 1: lavabo, ducha, bidé». Lo que no se diga, se supone y se avisa")
        g = "3. Resultado"
        obj.addProperty("App::PropertyStringList", "Calculo", g, "Resumen del cálculo")
        obj.addProperty("App::PropertyStringList", "Avisos", g, "Lo que hay que saber o decidir")
        for p in ("Calculo", "Avisos"):
            obj.setEditorMode(p, 1)

    def execute(self, obj):
        """La forma la llevan sus piezas."""
        from .suelo_piezas import pide_poner_al_dia
        pide_poner_al_dia(obj.Document)


def datos(doc, o, vs) -> tuple:
    """(lo que pide ``core/generador.py`` de una bomba de calor, inventarios de los colectores de su planta)."""
    f = floors.floor_for_z(doc, o.PosInterior.z + 1.0)
    planta = f.Label if f else "Planta"
    suyos = [v for v in vs if v.planta == planta]
    p = (o.PosInterior.x + o.SentidoInterior.x * 300, o.PosInterior.y + o.SentidoInterior.y * 300)
    z = next((z for v in suyos for z in v.zonas if tz.dentro(p, z.contorno)), None)
    return {"id": o.Name, "planta": planta, "pos_int": tuple(o.PosInterior), "sentido_int": tuple(o.SentidoInterior)[:2], "pos_ext": tuple(o.PosExterior), "sentido_ext": tuple(o.SentidoExterior)[:2],
            "sala": z.contorno if z else None, "nombre_sala": z.sala if z else "", "fabricante": o.Fabricante, "fabricante_red": o.FabricanteRed, "maquina": "" if o.Maquina == AUTO else o.Maquina,
            "dormitorios": o.Dormitorios, "t_fria": o.AguaFria, "t_acs": o.TemperaturaACS, "sonda": o.SondaDeposito,
            "aparatos": {k: v.split(",") for k, _, v in (x.partition(":") for x in o.AparatosACS) if v.strip()}, "pared_ext": o.GruesoFachada, "alto_ida": o.AlturaIda, "alto_retorno": o.AlturaRetorno}, suyos


def generadores(doc, vs) -> list:
    """Las bombas de calor del proyecto y, detrás de cada una, sus fancoils si los tiene, ya calculados con los inventarios de los colectores de su planta, a los
    que conectan sus puertos."""
    from . import fancoil
    out = []
    for o in suelo.de_tipo(doc, Generador):
        g, suyos = datos(doc, o, vs)
        if not suyos:
            continue
        try:
            fans = fancoil.de_maquina(doc, o)
            con = fancoil.calcula(fans, g, suyos) if fans else None
            out += con or [gn.generador(g, suyos)]
        except (ValueError, tz.Duda) as e:
            for v in suyos:                              # se ha podido quedar a medias: sus puertos vuelven a estar por conectar
                for q in [q for p in v.piezas for q in p.puertos if q.conecta.startswith(("TG", "WB"))]:
                    q.conecta, q.nota = "", "Por conectar: red general"
            if list(o.Avisos) != [str(e)]:
                o.Avisos = [str(e)]
            App.Console.PrintWarning(f"RedAgua: {o.Label}: {e}\n")
    return out


def apunta(doc, gs) -> None:
    """El resumen del cálculo, en las propiedades de cada bomba de calor y de sus fancoils."""
    from ..core import fancoil
    for g in gs:
        o = doc.getObject(g.id)
        c = [": ".join(f) for f in (gn if isinstance(g, gn.Generador) else fancoil).filas_calculo(g)]
        if list(o.Calculo) != c or list(o.Avisos) != g.avisos:
            o.Calculo, o.Avisos = c, g.avisos


def crear(doc, pos_int, sentido_int, pos_ext, sentido_ext):
    """Bomba de calor en esas dos posiciones."""
    o = suelo._nuevo(doc, Generador, "RedAgua_Generador", "Bomba de calor")
    o.PosInterior, o.SentidoInterior, o.PosExterior, o.SentidoExterior = V(*pos_int), V(*sentido_int, 0), V(*pos_ext), V(*sentido_ext, 0)
    doc.recompute()
    return o


def situa(contorno, dentro, fuera, grueso=gn.DEFAULTS["pared_ext"], z=0.0) -> tuple:
    """(posición y sentido de la interior, posición y sentido de la exterior) a partir de dos clics: ``dentro``, junto a la pared de la sala donde va la
    interior, y ``fuera``, al otro lado de esa pared. Las dos se pegan a la pared con la separación que necesitan."""
    q, s = tz.pared_de(contorno, dentro)
    if (fuera[0] - q[0]) * s[0] + (fuera[1] - q[1]) * s[1] > -grueso:
        raise tz.Duda("Ese punto no queda fuera, al otro lado de la pared de la unidad interior. Pincha en la calle o en el jardín, detrás de esa pared.")
    n = (-s[1], s[0])
    k = (fuera[0] - q[0]) * n[0] + (fuera[1] - q[1]) * n[1]
    d = grueso + SEPARA_EXT
    # que quepa en la sala: 100 mm a cada lado
    w = max(m["medidas_mm"][0] for m in (c["interior"] for c in gc.generadores().values())) / 2 + SEPARA_INT
    ts = [(p[0] - q[0]) * n[0] + (p[1] - q[1]) * n[1] for p in contorno if abs((p[0] - q[0]) * s[0] + (p[1] - q[1]) * s[1]) < 1]
    lo, hi = max([t for t in ts if t <= 1e-6], default=-math.inf), min([t for t in ts if t >= -1e-6], default=math.inf)
    if hi - lo < 2 * w:
        raise tz.Duda(f"En esa pared no cabe la unidad interior con su espacio a los lados: hacen falta {2 * w:.0f} mm y hay {hi - lo:.0f}.")
    t = min(max(0.0, lo + w), hi - w)
    a = (q[0] + n[0] * t + s[0] * SEPARA_INT, q[1] + n[1] * t + s[1] * SEPARA_INT, z)
    return a, s, (q[0] + n[0] * k - s[0] * d, q[1] + n[1] * k - s[1] * d, z), (-s[0], -s[1])


class GeneradorTool(suelo._Clics):
    """Dos clics: dónde va la unidad interior y dónde la exterior."""
    TITULO = "Bomba de calor y red general"

    def __init__(self, doc, planta):
        from .suelo_piezas import inventarios
        self.salas = [z for v in inventarios(doc) for z in v.zonas]
        super().__init__(doc, planta)

    def campos(self):
        self.dorm = QtWidgets.QSpinBox()
        self.dorm.setRange(0, 20)
        self.lay.addRow("Dormitorios (0: los del plano)", self.dorm)
        self.muro = QtWidgets.QDoubleSpinBox()
        self.muro.setRange(100, 800)
        self.muro.setValue(gn.DEFAULTS["pared_ext"])
        self.lay.addRow("Grueso de la fachada (mm)", self.muro)

    def pide(self):
        self.di("Pincha dentro de la casa, junto a la pared de fachada donde va la unidad interior con el depósito de ACS. Tiene que mirar a los colectores." if not self.pts else
                "Ahora pincha fuera, detrás de esa misma pared, donde va la unidad exterior. Lejos de ventanas, puertas y desagües: lleva R290.")

    def clic(self, p):
        if not self.pts:
            self.z_ = next((z for z in self.salas if tz.dentro(p, z.contorno)), None)
            if self.z_ is None:
                self.di("Ese punto no está en ninguna sala con suelo radiante ni en un pasillo por el que pasen sus tubos. Pincha en una de ellas.")
                return
            self.pts.append(p)
            self.pide()
            return
        try:
            a = situa(self.z_.contorno, self.pts[0], p, self.muro.value(), self.z)
        except tz.Duda as e:
            self.pts = []
            self.di(str(e) + " Empieza otra vez por la unidad interior.")
            return
        dorm, muro = self.dorm.value(), self.muro.value()
        self.cerrar()
        objects.begin(self.doc, "Bomba de calor")
        try:
            from .fancoil import de_maquina
            viejas = [o for o in suelo.de_tipo(self.doc, Generador) if abs(o.PosInterior.z - self.z) < 1000]         # una por planta: la nueva sustituye a la que hubiera
            fans = [f for f in (de_maquina(self.doc, o) for o in viejas) if f]
            for o in viejas:
                self.doc.removeObject(o.Name)
            o = crear(self.doc, *a)
            for f in fans:                               # y se queda con sus fancoils
                f.Maquina = o
            o.Dormitorios, o.GruesoFachada = dorm, muro
            self.doc.recompute()
            from .suelo_piezas import poner_al_dia
            poner_al_dia(self.doc)
        finally:
            objects.end(self.doc)
        txt = "\n".join(list(o.Calculo) + [""] + ["• " + x for x in o.Avisos])
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua", txt)


def entregar(g, vs, arquitectura, info, carpeta: str, sufijo: str = "") -> list:
    """Láminas y tablas de una bomba de calor; devuelve las rutas."""
    import csv
    rutas = []
    for n, h in gplano.laminas(g, vs, arquitectura, info):
        rutas += plano.escribe_lamina(h, os.path.join(carpeta, n + sufijo))
    for n, cab, filas in (("red_general", gn.CAB_TRAMOS, gn.filas_tramos(g)), ("bomba_de_calor", gn.CAB_CALCULO, gn.filas_calculo(g)), ("equipos", gn.CAB_EQUIPOS, gn.filas_equipos(g)),
                          ("puertos_red_general", gn.CAB_PUERTOS, gn.filas_puertos(g))):
        rutas.append(os.path.join(carpeta, n + sufijo + ".csv"))
        with open(rutas[-1], "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(cab)
            w.writerows(filas)
    return rutas


def en_lamina(g) -> dict:
    """Lo que hay que pasar a ``suelo_plano.lamina`` para que la planta de los circuitos la enseñe."""
    return {"generador": lambda T: gplano.en_planta(g, T, False), "puntos": g.pieza("BC1").geo["planta"]}


def en_dxf(g) -> dict:
    """Y a ``suelo_plano.escribe_dxf``."""
    return {"encima": lambda d, M, k: gplano.en_dxf(d, g, M, k), "mas_tablas": gplano.tablas_dxf(g)}
