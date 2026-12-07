# SPDX-License-Identifier: GPL-3.0-or-later
"""Herramienta *Dibujar conducto*: dibujar la red con el ratón, al estilo de 3skeng.

Uso: pinchar el origen y los puntos siguientes en la vista 3D. Se traza a la **altura de
trabajo** (los clics en planta caen a esa cota). El tramo se alinea solo con X o Y cerca de los
ejes; pinchar sobre un conducto existente engancha a su extremo o, en su interior, crea una te.
Teclas en la vista: X / Y / A (auto) / L (libre) para los ejes, U / D para subir o bajar un
montante, Retroceso para deshacer, Esc para terminar. La longitud se puede teclear en el panel.

Al terminar se crean líneas normales de FreeCAD (lo que RedAire ya sabe calcular) y se
recalcula: medidas, codos, reducciones y tes salen solos.

La lógica está en ``core/route.py`` (probada sin pantalla); aquí solo hay eventos, panel y
dibujo provisional. Para enganchar a otros objetos del modelo (muros, pilares) se usa el
Snapper de Draft si está disponible.
"""
from __future__ import annotations

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part

from ..core import guide
from ..core.route import AXIS_MODES, Route, Snap
from . import objects
from .qt import QtWidgets

PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"
SNAP_PX = 12          # radio de enganche en píxeles


def working_height() -> float:
    """Altura de trabajo guardada (mm); 2800 por defecto."""
    try:
        return App.ParamGet(PARAMS).GetFloat("AlturaTrabajo", 2800.0)
    except Exception:
        return 2800.0


def _save_height(z: float) -> None:
    try:
        App.ParamGet(PARAMS).SetFloat("AlturaTrabajo", float(z))
    except Exception:
        pass


def last_circuit() -> str:
    """Circuito con el que se trazó la última vez (impulsión por defecto)."""
    from ..core.model import SYSTEM_VELOCITIES
    try:
        v = App.ParamGet(PARAMS).GetString("Circuito", "impulsion")
    except Exception:
        v = "impulsion"
    return v if v in SYSTEM_VELOCITIES else "impulsion"


def save_circuit(system: str) -> None:
    try:
        App.ParamGet(PARAMS).SetString("Circuito", system)
    except Exception:
        pass


def circuit_combo(current: str):
    """Desplegable de circuitos (texto visible en español, dato = clave del circuito)."""
    from ..core.model import SYSTEM_LABELS
    cb = QtWidgets.QComboBox()
    for k, lab in SYSTEM_LABELS.items():
        cb.addItem(lab, k)
    i = cb.findData(current)
    cb.setCurrentIndex(i if i >= 0 else 0)
    return cb


def existing_lines(doc):
    """Líneas de eje del documento: [((p1, p2), objeto)] (las de todas las redes)."""
    out = []
    seen = set()
    cands = list(objects.auto_lines(doc))
    for n in doc.Objects:
        if objects.proxy_type(n) == "RedAire_Network":
            cands += [o for o in getattr(n, "Lineas", []) or []]
    for o in cands:
        if o.Name in seen:
            continue
        seen.add(o.Name)
        for e in getattr(o.Shape, "Edges", []):
            a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
            out.append((((a.x, a.y, a.z), (b.x, b.y, b.z)), o))
    return out


def adopt_lines(doc, new_objs, existing_obj) -> None:
    """Si existing_obj es de una red hecha con líneas seleccionadas, añade new_objs a esa red."""
    for n in doc.Objects:
        if (objects.proxy_type(n) == "RedAire_Network" and not getattr(n, "LineasAuto", False)
                and existing_obj in (n.Lineas or [])):
            n.Lineas = list(n.Lineas) + [o for o in new_objs if o not in n.Lineas]
            return


def step_label():
    """Recuadro amarillo del modo guiado (qué hacer ahora), el mismo en todas las herramientas."""
    lab = QtWidgets.QLabel()
    lab.setWordWrap(True)
    lab.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px;"
                      " padding: 8px; font-size: 13pt; font-weight: bold; color: #3a2a00; }")
    return lab


def keys_label(txt: str):
    """Línea gris con las teclas de la herramienta."""
    lab = QtWidgets.QLabel(txt)
    lab.setWordWrap(True)
    lab.setStyleSheet("QLabel { color: #555; }")
    return lab


def show_step(label, txt: str) -> None:
    """Pone la frase en el recuadro y en la barra de estado."""
    label.setText(txt)
    _status_bar("RedAire · " + txt.replace("\n", " · "))


def _status_bar(txt: str) -> None:
    """Mensaje en la barra de estado de FreeCAD (abajo), para quien no mira el panel."""
    try:
        Gui.getMainWindow().statusBar().showMessage(txt)
    except Exception:
        pass


def plane_point(view, pos, z: float):
    """Punto de la pantalla proyectado sobre el plano horizontal z (mm)."""
    p = view.getPoint(*pos)
    d = view.getViewDirection()
    try:                                   # cámara en perspectiva: rayo desde el ojo
        cam = view.getCameraNode()
        if cam.getTypeId().getName() == "PerspectiveCamera":
            eye = App.Vector(*cam.position.getValue().getValue())
            d = p - eye
    except Exception:
        pass
    if abs(d.z) < 1e-9:
        return (p.x, p.y, z)
    t = (z - p.z) / d.z
    return (p.x + d.x * t, p.y + d.y * t, z)


def pixel_size(view, pos) -> float:
    """mm que mide un radio de SNAP_PX píxeles alrededor de pos."""
    a = view.getPoint(*pos)
    b = view.getPoint(pos[0] + SNAP_PX, pos[1])
    return max((b - a).Length, 1.0)


class RoutePanel:
    """Panel de tareas: arriba, qué hacer ahora (modo guiado); debajo, lo básico y «Más opciones»."""

    def __init__(self, tool):
        self.tool = tool
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · " + ("sacar ramal" if tool.mode == "ramal" else "dibujar conducto"))
        top = QtWidgets.QVBoxLayout(w)
        # modo guiado: la frase grande cambia con cada clic y con lo que hay bajo el ratón
        self.step = step_label()
        top.addWidget(self.step)
        top.addWidget(keys_label(guide.KEYS))
        lay = QtWidgets.QFormLayout()
        top.addLayout(lay)
        self.circuit = circuit_combo(tool.system)
        self.circuit.currentIndexChanged.connect(self._circuit)
        lay.addRow("Circuito", self.circuit)
        self.height = QtWidgets.QDoubleSpinBox()
        self.height.setRange(-100000, 100000)
        self.height.setDecimals(0)
        self.height.setSuffix(" mm")
        self.height.setValue(tool.route.z)
        self.height.valueChanged.connect(self._height)
        self.height.setToolTip("Cota del eje del conducto. Al pinchar en un conducto o equipo se toma la suya.")
        lay.addRow("Altura del eje", self.height)
        self.length = QtWidgets.QLineEdit()
        self.length.setPlaceholderText("mm y Enter: tramo hacia donde apunta el ratón")
        self.length.returnPressed.connect(self._length)
        lay.addRow("Longitud", self.length)
        row = QtWidgets.QHBoxLayout()
        for text, fn in (("Subir (U)", lambda: tool.riser(+1)), ("Bajar (D)", lambda: tool.riser(-1)),
                         ("Deshacer", tool.undo)):
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        top.addLayout(row)
        # montante hasta otra planta, a la vista (antes estaba en «Más opciones»)
        from . import floors as _floors
        self.floors = _floors.floors(tool.doc)
        if self.floors:
            frow = QtWidgets.QHBoxLayout()
            frow.addWidget(QtWidgets.QLabel("Montante a:"))
            self.floor = QtWidgets.QComboBox()
            for f in self.floors:
                self.floor.addItem(f"{f.Label} ({f.Cota + f.AlturaInstalacion:.0f} mm)")
            self.floor.setToolTip("Sube o baja desde el último punto hasta la altura de instalación de esa planta "
                                  "y sigues trazando allí. Para un montante suelto: botón «Montante entre plantas».")
            go = QtWidgets.QPushButton("Subir / bajar hasta esta planta")
            go.clicked.connect(lambda: tool.to_floor(self.floors[self.floor.currentIndex()]))
            frow.addWidget(self.floor, 1)
            frow.addWidget(go)
            top.addLayout(frow)
        end = QtWidgets.QPushButton("✔ Terminar y calcular")
        end.setMinimumHeight(30)
        end.clicked.connect(lambda: tool.finish())
        top.addWidget(end)
        # lo que casi nunca hace falta tocar
        more = QtWidgets.QGroupBox("Más opciones (se pueden dejar así)")
        lay = QtWidgets.QFormLayout(more)
        top.addWidget(more)
        self.axis = QtWidgets.QComboBox()
        self.axis.addItems(list(AXIS_MODES))
        self.axis.currentTextChanged.connect(self._axis)
        lay.addRow("Ejes (X/Y/A/L)", self.axis)
        self.rise = QtWidgets.QDoubleSpinBox()
        self.rise.setRange(1, 100000)
        self.rise.setDecimals(0)
        self.rise.setSuffix(" mm")
        self.rise.setValue(500)
        lay.addRow("Montante (U/D)", self.rise)
        # sección del conducto, como en EasyDuct: forma y cotas con candado (sin candado, la calcula RedAire)
        self.shape = QtWidgets.QComboBox()
        self.shape.addItems(objects.LINE_SHAPES)
        lay.addRow("Sección", self.shape)
        self.sizes = {}
        for key, label in (("ancho", "Ancho"), ("alto", "Alto"), ("diametro", "Ø")):
            r = QtWidgets.QHBoxLayout()
            sp = QtWidgets.QDoubleSpinBox()
            sp.setRange(50, 5000)
            sp.setDecimals(0)
            sp.setSingleStep(50)
            sp.setSuffix(" mm")
            ck = QtWidgets.QCheckBox("🔒 fijar")
            ck.setToolTip("Marcado: el cálculo usa esta cota. Sin marcar: la calcula RedAire.")
            sp.setEnabled(False)
            ck.toggled.connect(sp.setEnabled)
            r.addWidget(sp)
            r.addWidget(ck)
            lay.addRow(label, r)
            self.sizes[key] = (sp, ck)
        self._load_sizes()
        self.jump = QtWidgets.QCheckBox("Saltar vigas por debajo (baja y sube solo)")
        self.jump.setChecked(True)
        self.jump.setToolTip("Si el tramo choca con una viga dibujada, RedAire mete el salto: baja 300 mm antes, la "
                             "pasa con 50 mm de holgura y vuelve a subir 300 mm después (criterio RedAire)")
        lay.addRow(self.jump)
        self.shape.currentTextChanged.connect(self._shape_rows)
        self._shape_rows(self.shape.currentText())
        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        top.addWidget(self.status)
        top.addStretch(1)
        self.update()

    def _shape_rows(self, shape):
        """Circular: solo Ø; rectangular u oval: ancho y alto; auto: todas."""
        for key, (sp, ck) in self.sizes.items():
            show = shape == "auto" or (key == "diametro") == (shape == "circular")
            sp.setVisible(show)
            ck.setVisible(show)
            if not show:
                ck.setChecked(False)

    def size_rule(self):
        """(forma, ancho, alto, Ø) para las líneas que se van a crear; 0 = libre."""
        vals = {k: (sp.value() if ck.isChecked() else 0.0) for k, (sp, ck) in self.sizes.items()}
        self._save_sizes()
        return self.shape.currentText(), vals["ancho"], vals["alto"], vals["diametro"]

    def _load_sizes(self):
        try:
            p = App.ParamGet(PARAMS)
            i = self.shape.findText(p.GetString("Seccion", "auto"))
            self.shape.setCurrentIndex(max(0, i))
            for k, (sp, ck) in self.sizes.items():
                sp.setValue(p.GetFloat(f"Medida_{k}", 300.0) or 300.0)
                ck.setChecked(p.GetBool(f"Fija_{k}", False))
        except Exception:
            pass

    def _save_sizes(self):
        try:
            p = App.ParamGet(PARAMS)
            p.SetString("Seccion", self.shape.currentText())
            for k, (sp, ck) in self.sizes.items():
                p.SetFloat(f"Medida_{k}", sp.value())
                p.SetBool(f"Fija_{k}", ck.isChecked())
        except Exception:
            pass

    def _height(self, v):
        self.tool.set_height(v)

    def _circuit(self, *_):
        self.tool.set_system(self.circuit.currentData())

    def _axis(self, t):
        self.tool.route.axis = t

    def _length(self):
        txt = self.length.text().strip().replace(",", ".")
        self.length.clear()
        try:
            self.tool.add_length(float(txt))
        except ValueError as e:
            self.tool.message(str(e) if str(e) else "Longitud no válida")

    def update(self, extra: str = "", warn: str = ""):
        """Frase del paso (panel y barra de estado), resumen del trazado y cota. ``warn``: vigas y pilares que
        cruza el tramo bajo el ratón."""
        r = self.tool.route
        hint = guide.route_hint(self.tool.mode, len(r.points), self.tool.hover)
        show_step(self.step, hint + ("\n" + warn if warn else ""))
        self.status.setText(f"{len(r.lines())} tramos · {r.total_length() / 1000:.2f} m · cota {r.z:.0f} mm"
                            + (f"\n{extra}" if extra else ""))
        if abs(self.height.value() - r.z) > 0.5:
            self.height.blockSignals(True)
            self.height.setValue(r.z)
            self.height.blockSignals(False)

    # protocolo de Gui.Control
    def accept(self):
        """Aceptar = terminar y calcular."""
        self.tool.finish(close=False)
        return True

    def reject(self):
        """Cancelar (o Esc del panel): pregunta antes de tirar lo trazado."""
        keep = True
        if self.tool.route.lines():
            ans = QtWidgets.QMessageBox.question(
                Gui.getMainWindow(), "RedAire", "¿Descartar el trazado?\n\nNo = conservarlo y calcular.",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
            keep = ans != QtWidgets.QMessageBox.Yes
        self.tool.finish(keep=keep, close=False)
        return True

    def getStandardButtons(self):
        """Aceptar (terminar y calcular) y Cancelar."""
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        """Botón «?» (Ayuda) del panel: ficha de la herramienta sin salir de RedAire."""
        from .whatsthis import show
        show(getattr(self, "HELP_CMD", "RedAire_Route"))


def equipment_mouths(doc):
    """Bocas de conducto de los equipos para el imán del trazado: [(punta, sentido de salida)].

    Recuperadores: la punta del cuello de sus cuatro bocas; fancoils de catálogo ya calculados: la boca
    de impulsión y la toma de aire (cara trasera); ventiladores de catálogo con caja (CVHT, CHGT, TD)
    ya calculados: la impulsión y la aspiración; ventiladores sin modelo: su punto (sentido None). Se omiten las bocas de las que ya sale un conducto
    (se sigue desde su final)."""
    ends = []
    for ln, _ in existing_lines(doc):
        ends += [ln[0], ln[1]]

    def free(p):
        return all(math.dist(p, q) > 5.0 for q in ends)
    out = []
    for o in doc.Objects:
        try:
            if objects.proxy_type(o) == "RedAire_Recovery":
                for prt in objects.recovery_ports(o).values():
                    if free(prt.tip):
                        out.append((prt.tip, prt.direction))
            elif getattr(o, "TipoEquipo", "") == "fancoil":
                from .commands import fancoil_frame
                fr = fancoil_frame(o)
                if fr is not None:
                    b = o.Placement.Base
                    ux = fr[2]
                    if free((b.x, b.y, b.z)):
                        out.append(((b.x, b.y, b.z), (ux[0], ux[1], 0.0)))
                    Lf = float(fr[0]["medidas_mm"]["fondo"])              # toma de aire: cara trasera
                    back = (b.x - ux[0] * Lf, b.y - ux[1] * Lf, b.z)
                    if free(back):
                        out.append((back, (-ux[0], -ux[1], 0.0)))
            elif objects.proxy_type(o) == "RedAire_Source":
                from ..core.fan_geom import mouths
                from .commands import fan_frame
                fr = fan_frame(o)
                if fr is not None:
                    box, c, air, _ = fr
                    for _, p, d in mouths(box, c, air):
                        if free(p):
                            out.append((p, d))
                else:                      # ventilador sin modelo (un punto): el conducto engancha a él
                    b = o.Placement.Base
                    if free((b.x, b.y, b.z)):
                        out.append(((b.x, b.y, b.z), None))
        except Exception:
            continue
    return out


class RouteTool:
    """Estado de la herramienta activa: eventos de la vista + Route + dibujo provisional."""

    def __init__(self, doc, view=None, mode: str = "conducto"):
        self.doc = doc
        self.view = view or Gui.ActiveDocument.ActiveView
        self.mode = mode if mode in guide.MODES else "conducto"   # ramal: el primer clic, sobre un conducto
        self.hover = None                 # enganche bajo el ratón (para la frase del modo guiado)
        self.system = last_circuit()
        self.all_lines = existing_lines(doc)
        # solo se engancha a conductos del mismo circuito (y a los que no tienen circuito)
        self.lines_objs = objects.lines_for_system(self.all_lines, self.system)
        from .floors import floors as _floors
        self.route = Route(working_height(), [ln for ln, _ in self.lines_objs], ports=equipment_mouths(doc),
                           levels=[float(f.Cota) for f in _floors(doc)])
        self.mouse = None                 # último punto propuesto (para la longitud tecleada)
        self.temp = None
        self.cb = None
        self.active = True
        self.panel = RoutePanel(self)
        self.cb = self.view.addEventCallback("SoEvent", self.on_event)
        try:
            Gui.Control.showDialog(self.panel)
        except Exception:
            pass
        if self.mode == "ramal" and not self.lines_objs:
            self.message("No hay conductos de este circuito: dibuja antes el conducto principal "
                         "(o cambia el circuito).")
        else:
            self.message("")

    def jump_beams(self) -> int:
        """Si el último tramo choca con vigas, mete el salto por debajo (baja, pasa y sube). Devuelve cuántos."""
        if not getattr(self.panel, "jump", None) or not self.panel.jump.isChecked() or len(self.route.points) < 2:
            return 0
        try:
            from ..core import structure as stc
            from .structure_tool import elements
            els = elements(self.doc)
            if not els:
                return 0
            sp, ck = self.panel.sizes["alto"]
            spd, ckd = self.panel.sizes["diametro"]
            h = sp.value() if ck.isChecked() else (spd.value() if ckd.isChecked() else stc.DEFAULT_H)
            from .floors import clear_table
            fl_ = stc.floor_for(clear_table(self.doc), self.route.points[-1][2])
            pts, _, note = stc.jump_plan(self.route.points[-2], self.route.points[-1], els, h, floor=fl_)
        except Exception:
            return 0
        self.jump_note = note
        self.route.insert_before_last(pts)
        return len(pts) // 4

    def structure_hint(self, q) -> str:
        """Altura libre bajo el conducto y vigas y pilares que cruza el tramo del último punto a q."""
        txt = self._clear_hint(q)
        more = self._beam_hint(q)
        return "\n".join(x for x in (txt, more) if x)

    def _clear_hint(self, q) -> str:
        try:
            from ..core import structure as stc
            from .floors import clear_table
            sp, ck = self.panel.sizes["alto"]
            spd, ckd = self.panel.sizes["diametro"]
            h = sp.value() if ck.isChecked() else (spd.value() if ckd.isChecked() else stc.DEFAULT_H)
            return stc.clearance_hint(q[2], h, stc.floor_for(clear_table(self.doc), q[2]))
        except Exception:
            return ""

    def _beam_hint(self, q) -> str:
        if not self.route.points:
            return ""
        try:
            from ..core import structure as stc
            from .structure_tool import elements
            els = elements(self.doc)
            if not els:
                return ""
            p = self.route.points[-1]
            p = getattr(p, "point", p)
            if abs(p[2] - q[2]) > 1.0:                    # montante: no cruza vigas en planta
                return ""
            return stc.route_hint(p, q, q[2], els)
        except Exception:
            return ""

    # ------------------------------------------------------------ eventos
    def on_event(self, info):
        """Eventos de la vista 3D (API de diccionario de FreeCAD)."""
        if not self.active:
            return
        t = info.get("Type")
        if t == "SoLocation2Event":
            snap = self._snap(info["Position"])
            self.mouse = info["Position"]
            self.hover = snap.kind
            self._draw(snap.point)
            extra = f"{snap.kind}: ({snap.point[0]:.0f}, {snap.point[1]:.0f}, {snap.point[2]:.0f})"
            warn = self.structure_hint(snap.point)
            self.panel.update(extra, warn)
        elif t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN":
            if not self.route.points:            # primer punto en la boca o el final de otro circuito: lo sigue
                self.adopt_circuit(info["Position"])
            snap = self._snap(info["Position"])
            if self.mode == "ramal" and not self.route.points and not guide.starts_branch(snap.kind):
                self.panel.update("El ramal tiene que salir de un conducto: pincha encima de uno.")
                return
            self.route.add(snap)
            jumped = self.jump_beams()
            self.mouse = info["Position"]
            self._draw()
            self.panel.update(f"Punto añadido ({snap.kind})" + (" · aquí saldrá una te" if snap.kind == "en tramo" else "")
                              + (f" · salta {jumped} viga(s) por debajo" if jumped else ""),
                              getattr(self, "jump_note", ""))
            self.jump_note = ""
        elif t == "SoKeyboardEvent" and info.get("State") == "DOWN":
            self.on_key(str(info.get("Key", "")).upper())

    def on_key(self, key: str):
        """Atajos: ejes, montantes, deshacer, terminar; los números van a Longitud."""
        modes = {"X": "x", "Y": "y", "A": "auto", "L": "libre"}
        if key in modes:
            self.panel.axis.setCurrentText(modes[key])
        elif key == "U":
            self.riser(+1)
        elif key == "D":
            self.riser(-1)
        elif key in ("BACKSPACE", "DELETE"):
            self.undo()
        elif key in ("ESCAPE", "RETURN", "ENTER") and not self.panel.length.text():
            self.finish()
        elif len(key) == 1 and (key.isdigit() or key in ".,"):
            self.panel.length.setText(self.panel.length.text() + key)
            self.panel.length.setFocus()

    def _snap(self, pos) -> Snap:
        tol = pixel_size(self.view, pos)
        raw = plane_point(self.view, pos, self.route.z)
        try:                               # enganches de Draft a otros objetos (muros, pilares...)
            sp = Gui.Snapper.snap(pos, lastpoint=App.Vector(*self.route.last) if self.route.last else None,
                                  active=True)
            info = getattr(Gui.Snapper, "snapInfo", None) or {}
            name = info.get("Object", "") if isinstance(info, dict) else ""
            own = name.startswith("RedAire_Trazando") or objects.proxy_type(self.doc.getObject(name)) \
                if name else True
            if sp is not None and not own:       # enganche a un objeto que no es de RedAire
                raw = (sp.x, sp.y, self.route.z)
        except Exception:
            pass
        return self.route.propose(raw, tol)

    def circuit_at(self, p, tol: float):
        """Circuito de lo que hay en ``p`` (a menos de ``tol`` mm): final de un conducto con circuito, boca de un
        recuperador o un extractor / impulsor. "" si no hay nada."""
        def near(q):
            return math.dist((q[0], q[1]), (p[0], p[1])) <= tol and abs(q[2] - p[2]) <= max(tol, 300.0)
        for (a, b), o in self.all_lines:
            c = str(getattr(o, objects.CIRCUIT_PROP, "") or "")
            if c and (near(a) or near(b)):
                return c
        for o in self.doc.Objects:
            try:
                if objects.proxy_type(o) == "RedAire_Recovery":
                    for side, prt in objects.recovery_ports(o).items():
                        if near(prt.tip):
                            return side
                role = str(getattr(o, "FuncionGaraje", "") or "")
                if role and near(tuple(o.Placement.Base)):
                    return "extraccion" if role == "extractor" else (
                        "impulsion" if str(getattr(o, "Local", "")) else "admision")
            except Exception:
                continue
        return ""

    def adopt_circuit(self, pos) -> str:
        """Antes del primer punto: si se pincha en la boca de un equipo o en el final de un conducto de otro
        circuito, el trazado toma ese circuito (y lo dice) en vez de seguir con el último usado."""
        try:
            p = plane_point(self.view, pos, self.route.z)
            c = self.circuit_at(p, max(pixel_size(self.view, pos), 150.0))
        except Exception:
            return ""
        if not c or c == self.system:
            return ""
        self.set_system(c)
        try:
            cb = self.panel.circuit
            cb.blockSignals(True)
            cb.setCurrentIndex(max(cb.findData(c), 0))
            cb.blockSignals(False)
        except Exception:
            pass
        from ..core.model import SYSTEM_LABELS
        self.message(f"Circuito: {SYSTEM_LABELS.get(c, c).lower()}, el de la boca o el conducto donde has pinchado "
                     "(cámbialo arriba si no es este).")
        return c

    # ------------------------------------------------------------ acciones
    def set_system(self, system: str):
        """Cambia el circuito. Antes del primer punto también cambia a qué conductos se engancha."""
        self.system = system
        save_circuit(system)
        if not self.route.points:
            self.lines_objs = objects.lines_for_system(self.all_lines, system)
            self.route.existing = [ln for ln, _ in self.lines_objs]
        else:
            self.message("El circuito se aplica a lo que estás trazando; los enganches siguen los del inicio.")

    def add_length(self, length: float):
        toward = plane_point(self.view, self.mouse, self.route.z) if self.mouse else None
        self.route.add_length(length, toward, pixel_size(self.view, self.mouse) if self.mouse else 0.0)
        self._draw()
        self.panel.update(f"Tramo de {length:.0f} mm")

    def riser(self, sign: int):
        if self.route.last is None:
            self.message("Primero pincha el punto de origen.")
            return
        dz = sign * self.panel.rise.value()
        self.route.change_height(dz)
        self._draw()
        self.panel.update(f"Montante de {dz:+.0f} mm: sigues a la cota {self.route.z:.0f}")

    def to_floor(self, floor):
        """Montante (o cambio de cota si aún no hay puntos) hasta la altura de instalación de otra planta."""
        z = floor.Cota + floor.AlturaInstalacion
        self.set_height(z)
        try:
            self.panel.height.blockSignals(True)
            self.panel.height.setValue(z)
            self.panel.height.blockSignals(False)
        except Exception:
            pass
        self.message(f"En {floor.Label}: trazando a {z:.0f} mm")

    def set_height(self, z: float):
        if self.route.last is not None and abs(z - self.route.z) > 0.5:
            self.route.change_height(z - self.route.z)   # con puntos ya dados: montante
        else:
            self.route.set_height(z)
        _save_height(z)
        self._draw()
        self.panel.update()

    def undo(self):
        self.route.undo()
        self._draw()
        self.panel.update("Deshecho el último punto")

    def message(self, txt: str):
        self.panel.update(txt)

    # ------------------------------------------------------------ dibujo provisional
    def _draw(self, rubber=None):
        """Polilínea trazada (y la goma hasta el ratón) en un objeto temporal."""
        pts = list(self.route.points) + ([rubber] if rubber is not None and self.route.points else [])
        edges = [Part.LineSegment(App.Vector(*a), App.Vector(*b)).toShape()
                 for a, b in zip(pts, pts[1:]) if any(abs(a[i] - b[i]) > 1e-6 for i in range(3))]
        try:
            if self.temp is None:
                self.temp = self.doc.addObject("Part::Feature", "RedAire_Trazando")
                vo = getattr(self.temp, "ViewObject", None)
                if vo is not None:
                    vo.LineColor = (1.0, 0.45, 0.0)
                    vo.LineWidth = 4.0
            self.temp.Shape = Part.makeCompound(edges) if edges else Part.Shape()
        except Exception:
            pass

    # ------------------------------------------------------------ fin
    def finish(self, keep: bool = True, close: bool = True):
        """Crea las líneas, las añade a la red que toque y recalcula (keep=False: descarta)."""
        if not self.active:
            return []
        self.active = False
        try:
            self.view.removeEventCallback("SoEvent", self.cb)
        except Exception:
            pass
        try:
            Gui.Snapper.off()
        except Exception:
            pass
        if self.temp is not None:
            try:
                self.doc.removeObject(self.temp.Name)
            except Exception:
                pass
            self.temp = None
        if close:
            try:
                Gui.Control.closeDialog()
            except Exception:
                pass
        try:                                   # sección elegida en el panel, antes de soltarlo
            size = self.panel.size_rule()
        except Exception:
            size = ("auto", 0.0, 0.0, 0.0)
        try:                                   # el panel no se vuelve a usar
            self.panel.form.deleteLater()
        except Exception:
            pass
        made = []
        if not keep or not self.route.lines():
            return made
        objects.begin(self.doc, "Dibujar conducto")
        forma, w, h, d = size
        for a, b in self.route.lines():
            o = self.doc.addObject("Part::Feature", "Conducto")
            o.Shape = Part.LineSegment(App.Vector(*a), App.Vector(*b)).toShape()
            objects.tag_line(o, self.system)
            if forma != "auto" or w or h or d:
                objects.set_line_size(o, forma, w, h, d)
            made.append(o)
        # si arranca o acaba en una red hecha con líneas seleccionadas, las nuevas van a esa red
        for st in self.route.starts:
            if st.line is not None:
                adopt_lines(self.doc, made, self.lines_objs[st.line][1])
                break
        from .commands import auto_calculate
        try:
            auto_calculate(self.doc)               # dentro del mismo paso: un Ctrl+Z quita el tramo y su cálculo
        finally:
            objects.end(self.doc)
        try:                                   # modo guiado: qué toca ahora
            from . import guide_panel
            _status_bar("RedAire · " + guide.after_route(guide_panel.state(self.doc)))
            guide_panel.refresh()
        except Exception:
            pass
        return made


ACTIVE = []


def _finish_stale(tool, **kw) -> None:
    """Termina la herramienta anterior; si FreeCAD ya cerró su panel o su documento, solo se olvida."""
    try:
        tool.finish(**kw)
    except (RuntimeError, ReferenceError):
        pass


def start(doc=None, view=None, mode: str = "conducto") -> RouteTool:
    """Arranca la herramienta (termina la anterior si seguía abierta).

    ``mode``: ``conducto`` (empieza donde sea) o ``ramal`` (el primer clic tiene que caer sobre un
    conducto, donde saldrá la te)."""
    for t in ACTIVE:
        _finish_stale(t, keep=True)
    ACTIVE.clear()
    tool = RouteTool(doc or App.ActiveDocument, view, mode)
    ACTIVE.append(tool)
    return tool
