# SPDX-License-Identifier: GPL-3.0-or-later
"""Montante entre plantas, guiado (como en EasyDuct): cuadro con circuito, planta y cota de origen, planta y
cota de destino y sección; luego un clic en planta. Vale para extracción, admisión y cualquier circuito.
El cálculo está en ``core/riser.py``."""
from __future__ import annotations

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
        if ambientes.current(doc) == "garaje":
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
    from . import floors as fl
    return [(f.Label, float(f.Cota), fl.altura_libre(f)) for f in fl.floors(doc)]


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


def roof_hint(doc, floor, h: float, walkable: bool = False) -> str:
    """Recuadro amarillo antes del clic: de dónde a dónde va y qué forjados cruza."""
    from ..core.plantas import FORJADO
    rows = _floor_rows(doc)
    p = rcore.roof_plan(rows, float(floor.Cota) + h, FORJADO, walkable)
    return (f"Vertical hasta cubierta: de {floor.Label} (cota {p.z0:.0f}) a la boca de expulsión (cota {p.z_top:.0f}, "
            f"{p.z_top - p.z_roof:.0f} mm sobre la cubierta). Cruza {len(p.slabs)} forjado(s): "
            f"{', '.join(n for n, _c in p.slabs)}. Haz clic en el patinillo, junto al conducto de la planta para que "
            "se enganche a él.")


def make_roof(doc, floor, h: float, xy, walkable: bool = False, circuit: str = "extraccion"):
    """Crea la vertical desde el conducto de ``floor`` (a h mm sobre su suelo) hasta la boca en cubierta.
    Devuelve (objeto, RoofRiser, texto para el técnico)."""
    import Part
    from ..core.plantas import FORJADO
    from .route_tool import adopt_lines, existing_lines, save_circuit
    rows = _floor_rows(doc)
    p = rcore.roof_plan(rows, float(floor.Cota) + h, FORJADO, walkable)
    lines_objs = objects.lines_for_system(existing_lines(doc), circuit)
    s0 = rcore.snap(xy, p.z0, [ln for ln, _o in lines_objs])
    x, y = (s0.point[0], s0.point[1]) if s0.kind != "libre" else xy
    z0 = s0.point[2] if s0.kind != "libre" else p.z0
    p = rcore.roof_plan(rows, z0, FORJADO, walkable)
    o = doc.addObject("Part::Feature", "VerticalCubierta")
    o.Shape = Part.LineSegment(App.Vector(x, y, z0), App.Vector(x, y, p.z_top)).toShape()
    objects.tag_line(o, circuit)
    g = "Vertical hasta cubierta"
    o.addProperty("App::PropertyString", "Forjados", g, "Forjados que atraviesa (sectorización)")
    o.Forjados = ", ".join(n for n, _c in p.slabs)
    o.addProperty("App::PropertyFloat", "CotaCubierta", g, "Cara superior de la cubierta (mm)")
    o.CotaCubierta = p.z_roof
    o.addProperty("App::PropertyBool", "CubiertaTransitable", g, "Boca a 2 m sobre la cubierta (HS 3, 3.2.1.5)")
    o.CubiertaTransitable = bool(walkable)
    if s0.index is not None:
        adopt_lines(doc, [o], lines_objs[s0.index][1])
    save_circuit(circuit)
    near = rcore.expulsion_clearance((x, y), _openings_xy(doc, p.z_roof - 500.0))
    txt = (f"Vertical de {floor.Label} a cubierta: {p.z_top - z0:.0f} mm, "
           + ("enganchada al conducto" if s0.kind != "libre" else "sin conducto al pie: llévalo hasta ella")
           + f"; boca a {p.z_top - p.z_roof:.0f} mm sobre la cubierta. Cruza {len(p.slabs)} forjado(s) "
           f"({o.Forjados}): patinillo EI, conducto EI o compuerta en cada forjado (DB-SI SI 1, 3).")
    if near:
        txt += " ⚠ A menos de 3 m de la boca: " + ", ".join(f"{n} ({d / 1000:.1f} m)" for n, d in near) + \
               " (HS 3, 3.2.1.4): mueve la vertical."
    else:
        txt += " Ninguna toma dibujada a menos de 3 m (comprueba ventanas, puertas y terrazas del plano)."
    txt += (" Siguiente: el extractor en cubierta (S&P CVAB / CAB ECOWATT) en la boca, o, si va en el local, "
            "deja aquí la descarga.")
    return o, p, txt


def roof_verticals(doc):
    return [o for o in doc.Objects if hasattr(o, "Forjados") and hasattr(o, "CotaCubierta")]


def start_roof(doc=None):
    """Herramienta guiada: planta de origen y cubierta transitable, clic en el patinillo, crear y calcular."""
    from . import floors as fl
    from .floors import PickPoints
    doc = doc or App.ActiveDocument
    fls = fl.floors(doc)
    if not fls:
        _wt_message(Gui.getMainWindow(), "RedAire · Vertical hasta cubierta",
                    "Crea antes las plantas (botón Plantas): la vertical sube de una planta a la cubierta y RedAire "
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
    cb.addItems([f"{f.Label} (suelo {f.Cota:.0f} mm)" for f in fls])
    names = [f.Label for f in fls]
    act = fl._active_label()
    cb.setCurrentIndex(names.index(act) if act in names else 0)
    form.addRow("Planta del local (pie)", cb)
    walk = QtWidgets.QCheckBox("Cubierta transitable (boca a 2 m)")
    form.addRow(walk)

    def update(*_):
        f = fls[cb.currentIndex()]
        try:
            info.setText(roof_hint(doc, f, float(getattr(f, "AlturaInstalacion", 2500.0) or 2500.0),
                                   walk.isChecked()))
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
    cb.currentIndexChanged.connect(update)
    walk.toggled.connect(update)
    update()
    if not (dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()):
        return
    f = fls[cb.currentIndex()]
    h = float(getattr(f, "AlturaInstalacion", 2500.0) or 2500.0)
    walkable = walk.isChecked()
    bar = Gui.getMainWindow().statusBar()

    def done(pts):
        STATE["pick"] = None
        from .commands import auto_calculate
        with objects.undo_step(doc, "Vertical hasta cubierta"):
            _o, _p, txt = make_roof(doc, f, h, pts[0][:2], walkable)
            auto_calculate(doc)
        try:
            from . import guide_panel
            guide_panel.refresh()
        except Exception:
            pass
        App.Console.PrintMessage("RedAire: " + txt + "\n")
        bar.showMessage("RedAire: " + txt, 20000)
        _wt_message(Gui.getMainWindow(), "RedAire · Vertical hasta cubierta", txt, "RedAire_RoofRiser",
                    warning="⚠" in txt)

    try:
        fl.activate(f)
    except Exception:
        pass
    bar.showMessage(f"RedAire · Vertical hasta cubierta: clic en el patinillo de {f.Label} (junto al conducto). "
                    "Esc cancela.")
    STATE["pick"] = PickPoints(Gui.ActiveDocument.ActiveView, 1, float(f.Cota) + h, done,
                               lambda t: bar.showMessage("RedAire · Vertical hasta cubierta: " + t))
