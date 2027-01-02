# SPDX-License-Identifier: GPL-3.0-or-later
"""Suelo radiante de una planta entera, del plano y la lista de cargas a la entrega (core/suelo_auto.py).

* :func:`preparar`: lee el plano de la planta y las cargas, y propone.
* :class:`Cuadro`: enseña lo que ha entendido, sala por sala, y pregunta **solo** lo que falta. El técnico corrige en la tabla.
* :func:`dibujar`: colector, salas, muebles y tubos.
* :func:`entregar`: plano en PDF y DXF, tabla de circuitos, materiales (CSV y BC3), memoria de cálculo (PDF y CSV) e IFC en una carpeta.
"""
from __future__ import annotations

import csv
import dataclasses
import json
import os

import FreeCAD as App
import FreeCADGui as Gui

from redaire.core import pdf_out
from redaire.gui import arq_tool, floors, objects
from redaire.gui.qt import QtWidgets

from ..core import memoria as mem
from ..core import suelo_auto as auto
from ..core import suelo_calculo as calc
from ..core import suelo_inventario as iv
from ..core import suelo_medicion as med
from ..core import suelo_plano as plano
from ..core import suelo_trazado as tz
from . import fancoil, generador, suelo, suelo_piezas

V = App.Vector


def preparar(planta, ruta_cargas: str = ""):
    """(salas, dudas) de la planta: lo leído del plano con su carga."""
    d = arq_tool.drawing(planta)
    roles, _ = arq_tool.roles_of(planta, d)
    salas = auto.leer(d, roles)
    if not salas:
        return [], ["No encuentro ninguna sala cerrada en el plano. Revisa sus capas con «Reconocer plano»."]
    return salas, auto.casa(salas, auto.lee_cargas(ruta_cargas)) if ruta_cargas else []


def _panel(fabricante: str) -> dict:
    """Pasos que admite el panel del fabricante, como los pide ``auto.propon``."""
    c = (med.catalogo(fabricante) or {}).get("panel") or {}
    return {"modulo_mm": float(c.get("modulo_mm") or 0.0), "pasos": tuple(c.get("pasos_mm") or ())}


def acabado(s) -> float:
    """Resistencia del acabado de partida: 0,02 m²K/W (cerámica) en cocinas y baños; 0,10 en lo demás, como diseña la norma."""
    return 0.02 if s.tipo in auto.MOJADOS + ("cocina",) else 0.10


def proponer(salas, fabricante: str = med.SIN_ELEGIR) -> auto.Propuesta:
    """Propuesta con el módulo del panel y el criterio de diseño del fabricante elegido."""
    return ajustar(auto.propon(salas, **_panel(fabricante)), fabricante)


def ajustar(p: auto.Propuesta, fabricante: str, suelo_de=None, panel: str = med.MAS_BARATO) -> auto.Propuesta:
    """Más circuitos donde lo pida el criterio de diseño del fabricante. ``suelo_de``: como en :func:`dibujar`."""
    d, de = suelo_de or {}, {"Debajo": ("debajo", 1), "TemperaturaDebajo": ("t_debajo", 1), "ResistenciaAislante": ("r_aislante", 1), "Mortero": ("mortero_m", 1000)}
    return auto.ajusta(p, med.catalogo(fabricante, panel, d.get("ResistenciaAislante", 0.75)), lambda s: s.r_acabado if s.r_acabado is not None else acabado(s),
                       {k: d[n] / x if x != 1 else d[n] for n, (k, x) in de.items() if n in d})


def dibujar(doc, planta, p: auto.Propuesta, fabricante: str = med.SIN_ELEGIR, suelo_de=None, panel: str = med.MAS_BARATO):
    """Crea los objetos de una propuesta sin dudas. Se recalcula todo una sola vez, al final. ``suelo_de``: propiedades iguales en
    todas las salas (Debajo, TemperaturaDebajo, ResistenciaAislante, Mortero). ``panel``: el del fabricante. Devuelve [(colector, tubos)]."""
    if p.colector is None:
        raise ValueError("Falta decidir dónde va el colector.")
    z = float(planta.Cota)

    def m(pts):
        return arq_tool.to_model(planta, pts)
    objects.begin(doc, "Suelo radiante de la planta")
    salas = {}
    for s in (s for s in p.salas if s.con_suelo):
        o = suelo._nuevo(doc, suelo.Sala, "RedAgua_SueloSala", s.nombre.capitalize())
        o.Contorno = [V(x, y, z) for x, y in m(s.contorno)]
        o.Entrada = V(*m([s.entrada])[0], z)
        zs = []
        for q in s.muebles:
            zo = suelo._nuevo(doc, suelo.Zona, "RedAgua_SueloZona", f"Mueble de {s.nombre.lower()}")
            zo.Contorno = [V(x, y, z) for x, y in m(q)]
            if App.GuiUp:
                zo.ViewObject.ShapeColor, zo.ViewObject.Transparency = (0.75, 0.75, 0.72), 40
            zs.append(zo)
        o.SinTubo = zs
        o.Paso, o.Ventanal, o.PasoVentanal = s.paso, s.ventanal, s.paso_ventanal
        o.Circuitos = s.circuitos
        o.Carga, o.TemperaturaInterior, o.Bano = s.carga_W, s.t_interior, s.tipo in auto.MOJADOS
        o.ResistenciaAcabado = s.r_acabado if s.r_acabado is not None else acabado(s)
        for k, v in (suelo_de or {}).items():
            setattr(o, k, v)
        o.addProperty("App::PropertyString", "Huecos", "1. Sala", "Puertas y ventanas del plano (interno)")
        o.Huecos = json.dumps({"puertas": [(m([q.centro])[0], q.ancho) for q in s.puertas], "ventanas": [m(w) for w in s.ventanas]})
        o.setEditorMode("Huecos", 2)
        if s.termostato:
            t = suelo._nuevo(doc, suelo_piezas.Termostato, "RedAgua_SueloTermostato", f"Termostato de {o.Label}")
            t.Sala, t.Posicion = o, V(*m([s.termostato[0]])[0], z)
        salas[s.n] = o
    out, de_paso = [], auto.paso_y_puertas(p)
    # los identificadores de las salas de paso no son objetos: van con su número de sala del plano
    ids = {**{n: o.Name for n, o in salas.items()}, **{s.n: f"Paso{s.n}" for ps, _ in de_paso for s in ps}}
    for cp, (pasos, huecos) in zip(p.colectores, de_paso):
        a, b = m([cp.punto, (cp.punto[0] + cp.sentido[0] * 1000, cp.punto[1] + cp.sentido[1] * 1000)])
        L = tz.math.dist(a, b)
        c = suelo._nuevo(doc, suelo.Colector, "RedAgua_Colector", "Colector")
        c.Label = f"Colector {c.Codigo[1:]}"
        c.Posicion, c.Sentido = V(*a, z), V((b[0] - a[0]) / L, (b[1] - a[1]) / L, 0)
        c.Fabricante, c.Salas = fabricante, [salas[n] for n in cp.salas]
        suelo.al_dia(c)
        c.Panel = panel
        t = suelo._nuevo(doc, suelo.Tubos, "RedAgua_SueloTubos", f"Tubos del {c.Label.lower()}")
        t.Muros = [V(x, y, z) for w in p.muros for x, y in m(w)]
        t.Colector, t.Salas = c, c.Salas
        t.Paso = json.dumps({"salas": [{"id": ids[s.n], "nombre": s.nombre.capitalize(), "contorno": m(s.contorno)} for s in pasos],
                             "puertas": [{"centro": m([q.centro])[0], "ancho": q.ancho, "salas": [ids[n] for n in q.lados]} for q in huecos]})
        out.append((c, t))
    suelo.enlazar(doc)
    doc.recompute()
    objects.end(doc)
    return out


def plantas(vs, doc) -> list:
    """[(planta, [Inventario])]"""
    out = {}
    for v in vs:
        f = floors.floor_for_z(doc, doc.getObject(v.id).Posicion.z + 1.0)
        out.setdefault(f.Name if f else "", (f, []))[1].append(v)
    return list(out.values())


def entregar(doc, carpeta: str, info=None) -> list:
    """Escribe en ``carpeta`` todo lo que se entrega y devuelve las rutas."""
    os.makedirs(carpeta, exist_ok=True)
    rutas, vs = [], suelo_piezas.inventarios(doc)
    gs = suelo_piezas.con_generador(doc, vs)

    def ruta(n):
        rutas.append(os.path.join(carpeta, n))
        return rutas[-1]
    for f, ds in plantas(vs, doc):
        arq_, sufijo = [], ""
        if f is not None:
            sufijo = "_" + "".join(ch if ch.isalnum() else "_" for ch in f.Label.lower())
            if arq_tool.has_plan(f):
                d = arq_tool.drawing(f)
                roles, _ = arq_tool.roles_of(f, d)
                arq_ = [arq_tool.to_model(f, pl) for c, pls in d.layers.items() if roles.get(c) not in ("cotas", "textos") for pl in pls]
        notas = [f"Cálculo según {calc.NORMA}.", ds[0].resultado.aviso_dp + ".",
                 "Una sola impulsión para todos los colectores, sin mezcla.",
                 "Termostatos y recorrido de su cable, propuestos: replantear en obra."]
        donde = f" · {f.Label}" if f else ""
        base = os.path.join(carpeta, "suelo_radiante" + sufijo)
        g = next((g for g in gs if g.planta == ds[0].planta), None)
        x = next((x for x in gs if x.planta == ds[0].planta and x is not g), None)          # sus fancoils
        if g:
            notas.append(f"{g.codigo}, su unidad interior y la red general (trazo grueso), en la lámina «red general».")
        rutas += plano.escribe_lamina(plano.lamina(ds, arq_, {**(info or {}), "plano": "Suelo radiante" + donde}, notas,
                                                   **(generador.en_lamina(g) if g else {})), base)
        if g:
            rutas += generador.entregar(g, ds, arq_, info, carpeta, sufijo)
        if x:
            rutas += fancoil.entregar(x, g, ds, arq_, info, carpeta, sufijo)
        rutas += plano.escribe_lamina(plano.lamina_panel(ds, arq_, info), os.path.join(carpeta, "panel_aislante" + sufijo))
        rutas += plano.escribe_lamina(plano.lamina_juntas(ds, arq_, info), os.path.join(carpeta, "plano_de_juntas" + sufijo))
        rutas += plano.escribe_lamina(plano.detalle(ds[0], info), os.path.join(carpeta, "seccion_del_suelo" + sufijo))
        for v in ds:
            rutas += plano.escribe_lamina(plano.esquema(v, info), os.path.join(carpeta, "esquema_" + v.codigo))
        rutas.append(plano.escribe_dxf(ds, base + "_sobre_plano.dxf",
                                       (lambda p, f=f: arq_tool.to_dxf(f, [p])[0]) if f is not None else (lambda p: p),
                                       **(fancoil.en_dxf(x, g) if x else generador.en_dxf(g) if g else {})))
    for n, cab, filas in (("circuitos", iv.CAB_CIRCUITOS, iv.filas_circuitos), ("zonas", iv.CAB_ZONAS, iv.filas_zonas),
                          ("conexiones", iv.CAB_CONEXIONES, iv.filas_conexiones), ("puertos", iv.CAB_PUERTOS, iv.filas_puertos)):
        with open(ruta(n + ".csv"), "w", encoding="utf-8-sig", newline="") as fh:       # una sola tabla: se filtra por colector o sala
            w = csv.writer(fh, delimiter=";")
            w.writerow(cab)
            w.writerows(x for v in vs for x in filas(v))
    ob = suelo.obras(doc, vs, gs)
    med.escribe_csv(ob, ruta("materiales.csv"))
    suelo._bc3(ob, ruta("mediciones.bc3"))
    fallos = suelo_piezas.revision(vs, gs) + [f"{c.nombre}: {a}." for v in vs for c in v.resultado.circuitos for a in c.avisos]
    ms = mem.calculos(vs, gs)
    mem.escribe_csv(ms, ruta("memoria_de_calculo.csv"))
    pdf_out.write(mem.hojas(ms, info, [x for v in [*vs, *gs] for x in v.avisos]), ruta("memoria_de_calculo.pdf"), "Memoria de cálculo")
    try:
        fallos += suelo.exportar_ifc(doc, ruta("suelo_radiante.ifc"), vs, gs, "memoria_de_calculo.pdf")["fallos"]
    except ImportError as e:
        rutas.pop()
        fallos.append(str(e))
    with open(ruta("revision.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(fallos or ["Todo identificado y conectado."]) + "\n")
    return rutas


# ------------------------------------------------------------------ cuadro
class Cuadro(QtWidgets.QDialog):
    """Lo que ha entendido, sala por sala, y lo que falta."""
    CAB = ("Suelo", "Sala", "m²", "Carga W", "T. interior °C", "Baño", "Acabado m²K/W")

    def __init__(self, doc, planta, parent=None):
        super().__init__(parent)
        self.doc, self.planta, self.p, self.clave = doc, planta, None, None
        self.como = None
        self.setWindowTitle("RedAgua · Del plano y las cargas, todo")
        self.resize(980, 720)
        lay = QtWidgets.QVBoxLayout(self)
        fila = QtWidgets.QHBoxLayout()
        self.b_cargas = QtWidgets.QPushButton("Elegir la lista de cargas (Excel o CSV)…")
        self.b_cargas.clicked.connect(lambda *_: self.elegir())
        self.marca = QtWidgets.QComboBox()
        self.marca.addItems([med.SIN_ELEGIR] + list(med.fabricantes()))
        self.marca.currentIndexChanged.connect(lambda *_: self.cambia_marca())
        self.panel = QtWidgets.QComboBox()
        self.panel.addItems(med.paneles(med.SIN_ELEGIR))
        self.panel.currentIndexChanged.connect(lambda *_: self.revisar())
        fila.addWidget(self.b_cargas, 2)
        fila.addWidget(QtWidgets.QLabel("Fabricante"))
        fila.addWidget(self.marca, 1)
        fila.addWidget(QtWidgets.QLabel("Panel"))
        fila.addWidget(self.panel, 1)
        lay.addLayout(fila)
        fila = QtWidgets.QHBoxLayout()

        def num(txt, v, lo, hi, paso, dec=0):
            w = QtWidgets.QDoubleSpinBox()
            w.setRange(lo, hi)
            w.setDecimals(dec)
            w.setSingleStep(paso)
            w.setValue(v)
            w.setKeyboardTracking(False)                 # al acabar de escribir, no a cada tecla
            w.valueChanged.connect(lambda *_: self.revisar())
            fila.addWidget(QtWidgets.QLabel(txt))
            fila.addWidget(w)
            return w
        self.debajo = QtWidgets.QComboBox()
        self.debajo.addItems(list(calc.DEBAJO))
        fila.addWidget(QtWidgets.QLabel("Debajo de la vivienda"))
        fila.addWidget(self.debajo)
        self.td = num("Temperatura debajo °C", 20, -20, 30, 1)
        self.rais = num("Aislante m²K/W", 0.75, 0, 6, 0.05, 2)
        self.mortero = num("Mortero sobre el tubo mm", 45, 25, 95, 5)
        self.nc = num("Colectores (0: los que hagan falta)", 0, 0, 4, 1)
        lay.addLayout(fila)
        self.tabla = QtWidgets.QTableWidget(0, len(self.CAB))
        self.tabla.setHorizontalHeaderLabels(list(self.CAB))
        self.tabla.verticalHeader().hide()
        lay.addWidget(self.tabla, 3)
        self.texto = QtWidgets.QTextEdit()
        self.texto.setReadOnly(True)
        lay.addWidget(self.texto, 2)
        fila = QtWidgets.QHBoxLayout()
        b = QtWidgets.QPushButton("Revisar otra vez")
        b.clicked.connect(lambda *_: self.revisar())
        self.b_traza = QtWidgets.QPushButton("Trazar y calcular")
        self.b_traza.clicked.connect(lambda *_: self.trazar())
        fila.addWidget(b)
        fila.addWidget(self.b_traza)
        lay.addLayout(fila)
        self.salas, self.sueltas = preparar(planta)
        self.debajo.currentIndexChanged.connect(lambda *_: self.revisar())
        self.llenar()
        self.revisar()

    def elegir(self):
        """Pregunta el archivo de cargas y lo lee."""
        r, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Lista de cargas", "", "Cargas (*.xlsx *.csv *.txt)")
        if r:
            self.cargar(r)

    def cargar(self, ruta):
        """Lee las cargas y las casa con las salas."""
        try:
            self.salas, self.sueltas = preparar(self.planta, ruta)
            self.b_cargas.setText("Cargas: " + os.path.basename(ruta))
        except (tz.Duda, OSError, KeyError, ValueError) as e:
            self.sueltas = [str(e)]
        self.llenar()
        self.revisar()

    def cambia_marca(self):
        """Los paneles del fabricante elegido."""
        self.panel.blockSignals(True)
        self.panel.clear()
        self.panel.addItems(med.paneles(self.marca.currentText()))
        self.panel.blockSignals(False)
        self.revisar()

    def llenar(self):
        """Pone las salas en la tabla."""
        t = self.tabla
        t.setRowCount(len(self.salas))
        for i, s in enumerate(self.salas):
            for j, (v, marca) in enumerate(((bool(s.carga_W) and s.tipo not in auto.DE_PASO + auto.SIN_SUELO, True),
                                            (s.nombre or f"Sala {s.n}", False), (f"{s.area_m2:.1f}", False),
                                            (f"{s.carga_W:.0f}" if s.carga_W else "", False),
                                            (f"{s.t_interior:.0f}" if s.t_interior else "", False), (s.tipo in auto.MOJADOS, True), (f"{acabado(s):.2f}".replace(".", ","), False))):
                it = QtWidgets.QTableWidgetItem("" if marca else v)
                if marca:
                    it.setFlags(suelo.QtCore.Qt.ItemIsUserCheckable | suelo.QtCore.Qt.ItemIsEnabled)
                    it.setCheckState(suelo.QtCore.Qt.Checked if v else suelo.QtCore.Qt.Unchecked)
                t.setItem(i, j, it)
        t.resizeColumnsToContents()

    def leer_tabla(self):
        """Lo que ha corregido el técnico, a las salas."""
        si = suelo.QtCore.Qt.Checked
        for i, s in enumerate(self.salas):
            def txt(j, i=i):
                return self.tabla.item(i, j).text().strip()
            s.nombre = "" if txt(1) == f"Sala {s.n}" else txt(1)
            s.tipo = auto.arq.room_kind(s.nombre) if s.nombre else None
            s.carga_W, s.t_interior, s.r_acabado = (auto._numero(txt(j)) for j in (3, 4, 6))
            if self.tabla.item(i, 5).checkState() == si:
                s.tipo = "bano"
            elif s.tipo in auto.MOJADOS:
                s.tipo = "estar"
            s.lleva = self.tabla.item(i, 0).checkState() == si

    def revisar(self):
        """Propone de nuevo con lo que hay y enseña dudas y avisos."""
        self.leer_tabla()
        clave = (_panel(self.marca.currentText()), int(self.nc.value()), [(s.nombre, s.tipo, s.carga_W, s.t_interior, s.lleva) for s in self.salas])
        if clave != self.clave:                          # proponer cuesta unos segundos: solo si ha cambiado algo de lo que depende
            QtWidgets.QApplication.setOverrideCursor(suelo.QtCore.Qt.WaitCursor)
            try:
                self.p0 = auto.propon(self.salas, **clave[0], quiere={s.n: s.lleva for s in self.salas}, n_colectores=clave[1])
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
            self.clave = clave
        como = (self.clave, self.debajo.currentText(), self.td.value(), self.rais.value(), self.panel.currentText(), self.mortero.value(), [s.r_acabado for s in self.salas])
        if como != self.como:                            # también cuesta: los circuitos se trazan de verdad para saber lo que pierden
            QtWidgets.QApplication.setOverrideCursor(suelo.QtCore.Qt.WaitCursor)
            try:
                self.p1 = ajustar(self.p0, self.marca.currentText(), self.suelo_de(), self.panel.currentText()) if self.debajo.currentIndex() else self.p0
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
            self.como = como
        self.p = dataclasses.replace(self.p1, avisos=list(self.p1.avisos), dudas=list(self.p1.dudas))
        dudas = [d for d in self.sueltas if any(s.carga_W for s in self.salas) or "Cargas" not in d] + self.p.dudas
        if self.debajo.currentIndex() == 0:
            dudas.append("¿Qué hay debajo de la vivienda? De eso depende el aislante mínimo.")
        else:
            r = calc.aislante_min(self.debajo.currentText(), self.td.value())
            if self.rais.value() < r:
                self.p.avisos.append(f"El aislante tiene {self.rais.value():.2f} m²K/W y hacen falta {r:.2f}.".replace(".", ",", 2))
        cat = med.catalogo(self.marca.currentText(), self.panel.currentText(), self.rais.value()) or {}
        if cat.get("paneles"):
            self.p.avisos.append(cat.get("aviso_panel") or f"Panel: {cat['panel']['nombre']}" + (
                f", el más barato con {self.rais.value():.2f} m²K/W o más, contando su tubo.".replace(".", ",", 1) if self.panel.currentText() == med.MAS_BARATO else "."))
        if self.marca.currentText() == med.SIN_ELEGIR:
            self.p.avisos.append("Sin fabricante: saldrán los planos y el cálculo, pero no las referencias ni los rollos.")

        def lista(tit, xs, color):
            if not xs:
                return ""
            return f"<p><b style='color:{color}'>{tit}</b></p><ul>" + "".join(f"<li>{suelo_html(x)}</li>" for x in xs) + "</ul>"
        self.texto.setHtml((lista("Me falta saber", dudas, "#b3261e") or "<p><b>Lo tengo todo: puedo trazarlo.</b></p>")
                           + lista("Ten en cuenta", self.p.avisos, "#7a5b00"))
        self.b_traza.setEnabled(self.p.colector is not None and not dudas)

    def suelo_de(self) -> dict:
        """Lo contestado que vale para todas las salas."""
        return {"Debajo": self.debajo.currentText(), "TemperaturaDebajo": self.td.value(), "ResistenciaAislante": self.rais.value(),
                "Mortero": self.mortero.value()}

    def trazar(self):
        """Dibuja, calcula y ofrece la carpeta de entrega."""
        dibujar(self.doc, self.planta, self.p, self.marca.currentText(), self.suelo_de(), self.panel.currentText())
        vs = suelo_piezas.poner_al_dia(self.doc)
        self.accept()
        c = QtWidgets.QFileDialog.getExistingDirectory(Gui.getMainWindow(), "Carpeta para planos, mediciones e IFC (cancelar: solo dibujar)")
        if c:
            r = entregar(self.doc, c)
            av = [f"{x.nombre}: {a}" for v in vs for x in v.resultado.circuitos for a in x.avisos] + suelo_piezas.revision(vs)
            QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua", "Hecho:\n" + "\n".join(os.path.basename(x) for x in r)
                                              + ("\n\nRevisa:\n" + "\n".join(av) if av else ""))


def suelo_html(s: str) -> str:
    """Texto escapado para el cuadro (los nombres vienen del plano y de la lista)."""
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def start():
    """Botón «Del plano y las cargas, todo»."""
    doc = App.ActiveDocument
    planta = floors.work_floor(doc, what="suelo radiante") if doc and floors.floors(doc) else None
    if planta is None or not arq_tool.has_plan(planta):
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua", "Primero crea la planta y carga su plano en «Plantas y planos».")
        return
    Cuadro(doc, planta, Gui.getMainWindow()).exec()
