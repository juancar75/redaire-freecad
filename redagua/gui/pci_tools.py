# SPDX-License-Identifier: GPL-3.0-or-later
"""Botones del ambiente PCI, en el orden de trabajo: sector y BIE, mover una BIE, cuarto de bombas y tubería, depósito y bomba, y cálculo.

Cada uno dice en su panel qué toca pinchar y, al acabar, cuál es el siguiente. Nada se da por bueno en silencio: las salidas las confirma el
técnico, y lo que no se sabe del cuarto de bombas sale como PENDIENTE.
"""
from __future__ import annotations

import csv
import json
import math

import FreeCAD as App
import FreeCADGui as Gui
import Part

from redaire.core import arq
from redaire.gui import arq_tool, floors, objects
from redaire.gui.qt import QtCore, QtWidgets

from ..core import pci_comprobar as com
from ..core import pci_normas as N
from ..core import pci_red as R
from . import pci
from .suelo import _Clics, _Cmd, _tabla, de_tipo

V = App.Vector
COLOR = {N.NO_CUMPLE: "#b3261e", N.PENDIENTE: "#8a5a00", N.REVISAR: "#8a5a00", N.CUMPLE: "#1b6e2e", N.DATO: "#444444"}


def _dice(txt):
    QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAgua · PCI", txt)


def _numero(lay, txt, v, lo, hi, paso=1.0, dec=0):
    w = QtWidgets.QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(dec)
    w.setSingleStep(paso)
    w.setValue(v)
    lay.addRow(txt, w)
    return w


def _boton(lay, txt, hace):
    b = QtWidgets.QPushButton(txt)
    b.clicked.connect(lambda *_: hace())
    lay.addRow(b)
    return b


class _Marcas:
    """Dibujo provisional de una herramienta, que se quita al cerrar."""

    def __init__(self, doc):
        self.doc, self.nombre = doc, ""

    def pon(self, lineas, circulos, z):
        """Contornos cerrados y círculos [(punto, color)]."""
        self.quita()
        if not App.GuiUp:
            return
        o = self.doc.addObject("Part::Feature", "RedAgua_PciMarcas")
        o.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAgua", "Dibujo auxiliar")
        o.RedAirePlantilla = True
        caras = [Part.Face(Part.Wire(Part.makeCircle(400.0, V(x, y, z + 30)))) for (x, y), _ in circulos]
        o.Shape = Part.makeCompound([Part.makePolygon([V(x, y, z + 25) for x, y in [*q, q[0]]]) for q in lineas] + caras)
        o.ViewObject.LineColor, o.ViewObject.LineWidth = pci.VERDE, 4.0
        if caras:
            o.ViewObject.DiffuseColor = [c for _, c in circulos]
        self.nombre = o.Name

    def quita(self):
        """La borra, si está."""
        if self.nombre and self.doc.getObject(self.nombre) is not None:
            self.doc.removeObject(self.nombre)
        self.nombre = ""


# ------------------------------------------------------------------ 1. sector y BIE
class SectorTool(_Clics):
    """Pinchar dentro del sector, confirmar sus salidas y proponer las BIE."""
    TITULO = "Sector y BIE"
    SALIDA, NO = (0.10, 0.60, 0.25), (0.65, 0.65, 0.65)

    def campos(self):
        self.marcas, self.recintos, self.salidas, self.dudosas, self.zona, self.puertas = _Marcas(self.doc), [], [], [], "", []
        self.tipo = QtWidgets.QComboBox()
        self.tipo.addItems(pci.TIPOS)
        self.lay.addRow("Tipo", self.tipo)
        self.manguera = _numero(self.lay, "Manguera (m)", 20, 5, 30, 5)
        self.tipo.currentIndexChanged.connect(lambda i: self.manguera.setMaximum(N.BIE[45 if i else 25]["manguera_max"]))
        self.zonas = pci.zonas_incendio(self.doc, self.planta)
        self.cual = QtWidgets.QComboBox()
        self.cual.addItems([z[0] + ("" if z[2] else " (sin confirmar)") for z in self.zonas])
        self.cual.setVisible(bool(self.zonas))
        if self.zonas:
            self.lay.addRow("Sectores de incendio de la planta", self.cual)
            _boton(self.lay, "Usar este sector", self.usar_zona)
        _boton(self.lay, "Decir qué es cada capa del plano", self.capas)
        self.b_otro = _boton(self.lay, "No es este recinto: pinchar otra vez", self.otro)
        self.b_otro.setEnabled(False)
        self.b_mano = _boton(self.lay, "El plano no se cierra: marco yo las esquinas", self.a_mano)
        self.mano = False
        self.b_todas = _boton(self.lay, "Están todas las salidas: proponer las BIE", self.proponer)
        self.b_todas.setEnabled(False)

    def otro(self):
        """Olvida el contorno leído."""
        self.recintos, self.salidas, self.dudosas, self.puertas, self.zona = [], [], [], [], ""
        self.marcas.quita()
        self.b_todas.setEnabled(False)
        self.pide()

    def capas(self):
        """Reconocer las capas del plano, para que el sector se cierre."""
        arq_tool.run_recognize(self.doc)
        self.pide()

    def a_mano(self):
        """Empieza a marcar las esquinas del sector, o lo cierra si ya hay tres."""
        if not self.mano:
            self.mano, self.pts, self.recintos = True, [], []
            self.b_mano.setText("Cerrar el contorno")
            self.pide()
        elif len(self.pts) > 2:
            self.mano = False
            self.b_mano.setText("Marcar otra vez las esquinas")
            self.pon_recintos([{"contorno": [tuple(q) for q in self.pts], "huecos": []}])

    def pide(self):
        self.b_otro.setEnabled(bool(self.recintos))
        if self.mano:
            self.marcas.pon([self.pts] if len(self.pts) > 2 else [], [(p, self.SALIDA) for p in self.pts], self.z)
            self.di(f"Pincha las esquinas del sector, en orden. Llevas {len(self.pts)}. Para cerrarlo, pincha otra vez la primera o pulsa «Cerrar el contorno». Los cuartos y los pilares de "
                    "dentro no se descuentan: mira que las BIE no queden detrás de uno.")
            return
        if not self.recintos:
            self.di("Elige el tipo de BIE y la manguera. Después, pincha DENTRO del sector: saco su contorno del plano."
                    + (" O usa uno de los sectores de incendio que ya están hechos." if self.zonas else ""))
            return
        n = len(self.salidas)
        m2 = sum(arq.polygon_area(x["contorno"]) - sum(arq.polygon_area(h) for h in x["huecos"]) for x in self.recintos) / 1e6
        self.di(f"Sector de {m2:.0f} m². Salidas: {n} en verde" + (f" y {len(self.dudosas)} puertas más en gris" if self.dudosas else "") + ". Pincha una puerta gris si es salida, una verde si no lo "
                "es, o cualquier otro punto del borde para añadir una. Una puerta a un trastero o a un cuarto no es una salida del sector. Cuando estén, pulsa el botón.")
        self.b_todas.setEnabled(n > 0)
        self.marcas.pon([q for r in self.recintos for q in [r["contorno"], *r["huecos"]]], [(p, self.SALIDA) for p in self.salidas] + [(p, self.NO) for p in self.dudosas], self.z)

    def usar_zona(self):
        """El sector elegido de la lista."""
        rot, rs, ok, _ = self.zonas[self.cual.currentIndex()]
        self.pon_recintos([{"contorno": [tuple(p) for p in r["contorno"]], "huecos": [[tuple(p) for p in h] for h in r["huecos"]]} for r in rs], rot)
        if not ok:
            self.di(f"OJO: «{rot}» está sin confirmar o tiene dudas en «Sectores de incendio».\n" + self.paso.text())

    def pon_recintos(self, recintos, zona=""):
        """Guarda el contorno y busca sus puertas."""
        self.recintos, self.zona = recintos, zona
        try:
            # todas quedan en gris: que una puerta sea salida del sector lo dice el técnico
            self.dudosas, self.puertas = pci.puertas_de(recintos, pci.puertas_plano(self.planta))
        except (OSError, ValueError) as e:
            App.Console.PrintWarning(f"RedAgua: no se han podido leer las puertas ({e})\n")
        self.salidas = []
        self.pide()

    def clic(self, p):
        if self.mano:
            if len(self.pts) > 2 and math.dist(p, self.pts[0]) < 600.0:
                self.a_mano()
                return
            self.pts.append(p)
            self.pide()
            return
        if not self.recintos:
            if not arq_tool.has_plan(self.planta):
                self.di("Esta planta no tiene plano: carga su DXF, DWG o PDF en «Plantas y planos».")
                return
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)          # en un plano grande tarda unos segundos
            try:
                reg, como = arq_tool.region_at(self.planta, *p)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
            if reg is None:
                self.di(f"Ahí no hay un recinto cerrado en el plano ({como}). Pincha en otro sitio, di qué capa son los muros con «Decir qué es cada capa del plano», o marca tú las esquinas.")
                return
            self.pon_recintos([{"contorno": [tuple(q) for q in reg.outline], "huecos": [[tuple(q) for q in h] for h in reg.holes]}])
            return
        for de, a in ((self.salidas, self.dudosas), (self.dudosas, self.salidas)):
            x = min(de, key=lambda q: math.dist(p, q), default=None)
            if x is not None and math.dist(p, x) < 900.0:
                de.remove(x)
                a.append(x)
                self.pide()
                return
        if min(pci._al_contorno(p, q) for r in self.recintos for q in [r["contorno"], *r["huecos"]]) > 1500.0:
            self.di("Ese punto no está en el borde del sector. Pincha la puerta o el hueco por el que se sale.")
            return
        self.salidas.append(p)
        self.pide()

    def proponer(self):
        """Crea el sector y sus BIE."""
        if not self.salidas:
            return
        rs, sal, pu, zona, mm, man = self.recintos, self.salidas, self.puertas, self.zona, 45 if self.tipo.currentIndex() else 25, self.manguera.value()
        self.cerrar()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        objects.begin(self.doc, "Sector y BIE")
        try:
            try:
                plazas = pci.plazas_de(self.planta)
            except (OSError, ValueError):
                plazas = []
            s = pci.crear_sector(self.doc, self.planta, rs, sal, pu, plazas, zona, f"BIE de {zona}" if zona else "")
            try:
                n = pci.completar(s, mm, man)
                txt = f"Propongo {len(n)} BIE en {self.planta.Label}."
            except N.Duda as e:
                txt = str(e)
            self.doc.recompute()
        finally:
            objects.end(self.doc)
            QtWidgets.QApplication.restoreOverrideCursor()
        mal = [c for c in s.Comprobaciones if N.NO_CUMPLE in c or N.PENDIENTE in c or N.REVISAR in c]
        _dice(txt + "\n\n" + ("Revisa:\n" + "\n".join("• " + c for c in mal) + "\n\nLo que queda sin cubrir está en rojo." if mal else "Cada salida tiene una BIE a 5 m o menos, y se cubre todo el sector.")
              + "\n\nMuévelas si ahí hay algo que el plano no dice: «Poner o mover una BIE».\n" + pci.siguiente(self.doc))

    def cerrar(self):
        self.marcas.quita()
        super().cerrar()


# ------------------------------------------------------------------ 2. mover
class BieTool(_Clics):
    """Un clic en una BIE y otro en su nuevo sitio; o un clic en una pared, para añadir otra."""
    TITULO = "Poner o mover una BIE"

    def campos(self):
        self.bie, self.pie = None, None
        self.b_quita = _boton(self.lay, "Quitar esta BIE", self.quitar)
        self.b_quita.setEnabled(False)

    def pide(self):
        self.b_quita.setEnabled(self.bie is not None)
        self.di(f"{self.bie.Codigo}: pincha la pared o el pilar donde la quieres, o quítala con el botón." if self.bie else
                "Pincha una BIE para moverla o quitarla. Si pinchas una pared sin BIE, pongo una nueva.")

    def _mal(self, secs):
        """Lo que falla en los sectores tocados."""
        m = [c for s in secs for c in s.Comprobaciones if N.NO_CUMPLE in c]
        return " Todo cubierto." if not m else " OJO: " + "; ".join(m)

    def clic(self, p):
        suyas = [b for b in de_tipo(self.doc, pci.Bie) if abs(b.Posicion.z - self.z) < 500]
        if self.bie is None:
            b = min(suyas, key=lambda b: math.dist(p, pci.delante(b)), default=None)
            if b is not None and math.dist(p, pci.delante(b)) < 900.0:
                self.bie = b
                self.pide()
                return
        if self.pie is not None:
            x, self.pie = pci.sitio_libre(self.pie, p), None
            if x is None:
                self.pide()
                return
            suelta = True
        else:
            x, suelta = pci.sitio_cercano(self.doc, self.planta, p), False
        if x is None:
            s = pci.sector_en(self.doc, self.planta, p)
            if s is None:
                self.di("Ese punto no está en ningún sector con BIE. Pincha una pared o un pilar del sector.")
                return
            self.pie = (s, p)
            self.di("Aquí el plano no me da ninguna pared. Si la hay, la pongo justo en ese punto: pincha ahora hacia dónde mira la BIE. Si te has equivocado, pincha otra vez en el mismo sitio.")
            return
        q, n, s = x
        objects.begin(self.doc, "Mover BIE" if self.bie else "Poner BIE")
        if self.bie:
            b = self.bie
            b.Posicion, b.Sentido = V(*q, self.z), V(*n, 0)
        else:
            m = suyas[0] if suyas else None
            b = pci.crear_bie(self.doc, self.planta, q, n, pci.tipo(m) if m else 25, m.Manguera if m else 20.0)
        for o in de_tipo(self.doc, pci.Sector):                          # del sector en el que queda, y solo de ese
            bs = [y for y in o.Bies if y is not b] + ([b] if o is s else [])
            if bs != list(o.Bies):
                o.Bies = bs
        pci.enganchar(self.doc)
        self.doc.recompute()
        objects.end(self.doc)
        self.bie = None
        self.pide()
        self.di(f"{b.Codigo} puesta.{self._mal([s])}" + (" Ese muro no cuenta al medir lo que cubre la manguera: compruébalo." if suelta else "") + "\n" + self.paso.text())

    def quitar(self):
        """Borra la BIE elegida."""
        b, self.bie, self.pie = self.bie, None, None
        secs = [s for s in de_tipo(self.doc, pci.Sector) if b in s.Bies]
        objects.begin(self.doc, "Quitar BIE")
        for s in secs:
            s.Bies = [x for x in s.Bies if x is not b]
        pci.enganchar(self.doc)
        self.doc.removeObject(b.Name)
        self.doc.recompute()
        objects.end(self.doc)
        self.pide()
        self.di(f"Quitada.{self._mal(secs)}\n" + self.paso.text())


# ------------------------------------------------------------------ 3. grupo y tubería
class RedTool(_Clics):
    """Un clic en el cuarto de bombas y los que hagan falta por donde sube o baja la tubería."""
    TITULO = "Cuarto de bombas y tubería"

    def campos(self):
        self.marcas = _Marcas(self.doc)
        plantas = {floors.floor_for_z(self.doc, b.Posicion.z + 1.0).Label for b in de_tipo(self.doc, pci.Bie)}
        self.varias = plantas - {self.planta.Label}
        g = next(iter(de_tipo(self.doc, pci.Grupo)), None)
        self.modelo = QtWidgets.QComboBox()
        self.modelo.addItems([pci.AUTO] + [pci.nombre(x) for x in N.grupos()])
        self.modelo.setCurrentText(g.Modelo if g is not None and g.Modelo != pci.A_MANO else pci.AUTO)
        self.lay.addRow("Bomba principal", self.modelo)
        h = floors.altura_libre(self.planta)
        self.altura = _numero(self.lay, "Altura del tubo (mm; 0: 150 mm bajo el techo)", 0 if h > 0 else 2700, 0, 8000, 50)
        self.ramal, self.principal = (_numero(self.lay, t, N.DEFAULTS[k], 25, 150, 1) for t, k in (("Tubo de una sola BIE (DN)", "dn_ramal"), ("Tubo común, como mínimo (DN)", "dn_principal")))
        self.b_traza = _boton(self.lay, "Trazar la tubería", self.trazar)
        self.b_traza.setEnabled(False)

    def pide(self):
        if not self.pts:
            self.di(f"Pincha en {self.planta.Label} el cuarto de bombas: el punto del que sale la tubería. Si está en otra planta, cierra, cambia de planta y vuelve.")
            return
        k = len(self.pts) - 1
        self.b_traza.setEnabled(k > 0 or not self.varias)
        if not self.varias:
            self.di("Todas las BIE están en esta planta. Pulsa «Trazar la tubería».")
        else:
            self.di(f"También hay BIE en {', '.join(sorted(self.varias))}. Pincha por dónde {'sube o baja' if not k else 'más sube o baja'} la tubería: un hueco, un patinillo o una esquina que esté "
                    "libre en todas las plantas." + (f" Llevas {k}; cuando estén, pulsa el botón." if k else ""))
        self.marcas.pon([], [(self.pts[0], pci.ROJO)] + [(p, SectorTool.SALIDA) for p in self.pts[1:]], self.z)

    def clic(self, p):
        if self.pts and not self.varias:
            self.pts = []                        # otro clic: cambia el sitio del cuarto
        self.pts.append(p)
        self.pide()

    def trazar(self):
        """Crea o cambia el grupo y la red."""
        g0, subidas = self.pts[0], self.pts[1:]
        modelo, alto, dr, dp = self.modelo.currentText(), self.altura.value(), int(self.ramal.value()), int(self.principal.value())
        mal = [f"DN{d}" for d in (dr, dp) if d not in N.EN10255_M]
        if mal:
            self.di(f"No hay tubo {' ni '.join(mal)}. Medidas: " + ", ".join(f"DN{d}" for d in N.EN10255_M) + ".")
            return
        self.cerrar()
        objects.begin(self.doc, "Tubería de las BIE")
        try:
            g = pci.crear_grupo(self.doc, self.planta, g0)
            g.Modelo = modelo
            r = pci.crear_red(self.doc, g, subidas)
            r.AlturaTubo, r.DNRamal, r.DNPrincipal = alto, dr, dp
            self.doc.recompute()
        finally:
            objects.end(self.doc)
        m = sum(x.largo for x in pci.red_de(r).tramos) if r.Trazado else 0
        _dice((f"Trazados {m:.0f} m de tubería.\n\n" if m else "") + ("Mira esto:\n" + "\n".join("• " + a for a in r.Avisos) + "\n\n" if r.Avisos else "")
              + ("Para que pase por otro sitio, añade puntos con «Por dónde pasa la tubería».\n" if m else "") + pci.siguiente(self.doc))

    def cerrar(self):
        self.marcas.quita()
        super().cerrar()


class PasoTool(_Clics):
    """Puntos por los que tiene que pasar la tubería en esta planta."""
    TITULO = "Por dónde pasa la tubería"

    def campos(self):
        self.red = next(iter(de_tipo(self.doc, pci.Tuberia)), None)
        _boton(self.lay, "Quitar los puntos de esta planta", self.quitar)

    def _mia(self, p):
        return abs(p.z - self.z) < 500

    def pide(self):
        k = sum(self._mia(p) for p in self.red.Pasos)
        self.di(f"Pincha por dónde quieres que pase el tubo común, en orden desde las bombas. En {self.planta.Label} hay {k} puntos." + ("\n" + "\n".join(self.red.Avisos) if self.red.Avisos else ""))

    def _pon(self, ps):
        objects.begin(self.doc, "Paso de la tubería")
        self.red.Pasos = ps
        self.doc.recompute()
        objects.end(self.doc)
        self.pide()

    def clic(self, p):
        self._pon(list(self.red.Pasos) + [V(*p, self.z)])

    def quitar(self):
        """Los de esta planta; los de las demás se quedan."""
        self._pon([p for p in self.red.Pasos if not self._mia(p)])


# ------------------------------------------------------------------ 4. datos del cuarto
class Datos(QtWidgets.QDialog):
    """Bomba, depósito y aspiración. Lo que se deja en blanco queda PENDIENTE."""

    def __init__(self, grupo, parent=None):
        super().__init__(parent)
        self.g = grupo
        self.setWindowTitle("RedAgua · Depósito, aspiración y bomba")
        self.resize(760, 780)
        lay = QtWidgets.QVBoxLayout(self)
        t = QtWidgets.QLabel("Escribe lo que sepas. Lo que dejes en blanco sale como PENDIENTE en el cálculo: no se supone nada.")
        t.setWordWrap(True)
        lay.addWidget(t)
        caja, dentro = QtWidgets.QScrollArea(), QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(dentro)
        caja.setWidgetResizable(True)
        caja.setWidget(dentro)
        lay.addWidget(caja)
        self.modelo = QtWidgets.QComboBox()
        self.modelo.addItems([pci.AUTO] + [pci.nombre(x) for x in N.grupos()] + [pci.A_MANO])
        self.modelo.setCurrentText(grupo.Modelo)
        form.addRow("Bomba principal", self.modelo)
        self.curva = QtWidgets.QPlainTextEdit("\n".join(grupo.Curva))
        self.curva.setPlaceholderText("Caudal en m³/h ; altura en m, un punto por línea:\n0 ; 73,5\n12 ; 65\n24 ; 42")
        self.curva.setMaximumHeight(110)
        form.addRow("Curva de la ficha", self.curva)
        self.qn = QtWidgets.QLineEdit(self._txt(grupo.CaudalNominal or None))
        form.addRow("Caudal nominal de esa bomba (m³/h)", self.qn)
        self.modelo.currentTextChanged.connect(lambda *_: self._a_mano())
        self.w, d = {}, pci.datos_de(grupo)
        for clave, rot, tipo, _, ayuda in N.CAMPOS:
            if tipo == "sino":
                w = QtWidgets.QComboBox()
                w.addItems(["No lo sé todavía", "Sí", "No"])
                w.setCurrentIndex({None: 0, True: 1, False: 2}[d[clave]])
            else:
                w = QtWidgets.QLineEdit(self._txt(d[clave]))
                w.setPlaceholderText("No lo sé todavía")
            w.setToolTip(ayuda)
            self.w[clave] = w
            form.addRow(rot, w)
            if ayuda:
                n = QtWidgets.QLabel(f"<small>{ayuda}</small>")
                n.setWordWrap(True)
                form.addRow("", n)
        self.mal = QtWidgets.QLabel()
        self.mal.setWordWrap(True)
        self.mal.setStyleSheet("color: #b3261e")
        lay.addWidget(self.mal)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.guardar)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._a_mano()

    def _a_mano(self):
        for w in (self.curva, self.qn):
            w.setEnabled(self.modelo.currentText() == pci.A_MANO)

    @staticmethod
    def _txt(v) -> str:
        return "" if v is None else f"{v:g}".replace(".", ",")

    def leer(self) -> dict:
        """Los datos escritos; lanza Duda si alguno no es un número."""
        out = {}
        for clave, rot, tipo, _, _ in N.CAMPOS:
            w = self.w[clave]
            if tipo == "sino":
                out[clave] = (None, True, False)[w.currentIndex()]
                continue
            t = w.text().strip().replace(",", ".")
            try:
                v = float(t) if t else None
                if v is not None and (not math.isfinite(v) or v < 0 or (tipo == "ent" and v != int(v))):
                    raise ValueError
            except ValueError:
                raise N.Duda(f"«{rot}»: «{w.text()}» no vale. Escribe un número{' entero' if tipo == 'ent' else ''}.") from None
            out[clave] = int(v) if v is not None and tipo == "ent" else v
        for k in ("C", "simultaneas"):
            if not out[k]:
                raise N.Duda(f"Sin «{N.ROTULO[k]}» no hay cálculo.")
        for k in ("toma_dn", "asp_dn", "impulsion_dn"):
            if out[k] is not None:
                N.interior_mm(out[k])
        return out

    def guardar(self):
        """Valida y guarda en el grupo."""
        ant = self.g.Modelo, list(self.g.Curva), self.g.CaudalNominal
        try:
            d = self.leer()
            a_mano = self.modelo.currentText() == pci.A_MANO
            q = self.qn.text().strip().replace(",", ".")
            try:
                q = float(q) if q else 0.0
            except ValueError:
                raise N.Duda("El caudal nominal tiene que ser un número.") from None
            self.g.Modelo, self.g.Curva, self.g.CaudalNominal = self.modelo.currentText(), self.curva.toPlainText().splitlines(), q
            if a_mano:
                pci.curva_de(self.g)
        except N.Duda as e:
            self.g.Modelo, self.g.Curva, self.g.CaudalNominal = ant
            self.mal.setText(str(e))
            return
        self.g.Datos = json.dumps(d)
        for r in de_tipo(self.g.Document, pci.Tuberia):
            r.Estado = "Ha cambiado: hay que calcular otra vez"
        self.accept()


# ------------------------------------------------------------------ 5. cálculo
class Ventana(QtWidgets.QDialog):
    """Resultado: qué cumple, qué cambiar, BIE por BIE, tramo por tramo y bombas probadas."""

    def __init__(self, k, parent=None):
        super().__init__(parent)
        self.k = k
        self.setWindowTitle("RedAgua · Cálculo de la red de BIE")
        self.resize(1560, 800)
        lay = QtWidgets.QVBoxLayout(self)
        n = len(k.r.bajo) if k.r else 0
        t = QtWidgets.QLabel(f"<h3 style='color:{COLOR[k.veredicto]}'>{k.veredicto}</h3>" + (
            f"<p>Bomba: <b>{k.modelo}</b>. {len(k.red.bies)} BIE, {n} combinaciones calculadas con EPANET 2.2. La peor: {' y '.join(k.r.peor.abiertas)}.<br>Curva: {k.fuente}.</p>"
            if k.r else "<p>Ninguna bomba del catálogo cumple con esta tubería.</p>")
            + ("<p><b>Qué puedes cambiar</b> (ya comprobado):</p><ul>" + "".join(f"<li>{c}</li>" for c in k.cambios) + "</ul>" if k.cambios else ""))
        t.setWordWrap(True)
        lay.addWidget(t)
        hojas = QtWidgets.QTabWidget()
        lay.addWidget(hojas)
        self.tablas = self._tablas(k)
        for nom, cab, filas in self.tablas:
            w = _tabla(cab, filas)
            for i, f in enumerate(filas):
                for j, v in enumerate(f):
                    if v in COLOR and v != N.DATO:
                        from redaire.gui.qt import QtGui
                        w.item(i, j).setForeground(QtGui.QBrush(QtGui.QColor(COLOR[v])))
            hojas.addTab(w, nom)
        fila = QtWidgets.QHBoxLayout()
        for txt, hace in (("Guardar las tablas (CSV)…", self.guardar_csv), ("Guardar el archivo de EPANET…", self.guardar_inp)):
            b = QtWidgets.QPushButton(txt)
            b.clicked.connect(lambda *_, h=hace: h())
            b.setEnabled(k.r is not None)
            fila.addWidget(b)
        lay.addLayout(fila)

    @staticmethod
    def _tablas(k) -> list:
        out = [("Comprobaciones", com.CABECERA, [c.fila() for c in k.lineas] + [(f"{s}", *c.fila()[1:]) for s, c in k.colocacion])]
        if k.r:
            out += [("BIE", R.CAB_BIES, R.filas_bies(k.r)), ("Tramos, en el caso peor", R.CAB_TRAMOS, R.filas_tramos(k.red, k.r.peor, k.datos["C"]))]
        if k.probados:
            out.append(("Bombas probadas", ("Bomba", "Resultado"), list(k.probados.items())))
        if k.obj.Avisos:
            out.append(("Recorrido", ("Mira esto",), [(a,) for a in k.obj.Avisos]))
        return out

    def guardar_csv(self):
        """Todas las tablas, una detrás de otra."""
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar tablas", "calculo_bie.csv", "*.csv")
        if ruta:
            escribe_csv(self.k, ruta)

    def guardar_inp(self):
        """El caso peor, para abrirlo con EPANET."""
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar archivo de EPANET", "red_bie.inp", "*.inp")
        if ruta:
            with open(ruta, "w", encoding="latin-1", errors="replace") as fh:
                fh.write(self.k.r.inp)


def escribe_csv(k, ruta: str) -> None:
    """Tablas del cálculo en un CSV para Excel."""
    with open(ruta, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["Red de BIE", k.veredicto, k.modelo, k.fuente])
        for nom, cab, filas in Ventana._tablas(k):
            w.writerows([[], [nom], cab, *filas])


def calcular():
    """Calcula y enseña la ventana."""
    doc = App.ActiveDocument
    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
    try:
        doc.recompute()
        objects.begin(doc, "Calcular la red de BIE")
        try:
            k = pci.calcular(doc)
        finally:
            objects.end(doc)
    except (N.Duda, RuntimeError) as e:
        QtWidgets.QApplication.restoreOverrideCursor()
        _dice(str(e))
        return
    QtWidgets.QApplication.restoreOverrideCursor()
    Ventana(k, Gui.getMainWindow()).exec()


# ------------------------------------------------------------------ botones
def _abre(cls, falta=None):
    """Abre una herramienta en la planta de trabajo; ``falta(doc)``: lo que impide usarla."""
    doc = App.ActiveDocument
    if doc is None or not floors.floors(doc):
        _dice("Primero crea las plantas y carga sus planos en «Plantas y planos».")
        return None
    txt = falta(doc) if falta else ""
    if txt:
        _dice(txt)
        return None
    f = floors.work_floor(doc, what="BIE")
    return cls(doc, f) if f is not None else None


def _sin_sector(doc):
    return "" if de_tipo(doc, pci.Sector) else "Primero marca un sector con «Sector y BIE»."


def _sin_bie(doc):
    return "" if de_tipo(doc, pci.Bie) else "Primero coloca las BIE con «Sector y BIE»."


def _sin_red(doc):
    return "" if de_tipo(doc, pci.Tuberia) else "Primero traza la tubería con «Cuarto de bombas y tubería»."


def _datos():
    doc = App.ActiveDocument
    g = next(iter(de_tipo(doc, pci.Grupo)), None)
    if g is None:
        _dice("Primero di dónde está el cuarto de bombas con «Cuarto de bombas y tubería».")
        return
    objects.begin(doc, "Datos del cuarto de bombas")
    try:
        Datos(g, Gui.getMainWindow()).exec()
    finally:
        objects.end(doc)


def _calcular():
    doc = App.ActiveDocument
    txt = (_sin_bie(doc) or _sin_red(doc)) if doc else "Primero coloca las BIE con «Sector y BIE»."
    _dice(txt) if txt else calcular()


def register() -> list:
    """Registra los botones del PCI, en el orden de trabajo."""
    cmds = {
        "RedAgua_PciSector": _Cmd("RedAgua_PciSector", "Sector y BIE", "Pincha dentro del sector y confirma sus salidas: propone las BIE y pinta en rojo lo que queda sin cubrir",
                                  lambda: _abre(SectorTool)),
        "RedAgua_Bie": _Cmd("RedAgua_Bie", "Poner o mover una BIE", "Pincha una BIE y su nuevo sitio, o una pared para añadir otra: lo que cubre se rehace al momento",
                            lambda: _abre(BieTool, _sin_sector)),
        "RedAgua_PciRed": _Cmd("RedAgua_PciRed", "Cuarto de bombas y tubería", "Pincha el cuarto de bombas y por dónde cambia de planta: traza la tubería hasta cada BIE y avisa si choca con los conductos",
                               lambda: _abre(RedTool, _sin_bie)),
        "RedAgua_PciPaso": _Cmd("RedAgua_PciPaso", "Por dónde pasa la tubería", "Pincha los puntos por los que quieres que pase el tubo común",
                                lambda: _abre(PasoTool, _sin_red)),
        "RedAgua_PciGrupo": _Cmd("RedAgua_PciGrupo", "Depósito, aspiración y bomba", "Los datos del cuarto de bombas y la bomba, del catálogo o con la curva de su ficha", _datos),
        "RedAgua_PciCalcular": _Cmd("RedAgua_PciCalcular", "Calcular la red de BIE", "Todas las parejas de BIE con EPANET: presiones, depósito, aspiración y bomba, y qué cambiar si algo falla", _calcular)}
    for k, c in cmds.items():
        Gui.addCommand(k, c)
    return list(cmds)


__all__ = ["register", "SectorTool", "BieTool", "RedTool", "PasoTool", "Datos", "Ventana", "escribe_csv"]
