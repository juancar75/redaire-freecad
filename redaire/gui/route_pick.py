# SPDX-License-Identifier: GPL-3.0-or-later
"""«Pincha en el conducto»: para las herramientas que necesitan un punto de la ruta (silenciador, pieza especial,
fancoil). Si no hay nada seleccionado, en vez de un aviso, RedAire pide el clic en la barra de estado, se engancha
al conducto bajo el ratón (o a su extremo) y sigue. Esc cancela."""
from __future__ import annotations

import math

import FreeCAD as App
import FreeCADGui as Gui

STATE = {"active": None}


def snap_click(p, lines, endpoint: bool = False, tol: float = 600.0, end_tol: float = 300.0):
    """Punto de la ruta para el clic p (mm): proyección sobre el tramo más cercano en planta (o su extremo si está
    a menos de ``end_tol``; con ``endpoint``, siempre el extremo más cercano). None si no hay conducto a ``tol``."""
    best = None
    for a, b in lines:
        dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        L2 = dx * dx + dy * dy
        if L2 < 1e-9:
            q, t = a, 0.0
        else:
            t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
            q = (a[0] + t * dx, a[1] + t * dy, a[2] + t * dz)
        d = math.hypot(p[0] - q[0], p[1] - q[1])
        if d > tol:
            continue
        ends = sorted(((math.hypot(p[0] - e[0], p[1] - e[1]), e) for e in (a, b)), key=lambda x: x[0])
        if endpoint or ends[0][0] <= end_tol:
            q = ends[0][1]
        if best is None or d < best[0]:
            best = (d, tuple(q))
    return best[1] if best else None


class RoutePick:
    def __init__(self, prompt: str, done, endpoint: bool = False):
        from .route_tool import existing_lines
        self.view = Gui.ActiveDocument.ActiveView
        self.doc = App.ActiveDocument
        self.lines = [ln for ln, _o in existing_lines(self.doc)]
        self.prompt, self.done, self.endpoint = prompt, done, endpoint
        self.cb = self.view.addEventCallback("SoEvent", self.on_event)
        self.msg(prompt)

    def msg(self, txt):
        try:
            Gui.getMainWindow().statusBar().showMessage("RedAire: " + txt + " (Esc cancela)")
        except Exception:
            pass

    def stop(self):
        STATE["active"] = None
        try:
            self.view.removeEventCallback("SoEvent", self.cb)
        except Exception:
            pass

    def on_event(self, info):
        t = info.get("Type")
        if t == "SoKeyboardEvent" and info.get("State") == "DOWN" and str(info.get("Key", "")).upper() == "ESCAPE":
            self.stop()
            self.msg("cancelado")
            return
        if not (t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN"):
            return
        pos = info["Position"]
        from .route_tool import plane_point
        try:
            from .commands import _work_point_z
            z = _work_point_z(self.doc)
        except Exception:
            return
        from ..core.plantas import same_level
        from .floors import floors
        cotas = [float(f.Cota) for f in floors(self.doc)]
        hit = None
        try:
            oi = self.view.getObjectInfo(pos)
            if oi and same_level(cotas, float(oi["z"]), z):   # lo de otra planta (encima en planta) no vale
                hit = (oi["x"], oi["y"], oi["z"])
        except Exception:
            hit = None
        if hit is None:
            hit = plane_point(self.view, pos, z)
        lines = [ln for ln in self.lines if same_level(cotas, ln[0][2], z) or same_level(cotas, ln[1][2], z)]
        q = snap_click(hit, lines, self.endpoint)
        if q is None:
            self.msg("ahí no hay conducto: " + self.prompt.lower())
            return
        self.stop()
        self.done(App.Vector(*q))


def pick(prompt: str, done, endpoint: bool = False):
    """Pide el clic en el conducto y llama a ``done(App.Vector)``."""
    old = STATE["active"]
    if old is not None:
        old.stop()
    from .commands import _ask_floor
    if not _ask_floor(App.ActiveDocument):            # planta de trabajo clara antes del clic
        return None
    STATE["active"] = RoutePick(prompt, done, endpoint)
    return STATE["active"]
