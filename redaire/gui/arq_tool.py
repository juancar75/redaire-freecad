# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconocer el plano de arquitectura de una planta (``core/arq.py``) y usarlo, siempre con el sí del técnico:

- **Reconocer plano** (:func:`run_recognize`): tabla con lo que RedAire cree que es cada capa (muros, pilares,
  puertas, ventanas, rótulos, plazas, coches…) y por qué; el técnico la corrige y acepta. Se guarda en la planta
  (``CapasArq``) y se recuerda para el siguiente plano con las mismas capas (preferencias de RedAire).
- **Contar plazas** (:func:`start_count`, garaje): marca en la vista cada plaza encontrada (bloques de coche,
  rectángulos y huecos entre rayas) y propone el número; al aceptar pasa a ``Plazas`` de la planta.
- **Locales desde el plano** (:func:`start_rooms`, viviendas): dos esquinas que abarquen la vivienda; lee sus
  rótulos (DORMITORIO, SALÓN, COCINA, BAÑO…), saca el contorno de cada local y propone la tabla; al aceptar crea
  los locales (``RedAire_DwellingRoom``).
- **Pinchar dentro** (:func:`region_at`): contorno cerrado alrededor de un clic, para Zona de garaje, Local de
  vivienda y Local de zonas comunes (``zone_tool.ZoneTool``).
"""
from __future__ import annotations

import json
import os

import FreeCAD as App

from ..core import arq
from ..core import dxf
from . import objects

PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"
PARAM_ROLES = "CapasArquitectura"       # {capa: rol} elegido por el técnico (se recuerda entre planos)
PROP = "CapasArq"
CMD_READ = "RedAire_ReadPlan"
CMD_COUNT = "RedAire_CountParking"
CMD_ROOMS = "RedAire_DwFromPlan"
MARK_R = 600.0                           # radio de la marca de cada plaza en la vista (mm)

_CACHE = {}                              # (ruta, fecha, unidades, opciones) → Drawing
LAST = []                                # último panel abierto (Contar plazas), para las pruebas con FreeCAD real


# ------------------------------------------------------------------ plano y roles de la planta
def _floors(doc):
    from . import floors as fl
    return fl.floors(doc)


def active_floor(doc):
    """Planta activa (o la primera), o None."""
    from . import floors as fl
    fls = fl.floors(doc)
    return next((x for x in fls if x.Label == fl._active_label()), fls[0] if fls else None)


def has_plan(floor) -> bool:
    return floor is not None and bool(getattr(floor, "ArchivoDXF", "")) and os.path.exists(floor.ArchivoDXF)


def drawing(floor):
    """Plano entero de la planta (todas las capas, con textos y bloques), leído una vez y guardado."""
    from . import floors as fl
    path = floor.ArchivoDXF
    key = (path, os.path.getmtime(path), getattr(floor, "Unidades", "auto"), getattr(floor, "OpcionesPlano", ""))
    if key not in _CACHE:
        _CACHE.clear()
        d, _ = fl.read_plan(path, getattr(floor, "Unidades", "auto"), fl.plan_options(floor))
        _CACHE[key] = d
    return _CACHE[key]


def remembered() -> dict:
    """{capa: rol} que el técnico eligió en planos anteriores."""
    try:
        return json.loads(App.ParamGet(PARAMS).GetString(PARAM_ROLES, "") or "{}")
    except (ValueError, Exception):
        return {}


def _remember(roles: dict) -> None:
    try:
        mem = remembered()
        mem.update({k: v for k, v in roles.items() if v != "otros" or k in mem})
        App.ParamGet(PARAMS).SetString(PARAM_ROLES, json.dumps(mem, ensure_ascii=False))
    except Exception:
        pass


def saved_roles(floor) -> dict:
    """Roles confirmados en la planta ({} si aún no se ha reconocido su plano)."""
    try:
        return json.loads(getattr(floor, PROP, "") or "{}")
    except ValueError:
        return {}


def save_roles(floor, roles: dict) -> None:
    if not hasattr(floor, PROP):
        floor.addProperty("App::PropertyString", PROP, "RedAire",
                          "Qué es cada capa del plano (muros, pilares, puertas, rótulos, plazas…), en JSON: lo "
                          "propone «Reconocer plano» y lo confirma el técnico")
        floor.setEditorMode(PROP, 2)
    setattr(floor, PROP, json.dumps(roles, ensure_ascii=False, sort_keys=True))
    _remember(roles)


def roles_of(floor, d=None):
    """(roles, confirmados): los de la planta si el técnico ya los aceptó; si no, los propuestos."""
    r = saved_roles(floor)
    if r:
        return r, True
    d = d or drawing(floor)
    return arq.roles_dict(arq.classify_layers(d, remembered())), False


def to_model(floor, pts):
    from . import floors as fl
    kw = fl.placement_args(floor)
    return [dxf.place_point(p, **kw) for p in pts]


def to_dxf(floor, pts):
    from . import floors as fl
    return [fl.model_to_dxf(floor, p) for p in pts]


def region_at(floor, x: float, y: float):
    """(Region en coordenadas del modelo, frase de qué capas se han usado), o (None, frase)."""
    d = drawing(floor)
    roles, ok = roles_of(floor, d)
    layers, how = arq.boundary_layers(d, roles)
    how = ("contorno de las " + how) if layers and not how.startswith("no hay") else how
    if not ok:
        how += " (propuestas; confírmalas con «Reconocer plano»)"
    pls = [pl for n in layers for pl in d.layers.get(n, [])]
    p = to_dxf(floor, [(x, y)])[0]
    reg = arq.region_at(pls, p)
    if reg is None:
        return None, how
    k = float(getattr(floor, "Escala", 1.0) or 1.0) ** 2
    reg = arq.Region(to_model(floor, reg.outline), reg.area_m2 * k, [to_model(floor, h) for h in reg.holes],
                     reg.holes_m2 * k, reg.doors_closed)
    return reg, how


def polyline_at(floor, x: float, y: float, min_area_mm2: float, tol_mm: float = 300.0):
    """Polilínea cerrada del plano de la planta junto al clic (o que lo contiene), en coordenadas del modelo."""
    d = drawing(floor)
    pls = [pl for v in d.layers.values() for pl in v]
    k = float(getattr(floor, "Escala", 1.0) or 1.0)
    p = to_dxf(floor, [(x, y)])[0]
    reg = arq.polyline_at(pls, p, tol_mm / k, min_area_mm2 / (k * k))
    if reg is None:
        return None
    return arq.Region(to_model(floor, reg.outline), reg.area_m2 * k * k, note=reg.note)


def region_text(reg) -> str:
    """Frase con el área del recinto y lo que hay dentro."""
    txt = f"{reg.area_m2:.2f} m²"
    if reg.holes:
        txt += f" (dentro hay {len(reg.holes)} pilar(es) o hueco(s): {reg.holes_m2:.2f} m²)"
    if reg.doors_closed:
        txt += f"; {reg.doors_closed} puerta(s) cerrada(s) por su hoja"
    return txt


# ------------------------------------------------------------------ marcas provisionales en la vista
def show_marks(doc, floor, pts, name="PlazasReconocidas", color=(0.1, 0.7, 0.2)):
    """Círculos provisionales (no son eje ni salen en planos) en los puntos del modelo dados."""
    import Part
    z = float(floor.Cota) + 20.0
    edges = []
    for x, y in pts:
        c = Part.makeCircle(MARK_R, App.Vector(x, y, z))
        edges += [c, Part.makeLine(App.Vector(x - MARK_R, y, z), App.Vector(x + MARK_R, y, z)),
                  Part.makeLine(App.Vector(x, y - MARK_R, z), App.Vector(x, y + MARK_R, z))]
    o = doc.addObject("Part::Feature", name)
    o.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
    o.RedAirePlantilla = True
    o.Shape = Part.makeCompound(edges) if edges else Part.Shape()
    try:
        o.ViewObject.LineColor = color
        o.ViewObject.LineWidth = 3.0
    except Exception:
        pass
    return o


def remove_obj(doc, o) -> None:
    try:
        if o is not None and doc.getObject(o.Name) is not None:
            doc.removeObject(o.Name)
    except Exception:
        pass


# ------------------------------------------------------------------ Reconocer plano
def _msg(title, text, command, warning=False):
    import FreeCADGui as Gui
    from .whatsthis import message
    return message(Gui.getMainWindow(), title, text, command, warning)


def _need_plan(doc, command):
    """Planta activa con plano, o None (y un aviso que dice qué hacer)."""
    f = active_floor(doc)
    if f is None:
        _msg("RedAire · Plano", "Crea antes las plantas y carga su plano (botón «Plantas»): DXF, DWG o PDF.",
             command, True)
        return None
    if not has_plan(f):
        _msg("RedAire · Plano", f"La planta «{f.Label}» no tiene plano cargado (o no se encuentra el archivo). "
             "Cárgalo en «Plantas» (DXF, DWG o PDF) y vuelve a pulsar el botón.", command, True)
        return None
    return f


def recognize_dialog(floor, parent=None):
    """Cuadro con el rol propuesto de cada capa; devuelve los roles aceptados o None."""
    from .qt import QtCore, QtWidgets
    d = drawing(floor)
    saved = saved_roles(floor)
    guesses = arq.classify_layers(d, remembered())
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle(f"RedAire · Reconocer plano · {floor.Label}")
    dlg.resize(820, 560)
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel(
        "Esto es lo que creo que es cada capa del plano. Revísalo y cambia lo que no sea: cada estudio nombra sus "
        "capas a su manera. Con muros, pilares, puertas y ventanas se cierran los locales al «pinchar dentro»; con "
        "los rótulos se reconocen los locales de vivienda; con plazas y coches se cuentan las plazas. Tu elección se "
        "recuerda para el siguiente plano con las mismas capas.")
    info.setWordWrap(True)
    info.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    lay.addWidget(info)
    tab = QtWidgets.QTableWidget(len(guesses), 4)
    tab.setHorizontalHeaderLabels(["Capa", "Es…", "Líneas · textos · bloques", "Por qué"])
    keys = list(arq.ROLES)
    combos = []
    for i, g in enumerate(guesses):
        it = QtWidgets.QTableWidgetItem(g.layer)
        it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
        tab.setItem(i, 0, it)
        cb = QtWidgets.QComboBox()
        cb.addItems([arq.ROLES[k] for k in keys])
        role = saved.get(g.layer, g.role)
        cb.setCurrentIndex(keys.index(role) if role in keys else keys.index("otros"))
        tab.setCellWidget(i, 1, cb)
        combos.append(cb)
        for j, txt in ((2, f"{g.n_lines} · {g.n_texts} · {g.n_blocks}"),
                       (3, "confirmado en esta planta" if g.layer in saved else g.why)):
            it = QtWidgets.QTableWidgetItem(txt)
            it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
            tab.setItem(i, j, it)
    tab.resizeColumnsToContents()
    lay.addWidget(tab)
    resume = QtWidgets.QLabel()
    resume.setWordWrap(True)
    lay.addWidget(resume)

    def upd(*_):
        roles = {g.layer: keys[cb.currentIndex()] for g, cb in zip(guesses, combos)}
        n = {k: sum(1 for v in roles.values() if v == k) for k in keys}
        bl, how = arq.boundary_layers(d, roles)
        txt = (f"Muros {n['muros']} capa(s), pilares {n['estructura']}, puertas {n['puertas']}, ventanas "
               f"{n['ventanas']}, rótulos {n['textos']}, plazas {n['plazas']}, coches {n['coches']}. ")
        txt += "Los locales se cerrarán con las " + how + "." if not how.startswith("no hay") else how[0].upper() + how[1:] + "."
        resume.setText(txt)
    for cb in combos:
        cb.currentIndexChanged.connect(upd)
    upd()
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, CMD_READ)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    if not (dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()):
        return None
    return {g.layer: keys[cb.currentIndex()] for g, cb in zip(guesses, combos)}


def apply_roles(doc, floor, roles: dict) -> str:
    """Guarda los roles en la planta (y en las demás plantas con el mismo plano). Devuelve el mensaje."""
    others = [f for f in _floors(doc) if f is not floor and getattr(f, "ArchivoDXF", "") == floor.ArchivoDXF]
    objects.begin(doc, "Reconocer plano")
    for f in [floor] + others:
        save_roles(f, roles)
    objects.end(doc)
    try:
        from . import guide_panel
        guide_panel.mark(doc, "plano_reconocido")
    except Exception:
        pass
    n = sum(1 for v in roles.values() if v != "otros")
    msg = f"{floor.Label}: {n} capa(s) reconocidas y guardadas"
    if others:
        msg += f" (también en {', '.join(f.Label for f in others)}, que usan el mismo plano)"
    from . import ambientes
    amb = ambientes.current(doc)
    if amb == "garaje":
        msg += ". Siguiente: «Contar plazas» y «Zona de garaje» (puedes pinchar dentro del garaje)."
    elif amb == "ventilacion_viviendas":
        msg += ". Siguiente: «Locales desde el plano» (dos esquinas que abarquen una vivienda)."
    else:
        msg += "."
    return msg


def run_recognize(doc):
    """Botón «Reconocer plano»."""
    import FreeCADGui as Gui
    f = _need_plan(doc, CMD_READ)
    if f is None:
        return None
    try:
        roles = recognize_dialog(f, Gui.getMainWindow())
    except (OSError, ValueError) as e:
        _msg("RedAire · Reconocer plano", f"No se pudo leer el plano: {e}", CMD_READ, True)
        return None
    if roles is None:
        return None
    msg = apply_roles(doc, f, roles)
    App.Console.PrintMessage("RedAire: " + msg + "\n")
    try:
        Gui.getMainWindow().statusBar().showMessage("RedAire: " + msg, 20000)
    except Exception:
        pass
    return roles


# ------------------------------------------------------------------ Contar plazas (garaje)
def count(doc, floor):
    """arq.ParkingCount de la planta (dentro de sus zonas de garaje, si las hay) y las posiciones en el modelo."""
    from . import zone_tool
    d = drawing(floor)
    roles, ok = roles_of(floor, d)
    zones = [to_dxf(floor, [(p.x, p.y) for p in z.Puntos]) for z in zone_tool.zones_of(doc, floor)]
    res = arq.count_parking(d, roles, zones)
    return res, ok, bool(zones)


def count_text(res, ok: bool, in_zones: bool) -> str:
    """Resumen para el técnico: cuántas plazas, por qué vías y qué revisar."""
    txt = (f"Plazas encontradas: {len(res.plazas)}" + (" dentro de la zona de garaje" if in_zones else "") +
           f"\n({res.summary()}; una plaza vista por dos vías cuenta una vez).")
    if res.motos:
        txt += f"\nAdemás, {len(res.motos)} hueco(s) con tamaño de plaza de moto (marcas azules): súmalos si lo son."
    if res.numbers:
        txt += f"\nHay {len(res.numbers)} número(s) de plaza escritos: compáralo."
    txt += ("\nMira las marcas verdes en la vista: corrige el número si falta o sobra alguna (rampas, zonas de "
            "carga, plazas dibujadas solo con texto…).")
    if not ok:
        txt += "\nCapas sin confirmar: si algo no cuadra, revisa «Reconocer plano»."
    return txt


class ParkingPanel:
    """Panel de tarea de «Contar plazas»: resumen, número propuesto (editable) y motos."""

    def getStandardButtons(self):
        from .qt import QtWidgets
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        from .whatsthis import show
        show(CMD_COUNT)

    def __init__(self, doc, floor, res, ok, in_zones):
        from .qt import QtWidgets
        from .route_tool import show_step, step_label
        self.doc, self.floor, self.res = doc, floor, res
        self.marks = [show_marks(doc, floor, to_model(floor, res.plazas))]
        if res.motos:
            self.marks.append(show_marks(doc, floor, to_model(floor, res.motos), "MotosReconocidas", (0.1, 0.4, 0.9)))
        doc.recompute()
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle(f"RedAire · Contar plazas · {floor.Label}")
        lay = QtWidgets.QVBoxLayout(w)
        self.step = step_label()
        lay.addWidget(self.step)
        show_step(self.step, count_text(res, ok, in_zones))
        form = QtWidgets.QFormLayout()
        lay.addLayout(form)
        self.n = QtWidgets.QSpinBox()
        self.n.setRange(0, 5000)
        self.n.setValue(len(res.plazas))
        form.addRow("Plazas de la planta", self.n)
        self.motos = QtWidgets.QCheckBox(f"Sumar las {len(res.motos)} de moto")
        self.motos.setEnabled(bool(res.motos))
        self.motos.toggled.connect(lambda on: self.n.setValue(self.n.value() + (len(res.motos) if on else
                                                                                -len(res.motos))))
        form.addRow("", self.motos)
        cur = int(getattr(floor, "Plazas", 0) or 0)
        lab = QtWidgets.QLabel(f"Ahora la planta tiene {cur} plaza(s)." if cur else "La planta aún no tiene plazas.")
        lay.addWidget(lab)

    def _close(self):
        for o in self.marks:
            remove_obj(self.doc, o)
        self.doc.recompute()

    def accept(self):
        import FreeCADGui as Gui
        self._close()
        n = int(self.n.value())
        apply_count(self.doc, self.floor, n)
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        return True

    def reject(self):
        import FreeCADGui as Gui
        self._close()
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        return True


def apply_count(doc, floor, n: int) -> str:
    """Pone las plazas de la planta (deshacer con Ctrl+Z) y dice el siguiente paso."""
    from . import ambientes
    objects.begin(doc, "Contar plazas")
    ambientes.ensure_floor_props(floor) if hasattr(ambientes, "ensure_floor_props") else None
    if hasattr(floor, "Plazas"):
        floor.Plazas = int(n)
    objects.end(doc)
    try:
        from . import guide_panel
        guide_panel.mark(doc, "plazas_contadas")
    except Exception:
        pass
    msg = (f"{floor.Label}: {n} plazas. El caudal de extracción se recalcula con ellas. Siguiente: «Zona de garaje» "
           "(pinchando dentro del garaje) o «Datos del garaje» para revisarlo.")
    App.Console.PrintMessage("RedAire: " + msg + "\n")
    try:
        import FreeCADGui as Gui
        Gui.getMainWindow().statusBar().showMessage("RedAire: " + msg, 20000)
    except Exception:
        pass
    return msg


def start_count(doc):
    """Botón «Contar plazas»."""
    import FreeCADGui as Gui
    f = _need_plan(doc, CMD_COUNT)
    if f is None:
        return None
    from .qt import QtCore, QtWidgets
    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
    try:
        res, ok, in_zones = count(doc, f)
    except (OSError, ValueError) as e:
        QtWidgets.QApplication.restoreOverrideCursor()
        _msg("RedAire · Contar plazas", f"No se pudo leer el plano: {e}", CMD_COUNT, True)
        return None
    QtWidgets.QApplication.restoreOverrideCursor()
    if not res.plazas and not res.motos:
        _msg("RedAire · Contar plazas",
             "No he encontrado plazas en el plano: ni bloques de coche, ni rectángulos de plaza, ni rayas de "
             "separación. Revisa en «Reconocer plano» qué capa tiene las plazas, o escribe el número en «Datos del "
             "garaje».", CMD_COUNT, True)
        return res
    panel = ParkingPanel(doc, f, res, ok, in_zones)
    LAST[:] = [panel]
    try:
        Gui.Control.showDialog(panel)
    except Exception:
        pass
    return panel


# ------------------------------------------------------------------ Locales desde el plano (viviendas)
def rooms_in_box(floor, corners):
    """Propuesta de locales dentro del rectángulo de las dos esquinas (modelo): lista de dicts con rótulo, tipo,
    contorno (modelo), área del contorno y la escrita, aviso; y los nombres de vivienda escritos."""
    d = drawing(floor)
    roles, _ = roles_of(floor, d)
    (x0, y0), (x1, y1) = corners
    cs = to_dxf(floor, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    box = (min(p[0] for p in cs), min(p[1] for p in cs), max(p[0] for p in cs), max(p[1] for p in cs))
    labels = arq.room_labels(d, roles, box)
    layers, _how = arq.boundary_layers(d, roles)
    pls = [pl for n in layers for pl in d.layers.get(n, [])]
    k = float(getattr(floor, "Escala", 1.0) or 1.0) ** 2
    rows, seen = [], []
    for lb in labels:
        reg = arq.region_at(pls, lb.pos)
        row = dict(text=lb.text, kind=lb.kind, pts=None, area=0.0, written=lb.area_written, warn="")
        if reg is None:
            row["warn"] = "no se cierra: dibújalo con «Local de vivienda»"
        else:
            key = tuple(round(c) for c in min(reg.outline))
            if key in seen and abs(reg.area_m2 - next(r["area"] for r in rows if r.get("key") == key) / k) < 0.01:
                continue                     # dos rótulos en el mismo local (p. ej. el nombre y su número)
            seen.append(key)
            row.update(key=key, pts=to_model(floor, reg.outline), area=reg.area_m2 * k)
            if reg.area_m2 * k > 80.0:
                row["warn"] = "contorno muy grande: ¿falta una puerta o un muro por cerrar?"
            elif lb.area_written and abs(row["area"] - lb.area_written) > max(0.5, 0.05 * lb.area_written):
                row["warn"] = f"el plano dice {lb.area_written:.2f} m²: revisa el contorno"
            elif reg.holes:
                row["warn"] = f"dentro hay {len(reg.holes)} pilar(es) o hueco(s): {reg.holes_m2 * k:.2f} m²"
        if not lb.kind:
            row["warn"] = "exterior o sin ventilación (terraza, trastero…): no se crea"
        rows.append(row)
    return rows, arq.dwelling_names(d, box)


def rooms_dialog(doc, floor, rows, names, parent=None):
    """Tabla de locales propuestos; devuelve (vivienda, filas aceptadas con su tipo) o None."""
    from .qt import QtCore, QtWidgets
    from . import viviendas as VV
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("RedAire · Locales desde el plano")
    dlg.resize(900, 520)
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel(
        "Locales que he encontrado por sus rótulos, con el contorno sacado de muros y puertas. Revisa el tipo, quita "
        "los que no sean y mira los avisos. Los dormitorios cuentan para la tabla 2.1 del HS 3. Al aceptar se crean "
        "como locales de la vivienda (se deshace con Ctrl+Z).")
    info.setWordWrap(True)
    info.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    lay.addWidget(info)
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)
    have = VV.dwellings(doc)
    name = QtWidgets.QComboBox()
    name.setEditable(True)
    name.addItems(list(dict.fromkeys(names + have + [VV._next_name(have)])))
    name.setCurrentText(names[0] if names else VV._next_name(have))
    form.addRow("Vivienda", name)
    ndorm = QtWidgets.QLabel()
    form.addRow("Dormitorios", ndorm)
    kinds = list(VV.KIND_LABELS)
    tab = QtWidgets.QTableWidget(len(rows), 5)
    tab.setHorizontalHeaderLabels(["Crear", "Rótulo", "Tipo", "Área (m²)", "Aviso"])
    combos, checks = [], []
    for i, r in enumerate(rows):
        ck = QtWidgets.QCheckBox()
        ck.setChecked(bool(r["pts"]) and bool(r["kind"]))
        ck.setEnabled(bool(r["pts"]))
        tab.setCellWidget(i, 0, ck)
        checks.append(ck)
        cb = QtWidgets.QComboBox()
        cb.addItems([VV.KIND_LABELS[k] for k in kinds])
        cb.setCurrentIndex(kinds.index(r["kind"]) if r["kind"] in kinds else kinds.index("estar"))
        tab.setCellWidget(i, 2, cb)
        combos.append(cb)
        area = f"{r['area']:.2f}" if r["pts"] else "—"
        if r["written"]:
            area += f" (plano {r['written']:.2f})"
        for j, txt in ((1, r["text"]), (3, area), (4, r["warn"])):
            it = QtWidgets.QTableWidgetItem(txt)
            it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
            tab.setItem(i, j, it)
    tab.resizeColumnsToContents()
    lay.addWidget(tab)

    def upd(*_):
        n = sum(1 for ck, cb in zip(checks, combos) if ck.isChecked()
                and kinds[cb.currentIndex()] in ("dormitorio", "dormitorio_principal"))
        ndorm.setText(f"{n} (los de la tabla marcados como dormitorio; se cambia luego en «Datos de las viviendas»)")
    for w in checks:
        w.toggled.connect(upd)
    for w in combos:
        w.currentIndexChanged.connect(upd)
    upd()
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, CMD_ROOMS)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    if not (dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()):
        return None
    out = [dict(r, kind=kinds[cb.currentIndex()]) for r, ck, cb in zip(rows, checks, combos) if ck.isChecked()]
    return (name.currentText().strip() or VV._next_name(have)), out


def create_rooms(doc, floor, dwelling: str, rows) -> list:
    """Crea los locales aceptados en un solo paso de deshacer."""
    from . import viviendas as VV
    made = []
    objects.begin(doc, "Locales desde el plano")
    for r in rows:
        made.append(VV.make_room(r["pts"], floor, doc, dwelling, r["kind"], -1))
    objects.end(doc)
    try:
        from . import guide_panel
        guide_panel.refresh()
    except Exception:
        pass
    return made


class RoomsPick:
    """Dos clics (esquinas que abarquen la vivienda) con el recuadro amarillo; luego la tabla."""

    def __init__(self, doc, floor, view=None):
        import FreeCADGui as Gui
        from .floors import PickPoints
        from .qt import QtWidgets
        from .route_tool import keys_label, show_step, step_label
        self.doc, self.floor = doc, floor
        self.view = view or Gui.ActiveDocument.ActiveView
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("RedAire · Locales desde el plano")
        lay = QtWidgets.QVBoxLayout(self.form)
        self.step = step_label()
        lay.addWidget(self.step)
        lay.addWidget(keys_label("Esc cancela"))
        show_step(self.step, "1 · Pincha una esquina de un rectángulo que abarque la vivienda (sus rótulos de "
                             "locales tienen que quedar dentro).")
        try:
            Gui.Control.showDialog(self)
        except Exception:
            pass
        self.pick = PickPoints(self.view, 2, float(floor.Cota), self.done, self.status)

    def getStandardButtons(self):
        from .qt import QtWidgets
        return QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        from .whatsthis import show
        show(CMD_ROOMS)

    def status(self, txt):
        from .route_tool import show_step
        if txt.startswith("Punto 1"):
            show_step(self.step, "2 · Pincha la esquina opuesta del rectángulo.")
        elif txt.startswith("Cancelado"):
            self._close()

    def _close(self):
        import FreeCADGui as Gui
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass

    def reject(self):
        self.pick.stop()
        self._close()
        return True

    def done(self, pts):
        import FreeCADGui as Gui
        self._close()
        return finish_rooms(self.doc, self.floor, pts, Gui.getMainWindow())


def finish_rooms(doc, floor, corners, parent=None):
    """Con las dos esquinas: propuesta, tabla y creación. Devuelve los locales creados (o [])."""
    try:
        rows, names = rooms_in_box(floor, corners)
    except (OSError, ValueError) as e:
        _msg("RedAire · Locales desde el plano", f"No se pudo leer el plano: {e}", CMD_ROOMS, True)
        return []
    if not rows:
        _msg("RedAire · Locales desde el plano",
             "Dentro del rectángulo no hay rótulos de locales (DORMITORIO, SALÓN, COCINA, BAÑO…). Revisa en «Reconocer "
             "plano» qué capa tiene los rótulos, o dibuja los locales con «Local de vivienda» (puedes pinchar dentro).",
             CMD_ROOMS, True)
        return []
    ans = rooms_dialog(doc, floor, rows, names, parent)
    if not ans or not ans[1]:
        return []
    dwelling, acc = ans
    made = create_rooms(doc, floor, dwelling, acc)
    from . import viviendas as VV
    msg = f"Vivienda {dwelling}: {len(made)} locales creados desde el plano. " + VV.after_draw(doc, made[-1])
    try:
        import FreeCADGui as Gui
        Gui.getMainWindow().statusBar().showMessage("RedAire: " + msg, 20000)
    except Exception:
        pass
    return made


def start_rooms(doc, view=None):
    """Botón «Locales desde el plano»."""
    f = _need_plan(doc, CMD_ROOMS)
    if f is None:
        return None
    return RoomsPick(doc, f, view)
