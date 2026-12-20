# SPDX-License-Identifier: GPL-3.0-or-later
"""Conducto EI (foseado o conducto EI de fabricante) en lugar de compuerta cortafuegos, guiado (core/fire_duct.py).

  1. Pincha el TRAMO (cada clic añade otro; Retroceso quita el último).
  2. Elige el motivo (paso de sector, vertical por fachada cerca de huecos u otro) y dónde va (interior: foseado de
     placa rosa; exterior: conducto Jeremias SV-FT). RedAire dice qué EI pide la norma y si lo elegido la cubre.
     En fachada, «📍 Medir hasta el hueco» y pincha el hueco (ventana, balcón…): RedAire mide la distancia.
  3. «Aplicar»: queda en la propiedad ConductosEI de la red y sale en el BC3 (ml), en el plano DXF (capa
     RA_PROTECCION_EI, marca EI-01…) y en el IFC (Pset_RedAire_ProteccionFuego del tramo).

En las redes de humos de garaje («Compuertas cortafuegos» / sectorización) RedAire no pone compuertas: marca el
tramo que cruza el sector con conducto EI (DB-SI SI 3-8 c).
"""
from __future__ import annotations

import FreeCAD as App

from ..core import fire_duct as fd
from ..core.model import seg_key
from . import objects

PROP = "ConductosEI"
GROUP = "Protección contra incendios"
CMD = "RedAire_FireDuct"
STEPS = {
    "elegir": "Paso 1 de 2 · Pincha el TRAMO que va protegido EI (cada clic añade otro).",
    "datos": "Paso 2 de 2 · Elige el motivo y dónde va (interior: placa rosa; exterior: Jeremias SV-FT). Mira lo que "
             "pide la norma abajo y pulsa «Aplicar». Puedes pinchar más tramos.",
    "hueco": "Pincha el HUECO (ventana, balcón, puerta) más cercano a la vertical: mido la distancia.",
}
KEYS = "Teclas: Retroceso quita el último tramo · Esc termina"


# ----------------------------------------------------------------- datos en la red
def ensure_prop(net_obj) -> None:
    if not hasattr(net_obj, PROP):
        net_obj.addProperty("App::PropertyStringList", PROP, GROUP,
                            "Tramos con conducto EI o foseado: 'x,y,z;x,y,z=producto|EI|motivo|capas|clase|dist'")


def get(net_obj) -> dict:
    """{clave de tramo: Protection}."""
    out = {}
    for line in getattr(net_obj, PROP, []) or []:
        try:
            geo, txt = line.split("=", 1)
            a, b = (tuple(float(c) for c in part.split(",")) for part in geo.split(";"))
        except ValueError:
            continue
        pr = fd.Protection.decode(txt)
        if pr is not None:
            out[seg_key(a, b)] = pr
    return out


def set_prot(net_obj, a, b, prot) -> None:
    """Protege (prot) o quita la protección (None) de un tramo."""
    ensure_prop(net_obj)
    cur = get(net_obj)
    k = seg_key(a, b)
    if prot is None:
        cur.pop(k, None)
    else:
        cur[k] = prot
    fmt = objects._fmt_pt
    setattr(net_obj, PROP, [f"{fmt(p)};{fmt(q)}={pr.encode()}" for (p, q), pr in sorted(cur.items())])


def is_smoke(net_obj) -> bool:
    """¿Red de humos de garaje? Su ventilador es extractor o impulsor de garaje (FuncionGaraje sin
    Local). Los de zonas comunes (con Local, p. ej. el basuras) no cuentan: allí sigue la compuerta."""
    src = getattr(getattr(net_obj, "Proxy", None), "_source_obj", None)
    if src is None:
        for o in getattr(net_obj, "Group", []) or []:
            if objects.proxy_type(o) == "RedAire_Source":
                src = o
                break
    if src is None:
        return False
    return bool(getattr(src, "FuncionGaraje", "")) and not str(getattr(src, "Local", "") or "")


def protected(doc) -> list:
    """[(red, p, q, resultado del tramo, Protection)] de las redes calculadas."""
    out = []
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        prots = get(n)
        if not prots:
            continue
        net, res = objects.RESULTS[n.Name]
        for s in res.segments.values():
            p, q = net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz
            pr = prots.get(seg_key(p, q))
            if pr is not None:
                out.append((n, p, q, s, pr))
    return out


def protection_at(doc, net_name: str, sid) -> "fd.Protection | None":
    n = doc.getObject(net_name)
    if n is None or net_name not in objects.RESULTS:
        return None
    net, res = objects.RESULTS[net_name]
    s = res.segments.get(sid)
    if s is None:
        return None
    return get(n).get(seg_key(net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz))


def mark_crossings(doc, cs) -> list:
    """Redes de humos: cada tramo que cruza un sector queda con foseado EI (interior, placa rosa) en vez de
    compuerta. Devuelve [(red, tramo, Protection)] de los que se han marcado ahora."""
    made = []
    for c in cs:
        net_name, (_k, sid) = c.ref
        n = doc.getObject(net_name)
        if n is None or not is_smoke(n) or net_name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[net_name]
        s = res.segments.get(sid)
        if s is None:
            continue
        p, q = net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz
        old = get(n).get(seg_key(p, q))
        need = fd.need_sector(c.rating, True)
        if old is not None and old.ei >= need.ei:
            continue
        pr = fd.Protection(old.product if old else fd.DEFAULT["interior"], need.ei, "sector",
                           old.layers if old else "", old.rating if old else "")
        set_prot(n, p, q, pr)
        made.append((n, sid, pr))
    return made


def section_of(s):
    sec = s.section
    if sec is None:
        return "", 0.0, 0.0, "sin medida"
    return sec.shape, sec.a, (sec.b if sec.shape != "circular" else sec.a), sec.label()


def need_for(doc, n, p, q, s, pr) -> "fd.Need":
    """Lo que pide la norma para ese tramo y ese motivo."""
    if pr.reason == "fachada":
        return fd.need_facade(pr.dist_mm)
    if pr.reason == "sector":
        from ..core import fire
        from .fire_tool import find_walls
        walls, slabs = find_walls(doc)
        shape, a, b, lab = section_of(s)
        cs = fire.crossings([(n.Label, (n.Name, ("seg", s.id)), p, q, shape or "rectangular", a, b, lab)],
                            walls, slabs)
        rating = max((c.rating for c in cs), key=fd.minutes, default="PENDIENTE") if cs else \
            (f"EI {pr.ei}" if pr.ei else "PENDIENTE")           # sin muro de sector dibujado: la EI del panel
        return fd.need_sector(rating, is_smoke(n))
    return fd.Need(pr.ei, "", "lo indica el técnico", "criterio del proyectista")


# ----------------------------------------------------------------- BC3, plano, IFC
def bc3_items(doc) -> list:
    """Partidas en ml de los tramos protegidos (RA5, sin precio): [(EquipItem, circuito)]."""
    from ..core.bc3 import EquipItem
    import math
    out = []
    for n, p, q, s, pr in protected(doc):
        _shape, _a, _b, lab = section_of(s)
        L = math.dist(p, q) / 1000.0
        summary, text = fd.bc3_text(pr, lab, L)
        it = EquipItem("conducto EI", f"{pr.product} {lab}", summary, text, round(L, 2))
        it.unit = "ml"
        out.append((it, n.Label))
    return out


def plan_extras(doc, scale: float = 1.0) -> list:
    """Líneas de los tramos protegidos para el DXF (capa RA_PROTECCION_EI), con marca EI-01… y leyenda."""
    from ..core import plan_extras as px
    out = []
    for k, (n, p, q, s, pr) in enumerate(protected(doc), 1):
        _shape, _a, _b, lab = section_of(s)
        mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        out.append(px.Extra("ei", min(p[2], q[2]), [[(p[0], p[1]), (q[0], q[1])]], closed=False, at=mid,
                            mark=f"EI-{k:02d}", data=f"{pr.short} · {lab} · {fd.REASON_TEXT[pr.reason]}"))
    return out


def ifc_props(doc, net_name: str, sid) -> dict:
    """Propiedades IFC del tramo protegido ({} si no lo está)."""
    pr = protection_at(doc, net_name, sid)
    if pr is None:
        return {}
    classes = pr.data.get("classes", [])
    have = pr.rating or (max(classes, key=lambda k: fd.minutes(k[0]))[0] if classes else "") or \
        (f"EI {pr.ei}" if pr.ei else "")
    return {"FireRating": have, "EIExigida": f"EI {pr.ei}" if pr.ei else "", "Proteccion": pr.name,
            "Motivo": fd.REASON_TEXT[pr.reason],
            "Capas": pr.layers, "Clasificacion": pr.rating or ", ".join(
                f"{k[0]} ({k[1]} {k[2]})" for k in pr.data.get("classes", []))}


def nearest(doc, p, tol: float = 600.0):
    """Tramo calculado más cercano al punto p (mm) en 3D, para coger bien una vertical (en planta es un punto); si
    no hay ninguno a menos de ``tol``, el más cercano en planta (clic sobre el plano de trabajo)."""
    from .lock_tool import nearest as plan_nearest
    from .lock_tool import segments
    best = None
    for n, a, b, _s in segments(doc):
        d = fd.dist_to_segment(a, b, p)
        if d <= tol and (best is None or d < best[0]):
            best = (d, (n, a, b))
    return best[1] if best else plan_nearest(doc, p)


# ----------------------------------------------------------------- herramienta guiada
def _panel_class():
    from .qt import QtWidgets
    from .route_tool import keys_label, step_label

    class FireDuctPanel:
        def getStandardButtons(self):
            return QtWidgets.QDialogButtonBox.Close | QtWidgets.QDialogButtonBox.Help

        def helpRequested(self):
            from .whatsthis import show
            show(CMD)

        def reject(self):
            self.tool.finish()
            return True

        def accept(self):
            return self.reject()

        def __init__(self, tool):
            self.tool = tool
            self.form = w = QtWidgets.QWidget()
            w.setWindowTitle("RedAire · conducto EI")
            lay = QtWidgets.QVBoxLayout(w)
            self.step = step_label()
            lay.addWidget(self.step)
            lay.addWidget(keys_label(KEYS))
            self.picked = QtWidgets.QLabel("")
            self.picked.setWordWrap(True)
            lay.addWidget(self.picked)
            f = QtWidgets.QFormLayout()
            lay.addLayout(f)
            self.reason = QtWidgets.QComboBox()
            for r in fd.REASONS:
                self.reason.addItem(fd.REASON_TEXT[r], r)
            f.addRow("Motivo:", self.reason)
            self.where = QtWidgets.QComboBox()
            self.where.addItem("Interior (foseado de placa rosa)", "interior")
            self.where.addItem("Exterior (vertical por fachada: Jeremias SV-FT)", "exterior")
            f.addRow("Dónde va:", self.where)
            self.product = QtWidgets.QComboBox()
            f.addRow("Solución:", self.product)
            self.dist = QtWidgets.QDoubleSpinBox()
            self.dist.setRange(0.0, 50.0)
            self.dist.setDecimals(2)
            self.dist.setSuffix(" m")
            self.dist.setSpecialValueText("sin medir")
            self.measure = QtWidgets.QPushButton("📍 Medir hasta el hueco")
            row = QtWidgets.QHBoxLayout()
            row.addWidget(self.dist)
            row.addWidget(self.measure)
            f.addRow("Distancia al hueco:", row)
            self.ei = QtWidgets.QComboBox()
            for t in (30, 60, 90, 120, 180, 240):
                self.ei.addItem(f"EI {t}", t)
            self.ei.setCurrentIndex(1)                  # EI 60 (DB-SI SI 3-8 c en garajes)
            self.ei.setToolTip("EI del elemento que atraviesa si no está dibujado como sector, o la que pides con "
                               "«otro motivo». Si el tramo cruza un muro o forjado de sector, manda la de ese elemento.")
            f.addRow("EI del elemento:", self.ei)
            self.layers = QtWidgets.QLineEdit()
            self.layers.setPlaceholderText("p. ej. 2 x 15 mm (de la ficha del fabricante)")
            f.addRow("Capas de placa:", self.layers)
            self.rating = QtWidgets.QLineEdit()
            self.rating.setPlaceholderText("p. ej. EI 60 (ho i↔o), de la ficha")
            f.addRow("Clasificación:", self.rating)
            self.check = QtWidgets.QLabel("")
            self.check.setWordWrap(True)
            lay.addWidget(self.check)
            row2 = QtWidgets.QHBoxLayout()
            self.apply = QtWidgets.QPushButton("Aplicar")
            self.remove = QtWidgets.QPushButton("Quitar la protección")
            row2.addWidget(self.apply)
            row2.addWidget(self.remove)
            lay.addLayout(row2)
            self.apply.clicked.connect(lambda: tool.apply())
            self.remove.clicked.connect(lambda: tool.apply(remove=True))
            self.measure.clicked.connect(tool.start_measure)
            self.where.currentIndexChanged.connect(lambda _i: tool.fill_products())
            for wdg in (self.reason, self.product, self.ei):
                wdg.currentIndexChanged.connect(lambda _i: tool.refresh())
            self.dist.valueChanged.connect(lambda _v: tool.refresh())
            for wdg in (self.layers, self.rating):
                wdg.textChanged.connect(lambda _t: tool.refresh())

    return FireDuctPanel


class FireDuctTool:
    def __init__(self, doc, view=None):
        import FreeCADGui as Gui
        self.doc = doc
        self.view = view or Gui.ActiveDocument.ActiveView
        self.picks = []                          # [(red, p, q)]
        self.mark = None
        self.measuring = False
        self.status = ""
        self.panel = _panel_class()(self)
        self.fill_products()
        self.cb = self.view.addEventCallback("SoEvent", self.on_event)
        try:
            Gui.Control.closeDialog()
            Gui.Control.showDialog(self.panel)
        except Exception:
            pass
        self.refresh()

    # --- datos del panel
    def fill_products(self):
        p = self.panel
        where = p.where.currentData()
        p.product.blockSignals(True)
        p.product.clear()
        for k in fd.products(where):
            d = fd.catalog()[k]
            p.product.addItem(d["name"] + ("" if d.get("where") == where else "  (otro uso)"), k)
        p.product.blockSignals(False)
        self.refresh()

    def protection(self) -> "fd.Protection":
        p = self.panel
        reason = p.reason.currentData()
        dist = p.dist.value() * 1000.0 if p.dist.value() > 0 else None
        pr = fd.Protection(p.product.currentData() or fd.DEFAULT["interior"], int(p.ei.currentData() or 60), reason,
                           p.layers.text().strip(), p.rating.text().strip(), dist)
        return pr

    def _current(self, pick):
        from .lock_tool import current
        return current(self.doc, pick)

    def evaluate(self):
        """[(tramo, Need, Check)] de los tramos elegidos con lo que hay en el panel."""
        out = []
        for pk in self.picks:
            s = self._current(pk)
            if s is None:
                continue
            pr = self.protection()
            need = need_for(self.doc, pk[0], pk[1], pk[2], s, pr)
            pr.ei = need.ei or pr.ei
            shape, a, b, _lab = section_of(s)
            out.append((s, pr, need, fd.check(pr, need, shape, a, b)))
        return out

    def refresh(self, done: str = ""):
        from .route_tool import show_step
        p = self.panel
        reason = p.reason.currentData()
        facade = reason == "fachada"
        for wdg in (p.dist, p.measure):
            wdg.setEnabled(facade)
        p.ei.setEnabled(reason in ("otro", "sector"))
        kind = fd.catalog().get(p.product.currentData() or "", {}).get("kind", "")
        for wdg in (p.layers, p.rating):
            wdg.setEnabled(kind == "foseado")
        rows = []
        for pk in self.picks:
            s = self._current(pk)
            if s is None:
                continue
            old = get(pk[0]).get(seg_key(pk[1], pk[2]))
            rows.append(f"{pk[0].Label} {s.id}: {section_of(s)[3]}" + (f" (ya: {old.short})" if old else ""))
        p.picked.setText("Tramos: " + "; ".join(rows) if rows else "")
        ev = self.evaluate()
        self.status = ""
        if ev:
            order = {"ok": 0, "aviso": 1, "mal": 2}
            self.status = max((c.status for *_x, c in ev), key=order.get)
            colour = {"ok": "#1a7f37", "aviso": "#b8860b", "mal": "#c62828"}[self.status]
            s, pr, need, c = ev[0]
            txt = "<br>".join(c.lines + ([f"Medida exterior: {c.outer}"] if c.outer else []))
            p.check.setText(f"<span style='color:{colour}'>{txt}</span>")
        else:
            p.check.setText("")
        if self.measuring:
            show_step(p.step, STEPS["hueco"])
        else:
            show_step(p.step, (done + " " if done else "") + STEPS["datos" if self.picks else "elegir"])
        for b in (p.apply, p.remove):
            b.setEnabled(bool(self.picks))
        self._draw_mark()

    def add(self, pick):
        from .route_tool import show_step
        if pick is None:
            show_step(self.panel.step, "Ahí no hay ningún tramo calculado (calcula antes la red). "
                      + STEPS["datos" if self.picks else "elegir"])
            return
        k = (pick[0].Name, seg_key(pick[1], pick[2]))
        if any((n.Name, seg_key(a, b)) == k for n, a, b in self.picks):
            return
        self.picks.append(pick)
        if len(self.picks) == 1:
            self._guess(pick)
        self.refresh()

    def _guess(self, pick):
        """Rellena el panel con lo que ya tiene el tramo o con lo más probable: vertical → fachada y exterior."""
        p = self.panel
        old = get(pick[0]).get(seg_key(pick[1], pick[2]))
        if old is not None:
            p.reason.setCurrentIndex(fd.REASONS.index(old.reason))
            where = old.data.get("where", "interior")
            p.where.setCurrentIndex(0 if where == "interior" else 1)
            p.product.setCurrentIndex(max(0, p.product.findData(old.product)))
            p.layers.setText(old.layers)
            p.rating.setText(old.rating)
            if old.dist_mm:
                p.dist.setValue(old.dist_mm / 1000.0)
            return
        a, b = pick[1], pick[2]
        vertical = abs(b[2] - a[2]) > 0.9 * max(1.0, ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2)
                                                 ** 0.5)
        p.reason.setCurrentIndex(fd.REASONS.index("fachada" if vertical else "sector"))
        p.where.setCurrentIndex(1 if vertical else 0)

    def start_measure(self):
        if not self.picks:
            return
        self.measuring = True
        self.refresh()

    def measured(self, x):
        """Distancia del hueco pinchado a la vertical más cercana de las elegidas."""
        self.measuring = False
        d = min(fd.dist_to_segment(a, b, x) for _n, a, b in self.picks)
        self.panel.dist.setValue(max(0.01, d / 1000.0))
        self.refresh(f"Hueco a {d / 1000:.2f} m.".replace(".", ","))
        return d

    def apply(self, remove: bool = False):
        if not self.picks:
            return None
        from .commands import auto_calculate
        ev = {} if remove else {id(s): (pr, c) for s, pr, _need, c in self.evaluate()}
        with objects.undo_step(self.doc, "Quitar conducto EI" if remove else "Conducto EI"):
            for n, a, b in self.picks:
                if remove:
                    set_prot(n, a, b, None)
                    continue
                s = self._current((n, a, b))
                pr = ev.get(id(s), (self.protection(), None))[0]
                set_prot(n, a, b, pr)
            auto_calculate(self.doc, show=False)
        done = (f"Quitada la protección de {len(self.picks)} tramos." if remove else
                f"Conducto EI en {len(self.picks)} tramos.")
        App.Console.PrintMessage("RedAire: " + done + "\n")
        self.picks = []
        self.refresh(done)
        return done

    def on_event(self, info):
        t = info.get("Type")
        if t == "SoKeyboardEvent" and info.get("State") == "DOWN":
            k = str(info.get("Key", "")).upper()
            if k == "ESCAPE":
                if self.measuring:
                    self.measuring = False
                    self.refresh()
                else:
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
            from .route_tool import plane_point
            hit = plane_point(self.view, pos, _work_point_z(self.doc))
        if self.measuring:
            self.measured(tuple(hit))
            return
        self.add(nearest(self.doc, hit))

    def _draw_mark(self):
        import Part
        edges = [Part.LineSegment(App.Vector(*a), App.Vector(*b)).toShape() for _n, a, b in self.picks]
        if not edges:
            self._clear_mark()
            return
        if self.mark is None:
            self.mark = self.doc.addObject("Part::Feature", "RedAire_TramosEI")
            try:
                self.mark.ViewObject.LineColor = (0.9, 0.35, 0.6)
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
        import FreeCADGui as Gui
        self._clear_mark()
        try:
            self.view.removeEventCallback("SoEvent", self.cb)
        except Exception:
            pass
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass


ACTIVE: list = []


def start(doc=None, view=None):
    doc = doc or App.ActiveDocument
    from .commands import auto_calculate
    if not any(objects.proxy_type(n) == "RedAire_Network" and n.Name in objects.RESULTS for n in doc.Objects):
        auto_calculate(doc, show=False)
    t = FireDuctTool(doc, view)
    ACTIVE.append(t)
    return t
