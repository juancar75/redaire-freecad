# SPDX-License-Identifier: GPL-3.0-or-later
"""*Rejillas a lo largo del conducto* (garaje): pinchas el conducto y RedAire propone cuántas rejillas y dónde.

Guiado: pide el clic en el conducto (``route_pick``), toma el recorrido seguido (hasta una te, una punta o un
montante), calcula el número (``core/grille_layout``: 1 cada 100 m² de su zona, < 10 m, 4·q y Voronoi) y lo
enseña en la vista: un círculo por rejilla y la zona de cada una (verde ≤ 100 m², rojo si pasa). En el panel
puedes cambiar el número, el modelo, la cara y el LwA; Aceptar las pone y conecta con el imán (cuello a la cara)
y calcula. Lo de siempre sigue: el imán para ponerlas una a una.
"""
from __future__ import annotations

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part

from ..core import garage as gar
from ..core import grille_layout as gl
from ..core import magnet
from . import objects
from .place_tool import _param, _set_param
from .qt import QtWidgets
from .route_tool import show_step, step_label

FACES = ("automática (según Voronoi)", "laterales, alternas", "lateral izquierda", "lateral derecha", "abajo")
TYPES = ("rejilla", "rejilla para conducto circular")
SHIFT_MM = (0, 150, -150, 300, -300, 600, -600, 1000, -1000)


def _system_of(doc, du) -> str:
    net, line = du.ref if isinstance(du.ref, tuple) else (None, None)
    if net is not None and net.Name in objects.RESULTS:
        return getattr(net, "TipoRed", "") or objects.RESULTS[net.Name][0].settings.system
    return (objects.system_of_line(doc, line) if line is not None else "") or ""


def _seg_dist(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-9 else min(max(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2, 0.0), 1.0)
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def facing_hint(doc, center, normal, h: float = 200.0) -> str:
    """Aviso en vivo del imán: la rejilla de centro ``center`` que mira hacia ``normal`` da a un muro (borde de
    la zona de garaje), un pilar o un canto de viga a menos de 1 m (criterio RedAire). "" si está libre."""
    if abs(normal[2]) > 0.7:                       # mirando abajo o arriba: no aplica
        return ""
    try:
        from . import ambientes, floors as fl
        from .structure_tool import elements
        f = fl.floor_for_z(doc, center[2])
        zones = [[(x * 1000.0, y * 1000.0) for x, y in z] for z in (ambientes._zone_polys(f) if f else [])]
        els = elements(doc)
    except Exception:
        return ""
    n = math.hypot(normal[0], normal[1]) or 1.0
    d = (normal[0] / n, normal[1] / n)
    what = gl.obstacle((center[0], center[1]), d, center[2], center[2] + h / 2, zones, els)
    return (f"⚠ Esta rejilla da a {what}: mejor la otra cara o más allá (libre ≥ 1 m delante: criterio "
            "RedAire).") if what else ""


class Proposal:
    """Todo lo que la propuesta necesita del documento para un conducto pinchado (sin tocar nada)."""

    def __init__(self, doc, p):
        from . import ambientes, floors as fl
        from .magnet_tool import build_ducts
        from ..core.plantas import same_level
        self.doc = doc
        self.ducts = build_ducts(doc)
        cotas = [float(f.Cota) for f in fl.floors(doc)]
        p = (p.x, p.y, p.z)
        cand = [(i, _seg_dist(p, d.a, d.b)) for i, d in enumerate(self.ducts)
                if same_level(cotas, d.a[2], p[2]) and d.length > 1.0]
        if not cand:
            raise ValueError("ahí no hay conducto")
        seed = min(cand, key=lambda c: c[1])[0]
        segs = [(d.a, d.b) for d in self.ducts]
        self.run = gl.chain(segs, seed)
        self.pts = gl.ordered_points(segs, self.run)
        self.system = _system_of(doc, self.ducts[seed])
        self.positive = self.ducts[seed].positive
        self.floor = fl.floor_for_z(doc, p[2])
        f = self.floor
        fd = None
        if f is not None:
            ambientes.ensure_garage_props(f)
            fd = ambientes._floor_data(f)
        self.fd = fd
        if fd is None:
            self.q_floor = None
        elif self.system == "extraccion":
            self.q_floor = gar.required_flow(fd)[0]
        else:
            self.q_floor = gar.admission_flow(fd)
        self.k41 = gar.table41_factor(fd, self.q_floor) if fd is not None and self.q_floor and \
            self.system == "extraccion" else 1.0
        zones = [[(x * 1000.0, y * 1000.0) for x, y in z] for z in (ambientes._zone_polys(f) if f else [])]
        self.zones = zones
        on_floor = [i for i, d in enumerate(self.ducts) if i not in self.run and abs(d.b[2] - d.a[2]) < 1.0
                    and same_level(cotas, d.a[2], p[2]) and _system_of(doc, d) == self.system]
        other_runs = [[self.ducts[i].a, self.ducts[i].b] for i in on_floor]
        if zones:
            xs = [v[0] for z in zones for v in z]
            ys = [v[1] for z in zones for v in z]
            self.box = (min(xs) - 1000, min(ys) - 1000, max(xs) + 1000, max(ys) + 1000)
            self.region = gl.run_region(self.pts, other_runs, self.box, zones)
            self.area = gl.region_area_m2(self.region)
            total = sum(gar.polygon_area(z) for z in zones) / 1e6
        else:
            self.box, self.region = None, None
            total = fd.area_m2 if fd is not None and fd.area_m2 else None
            L_all = gl.plan_length(self.pts) + sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in other_runs)
            self.area = total * gl.plan_length(self.pts) / L_all if total and L_all else None
        self.q_duct = self.q_floor * self.area / total if self.q_floor and self.area and total else None
        # rejillas ya puestas: las de este conducto se cuentan aparte; las demás, en el Voronoi
        self.on_run, self.others = [], []
        for o in doc.Objects:
            if objects.proxy_type(o) != "RedAire_Terminal" or getattr(o, "Tipo", "") not in TYPES + ("boca",):
                continue
            b = o.Placement.Base
            if not same_level(cotas, b.z, p[2]):
                continue
            d = min((_seg_dist((b.x, b.y), self.pts[k], self.pts[k + 1]) for k in range(len(self.pts) - 1)),
                    default=1e9)
            if d < 1500.0:
                self.on_run.append(o)
            elif self.system == "extraccion":
                self.others.append((b.x, b.y))

    @property
    def provisional(self) -> bool:
        """Conducto aún sin calcular (sin rejillas): medida provisional del imán."""
        return any(not (isinstance(d.ref, tuple) and d.ref[0] is not None) for d in self.run_ducts())

    def run_ducts(self):
        return [self.ducts[i] for i in self.run]

    def fits(self, model: str, face: str, lwa: float):
        """Función q (m³/h) → medida que cumple 4·q (tabla 4.1, con el factor de la planta) y cabe en la cara
        del tramo más pequeño del recorrido; None si no hay."""
        from ..core import terminals as tcat
        if not model or model not in tcat.catalogs():
            return None
        small = min(self.run_ducts(), key=lambda d: min(d.w, d.h))
        lim = magnet.rect_limit("abajo" if face == "abajo" else "lateral izquierda", small, False)
        if self.provisional:                       # conducto sin calcular: su medida aún no vale para limitar
            lim = {}
        vmax0 = 2.5 / max(self.k41, 1e-6)

        def fn(q):
            need = 4.0 * q / 3.6 * self.k41
            vmax = vmax0
            for _ in range(20):
                try:
                    if "duct_d" in lim:
                        sel = tcat.select(model, q, None, lwa, vk_max=vmax, duct_d=lim["duct_d"])
                    else:
                        sel = tcat.fit_size(model, q, lwa, max_h=lim.get("max_h"), vk_max=vmax)
                except (KeyError, ValueError):
                    sel = None
                if sel is None or not sel.size:
                    return None
                ak = tcat.effective_area_cm2(model, sel.size)
                if ak is None or ak >= need - 1e-6:
                    return sel.size
                vmax *= 0.97
            return None
        return fn

    def propose(self, model, face, lwa, n=None):
        others = [] if self.system != "extraccion" else self.others
        lay = gl.propose(self.pts, self.q_duct, self.area, self.region, self.box, others,
                         self.fits(model, face, lwa), n)
        try:
            from .structure_tool import elements
            els = elements(self.doc)
        except Exception:
            els = []
        half_w = min(d.w for d in self.run_ducts()) / 2
        gh = 200.0
        if lay.size and "x" in lay.size.lower():
            try:
                gh = float(lay.size.lower().split("x")[1])
            except ValueError:
                pass
        return gl.assign_faces(lay, self.pts, face, self.region, self.box, self.zones, els, half_w, gh)


def _snap_face(ducts, prop, s0, fc, model, q, lwa, size):
    """(índice del tramo, Snap) de una rejilla en la cara ``fc`` a ``s0`` mm a lo largo; None si no cabe."""
    p = gl.point_at(prop.pts, s0)[0]
    idx = [i for i, d in enumerate(ducts) if _seg_dist(p, d.a, d.b) < 1.0 and abs(d.a[2] - p[2]) < 1.0]
    for du_i in idx:
        du = ducts[du_i]
        u = magnet._unit(magnet._sub(du.b, du.a))
        side, up = magnet.frame(u)
        if fc == gl.DOWN:
            o = magnet._add(magnet._add(p, up, -(du.h / 2 + 20)), side, -5000)
            d = side
        else:
            sg = 1.0 if fc == gl.LEFT else -1.0
            o = magnet._add(magnet._add(p, side, sg * (du.w / 2 + 20)), (0, 0, 1), 5000)
            d = (0.0, 0.0, -1.0)

        def size_for(fc_, du_, rot, _q=q):
            got = magnet.catalog_size(model, _q, lwa, fc_, du_, rot, size)
            if got is None:                        # no cabe en la cara: se pone igual y el cálculo lo avisa
                from ..core import terminals as tcat
                sel = tcat.select(model, _q, None, lwa) if model in tcat.catalogs() else None
                if sel is not None and sel.size:
                    L_, H_ = tcat.parse_size(sel.size)
                    got = (L_, H_, sel.size)
            return got
        cand = magnet.snap([du], o, d, 100.0, size_for, False, "abajo")
        if cand is not None and cand.status != "mal" and (cand.face == fc or fc == gl.DOWN):
            cand.duct = du_i
            return cand
    return None


def place(prop: Proposal, lay: gl.Layout, model: str, face: str, lwa: float, fits=None):
    """Pone las rejillas de la propuesta con el imán (cuello hasta la cara; enfrentadas en la misma te) y
    devuelve (creadas, puntos que no cabían). ``fits(q)``: medida para la mitad de caudal (enfrentadas)."""
    from .magnet_tool import create_grille
    doc = prop.doc
    ducts = list(prop.ducts)
    made, skipped = [], []
    for k in range(lay.n):
        faces = lay.faces[k] if k < len(lay.faces) else (
            (gl.LEFT if k % 2 == 0 else gl.RIGHT,) if face.startswith("laterales") else (face,))
        q_pt = lay.q_each or _param("ImanCaudal", 300.0)
        q = math.ceil(q_pt / len(faces) / 10.0) * 10.0
        size = lay.size if len(faces) == 1 else ((fits(q_pt / len(faces)) if fits else "") or "")
        sn, s_ok = None, None
        for dz in SHIFT_MM:
            s0 = lay.stations[k] + dz
            if 0 <= s0 <= lay.length_m * 1000:
                sn = _snap_face(ducts, prop, s0, faces[0], model, q, lwa, size)
                if sn is not None:
                    s_ok = s0
                    break
        if sn is None:
            skipped.append(k + 1)
            continue
        for j, fc in enumerate(faces):
            if j:
                sn = _snap_face(ducts, prop, s_ok, fc, model, q, lwa, size)
                if sn is None:
                    skipped.append(k + 1)
                    continue
            objs = create_grille(doc, sn, ducts[sn.duct], model, q, lwa, "")    # medida: la elige el cálculo

            made.append(objs[-1])
            ducts = magnet.split(ducts, sn, getattr(objs[-1], "Label", ""))
    return made, skipped


class Panel:
    def __init__(self, tool):
        self.tool = tool
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · rejillas a lo largo del conducto")
        lay = QtWidgets.QFormLayout(w)
        self.step = step_label()
        lay.addRow(self.step)
        self.model = QtWidgets.QComboBox()
        self.model.addItems(objects.models_for_system(tool.prop.system or "extraccion", TYPES))
        from .magnet_tool import _sparam
        last = _sparam("ImanModeloExt")
        if last and self.model.findText(last) >= 0:
            self.model.setCurrentText(last)
        elif self.model.count() > 1:
            self.model.setCurrentIndex(1)
        lay.addRow("Modelo", self.model)
        self.face = QtWidgets.QComboBox()
        self.face.addItems(FACES if tool.round is False else (FACES[0], "laterales, alternas", "abajo"))
        self.face.setToolTip(gl.SRC_FACE)
        lay.addRow("Cara del conducto", self.face)
        self.lwa = QtWidgets.QDoubleSpinBox()
        self.lwa.setRange(10, 80)
        self.lwa.setDecimals(0)
        self.lwa.setSuffix(" dB(A)")
        self.lwa.setValue(_param("SerieLwA", 35.0))
        lay.addRow("LwA máximo", self.lwa)
        self.auto = QtWidgets.QCheckBox("Número que calcula RedAire")
        self.auto.setChecked(True)
        lay.addRow(self.auto)
        self.n = QtWidgets.QSpinBox()
        self.n.setRange(1, gl.MAX_N)
        self.n.setEnabled(False)
        lay.addRow("Número de rejillas", self.n)
        self.info = QtWidgets.QLabel("")
        self.info.setWordWrap(True)
        lay.addRow(self.info)
        for sig in (self.model.currentIndexChanged, self.face.currentIndexChanged, self.lwa.valueChanged,
                    self.n.valueChanged):
            sig.connect(lambda *_: tool.refresh())
        self.auto.toggled.connect(self._auto)

    def _auto(self, on):
        self.n.setEnabled(not on)
        self.tool.refresh()

    def accept(self):
        self.tool.finish(apply=True)
        return True

    def reject(self):
        self.tool.finish(apply=False)
        return True

    def getStandardButtons(self):
        return (QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
                | QtWidgets.QDialogButtonBox.Help)

    def helpRequested(self):
        from .whatsthis import show
        show("RedAire_GrilleLayout")


class Tool:
    def __init__(self, doc, p):
        self.doc = doc
        self.prop = Proposal(doc, p)
        self.round = all(d.shape == "circular" for d in self.prop.run_ducts())
        self.layout = None
        self.temp = None
        self.panel = Panel(self)
        try:
            Gui.Control.showDialog(self.panel)
        except Exception:
            pass
        self.refresh()

    def args(self):
        pn = self.panel
        return pn.model.currentText(), pn.face.currentText(), pn.lwa.value()

    def refresh(self):
        pn = self.panel
        model, face, lwa = self.args()
        n = None if pn.auto.isChecked() else pn.n.value()
        self.layout = lay = self.prop.propose(model, face, lwa, n)
        if pn.auto.isChecked():
            pn.n.blockSignals(True)
            pn.n.setValue(lay.n)
            pn.n.blockSignals(False)
        extra = []
        if self.prop.q_duct is None:
            extra.append("Sin caudal de la planta (plazas en «Datos del garaje»): solo cuentan 100 m² y 10 m.")
        if self.prop.provisional:
            extra.append("El conducto aún no está calculado: la medida de la rejilla se comprueba en su cara al "
                         "calcular.")
        if self.prop.on_run:
            extra.append(f"Este conducto ya tiene {len(self.prop.on_run)} rejilla(s): las nuevas se añaden "
                         "(si quieres empezar de cero, bórralas antes).")
        q = f"{self.prop.q_duct:.0f} l/s" if self.prop.q_duct else "—"
        show_step(pn.step, f"Propuesta para {lay.length_m:.1f} m de conducto, {lay.area_m2:.0f} m² de zona y "
                           f"{q}. Cambia el número si quieres y pulsa Aceptar: se ponen y se conectan solas. "
                           "Para ponerlas a mano, usa «Colocar rejillas (imán)».".replace(".", ",", 1))
        pn.info.setText(lay.text() + "\n" + gl.faces_text(lay) + ("\n" + "\n".join(extra) if extra else ""))
        self._draw()

    def _draw(self):
        lay = self.layout
        try:
            if self.temp is None:
                self.temp = self.doc.addObject("Part::Feature", "RedAire_PropuestaRejillas")
            V = App.Vector
            shapes = []
            for k, p in enumerate(lay.points):
                shapes.append(Part.makeCircle(150.0, V(*p), V(0, 0, 1)))
                _q, i, _s = gl.point_at(self.prop.pts, lay.stations[k])
                a, b = self.prop.pts[i], self.prop.pts[i + 1]
                L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
                ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
                for fc in (lay.faces[k] if k < len(lay.faces) else ()):
                    if fc == gl.DOWN:
                        shapes.append(Part.makeCircle(350.0, V(*p), V(0, 0, 1)))
                        continue
                    sg = 1.0 if fc == gl.LEFT else -1.0
                    nx, ny = -uy * sg, ux * sg               # flecha: hacia donde mira la rejilla
                    tip = V(p[0] + nx * 900, p[1] + ny * 900, p[2])
                    base = V(p[0] + nx * 250, p[1] + ny * 250, p[2])
                    shapes.append(Part.LineSegment(base, tip).toShape())
                    for t in (1, -1):
                        shapes.append(Part.LineSegment(tip, V(tip.x - nx * 200 + t * ux * 120,
                                                              tip.y - ny * 200 + t * uy * 120, p[2])).toShape())
            if self.prop.region and self.prop.box:
                z = lay.points[0][2] if lay.points else 0.0
                for cell in gar.voronoi_cells([p[:2] for p in lay.points], self.prop.box):
                    for r in self.prop.region:
                        c = gar.clip_by_convex(r, cell) if cell else []
                        if len(c) >= 3:
                            pts = [V(x, y, z) for x, y in c]
                            shapes.append(Part.makePolygon(pts + [pts[0]]))
            self.temp.Shape = Part.makeCompound(shapes) if shapes else Part.Shape()
            vo = getattr(self.temp, "ViewObject", None)
            if vo is not None:
                ok = lay.max_zone <= gar.AREA_POR_ABERTURA + 1e-6
                col = (0.16, 0.78, 0.42) if ok else (0.9, 0.2, 0.16)
                vo.LineColor = col
                vo.ShapeColor = col
                vo.LineWidth = 2.0
        except Exception:
            pass

    def finish(self, apply: bool):
        if getattr(self, "closed", False):        # cerrar el panel vuelve a llamar aquí (reject)
            return
        self.closed = True
        try:
            model, face, lwa = self.args()         # antes de cerrar: al cerrar, FreeCAD borra el panel
        except RuntimeError:
            apply = False
        if self.temp is not None:
            try:
                self.doc.removeObject(self.temp.Name)
            except Exception:
                pass
            self.temp = None
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        if not apply or self.layout is None:
            return
        objects.begin(self.doc, "Rejillas a lo largo del conducto")
        made, skipped = place(self.prop, self.layout, model, face, lwa, self.prop.fits(model, face, lwa))
        objects.end(self.doc)
        _set_param("SerieLwA", lwa)
        from .magnet_tool import _sparam
        _sparam("ImanModeloExt", model)
        from .commands import auto_calculate
        auto_calculate(self.doc)
        msg = f"{len(made)} rejilla(s) puestas y conectadas"
        if skipped:
            msg += f"; no cabían en su sitio: n.º {', '.join(map(str, skipped))} (ponlas con el imán)"
        try:
            Gui.getMainWindow().statusBar().showMessage("RedAire: " + msg + ".")
        except Exception:
            pass
        App.Console.PrintMessage("RedAire: " + msg + ".\n")
        self.made = made


ACTIVE = []


def start(doc=None):
    """Pide el clic en el conducto y abre la propuesta."""
    from .route_pick import pick
    doc = doc or App.ActiveDocument
    Gui.Selection.clearSelection()

    def done(p):
        try:
            ACTIVE[:] = [Tool(doc, p)]
        except ValueError as e:
            from .commands import _warn
            _warn(f"Rejillas a lo largo del conducto: {e}.")
    return pick("pincha el conducto por el que van las rejillas", done)
