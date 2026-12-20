# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente «As-built de garaje»: reconstruir en 3D los conductos y rejillas de un proyecto de garaje ya hecho,
desde su DWG (o DXF), para medir los m² de chapa y contar las rejillas.

Tres botones, en el orden del panel Pasos (después de «Plantas», donde se carga el DWG de cada planta a su cota):

1. **Capas de la instalación** (:func:`start_layers`): RedAire propone qué capas son conductos de extracción,
   de impulsión, etiquetas (medidas y caudales) y rejillas (``core.asbuilt.guess_layers``); el técnico lo corrige
   y acepta. Si el plano trae varias copias de la planta (arquitectura e instalación, como los export de Revit),
   pregunta qué parte usar (todo o un rectángulo con dos clics) y a qué altura va el eje de los conductos.
2. **Reconstruir conductos y rejillas** (:func:`build`): lee los tramos y rejillas (``core.asbuilt.read``) y crea
   una red de RedAire de verdad: una línea de eje por tramo con su circuito y su medida bloqueada (como en obra) y
   un terminal por rejilla con su caudal, conectado al conducto. Así valen Calcular, Editar red, Comprobar CTE,
   el CFD, la medición UNE y el BC3, y se pueden hacer modificados. Lo que no se pudo leer sale en una lista.
   Si la instalación está en otra copia del plano (o a otra escala), **Alinear la red con la planta**
   (:func:`start_align`) la lleva encima de la planta de arquitectura con dos clics.
3. **Medición de chapa y rejillas** (:func:`measure`): m² de chapa (UNE 100716) y metros de conducto circular
   (UNE 100717) y rejillas por medida, por planta y en total (``core.asbuilt.measure``); se puede guardar en CSV.

El núcleo (leer el DXF y medir) está en ``redaire/core/asbuilt.py``; aquí solo la interfaz.
"""
from __future__ import annotations

import json
import math

import FreeCAD as App

from . import arq_tool

AMBIENTE = "asbuilt_garaje"
G = "As-built"
CMD_LAYERS = "RedAire_AsBuiltLayers"
CMD_BUILD = "RedAire_AsBuiltBuild"
CMD_MEASURE = "RedAire_AsBuiltMeasure"
ROLES = ("extraccion", "impulsion", "etiquetas")
ROLE_NAMES = {"": "—", "extraccion": "Conductos de extracción", "impulsion": "Conductos de impulsión",
              "etiquetas": "Etiquetas (medidas y caudales)"}


def core():
    from ..core import asbuilt
    return asbuilt


# ------------------------------------------------------------------ propiedades de la planta
def ensure_props(f) -> None:
    """Datos as-built de la planta: capas (JSON papel → [capas]), parte del plano (JSON [x0, y0, x1, y1] del DXF,
    vacío = todo) y si la altura del eje la dio el técnico."""
    if not hasattr(f, "CapasAsBuilt"):
        f.addProperty("App::PropertyString", "CapasAsBuilt", G, "Capas de la instalación: papel → capas (JSON)")
    if not hasattr(f, "VentanaAsBuilt"):
        f.addProperty("App::PropertyString", "VentanaAsBuilt", G,
                      "Parte del plano con la instalación (JSON [x0, y0, x1, y1] en mm del DXF; vacío = todo)")
    if not hasattr(f, "EscalaAsBuilt"):
        f.addProperty("App::PropertyFloat", "EscalaAsBuilt", G,
                      "Escala del dibujo de la instalación que confirmó el técnico (0 = la deduce RedAire)")


def saved_layers(f) -> dict:
    try:
        r = json.loads(getattr(f, "CapasAsBuilt", "") or "{}")
    except ValueError:
        return {}
    return {k: list(v) for k, v in r.items() if k in ROLES and v}


def saved_window(f):
    try:
        w = json.loads(getattr(f, "VentanaAsBuilt", "") or "null")
    except ValueError:
        return None
    return tuple(float(v) for v in w) if w and len(w) == 4 else None


def floors_ready(doc) -> list:
    """Plantas con plano y capas de la instalación confirmadas."""
    from . import floors as fl
    return [f for f in fl.floors(doc) if arq_tool.has_plan(f) and saved_layers(f)]


def _msg(title, text, command, warning=False):
    return arq_tool._msg(title, text, command, warning)


def _status(text: str) -> None:
    App.Console.PrintMessage("RedAire: " + text + "\n")
    try:
        import FreeCADGui as Gui
        Gui.getMainWindow().statusBar().showMessage("RedAire: " + text, 20000)
    except Exception:
        pass


# ------------------------------------------------------------------ 1. capas de la instalación
def layers_dialog(floor, d, guess: dict, parent=None):
    """Cuadro: cada capa del plano con su papel propuesto. Devuelve {papel: [capas]} aceptado, o None."""
    from .qt import QtWidgets
    from .whatsthis import add_help
    by_layer = {c: r for r, cs in guess.items() for c in cs}
    names = sorted(d.layers.keys() | {t.layer for t in d.texts} | {b.layer for b in d.inserts})
    names.sort(key=lambda n: (by_layer.get(n, "") == "", n.lower()))
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle(f"RedAire · Capas de la instalación · {floor.Label}")
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel(
        "Esto es lo que creo que es cada capa de la instalación. Revísalo y cambia lo que no sea: cada estudio "
        "nombra sus capas a su manera. Conductos: las dos líneas de cada conducto en planta. Etiquetas: los textos "
        "con la medida (950 x 350) y el caudal de cada tramo y rejilla. Rejillas: sus bloques.")
    info.setWordWrap(True)
    lay.addWidget(info)
    tab = QtWidgets.QTableWidget(len(names), 2)
    tab.setHorizontalHeaderLabels(["Capa", "Qué es"])
    combos = []
    for i, n in enumerate(names):
        tab.setItem(i, 0, QtWidgets.QTableWidgetItem(n))
        cb = QtWidgets.QComboBox()
        for k, v in ROLE_NAMES.items():
            cb.addItem(v, k)
        cb.setCurrentIndex(list(ROLE_NAMES).index(by_layer.get(n, "")))
        tab.setCellWidget(i, 1, cb)
        combos.append((n, cb))
    tab.horizontalHeader().setStretchLastSection(True)
    tab.resizeColumnToContents(0)
    lay.addWidget(tab)
    summary = QtWidgets.QLabel("")
    summary.setWordWrap(True)
    lay.addWidget(summary)

    def roles():
        out = {}
        for n, cb in combos:
            r = cb.currentData()
            if r:
                out.setdefault(r, []).append(n)
        return out

    def upd(*_):
        r = roles()
        txt = " · ".join(f"{ROLE_NAMES[k]}: {len(r.get(k, []))}" for k in ROLES)
        if not (r.get("extraccion") or r.get("impulsion")):
            txt += "\nFalta al menos una capa de conductos."
        summary.setText(txt)
    for _n, cb in combos:
        cb.currentIndexChanged.connect(upd)
    upd()
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    add_help(bb, CMD_LAYERS)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    dlg.resize(620, 560)
    if not _exec(dlg):
        return None
    return roles()


def _exec(dlg) -> bool:
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_")
    return bool(fn())


PART_ALL = "Todo el plano"
PART_PICK = "Elegir la parte con dos clics"


def ask_part(floor, parent=None):
    """¿Todo el plano o una parte? (los export de Revit traen la planta de arquitectura y la de instalación).
    Devuelve PART_ALL, PART_PICK o None."""
    from .qt import QtWidgets
    items = [PART_ALL, PART_PICK]
    cur = 1 if saved_window(floor) else 0
    v, ok = QtWidgets.QInputDialog.getItem(
        parent, "RedAire · Parte del plano",
        "¿Dónde está la instalación? Si el plano trae varias copias de la planta (por ejemplo, la de arquitectura "
        "y la de instalación, una al lado de otra), elige la parte con dos clics: si no, se contarían dos veces.",
        items, cur, False)
    return v if ok else None


def ask_height(floor, parent=None):
    """Altura del eje de los conductos sobre el suelo (mm). Propone la de trabajo de la planta y lo dice."""
    from .qt import QtWidgets
    v, ok = QtWidgets.QInputDialog.getDouble(
        parent, "RedAire · Altura de los conductos",
        f"Altura del eje de los conductos sobre el suelo de «{floor.Label}» (mm).\n"
        f"Propuesta: la de trabajo de la planta ({float(floor.AlturaInstalacion):.0f} mm). Si no la sabes, "
        "déjala: solo cambia dónde se dibujan, no los m² de chapa.",
        float(floor.AlturaInstalacion), 0.0, 20000.0, 0)
    return float(v) if ok else None


def save_layers(doc, floor, roles: dict, window=None, height=None) -> str:
    """Guarda lo aceptado en la planta. Devuelve la frase para el técnico."""
    from . import objects
    objects.begin(doc, "Capas de la instalación")
    ensure_props(floor)
    floor.CapasAsBuilt = json.dumps(roles, ensure_ascii=False)
    floor.VentanaAsBuilt = json.dumps([round(v, 1) for v in window]) if window else ""
    if height is not None:
        floor.AlturaInstalacion = float(height)
    objects.end(doc)
    n = sum(len(v) for v in roles.values())
    part = "una parte del plano" if window else "todo el plano"
    return (f"{floor.Label}: {n} capa(s) de la instalación confirmadas, en {part}. Siguiente: «Reconstruir "
            "conductos y rejillas».")


def start_layers(doc, view=None):
    """Botón «Capas de la instalación» (planta activa)."""
    import FreeCADGui as Gui
    f = arq_tool._need_plan(doc, CMD_LAYERS)
    if f is None:
        return None
    try:
        d = arq_tool.drawing(f)
    except (OSError, ValueError) as e:
        _msg("RedAire · Capas de la instalación", f"No se pudo leer el plano: {e}", CMD_LAYERS, True)
        return None
    guess = saved_layers(f) or core().guess_layers(d)
    mw = Gui.getMainWindow()
    roles = layers_dialog(f, d, guess, mw)
    if roles is None:
        return None
    if not (roles.get("extraccion") or roles.get("impulsion")):
        _msg("RedAire · Capas de la instalación", "Sin una capa de conductos no hay nada que reconstruir. Vuelve a "
             "pulsar el botón y marca qué capa tiene los conductos.", CMD_LAYERS, True)
        return None
    part = ask_part(f, mw)
    if part is None:
        return None
    h = ask_height(f, mw)
    if h is None:
        return None
    if part == PART_ALL:
        msg = save_layers(doc, f, roles, None, h)
        _status(msg)
        return msg
    return WindowPick(doc, f, roles, h, view)


class WindowPick:
    """Dos clics: esquinas del rectángulo con la instalación (recuadro amarillo, Esc cancela)."""

    def __init__(self, doc, floor, roles, height, view=None):
        import FreeCADGui as Gui
        from .floors import PickPoints
        from .qt import QtWidgets
        from .route_tool import keys_label, show_step, step_label
        self.doc, self.floor, self.roles, self.height = doc, floor, roles, height
        self.view = view or Gui.ActiveDocument.ActiveView
        self.result = None
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("RedAire · Parte del plano")
        lay = QtWidgets.QVBoxLayout(self.form)
        self.step = step_label()
        lay.addWidget(self.step)
        lay.addWidget(keys_label("Esc cancela"))
        show_step(self.step, "1 · Pincha una esquina de un rectángulo que abarque la planta de la instalación "
                             "(conductos, rejillas y sus etiquetas).")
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
        show(CMD_LAYERS)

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
        self._close()
        cs = arq_tool.to_dxf(self.floor, list(pts))
        w = (min(p[0] for p in cs), min(p[1] for p in cs), max(p[0] for p in cs), max(p[1] for p in cs))
        self.result = save_layers(self.doc, self.floor, self.roles, w, self.height)
        _status(self.result)
        return self.result


# ------------------------------------------------------------------ 2. reconstruir
#: circuito de RedAire de cada sistema del plano (en garaje, la impulsión es la red de admisión del impulsor)
SYSTEM = {"extraccion": "extraccion", "impulsion": "admision"}


def read_floor(floor, escala=None):
    """AsBuilt de la planta (``core.asbuilt.read``): coordenadas en mm reales. ``escala``: la que confirmó el
    técnico, si no coincide con la que deduce RedAire de las etiquetas."""
    d = arq_tool.drawing(floor)
    escala = escala or float(getattr(floor, "EscalaAsBuilt", 0) or 0) or None
    kw = {"escala": escala} if escala else {}
    return core().read(d, saved_layers(floor), saved_window(floor), **kw)


def is_asbuilt(o) -> str:
    """'tramo', 'rejilla' o '' (lo que ha reconstruido este ambiente)."""
    return str(getattr(o, "RedAireAsBuilt", "") or "")


def objects_of(doc, floor) -> list:
    return [o for o in doc.Objects if is_asbuilt(o) and getattr(o, "RedAireAsBuiltPlanta", "") == floor.Name]


def placer(floor, ab):
    """Función (x, y) en mm reales → (x, y) del modelo: el primer punto de la red cae sobre el mismo punto del
    plano (la copia de la instalación) y el resto, a tamaño real (la copia puede estar dibujada a otra escala)."""
    esc = float(getattr(ab, "escala", 1.0) or 1.0)
    first = next((t.eje[0] for t in ab.tramos if t.eje), None) or (0.0, 0.0)
    ax, ay = float(first[0]), float(first[1])
    k = float(getattr(floor, "Escala", 1.0) or 1.0)
    (bx, by), (ux, uy), (vx, vy) = arq_tool.to_model(floor, [(ax * esc, ay * esc), (ax * esc + 1000.0, ay * esc),
                                                             (ax * esc, ay * esc + 1000.0)])
    ex = ((ux - bx) / (1000.0 * k), (uy - by) / (1000.0 * k))     # ejes del plano en el modelo, sin escala
    ey = ((vx - bx) / (1000.0 * k), (vy - by) / (1000.0 * k))

    def f(x, y):
        dx, dy = float(x) - ax, float(y) - ay
        return bx + dx * ex[0] + dy * ey[0], by + dx * ex[1] + dy * ey[1]
    return f


def _tag(o, floor, kind, extra: dict):
    o.addProperty("App::PropertyString", "RedAireAsBuilt", G, "tramo o rejilla sacado del plano (as-built)")
    o.RedAireAsBuilt = kind
    o.addProperty("App::PropertyString", "RedAireAsBuiltPlanta", G, "Planta de la que sale (nombre interno)")
    o.RedAireAsBuiltPlanta = floor.Name
    for k, (typ, val, tip) in extra.items():
        o.addProperty(typ, k, G, tip)
        setattr(o, k, val)


def build_floor(doc, floor, ab):
    """Borra lo reconstruido antes en la planta y crea la red de RedAire: una línea de eje por tramo (con su
    circuito y su medida bloqueada) y un terminal por rejilla (con su caudal), conectado al conducto.
    Devuelve (tramos, rejillas, avisos)."""
    import Part
    from . import objects
    from .place_tool import connect_terminal_obj
    from .route_tool import existing_lines
    for o in objects_of(doc, floor):
        doc.removeObject(o.Name)
    avisos = list(getattr(ab, "avisos", []) or [])
    to = placer(floor, ab)
    z = float(floor.Cota) + float(floor.AlturaInstalacion)
    nt = 0
    for t in ab.tramos:
        pts = [to(*p) for p in t.eje]
        w = float(t.ancho_mm or 0)
        h = None if t.alto_mm is None else float(t.alto_mm)
        if len(pts) < 2 or w <= 0:
            avisos.append(f"tramo {t.id}: sin eje o sin medida; no lo dibujo")
            continue
        o = doc.addObject("Part::Feature", "Conducto")
        o.Shape = Part.makePolygon([App.Vector(x, y, z) for x, y in pts])
        objects.tag_line(o, SYSTEM.get(t.sistema, "extraccion"))
        if h is None:
            medida = f"{w:.0f}x?"
            avisos.append(f"tramo {t.id}: el plano da {w:.0f} mm de ancho pero no el alto; fija su medida "
                          "(Fijar medida) o RedAire lo dimensiona al calcular")
        elif h > 0:
            objects.set_line_size(o, "rectangular", w, h)
            medida = f"{w:.0f}x{h:.0f}"
        else:
            objects.set_line_size(o, "circular", 0.0, 0.0, w)
            medida = f"Ø{w:.0f}"
        _tag(o, floor, "tramo", {
            "RedAireAsBuiltId": ("App::PropertyString", str(t.id), "Tramo en la lectura del plano"),
            "RedAireAsBuiltEtiqueta": ("App::PropertyString", str(getattr(t, "etiqueta", "") or ""),
                                       "Número de tramo del proyecto"),
            "RedAireAsBuiltCaudal": ("App::PropertyFloat", float(t.caudal_m3h or 0),
                                     "Caudal de la etiqueta del plano (m³/h; 0 = sin etiqueta)")})
        o.Label = f"{floor.Label} {t.id} {medida}"
        nt += 1
    zt = z          # rejilla lateral en la cara del conducto, como en el plano: sobre su eje, sin ramal colgado
    axes = [[to(*p) for p in t.eje] for t in ab.tramos if len(t.eje) >= 2]

    def on_axis(x, y, tol=5.0):
        for pts in axes:
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                dx, dy = bx - ax, by - ay
                ll = dx * dx + dy * dy
                u = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / ll)) if ll else 0.0
                if math.hypot(ax + u * dx - x, ay + u * dy - y) <= tol:
                    return True
        return False
    nr = 0
    for r in ab.rejillas:
        x, y = to(*r.pos)
        q = r.caudal_m3h
        if q is None:
            avisos.append(f"rejilla {r.nombre or r.id}: sin caudal en el plano; ponlo en la rejilla antes de calcular")
        term = objects.make_terminal((x, y, zt), float(q or 0), doc, "rejilla")
        if r.medida and hasattr(term, "Medida"):
            term.Medida = str(r.medida)
        _tag(term, floor, "rejilla", {
            "RedAireAsBuiltNombre": ("App::PropertyString", str(r.nombre or ""), "Nombre en el plano (RR-03)")})
        term.Label = f"{floor.Label} {r.nombre or r.id}"
        if on_axis(x, y):
            if getattr(r, "cara", ""):
                # en la cara del plano (abajo o lateral), sobre la chapa del conducto: sin cuello ni ramal
                if not hasattr(term, "Cara"):
                    term.addProperty("App::PropertyString", "Cara", "RedAire",
                                     "Cara del conducto donde va montada la rejilla (abajo, lateral)")
                term.Cara = str(r.cara)
            nr += 1
            continue
        lines_objs = [lo for lo in existing_lines(doc) if objects.line_system(lo[1]) == SYSTEM.get(r.sistema, "extraccion")]
        try:
            made, notes = connect_terminal_obj(doc, term, lines_objs)
        except Exception as e:                       # no debe parar la reconstrucción entera
            made, notes = [], [str(e)]
        for m in made:
            objects.tag_line(m, SYSTEM.get(r.sistema, "extraccion"))
        if notes and not made:
            avisos.append(f"rejilla {r.nombre or r.id}: " + "; ".join(str(n) for n in notes)[:200])
        nr += 1
    for e in getattr(ab, "equipos", []) or []:
        avisos.append(f"equipo en el plano ({getattr(e, 'texto', '') or getattr(e, 'medida', '')}): colócalo con "
                      "«Colocar extractor» en la punta de su red")
    return nt, nr, avisos


def ask_scale(floor, ab, parent=None):
    """La escala del dibujo de la instalación que deduce RedAire de las etiquetas, para que el técnico la confirme.
    Devuelve la escala o None si cancela."""
    from .qt import QtWidgets
    esc = float(getattr(ab, "escala", 1.0) or 1.0)
    src = str(getattr(ab, "escala_src", "") or "")
    if abs(esc - 1.0) < 1e-6 and "CONFIRMAR" not in src:
        return 1.0
    v, ok = QtWidgets.QInputDialog.getDouble(
        parent, "RedAire · Escala de la instalación",
        f"En «{floor.Label}» la instalación está dibujada a escala ×{esc:g}: las medidas de las etiquetas (por "
        f"ejemplo, una rejilla de 1000 x 300) miden {esc:g} veces más en el plano. Reconstruyo la red a tamaño "
        "real. ¿Es esa la escala?" + (f"\n({src.replace(' (CONFIRMAR)', '')})" if src else ""), esc, 0.01, 100.0, 3)
    return float(v) if ok else None


def pieces(ab, sistema: str) -> list:
    """Trozos sin unir de la red de un sistema, tal como viene dibujada: [(ids de tramos, nº de rejillas,
    caudal de las rejillas en m³/h)], el mayor primero. En una sala de ventiladores sin el ventilador dibujado
    como conducto, cada ramal que llega a él es un trozo aparte."""
    ts = [t for t in ab.tramos if t.sistema == sistema]
    ids = {t.id for t in ts}
    up = {i: i for i in ids}

    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    for t in ts:
        for side in (t.conecta or ([], [])):
            for o in side:
                if o in ids:
                    up[root(o)] = root(t.id)
    comp = {}
    for i in ids:
        comp.setdefault(root(i), set()).add(i)
    out = []
    for c in comp.values():
        rj = [r for r in ab.rejillas if r.sistema == sistema and r.tramo in c]
        out.append((sorted(c, key=lambda x: (len(x), x)), len(rj), sum(float(r.caudal_m3h or 0) for r in rj)))
    return sorted(out, key=lambda x: (-x[1], -len(x[0])))


def pieces_text(ab) -> list:
    """Avisos de red en varios trozos, para que el técnico los una o ponga un ventilador en cada uno."""
    out = []
    for sis, name in (("extraccion", "extracción"), ("impulsion", "impulsión")):
        ps = [p for p in pieces(ab, sis) if p[1]]
        if len(ps) > 1:
            det = ", ".join(f"{n} rejilla(s), {q:.0f} m³/h" for _, n, q in ps)
            out.append(f"la red de {name} llega en {len(ps)} trozos sin unir ({det}): el plano no dibuja cómo se "
                       "juntan (suele ser en la sala de ventiladores). Únelos con «Ramal» hasta el extractor o pon un "
                       "ventilador en cada trozo; si no, al calcular solo cuenta el trozo del ventilador")
    return out


def plenum_text(floor, ab) -> list:
    """Puntas de conducto rotuladas «a plenum» (descargan en el cuarto de ventiladores): se le dice al técnico
    que, al colocar el extractor dentro del cuarto, RedAire le propone la sala-plenum."""
    from ..core import fan_room as fr
    try:
        to = placer(floor, ab)
        d = arq_tool.drawing(floor)
        ends = [(t.id, to(*p)) for t in ab.tramos if len(t.eje) >= 2 for p in (t.eje[0], t.eje[-1])]
        texts = [(t.text, to(*t.pos)) for t in d.texts if fr.PLENUM_WORDS.search(t.text or "")]
    except Exception:
        return []
    return [f"el tramo {i} acaba en «{txt}»: descarga en el cuarto de ventiladores. Coloca el extractor dentro "
            "del cuarto y te propongo marcarlo como sala-plenum" for i, txt in fr.plenum_ends(texts, ends)]


def build(doc):
    """Botón «Reconstruir conductos y rejillas»: todas las plantas con capas confirmadas."""
    import FreeCADGui as Gui
    from . import objects
    fls = floors_ready(doc)
    if not fls:
        _msg("RedAire · Reconstruir", "Antes, en cada planta con instalación: «Capas de la instalación» (qué capas son "
             "conductos, etiquetas y rejillas).", CMD_BUILD, True)
        return None
    lines, avisos, moved = [], [], False
    reads = []
    for f in fls:
        try:
            ab = read_floor(f)
        except (OSError, ValueError) as e:
            avisos.append(f"{f.Label}: no se pudo leer el plano: {e}")
            continue
        ab = core().read(arq_tool.drawing(f), saved_layers(f), saved_window(f))   # deducida: la confirma él
        esc = ask_scale(f, ab, Gui.getMainWindow())
        if esc is None:
            return None
        ensure_props(f)
        f.EscalaAsBuilt = float(esc)
        if abs(esc - float(getattr(ab, "escala", 1.0) or 1.0)) > 1e-6:
            ab = read_floor(f, esc)
        moved = moved or abs(esc - 1.0) > 1e-6 or bool(saved_window(f))
        reads.append((f, ab))
    objects.begin(doc, "Reconstruir conductos y rejillas")
    try:
        for f, ab in reads:
            nt, nr, av = build_floor(doc, f, ab)
            lines.append(f"{f.Label}: {nt} tramo(s) y {nr} rejilla(s)")
            lines += [f"{f.Label}: ⚠ {a}" for a in pieces_text(ab)]
            lines += [f"{f.Label}: {a}" for a in plenum_text(f, ab)]
            avisos += [f"{f.Label}: {a}" for a in av]
    finally:
        objects.end(doc)
    doc.recompute()
    txt = "Red reconstruida a tamaño real, cada planta a su cota (medidas bloqueadas como en el plano):\n" + \
        "\n".join("  · " + x for x in lines)
    if avisos:
        txt += ("\n\nLo que no he podido leer (revísalo; no he supuesto nada):\n"
                + "\n".join("  · " + a for a in avisos[:25]) + (f"\n  … y {len(avisos) - 25} más" if len(avisos) > 25
                                                               else ""))
    if moved:
        txt += ("\n\nLa red está sobre la copia de la instalación. Para llevarla encima de la planta de "
                "arquitectura (zona de garaje, comprobaciones y CFD): «Alinear la red con la planta».")
    txt += "\n\nSiguiente: coloca el extractor (y el impulsor) que hay, en la punta de su red."
    _msg("RedAire · Reconstruir conductos y rejillas", txt, CMD_BUILD, bool(avisos))
    return lines, avisos


# ------------------------------------------------------------------ alinear con la planta
CMD_ALIGN = "RedAire_AsBuiltAlign"


def movable(doc) -> list:
    """Lo que se mueve al alinear: lo reconstruido y lo que cuelga de ello (ramales de las rejillas, ventiladores)."""
    out = [o for o in doc.Objects if is_asbuilt(o)]
    from . import objects
    for o in doc.Objects:
        if o in out:
            continue
        if objects.proxy_type(o) in ("RedAire_Source",) or (objects.line_system(o) and o.TypeId == "Part::Feature"):
            out.append(o)
    return out


def move_all(doc, objs, a, b) -> int:
    """Mueve los objetos de a a b (en planta)."""
    from . import objects
    v = App.Vector(b[0] - a[0], b[1] - a[1], 0)
    objects.begin(doc, "Alinear la red con la planta")
    for o in objs:
        pl = o.Placement
        o.Placement = App.Placement(pl.Base + v, pl.Rotation)
    objects.end(doc)
    doc.recompute()
    return len(objs)


class AlignPick:
    """Dos clics: un punto de la red (p. ej. la esquina de un pilar en la copia de la instalación) y el mismo punto
    en la planta de arquitectura; la red se mueve entera."""

    def __init__(self, doc, floor, view=None):
        import FreeCADGui as Gui
        from .floors import PickPoints
        from .qt import QtWidgets
        from .route_tool import keys_label, show_step, step_label
        self.doc, self.floor = doc, floor
        self.view = view or Gui.ActiveDocument.ActiveView
        self.result = None
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("RedAire · Alinear la red con la planta")
        lay = QtWidgets.QVBoxLayout(self.form)
        self.step = step_label()
        lay.addWidget(self.step)
        lay.addWidget(keys_label("Esc cancela"))
        show_step(self.step, "1 · Pincha un punto que reconozcas junto a la red (la esquina de un pilar o de un "
                             "núcleo en la copia de la instalación).")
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
        show(CMD_ALIGN)

    def status(self, txt):
        from .route_tool import show_step
        if txt.startswith("Punto 1"):
            show_step(self.step, "2 · Pincha el mismo punto en la planta de arquitectura.")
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
        self._close()
        n = move_all(self.doc, movable(self.doc), pts[0], pts[1])
        self.result = n
        _status(f"red movida ({n} objetos). Siguiente: coloca el extractor que hay, en la punta de su red.")
        return n


def start_align(doc, view=None):
    """Botón «Alinear la red con la planta»."""
    if not any(is_asbuilt(o) for o in doc.Objects):
        _msg("RedAire · Alinear", "Antes, «Reconstruir conductos y rejillas».", CMD_ALIGN, True)
        return None
    f = arq_tool.active_floor(doc)
    if f is None:
        return None
    return AlignPick(doc, f, view)


# ------------------------------------------------------------------ 3. medición
def measure_rows(doc):
    """[(planta, medición)] de las plantas con capas confirmadas (``core.asbuilt.measure``)."""
    out = []
    for f in floors_ready(doc):
        out.append((f.Label, core().measure(read_floor(f))))
    return out + calculated_rows(doc)


def calculated_rows(doc):
    """Medición por piezas (UNE 100716/100717) de las redes ya calculadas: codos, tes y reducciones como piezas,
    con lo que se haya modificado. [(red, medición)]."""
    from collections import Counter
    from . import objects
    out = []
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        une = getattr(res, "une", None)
        if une is None or not (une.total or une.total_ml):
            continue
        rj = Counter()
        for t in getattr(net, "terminals", {}).values():
            rj[(getattr(t, "size", None) or "sin medida",)] += 1
        out.append((f"{n.Label} (calculada, por piezas)", {"m2_rect": une.total, "ml_circ": une.total_ml,
                                                            "rejillas": rj, "avisos": list(une.warnings)[:5],
                                                            "calculada": True}))
    return out


def measure_text(rows) -> str:
    """Resumen para el técnico: m² de chapa, metros de circular y rejillas por medida, por planta y en total."""
    from collections import Counter
    tot_m2 = tot_ml = 0.0
    tot_r = Counter()
    out = []
    for name, m in rows:
        m2, ml = float(m.get("m2_rect", 0) or 0), float(m.get("ml_circ", 0) or 0)
        rj = Counter(m.get("rejillas") or {})
        if not m.get("calculada"):
            tot_m2, tot_ml = tot_m2 + m2, tot_ml + ml
            tot_r.update(rj)
        out.append(f"{name}: {m2:.2f} m² de chapa (UNE 100716)" + (f", {ml:.2f} m de conducto circular (UNE 100717)"
                                                                     if ml else "") + f", {sum(rj.values())} rejilla(s)")
        for k, n in sorted(rj.items(), key=lambda kv: str(kv[0])):
            out.append(f"    {n} × {_rej_key(k)}")
        for a in (m.get("avisos") or [])[:10]:
            out.append(f"    ⚠ {a}")
    if sum(1 for _, m in rows if not m.get("calculada")) > 1:
        out.append(f"TOTAL del plano: {tot_m2:.2f} m² de chapa" + (f", {tot_ml:.2f} m de circular" if tot_ml else "")
                   + f", {sum(tot_r.values())} rejilla(s)")
    return "\n".join(out)


def _rej_key(k) -> str:
    if isinstance(k, (tuple, list)):
        return " · ".join(str(x) for x in k if x)
    return str(k)


def measure_csv(rows) -> str:
    """CSV (punto y coma, coma decimal) con una fila por planta y concepto."""
    from collections import Counter

    def num(v):
        return f"{v:.2f}".replace(".", ",")
    out = ["Planta;Concepto;Unidad;Cantidad"]
    for name, m in rows:
        out.append(f"{name};Chapa de conducto rectangular (UNE 100716);m2;{num(float(m.get('m2_rect', 0) or 0))}")
        if float(m.get("ml_circ", 0) or 0):
            out.append(f"{name};Conducto circular (UNE 100717);m;{num(float(m['ml_circ']))}")
        for k, n in sorted(Counter(m.get("rejillas") or {}).items(), key=lambda kv: str(kv[0])):
            out.append(f"{name};Rejilla {_rej_key(k)};ud;{n}")
    return "\n".join(out) + "\n"


def measure(doc, parent=None):
    """Botón «Medición de chapa y rejillas»."""
    import FreeCADGui as Gui
    from .qt import QtWidgets
    if not floors_ready(doc):
        _msg("RedAire · Medición", "Antes, en cada planta con instalación: «Capas de la instalación».", CMD_MEASURE,
             True)
        return None
    try:
        rows = measure_rows(doc)
    except (OSError, ValueError) as e:
        _msg("RedAire · Medición", f"No se pudo leer el plano: {e}", CMD_MEASURE, True)
        return None
    txt = measure_text(rows)
    parent = parent or Gui.getMainWindow()
    mb = QtWidgets.QMessageBox(parent)
    mb.setWindowTitle("RedAire · Medición de chapa y rejillas")
    mb.setText(txt)
    save = mb.addButton("Guardar CSV…", QtWidgets.QMessageBox.ActionRole)
    mb.addButton(QtWidgets.QMessageBox.Close)
    fn = getattr(mb, "exec", None) or getattr(mb, "exec_")
    fn()
    if mb.clickedButton() is save:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(parent, "Guardar la medición", "medicion_asbuilt.csv",
                                                        "CSV (*.csv)")
        if path:
            with open(path, "w", encoding="utf-8-sig") as fh:
                fh.write(measure_csv(rows))
            _status(f"medición guardada en {path}")
    from . import guide_panel
    guide_panel.mark(doc, "asbuilt_medicion")
    return rows


