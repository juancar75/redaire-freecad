# SPDX-License-Identifier: GPL-3.0-or-later
"""Clasificación GuBIMClass v1.2 de los elementos del IFC (core/gubimclass.py, ifc_post._classify)."""
import pytest

from redaire.core import gubimclass as gbc


def test_codigos_de_la_tabla():
    """Cada código que usa RedAire tiene su título de la tabla oficial, y el sistema decide el del conducto."""
    ext = {"TipoRed": "Extracción"}
    assert gbc.code("IfcDuctSegment", "RIGIDSEGMENT", ext) == "50.30.40.20"
    assert gbc.code("IfcDuctFitting", "BEND", ext, smoke=True) == "50.30.40.50"
    assert gbc.code("IfcDuctSegment", None, {"TipoRed": "Impulsión"}) == "50.30.40.30"
    assert gbc.code("IfcDuctSegment", None, {"TipoRed": "Retorno"}) == "50.30.40.40"
    assert gbc.code("IfcDuctSegment", None, {"TipoRed": "Admisión"}, smoke=True) == "50.30.40.10"
    assert gbc.code("IfcAirTerminal", "DIFFUSER", {}) == "50.30.50.20"
    assert gbc.code("IfcAirTerminal", "LOUVRE", {}) == "50.30.50.50"
    assert gbc.code("IfcFan", "TUBEAXIAL", {}) == "50.30.10.80"
    assert gbc.code("IfcSensor", "GASSENSOR", {}) == "50.40.50.20"
    assert gbc.code("IfcElectricDistributionBoard", "SWITCHBOARD",
                    {"Descripcion": "Cuadro de bomberos (extracción de humos)"}) == "50.50.30.20"
    assert gbc.code("IfcElectricDistributionBoard", "SWITCHBOARD", {}) == "50.60.20.20"
    assert gbc.code("IfcSpace", "INTERNAL", {}) is None            # GuBIMClass no clasifica espacios
    used = {gbc.code(c, p, {"TipoRed": r}, s) for c, p in (("IfcDuctSegment", None), ("IfcAirTerminal", "GRILLE"),
                                                           ("IfcController", None), ("IfcAlarm", "SIREN"),
                                                           ("IfcBeam", None), ("IfcColumn", None))
            for r in gbc.DUCTS for s in (False, True)}
    assert used <= set(gbc.TITLES)


def test_ventilador_de_humos():
    assert gbc.is_smoke_fan({"ClaseHumos": "300ºC/2h"})
    assert not gbc.is_smoke_fan({"ClaseHumos": "-"}) and not gbc.is_smoke_fan({})


def test_ifc_clasificado():
    """ifc_post escribe IfcClassification GuBIMClass 1.2 y asocia cada elemento a su referencia; los conductos de un
    circuito con ventilador de humos van a «Extracción de humos»."""
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.api
    from redaire.ifc_post import PSET, _classify
    f = ifcopenshell.file(schema="IFC4")
    ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="P")

    def el(cls, **props):
        e = ifcopenshell.api.run("root.create_entity", f, ifc_class=cls)
        ps = ifcopenshell.api.run("pset.add_pset", f, product=e, name=PSET)
        ifcopenshell.api.run("pset.edit_pset", f, pset=ps, properties=props)
        return e
    fan = el("IfcFan", Circuito="Extracción · R1", ClaseHumos="300ºC/2h")
    duct = el("IfcDuctSegment", Circuito="Extracción · R1", TipoRed="Extracción")
    other = el("IfcDuctSegment", Circuito="Extracción · R2", TipoRed="Extracción")
    assert _classify(f, None) == 3
    refs = {o: r.RelatingClassification for r in f.by_type("IfcRelAssociatesClassification")
            for o in r.RelatedObjects}
    assert refs[fan].Identification == "50.30.10.80"
    assert refs[duct].Identification == "50.30.40.50" and refs[other].Identification == "50.30.40.20"
    cls = refs[fan].ReferencedSource
    assert (cls.Name, cls.Edition, cls.Source) == ("GuBIMClass", "1.2", "GuBIMCat")
