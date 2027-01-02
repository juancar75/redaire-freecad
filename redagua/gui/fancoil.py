# SPDX-License-Identifier: GPL-3.0-or-later
"""Los fancoils en FreeCAD: un objeto con la carga de verano y lo elegido en cada sala, y todas sus piezas, que salen solas de ``core/fancoil.py``.

Cambiar de marca, de tipo, de modelo, de tabique o de salas es abrir otra vez su cuadro (o cambiar sus propiedades): se vuelve a calcular y a dibujar todo.
"""
from __future__ import annotations

import csv
import json
import os

import FreeCAD as App
import FreeCADGui as Gui

from redaire.gui import objects
from redaire.gui.qt import QtCore, QtWidgets

from ..core import fancoil as fn
from ..core import fancoil_calculo as fc
from ..core import fancoil_plano as fplano
from ..core import suelo_auto as auto
from ..core import suelo_plano as plano
from ..core import suelo_trazado as tz
from . import generador as gg
from . import suelo

AUTO_MODELO, AUTO_TABIQUE = "El que haga falta", "El que tenga desagüe"
#: propiedad, valor de partida y qué es. Son HIPÓTESIS editables
HIPOTESIS = (("TemperaturaIda", "t_ida_frio", "Agua fría a la salida de la bomba de calor (°C)"), ("TemperaturaSala", "t_sala", "De las salas en verano (°C)"),
             ("RebajaCatalogo", "factor_aire", "Parte de la potencia de catálogo que se cuenta, porque la sala está más fría que en el ensayo"),
             ("AireTemperatura", "t_aire", "Aire alrededor de los tubos, dentro (°C)"), ("AireHumedad", "hr_aire", "Su humedad, de 0 a 1"),
             ("AlturaFancoil", "z_fancoil", "De la parte de abajo del fancoil al suelo (mm)"))


class Fancoils(objects._Proxy):
    """Fancoils de una bomba de calor."""
    TYPE = "RedAgua_Fancoils"

    def __init__(self, obj):
        super().__init__(obj)
        g = "1. Elección"
        obj.addProperty("App::PropertyLink", "Maquina", g, "Su bomba de calor")
        obj.addProperty("App::PropertyEnumeration", "Fabricante", g, "De los fancoils").Fabricante = list(fc.catalogos())
        obj.addProperty("App::PropertyEnumeration", "Tipo", g, "Por ahora, de pared").Tipo = list(fn.TIPOS)
        obj.addProperty("App::PropertyString", "Salas", g, "Interno: se cambia con el botón «Fancoils para refrescar»")
        obj.setEditorMode("Salas", 2)
        obj.addProperty("App::PropertyFloat", "CargaSimultanea", g, "De toda la vivienda a la vez (W). 0: la suma de las puntas de las salas")
        obj.addProperty("App::PropertyString", "FuenteCargas", g, "De dónde salen las cargas")
        g = "2. Hipótesis"
        for p, k, txt in HIPOTESIS:
            obj.addProperty("App::PropertyFloat", p, g, txt)
            setattr(obj, p, {**fc.DEFAULTS, **fn.DEFAULTS}[k])
        g = "3. Resultado"
        for p, txt in (("Calculo", "Resumen del cálculo"), ("Avisos", "Lo que hay que saber o decidir")):
            obj.addProperty("App::PropertyStringList", p, g, txt)
            obj.setEditorMode(p, 1)

    def execute(self, obj):
        """La forma la llevan sus piezas."""
        from .suelo_piezas import pide_poner_al_dia
        pide_poner_al_dia(obj.Document)


def de_maquina(doc, maquina):
    """Los fancoils de una bomba de calor, o ``None``."""
    return next((o for o in suelo.de_tipo(doc, Fancoils) if o.Maquina == maquina), None)


def datos(o) -> dict:
    """Lo que pide ``core/fancoil.py``, solo con las salas que llevan fancoil."""
    return {"id": o.Name, "salas": [s for s in json.loads(o.Salas or "[]") if s.get("lleva", True)], "simultanea_W": o.CargaSimultanea, "fabricante": o.Fabricante, "tipo": o.Tipo,
            "fuente_cargas": o.FuenteCargas, **{k: getattr(o, p) for p, k, _ in HIPOTESIS}}


def calcula(o, g, vs):
    """[bomba de calor, fancoils], o ``None`` si falta algo: queda escrito en sus avisos y la bomba de calor se dibuja sin ellos."""
    try:
        return list(fn.con_fancoils(g, vs, datos(o)))
    except (ValueError, tz.Duda) as e:
        if list(o.Avisos) != [str(e)]:
            o.Calculo, o.Avisos = [], [str(e)]
        App.Console.PrintWarning(f"RedAgua: {o.Label}: {e}\n")
        return None


def crear(doc, maquina):
    """Los de una bomba de calor; si ya los hay, los mismos."""
    o = de_maquina(doc, maquina)
    if o is None:
        o = suelo._nuevo(doc, Fancoils, "RedAgua_Fancoils", "Fancoils para refrescar")
        o.Maquina = maquina
    return o


class Cuadro(QtWidgets.QDialog):
    """Las salas con su carga de verano: en cuáles va fancoil, con qué modelo y en qué tabique."""
    CAB = ("Fancoil", "Sala", "Carga total W", "Sensible W", "Hora", "Modelo", "Tabique")

    def __init__(self, doc, maquina, vs, parent=None):
        super().__init__(parent)
        self.doc, self.maquina = doc, maquina
        g, suyos = gg.datos(doc, maquina, vs)
        self.tabiques = fn.tabiques(g, suyos) if g["sala"] else {}
        paso = {z.sala for v in suyos for z in v.zonas if not z.circuitos}
        o = de_maquina(doc, maquina)
        hay = {s["sala"]: s for s in json.loads(o.Salas or "[]")} if o else {}
        self.salas = [hay.get(z, {"sala": z, "lleva": False}) for z in dict.fromkeys(z.sala for v in suyos for z in v.zonas) if z not in paso]
        self.fuente = o.FuenteCargas if o else ""
        self.setWindowTitle("RedAgua · Fancoils para refrescar")
        self.resize(1050, 620)
        lay = QtWidgets.QVBoxLayout(self)
        fila = QtWidgets.QHBoxLayout()
        self.b = QtWidgets.QPushButton("Cargas: " + self.fuente if self.fuente else "Elegir la lista de cargas de verano (Excel o CSV)…")
        self.b.clicked.connect(lambda *_: self.elegir())
        self.marca, self.tipo = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        self.marca.addItems(list(fc.catalogos()))
        self.tipo.addItems(list(fn.TIPOS))
        self.sim = QtWidgets.QDoubleSpinBox()
        self.sim.setRange(0, 200000)
        self.sim.setDecimals(0)
        if o:
            self.marca.setCurrentText(o.Fabricante)
            self.tipo.setCurrentText(o.Tipo)
            self.sim.setValue(o.CargaSimultanea)
        fila.addWidget(self.b, 2)
        for txt, w in (("Fabricante", self.marca), ("Tipo", self.tipo), ("Carga de todo a la vez, W (0: suma de puntas)", self.sim)):
            fila.addWidget(QtWidgets.QLabel(txt))
            fila.addWidget(w)
        lay.addLayout(fila)
        self.tabla = QtWidgets.QTableWidget(0, len(self.CAB))
        self.tabla.setHorizontalHeaderLabels(list(self.CAB))
        self.tabla.verticalHeader().hide()
        lay.addWidget(self.tabla, 3)
        self.texto = QtWidgets.QLabel("Marca las salas que llevan fancoil. Si no eliges modelo, sale el más pequeño que llega; si no eliges tabique, el que tiene un desagüe al otro lado.")
        self.texto.setWordWrap(True)
        lay.addWidget(self.texto)
        self.ok = QtWidgets.QPushButton("Calcular y dibujar")
        self.ok.clicked.connect(lambda *_: self.hacer())
        lay.addWidget(self.ok)
        self.marca.currentIndexChanged.connect(lambda *_: self.cambia())
        self.tipo.currentIndexChanged.connect(lambda *_: self.cambia())
        self.llenar()

    def cambia(self):
        """Otra marca u otro tipo: sus modelos, sin perder lo escrito."""
        self.leer()
        self.llenar()

    def elegir(self):
        """Pregunta el archivo de cargas."""
        r, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Cargas de verano", "", "Cargas (*.xlsx *.csv *.txt)")
        if r:
            self.cargar(r)

    def cargar(self, ruta):
        """Lee las cargas y las casa con las salas por su nombre."""
        try:
            cs, sim = fc.lee_cargas(ruta)
        except (tz.Duda, OSError, KeyError, ValueError) as e:
            self.texto.setText(str(e))
            return
        self.leer()
        por = {auto.arq.norm(c.sala): c for c in cs}
        for s in self.salas:
            c = por.pop(auto.arq.norm(s["sala"]), None)
            if c:
                s.update(lleva=True, total_W=c.total_W, sensible_W=c.sensible_W, hora=c.hora)
            else:
                s.update(lleva=False, total_W=None, sensible_W=None, hora="")
        self.fuente = os.path.basename(ruta)
        self.b.setText("Cargas: " + self.fuente)
        self.sim.setValue(sim or 0)
        self.texto.setText(" ".join(x for x in (f"{sum(s['lleva'] for s in self.salas)} salas con carga de verano.",
                                                 "No encuentro en el plano: " + ", ".join(c.sala for c in por.values()) + "." if por else "",
                                                 "" if sim else "La lista no dice la carga de toda la vivienda a la vez: se sumarán las puntas.") if x))
        self.llenar()

    def llenar(self):
        """Pone las salas en la tabla."""
        t = self.tabla
        t.setRowCount(0)                                 # fuera los desplegables de antes
        t.setRowCount(len(self.salas))
        ms = [m["modelo"] for m in fc.catalogos()[self.marca.currentText()]["modelos"] if m["tipo"] == self.tipo.currentText()]
        for i, s in enumerate(self.salas):
            it = QtWidgets.QTableWidgetItem("")
            it.setFlags(QtCore.Qt.ItemIsUserCheckable | QtCore.Qt.ItemIsEnabled)
            it.setCheckState(QtCore.Qt.Checked if s.get("lleva", True) else QtCore.Qt.Unchecked)
            t.setItem(i, 0, it)
            n = QtWidgets.QTableWidgetItem(s["sala"])
            n.setFlags(QtCore.Qt.ItemIsEnabled)
            t.setItem(i, 1, n)
            for j, v in ((2, s.get("total_W")), (3, s.get("sensible_W"))):
                t.setItem(i, j, QtWidgets.QTableWidgetItem(f"{v:.0f}" if v else ""))
            t.setItem(i, 4, QtWidgets.QTableWidgetItem(s.get("hora") or ""))
            m = QtWidgets.QComboBox()
            m.addItems([AUTO_MODELO] + ms)
            m.setCurrentText(s.get("modelo") or AUTO_MODELO)
            t.setCellWidget(i, 5, m)
            w = QtWidgets.QComboBox()
            w.addItem(AUTO_TABIQUE, None)
            for txt, p in self.tabiques.get(s["sala"], ()):
                w.addItem(txt, list(p))
                if s.get("pared") and max(abs(a - b) for a, b in zip(s["pared"], p)) < 1:
                    w.setCurrentIndex(w.count() - 1)
            t.setCellWidget(i, 6, w)
        t.resizeColumnsToContents()

    def leer(self):
        """Lo que ha puesto el técnico, a las salas."""
        t = self.tabla
        for i, s in enumerate(self.salas):
            m, w = t.cellWidget(i, 5).currentText(), t.cellWidget(i, 6)
            s.update(lleva=t.item(i, 0).checkState() == QtCore.Qt.Checked, total_W=auto._numero(t.item(i, 2).text()), sensible_W=auto._numero(t.item(i, 3).text()),
                     hora=t.item(i, 4).text().strip(), modelo="" if m == AUTO_MODELO else m, pared=w.itemData(w.currentIndex()))

    def hacer(self):
        """Guarda lo elegido, lo calcula y lo dibuja. Si falta algo, lo dice y no cierra."""
        from .suelo_piezas import poner_al_dia
        self.leer()
        falta = [s["sala"] for s in self.salas if s["lleva"] and not s["total_W"]]
        if falta:
            self.texto.setText("Me falta la carga de verano de: " + ", ".join(falta) + ". Escríbela o desmarca esas salas.")
            return
        if not any(s["lleva"] for s in self.salas):
            o = de_maquina(self.doc, self.maquina)
            if o is None:
                self.texto.setText("No hay ninguna sala marcada.")
                return
            objects.begin(self.doc, "Quitar los fancoils")
            self.doc.removeObject(o.Name)
            poner_al_dia(self.doc)
            objects.end(self.doc)
            self.accept()
            return
        objects.begin(self.doc, "Fancoils")
        try:
            o = crear(self.doc, self.maquina)
            o.Fabricante, o.Tipo, o.CargaSimultanea = self.marca.currentText(), self.tipo.currentText(), self.sim.value()
            o.Salas, o.FuenteCargas = json.dumps(self.salas, ensure_ascii=False), self.fuente or "escritas a mano"
            self.doc.recompute()
            poner_al_dia(self.doc)
        finally:
            objects.end(self.doc)
        if not o.Calculo:
            self.texto.setText("\n".join(o.Avisos))
            return
        self.accept()
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua", "\n".join(list(o.Calculo) + [""] + ["• " + x for x in o.Avisos]))


def start():
    """Botón «Fancoils para refrescar»."""
    from .suelo_piezas import inventarios
    doc = App.ActiveDocument
    ms = suelo.de_tipo(doc, gg.Generador) if doc else []
    if not ms:
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua", "Primero coloca la bomba de calor: los fancoils usan su agua.")
        return
    m = ms[0]
    if len(ms) > 1:
        n, ok = QtWidgets.QInputDialog.getItem(Gui.getMainWindow(), "RedAgua", "¿De qué bomba de calor?", [x.Label for x in ms], 0, False)
        if not ok:
            return
        m = next(x for x in ms if x.Label == n)
    Cuadro(doc, m, inventarios(doc), Gui.getMainWindow()).exec()


def entregar(x, g, vs, arquitectura, info, carpeta: str, sufijo: str = "") -> list:
    """Láminas y tablas de los fancoils; devuelve las rutas."""
    rutas = []
    for n, h in fplano.laminas(x, g, vs, arquitectura, info):
        rutas += plano.escribe_lamina(h, os.path.join(carpeta, n + sufijo))
    for n, cab, filas in (("fancoils", fn.CAB_FANCOILS, fn.filas_fancoils(x)), ("red_fancoils", fn.CAB_TRAMOS, fn.filas_tramos(x)), ("fancoils_calculo", fn.CAB_CALCULO, fn.filas_calculo(x)),
                          ("equipos_fancoils", fn.CAB_EQUIPOS, fn.filas_equipos(x)), ("puertos_fancoils", fn.CAB_PUERTOS, fn.filas_puertos(x))):
        rutas.append(os.path.join(carpeta, n + sufijo + ".csv"))
        with open(rutas[-1], "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(cab)
            w.writerows(filas)
    return rutas


def en_dxf(x, g) -> dict:
    """Lo que hay que pasar a ``suelo_plano.escribe_dxf``: lo de la bomba de calor y lo de los fancoils."""
    de_g = gg.en_dxf(g)

    def encima(d, M, k):
        de_g["encima"](d, M, k)
        fplano.en_dxf(d, x, M, k)
    return {"encima": encima, "mas_tablas": [*de_g["mas_tablas"], *fplano.tablas_dxf(x)]}
