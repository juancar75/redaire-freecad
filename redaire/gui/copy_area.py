# SPDX-License-Identifier: GPL-3.0-or-later
"""Copiar o mover una zona de la instalación (como EasyDuct): líneas de eje, terminales, compuertas y
pérdidas, ventiladores y recuperadores seleccionados, a otra posición de la misma planta o a otra planta.

La selección es la de FreeCAD (clic con Ctrl, o selección por recuadro: Mayús+B). El desplazamiento es
en planta (X, Y); el cambio de planta suma la diferencia de cotas de suelo entre la planta de la zona
(la de su punto más bajo) y la de destino, así que los conductos quedan a la misma altura sobre el suelo.
Las copias conservan circuito, modelo, medida, caudal y el resto de datos de RedAire; las redes se
rehacen solas al calcular (red automática por circuito).
"""
from __future__ import annotations

import FreeCAD as App

from . import objects
from .floors import floor_for_z, floors

KINDS = ("RedAire_Terminal", "RedAire_ExtraLoss", "RedAire_Source", "RedAire_Recovery")
SKIP_PROPS = {"Placement", "Shape", "Label", "Label2", "Proxy", "ExpressionEngine", "Visibility"}
NET_SKIP = SKIP_PROPS | {"Lineas", "Elementos", "LineasAuto", "SistemaLineas", "Estado", "Planta", "PlantaAuto"}


def is_line(o) -> bool:
    """Línea de eje de conducto: con circuito de RedAire o usada por alguna red (no las líneas de la
    plantilla de arquitectura, que también son aristas)."""
    if objects.proxy_type(o) or getattr(o, "TypeId", "") == "App::DocumentObjectGroup":
        return False
    sh = getattr(o, "Shape", None)
    if not (sh is not None and getattr(sh, "Edges", None) and not getattr(sh, "Solids", None)):
        return False
    if getattr(o, objects.CIRCUIT_PROP, ""):
        return True
    doc = o.Document
    for n in doc.Objects:
        if objects.proxy_type(n) == "RedAire_Network" and o in (getattr(n, "Lineas", None) or []):
            return True
    return any(x is o for x in objects.auto_lines(doc))


def zone_items(sel):
    """Objetos que se copian o mueven de la selección: líneas y objetos de RedAire (sin redes ni plantas)."""
    out = []
    for o in sel:
        if is_line(o) or objects.proxy_type(o) in KINDS:
            out.append(o)
    return out


def zone_z(items) -> float:
    """Cota más baja de la zona (para saber de qué planta es)."""
    zs = []
    for o in items:
        if is_line(o):
            zs += [v.Point.z for v in o.Shape.Vertexes]
        else:
            zs.append(o.Placement.Base.z)
    return min(zs) if zs else 0.0


def floor_offset(doc, items, target) -> float:
    """dz para llevar la zona a la planta ``target`` (objeto planta o None = la misma)."""
    if target is None:
        return 0.0
    src = floor_for_z(doc, zone_z(items))
    return float(target.Cota) - float(src.Cota if src is not None else 0.0)


def _copy_props(src, dst) -> None:
    """Copia los datos de RedAire (dos pasadas: los desplegables dependen unos de otros)."""
    for _ in range(2):
        for p in src.PropertiesList:
            if p in SKIP_PROPS or p not in dst.PropertiesList:
                continue
            try:
                if src.getTypeIdOfProperty(p) == "App::PropertyEnumeration":
                    vals = list(src.getEnumerationsOfProperty(p) or [])
                    if vals and list(dst.getEnumerationsOfProperty(p) or []) != vals:
                        setattr(dst, p, vals)
                setattr(dst, p, getattr(src, p))
            except Exception:
                pass


def _new_label(doc, label: str) -> str:
    """Rótulo libre a partir del de origen: R-01 -> el siguiente R-nn libre; si no, «Etiqueta (copia)»."""
    import re
    used = {o.Label for o in doc.Objects}
    m = re.match(r"^(.*?)(\d+)$", label or "")
    if m:
        pre, num = m.group(1), m.group(2)
        k = int(num)
        while f"{pre}{k:0{len(num)}d}" in used:
            k += 1
        return f"{pre}{k:0{len(num)}d}"
    k, name = 1, f"{label} (copia)"
    while name in used:
        k += 1
        name = f"{label} (copia {k})"
    return name


def network_of(doc, line):
    """Red a la que pertenece una línea: la que la tiene en Lineas o la automática de su circuito."""
    nets = [n for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network"]
    for n in nets:
        if not getattr(n, "LineasAuto", False) and line in (getattr(n, "Lineas", None) or []):
            return n
    for n in nets:
        if getattr(n, "LineasAuto", False) and any(x is line for x in objects.auto_lines(doc, n)):
            return n
    return None


def _own_networks(doc, pairs) -> list:
    """Redes nuevas para las líneas copiadas (pares original, copia), una por red de origen: la zona
    copiada es una instalación aparte (su propio ventilador), como en EasyDuct."""
    groups = {}
    for o, n in pairs:
        src = network_of(doc, o)
        key = src.Name if src is not None else ""
        groups.setdefault(key, (src, []))[1].append(n)
    out = []
    for src, lines in groups.values():
        net = objects.make_network(lines, doc)
        objects.DuctNetwork.add_auto_props(net)
        net.LineasAuto = False
        if src is not None:
            for p in src.PropertiesList:
                if p in NET_SKIP or p not in net.PropertiesList:
                    continue
                try:
                    setattr(net, p, getattr(src, p))
                except Exception:
                    pass
            net.Label = _new_label(doc, src.Label if src.Label[-1:].isdigit() else src.Label + " 2")
        objects.sync_network(net)
        out.append(net)
    return out


def _xshape(shape, f):
    """Forma de eje con cada vértice transformado por f (las líneas de eje son rectas)."""
    import Part
    edges = [Part.LineSegment(App.Vector(*f(tuple(e.Vertexes[0].Point))),
                              App.Vector(*f(tuple(e.Vertexes[-1].Point)))).toShape() for e in shape.Edges]
    if len(edges) == 1:
        return edges[0]
    try:
        return Part.Wire(edges)
    except Exception:
        return Part.makeCompound(edges)


def _xplacement(o, f, angle: float, mirror: str):
    """Placement de un terminal o equipo transformado: posición y giro en planta."""
    from ..core.copy_xform import yaw
    pl = App.Placement(o.Placement)
    pl.Base = App.Vector(*f(tuple(o.Placement.Base)))
    if angle or mirror != "ninguna":
        try:
            y, pitch, roll = o.Placement.Rotation.toEuler()
            pl.Rotation = App.Rotation(yaw(y, angle, mirror), pitch, roll)
        except Exception:
            pass
    return pl


def copy_zone(doc, items, dx: float, dy: float, dz: float = 0.0, move: bool = False, base=None,
              angle: float = 0.0, mirror: str = "ninguna"):
    """Copia (o mueve, ``move``) la zona desplazada (dx, dy, dz) mm. Devuelve los objetos creados o movidos.
    Con ``base`` (punto base en planta), además simetría y giro alrededor de él (core/copy_xform.py).

    Si la copia lleva su equipo (ventilador, fancoil o recuperador) o va a otra planta, sus líneas
    forman una red nueva; si no, se suman a la red automática de su circuito (prolongar la misma red).
    """
    from ..core.copy_xform import transform
    bxy = (float(base[0]), float(base[1])) if base is not None else (0.0, 0.0)
    plain = base is None or (not angle and mirror == "ninguna")

    def f(p):
        return transform(p, bxy, dx, dy, dz, 0.0 if plain else angle, "ninguna" if plain else mirror)
    v = App.Vector(float(dx), float(dy), float(dz))
    out = []
    pairs = []
    own = not move and (abs(dz) > 1e-6 or any(objects.proxy_type(o) in ("RedAire_Source", "RedAire_Recovery")
                                               for o in items))
    for o in items:
        if move:
            if is_line(o) and not plain:
                o.Shape = _xshape(o.Shape, f)
            elif not plain:
                o.Placement = _xplacement(o, f, angle, mirror)
            else:
                pl = App.Placement(o.Placement)
                pl.Base = pl.Base + v
                o.Placement = pl
            out.append(o)
            continue
        pt = objects.proxy_type(o)
        if is_line(o):
            n = doc.addObject("Part::Feature", "Eje")
            n.Shape = _xshape(o.Shape, f)
            objects.tag_line(n, getattr(o, objects.CIRCUIT_PROP, ""))
            rule = objects.line_size_rule(o)               # medidas fijadas al trazar: van con la copia
            if rule:
                objects.set_line_size(n, getattr(o, "RedAireForma", "auto"), rule["ancho"], rule["alto"],
                                      rule["diametro"])
            n.Label = _new_label(doc, o.Label)
            pairs.append((o, n))
        else:
            p = App.Vector(*f(tuple(o.Placement.Base)))
            if pt == "RedAire_Terminal":
                n = objects.make_terminal(p, getattr(o, "Caudal", 300.0), doc, kind=getattr(o, "Tipo", None))
            elif pt == "RedAire_ExtraLoss":
                n = objects.make_extra_loss(p, getattr(o, "Perdida", 0.0), "", doc, kind=getattr(o, "Tipo", "genérica"))
            elif pt == "RedAire_Source":
                n = objects.make_source(p, doc)
                if getattr(o, "TipoEquipo", "") == "fancoil":
                    objects.add_fancoil_props(n)
                objects.Source.add_fan_catalog_props(n)
            elif pt == "RedAire_Recovery":
                n = objects.make_recovery(p, doc)
            else:
                continue
            _copy_props(o, n)
            n.Placement = _xplacement(o, f, 0.0 if plain else angle, "ninguna" if plain else mirror)
            n.Label = _new_label(doc, o.Label)
        tags = list(getattr(o, "RedAireEtiquetas", []) or [])
        if tags and n is not o:
            from .organizer import set_tags
            set_tags(n, tags)
        out.append(n)
    if own and pairs:
        out += _own_networks(doc, pairs)
    return out


def run(doc, sel, dx, dy, target=None, move=False, calc=True):
    """Copia o mueve la selección; ``target`` = planta de destino (None: la misma). Devuelve (objetos, dz)."""
    items = zone_items(sel)
    if not items:
        return [], 0.0
    dz = floor_offset(doc, items, target)
    objects.begin(doc, "Mover zona" if move else "Copiar zona")
    made = copy_zone(doc, items, dx, dy, dz, move)
    doc.recompute()
    try:
        if calc:
            from .commands import auto_calculate
            auto_calculate(doc, show=False)
    finally:
        objects.end(doc)
    return made, dz


def dialog(doc, sel):
    """Diálogo: copiar/mover, desplazamiento X/Y y planta de destino."""
    from .qt import QtWidgets
    items = zone_items(sel)
    if not items:
        QtWidgets.QMessageBox.information(None, "RedAire", "Selecciona la zona: líneas de conducto y terminales "
                                          "(Ctrl+clic o recuadro con Mayús+B).")
        return None
    d = QtWidgets.QDialog()
    d.setWindowTitle("RedAire · copiar o mover zona")
    lay = QtWidgets.QFormLayout(d)
    lay.addRow(QtWidgets.QLabel(f"{len(items)} objetos seleccionados (líneas, terminales y equipos)."))
    op = QtWidgets.QComboBox()
    op.addItems(["Copiar", "Mover"])
    lay.addRow("Operación", op)
    sx, sy = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
    for s in (sx, sy):
        s.setRange(-1e7, 1e7)
        s.setDecimals(0)
        s.setSuffix(" mm")
    lay.addRow("Desplazamiento X", sx)
    lay.addRow("Desplazamiento Y", sy)
    fl = QtWidgets.QComboBox()
    fls = floors(doc)
    fl.addItems(["(la misma planta)"] + [f"{f.Label} (cota {f.Cota:.0f})" for f in fls])
    lay.addRow("Planta de destino", fl)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, "RedAire_CopyArea")
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    lay.addRow(bb)
    if not d.exec_():
        return None
    target = fls[fl.currentIndex() - 1] if fl.currentIndex() > 0 else None
    made, dz = run(doc, items, sx.value(), sy.value(), target, op.currentIndex() == 1)
    App.Console.PrintMessage(f"RedAire: {'movidos' if op.currentIndex() else 'copiados'} {len(made)} objetos "
                             f"({sx.value():.0f}, {sy.value():.0f}, {dz:.0f}) mm\n")
    return made
