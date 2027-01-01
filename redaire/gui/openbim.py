# SPDX-License-Identifier: GPL-3.0-or-later
"""Coordinación openBIM con el modelo de arquitectura.

- **Plantas desde el IFC de arquitectura**: lee proyecto, emplazamiento, edificio y plantas
  (IfcBuildingStorey: nombre, cota y GlobalId) y crea o actualiza las plantas de RedAire con esos nombres y
  cotas. Al exportar, el IFC de RedAire usa los mismos nombres y GlobalId de plantas, edificio, emplazamiento
  y proyecto, y sus mismas coordenadas (gui/coordenadas.py): los visores y el coordinador federan los dos modelos sin duplicar plantas.
- **Contexto de exportación** para ifc_post.postprocess: identificador del documento (GlobalId estables) y
  plantas con su cota.

Los datos de la arquitectura se guardan en el documento (objeto oculto «RedAire_Proyecto»).
"""
from __future__ import annotations

import json

import FreeCAD as App

from . import objects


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

PROJ_OBJ = "RedAire_Proyecto"


def _store(doc, create=False):
    o = doc.getObject(PROJ_OBJ) if doc else None
    if o is None and create:
        o = doc.addObject("App::FeaturePython", PROJ_OBJ)
        o.addProperty("App::PropertyString", "DatosIFC", "RedAire",
                      "Proyecto, emplazamiento, edificio y fichero del IFC de arquitectura (JSON)")
        o.Label = "Proyecto RedAire (openBIM)"
        try:
            o.ViewObject.ShowInTree = False
        except Exception:
            pass
    return o


def project_info(doc) -> dict:
    o = _store(doc)
    try:
        return json.loads(o.DatosIFC) if o is not None and o.DatosIFC else {}
    except ValueError:
        return {}


@objects.undoable("Modelo BIM")
def set_project_info(doc, info: dict) -> None:
    _store(doc, create=True).DatosIFC = json.dumps(info, ensure_ascii=False)


def read_architecture(path: str) -> dict:
    """{"proyecto", "emplazamiento", "edificio": {"nombre", "guid"}, "plantas": [(nombre, cota mm, guid)]}
    del IFC de arquitectura (cota: Elevation o, si falta, la z de su colocación)."""
    import ifcopenshell
    import ifcopenshell.util.placement
    import ifcopenshell.util.unit
    f = ifcopenshell.open(path)
    to_mm = ifcopenshell.util.unit.calculate_unit_scale(f) * 1000.0
    out = {"fichero": path}
    for cls, key in (("IfcProject", "proyecto"), ("IfcSite", "emplazamiento"), ("IfcBuilding", "edificio")):
        ents = f.by_type(cls)
        if ents:
            out[key] = {"nombre": ents[0].Name or "", "guid": ents[0].GlobalId}
    storeys = []
    for s in f.by_type("IfcBuildingStorey"):
        z = s.Elevation
        if z is None and s.ObjectPlacement is not None:
            try:
                z = ifcopenshell.util.placement.get_local_placement(s.ObjectPlacement)[2][3]
            except Exception:
                z = None
        storeys.append((s.Name or s.LongName or s.GlobalId, None if z is None else float(z) * to_mm, s.GlobalId))
    out["plantas"] = sorted(storeys, key=lambda t: (t[1] is None, t[1] or 0.0))
    return out


@objects.undoable("Plantas del IFC")
def import_storeys(doc, path: str) -> dict:
    """Crea o actualiza las plantas de RedAire con las del IFC de arquitectura. Devuelve {creadas, actualizadas}."""
    from . import floors as fl
    data = read_architecture(path)
    have = {f.Label: f for f in fl.floors(doc)}
    made, upd = [], []
    for name, cota, guid in data["plantas"]:
        f = have.get(name)
        if f is None:
            f = fl.make_floor(doc, name, cota or 0.0)
            made.append(name)
        else:
            if cota is not None:
                f.Cota = cota
            upd.append(name)
        if not hasattr(f, "IfcGuidPlanta"):
            f.addProperty("App::PropertyString", "IfcGuidPlanta", "openBIM",
                          "GlobalId de esta planta en el IFC de arquitectura (el IFC de RedAire usa el mismo)")
        f.IfcGuidPlanta = guid
    info = {k: data[k] for k in ("proyecto", "emplazamiento", "edificio", "fichero") if k in data}
    set_project_info(doc, info)
    doc.recompute()
    return {"creadas": made, "actualizadas": upd, "proyecto": info}


def export_context(doc) -> dict:
    """Contexto para ifc_post.postprocess: GlobalId estables, plantas con cota y datos de la arquitectura."""
    from . import floors as fl
    from .bim import doc_uid
    ctx = {"doc": doc_uid(doc),
           "plantas": {f.Label: {"cota": float(f.Cota), "guid": getattr(f, "IfcGuidPlanta", "") or None}
                       for f in fl.floors(doc)}}
    ctx.update({k: v for k, v in project_info(doc).items() if k in ("proyecto", "emplazamiento", "edificio")})
    from . import coordenadas
    datos, frase = coordenadas.de_exportacion(doc)
    ctx["coordenadas"], ctx["frase_coordenadas"] = datos, frase
    return ctx


def dialog(doc):
    """Elegir el IFC de arquitectura e importar sus plantas."""
    import FreeCADGui as Gui
    from .qt import QtWidgets
    path, _ = QtWidgets.QFileDialog.getOpenFileName(Gui.getMainWindow(), "IFC de arquitectura", "",
                                                    "IFC (*.ifc)")
    if not path:
        return None
    try:
        out = import_storeys(doc, path)
    except Exception as e:
        _wt_message(Gui.getMainWindow(), "RedAire · openBIM", f"No se pudo leer el IFC: {e}", "RedAire_Floors", warning=True)
        return None
    p = out["proyecto"]
    _wt_message(
        Gui.getMainWindow(), "RedAire · openBIM",
        f"Proyecto: {p.get('proyecto', {}).get('nombre', '—')} · Edificio: {p.get('edificio', {}).get('nombre', '—')}\n"
        f"Plantas nuevas: {', '.join(out['creadas']) or 'ninguna'}\n"
        f"Plantas actualizadas: {', '.join(out['actualizadas']) or 'ninguna'}\n\n"
        "El IFC de RedAire usará los mismos nombres y GlobalId de plantas, edificio y proyecto.", "RedAire_Floors")
    App.Console.PrintMessage(f"RedAire: plantas del IFC de arquitectura {path}\n")
    return out
