# SPDX-License-Identifier: GPL-3.0-or-later
"""Biblioteca de componentes (como los Componentes de SketchUp): un conjunto seleccionado —líneas de conducto
con su circuito y sus medidas fijadas, terminales, compuertas, ventiladores y recuperadores— se guarda con un
nombre («baño tipo con su extracción») y se inserta en este proyecto o en otro, en cualquier planta.

Se guarda en la carpeta de usuario de FreeCAD (RedAire_componentes/<nombre>.json), referido a su punto base:
esquina inferior izquierda de la zona en planta y suelo de su planta. Al insertar, el punto elegido es ese
punto base, a la cota de suelo de la planta de destino: queda a la misma altura sobre el suelo.
"""
from __future__ import annotations

import json
import os
import re

import FreeCAD as App

from . import objects
from .copy_area import KINDS, SKIP_PROPS, _new_label, is_line, zone_items, zone_z
from .floors import floor_for_z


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

FOLDER = "RedAire_componentes"
LINE_PROPS = ("RedAireForma", "RedAireAncho", "RedAireAlto", "RedAireDiametro")


def library_dir() -> str:
    d = os.path.join(App.getUserAppDataDir(), FOLDER)
    os.makedirs(d, exist_ok=True)
    return d


def _safe(name: str) -> str:
    return re.sub(r"[^\w\- ]+", "_", name).strip() or "componente"


def _value(o, p):
    """Valor de una propiedad en JSON (desplegables con su lista); None si no es simple."""
    try:
        v = getattr(o, p)
    except Exception:
        return None
    if hasattr(v, "Value"):                       # Quantity (PropertyLength...)
        v = float(v.Value)
    if isinstance(v, (str, int, float, bool)):
        try:
            enums = o.getEnumerationsOfProperty(p)
        except Exception:
            enums = None
        if enums:
            return {"enum": list(enums), "valor": v}
        return v
    if isinstance(v, (list, tuple)) and all(isinstance(x, (str, int, float)) for x in v):
        return list(v)
    return None


def serialize(doc, sel, name: str) -> dict:
    """Componente con lo seleccionado, referido a su punto base."""
    items = zone_items(sel)
    if not items:
        raise ValueError("Selecciona líneas de conducto, terminales, compuertas o equipos de RedAire")
    xs, ys = [], []
    for o in items:
        if is_line(o):
            xs += [v.Point.x for v in o.Shape.Vertexes]
            ys += [v.Point.y for v in o.Shape.Vertexes]
        else:
            xs.append(o.Placement.Base.x)
            ys.append(o.Placement.Base.y)
    f = floor_for_z(doc, zone_z(items))
    base = (min(xs), min(ys), float(f.Cota) if f is not None else 0.0)
    out = []
    for o in items:
        rel = lambda p: [p.x - base[0], p.y - base[1], p.z - base[2]]   # noqa: E731
        if is_line(o):
            edges = [[rel(e.Vertexes[0].Point), rel(e.Vertexes[-1].Point)] for e in o.Shape.Edges]
            ent = {"tipo": "linea", "aristas": edges, "circuito": getattr(o, objects.CIRCUIT_PROP, ""),
                   "rotulo": o.Label}
            ent["medida"] = {p: _value(o, p) for p in LINE_PROPS if hasattr(o, p)}
        else:
            props = {}
            for p in o.PropertiesList:
                if p in SKIP_PROPS:
                    continue
                v = _value(o, p)
                if v is not None:
                    props[p] = v
            try:
                r = list(o.Placement.Rotation.Q)
            except Exception:
                r = []
            ent = {"tipo": objects.proxy_type(o), "pos": rel(o.Placement.Base), "rot": r,
                   "rotulo": o.Label, "props": props}
        tags = list(getattr(o, "RedAireEtiquetas", []) or [])
        if tags:
            ent["etiquetas"] = tags
        out.append(ent)
    return {"nombre": name, "version": getattr(__import__("redaire"), "__version__", ""), "objetos": out}


def save(doc, sel, name: str) -> str:
    data = serialize(doc, sel, name)
    path = os.path.join(library_dir(), _safe(name) + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return path


def library() -> list:
    """[(nombre, ruta)] de los componentes guardados."""
    out = []
    for fn in sorted(os.listdir(library_dir())):
        if fn.lower().endswith(".json"):
            p = os.path.join(library_dir(), fn)
            try:
                with open(p, encoding="utf-8") as f:
                    out.append((json.load(f).get("nombre", fn[:-5]), p))
            except (OSError, ValueError):
                pass
    return out


def _set(o, p, v):
    if p not in o.PropertiesList:
        return
    try:
        if isinstance(v, dict) and "enum" in v:
            if list(o.getEnumerationsOfProperty(p) or []) != v["enum"]:
                setattr(o, p, v["enum"])
            setattr(o, p, v["valor"])
        else:
            setattr(o, p, v)
    except Exception:
        pass


def insert(doc, data: dict, x: float, y: float, floor_cota: float = 0.0) -> list:
    """Inserta el componente con su punto base en (x, y) y el suelo a ``floor_cota``. Devuelve lo creado."""
    import Part
    V = App.Vector
    b = (float(x), float(y), float(floor_cota))
    absp = lambda p: V(p[0] + b[0], p[1] + b[1], p[2] + b[2])   # noqa: E731
    made = []
    objects.begin(doc, f"Insertar componente {data.get('nombre', '')}")
    try:
        for ent in data.get("objetos", []):
            t = ent.get("tipo")
            if t == "linea":
                n = doc.addObject("Part::Feature", "Eje")
                edges = [Part.LineSegment(absp(a), absp(c)).toShape() for a, c in ent.get("aristas", [])]
                if not edges:
                    doc.removeObject(n.Name)
                    continue
                n.Shape = edges[0] if len(edges) == 1 else Part.Wire(edges) if hasattr(Part, "Wire") else edges[0]
                objects.tag_line(n, ent.get("circuito", ""))
                m = ent.get("medida") or {}
                if m:
                    forma = m.get("RedAireForma")
                    forma = forma.get("valor") if isinstance(forma, dict) else (forma or "auto")
                    objects.set_line_size(n, forma, m.get("RedAireAncho") or 0, m.get("RedAireAlto") or 0,
                                          m.get("RedAireDiametro") or 0)
            elif t in KINDS:
                p = absp(ent.get("pos", [0, 0, 0]))
                props = ent.get("props", {})
                if t == "RedAire_Terminal":
                    kind = props.get("Tipo")
                    n = objects.make_terminal(p, props.get("Caudal", 300.0), doc,
                                              kind=kind.get("valor") if isinstance(kind, dict) else kind)
                elif t == "RedAire_ExtraLoss":
                    kind = props.get("Tipo", "genérica")
                    n = objects.make_extra_loss(p, props.get("Perdida", 0.0), "", doc,
                                                kind=kind.get("valor") if isinstance(kind, dict) else kind)
                elif t == "RedAire_Source":
                    n = objects.make_source(p, doc)
                    te = props.get("TipoEquipo")
                    if (te.get("valor") if isinstance(te, dict) else te) == "fancoil":
                        objects.add_fancoil_props(n)
                    objects.Source.add_fan_catalog_props(n)
                else:
                    n = objects.make_recovery(p, doc)
                for _ in range(2):                    # los desplegables dependen unos de otros
                    for k, v in props.items():
                        _set(n, k, v)
                try:
                    pl = App.Placement(n.Placement)
                    pl.Base = p
                    if ent.get("rot"):
                        pl.Rotation = App.Rotation(*ent["rot"])
                    n.Placement = pl
                except Exception:
                    n.Placement.Base = p
            else:
                continue
            n.Label = _new_label(doc, ent.get("rotulo", n.Label))
            if ent.get("etiquetas"):
                from .organizer import set_tags
                set_tags(n, ent["etiquetas"])
            made.append(n)
        objects.end(doc)
    except Exception:
        objects.end(doc, ok=False)
        raise
    return made


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def dialog(doc, sel):
    """Guardar lo seleccionado como componente, o insertar uno de la biblioteca (planta y punto)."""
    import FreeCADGui as Gui
    from .floors import PickPoints, floors
    from .qt import QtWidgets
    from .commands import auto_calculate
    mw = Gui.getMainWindow()
    opts = (["Guardar la selección como componente…"] if zone_items(sel) else
            ["Guardar una red como componente: pincha un conducto…"]) + \
        [f"Insertar: {n}" for n, _ in library()]
    item, ok = QtWidgets.QInputDialog.getItem(mw, "RedAire · Componentes", "¿Qué hago?", opts, 0, False)
    if not ok:
        return None
    if item.startswith("Guardar una red"):           # sin selección: se coge la red del conducto pinchado
        from .copy_tool import network_items
        from .route_pick import pick
        from .route_tool import existing_lines

        def got(pt):
            from .route_pick import snap_click
            for ln, o in existing_lines(doc):
                if snap_click(tuple(pt), [ln], tol=5.0) is not None:
                    return dialog(doc, network_items(doc, o))
        pick("pincha un conducto de la red que quieres guardar como componente", got)
        return None
    if item.startswith("Guardar"):
        name, ok = QtWidgets.QInputDialog.getText(mw, "Guardar componente", "Nombre (p. ej. «Baño tipo extracción»)")
        if ok and name.strip():
            path = save(doc, sel, name.strip())
            App.Console.PrintMessage(f"RedAire: componente guardado en {path}\n")
            return path
        return None
    name = item[len("Insertar: "):]
    path = next(p for n, p in library() if n == name)
    data = load(path)
    fls = floors(doc)
    target = None
    if fls:
        labels = [f"{f.Label} (suelo {f.Cota:.0f} mm)" for f in fls]
        lab, ok = QtWidgets.QInputDialog.getItem(mw, "Insertar componente", "Planta de destino", labels, 0, False)
        if not ok:
            return None
        target = fls[labels.index(lab)]
    cota = float(target.Cota) if target is not None else 0.0
    work = cota + float(getattr(target, "AlturaInstalacion", 0.0) or 0.0) if target is not None else 0.0

    def done(pts):
        x, y = pts[0]
        made = insert(doc, data, x, y, cota)
        doc.recompute()
        auto_calculate(doc)
        App.Console.PrintMessage(f"RedAire: «{name}» insertado ({len(made)} objetos) en ({x:.0f}, {y:.0f})\n")
    App.Console.PrintMessage("RedAire: clic en la vista para el punto base del componente (Esc cancela)\n")
    PickPoints(Gui.ActiveDocument.ActiveView, 1, work, done,
               status=lambda t: App.Console.PrintMessage(f"RedAire: {t}\n"))
    return path
