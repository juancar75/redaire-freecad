# SPDX-License-Identifier: GPL-3.0-or-later
"""«Ruido», guiado: lo que oye el vecino del ventilador y lo que se oye en un local por sus rejillas.

* **Ventilador al exterior** (garajes, cubiertas): 1. pincha el ventilador (RedAire toma su potencia sonora por
  bandas: la de la ficha, la estimada de la serie o la que escribas); 2. elige qué boca da al exterior
  (descarga, aspiración o el radiado de la caja) y dónde está (fachada, cubierta…); 3. pincha el punto del
  vecino (ventana más cercana). Sale el nivel en ese punto frente al límite del RD 1367/2007 (anexo III,
  tabla B1) para el área acústica y el periodo, y si no cumple, el silenciador S&P que lo arregla.
* **Rejillas en un local** (climatización): 1. pincha las rejillas o difusores del local; 2. pincha dónde está
  quien escucha; 3. di el área, la altura y los materiales de suelo, paredes y techo (la reverberación sale por
  bandas con la UNE-EN 12354-6). Sale el nivel por el ruido propio de las bocas
  (LwA del catálogo) más el del ventilador que llega por el conducto (core/duct_noise.py, UNE-EN 12354-5),
  frente al objetivo del anexo II o al límite de la tabla B2. «Guardar en el plano» deja un punto RU-… con el resultado: sale en el
DXF de la planta (capa RA_RUIDO) y en las láminas; como las cotas y los textos, no va al IFC (es una
comprobación del plano). La potencia sonora del ventilador sí va al IFC, con el ventilador."""
from __future__ import annotations

import math

import FreeCAD as App
import FreeCADGui as Gui

from ..core import fan_sound as fsnd
from ..core import noise as nz
from . import objects
from .qt import QtWidgets
from .route_tool import keys_label, plane_point, show_step, step_label

CMD = "RedAire_Noise"
KEYS = "Teclas: Retroceso quita la última rejilla · Esc termina"
EAR_MM = 1500.0      # altura del oído sobre el suelo (vecino de pie en su ventana, o sentado en el local: 1,2-1,5 m)
TOL = 1500.0         # mm en planta para coger un ventilador o una rejilla con el clic
STEPS = {
    "fan": "Paso 1 de 3 · Pincha el VENTILADOR cuyo ruido sale al exterior.",
    "fan_where": "Paso 2 de 3 · Elige qué boca da al exterior y dónde está. Luego pincha el punto del VECINO "
                 "(la ventana más cercana).",
    "fan_done": "Paso 3 de 3 · Mira el resultado. Cambia el área acústica o el periodo si hace falta, o pincha "
                "otro punto. «Guardar en el plano» deja el punto RU-… con el resultado.",
    "terms": "Paso 1 de 3 · Pincha las REJILLAS o DIFUSORES del local (cada clic añade una).",
    "ear": "Paso 2 de 3 · Pincha dónde está QUIEN ESCUCHA (o sigue añadiendo rejillas).",
    "room_done": "Paso 3 de 3 · Ajusta el área, la altura y el uso del local. «Guardar en el plano» deja el "
                 "punto RU-… con el resultado.",
}


# ----------------------------------------------------------------- datos del documento
def _floor_cota(doc, z: float) -> float:
    from . import floors as fl
    try:
        f = fl.floor_for_z(doc, z)
        return float(f.Cota) if f is not None else 0.0
    except Exception:
        return 0.0


def fans(doc):
    """[(ventilador, red, resultado)] de las redes calculadas con ventilador."""
    out = []
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        src = getattr(n.Proxy, "_source_obj", None)
        if src is None:
            continue
        net, res = objects.RESULTS[n.Name]
        out.append((src, n, res))
    return out


def nearest_fan(doc, p):
    best = None
    for src, n, res in fans(doc):
        b = src.Placement.Base
        d = math.hypot(p[0] - b.x, p[1] - b.y)
        if d <= TOL and (best is None or d < best[0]):
            best = (d, (src, n, res))
    return best[1] if best else None


def terminals(doc):
    """[(nombre, (x, y, z), LwA o None, red, (objeto red, id del terminal))] de los terminales calculados."""
    out = []
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        for t in res.terminals.values():
            node = net.nodes.get(t.node)
            if node is not None:
                out.append((t.name, tuple(node.xyz), t.lwa, n.Label, (n, t.id)))
    return out


def outlet_area(t):
    """m² de la boca (sección del último tramo que llega a ella), o None."""
    n, tid = t[4]
    if n.Name not in objects.RESULTS:
        return None
    _net, res = objects.RESULTS[n.Name]
    tr = res.terminals.get(tid)
    if tr is None or not tr.route:
        return None
    sec = res.segments[tr.route[-1]].section
    return sec.area_m2 if sec is not None else None


def fan_paths(terms, place: str = "techo o pared"):
    """{nombre: duct_noise.Path} del ruido del ventilador que llega a cada boca (si se sabe su potencia)."""
    from ..core import duct_noise as dn
    out = {}
    for t in terms:
        n, tid = t[4]
        if n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        snd = fan_sound(getattr(n.Proxy, "_source_obj", None), res)
        side = dn.fan_side(net.settings.system)
        lw = snd.lw(side) if snd is not None else None
        if lw and tid in res.terminals:
            out[t[0]] = dn.path(net, res, tid, lw, place)
    return out


def nearest_terminal(doc, p):
    best = None
    for t in terminals(doc):
        d = math.hypot(p[0] - t[1][0], p[1] - t[1][1])
        if d <= TOL and (best is None or d < best[0]):
            best = (d, t)
    return best[1] if best else None


def fan_sound(src, res):
    """FanSound del ventilador (o None)."""
    return getattr(res, "fan_sound", None) or objects.fan_sound_of(src, res)


def distance(a, b) -> float:
    """m entre dos puntos en mm."""
    return math.dist(a, b) / 1000.0


# ----------------------------------------------------------------- cálculo
def exterior(snd, side: str, place: str, r_m: float, area: str, period: str) -> nz.Level:
    """Nivel en el punto del vecino por una boca del ventilador."""
    lw = snd.lw(side) if snd is not None else None
    if not lw:
        lev = nz.Level([0.0] * len(fsnd.BANDS), 0.0)
        lev.notes.append(f"Sin potencia sonora del ventilador en {fsnd.SIDE_LABELS.get(side, side)}: escribe el "
                         "espectro LwA de la ficha en el ventilador (EspectroLwA)")
        return lev
    src = [nz.Source(fsnd.SIDE_LABELS.get(side, side), lw, r_m, nz.EXTERIOR_PLACES.get(place, 3.0))]
    lev = nz.check(nz.outdoor(src), "exterior", area, period)
    lev.notes.append(f"Boca en {place} (D_c = {nz.EXTERIOR_PLACES.get(place, 3.0):g} dB), a {r_m:.1f} m; sin "
                     "atenuación del conducto ni de la persiana entre el ventilador y la boca (del lado de la "
                     "seguridad)")
    if side == "radiado":
        lev.notes.append("Radiado: ventilador al aire libre (en sala, descuenta el aislamiento de sus cerramientos)")
    lev.notes += [f"Ventilador: {n}" for n in snd.notes]
    return lev


def exterior_silencer(snd, side, place, r_m, area, period, q):
    """Silenciador S&P que hace cumplir (o (None, None))."""
    lw = snd.lw(side) if snd is not None else None
    if not lw or side == "radiado":
        return None, None
    src = [nz.Source(side, lw, r_m, nz.EXTERIOR_PLACES.get(place, 3.0))]
    return nz.suggest_silencer(src, 0, q, lambda s: nz.check(nz.outdoor(s), "exterior", area, period))


def room(terms, ear, area_m2: float, height_m: float, t60: float, place: str, kind: str, use: str,
         period: str, a_bands=None) -> nz.Level:
    """Nivel en el oyente por el ruido propio de las bocas elegidas (LwA total del catálogo)."""
    from ..core import duct_noise as dn
    srcs, missing = [], []
    paths = fan_paths(terms, place)
    for t in terms:
        name, xyz, lwa = t[0], t[1], t[2]
        r = distance(xyz, ear)
        q = nz.directivity_q(place, outlet_area(t)) if outlet_area(t) else nz.ROOM_PLACES.get(place, 2.0)
        if lwa is None:
            missing.append(name)
        else:
            # ruido propio de la boca sin espectro: todo el LwA en 1000 Hz (ponderación 0); el término del local
            # no depende de la frecuencia (T igual en todas las bandas), así que el total A sale igual
            lw = [-99.0] * len(fsnd.BANDS)
            lw[fsnd.BANDS.index(1000)] = float(lwa)
            srcs.append(nz.Source(name, lw, r, q))
        if name in paths:
            srcs.append(nz.Source(f"{name} (ventilador)", paths[name].lw_room, r, q))
    lev = nz.check(nz.in_room(srcs, area_m2, height_m, t60, a_bands), kind, use, period)
    lev.notes.append("Rejillas y difusores: su ruido propio (LwA del catálogo a su caudal); directividad de "
                     f"cada boca por bandas ({nz.SRC_Q})")
    if paths:
        steps = next(iter(paths.values())).steps
        lev.notes.append(f"Ventilador por el conducto ({dn.SRC}): " +
                         "; ".join(f"{s_.what} −{sum(s_.db) / len(s_.db):.0f} dB de media" for s_ in steps))
        lev.notes += sorted({n_ for p_ in paths.values() for n_ in p_.notes})
    else:
        lev.notes.append("Ruido del ventilador por el conducto: PENDIENTE (el ventilador no tiene potencia sonora)")
    if missing:
        lev.notes.append("Sin LwA de catálogo: " + ", ".join(missing))
    return lev


def summary(lev: nz.Level) -> str:
    """Texto corto del resultado (para el punto del plano)."""
    if not lev.parts:
        return "PENDIENTE (sin potencia sonora)"
    if lev.limit is None:
        return f"{lev.lpa:.0f} dB(A)"
    return f"{lev.lpa:.0f} dB(A) / límite {lev.limit:.0f}: {lev.status}"


# ----------------------------------------------------------------- punto del plano
class NoisePoint(objects._Proxy):
    """Punto de comprobación de ruido (marca RU-…): dónde se ha comprobado y qué salió."""
    TYPE = "RedAire_NoisePoint"

    def __init__(self, obj):
        super().__init__(obj)
        g = "Ruido"
        obj.addProperty("App::PropertyString", "Comprobacion", g, "exterior (ventilador) | local (rejillas)")
        obj.addProperty("App::PropertyFloat", "NivelDBA", g, "Nivel calculado en el punto, dB(A)")
        obj.addProperty("App::PropertyFloat", "LimiteDBA", g, "Límite aplicado, dB(A) (0 = sin límite)")
        obj.addProperty("App::PropertyString", "Estado", g, "CUMPLE | NO CUMPLE | PENDIENTE")
        obj.addProperty("App::PropertyString", "Fuente", g, "Límite aplicado y su norma")
        obj.addProperty("App::PropertyStringList", "Notas", g, "Hipótesis y avisos del cálculo")

    def execute(self, obj):
        import Part
        b = obj.Placement.Base
        r = 250.0
        obj.Shape = Part.makeCompound([Part.makeCircle(r, App.Vector(0, 0, 0)),
                                       Part.makeCircle(r * 0.5, App.Vector(0, 0, 0))])
        obj.Placement.Base = b


@objects.undoable("Punto de ruido")
def make_point(doc, at, kind: str, lev: nz.Level):
    o = doc.addObject("Part::FeaturePython", "Ruido")
    NoisePoint(o)
    o.Placement.Base = App.Vector(*at)
    k = 1 + sum(1 for x in doc.Objects if objects.proxy_type(x) == "RedAire_NoisePoint" and x is not o)
    o.Label = f"RU-{k:02d}"
    o.Comprobacion = kind
    o.NivelDBA = round(lev.lpa, 1)
    o.LimiteDBA = float(lev.limit or 0.0)
    o.Estado = lev.status
    o.Fuente = lev.limit_src
    o.Notas = list(lev.notes)
    try:
        o.ViewObject.LineColor = (0.85, 0.1, 0.1) if lev.status == "NO CUMPLE" else (0.1, 0.55, 0.1)
        o.ViewObject.LineWidth = 3
    except Exception:
        pass
    doc.recompute()
    return o


# ----------------------------------------------------------------- panel
def _combo(items, current=None):
    c = QtWidgets.QComboBox()
    c.addItems(list(items))
    if current and current in items:
        c.setCurrentIndex(list(items).index(current))
    return c


class NoisePanel:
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
        w.setWindowTitle("RedAire · ruido")
        lay = QtWidgets.QVBoxLayout(w)
        self.step = step_label()
        lay.addWidget(self.step)
        lay.addWidget(keys_label(KEYS))
        row = QtWidgets.QHBoxLayout()
        self.r_fan = QtWidgets.QRadioButton("Ventilador al exterior")
        self.r_room = QtWidgets.QRadioButton("Rejillas en un local")
        self.r_fan.setChecked(True)
        row.addWidget(self.r_fan)
        row.addWidget(self.r_room)
        lay.addLayout(row)
        self.r_fan.toggled.connect(lambda on: tool.set_mode("fan" if on else "room"))

        # --- ventilador
        self.fan_box = QtWidgets.QGroupBox("Ventilador")
        g = QtWidgets.QFormLayout(self.fan_box)
        self.fan_info = QtWidgets.QLabel("")
        self.fan_info.setWordWrap(True)
        g.addRow(self.fan_info)
        self.spectrum = QtWidgets.QLineEdit()
        self.spectrum.setPlaceholderText("63 125 250 500 1k 2k 4k 8k (LwA de la ficha)")
        self.spectrum.setToolTip("Potencia sonora LwA por banda de la ficha del fabricante (8 valores). Vacío = "
                                 "la del catálogo o la estimada")
        self.use_spec = QtWidgets.QPushButton("Usar este espectro")
        self.use_spec.clicked.connect(tool.save_spectrum)
        r2 = QtWidgets.QHBoxLayout()
        r2.addWidget(self.spectrum)
        r2.addWidget(self.use_spec)
        g.addRow("Espectro LwA", r2)
        self.side = _combo([fsnd.SIDE_LABELS[s] for s in fsnd.SIDES], fsnd.SIDE_LABELS["descarga"])
        self.place = _combo(nz.EXTERIOR_PLACES, "fachada")
        self.area = _combo(nz.EXTERIOR_B1, "a: residencial")
        g.addRow("Boca que da al exterior", self.side)
        g.addRow("Dónde está la boca", self.place)
        g.addRow("Área acústica del vecino", self.area)
        lay.addWidget(self.fan_box)

        # --- local
        self.room_box = QtWidgets.QGroupBox("Local")
        f = QtWidgets.QFormLayout(self.room_box)
        self.terms_info = QtWidgets.QLabel("")
        self.terms_info.setWordWrap(True)
        f.addRow(self.terms_info)
        self.room_area = QtWidgets.QDoubleSpinBox()
        self.room_area.setRange(2, 5000)
        self.room_area.setValue(20.0)
        self.room_area.setSuffix(" m²")
        self.room_h = QtWidgets.QDoubleSpinBox()
        self.room_h.setRange(2.0, 20.0)
        self.room_h.setSingleStep(0.1)
        self.room_h.setValue(2.7)
        self.room_h.setSuffix(" m")
        self.t60 = QtWidgets.QDoubleSpinBox()
        self.t60.setRange(0.2, 4.0)
        self.t60.setSingleStep(0.1)
        self.t60.setValue(nz.T_DEFAULT)
        self.t60.setSuffix(" s")
        self.t60.setToolTip("Tiempo de reverberación. 0,6 s = local amueblado (criterio RedAire); aulas vacías "
                            "≤ 0,7 s según el DB-HR")
        self.calc_t = QtWidgets.QCheckBox("Calcular la reverberación con los materiales (UNE-EN 12354-6)")
        self.calc_t.setChecked(True)
        mats = list(nz.MATERIALS) + [nz.OWN_ALPHA]
        self.floor_mat = _combo(mats, "Pavimento reflectante (PVC, parquet pegado)")
        self.wall_mat = _combo(mats, "Hormigón, ladrillo guarnecido o yeso")
        self.ceil_mat = _combo(mats, nz.OWN_ALPHA)
        self.own_alpha = QtWidgets.QDoubleSpinBox()
        self.own_alpha.setRange(0.0, 1.0)
        self.own_alpha.setSingleStep(0.05)
        self.own_alpha.setValue(0.60)
        self.own_alpha.setToolTip("α (o αw) de la ficha del falso techo o panel acústico; se toma igual en todas "
                                  "las bandas")
        self.people = QtWidgets.QSpinBox()
        self.people.setRange(0, 2000)
        self.people.setToolTip("Personas sentadas en el local (UNE-EN 12354-6, tabla C.1, mínimo típico)")
        self.room_place = _combo(nz.ROOM_PLACES, "techo o pared")
        self.kind = _combo(["interior: objetivo de calidad (anexo II, tabla B)",
                            "colindante: límite de actividades (anexo III, tabla B2)"])
        self.use = _combo(nz.INTERIOR_B)
        f.addRow("Área", self.room_area)
        f.addRow("Altura", self.room_h)
        f.addRow(self.calc_t)
        f.addRow("Suelo", self.floor_mat)
        f.addRow("Paredes", self.wall_mat)
        f.addRow("Techo", self.ceil_mat)
        f.addRow("α de la ficha", self.own_alpha)
        f.addRow("Personas", self.people)
        f.addRow("Reverberación T (sin materiales)", self.t60)
        self.calc_t.toggled.connect(lambda on: (self.t60.setEnabled(not on), tool.update()))
        self.t60.setEnabled(False)
        f.addRow("Bocas en", self.room_place)
        f.addRow("Límite", self.kind)
        f.addRow("Uso y recinto", self.use)
        self.kind.currentIndexChanged.connect(self._fill_uses)
        lay.addWidget(self.room_box)

        g2 = QtWidgets.QFormLayout()
        self.period = _combo([nz.PERIOD_LABELS[p] for p in nz.PERIODS], nz.PERIOD_LABELS["noche"])
        self.dist = QtWidgets.QDoubleSpinBox()
        self.dist.setRange(0.5, 1000)
        self.dist.setDecimals(1)
        self.dist.setSuffix(" m")
        self.dist.setToolTip("Distancia de la boca al vecino (la pone el clic; puedes cambiarla)")
        g2.addRow("Periodo", self.period)
        g2.addRow("Distancia boca → vecino", self.dist)
        lay.addLayout(g2)

        self.result = QtWidgets.QLabel("")
        self.result.setWordWrap(True)
        lay.addWidget(self.result)
        self.save = QtWidgets.QPushButton("Guardar en el plano")
        self.save.clicked.connect(tool.save_point)
        lay.addWidget(self.save)
        for wdg in (self.side, self.place, self.area, self.period, self.room_place, self.kind, self.use,
                    self.floor_mat, self.wall_mat, self.ceil_mat):
            wdg.currentIndexChanged.connect(lambda *_: tool.update())
        for wdg in (self.dist, self.room_area, self.room_h, self.t60, self.own_alpha, self.people):
            wdg.valueChanged.connect(lambda *_: tool.update())

    def _fill_uses(self, *_):
        tab = nz.INTERIOR_B if self.kind.currentIndex() == 0 else nz.COLINDANTE_B2
        self.use.blockSignals(True)
        self.use.clear()
        self.use.addItems(list(tab))
        self.use.blockSignals(False)
        self.tool.update()

    def values(self):
        side = fsnd.SIDES[self.side.currentIndex()]
        period = nz.PERIODS[self.period.currentIndex()]
        kind = "interior" if self.kind.currentIndex() == 0 else "colindante"
        return side, self.place.currentText(), self.area.currentText(), period, kind, self.use.currentText()


class NoiseTool:
    def __init__(self, doc, view=None):
        self.doc = doc
        self.view = view or Gui.ActiveDocument.ActiveView
        self.mode = "fan"
        self.fan = None              # (ventilador, red, resultado)
        self.terms = []
        self.ear = None              # punto del oyente / vecino (mm)
        self.level = None
        self.panel = NoisePanel(self)
        self.cb = self.view.addEventCallback("SoEvent", self.on_event)
        try:
            Gui.Control.closeDialog()
            Gui.Control.showDialog(self.panel)
        except Exception:
            pass
        self.set_mode("fan")

    # --- estado
    def set_mode(self, mode):
        self.mode = mode
        self.ear, self.level = None, None
        p = self.panel
        p.fan_box.setVisible(mode == "fan")
        p.room_box.setVisible(mode == "room")
        self.update()

    def step_key(self):
        if self.mode == "fan":
            return "fan" if self.fan is None else ("fan_where" if self.ear is None else "fan_done")
        return "terms" if not self.terms else ("ear" if self.ear is None else "room_done")

    def update(self, done: str = ""):
        p = self.panel
        self.level = None
        if self.mode == "fan":
            self._fan_info()
            if self.fan is not None and self.ear is not None:
                side, place, area, period, _k, _u = p.values()
                snd = fan_sound(self.fan[0], self.fan[2])
                self.level = exterior(snd, side, place, p.dist.value(), area, period)
                if self.level.status == "NO CUMPLE":
                    q = self.fan[2].q_total
                    sel, lev2 = exterior_silencer(snd, side, place, p.dist.value(), area, period, q)
                    self.level.notes.insert(0, (f"Con un silenciador {sel.label} (ΔP {sel.dp:.0f} Pa) en la "
                                                f"{fsnd.SIDE_LABELS[side]}: {lev2.lpa:.0f} dB(A), CUMPLE. "
                                                "Ponlo con «Silenciador» en el conducto.") if sel else
                                            "Ningún silenciador S&P SIL-CZ/CZO lo arregla solo: aleja la boca, "
                                            "cámbiala de sitio o pon una pantalla")
        else:
            names = [t[0] + (f" ({t[2]:.0f} dB(A))" if t[2] is not None else " (sin LwA)") for t in self.terms]
            p.terms_info.setText("Bocas: " + ", ".join(names) if names else "")
            if self.terms and self.ear is not None:
                side, place, area, period, kind, use = p.values()
                a = (nz.absorption(p.room_area.value(), p.room_h.value(), p.floor_mat.currentText(),
                                   p.wall_mat.currentText(), p.ceil_mat.currentText(), p.own_alpha.value(),
                                   p.people.value()) if p.calc_t.isChecked() else None)
                self.level = room(self.terms, self.ear, p.room_area.value(), p.room_h.value(), p.t60.value(),
                                  p.room_place.currentText(), kind, use, period, a_bands=a)
        p.result.setText(self._result_html())
        p.save.setEnabled(self.level is not None)
        show_step(p.step, (done + " " if done else "") + STEPS[self.step_key()])

    def _fan_info(self):
        p = self.panel
        if self.fan is None:
            p.fan_info.setText("")
            return
        src, n, res = self.fan
        snd = fan_sound(src, res)
        fs = getattr(res, "fan_selection", None)
        head = f"<b>{src.Label}</b> ({n.Label})" + (f": {fs.model or ''} {fs.setting or ''}" if fs else "")
        if snd is None or not snd.lwa:
            txt = head + "<br>Sin datos acústicos: escribe el espectro LwA de la ficha y pulsa «Usar este espectro»."
        else:
            parts = [f"{fsnd.SIDE_LABELS[s]} {snd.total_a(s):.0f} dB(A)" for s in fsnd.SIDES if s in snd.lwa]
            txt = head + "<br>LwA: " + ", ".join(parts) + f" <i>({snd.status})</i><br><small>{snd.source}</small>"
        p.fan_info.setText(txt)
        own = list(getattr(src, "EspectroLwA", []) or [])
        if own and not p.spectrum.text():
            p.spectrum.setText(" ".join(f"{v:g}" for v in own))

    def _result_html(self):
        lev = self.level
        if lev is None:
            return ""
        if not lev.parts:
            return ("<p style='font-size:13pt'><b style='color:#8a6d00'>PENDIENTE</b>: ninguna fuente tiene "
                    "potencia sonora.</p>" + "".join(f"<br>• {n}" for n in lev.notes))
        col = {"CUMPLE": "#1a7f1a", "NO CUMPLE": "#c01818"}.get(lev.status, "#8a6d00")
        rows = [f"<p style='font-size:13pt'><b>{lev.lpa:.0f} dB(A)</b>"
                + (f" · límite {lev.limit:.0f} dB(A) · <b style='color:{col}'>{lev.status}</b>"
                   f" (margen {lev.margin:+.0f} dB)" if lev.limit is not None else "") + "</p>"]
        if lev.limit_src:
            rows.append(f"<small>{lev.limit_src}</small>")
        if len(lev.parts) > 1:
            rows.append("<br>" + ", ".join(f"{n}: {v:.0f}" for n, v in lev.parts))
        rows += [f"<br>• {n}" for n in lev.notes]
        return "".join(rows)

    # --- acciones
    def save_spectrum(self):
        if self.fan is None:
            show_step(self.panel.step, "Pincha antes el ventilador. " + STEPS["fan"])
            return
        txt = self.panel.spectrum.text().replace(";", " ").replace(",", ".").split()
        try:
            vals = [float(v) for v in txt]
        except ValueError:
            vals = []
        if vals and len(vals) != len(fsnd.BANDS):
            show_step(self.panel.step, "Hacen falta 8 valores (63, 125, 250, 500, 1000, 2000, 4000 y 8000 Hz). "
                      + STEPS[self.step_key()])
            return
        src = self.fan[0]
        from .commands import auto_calculate
        with objects.undo_step(self.doc, "Espectro del ventilador"):
            if not hasattr(src, "EspectroLwA"):
                objects.Source.add_fan_catalog_props(src)
            src.EspectroLwA = vals
            auto_calculate(self.doc, show=False)
        self.fan = next((f for f in fans(self.doc) if f[0] is src), self.fan)
        self.update("Espectro guardado en el ventilador." if vals else "Espectro borrado: se usa el del catálogo.")

    def save_point(self):
        if self.level is None or self.ear is None:
            return None
        o = make_point(self.doc, self.ear, "exterior (ventilador)" if self.mode == "fan" else "local (rejillas)",
                       self.level)
        App.Console.PrintMessage(f"RedAire: {o.Label}: {summary(self.level)}\n")
        self.update(f"{o.Label} guardado.")
        return o

    def pick(self, p):
        """Clic en el punto p (mm)."""
        if self.mode == "fan":
            hit = nearest_fan(self.doc, p) if self.fan is None or self.ear is not None and False else None
            if self.fan is None:
                if hit is None:
                    show_step(self.panel.step, "Ahí no hay ningún ventilador con su red calculada. " + STEPS["fan"])
                    return
                self.fan = hit
                self.update()
                return
            b = self.fan[0].Placement.Base
            self.ear = (p[0], p[1], _floor_cota(self.doc, p[2]) + EAR_MM)
            self.panel.dist.blockSignals(True)
            self.panel.dist.setValue(max(0.5, distance((b.x, b.y, b.z), self.ear)))
            self.panel.dist.blockSignals(False)
            self.update()
            return
        t = nearest_terminal(self.doc, p)
        if t is not None and self.ear is None:
            if all(t[0] != x[0] for x in self.terms):
                self.terms.append(t)
            self.update()
            return
        if not self.terms:
            show_step(self.panel.step, "Ahí no hay ninguna rejilla calculada. " + STEPS["terms"])
            return
        self.ear = (p[0], p[1], _floor_cota(self.doc, p[2]) + EAR_MM)
        self.update()

    def on_event(self, info):
        t = info.get("Type")
        if t == "SoKeyboardEvent" and info.get("State") == "DOWN":
            k = str(info.get("Key", "")).upper()
            if k == "ESCAPE":
                self.finish()
            elif k == "BACKSPACE":
                if self.ear is not None:
                    self.ear = None
                elif self.mode == "room" and self.terms:
                    self.terms.pop()
                elif self.mode == "fan":
                    self.fan = None
                self.update()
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
        self.pick(hit)

    def finish(self):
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
    if not fans(doc) and not terminals(doc):
        auto_calculate(doc, show=False)
    return NoiseTool(doc, view)
