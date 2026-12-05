# SPDX-License-Identifier: GPL-3.0-or-later
"""Bloquear el ancho, el alto o la medida entera de tramos ya calculados y recalcular, como en EasyDuct, guiado:

  1. Pincha el tramo (o varios: cada clic añade uno; Retroceso quita el último).
  2. Marca el candado del ancho, del alto (o los dos, o el diámetro), escribe la medida y «Aplicar y recalcular»:
     RedAire calcula la otra cota con ese bloqueo.
«Liberar» devuelve los tramos al dimensionado automático. Esc termina. Cada aplicación es un paso de Ctrl+Z.
Los bloqueos se guardan en la propiedad MedidasFijas de la red ('500x?', '?x300', '500x300', 'Ø250')."""
from __future__ import annotations

import math

import FreeCAD as App
import FreeCADGui as Gui

from ..core.model import seg_key
from . import objects
from .qt import QtWidgets
from .route_tool import keys_label, plane_point, show_step, step_label

STEPS = {
    "elegir": "Paso 1 de 2 · Pincha el TRAMO cuya medida quieres bloquear (cada clic añade otro).",
    "medida": "Paso 2 de 2 · Marca el candado del ANCHO o del ALTO (o los dos), escribe la medida y pulsa "
              "«Aplicar y recalcular». La otra cota la calcula RedAire. Puedes pinchar más tramos.",
}
KEYS = "Teclas: Retroceso quita el último tramo · Esc termina"
TOL = 600.0          # mm en planta para coger un tramo con el clic


def lock_label(w=None, h=None, d=None) -> str:
    """Texto de MedidasFijas para lo bloqueado ('' = libre)."""
    if d:
        return f"Ø{d:.0f}"
    if w and h:
        return f"{w:.0f}x{h:.0f}"
    if w:
        return f"{w:.0f}x?"
    if h:
        return f"?x{h:.0f}"
    return ""


def segments(doc):
    """[(red, p1, p2, resultado del tramo)] de todas las redes calculadas."""
    out = []
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        for s in res.segments.values():
            out.append((n, net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz, s))
    return out


def nearest(doc, p):
    """Tramo calculado más cercano al punto p (mm) en planta, o None. Si hay tramos uno encima de otro (varias
    plantas), gana el más cercano a la cota del clic (la de la planta activa)."""
    best = None
    for n, a, b, s in segments(doc):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 < 1e-6 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
        q = (a[0] + t * dx, a[1] + t * dy, a[2] + t * (b[2] - a[2]))
        d = math.hypot(p[0] - q[0], p[1] - q[1])
        score = d + 0.5 * abs(p[2] - q[2])
        if d <= TOL and (best is None or score < best[0]):
            best = (score, (n, a, b))
    return best[1] if best else None


def current(doc, pick):
    """Resultado actual del tramo elegido (por sus extremos: sobrevive a la renumeración del cálculo)."""
    n, a, b = pick
    k = seg_key(a, b)
    for n2, a2, b2, s in segments(doc):
        if n2 is n and seg_key(a2, b2) == k:
            return s
    return None


class LockPanel:
    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Close | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        from .whatsthis import show
        show("RedAire_LockSize")

    def reject(self):
        self.tool.finish()
        return True

    def accept(self):
        return self.reject()

    def __init__(self, tool):
        self.tool = tool
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · bloquear medida")
        lay = QtWidgets.QVBoxLayout(w)
        self.step = step_label()
        lay.addWidget(self.step)
        lay.addWidget(keys_label(KEYS))
        self.picked = QtWidgets.QLabel("")
        self.picked.setWordWrap(True)
        lay.addWidget(self.picked)
        grid = QtWidgets.QGridLayout()
        lay.addLayout(grid)
        self.vals, self.locks = {}, {}
        for r, (k, txt) in enumerate((("ancho", "Ancho (mm)"), ("alto", "Alto (mm)"), ("diametro", "Diámetro (mm)"))):
            sp = QtWidgets.QSpinBox()
            sp.setRange(0, 5000)
            sp.setSingleStep(50)
            cb = QtWidgets.QCheckBox("🔒 bloquear")
            cb.toggled.connect(lambda on, k=k: tool.on_lock(k, on))
            grid.addWidget(QtWidgets.QLabel(txt), r, 0)
            grid.addWidget(sp, r, 1)
            grid.addWidget(cb, r, 2)
            self.vals[k], self.locks[k] = sp, cb
        row = QtWidgets.QHBoxLayout()
        self.apply = QtWidgets.QPushButton("Aplicar y recalcular")
        self.apply.clicked.connect(tool.apply)
        self.free = QtWidgets.QPushButton("Liberar (lo calcula RedAire)")
        self.free.clicked.connect(lambda: tool.apply(free=True))
        row.addWidget(self.apply)
        row.addWidget(self.free)
        lay.addLayout(row)
        self.info = QtWidgets.QLabel("")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)


class LockTool:
    def __init__(self, doc, view=None):
        self.doc = doc
        self.view = view or Gui.ActiveDocument.ActiveView
        self.picks = []                          # [(red, p1, p2)]
        self.mark = None
        self.panel = LockPanel(self)
        self.cb = self.view.addEventCallback("SoEvent", self.on_event)
        try:
            Gui.Control.closeDialog()
            Gui.Control.showDialog(self.panel)
        except Exception:
            pass
        self.refresh()

    def refresh(self, done: str = ""):
        p = self.panel
        rows = []
        for pk in self.picks:
            s = current(self.doc, pk)
            if s is None:
                continue
            sec = s.section.label() if s.section is not None else "sin medida"
            what = {"medida": "medida bloqueada", "ancho": "ancho bloqueado", "alto": "alto bloqueado"}.get(
                getattr(s, "lock", ""), "")
            rows.append(f"{s.id}: {sec}" + (f" ({what})" if what else "") + f", {s.v:.1f} m/s".replace(".", ","))
        p.picked.setText("Tramos: " + "; ".join(rows) if rows else "")
        show_step(p.step, (done + " " if done else "") + STEPS["medida" if self.picks else "elegir"])
        for b in (p.apply, p.free):
            b.setEnabled(bool(self.picks))
        self._draw_mark()

    def on_lock(self, key, on):
        p = self.panel
        if on and key == "diametro":
            for k in ("ancho", "alto"):
                p.locks[k].setChecked(False)
        elif on:
            p.locks["diametro"].setChecked(False)

    def add(self, pick):
        if pick is None:
            show_step(self.panel.step, "Ahí no hay ningún tramo calculado (calcula antes la red). "
                      + STEPS["elegir" if not self.picks else "medida"])
            return
        k = (pick[0].Name, seg_key(pick[1], pick[2]))
        if any((n.Name, seg_key(a, b)) == k for n, a, b in self.picks):
            return
        self.picks.append(pick)
        if len(self.picks) == 1:                  # rellena con la medida actual
            s = current(self.doc, pick)
            sec = getattr(s, "section", None)
            p = self.panel
            if sec is not None:
                if sec.shape == "circular":
                    p.vals["diametro"].setValue(int(sec.a))
                else:
                    p.vals["ancho"].setValue(int(sec.a))
                    p.vals["alto"].setValue(int(sec.b))
        self.refresh()

    def label(self) -> str:
        p = self.panel
        on = {k: p.locks[k].isChecked() and p.vals[k].value() > 0 for k in p.locks}
        return lock_label(p.vals["ancho"].value() if on["ancho"] else None,
                          p.vals["alto"].value() if on["alto"] else None,
                          p.vals["diametro"].value() if on["diametro"] else None)

    def apply(self, free: bool = False):
        lab = "" if free else self.label()
        if not self.picks:
            return None
        if not free and not lab:
            show_step(self.panel.step, "Marca al menos un candado (ancho, alto o diámetro) con su medida. "
                      + STEPS["medida"])
            return None
        from .commands import auto_calculate
        with objects.undo_step(self.doc, "Liberar medida" if free else "Bloquear medida"):
            for n, a, b in self.picks:
                objects.set_lock(n, a, b, lab)
            auto_calculate(self.doc, show=False)
        from ..core.section import lock_text
        what = lock_text(lab)
        done = (f"Liberados {len(self.picks)} tramos." if free else
                f"{what[0].upper() + what[1:]}" + (f" ({lab})" if what == "medida bloqueada" else "")
                + f" en {len(self.picks)} tramos. Calculado.")
        self.refresh(done)
        App.Console.PrintMessage("RedAire: " + done + "\n")
        return lab

    def on_event(self, info):
        t = info.get("Type")
        if t == "SoKeyboardEvent" and info.get("State") == "DOWN":
            k = str(info.get("Key", "")).upper()
            if k == "ESCAPE":
                self.finish()
            elif k == "BACKSPACE" and self.picks:
                self.picks.pop()
                self.refresh()
            return
        if not (t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN"):
            return
        pos = info["Position"]
        hit = None
        try:
            oi = self.view.getObjectInfo(pos)
            if oi:
                hit = (oi["x"], oi["y"], oi["z"])
        except Exception:
            pass
        if hit is None:
            from .commands import _work_point_z
            hit = plane_point(self.view, pos, _work_point_z(self.doc))
        self.add(nearest(self.doc, hit))

    def _draw_mark(self):
        """Tramos elegidos resaltados (objeto temporal, no entra en deshacer ni se guarda)."""
        import Part
        edges = [Part.LineSegment(App.Vector(*a), App.Vector(*b)).toShape() for _n, a, b in self.picks]
        if not edges:
            self._clear_mark()
            return
        if self.mark is None:
            self.mark = self.doc.addObject("Part::Feature", "RedAire_TramosElegidos")
            try:
                self.mark.ViewObject.LineColor = (0.95, 0.75, 0.0)
                self.mark.ViewObject.LineWidth = 6
            except Exception:
                pass
        self.mark.Shape = Part.makeCompound(edges)

    def _clear_mark(self):
        if self.mark is not None:
            try:
                self.doc.removeObject(self.mark.Name)
            except Exception:
                pass
            self.mark = None

    def finish(self):
        self._clear_mark()
        try:
            self.view.removeEventCallback("SoEvent", self.cb)
        except Exception:
            pass
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass


def start(doc=None, view=None):
    doc = doc or App.ActiveDocument
    from .commands import auto_calculate
    if not any(objects.proxy_type(n) == "RedAire_Network" and n.Name in objects.RESULTS for n in doc.Objects):
        auto_calculate(doc, show=False)          # hace falta la medida actual de cada tramo
    return LockTool(doc, view)
