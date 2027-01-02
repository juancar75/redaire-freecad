# SPDX-License-Identifier: GPL-3.0-or-later
"""Panel fijo «RedAire · Pasos»: el modo guiado para dibujar una red.

Una lista con los pasos (``core/guide.STEPS``): los hechos con ✓, el que toca resaltado con su
explicación, y cada paso es un botón que lanza su herramienta. Se actualiza solo cada segundo
mirando el documento (equipos, conductos, terminales, si hay cálculo), así que no hay que decirle
nada: basta con ir trabajando. Se abre con el botón «Pasos» de la barra Dibujo y vuelve al activar
RedAire si se dejó abierto (por defecto, sí).
"""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

from ..core import guide
from . import objects
from .qt import QtCore, QtWidgets

PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"
DOCK_PARAM = "PanelPasos"
CHAIN_PARAM = "EncadenarPasos"      # al terminar un paso, se abre solo el siguiente (por defecto, sí)
_DOCK = None            # (QDockWidget, GuidePanel, QTimer)

_EQUIPOS = ("RedAire_Source", "RedAire_Recovery")


_MARKS = {}            # documento → pasos hechos al pulsar su botón (comprobado, informe, bc3)


def mark(doc, key: str) -> None:
    """Marca como hecho un paso que no deja rastro en el modelo (Comprobar CTE, informe, BC3)."""
    if doc is not None:
        _MARKS.setdefault(doc.Name, set()).add(key)
        refresh()


def state(doc) -> dict:
    """Lo que ``core.guide`` necesita saber del documento (sin calcular nada)."""
    st = {"equipos": 0, "lineas": 0, "tes": 0, "terminales": 0, "admision": 0, "calculada": False,
          "silenciadores": 0, "accesorios": 0, "co_detectores": 0, "co_central": 0, "co_paneles": 0, "cuadro_mando": 0,
          "cuadro_bomberos": 0, "garaje_datos": False}
    if doc is None:
        return st
    for k in _MARKS.get(doc.Name, ()):
        st[k] = True
    try:                                      # garaje: calcular sin repartir el caudal exigido no basta
        from . import ambientes
        if ambientes.current(doc) in ("garaje", "zonas_comunes", "ventilacion_viviendas"):
            st.setdefault("repartido", False)
    except Exception:
        pass
    try:
        from . import floors as fl
        fls = fl.floors(doc)
        st["plantas"] = len(fls)
        if any(getattr(f, "CapasAsBuilt", "") not in ("", "{}") for f in fls):
            st["asbuilt_capas"] = True
        if any(getattr(f, "Alineada", "") for f in fls):
            st["plantas_alineadas"] = True
        if any(getattr(f, "CapasArq", "") for f in fls):
            st["plano_reconocido"] = True
        st["garaje_natural"] = bool(fls) and all(str(getattr(f, "Ventilacion", "")) == "natural" for f in fls)
        st["garaje_datos"] = bool(fls) and all(
            int(getattr(f, "Plazas", 0) or 0) > 0 and float(getattr(f, "SuperficieUtil", 0) or 0) > 0
            and float(getattr(getattr(f, "AlturaLibre", 0), "Value", getattr(f, "AlturaLibre", 0)) or 0) > 0
            for f in fls)
    except Exception:
        pass
    for o in doc.Objects:
        t = objects.proxy_type(o)
        if getattr(o, "TrazadoDe", ""):                      # gimnasio: dibujado por «Trazar local»
            st["trazados"] = st.get("trazados", 0) + 1
        if getattr(o, "RedAireAsBuilt", ""):                 # as-built: tramos y rejillas sacados del plano
            st["asbuilt_lineas"] = st.get("asbuilt_lineas", 0) + 1
        if t == "RedAire_ExtraLoss" and getattr(o, "Silenciador", "no") not in ("no", ""):
            st["silenciadores"] += 1
        if t == "RedAire_ExtraLoss" and getattr(o, "Tipo", "") == "compuerta cortafuegos" \
                and not getattr(o, "RedAireSectorizacion", False):
            st["cf_mano"] = st.get("cf_mano", 0) + 1          # puesta a mano (imán)
        elif t == "RedAire_CODetector":
            el = objects.co_element(o)
            st["co_central" if el == "central" else "co_paneles" if el == "panel de alarma" else "co_detectores"] += 1
        elif t == "RedAire_Structure":
            st["estructura"] = st.get("estructura", 0) + 1
        elif t == "RedAire_GarageZone":
            st["zonas_garaje"] = st.get("zonas_garaje", 0) + 1
        elif t == "RedAire_FireZone":
            st["zonas_incendio"] = st.get("zonas_incendio", 0) + 1
        elif t == "RedAire_FloorSlope":
            st["pendientes"] = st.get("pendientes", 0) + 1
        elif t == "RedAire_FanRoom":
            st["salas_ventiladores"] = st.get("salas_ventiladores", 0) + 1
        elif t == "RedAire_Network" and getattr(o, "ConductosEI", None):
            st["conductos_ei"] = st.get("conductos_ei", 0) + len(o.ConductosEI)
        elif t == "RedAire_ClimaLocal":
            st["locales_clima"] = st.get("locales_clima", 0) + 1
            if hasattr(o, "Ventanas"):                       # sacado con «Locales del plano»
                st["locales_del_plano"] = st.get("locales_del_plano", 0) + 1
        elif t == "RedAire_DwellingRoom":
            st["locales_vivienda"] = st.get("locales_vivienda", 0) + 1
        elif t == "RedAire_Room":
            st["locales"] = st.get("locales", 0) + 1
            from . import zonas
            humo = zonas.kind_of(o) in ("escalera_protegida", "vestibulo")     # sin extractor (DB-SI anejo A)
            st["locales_mec"] = st.get("locales_mec", 0) + (0 if getattr(o, "VentilacionNatural", False) or humo
                                                            else 1)
            if zonas.uses_recovery(o):
                st["locales_rec"] = st.get("locales_rec", 0) + 1
            elif zonas.fan_pair(o):                 # sin recuperador: impulsor y extractor
                st["locales_par"] = st.get("locales_par", 0) + 1
            if zonas.kind_of(o) not in zonas.L.RECOVERY_KINDS and \
                    not (humo and str(getattr(o, "ProteccionHumo", "")) != "conductos"):
                st["locales_aporte"] = st.get("locales_aporte", 0) + 1   # necesitan rejillas de aporte
            if getattr(o, "Tipo", "") != "Otro local" or float(getattr(o, "Renovaciones", 0) or 0) > 0:
                st["locales_tipo"] = st.get("locales_tipo", 0) + 1
        elif t == "RedAire_NoisePoint":
            st["ruido"] = st.get("ruido", 0) + 1
        elif t == "RedAire_FanPanel":
            st["cuadro_bomberos" if getattr(o, "TipoCuadro", "") == "bomberos" else "cuadro_mando"] += 1
        if t == "RedAire_Source" and str(getattr(o, "FuncionGaraje", "")) == "extractor":
            st["extractores"] = st.get("extractores", 0) + 1
            if str(getattr(o, "SalidaAire", "sin decir") or "sin decir") != "sin decir":
                st["salidas"] = st.get("salidas", 0) + 1
        if t == "RedAire_Source" and list(getattr(o, "AccesoriosMontaje", []) or []):
            st["accesorios"] += 1
        if t == "RedAire_NaturalOpening" or getattr(o, "FuncionGaraje", "") == "impulsor":
            st["admision"] += 1                 # garaje: admisión natural o impulsor
        if getattr(o, "FuncionGaraje", "") == "impulsor" and str(getattr(o, "Local", "")):
            st["impulsores_local"] = st.get("impulsores_local", 0) + 1   # zonas comunes: impulsor de una sala
        if hasattr(o, "Forjados") and hasattr(o, "CotaCubierta"):
            st["verticales"] = st.get("verticales", 0) + 1
        if t == "RedAire_Recovery":
            st["recuperadores"] = st.get("recuperadores", 0) + 1
        if getattr(o, "FuncionGaraje", "") == "impulsor":
            st["impulsores"] = st.get("impulsores", 0) + 1         # garaje: admisión mecánica
        if t == "RedAire_Source" and getattr(o, "TipoEquipo", "") == "fancoil":
            st["fancoils"] = st.get("fancoils", 0) + 1
        if t in _EQUIPOS and getattr(o, "FuncionGaraje", "") != "impulsor":
            st["equipos"] += 1
        elif t == "RedAire_Terminal":
            st["terminales"] += 1
        if t == "RedAire_Network":
            st["redes"] = st.get("redes", 0) + 1
            st["redes_flex"] = st.get("redes_flex", 0) + (1 if getattr(o, "FlexibleDifusores", False) else 0)
        if t == "RedAire_Network" and o.Name in objects.RESULTS:
            st["calculada"] = True
            res = objects.RESULTS[o.Name][1]
            st["tes"] += sum(1 for f in getattr(res, "fittings", {}).values()
                             if getattr(f, "kind", "") == "derivacion")
    if st.get("locales") and st.get("locales_tipo", 0) == st["locales"]:
        st["locales_datos"] = True                # todos los locales con su tipo elegido
    if st.get("locales") and not st.get("locales_mec"):
        st["todos_naturales"] = True              # sin extractor en ningún local: no hay red que dibujar
    try:
        from .route_tool import existing_lines
        lns = existing_lines(doc)
        # los arranques de 600 mm que deja el recuperador en sus bocas no son conducto dibujado
        st["lineas"] = sum(1 for _ln, o in lns if not str(getattr(o, "Name", "")).startswith("Arranque"))
        st["montantes"] = sum(1 for (a, b), _o in lns if abs(a[2] - b[2]) > 1000.0)
    except Exception:
        pass
    return st


def _ambiente(doc) -> str:
    """Ambiente del documento ("" sin documento o sin ambiente)."""
    if doc is None:
        return ""
    try:
        from . import ambientes
        return ambientes.current(doc)
    except Exception:
        return ""


def _run(cmd: str) -> None:
    """Lanza el comando de FreeCAD de un paso."""
    try:
        Gui.runCommand(cmd)
    except Exception:
        from .commands import COMMANDS
        if cmd in COMMANDS:
            COMMANDS[cmd].Activated()


class GuidePanel:
    """Contenido del panel: un botón por paso y la explicación del que toca."""

    def __init__(self):
        self.form = w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        head = QtWidgets.QLabel("<b>Dibujar una red, paso a paso</b><br>"
                                "Pulsa el paso resaltado. Se marca solo cuando está hecho.")
        head.setWordWrap(True)
        lay.addWidget(head)
        self.head = head
        self.box = QtWidgets.QVBoxLayout()          # botones de los pasos (cambian con el ambiente)
        lay.addLayout(self.box)
        self.buttons = []
        self.steps = None
        self.help = QtWidgets.QLabel()
        self.help.setWordWrap(True)
        self.help.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px;"
                                " padding: 6px; color: #3a2a00; }")
        lay.addWidget(self.help)
        self.chain = QtWidgets.QCheckBox("Encadenar pasos: al terminar uno, se abre solo el siguiente")
        self.chain.setToolTip("Para ir más rápido: cuando un paso queda hecho y cierras su herramienta, RedAire "
                              "lanza la del paso siguiente (te sigue preguntando lo que necesita). Desmárcalo para "
                              "ir pulsando tú cada paso.")
        try:
            self.chain.setChecked(App.ParamGet(PARAMS).GetBool(CHAIN_PARAM, True))
        except Exception:
            self.chain.setChecked(True)
        self.chain.toggled.connect(self._chain_changed)
        lay.addWidget(self.chain)
        lay.addStretch(1)
        self.last = None
        self.prev = ("", "")                        # (documento, paso que tocaba) para encadenar
        self.pending = None                         # paso que se lanzará al cerrar la herramienta abierta
        self.refresh(App.ActiveDocument)

    def _chain_changed(self, on):
        try:
            App.ParamGet(PARAMS).SetBool(CHAIN_PARAM, bool(on))
        except Exception:
            pass
        if not on:
            self.pending = None

    def _busy(self) -> bool:
        """Hay una herramienta abierta (panel de tareas) o un cuadro modal: no se lanza nada encima."""
        try:
            if Gui.Control.activeDialog():
                return True
        except Exception:
            pass
        try:
            return QtWidgets.QApplication.activeModalWidget() is not None
        except Exception:
            return False

    def _launch_pending(self, doc):
        """Lanza el paso encadenado cuando ya no hay ninguna herramienta abierta (mismo documento)."""
        if self.pending is None or doc is None:
            return
        name, step = self.pending
        if name != doc.Name or not self.chain.isChecked():
            self.pending = None
            return
        if self._busy() or not self.form.isVisible():   # solo con el panel a la vista (y nada abierto encima)
            return
        self.pending = None
        try:
            Gui.getMainWindow().statusBar().showMessage(f"RedAire · Pasos encadenados: {step.title}", 8000)
        except Exception:
            pass
        _run(step.command)

    def _build_buttons(self, steps):
        """Un botón por paso (se rehacen al cambiar de ambiente: garaje tiene sus pasos)."""
        for r in getattr(self, "rows", []):
            self.box.removeWidget(r)
            r.deleteLater()
        self.buttons, self.rows = [], []
        from .whatsthis import help_button
        for s in steps:
            row = QtWidgets.QWidget()
            hl = QtWidgets.QHBoxLayout(row)
            hl.setContentsMargins(0, 0, 0, 0)
            b = QtWidgets.QPushButton()
            b.setMinimumHeight(30)
            b.setStyleSheet("text-align: left; padding: 4px 8px;")
            b.setToolTip(s.help)
            b.redaire_command = s.command           # para el modo «?»: señalar el paso abre su ficha
            b.clicked.connect(lambda _=False, c=s.command: _run(c))
            hl.addWidget(b, 1)
            hl.addWidget(help_button(s.command))
            self.box.addWidget(row)
            self.buttons.append(b)
            self.rows.append(row)
        self.steps = steps

    def refresh(self, doc):
        """Marca hechos, resalta el siguiente y pone su explicación (solo si algo cambió)."""
        st = state(doc)
        amb = _ambiente(doc)
        key = (amb,) + tuple(sorted(st.items()))
        if key == self.last:
            self._launch_pending(doc)
            return
        self.last = key
        steps = guide.steps_for(amb)
        if steps is not self.steps:
            self._build_buttons(steps)
            self.head.setText("<b>Garaje, paso a paso</b><br>" if amb == "garaje" else
                              "<b>As-built de garaje, paso a paso</b><br>" if amb == "asbuilt_garaje" else
                              "<b>Dibujar una red, paso a paso</b><br>")
            self.head.setText(self.head.text() + "Pulsa el paso resaltado. Se marca solo cuando está hecho.")
        done = guide.done_steps(st)
        nxt = guide.next_step(st, amb)
        name = getattr(doc, "Name", "")
        if self.chain.isChecked() and doc is not None and self.prev[0] == name:
            ch = guide.chained(self.prev[1], st, amb)
            if ch is not None:
                self.pending = (name, ch)
        self.prev = (name, nxt.key)
        for i, (s, b) in enumerate(zip(steps, self.buttons), 1):
            mark = "✓" if done[s.key] else ("➜" if s.key == nxt.key else "○")
            b.setText(f"{mark}  {i}. {s.title}" + ("  (si hay)" if s.optional else ""))
            b.setStyleSheet("text-align: left; padding: 4px 8px;"
                            + (" font-weight: bold; background: #ffd27a;" if s.key == nxt.key else "")
                            + (" color: #2e7d32;" if done[s.key] else ""))
        if doc is None:
            self.help.setText("Abre o crea un documento para empezar.")
        else:
            self.help.setText(f"<b>Ahora:</b> {nxt.title}.<br>{nxt.help}")
        self._launch_pending(doc)


def _build_dock():
    """Crea el panel fijo a la derecha y el temporizador que lo mantiene al día."""
    global _DOCK
    mw = Gui.getMainWindow()
    panel = GuidePanel()
    dock = QtWidgets.QDockWidget("RedAire · Pasos", mw)
    dock.setObjectName("RedAirePasos")
    dock.setWidget(panel.form)
    mw.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock)
    timer = QtCore.QTimer(dock)
    timer.timeout.connect(lambda: dock.isVisible() and panel.refresh(App.ActiveDocument))
    timer.start(1000)

    def visible(v):
        try:
            App.ParamGet(PARAMS).SetBool(DOCK_PARAM, bool(v))
        except Exception:
            pass
    dock.visibilityChanged.connect(visible)
    _DOCK = (dock, panel, timer)
    return _DOCK


def start():
    """Abre (o trae delante) el panel de pasos."""
    if _DOCK is None:
        _build_dock()
    dock, panel, _ = _DOCK
    panel.last = None
    panel.refresh(App.ActiveDocument)
    dock.show()
    dock.raise_()
    return panel


def refresh():
    """Refresca el panel si está abierto (tras trazar, sin esperar al temporizador)."""
    if _DOCK is not None:
        _DOCK[1].refresh(App.ActiveDocument)


def show_if_wanted():
    """Al activar RedAire: el panel de pasos vuelve si estaba abierto (por defecto, sí)."""
    try:
        if App.ParamGet(PARAMS).GetBool(DOCK_PARAM, True):
            start()
    except Exception:
        pass
