# SPDX-License-Identifier: GPL-3.0-or-later
"""Herramienta *Rejillas con imán* (como EasyDuct): la rejilla sigue al ratón y se pega al conducto.

Al acercar el ratón a un conducto calculado, una rejilla «fantasma» salta a la cara más
cercana (lateral, arriba, abajo o frontal en un final libre), se desliza por el eje en pasos de
50 mm y se pinta:
  verde = bien · ámbar = se puede, con aviso (recto corto desde la pieza anterior) ·
  rojo = no cabe (ninguna medida del modelo cabe en esa cara o se solapa con otra rejilla).
Clic: queda puesta y conectada (cuello hasta la cara + 100 mm, como «terminales en conducto»).
Teclas: R gira la rejilla · T cambia la cara interior (abajo/arriba) · Retroceso deshace la
última · Esc o Aceptar termina y calcula. Modo guiado: un recuadro arriba del panel (y la barra de
estado) dice qué hacer según el color (``core/guide.magnet_hint``); un clic en rojo dice por qué no.

La geometría y las reglas son de ``core/magnet.py``; aquí solo el ratón, el dibujo y los objetos.
"""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui
import Part

from ..core import guide, magnet
from ..core.model import POSITIVE_SYSTEMS
from . import objects
from .place_tool import _make_lines, _param, _set_param
from .qt import QtWidgets
from .route_tool import SNAP_PX, adopt_lines, existing_lines, keys_label, show_step, step_label

COLORS = {"ok": (0.16, 0.78, 0.42), "aviso": (1.0, 0.68, 0.1), "mal": (0.9, 0.2, 0.16)}
TOL_PX = 3 * SNAP_PX             # radio del imán en píxeles (además del medio conducto)
TYPES = ("rejilla", "rejilla para conducto circular", "boca", "difusor lineal")


# ---------------------------------------------------------------------- teclas
def key_once(down: set, info: dict) -> str:
    """Tecla de un SoKeyboardEvent, una sola vez por pulsación (en mayúsculas); "" si no toca hacer nada.

    En FreeCAD real (1.x, comprobado con clics de verdad en la CI) las letras y el Retroceso solo llegan a
    los callbacks de la vista al SOLTAR la tecla (UP): la pulsación (DOWN) se la queda FreeCAD. Esc sí llega
    al pulsar. Así que se atiende la tecla al pulsarla si llega, y si no, al soltarla."""
    k = str(info.get("Key", "")).upper()
    st = info.get("State")
    if st == "DOWN":
        down.add(k)
        return k
    if st == "UP":
        if k in down:
            down.discard(k)
            return ""
        return k
    return ""


def _clear_selection() -> None:
    try:
        Gui.Selection.clearSelection()
    except Exception:
        pass


# ---------------------------------------------------------------------- tramos
def build_ducts(doc):
    """Tramos rectos calculados (sin cuellos ni ramales de terminal) como ``magnet.Duct``."""
    from .commands import _networks, auto_calculate
    from .objects import RESULTS
    auto_calculate(doc, show=False)
    lines = existing_lines(doc)
    out = []
    axes = []                                # todos los tramos calculados (cuellos incluidos)
    for n in _networks(doc):
        if n.Name not in RESULTS:
            continue
        net, res = RESULTS[n.Name]
        deg = {}
        for s in res.segments.values():
            deg[s.n_from] = deg.get(s.n_from, 0) + 1
            deg[s.n_to] = deg.get(s.n_to, 0) + 1
        term_nodes = {t.node for t in res.terminals.values()}
        src = getattr(net.source, "node", None) if getattr(net, "source", None) else None
        necks = {}                           # nudo de la te → medio largo de la rejilla que cuelga
        size_at = {}
        for t in res.terminals.values():
            try:
                size_at[t.node] = float(str(t.size).lower().split("x")[0])
            except (ValueError, AttributeError):
                pass
        for s in res.segments.values():
            neck = "cuello" in (getattr(s, "size_src", "") or "") or (
                s.n_to in term_nodes and s.length <= 1.0 and deg.get(s.n_from, 0) >= 3)
            if s.section is not None and neck:
                L = size_at.get(s.n_to) or s.section.a
                necks[s.n_from] = max(necks.get(s.n_from, 0.0), L / 2)

        def end(node):
            if node in necks:
                return magnet.End("rejilla", necks[node])
            if deg.get(node, 0) == 1 and node not in term_nodes and node != src:
                return magnet.End("libre")
            return magnet.End("pieza")

        positive = net.settings.system in POSITIVE_SYSTEMS
        axes += [((tuple(net.nodes[s.n_from].xyz), tuple(net.nodes[s.n_to].xyz)), None)
                 for s in res.segments.values()]
        for s in res.segments.values():
            if s.section is None or "cuello" in (getattr(s, "size_src", "") or ""):
                continue
            if s.n_to in term_nodes and s.length <= 1.0:     # ramal corto a un terminal
                continue
            a, b = net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz
            sec = s.section
            w, h = (sec.a, sec.a) if sec.shape == "circular" else (sec.a, sec.b or sec.a)
            mid = tuple((x + y) / 2 for x, y in zip(a, b))
            obj = _line_at(lines, mid)
            out.append(magnet.Duct(tuple(a), tuple(b), sec.shape, w, h, end(s.n_from), end(s.n_to),
                                   positive, (n, obj), f"{s.id} {sec.label()}"))
    def calculated(ln):
        mid = tuple((x + y) / 2 for x, y in zip(*ln))
        return any(_line_at([(ax, True)], mid) for ax, _ in axes)
    out += _provisional(doc, [(ln, o) for ln, o in lines if not calculated(ln)])
    return out


#: medida provisional de un conducto aún sin calcular (criterio: se corrige al calcular)
PROVISIONAL = {"rectangular": (400.0, 300.0), "circular": (315.0, 315.0)}


def _provisional(doc, lines):
    """Conductos dibujados pero sin calcular (aún sin terminales): medida provisional."""
    from ..core.model import POSITIVE_SYSTEMS as POS
    nets = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Network"]
    shape = getattr(nets[0], "Forma", "rectangular") if nets else "rectangular"
    h = float(getattr(nets[0], "AlturaFija", 0.0) or 0.0) if nets else 0.0
    w0, h0 = PROVISIONAL.get(shape, PROVISIONAL["rectangular"])
    if shape != "circular" and h > 0:
        h0 = h
    ends = {}
    for (a, b), _ in lines:
        for p in (a, b):
            k = tuple(round(c) for c in p)
            ends[k] = ends.get(k, 0) + 1
    out = []
    srcs = [tuple(round(c) for c in (o.Placement.Base.x, o.Placement.Base.y, o.Placement.Base.z))
            for o in doc.Objects if objects.proxy_type(o) in ("RedAire_Source", "RedAire_Terminal")]
    for (a, b), o in lines:
        sysname = objects.system_of_line(doc, o) or ""
        positive = sysname in POS if sysname else True
        def end(p):
            k = tuple(round(c) for c in p)
            return magnet.End("libre") if ends.get(k, 0) == 1 and k not in srcs else magnet.End("pieza")
        out.append(magnet.Duct(tuple(a), tuple(b), "circular" if shape == "circular" else "rectangular",
                               w0, h0, end(a), end(b), positive, (None, o),
                               f"{getattr(o, 'Label', '')} (medida provisional)"))
    return out


def _line_at(lines, p, tol=1.0):
    """Objeto línea cuyo eje pasa por p."""
    for (a, b), o in lines:
        u = [y - x for x, y in zip(a, b)]
        L2 = sum(c * c for c in u) or 1.0
        t = sum((pp - x) * c for pp, x, c in zip(p, a, u)) / L2
        if -1e-6 <= t <= 1 + 1e-6:
            q = [x + t * c for x, c in zip(a, u)]
            if sum((x - y) ** 2 for x, y in zip(p, q)) ** 0.5 <= tol:
                return o
    return None


def _sparam(name, value=None):
    """Lee (o guarda, con value) un texto en las preferencias de RedAire."""
    try:
        g = App.ParamGet("User parameter:BaseApp/Preferences/Mod/RedAire")
        if value is None:
            return g.GetString(name, "")
        g.SetString(name, value)
    except Exception:
        return ""
    return value


def ray(view, pos):
    """Rayo del ratón (origen en el plano focal, dirección de la vista o desde el ojo)."""
    p = view.getPoint(*pos)
    d = view.getViewDirection()
    try:
        cam = view.getCameraNode()
        if cam.getTypeId().getName() == "PerspectiveCamera":
            eye = App.Vector(*cam.position.getValue().getValue())
            d = p - eye
    except Exception:
        pass
    return (p.x, p.y, p.z), (d.x, d.y, d.z)


def create_grille(doc, sn, du, model, flow, lwa=35.0, size=""):
    """Crea el cuello (si lo hay) y la rejilla del imán. Devuelve los objetos creados (la rejilla al final)."""
    _net, line_obj = du.ref
    made = []
    if sn.neck is not None:
        lines = _make_lines(doc, [sn.neck], "Cuello")
        if line_obj is not None:
            for o in lines:
                objects.tag_line(o, objects.system_of_line(doc, line_obj))
            adopt_lines(doc, lines, line_obj)
        made += lines
    from ..core import terminals as tcat
    ctype = (tcat.catalogs().get(model) or {}).get("type")
    boca = ctype in ("boca", "difusor lineal")
    t = objects.make_terminal(App.Vector(*sn.center), flow, doc, kind=ctype if boca else "rejilla")
    if model in (t.getEnumerationsOfProperty("Modelo") or []):
        t.Modelo = model
    t.LwAMax = float(lwa)
    if size:
        t.Medida = size
    from .series_tool import _next_label
    t.Label = _next_label(doc, {"boca": "B", "difusor lineal": "DL"}.get(ctype, "R"))
    made.append(t)
    return made


# ---------------------------------------------------------------------- panel
class MagnetPanel:
    def __init__(self, tool):
        self.tool = tool
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · rejillas con imán")
        lay = QtWidgets.QFormLayout(w)
        # modo guiado: la frase cambia con el color de la rejilla bajo el ratón
        self.step = step_label()
        lay.addRow(self.step)
        lay.addRow(keys_label(guide.MAGNET_KEYS))
        self.model = QtWidgets.QComboBox()
        self.sign = None
        pos = [d.positive for d in tool.ducts] if getattr(tool, "ducts", None) else []
        self.set_sign(sum(pos) * 2 >= len(pos) if pos else True)
        lay.addRow("Modelo", self.model)
        self.flow = QtWidgets.QDoubleSpinBox()
        self.flow.setRange(1, 100000)
        self.flow.setDecimals(0)
        self.flow.setSuffix(" m³/h")
        self.flow.setValue(_param("ImanCaudal", 300.0))
        lay.addRow("Caudal por rejilla", self.flow)
        self.lwa = QtWidgets.QDoubleSpinBox()
        self.lwa.setRange(10, 80)
        self.lwa.setDecimals(0)
        self.lwa.setSuffix(" dB(A)")
        self.lwa.setValue(_param("SerieLwA", 35.0))
        lay.addRow("LwA máximo", self.lwa)
        self.size = QtWidgets.QLineEdit()
        self.size.setPlaceholderText("vacío: la elige RedAire (p. ej. 400x150)")
        lay.addRow("Medida fija", self.size)
        self.drop = QtWidgets.QDoubleSpinBox()
        self.drop.setRange(100, 1500)
        self.drop.setDecimals(0)
        self.drop.setSingleStep(50)
        self.drop.setSuffix(" mm")
        self.drop.setValue(_param("ImanBiflex", 500.0))
        self.drop.setToolTip("Bocas: largo del flexible (tipo Biflex) desde la cara del conducto hasta la boca. "
                             "RITE IT 1.3.4.2.10.3: como mucho 1,5 m")
        lay.addRow("Flexible a la boca", self.drop)
        self.inner = QtWidgets.QComboBox()
        self.inner.addItems(["abajo", "arriba"])
        lay.addRow("Dentro del conducto (planta) (T)", self.inner)
        self.rot = QtWidgets.QCheckBox("Girada 90° (R)")
        lay.addRow(self.rot)
        self.calc = QtWidgets.QCheckBox("Calcular al terminar")
        self.calc.setChecked(True)
        lay.addRow(self.calc)
        undo = QtWidgets.QPushButton("Deshacer la última")
        undo.clicked.connect(tool.undo)
        lay.addRow(undo)
        end = QtWidgets.QPushButton("✔ Terminar y calcular la red")
        end.setMinimumHeight(30)
        end.setToolTip("Cierra la herramienta y recalcula la red con los terminales nuevos (igual que Enter o Esc).")
        end.clicked.connect(lambda: tool.finish(force_calc=True))
        lay.addRow(end)
        self.status = QtWidgets.QLabel("")
        self.status.setWordWrap(True)
        lay.addRow(self.status)
        for sig in (self.model.currentIndexChanged, self.flow.valueChanged, self.lwa.valueChanged, self.drop.valueChanged,
                    self.size.textChanged, self.inner.currentIndexChanged, self.rot.toggled):
            sig.connect(lambda *_: tool.refresh())

    def set_sign(self, positive: bool) -> bool:
        """Modelos del circuito del conducto: impulsión (o expulsión) o retorno / extracción / admisión.
        Recuerda el último modelo de cada uno. Devuelve True si ha cambiado la lista."""
        if positive == self.sign:
            return False
        if self.sign is not None:
            _sparam("ImanModeloImp" if self.sign else "ImanModeloExt", self.model.currentText())
        self.sign = positive
        self.model.blockSignals(True)
        self.model.clear()
        self.model.addItems(objects.models_for_system("impulsion" if positive else "extraccion", TYPES))
        last = _sparam("ImanModeloImp" if positive else "ImanModeloExt") or _sparam("ImanModelo")
        if last and self.model.findText(last) >= 0:
            self.model.setCurrentText(last)
        elif self.model.count() > 1:
            self.model.setCurrentIndex(1)                # el primero de catálogo (no «manual»)
        self.model.blockSignals(False)
        return True

    def show(self, sn, placed: int):
        """Recuadro del paso (y barra de estado) y línea de estado con el color de la rejilla."""
        txt = guide.magnet_hint(placed, getattr(sn, "status", None), getattr(sn, "face", ""),
                                getattr(sn, "reasons", ()) or (), bool(self.tool.ducts))
        extra = ""
        if sn is not None and self.sign is False:          # extracción: separación entre rejillas (garaje)
            try:
                from . import ambientes
                extra = ambientes.spacing_hint(self.tool.doc, tuple(sn.center))
            except Exception:
                extra = ""
        if sn is not None:                                 # delante: muro, pilar o canto de viga
            try:
                from .grille_layout_tool import facing_hint
                wall = facing_hint(self.tool.doc, tuple(sn.center), tuple(sn.normal), getattr(sn, "H", 200.0))
            except Exception:
                wall = ""
            if wall:
                extra = (extra + "\n" if extra else "") + wall
        show_step(self.step, txt + ("\n" + extra if extra else ""))
        if sn is None:
            txt = "Acerca el ratón a un conducto."
            color = "#555"
        else:
            color = {"ok": "#1f9a55", "aviso": "#c77800", "mal": "#c0281d"}[sn.status]
            txt = sn.text + (f" · anclaje: {sn.anchor}" if getattr(sn, "anchor", "") else "")
        self.status.setText(f'<span style="color:{color};font-weight:bold">●</span> {txt}'
                            f'<br><small>{placed} rejilla(s) puestas</small>')

    def accept(self):
        self.tool.finish(close=False)
        return True

    def reject(self):
        self.tool.finish(close=False)
        return True

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        """Botón «?» (Ayuda) del panel: ficha de la herramienta sin salir de RedAire."""
        from .whatsthis import show
        show(getattr(self, "HELP_CMD", "RedAire_Terminal"))


# ---------------------------------------------------------------------- herramienta
class MagnetTool:
    def __init__(self, doc, view=None):
        self.doc = doc
        self.view = view or Gui.ActiveDocument.ActiveView
        self.ducts = build_ducts(doc)
        self.snap = None
        self.mouse = None
        self.placed = []                     # [(objetos creados, tramos antes)]
        self.keys_down = set()               # teclas ya atendidas al pulsarlas (no se repiten al soltarlas)
        self.temp = None
        self.active = True
        self.panel = MagnetPanel(self)
        self.cb = self.view.addEventCallback("SoEvent", self.on_event)
        try:
            Gui.Control.showDialog(self.panel)
        except Exception:
            pass
        self.panel.show(None, 0)
        if not self.ducts:
            self.panel.status.setText("No hay conductos calculados: dibuja la red antes.")

    # ---------------- reglas
    def size_for(self, face, du, rotated):
        p = self.panel
        return magnet.catalog_size(p.model.currentText(), p.flow.value(), p.lwa.value(), face, du, rotated,
                                   p.size.text().strip())

    def compute(self, pos):
        if pos is None or not self.ducts:
            return None
        o, d = ray(self.view, pos)
        a = self.view.getPoint(*pos)
        b = self.view.getPoint(pos[0] + TOL_PX, pos[1])
        tol = max((b - a).Length, 1.0)
        from ..core import terminals as tcat
        boca = (tcat.catalogs().get(self.panel.model.currentText()) or {}).get("type") in ("boca", "difusor lineal")
        collar = self.panel.drop.value() if boca else magnet.COLLAR_MM      # bocas: flexible tipo Biflex
        others = []                                    # terminales ya puestos: alineaciones (como EasyDuct)
        for t in self.doc.Objects:
            if objects.proxy_type(t) == "RedAire_Terminal":
                b = t.Placement.Base
                others.append((t.Label, (b.x, b.y, b.z)))
        return magnet.snap(self.ducts, o, d, tol, self.size_for, self.panel.rot.isChecked(),
                           self.panel.inner.currentText(), collar=collar, others=others)

    def refresh(self):
        self.snap = self.compute(self.mouse)
        if self.snap is not None and self.panel.set_sign(self.ducts[self.snap.duct].positive):
            self.snap = self.compute(self.mouse)       # otro circuito: sus modelos y su medida
        self._draw()
        self.panel.show(self.snap, len(self.placed))

    # ---------------- eventos
    def on_event(self, info):
        if not self.active:
            return
        t = info.get("Type")
        if t == "SoLocation2Event":
            self.mouse = info["Position"]
            self.refresh()
        elif t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN":
            self.mouse = info["Position"]
            self.refresh()
            self.place()
        elif t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "UP":
            _clear_selection()                # en FreeCAD real el clic selecciona el conducto o el cuello
        elif t == "SoKeyboardEvent":
            k = key_once(self.keys_down, info)
            if not k:
                return
            if k == "R":
                self.panel.rot.setChecked(not self.panel.rot.isChecked())
            elif k == "T":
                self.panel.inner.setCurrentIndex(1 - self.panel.inner.currentIndex())
            elif k in ("BACKSPACE", "DELETE"):
                self.undo()
            elif k in ("ESCAPE", "RETURN", "ENTER"):
                self.finish()

    # ---------------- acciones
    def place(self):
        sn = self.snap
        if sn is None or sn.status == "mal":
            if sn is not None:            # rojo: no se pone; se dice por qué (no un clic que no hace nada)
                show_step(self.panel.step, "No se ha puesto: " + guide.magnet_hint(
                    len(self.placed), "mal", sn.face, sn.reasons or ()))
            return None
        p = self.panel
        objects.begin(self.doc, "Rejilla con imán")
        made = create_grille(self.doc, sn, self.ducts[sn.duct], p.model.currentText(), p.flow.value(),
                             p.lwa.value(), p.size.text().strip())
        objects.end(self.doc)
        self.placed.append((made, list(self.ducts)))
        self.ducts = magnet.split(self.ducts, sn, getattr(made[-1], "Label", ""))
        _set_param("ImanCaudal", p.flow.value())
        _set_param("ImanBiflex", p.drop.value())
        _sparam("ImanModelo", p.model.currentText())
        _sparam("ImanModeloImp" if p.sign else "ImanModeloExt", p.model.currentText())
        self.refresh()
        return made[-1]

    def undo(self):
        if not self.placed:
            return
        made, before = self.placed.pop()
        for o in made:
            try:
                self.doc.removeObject(o.Name)
            except Exception:
                pass
        self.ducts = before
        self.refresh()

    # ---------------- dibujo
    def _draw(self):
        sn = self.snap
        try:
            if self.temp is None:
                self.temp = self.doc.addObject("Part::Feature", "RedAire_Iman")
            if sn is None:
                self.temp.Shape = Part.Shape()
                return
            V = App.Vector
            c = [V(*p) for p in sn.corners]
            shapes = [Part.Face(Part.makePolygon(c + [c[0]]))]
            # lamas de la rejilla, a lo largo de su lado largo
            for k in (0.25, 0.5, 0.75):
                a = c[0] + (c[3] - c[0]) * k
                b = c[1] + (c[2] - c[1]) * k
                shapes.append(Part.LineSegment(a + V(*sn.normal) * 2, b + V(*sn.normal) * 2).toShape())
            if sn.neck is not None:
                shapes.append(Part.LineSegment(V(*sn.neck[0]), V(*sn.neck[1])).toShape())
            for q0, q1 in getattr(sn, "guides", []):         # línea guía discontinua (alineación)
                a, b = V(*q0), V(*q1)
                L = (b - a).Length
                if L > 1.0:
                    k = 0.0
                    while k < L:
                        shapes.append(Part.LineSegment(a + (b - a) * (k / L), a + (b - a) * (min(k + 80.0, L) / L)).toShape())
                        k += 160.0
            for name, p in getattr(sn, "anchors", []):      # puntos de anclaje de la cara (como EasyDuct)
                r = 60.0 if name == sn.anchor else 30.0
                shapes.append(Part.makeCircle(r, V(*p) + V(*sn.normal) * 3, V(*sn.normal)))
                if name == sn.anchor:
                    shapes.append(Part.makeCircle(r * 0.5, V(*p) + V(*sn.normal) * 3, V(*sn.normal)))
            # flecha del aire
            n = V(*sn.normal)
            tip = V(*sn.center) + n * 350
            shapes.append(Part.LineSegment(V(*sn.center), tip).toShape())
            side = V(*sn.t) * 60
            shapes.append(Part.LineSegment(tip, tip - n * 110 + side).toShape())
            shapes.append(Part.LineSegment(tip, tip - n * 110 - side).toShape())
            self.temp.Shape = Part.makeCompound(shapes)
            vo = getattr(self.temp, "ViewObject", None)
            if vo is not None:
                col = COLORS[sn.status]
                vo.ShapeColor = col
                vo.LineColor = col
                vo.LineWidth = 3.0
                vo.Transparency = 25
                if hasattr(vo, "Selectable"):
                    vo.Selectable = False         # la fantasma no se selecciona al pinchar
        except Exception:
            pass

    # ---------------- fin
    def finish(self, close: bool = True, force_calc: bool = False):
        """Cierra la herramienta y recalcula si se puso algo (``force_calc``: botón «Terminar y calcular»)."""
        if not self.active:
            return
        self.active = False
        try:
            self.view.removeEventCallback("SoEvent", self.cb)
        except Exception:
            pass
        if self.temp is not None:
            try:
                self.doc.removeObject(self.temp.Name)
            except Exception:
                pass
            self.temp = None
        try:                                  # antes de cerrar: al cerrar, FreeCAD borra el panel
            calc = self.panel.calc.isChecked()
        except RuntimeError:                  # panel ya cerrado por FreeCAD (casilla marcada por defecto)
            calc = True
        _clear_selection()                    # lo que dejaron seleccionado los clics: la siguiente vez el botón
        if close:                             # «Colocar rejillas (imán)» lo tomaría por puntos pinchados (sin imán)
            try:
                Gui.Control.closeDialog()
            except Exception:
                pass
        try:
            self.panel.form.deleteLater()
        except Exception:
            pass
        if (self.placed and calc) or force_calc:
            from .commands import auto_calculate
            auto_calculate(self.doc)


ACTIVE = []


def _finish_stale(tool, **kw) -> None:
    """Termina la herramienta anterior; si FreeCAD ya cerró su panel o su documento, solo se olvida."""
    try:
        tool.finish(**kw)
    except (RuntimeError, ReferenceError):
        pass


def start(doc=None, view=None) -> MagnetTool:
    for t in ACTIVE:
        _finish_stale(t)
    ACTIVE.clear()
    tool = MagnetTool(doc or App.ActiveDocument, view)
    ACTIVE.append(tool)
    return tool
