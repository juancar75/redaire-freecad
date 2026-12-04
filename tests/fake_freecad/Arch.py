"""Sustituto mínimo de Arch (banco BIM) para los tests de la GUI."""
import FreeCAD


def makeComponent(baseobj=None, name=None, delete=False):
    doc = FreeCAD.ActiveDocument if baseobj is None else baseobj.Document
    o = doc.addObject("Part::FeaturePython", name or "Component")
    o.addProperty("App::PropertyString", "IfcType")
    o.addProperty("App::PropertyString", "IfcProperties")
    o.Base = baseobj
    o.OutList = [baseobj] if baseobj else []
    o.Shape = getattr(baseobj, "Shape", None)
    return o
