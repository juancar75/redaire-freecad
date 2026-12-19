# SPDX-License-Identifier: GPL-3.0-or-later
"""Montante entre plantas, guiado (como en EasyDuct): cuadro con circuito, planta y cota de origen, planta y
cota de destino y sección; luego un clic en planta. Vale para extracción, admisión y cualquier circuito.
El cálculo está en ``core/riser.py``."""
from __future__ import annotations

import math

import FreeCAD as App
import FreeCADGui as Gui

from ..core import riser as rcore
from ..core.model import SYSTEM_LABELS
from . import objects
from .qt import QtWidgets


def _wt_message(parent, title, text, command="", warning=False):
    """Aviso con «? Ayuda» (whatsthis.message); el botón en marcha da la ficha si no se indica."""
    from .whatsthis import message
    if not command:
        try:
            from .commands import _CURRENT
            command = _CURRENT[0]
        except Exception:
            pass
    return message(parent, title, text, command, warning)

YELLOW = "QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }"
STATE = {"pick": None}


def default_circuit(doc) -> str:
    """Garaje: extracción; si no, el último circuito trazado."""
    try:
        from . import ambientes
        if ambientes.is_garage(doc):
            return "extraccion"
    except Exception:
        pass
    from .route_tool import last_circuit
    return last_circuit()


def dialog(doc, fls, active_label: str = "", circuit: str = ""):
    """Cuadro del montante. Devuelve dict con circuito, plantas, alturas, sección, o None si se cancela."""
    dlg = QtWidgets.QDialog(Gui.getMainWindow())
    dlg.setWindowTitle("RedAire · Montante entre plantas")
    lay = QtWidgets.QVBoxLayout(dlg)
    guide = QtWidgets.QLabel()
    guide.setWordWrap(True)
    guide.setStyleSheet(YELLOW)
    lay.addWidget(guide)
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)
    circ = QtWidgets.QComboBox()
    keys = list(SYSTEM_LABELS)
    circ.addItems([SYSTEM_LABELS[k] for k in keys])
    circ.setCurrentIndex(keys.index(circuit) if circuit in keys else 0)
    form.addRow("Circuito", circ)
    names = [f.Label for f in fls]
    i0 = names.index(active_label) if active_label in names else 0
    i1 = i0 + 1 if i0 + 1 < len(fls) else max(0, i0 - 1)

    def floor_row(label, idx):
        cb = QtWidgets.QComboBox()
        cb.addItems([f"{f.Label} (suelo {f.Cota:.0f} mm)" for f in fls])
        cb.setCurrentIndex(idx)
        sp = QtWidgets.QDoubleSpinBox()
        sp.setRange(0, 20000)
        sp.setDecimals(0)
        sp.setSingleStep(50)
        sp.setSuffix(" mm sobre el suelo")
        sp.setValue(float(getattr(fls[idx], "AlturaInstalacion", 2500.0) or 2500.0))
        cb.currentIndexChanged.connect(lambda i: sp.setValue(float(getattr(fls[i], "AlturaInstalacion", 2500.0)
                                                                    or 2500.0)))
        form.addRow(f"Planta de {label}", cb)
        form.addRow(f"Cota de {label}", sp)
        return cb, sp

    f0, h0 = floor_row("origen", i0)
    f1, h1 = floor_row("destino", i1)
    shape = QtWidgets.QComboBox()
    shape.addItems(objects.LINE_SHAPES)
    form.addRow("Sección", shape)
    sizes = {}
    for key, label in (("ancho", "Ancho"), ("alto", "Alto"), ("diametro", "Ø")):
        sp = QtWidgets.QDoubleSpinBox()
        sp.setRange(0, 5000)
        sp.setDecimals(0)
        sp.setSingleStep(50)
        sp.setSuffix(" mm (0 = la calcula RedAire)")
        form.addRow(label, sp)
        sizes[key] = sp

    def update():
        try:
            z0, z1 = rcore.heights(fls[f0.currentIndex()].Cota, h0.value(), fls[f1.currentIndex()].Cota,
                                   h1.value())
            txt = (f"Paso 1 de 2 · Montante de {SYSTEM_LABELS[keys[circ.currentIndex()]].lower()}: "
                   f"{'sube' if z1 > z0 else 'baja'} {abs(z1 - z0):.0f} mm, de la cota {z0:.0f} a la {z1:.0f}. "
                   "Pulsa Aceptar y luego haz clic en la planta donde va: si pinchas cerca de un conducto a esa "
                   "cota, se engancha a él (al final o con una te).")
            ok.setEnabled(True)
        except ValueError as e:
            txt = f"⚠ {e}"
            ok.setEnabled(False)
        guide.setText(txt)

    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    ok = bb.button(QtWidgets.QDialogButtonBox.Ok)
    from .whatsthis import add_help
    add_help(bb, "RedAire_Riser")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    for w in (f0, f1):
        w.currentIndexChanged.connect(lambda _i: update())
    for w in (h0, h1):
        w.valueChanged.connect(lambda _v: update())
    circ.currentIndexChanged.connect(lambda _i: update())
    update()
    if not (dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()):
        return None
    return {"circuit": keys[circ.currentIndex()], "floor0": fls[f0.currentIndex()], "h0": h0.value(),
            "floor1": fls[f1.currentIndex()], "h1": h1.value(), "shape": shape.currentText(),
            "ancho": sizes["ancho"].value(), "alto": sizes["alto"].value(), "diametro": sizes["diametro"].value()}


def make(doc, opts: dict, xy) -> tuple:
    """Crea el montante en (x, y) según ``opts`` (salida de ``dialog``). Devuelve (objeto, texto para el técnico)."""
    import Part
    from .route_tool import adopt_lines, existing_lines, save_circuit
    f0, f1 = opts["floor0"], opts["floor1"]
    z0, z1 = rcore.heights(f0.Cota, opts["h0"], f1.Cota, opts["h1"])
    sys_ = opts["circuit"]
    lines_objs = objects.lines_for_system(existing_lines(doc), sys_)
    lines = [ln for ln, _o in lines_objs]
    a, b, s0, s1 = rcore.plan(xy, z0, z1, lines)
    objects.begin(doc, "Montante")
    o = doc.addObject("Part::Feature", "Montante")
    o.Shape = Part.LineSegment(App.Vector(*a), App.Vector(*b)).toShape()
    objects.tag_line(o, sys_)
    if opts.get("shape", "auto") != "auto" or opts.get("ancho") or opts.get("alto") or opts.get("diametro"):
        objects.set_line_size(o, opts.get("shape", "auto"), opts.get("ancho", 0.0), opts.get("alto", 0.0),
                              opts.get("diametro", 0.0))
    for s in (s0, s1):
        if s.index is not None:
            adopt_lines(doc, [o], lines_objs[s.index][1])
            break
    objects.end(doc)
    save_circuit(sys_)
    return o, rcore.describe(f0.Label, f1.Label, a, b, s0, s1)


def start(doc=None):
    """Herramienta completa: cuadro, clic en planta, crear y calcular."""
    from . import floors as fl
    from .floors import PickPoints
    doc = doc or App.ActiveDocument
    fls = fl.floors(doc)
    if len(fls) < 1:
        _wt_message(Gui.getMainWindow(), "RedAire · Montante",
                                          "Crea antes las plantas (botón Plantas): el montante va de una a otra.", "RedAire_Riser")
        return
    opts = dialog(doc, fls, fl._active_label(), default_circuit(doc))
    if not opts:
        return
    z0 = opts["floor0"].Cota + opts["h0"]
    bar = Gui.getMainWindow().statusBar()

    def done(pts):
        STATE["pick"] = None
        from .commands import auto_calculate
        with objects.undo_step(doc, "Montante"):     # montante y cálculo: un solo Ctrl+Z
            o, txt = make(doc, opts, pts[0][:2])
            auto_calculate(doc)
        try:
            from . import guide_panel
            guide_panel.refresh()
        except Exception:
            pass
        App.Console.PrintMessage("RedAire: " + txt + "\n")
        bar.showMessage("RedAire: " + txt, 15000)
        _wt_message(Gui.getMainWindow(), "RedAire · Montante", "Paso 2 de 2 · " + txt, "RedAire_Riser")

    try:
        fl.activate(opts["floor0"])
    except Exception:
        pass
    bar.showMessage(f"RedAire · Montante: clic en {opts['floor0'].Label} donde va (cerca de un conducto se "
                    "engancha a él). Esc cancela.")
    STATE["pick"] = PickPoints(Gui.ActiveDocument.ActiveView, 1, z0, done,
                               lambda t: bar.showMessage("RedAire · Montante: " + t))


# ------------------------------------------------------------------ vertical hasta cubierta (zonas comunes)
def _floor_rows(doc):
    """[(nombre, cota, altura libre)] de las plantas de uso (sin la cubierta), de abajo arriba."""
    from . import floors as fl
    return [(f.Label, float(f.Cota), fl.altura_libre(f)) for f in fl.floors(doc) if not fl.is_roof(f)]


def _openings_xy(doc, z_min: float):
    """Tomas y aberturas de admisión dibujadas por encima de z_min (para la distancia de 3 m de la boca)."""
    out = []
    for o in doc.Objects:
        t = objects.proxy_type(o)
        if t == "RedAire_NaturalOpening" or (t == "RedAire_Terminal" and getattr(o, "Tipo", "") == "toma"):
            b = o.Placement.Base
            if b.z >= z_min:
                out.append((o.Label, b.x, b.y))
    return out


def roof_floor(doc):
    """Planta marcada como cubierta (la más alta), o None si el técnico no ha cargado el plano de cubierta."""
    from . import floors as fl
    r = [f for f in fl.floors(doc) if fl.is_roof(f)]
    return r[-1] if r else None


def origins(doc):
    """[(texto, local o None, planta)]: locales de zonas comunes y húmedos de vivienda con su planta, y luego las
    plantas de uso."""
    from . import floors as fl
    from . import zonas
    out = []
    for r in zonas.rooms(doc):
        pts = list(getattr(r, "Puntos", []) or [])
        f = fl.floor_for_z(doc, float(pts[0].z)) if pts else None
        if f is not None and not fl.is_roof(f):
            out.append((f"Local {r.Label} ({f.Label})", r, f))
    from . import viviendas
    for r in viviendas.rooms(doc):
        if not viviendas.V.is_wet(viviendas.kind_of(r)):
            continue
        pts = list(getattr(r, "Puntos", []) or [])
        f = fl.floor_for_z(doc, float(pts[0].z)) if pts else None
        if f is not None and not fl.is_roof(f):
            out.append((f"Local {r.Label}, vivienda {r.Vivienda} ({f.Label})", r, f))
    out += [(f"Planta {f.Label} (suelo {f.Cota:.0f} mm), sin local", None, f)
            for f in fl.floors(doc) if not fl.is_roof(f)]
    return out


def destinations(doc, origin):
    """[(texto, clave, planta)] a donde puede ir la vertical desde ``origin``: la cubierta de su plano, las plantas
    de encima (al conducto de esa planta) y, solo si no hay plano de cubierta, la cubierta estimada."""
    from . import floors as fl
    from ..core.plantas import FORJADO
    out = []
    rf = roof_floor(doc)
    if rf is not None:
        out.append((f"Cubierta: {rf.Label} (plano, cota {rf.Cota:.0f} mm)", "roof", rf))
    else:
        rows = _floor_rows(doc)
        if rows:
            out.append((f"Cubierta SIN plano (cota estimada {rcore.roof_level(rows, FORJADO):.0f} mm)",
                        "estimated", None))
    out += [(f"{f.Label}: al conducto de esa planta (suelo {f.Cota:.0f} mm)", "floor", f)
            for f in fl.floors(doc) if not fl.is_roof(f) and f.Cota > float(origin.Cota) + 1.0]
    return out


ESTIMATED = ("⚠ No hay plano de cubierta: la cota de la cubierta es ESTIMADA (suelo de la planta más alta + su "
             "altura libre + 300 mm de forjado) y RedAire no ve tomas, ventanas ni castillete. Añádela en «Plantas» → "
             "«Añadir planta» → «Cubierta del edificio», con su cota real y su DXF.")


def _roof_z(doc, dest: str):
    rf = roof_floor(doc) if dest == "roof" else None
    return float(rf.Cota) if rf is not None else None


def roof_hint(doc, floor, h: float, walkable: bool = False, dest: str = "", dest_floor=None, hybrid: bool = False,
              obstacles=(), up_mm=None) -> str:
    """Recuadro amarillo antes del clic: de dónde a dónde va, qué forjados cruza y qué clic toca."""
    from ..core.plantas import FORJADO
    dest = dest or ("roof" if roof_floor(doc) is not None else "estimated")
    if dest == "floor":
        h1 = float(getattr(dest_floor, "AlturaInstalacion", 2500.0) or 2500.0)
        z0, z1 = rcore.heights(floor.Cota, h, dest_floor.Cota, h1)
        n = sum(1 for _n, c, _l in _floor_rows(doc) if z0 < c <= z1)
        return (f"Vertical de {floor.Label} (cota {z0:.0f}) a {dest_floor.Label} (cota {z1:.0f}): cruza {n} "
                "forjado(s). Un clic en el patinillo, junto al conducto de la planta de origen: se engancha a los "
                "conductos de las dos plantas.")
    p = rcore.roof_plan(_floor_rows(doc), float(floor.Cota) + h, FORJADO, walkable, _roof_z(doc, dest), hybrid,
                        obstacles, up_mm)
    txt = (f"Vertical de {floor.Label} (cota {p.z0:.0f}) a la cubierta (cota {p.z_roof:.0f}) y su boca de expulsión "
           f"(cota {p.z_top:.0f}, {p.z_top - p.z_roof:.0f} mm sobre la cubierta). {('✗ ' if p.ok is False else '')}"
           f"{p.notes[0]}. Cruza {len(p.slabs)} forjado(s): "
           f"{', '.join(n for n, _c in p.slabs)}. Clic 1: en el patinillo de {floor.Label}, junto al conducto. "
           "Clic 2: en el plano de cubierta, donde va la boca (en el mismo sitio si sube recta), lejos de tomas, "
           "ventanas y puertas (3 m).")
    return (ESTIMATED + " " + txt) if dest == "estimated" else txt


def make_roof(doc, floor, h: float, xy, walkable: bool = False, circuit: str = "extraccion", xy_top=None,
              dest: str = "", origin: str = "", hybrid: bool = False, obstacles=(), up_mm=None):
    """Crea la vertical desde el conducto de ``floor`` (a h mm sobre su suelo) hasta la boca en cubierta (en
    ``xy_top`` si el técnico la ha puesto en otro sitio del plano de cubierta). ``dest``: "roof" (plano de
    cubierta) o "estimated"; por defecto, la del plano si la hay. Devuelve (objeto, RoofRiser, texto)."""
    import Part
    from ..core.plantas import FORJADO
    from .route_tool import adopt_lines, existing_lines, save_circuit
    dest = dest or ("roof" if roof_floor(doc) is not None else "estimated")
    rows = _floor_rows(doc)
    zr = _roof_z(doc, dest)
    p = rcore.roof_plan(rows, float(floor.Cota) + h, FORJADO, walkable, zr, hybrid, obstacles, up_mm)
    lines_objs = objects.lines_for_system(existing_lines(doc), circuit)
    s0 = rcore.snap(xy, p.z0, [ln for ln, _o in lines_objs])
    x, y = (s0.point[0], s0.point[1]) if s0.kind != "libre" else xy
    z0 = s0.point[2] if s0.kind != "libre" else p.z0
    p = rcore.roof_plan(rows, z0, FORJADO, walkable, zr, hybrid, obstacles, up_mm)
    disc = None
    fan0 = fan_of(doc, origin or floor.Label, z0)
    if fan0 is not None and math.dist((fan0.Placement.Base.x, fan0.Placement.Base.y), (x, y)) < 5.0:
        disc = objects.fan_discharge(fan0)           # extractor al pie: la vertical sale de su descarga (o colector)
    if disc is not None:
        dx, dy, dz_ = disc["point"]
        route = rcore.roof_route((dx, dy), tuple(xy_top[:2]) if xy_top else (dx, dy), dz_, p)
        pts = [(x, y, z0)] + route
    else:
        route = pts = rcore.roof_route((x, y), tuple(xy_top[:2]) if xy_top else (x, y), z0, p)
    o = doc.addObject("Part::Feature", "VerticalCubierta")
    o.Shape = (Part.LineSegment(App.Vector(*pts[0]), App.Vector(*pts[1])).toShape() if len(pts) == 2
               else Part.makePolygon([App.Vector(*q) for q in pts]))
    objects.tag_line(o, circuit)
    g = "Vertical hasta cubierta"
    o.addProperty("App::PropertyString", "Origen", g, "Local o planta de donde sale")
    o.Origen = origin or floor.Label
    o.addProperty("App::PropertyString", "Forjados", g, "Forjados que atraviesa (sectorización)")
    o.Forjados = ", ".join(n for n, _c in p.slabs)
    o.addProperty("App::PropertyFloat", "CotaCubierta", g, "Cara superior de la cubierta (mm)")
    o.CotaCubierta = p.z_roof
    o.addProperty("App::PropertyBool", "CubiertaEstimada", g,
                  "Sin plano de cubierta: cota estimada (planta más alta + altura libre + forjado)")
    o.CubiertaEstimada = dest == "estimated"
    o.addProperty("App::PropertyBool", "CubiertaTransitable", g, "Boca a 2 m sobre la cubierta (HS 3, 3.2.1.5)")
    o.CubiertaTransitable = bool(walkable)
    o.addProperty("App::PropertyBool", "Hibrida", g, "Ventilación híbrida: la boca cumple el HS 3, 3.2.1.5")
    o.Hibrida = bool(hybrid)
    o.addProperty("App::PropertyFloatList", "Obstaculos", g,
                  "Obstáculos en la cubierta a menos de 10 m: altura (m) y distancia (m), por pares")
    o.Obstaculos = [v for hd in (obstacles or ()) for v in hd]
    o.addProperty("App::PropertyFloat", "AlturaBoca", g, "Altura de la boca sobre la cubierta (mm)")
    o.AlturaBoca = p.z_top - p.z_roof
    if s0.index is not None:
        adopt_lines(doc, [o], lines_objs[s0.index][1])
    save_circuit(circuit)
    bx, by = pts[-1][0], pts[-1][1]
    near = rcore.expulsion_clearance((bx, by), _openings_xy(doc, p.z_roof - 500.0))
    txt = (f"Vertical de {o.Origen} a cubierta: {p.z_top - z0:.0f} mm, "
           + ("enganchada al conducto" if s0.kind != "libre" else "sin conducto al pie: llévalo hasta ella")
           + (f", sale de la descarga de {fan0.Label}" + (" (colector de sus cajas en paralelo)"
                                                           if disc.get("collector") else "") if disc is not None else "")
           + (f", sale por encima de la cubierta y corre {math.hypot(bx - route[0][0], by - route[0][1]) / 1000:.1f} m "
              "hasta la boca" if len(route) > 2 else "")
           + f"; {('⚠ ' if p.ok is False else '')}{p.notes[0]}. Cruza {len(p.slabs)} forjado(s) "
           f"({o.Forjados}): patinillo EI, conducto EI o compuerta en cada forjado (DB-SI SI 1, 3).")
    if dest == "estimated":
        txt = ESTIMATED + " " + txt
    if near:
        txt += " ⚠ A menos de 3 m de la boca: " + ", ".join(f"{n} ({d / 1000:.1f} m)" for n, d in near) + \
               " (HS 3, 3.2.1.4): mueve la boca."
    else:
        txt += (" Ninguna toma de RedAire a menos de 3 m; el círculo de 3 m del plano (capa RA_EXPULSION) te deja "
                "ver ventanas, puertas y terrazas del plano de cubierta.")
    fan = fan_of(doc, o.Origen, z0)
    if fan is not None:
        ensure_outlet(doc, o)
        txt += (f" Es la descarga de {fan.Label}: la vertical y la salida a la atmósfera se suman a su presión "
                "(boca de expulsión). Siguiente: la rejilla de aporte en el muro del local.")
    else:
        txt += (" Siguiente: el extractor en cubierta (S&P CVAB / CAB ECOWATT): «Ventilador», el local, y clic en la "
                "boca; o, si va en el local, ponlo allí y la vertical será su descarga.")
    return o, p, txt


def fan_of(doc, origin: str, z: float):
    """Extractor del local ``origin`` (propiedad Local) o, si no, el que está en esa planta a la cota z."""
    fans = [x for x in doc.Objects if objects.proxy_type(x) == "RedAire_Source"]
    own = [x for x in fans if str(getattr(x, "Local", "")) == origin]
    if own:
        return own[0]
    near = [x for x in fans if abs(float(x.Placement.Base.z) - z) < 1.0 and getattr(x, "FuncionGaraje", "")]
    return near[0] if len(near) == 1 else None


def outlet_of(doc, v):
    """Boca de expulsión (terminal «salida exterior») en lo alto de la vertical ``v``, o None."""
    top = v.Shape.Vertexes[-1].Point
    for t in doc.Objects:
        if objects.proxy_type(t) == "RedAire_Terminal" and getattr(t, "Tipo", "") == "salida exterior":
            b = t.Placement.Base
            if abs(b.x - top.x) < 1.0 and abs(b.y - top.y) < 1.0 and abs(b.z - top.z) < 1.0:
                return t
    return None


def ensure_outlet(doc, v):
    """La vertical es la descarga de un extractor que está abajo: su boca lleva la salida exterior, que toma
    todo el caudal de las rejillas y suma su pérdida a la del extractor (core/solver.py)."""
    t = outlet_of(doc, v)
    if t is None:
        t = objects.make_terminal(v.Shape.Vertexes[-1].Point, 0.0, doc, kind="salida exterior")
        t.Label = f"Boca de expulsión {getattr(v, 'Origen', '') or v.Label}".strip()
        t.PerdidaPropia = 0.0
    return t


def roof_verticals(doc):
    return [o for o in doc.Objects if hasattr(o, "Forjados") and hasattr(o, "CotaCubierta")]


def start_roof(doc=None):
    """Herramienta guiada: pregunta origen (local o planta) y destino (cubierta de su plano, otra planta o, sin
    plano, la cubierta estimada y avisada); clic en el patinillo y clic en el plano de cubierta para la boca."""
    from . import floors as fl
    from .floors import PickPoints
    doc = doc or App.ActiveDocument
    org = origins(doc) if doc is not None else []
    if not org:
        _wt_message(Gui.getMainWindow(), "RedAire · Vertical hasta cubierta",
                    "Crea antes las plantas (botón Plantas) y, si puedes, la cubierta con su plano («Añadir planta» → "
                    "«Cubierta del edificio»): la vertical sale de un local o planta y llega a la cubierta, y RedAire "
                    "cuenta los forjados con sus cotas.", "RedAire_RoofRiser", warning=True)
        return
    dlg = QtWidgets.QDialog(Gui.getMainWindow())
    dlg.setWindowTitle("RedAire · Vertical hasta cubierta")
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel()
    info.setWordWrap(True)
    info.setStyleSheet(YELLOW)
    lay.addWidget(info)
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)
    cb = QtWidgets.QComboBox()
    cb.addItems([t for t, _r, _f in org])
    form.addRow("Origen (de dónde sale)", cb)
    dcb = QtWidgets.QComboBox()
    form.addRow("Destino (a dónde llega)", dcb)
    walk = QtWidgets.QCheckBox("Cubierta transitable (boca a 2 m)")
    form.addRow(walk)
    hyb = QtWidgets.QCheckBox("Ventilación híbrida (HS 3, 3.2.1.5: altura mínima de la boca)")
    form.addRow(hyb)
    obh = QtWidgets.QDoubleSpinBox()
    obh.setRange(0.0, 50.0)
    obh.setDecimals(2)
    obh.setSuffix(" m")
    form.addRow("Obstáculo en la cubierta a < 10 m: altura (0 = ninguno)", obh)
    obd = QtWidgets.QDoubleSpinBox()
    obd.setRange(0.0, 10.0)
    obd.setDecimals(2)
    obd.setSuffix(" m")
    form.addRow("Distancia de la boca a ese obstáculo", obd)
    upw = QtWidgets.QDoubleSpinBox()
    upw.setRange(0.0, 20000.0)
    upw.setDecimals(0)
    upw.setSuffix(" mm")
    form.addRow("Altura de la boca sobre la cubierta (0 = la que pide)", upw)

    def extra():
        obst = [(obh.value(), obd.value())] if obh.value() > 0 else []
        return hyb.isChecked(), obst, (upw.value() or None)
    dests = []

    def fill_dest(*_):
        dests[:] = destinations(doc, org[cb.currentIndex()][2])
        dcb.blockSignals(True)
        dcb.clear()
        dcb.addItems([t for t, _k, _f in dests])
        dcb.blockSignals(False)
        update()

    def update(*_):
        f = org[cb.currentIndex()][2]
        if not dests:
            info.setText("⚠ No hay plantas encima ni cubierta: añade la cubierta en «Plantas».")
            ok.setEnabled(False)
            return
        _t, k, df = dests[max(dcb.currentIndex(), 0)]
        walk.setEnabled(k != "floor")
        try:
            hy, obst, up = extra()
            for w in (obh, obd):
                w.setEnabled(hy and k != "floor")
            info.setText(roof_hint(doc, f, float(getattr(f, "AlturaInstalacion", 2500.0) or 2500.0),
                                   walk.isChecked(), k, df, hy, obst, up))
            info.setStyleSheet(YELLOW.replace("#fff4d6", "#ffe0d6") if k == "estimated" else YELLOW)
            ok.setEnabled(True)
        except ValueError as e:
            info.setText(f"⚠ {e}")
            ok.setEnabled(False)

    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    ok = bb.button(QtWidgets.QDialogButtonBox.Ok)
    from .whatsthis import add_help
    add_help(bb, "RedAire_RoofRiser")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    cb.currentIndexChanged.connect(fill_dest)
    dcb.currentIndexChanged.connect(update)
    walk.toggled.connect(update)
    hyb.toggled.connect(update)
    for w in (obh, obd, upw):
        w.valueChanged.connect(update)
    fill_dest()
    if not (dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()) or not dests:
        return
    label, room, f = org[cb.currentIndex()]
    _t, kind, df = dests[max(dcb.currentIndex(), 0)]
    origin = room.Label if room is not None else f.Label
    h = float(getattr(f, "AlturaInstalacion", 2500.0) or 2500.0)
    walkable = walk.isChecked() and kind != "floor"
    hybrid, obstacles, up_mm = extra()
    circuit = default_circuit(doc) or "extraccion"
    bar = Gui.getMainWindow().statusBar()

    def finish(txt):
        try:
            from . import guide_panel
            guide_panel.refresh()
        except Exception:
            pass
        App.Console.PrintMessage("RedAire: " + txt + "\n")
        bar.showMessage("RedAire: " + txt, 20000)
        _wt_message(Gui.getMainWindow(), "RedAire · Vertical hasta cubierta", txt, "RedAire_RoofRiser",
                    warning="⚠" in txt)

    def status(t):
        bar.showMessage("RedAire · Vertical hasta cubierta: " + t)

    if kind == "floor":                         # a otra planta: montante enganchado a los dos conductos
        def done_floor(pts):
            STATE["pick"] = None
            from .commands import auto_calculate
            opts = {"floor0": f, "floor1": df, "h0": h, "circuit": circuit,
                    "h1": float(getattr(df, "AlturaInstalacion", 2500.0) or 2500.0)}
            with objects.undo_step(doc, "Vertical entre plantas"):
                _o, txt = make(doc, opts, pts[0][:2])
                auto_calculate(doc)
            finish(f"Vertical de {origin} a {df.Label}: " + txt)
        fl.activate(f)
        status(f"clic en el patinillo de {f.Label} (junto al conducto). Esc cancela.")
        STATE["pick"] = PickPoints(Gui.ActiveDocument.ActiveView, 1, float(f.Cota) + h, done_floor, status)
        return

    def done_top(xy0, pts):
        STATE["pick"] = None
        from .commands import auto_calculate
        with objects.undo_step(doc, "Vertical hasta cubierta"):
            _o, _p, txt = make_roof(doc, f, h, xy0, walkable, circuit, pts[0][:2], kind, origin, hybrid, obstacles,
                                    up_mm)
            auto_calculate(doc)
        finish(txt)

    def done_foot(pts):
        xy0 = pts[0][:2]
        rf = roof_floor(doc) if kind == "roof" else None
        if rf is None:                            # sin plano de cubierta no hay dónde mirar: sube recta, avisado
            done_top(xy0, [xy0])
            return
        fl.activate(rf)
        status(f"clic 2: en el plano de {rf.Label}, donde va la boca (en el mismo sitio si sube recta; a 3 m de "
               "tomas, ventanas y puertas). Esc cancela.")
        STATE["pick"] = PickPoints(Gui.ActiveDocument.ActiveView, 1, float(rf.Cota), lambda p2: done_top(xy0, p2),
                                   status)

    fl.activate(f)
    status(f"clic 1: en el patinillo de {origin} ({f.Label}), junto al conducto. Esc cancela.")
    STATE["pick"] = PickPoints(Gui.ActiveDocument.ActiveView, 1, float(f.Cota) + h, done_foot, status)
