# SPDX-License-Identifier: GPL-3.0-or-later
"""Herramienta *Compuerta cortafuegos (imán)*: acercas la compuerta a un conducto y se pega a su eje.

Guiada como las rejillas con imán (regla de Juancar «Acompaña siempre al técnico»):
  - La compuerta «fantasma» sigue al ratón pegada al eje del tramo calculado más cercano. Si ese tramo pasa por
    un muro de sector, la pared de un local de riesgo especial o un forjado sectorizador a menos de
    ``core.fire.SNAP_CROSS_MM``, salta a ese paso y toma su EI (lo mismo que busca «Sectorización»).
  - Color: verde = paso por un sector con su EI; ámbar = se puede, pero falta la EI (la eliges arriba);
    rojo = no se pone (sección ≤ 50 cm², SI 1 3.2, o ya hay otra compuerta a menos de 300 mm).
  - El panel dice al momento el tramo, su medida y caudal, la compuerta de catálogo que va (KOOLAIR FDR-3G
    circular o FDS-3G rectangular, core/fire_dampers.py) con su ΔP y velocidad, y la EI.
  - Clic: la compuerta queda puesta (pérdida adicional «compuerta cortafuegos», CF-…, con *ResistenciaFuego*);
    su ΔP la pone el cálculo desde el catálogo. Retroceso deshace la última; Esc, Enter o Aceptar termina y
    calcula.
"""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui
import Part

from ..core import fire, fire_dampers, guide
from . import objects
from .qt import QtWidgets
from .route_tool import SNAP_PX, keys_label, plane_point, show_step, step_label, working_height

COLORS = {"ok": (0.16, 0.78, 0.42), "aviso": (1.0, 0.68, 0.1), "mal": (0.9, 0.2, 0.16)}
RATINGS = ("del sector", "EI 60", "EI 90", "EI 120", "EI 180")
KEYS = "Teclas: Retroceso deshace la última · Enter o Esc termina y calcula"


def _flow(ref) -> float:
    """Caudal del tramo (m³/h) del último cálculo."""
    net_name, (_k, sid) = ref
    res = objects.RESULTS.get(net_name)
    try:
        return float(res[1].segments[sid].q or 0.0)
    except Exception:
        return 0.0


def _smoke(doc, ref) -> bool:
    """¿El tramo es de una red de humos de garaje? (allí no van compuertas: core/fire_duct.py)."""
    try:
        from .fire_duct_tool import is_smoke
        n = doc.getObject(ref[0])
        return n is not None and is_smoke(n)
    except Exception:
        return False


def existing(doc):
    """Puntos de las compuertas cortafuegos ya puestas (a mano o por «Sectorización»)."""
    from .fire_tool import _existing
    return [tuple(o.Placement.Base) for o in _existing(doc)]


def make_damper(doc, sn, rating: str):
    """Compuerta cortafuegos en el punto del imán, con su EI y el rótulo CF-nn siguiente."""
    from .fire_tool import _existing
    k = len(_existing(doc)) + 1
    where = sn.crossing.element if sn.crossing is not None else sn.duct
    d = objects.make_extra_loss(App.Vector(*sn.point), 0.0, f"Cortafuegos {rating} (i↔o) · {where}", doc,
                                kind="compuerta cortafuegos")
    d.Label = f"CF-{k:02d}"
    d.addProperty("App::PropertyString", "ResistenciaFuego", "Sectorización", f"Resistencia exigida ({fire.SOURCE})")
    d.ResistenciaFuego = f"{rating} (i↔o)" if rating != "PENDIENTE" else "PENDIENTE"
    return d


class DamperPanel:
    """Panel: EI, lo que va en el punto del ratón y terminar."""

    def __init__(self, tool):
        self.tool = tool
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · compuerta cortafuegos con imán")
        lay = QtWidgets.QFormLayout(w)
        self.step = step_label()
        lay.addRow(self.step)
        lay.addRow(keys_label(KEYS))
        self.rating = QtWidgets.QComboBox()
        self.rating.addItems(list(RATINGS))
        self.rating.setToolTip("«del sector»: la EI del muro, pared o forjado que atraviesa (capa EI 90, planta o "
                               "local de riesgo especial). Si no hay sector, elige la EI del elemento.")
        self.rating.currentIndexChanged.connect(lambda *_: tool.refresh())
        lay.addRow("Resistencia (EI t, i↔o)", self.rating)
        self.info = QtWidgets.QLabel("")
        self.info.setWordWrap(True)
        lay.addRow(self.info)
        undo = QtWidgets.QPushButton("Deshacer la última (Retroceso)")
        undo.clicked.connect(tool.undo)
        lay.addRow(undo)
        end = QtWidgets.QPushButton("✔ Terminar y calcular la red")
        end.setMinimumHeight(30)
        end.clicked.connect(lambda: tool.finish(force_calc=True))
        lay.addRow(end)

    def chosen_rating(self, sn) -> str:
        """EI que se pone: la elegida o, con «del sector», la del elemento (PENDIENTE si no la hay)."""
        r = self.rating.currentText()
        return (sn.rating if sn is not None else "PENDIENTE") if r == "del sector" else r

    def show(self, sn, placed: int, model: str = "", detail: str = ""):
        status = getattr(sn, "status", None)
        reason = getattr(sn, "reason", "")
        if sn is not None and status == "aviso" and self.chosen_rating(sn) != "PENDIENTE":
            status, reason = "ok", reason.split(":")[0] + f": {self.chosen_rating(sn)} elegida"
        show_step(self.step, getattr(self.tool, "why", "") or
                  guide.damper_hint(placed, status, reason, model, bool(self.tool.ducts)))
        try:
            Gui.getMainWindow().statusBar().showMessage("RedAire · Compuerta cortafuegos: " + self.step.text())
        except Exception:
            pass
        self.info.setText(detail + f"<br><small>{placed} compuerta(s) puestas</small>")
        return status

    def accept(self):
        self.tool.finish(close=False)
        return True

    def reject(self):
        self.tool.finish(close=False)
        return True

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        from .whatsthis import show
        show("RedAire_FireDamper")


class DamperTool:
    def __init__(self, doc, view=None):
        from .commands import auto_calculate
        from .fire_tool import _ducts, find_walls
        self.doc = doc
        self.view = view or Gui.ActiveDocument.ActiveView
        auto_calculate(doc, show=False)
        self.ducts = _ducts(doc)
        self.why = ""                                 # sin conductos calculados: por qué, para decírselo
        if not self.ducts:
            from .commands import _networks
            pend = [f"{n.Label}: {n.Estado}" for n in _networks(doc) if n.Name not in objects.RESULTS]
            self.why = ("La red aún no está calculada (" + "; ".join(pend) + "). Pon sus rejillas con «Colocar y "
                        "conectar» y vuelve aquí: la compuerta se pega a un conducto calculado.") if pend else ""
        self.walls, self.slabs = find_walls(doc)
        self.z = working_height()
        self.snap = None
        self.status = None
        self.model = ""
        self.mouse = None
        self.placed = []
        self.temp = None
        self.active = True
        self.panel = DamperPanel(self)
        self.cb = self.view.addEventCallback("SoEvent", self.on_event)
        try:
            Gui.Control.showDialog(self.panel)
        except Exception:
            pass
        self.panel.show(None, 0)

    def compute(self, pos):
        if pos is None or not self.ducts:
            return None
        a = self.view.getPoint(*pos)
        b = self.view.getPoint(pos[0] + 3 * SNAP_PX, pos[1])
        tol = max((b - a).Length, 1.0)
        x = plane_point(self.view, pos, self.z)
        return fire.damper_snap(self.ducts, self.walls, self.slabs, x, tol, existing(self.doc))

    def refresh(self):
        sn = self.snap = self.compute(self.mouse)
        detail = "Acerca el ratón a un conducto."
        self.model = ""
        if sn is not None:
            q = _flow(sn.ref)
            dm = fire_dampers.select(sn.shape, sn.a, sn.b, q)
            self.model = dm.label
            dp = f"{dm.dp:.1f} Pa" if dm.dp is not None else "PENDIENTE"
            detail = (f"<b>{sn.duct}</b>: {sn.size}, {q:.0f} m³/h<br>Compuerta: <b>{dm.label}</b>, ΔP {dp}, "
                      f"{dm.v:.1f} m/s · {self.panel.chosen_rating(sn)} (i↔o)"
                      + (f"<br>⚠ {dm.warning}" if dm.warning else "")
                      + f"<br><small>{fire.SOURCE}</small>")
            if _smoke(self.doc, sn.ref) and sn.status != "mal":
                sn.status = "aviso"
                sn.reason = ("red de humos de garaje: al cruzar sector va conducto EI 60 (DB-SI SI 3-8 c), no "
                             "compuerta, que cerraría la extracción de humos; usa «Conducto EI (foseado)»")
                detail = "⚠ " + sn.reason + "<br>" + detail
        self.status = self.panel.show(sn, len(self.placed), self.model, detail)
        self._draw()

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
        elif t == "SoKeyboardEvent" and info.get("State") == "DOWN":
            k = str(info.get("Key", "")).upper()
            if k in ("BACKSPACE", "DELETE"):
                self.undo()
            elif k in ("ESCAPE", "RETURN", "ENTER"):
                self.finish()

    def place(self):
        sn = self.snap
        if sn is None:
            return None
        if self.status == "mal":
            show_step(self.panel.step, "No se ha puesto: " + guide.damper_hint(len(self.placed), "mal", sn.reason))
            return None
        objects.begin(self.doc, "Compuerta cortafuegos")
        d = make_damper(self.doc, sn, self.panel.chosen_rating(sn))
        self.doc.recompute()
        objects.end(self.doc)
        self.placed.append(d)
        self.refresh()
        return d

    def undo(self):
        if not self.placed:
            return
        d = self.placed.pop()
        try:
            self.doc.removeObject(d.Name)
        except Exception:
            pass
        self.refresh()

    def _draw(self):
        sn = self.snap
        try:
            if self.temp is None:
                self.temp = self.doc.addObject("Part::Feature", "RedAire_ImanCF")
            if sn is None:
                self.temp.Shape = Part.Shape()
                return
            s = max(sn.a, sn.b or sn.a) + 2 * 60.0              # cuerpo + marco, en planta
            p = App.Vector(*sn.point)
            box = Part.makeBox(s, s, s, p - App.Vector(s / 2, s / 2, s / 2))
            self.temp.Shape = box
            vo = getattr(self.temp, "ViewObject", None)
            if vo is not None:
                col = COLORS[self.status or sn.status]
                vo.ShapeColor = col
                vo.LineColor = col
                vo.Transparency = 40
        except Exception:
            pass

    def finish(self, close: bool = True, force_calc: bool = False):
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
        if close:
            try:
                Gui.Control.closeDialog()
            except Exception:
                pass
        try:
            self.panel.form.deleteLater()
        except Exception:
            pass
        if self.placed or force_calc:
            from .commands import auto_calculate
            auto_calculate(self.doc)
            try:
                from . import guide_panel
                guide_panel.refresh()
            except Exception:
                pass


ACTIVE = []


def start(doc=None, view=None) -> DamperTool:
    for t in ACTIVE:
        try:
            t.finish()
        except (RuntimeError, ReferenceError):
            pass
    ACTIVE.clear()
    tool = DamperTool(doc or App.ActiveDocument, view)
    ACTIVE.append(tool)
    return tool
