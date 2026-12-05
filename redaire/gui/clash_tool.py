# SPDX-License-Identifier: GPL-3.0-or-later
"""Interferencias (core/clash.py) del documento: conductos calculados contra los de otras redes, pilares y vigas
de la plantilla DXF, equipos y sólidos de otros oficios; y los pasos de muro con su hueco. Pone marcas rojas
(choques) en el modelo, en el grupo «Interferencias RedAire», y escribe un CSV para Excel."""
from __future__ import annotations

import os

import FreeCAD as App

from ..core import clash as cl
from . import objects

MARKS = "RedAireInterferencias"
MARK_SIZE = 250.0          # mm, cubo rojo de cada choque


def _ducts(doc):
    """Tramos calculados como Item, con sus dimensiones para los pasos de muro."""
    from ..core import load_config
    from ..core.geom3d import plan
    cfg = load_config(objects.CONFIG_PATH)
    ducts, dims = [], {}
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        try:
            pl = plan(net, res, cfg)
        except Exception:
            continue
        for sid, sg in pl.segments.items():
            sr = res.segments.get(sid)
            sec = getattr(sr, "section", None)
            if sr is None or sec is None:
                continue
            ins = 2 * float(getattr(sr, "insulation_mm", 0.0) or 0.0)
            w = sec.a + ins
            h = (sec.b if sec.shape != "circular" else sec.a) + ins
            p, q = tuple(sg.start), tuple(sg.end)
            poly, z0, z1 = cl.duct_footprint(p, q, w, h)
            name = f"{n.Label} {sid}"
            ducts.append(cl.Item("conducto", name, poly, z0, z1, n.Name, (sr.n_from, sr.n_to), sec.label(),
                                 ref=(n.Name, ("seg", sid))))
            dims[name] = (p, q, sec.shape, w, h)
    return ducts, dims


def _box_item(kind, o, group=""):
    bb = o.Shape.BoundBox
    poly = [(bb.XMin, bb.YMin), (bb.XMax, bb.YMin), (bb.XMax, bb.YMax), (bb.XMin, bb.YMax)]
    return cl.Item(kind, o.Label, poly, bb.ZMin, bb.ZMax, group, ref=(o.Name, None))


def _equipment(doc):
    """Ventiladores, fancoils y recuperadores, con la red a la que se conectan (no chocan con ella)."""
    owner = {}
    for n in doc.Objects:
        if objects.proxy_type(n) == "RedAire_Network":
            s = getattr(getattr(n, "Proxy", None), "_source_obj", None)
            if s is not None:
                owner[s.Name] = n.Name
    out = []
    for o in doc.Objects:
        if objects.proxy_type(o) in ("RedAire_Source", "RedAire_Recovery"):
            sh = getattr(o, "Shape", None)
            if sh is not None and not sh.isNull() and getattr(sh, "Solids", None):
                out.append(_box_item("equipo", o, owner.get(o.Name, "")))
    if any(objects.proxy_type(o) == "RedAire_Recovery" for o in doc.Objects):
        # el recuperador conecta con varias redes: no se cruza con ninguna (sus bocas están en ellas)
        for it in out:
            if doc.getObject(it.ref[0]) is not None and objects.proxy_type(doc.getObject(it.ref[0])) == "RedAire_Recovery":
                it.group = "*"
    return out


def _foreign_solids(doc):
    """Sólidos de otros oficios (estructura importada de un IFC, etc.): su caja."""
    from . import floors as fl
    skip = set()
    for g in doc.Objects:
        if getattr(g, "RedAireBIM", "") or getattr(g, "RedAirePlanta", False) or getattr(g, MARKS, False):
            skip |= {x.Name for x in getattr(g, "Group", [])}
    out = []
    for o in doc.Objects:
        if o.Name in skip or objects.proxy_type(o) or fl.is_template(o) or getattr(o, MARKS, False):
            continue
        sh = getattr(o, "Shape", None)
        try:
            if sh is None or sh.isNull() or not sh.Solids:
                continue
            vo = getattr(o, "ViewObject", None)
            if vo is not None and not vo.Visibility:
                continue
        except Exception:
            continue
        out.append(_box_item("objeto", o))
    return out


def floor_layers(doc):
    """[(planta, {capa: polilíneas en mm del modelo}, cota de suelo, cota de techo)] de las plantillas DXF, y avisos."""
    from ..core import dxf
    from . import floors as fl
    out, notes = [], []
    fls = fl.floors(doc)
    for i, f in enumerate(fls):
        path = getattr(f, "ArchivoDXF", "")
        if not path or not os.path.exists(path):
            continue
        try:
            d = dxf.read(path, None if getattr(f, "Unidades", "auto") in ("", "auto") else f.Unidades)
        except Exception as e:
            notes.append(f"{f.Label}: no se puede leer el DXF ({e})")
            continue
        kw = fl.placement_args(f)
        keep = set(getattr(f, "Capas", []) or [])
        layers = {n: [[dxf.place_point(p, **kw) for p in pl] for pl in pls]
                  for n, pls in d.layers.items() if not keep or n in keep}
        ceiling = fls[i + 1].Cota if i + 1 < len(fls) else f.Cota + 3500.0
        if i + 1 >= len(fls):
            notes.append(f"{f.Label}: sin planta encima; techo a suelo + 3500 mm (criterio RedAire)")
        out.append((f, layers, float(f.Cota), float(ceiling)))
    return out, notes


def _architecture(doc):
    """Pilares, vigas y muros de las plantillas DXF de cada planta."""
    items, walls = [], []
    fls, notes = floor_layers(doc)
    for f, layers, cota, ceiling in fls:
        canto = float(getattr(f, "CantoVigas", 0.0) or 0.0)
        its, ws, ns = cl.architecture_items(layers, cota, ceiling, canto,
                                            list(getattr(f, "CapasPilares", []) or []),
                                            list(getattr(f, "CapasVigas", []) or []),
                                            list(getattr(f, "CapasMuros", []) or []))
        for it in its:
            it.name = f"{f.Label} · {it.name}"
        items += its
        walls += ws
        notes += [f"{f.Label}: {x}" for x in ns]
    from .structure_tool import elements             # vigas y pilares dibujados por el técnico
    for e in elements(doc, with_bim=False):
        items.append(cl.Item(e.kind, e.name, list(e.poly), e.z0, e.z1))
    return items, walls, notes


def ensure_floor_props(f):
    """Canto de vigas y capas de pilares, vigas y muros de la planta (vacío = por el nombre)."""
    G = "Interferencias"
    if not hasattr(f, "CantoVigas"):
        f.addProperty("App::PropertyLength", "CantoVigas", G,
                      "Canto de las vigas bajo el forjado de encima (mm), con el forjado; 0 = no se comprueban")
        for p, t in (("CapasPilares", "pilares"), ("CapasVigas", "vigas"), ("CapasMuros", "muros")):
            f.addProperty("App::PropertyStringList", p, G,
                          f"Capas del DXF con {t}; vacío = las que lo dicen en su nombre")
    S = "Sectorización"
    if not hasattr(f, "ForjadoSectoriza"):
        f.addProperty("App::PropertyBool", "ForjadoSectoriza", S,
                      "El forjado de esta planta (su suelo) separa sectores de incendio: los montantes llevan compuerta")
        f.addProperty("App::PropertyString", "ResistenciaSector", S,
                      "Resistencia de los muros de sector de esta planta y de su forjado (p. ej. EI 90); vacío = la "
                      "de la capa o PENDIENTE")
        f.addProperty("App::PropertyStringList", "CapasSectores", S,
                      "Capas del DXF que son muros de sector; vacío = las que lo dicen en su nombre (SECTOR, EI 90…)")


def run(doc, marks: bool = True):
    """Comprueba el documento. Devuelve core.clash.Report (con avisos en notes)."""
    from . import floors as fl
    for f in fl.floors(doc):
        ensure_floor_props(f)
    ducts, dims = _ducts(doc)
    arch, walls, notes = _architecture(doc)
    others = arch + _equipment(doc) + _foreign_solids(doc)
    rep = cl.check(ducts, others, walls, dims)
    rep.notes += notes
    if not ducts:
        rep.notes.append("No hay redes calculadas")
    if marks:
        put_marks(doc, rep)
    return rep


@objects.undoable("Interferencias")
def clear_marks(doc):
    for o in list(doc.Objects):
        if getattr(o, MARKS, False):
            for x in list(getattr(o, "Group", []) or []):
                doc.removeObject(x.Name)
            doc.removeObject(o.Name)


def put_marks(doc, rep):
    """Cubos rojos en cada choque, en un grupo que se rehace en cada comprobación."""
    import Part
    clear_marks(doc)
    if not rep.clashes:
        return None
    g = doc.addObject("App::DocumentObjectGroup", "Interferencias")
    g.Label = "Interferencias RedAire"
    g.addProperty("App::PropertyBool", MARKS, "RedAire", "Grupo generado por la comprobación de interferencias")
    setattr(g, MARKS, True)
    s = MARK_SIZE
    for k, c in enumerate(rep.clashes, 1):
        o = doc.addObject("Part::Feature", "Choque")
        x, y, z = c.point
        o.Shape = Part.makeBox(s, s, s, App.Vector(x - s / 2, y - s / 2, z - s / 2))
        o.Label = f"Choque {k:02d}: {c.a.name} / {c.b.name}"
        vo = getattr(o, "ViewObject", None)
        if vo is not None:
            try:
                vo.ShapeColor = (0.9, 0.1, 0.1)
            except Exception:
                pass
        g.addObject(o)
    return g


def write_csv(doc, rep, path=None) -> str:
    import tempfile
    from ..core.organizer import write_csv as _w
    if path is None:
        folder = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else tempfile.gettempdir()
        path = os.path.join(folder, f"{doc.Label}_interferencias.csv")
    f = lambda v: f"{v:.0f}"   # noqa: E731
    secs = {}
    if rep.clashes:
        secs["Interferencias"] = [["N.º", "Conducto", "Medida", "Con", "Tipo", "X", "Y", "Z", "Solape vertical (mm)"]] + [
            [str(k), c.a.name, c.a.size, c.b.name, c.b.kind, f(c.point[0]), f(c.point[1]), f(c.point[2]),
             f(c.overlap_z)] for k, c in enumerate(rep.clashes, 1)]
    if rep.walls:
        secs["Pasos de muro"] = [["Conducto", "Medida", "Capa del muro", "X", "Y", "Z eje",
                                  f"Hueco (holgura {cl.WALL_CLEARANCE:.0f} mm por lado)"]] + [
            [w.duct.name, w.duct.size, w.wall_layer, f(w.point[0]), f(w.point[1]), f(w.point[2]), w.hole]
            for w in rep.walls]
    if rep.notes:
        secs["Avisos"] = [["Aviso"]] + [[n] for n in rep.notes]
    return _w(path, secs, f"{doc.Label} · interferencias y pasos de muro")


def element_guids(doc) -> dict:
    """GlobalId IFC (estables, los mismos que el IFC de RedAire) de cada tramo y equipo: (objeto, clave) → id."""
    from ..core import load_config
    from ..core.geom3d import plan
    from ..core.ifcguid import element_tokens, stable
    from .bim import doc_uid
    cfg = load_config(objects.CONFIG_PATH)
    uid = doc_uid(doc)
    terms = {o.Label: o.Name for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"}
    out = {}
    for n in doc.Objects:
        if objects.proxy_type(n) == "RedAire_Network" and n.Name in objects.RESULTS:
            net, res = objects.RESULTS[n.Name]
            try:
                toks = element_tokens(net, res, plan(net, res, cfg), terms)
            except Exception:
                continue
            for key, tok in toks.items():
                out[(n.Name, key)] = stable(uid, n.Name, tok)
        elif objects.proxy_type(n) in ("RedAire_Source", "RedAire_Recovery"):
            out[(n.Name, None)] = stable(uid, "equipo", n.Name)
    return out


def write_bcf(doc, rep, path=None, walls: bool = True) -> str:
    """Incidencias BCF 2.1 de los choques (y de los pasos de muro) con los GlobalId de los elementos."""
    import tempfile
    from ..core import bcf
    from .openbim import project_info
    if path is None:
        folder = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else tempfile.gettempdir()
        path = os.path.join(folder, f"{doc.Label}_incidencias.bcfzip")
    guids = element_guids(doc)
    info = project_info(doc)
    topics = []
    for k, c in enumerate(rep.clashes, 1):
        comps = [guids.get(c.a.ref) if c.a.ref else None, guids.get(c.b.ref) if c.b.ref else None]
        topics.append(bcf.Topic(f"Choque {k:02d}: {c.a.name} / {c.b.name}", c.point, c.text, "Clash", "Open",
                                ["RedAire", "Interferencia", c.b.kind], [g for g in comps if g]))
    if walls:
        for k, w in enumerate(rep.walls, 1):
            topics.append(bcf.Topic(f"Paso de muro {k:02d}: {w.duct.name} → hueco {w.hole}", w.point,
                                    f"El conducto {w.duct.name} ({w.duct.size}) cruza el muro de la capa {w.wall_layer}. "
                                    f"Hueco necesario {w.hole} (holgura {cl.WALL_CLEARANCE:.0f} mm por lado, criterio "
                                    "RedAire).", "Request", "Open", ["RedAire", "Paso de muro"],
                                    [g for g in [guids.get(w.duct.ref)] if g]))
    proj = (info.get("proyecto") or {}).get("nombre") or doc.Label
    return bcf.write(path, topics, proj, "RedAire")


@objects.undoable("Interferencias")
def dialog(doc):
    """Comprueba, marca y enseña la lista; clic en un choque lo selecciona y centra."""
    import FreeCADGui as Gui
    from .qt import QtWidgets
    rep = run(doc)
    csv = write_csv(doc, rep)
    d = QtWidgets.QDialog(Gui.getMainWindow())
    d.setWindowTitle("RedAire · Interferencias")
    lay = QtWidgets.QVBoxLayout(d)
    lay.addWidget(QtWidgets.QLabel(f"{len(rep.clashes)} choques y {len(rep.walls)} pasos de muro. CSV: {csv}"))
    lst = QtWidgets.QListWidget()
    marks = [o for o in doc.Objects if o.Label.startswith("Choque ")]
    for c in rep.clashes:
        lst.addItem(c.text)
    for w in rep.walls:
        lst.addItem(f"Paso de muro ({w.wall_layer}): {w.duct.name} {w.duct.size} → hueco {w.hole} en "
                    f"({w.point[0]:.0f}, {w.point[1]:.0f})")
    for n in rep.notes:
        lst.addItem(f"Aviso: {n}")

    def go(*_):
        i = lst.currentRow()
        if 0 <= i < len(marks):
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(doc.Name, marks[i].Name)
            Gui.SendMsgToActiveView("ViewSelection")
    lst.currentRowChanged.connect(go)
    lay.addWidget(lst)
    row = QtWidgets.QHBoxLayout()
    def to_bcf():
        out = write_bcf(doc, rep)
        lst.insertItem(0, f"BCF: {out}")
    for text, fn in (("Exportar BCF (openBIM)", to_bcf), ("Quitar marcas", lambda: (clear_marks(doc), doc.recompute())),
                     ("Cerrar", d.accept)):
        b = QtWidgets.QPushButton(text)
        b.clicked.connect(fn)
        row.addWidget(b)
    from .whatsthis import help_button
    row.insertWidget(0, help_button("RedAire_Clash", d))
    lay.addLayout(row)
    d.resize(720, 420)
    d.show()
    return rep
