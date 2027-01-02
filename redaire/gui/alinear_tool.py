# SPDX-License-Identifier: GPL-3.0-or-later
"""Alinear solas las plantas de un edificio (``core/alinear.py``), con el sí del técnico.

Lee el plano de cada planta, busca lo que se repite en vertical (pilares y, para comprobar, ascensores, escaleras y
patinillos) y propone cómo cuadrar cada planta con la de referencia. El cuadro enseña las dos plantas superpuestas, el
error en milímetros y las demás colocaciones posibles. Solo vienen marcadas las claras; en las dudosas el técnico elige
una o marca el mismo punto en los dos planos. Nada se mueve hasta que acepta (un solo Ctrl+Z).

Las plantas y sus planos son comunes, así que sirve igual desde RedAire y desde RedAgua (panel «Plantas»).
"""
from __future__ import annotations

import os

import FreeCAD as App

from ..core import alinear as al
from . import objects

CMD = "RedAire_AlignFloors"
PROP = "Alineada"
TITULO = "RedIFC · Alinear las plantas"
GRIS, COLOR, NUCLEO = "#8a8a8a", "#d9480f", "#1c7ed6"
MAX_LINEAS = 6000            # líneas por plano que se enseñan en la superposición (solo dibujo)
ESTADOS = {"referencia": "Referencia", "igual": "Ya cuadra", "clara": "Clara", "dudosa": "Dudosa", "sin_datos": "Sin datos"}

_RASGOS = {}                 # (ruta, fecha, unidades, opciones, capas) → Rasgos


# ------------------------------------------------------------------ datos de cada planta
def con_plano(doc):
    """Plantas con su plano a mano (de abajo arriba)."""
    from . import arq_tool, floors as fl
    return [f for f in fl.floors(doc) if arq_tool.has_plan(f) and fl.template_of(f) is not None]


def rasgos_de(floor) -> al.Rasgos:
    """Pilares, huecos y muros del plano de la planta (se lee una vez). ValueError u OSError si no se puede leer."""
    from . import arq_tool
    key = (floor.ArchivoDXF, os.path.getmtime(floor.ArchivoDXF), floor.Unidades, getattr(floor, "OpcionesPlano", ""),
           getattr(floor, arq_tool.PROP, ""))
    if key not in _RASGOS:
        d = arq_tool.drawing(floor)
        roles, _ = arq_tool.roles_of(floor, d)
        if len(_RASGOS) > 40:
            _RASGOS.clear()
        _RASGOS[key] = al.rasgos(d, roles)
    return _RASGOS[key]


def actual(floor) -> al.Colocacion:
    """Cómo está puesto ahora el plano de la planta."""
    from . import floors as fl
    from ..core import dxf
    kw = fl.placement_args(floor)
    x, y = dxf.place_point((0.0, 0.0), **kw)
    return al.Colocacion(kw["scale"], kw["angle_deg"], x, y)


def dibujado_en(floor) -> int:
    """Cuántas cosas hay ya dibujadas en la planta: no se mueven con el plano."""
    from . import floors as fl
    doc = floor.Document
    planos = {t.Name for t in (fl.template_of(f) for f in fl.floors(doc)) if t is not None}
    n = 0
    for o in doc.Objects:
        if o.Name in planos or fl.is_floor(o) or getattr(o, "RedAireMarca", False) \
                or getattr(o, "OrigenIFC", ""):           # lo del IFC sí va con su plano
            continue
        try:
            sh = getattr(o, "Shape", None)
            if sh is None or not sh.Vertexes:
                continue
            f = fl.floor_for_z(doc, min(v.Point.z for v in sh.Vertexes))
        except Exception:
            continue
        n += f is floor
    return n


def aplica(floor, c: al.Colocacion, con: str) -> None:
    """Coloca el plano de la planta con ``c`` y lo deja apuntado en la planta (``Alineada``)."""
    from . import floors as fl
    fl.ensure_props(floor)
    r = rasgos_de(floor)
    # el origen, en un pilar del plano: lo que se ve en el panel tiene sentido
    p = r.pilares[0] if r.pilares else al.Punto(0.0, 0.0)
    floor.Escala, floor.Giro = c.escala, c.giro % 360.0
    floor.OrigenX, floor.OrigenY = p.x, p.y
    floor.DesplazamientoX, floor.DesplazamientoY = c.aplica((p.x, p.y))
    fl.reload(floor)
    apunta(floor, con, c)


def apunta(floor, con: str, c: al.Colocacion = None) -> None:
    if not hasattr(floor, PROP):
        floor.addProperty("App::PropertyString", PROP, "RedAire", "Con qué planta se alineó su plano y cómo casa")
    setattr(floor, PROP, f"con {con}: {al.frase(c)}" if c is not None else "es la referencia")


# ------------------------------------------------------------------ dibujo de la superposición
def _lienzo():
    """QGraphicsView con zoom de rueda, arrastre y aviso del clic (se crea aquí para no cargar Qt al importar)."""
    from .qt import QtCore, QtGui, QtWidgets

    class Lienzo(QtWidgets.QGraphicsView):
        def __init__(self, al_clic):
            super().__init__()
            self.escena = QtWidgets.QGraphicsScene(self)     # la vista no se queda con ella: hay que guardarla
            self.setScene(self.escena)
            self.al_clic = al_clic
            self.scale(1, -1)                            # Y hacia arriba, como el plano
            self.setBackgroundBrush(QtGui.QColor("white"))
            self.setDragMode(QtWidgets.QGraphicsView.ScrollHandDrag)
            self.setTransformationAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)
            self.setMinimumSize(520, 320)

        def wheelEvent(self, e):
            k = 1.25 if e.angleDelta().y() > 0 else 0.8
            self.scale(k, k)

        def marcando(self, si):
            self.setDragMode(QtWidgets.QGraphicsView.NoDrag if si else QtWidgets.QGraphicsView.ScrollHandDrag)
            self.viewport().setCursor(QtCore.Qt.CrossCursor if si else QtCore.Qt.ArrowCursor)

        def mousePressEvent(self, e):
            if self.dragMode() == QtWidgets.QGraphicsView.NoDrag and e.button() == QtCore.Qt.LeftButton:
                p = e.position().toPoint() if hasattr(e, "position") else e.pos()
                q = self.mapToScene(p)
                self.al_clic(q.x(), q.y(), 12.0 / max(abs(self.transform().m11()), 1e-9))
                return
            super().mousePressEvent(e)
    return Lienzo


def _trazo(pls):
    from .qt import QtGui
    path = QtGui.QPainterPath()
    k = max(1, len(pls) // MAX_LINEAS)
    for pl in pls[::k]:
        path.moveTo(*pl[0])
        for p in pl[1:]:
            path.lineTo(*p)
    return path


def _cajas(cajas):
    from .qt import QtGui
    path = QtGui.QPainterPath()
    for a, b, c, d in cajas:
        path.addRect(a, b, c - a, d - b)
    return path


# ------------------------------------------------------------------ cuadro
class AlinearDialog:
    """Tabla de plantas, superposición con la de referencia y elección de colocación."""

    COLS = ("Mover", "Planta", "Resultado", "Se mueve", "Colocación")

    def __init__(self, doc, plantas, parent=None):
        from .qt import QtCore, QtWidgets
        from .whatsthis import add_help
        from . import floors as fl
        self.doc, self.plantas = doc, plantas
        self.rasgos = [rasgos_de(f) for f in plantas]
        self.actuales = [actual(f) for f in plantas]
        self.dibujado = [dibujado_en(f) for f in plantas]
        self.eleccion = []                               # opción elegida de cada planta
        self.marca = None                                # primer clic de «marcar un punto»
        self.marcando = False
        self.dlg = d = QtWidgets.QDialog(parent)
        d.setWindowTitle(TITULO)
        lay = QtWidgets.QVBoxLayout(d)
        lay.addWidget(fl._info(
            "He buscado lo que se repite en vertical: pilares y, para comprobar, ascensores, escaleras y patinillos. En "
            "gris, la planta de referencia; en naranja, la que eliges en la tabla; en azul, los huecos reconocidos. Mira que "
            "casen y acepta: solo se mueven las marcadas. En las dudosas, elige la colocación o marca un punto."))
        fila = QtWidgets.QHBoxLayout()
        fila.addWidget(QtWidgets.QLabel("Planta de referencia (no se mueve):"))
        self.ref = QtWidgets.QComboBox()
        self.ref.addItems([f.Label for f in plantas])
        fila.addWidget(self.ref, 1)
        lay.addLayout(fila)
        self.tabla = QtWidgets.QTableWidget(len(plantas), len(self.COLS))
        self.tabla.setHorizontalHeaderLabels(list(self.COLS))
        self.tabla.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.tabla.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tabla.setMaximumHeight(60 + 32 * min(len(plantas), 6))
        lay.addWidget(self.tabla)
        self.texto = QtWidgets.QLabel("")
        self.texto.setWordWrap(True)
        lay.addWidget(self.texto)
        self.lienzo = _lienzo()(self.clic)
        lay.addWidget(self.lienzo, 1)
        fila = QtWidgets.QHBoxLayout()
        self.b_punto = QtWidgets.QPushButton("Marcar el mismo punto en los dos planos")
        self.b_punto.setToolTip("Dos clics: una esquina o un pilar de la planta de referencia (gris) y el mismo en la otra "
                                "(naranja). Se engancha al pilar o a la esquina más cercana.")
        self.b_punto.clicked.connect(self.empieza_punto)
        self.b_todo = QtWidgets.QPushButton("Ver todo")
        self.b_todo.clicked.connect(self.encuadra)
        for b in (self.b_punto, self.b_todo):
            b.setAutoDefault(False)
            fila.addWidget(b)
        fila.addStretch(1)
        lay.addLayout(fila)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        self.ok = bb.button(QtWidgets.QDialogButtonBox.Ok)
        add_help(bb, CMD)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        d.resize(860, 760)
        self._qt = QtCore
        base = al.elige_base(self.rasgos, [i for i, n in enumerate(self.dibujado) if n])
        self.ref.setCurrentIndex(base)
        self.ref.currentIndexChanged.connect(lambda *_: self.calcula())
        self.tabla.currentCellChanged.connect(lambda *_: self.pinta())
        self.tabla.itemChanged.connect(lambda *_: self._cuenta())
        self.calcula()

    # ------------------------------------------------------------ cálculo y tabla
    @property
    def base(self) -> int:
        return self.ref.currentIndex()

    def calcula(self):
        """Propuestas de todas las plantas con la referencia elegida."""
        self.prop = al.alinear_todas(self.rasgos, self.actuales, self.base)
        self.eleccion = [0] * len(self.plantas)
        self.para_punto()
        self.rellena()
        otra = next((i for i, p in enumerate(self.prop) if p.estado == "dudosa"),
                    next((i for i in range(len(self.prop)) if i != self.base), 0))
        self.tabla.setCurrentCell(self._fila(otra), 1)
        self.pinta()
        self.encuadra()

    def _fila(self, i):
        """La tabla va de arriba abajo, como una sección."""
        return len(self.plantas) - 1 - i

    def rellena(self):
        from .qt import QtWidgets
        C = self._qt.Qt
        t = self.tabla
        t.blockSignals(True)
        for i, (f, p) in enumerate(zip(self.plantas, self.prop)):
            r = self._fila(i)
            marca = QtWidgets.QTableWidgetItem("")
            if i != self.base and p.opciones and p.estado != "igual":
                marca.setFlags(C.ItemIsEnabled | C.ItemIsSelectable | C.ItemIsUserCheckable)
                # solo viene marcada la clara, y nunca si ya hay cosas dibujadas encima
                marca.setCheckState(C.Checked if p.estado == "clara" and not self.dibujado[i] else C.Unchecked)
            else:
                marca.setFlags(C.ItemIsEnabled | C.ItemIsSelectable)
            t.setItem(r, 0, marca)
            t.setItem(r, 1, QtWidgets.QTableWidgetItem(f.Label))
            t.setItem(r, 2, QtWidgets.QTableWidgetItem(ESTADOS[p.estado]))
            t.setItem(r, 3, QtWidgets.QTableWidgetItem(""))
            t.removeCellWidget(r, 4)
            if i != self.base and len(p.opciones) > 1 and p.estado == "dudosa":
                cb = QtWidgets.QComboBox()
                cb.addItems([self.nombre(c, k) for k, c in enumerate(p.opciones)])
                cb.setCurrentIndex(self.eleccion[i])
                cb.currentIndexChanged.connect(lambda k, i=i: self.elige(i, k))
                t.setCellWidget(r, 4, cb)
            else:
                t.setItem(r, 4, QtWidgets.QTableWidgetItem(self.nombre(p.opciones[0], 0) if p.opciones and i != self.base
                                                           else "—"))
            self._mueve(i)
        t.blockSignals(False)
        t.resizeColumnsToContents()
        t.horizontalHeader().setStretchLastSection(True)
        self._cuenta()

    def nombre(self, c: al.Colocacion, k: int) -> str:
        """Nombre corto de una colocación para elegirla."""
        if c.con == "punto":
            return f"Por el punto marcado ({c.pares} pilares coinciden)"
        if c.con == "ascensores":
            return f"Que cuadren los ascensores (pilares a {c.medio:.0f} mm)"
        cola = f", ascensores a {c.sep_asc:.0f} mm" if c.ascensores else ""
        return f"{k + 1}. Por {c.con}: {c.pares} de {c.posibles}, media {c.medio:.0f} mm{cola}"

    def _mueve(self, i):
        """Columna «Se mueve»: cuánto, y el giro y la escala si cambian."""
        c = self.opcion(i)
        a = self.actuales[i]
        txt = "—"
        if c is not None and i != self.base:
            mm = al.desplazamiento(self.rasgos[i], a, c)
            txt = "nada" if mm <= al.YA else f"{mm:.0f} mm" if mm < 10000 else f"{mm / 1000:.1f} m"
            g = (c.giro - a.giro + 180.0) % 360.0 - 180.0
            if abs(g) > 0.005:
                txt += f", gira {g:.2f}°"
            if abs(c.escala / a.escala - 1.0) > 1e-6:
                txt += f", escala ×{c.escala / a.escala:.6g}"
        self.tabla.item(self._fila(i), 3).setText(txt)

    def opcion(self, i):
        op = self.prop[i].opciones
        return op[min(self.eleccion[i], len(op) - 1)] if op else None

    def marcada(self, i) -> bool:
        it = self.tabla.item(self._fila(i), 0)
        return i != self.base and it is not None and it.checkState() == self._qt.Qt.Checked

    def marca_mover(self, i, si=True):
        C = self._qt.Qt
        it = self.tabla.item(self._fila(i), 0)
        it.setFlags(C.ItemIsEnabled | C.ItemIsSelectable | C.ItemIsUserCheckable)
        it.setCheckState(C.Checked if si else C.Unchecked)

    def elige(self, i, k):
        """El técnico elige otra colocación: queda marcada para mover."""
        self.eleccion[i] = k
        self._mueve(i)
        self.marca_mover(i)
        if self.seleccionada() != i:
            self.tabla.setCurrentCell(self._fila(i), 1)
        self.pinta()

    def _cuenta(self):
        n = sum(1 for i in range(len(self.plantas)) if self.marcada(i))
        self.ok.setText("Aceptar sin mover nada" if not n else f"Mover {n} planta" + ("" if n == 1 else "s"))

    def seleccionada(self):
        r = self.tabla.currentRow()
        return self._fila(r) if r >= 0 else None

    # ------------------------------------------------------------ superposición
    def pinta(self):
        """Dibuja la referencia en gris y la planta elegida encima, con su colocación."""
        from .qt import QtGui
        self.para_punto()
        i = self.seleccionada()
        esc = self.lienzo.scene()
        esc.clear()
        i = self.base if i is None else i

        def pon(j, c, color, ancho):
            r = self.rasgos[j]
            a = QtGui.QTransform()
            a.translate(c.dx, c.dy)
            a.rotate(c.giro)
            a.scale(c.escala, c.escala)
            for path, col, rel in ((_trazo(r.fondo), color, False),
                                   (_cajas((p.x - p.a / 2, p.y - p.b / 2, p.x + p.a / 2, p.y + p.b / 2)
                                           for p in r.pilares), color, True),
                                   (_cajas(n.caja for n in r.nucleos), NUCLEO, False)):
                pen = QtGui.QPen(QtGui.QColor(col), ancho)
                pen.setCosmetic(True)
                br = QtGui.QColor(col)
                br.setAlpha(70)
                esc.addPath(a.map(path), pen, QtGui.QBrush(br) if rel else QtGui.QBrush())
        pon(self.base, self.actuales[self.base], GRIS, 2.0)
        p = self.prop[i]
        c = self.opcion(i)
        if i != self.base:
            pon(i, c or self.actuales[i], COLOR, 1.0)
        b = esc.itemsBoundingRect()
        m = max(b.width(), b.height())
        esc.setSceneRect(b.adjusted(-m, -m, m, m))
        r = self.rasgos[i]
        t = f"<b>{self.plantas[i].Label}</b>: {p.texto}. Reconozco {r.resumen()}"
        t += f" ({r.de_donde})." if r.de_donde else "."
        if i != self.base and self.dibujado[i]:
            t += (f" <b>Ojo:</b> en esta planta ya hay {self.dibujado[i]} elementos dibujados y no se mueven con el plano; "
                  "por eso no viene marcada.")
        self.texto.setText(t)
        self.b_punto.setEnabled(i != self.base)

    def encuadra(self):
        """Encuadra la planta de referencia."""
        b = self._qt.QRectF()
        for it in self.lienzo.scene().items()[-3:]:       # los tres primeros que se dibujan: la referencia
            b = b.united(it.boundingRect())
        if not b.isEmpty():
            self.lienzo.fitInView(b, self._qt.Qt.KeepAspectRatio)

    # ------------------------------------------------------------ marcar un punto
    def para_punto(self):
        self.marca, self.marcando = None, False
        self.b_punto.setText("Marcar el mismo punto en los dos planos")
        self.lienzo.marcando(False)

    def empieza_punto(self):
        if self.marcando:
            self.para_punto()
            return
        self.marcando = True
        self.b_punto.setText("1 de 2 · Pincha un punto de la planta GRIS (clic aquí para dejarlo)")
        self.lienzo.marcando(True)

    def _engancha(self, i, c, x, y, radio):
        """Pilar o esquina de muro más cercano al clic, en coordenadas del modelo."""
        r = self.rasgos[i]
        pts = [c.aplica((p.x, p.y)) for p in r.pilares + r.esquinas]
        q = min(pts, key=lambda q: (q[0] - x) ** 2 + (q[1] - y) ** 2, default=None)
        if q is not None and (q[0] - x) ** 2 + (q[1] - y) ** 2 <= radio ** 2:
            return q
        return x, y

    def clic(self, x, y, radio):
        """Clic en la superposición mientras se marca un punto."""
        from .qt import QtGui
        i = self.seleccionada()
        if not self.marcando or i is None or i == self.base:
            return
        if self.marca is None:
            self.marca = self._engancha(self.base, self.actuales[self.base], x, y, radio)
            pen = QtGui.QPen(QtGui.QColor("#2b8a3e"), 3.0)
            pen.setCosmetic(True)
            self.lienzo.scene().addEllipse(self.marca[0] - radio, self.marca[1] - radio, 2 * radio, 2 * radio, pen)
            self.b_punto.setText("2 de 2 · Pincha el mismo punto en la planta NARANJA (clic aquí para dejarlo)")
            return
        c0 = self.opcion(i) or self.actuales[i]
        q = self._engancha(i, c0, x, y, radio)
        self.con_punto(i, self._al_plano(c0, q), self.marca)

    @staticmethod
    def _al_plano(c: al.Colocacion, q):
        """Punto del modelo → punto del plano."""
        from ..core import dxf
        return dxf.unplace_point(q, scale=c.escala, angle_deg=c.giro, offset=(c.dx, c.dy))

    def con_punto(self, i, en_plano, en_modelo):
        """Añade la colocación que sale del punto marcado, la elige y la marca para mover."""
        ref = al.coloca(self.rasgos[self.base], self.actuales[self.base])
        c0 = self.opcion(i) or self.actuales[i]
        c = al.con_punto(ref, self.rasgos[i], c0, en_plano, en_modelo)
        c.con = "punto"
        p = self.prop[i]
        p.opciones = [c] + [o for o in p.opciones if o.con != "punto"]
        p.estado = "dudosa"
        p.texto = "colocada por el punto que has marcado: " + al.frase(c)
        self.eleccion[i] = 0
        marcas = [self.marcada(k) for k in range(len(self.plantas))]
        self.rellena()
        for k, si in enumerate(marcas):
            if k != self.base and self.prop[k].opciones and self.prop[k].estado != "igual":
                self.marca_mover(k, si or k == i)
        self.pinta()

    # ------------------------------------------------------------ aceptar
    def exec(self):
        d = self.dlg
        return d.exec() if hasattr(d, "exec") else d.exec_()

    def aplica(self) -> str:
        """Mueve los planos de las plantas marcadas (un solo Ctrl+Z). Devuelve la frase del resultado."""
        ref = self.plantas[self.base].Label
        movidas, quietas, sin = [], [], []
        with objects.undo_step(self.doc, "Alinear plantas"):
            apunta(self.plantas[self.base], ref)
            for i, f in enumerate(self.plantas):
                if i == self.base:
                    continue
                if self.marcada(i):
                    aplica(f, self.opcion(i), ref)
                    movidas.append(f.Label)
                elif self.prop[i].estado == "igual":
                    apunta(f, ref, self.opcion(i))
                    quietas.append(f.Label)
                else:
                    sin.append(f.Label)
            self.doc.recompute()
        t = f"Plantas alineadas con {ref}: {', '.join(movidas)}." if movidas else "No se ha movido ningún plano."
        if quietas:
            t += f" Ya cuadraban: {', '.join(quietas)}."
        if sin:
            t += f" Sin alinear (se quedan como estaban): {', '.join(sin)}."
        return t


# ------------------------------------------------------------------ arranque
def run(doc, parent=None):
    """Abre el cuadro. Devuelve la frase del resultado, o None si se cancela o no se puede."""
    from . import floors as fl
    if parent is None and getattr(App, "GuiUp", False):
        import FreeCADGui as Gui
        parent = Gui.getMainWindow()
    plantas = con_plano(doc) if doc is not None else []
    if len(plantas) < 2:
        fl._wt_message(parent, TITULO, "Para alinear hacen falta al menos dos plantas con su plano. Cárgalos en «Plantas» "
                                       "(R, P): «Cargar plano…» o el asistente.", CMD)
        return None
    try:
        dlg = AlinearDialog(doc, plantas, parent)
    except (OSError, ValueError) as e:
        fl._wt_message(parent, TITULO, f"No se pudo leer un plano: {e}", CMD, True)
        return None
    if not dlg.exec():
        return None
    msg = dlg.aplica()
    App.Console.PrintMessage(f"RedIFC: {msg}\n")
    try:
        from . import guide_panel
        guide_panel.refresh()
    except Exception:
        pass
    return msg


def hace_falta(doc) -> str:
    """Tras cargar los planos: la frase que avisa de que no cuadran ("" si ya cuadran o no hay con qué comparar)."""
    plantas = con_plano(doc)
    if len(plantas) < 2:
        return ""
    r = [rasgos_de(f) for f in plantas]
    prop = al.alinear_todas(r, [actual(f) for f in plantas], al.elige_base(r))
    mal = [f.Label for f, p in zip(plantas, prop) if p.estado not in ("referencia", "igual")]
    return f"Los planos no cuadran todavía entre sí ({', '.join(mal)})." if mal else ""
