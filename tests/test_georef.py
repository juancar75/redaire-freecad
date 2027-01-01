# SPDX-License-Identifier: GPL-3.0-or-later
"""Coordenadas de los IFC: el mismo edificio exportado de maneras distintas (Revit con coordenadas compartidas, ArchiCAD
junto al origen, IfcMapConversion, IFC2X3…) tiene que caer en el mismo sitio, y el IFC que sale, sobre la arquitectura."""
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from redaire.core import georef as G                         # noqa: E402
from ifc_sinteticos import UTM, make_ifc, variante           # noqa: E402
from test_plantillas import gui                              # noqa: E402,F401

def casi(p, q, tol=0.5):
    return math.hypot(p[0] - q[0], p[1] - q[1]) < tol


# ------------------------------------------------------------------ cuentas
def test_pose_compone_e_invierte():
    a, b = G.Pose(30, 1e9, -2e9, 500), G.Pose(-100, 7, 8, 9)
    p = (1234.0, -987.0)
    assert casi(a.por(b).aplica(p), a.aplica(b.aplica(p)), 1e-3)
    assert casi(a.inversa().aplica(a.aplica(p)), p, 1e-3)
    assert a.por(a.inversa()).es_nula() and a.por(b).z == 509


def test_el_primero_va_junto_al_origen_y_sin_girar():
    m = G.Marco(sitio=G.Pose(26, 4e8, 4e9, 6e5))
    e = G.encaja(m, m.sitio.aplica((5000, 3000)))
    assert e.por == "primero" and casi(e.pose.aplica(m.sitio.aplica((5000, 3000))), (5000, 3000))
    # dibujado lejos del origen sin decirlo en el IfcSite: se centra, sin girar
    e = G.encaja(G.Marco(), (4e8, 4e9))
    assert math.hypot(*e.pose.aplica((4e8, 4e9))) < 1000 and e.pose.giro == 0


def test_no_casa():
    ref = G.Referencia(G.Marco(), G.Pose(), (0.0, 0.0), "Planta baja")
    e = G.encaja(G.Marco(), (9e6, 0.0), ref)
    assert e.por == "nada" and "no cuadra con Planta baja" in e.texto and "9.0 km" in e.texto


def test_marco_va_y_vuelve_a_json():
    import json
    m = G.Marco("X", "IFC4", "m", G.Pose(1, 2, 3, 4), G.Pose(5, 6, 7, 8), 0.9996, {"Name": "EPSG:25830"}, [0.5, 0.8])
    assert G.Marco.de_dict(json.loads(json.dumps(m.a_dict()))) == m


# ------------------------------------------------------------------ lectura
def test_lee_sitio_mapa_y_norte(tmp_path):
    pytest.importorskip("ifcopenshell")
    m = G.leer(variante(tmp_path / "a.ifc", (26, *UTM), None, (0.6, 0.8)))
    assert m.unidad == "m" and m.norte == [0.6, 0.8] and m.mapa is None
    assert m.sitio.giro == pytest.approx(26) and m.sitio.x == pytest.approx(440000e3)
    assert "coordenadas reales" in m.frase()
    m = G.leer(variante(tmp_path / "b.ifc", None, (26, *UTM)))
    assert m.sitio.es_nula() and m.mapa.y == pytest.approx(4474000e3) and m.mapa.giro == pytest.approx(26)
    assert m.crs == {"Name": "EPSG:25830"} and m.factor == pytest.approx(1.0)


def test_lee_los_conjuntos_de_ifc2x3(tmp_path):
    ifcopenshell = pytest.importorskip("ifcopenshell")
    f = ifcopenshell.file(schema="IFC2X3")
    mm = f.createIfcSIUnit(None, "LENGTHUNIT", "MILLI", "METRE")
    f.createIfcProject(ifcopenshell.guid.new(), None, "P", UnitsInContext=f.createIfcUnitAssignment([mm]))
    for n, d in (("ePSet_MapConversion", {"Eastings": 440000.0, "Northings": 4474000.0, "OrthogonalHeight": 650.0,
                                          "Scale": 0.001}), ("ePSet_ProjectedCRS", {"Name": "EPSG:25830", "MapUnit": "METRE"})):
        f.createIfcPropertySet(ifcopenshell.guid.new(), None, n, None, [
            f.createIfcPropertySingleValue(k, None, f.create_entity("IfcLabel" if isinstance(v, str) else "IfcReal", v))
            for k, v in d.items()])
    m = G.marco_de(f)
    assert m.unidad == "mm" and m.mapa.x == pytest.approx(440000e3) and m.crs == {"Name": "EPSG:25830"}
    assert not m.avisos and m.factor == pytest.approx(1.0)


# ------------------------------------------------------------------ escritura
def test_lo_exportado_cae_sobre_la_arquitectura(tmp_path):
    """Un IFC junto al origen, sin IfcSite (como sale de FreeCAD), llevado a las coordenadas del otro."""
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.util.placement as up
    arq = variante(tmp_path / "arq.ifc", (26, *UTM), (10, 1.0, 2.0, 3.0), (0.6, 0.8))
    f = ifcopenshell.open(str(make_ifc(tmp_path / "red.ifc")))
    sitio, proyecto, edificio = f.by_type("IfcSite")[0], f.by_type("IfcProject")[0], f.by_type("IfcBuilding")[0]
    for r in f.by_type("IfcRelAggregates"):
        if r.RelatingObject == sitio:
            f.remove(r)
    for r in f.by_type("IfcRelAggregates"):
        if r.RelatingObject == proyecto:
            r.RelatedObjects = [edificio]
    f.remove(sitio)
    m = G.leer(arq)
    G.escribe(f, {"pose": vars(m.sitio), "marco": m.a_dict()})
    f.write(str(tmp_path / "sale.ifc"))
    f, a = ifcopenshell.open(str(tmp_path / "sale.ifc")), ifcopenshell.open(arq)
    for cls in ("IfcColumn", "IfcBuildingStorey", "IfcBeam"):
        for x, y in zip(f.by_type(cls), a.by_type(cls)):
            assert up.get_local_placement(x.ObjectPlacement) == pytest.approx(up.get_local_placement(y.ObjectPlacement), abs=1e-5)
    s, = f.by_type("IfcSite")
    assert s.GlobalId == a.by_type("IfcSite")[0].GlobalId
    assert s.Decomposes[0].RelatingObject.is_a("IfcProject") and s.IsDecomposedBy[0].RelatedObjects[0].is_a("IfcBuilding")
    n = G.marco_de(f)
    assert n.mapa == m.mapa and n.norte == m.norte and n.crs == m.crs
    import ifcopenshell.validate
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f, log)
    assert not [x for x in log.statements if "Site" in str(x) or "MapConversion" in str(x) or "CRS" in str(x)]


# ------------------------------------------------------------------ en el documento (FreeCAD simulado)
def _centro_muro(floor):
    import redaire.gui.floors as fl
    from redaire.core import dxf
    d, _ = fl.read_plan(floor.ArchivoDXF, "auto", fl.plan_options(floor))
    pl = [dxf.place_point(p, **fl.placement_args(floor)) for p in d.layers["IFC pilares"][0]]
    return sum(p[0] for p in pl[:4]) / 4, sum(p[1] for p in pl[:4]) / 4


CASOS = {
    "revit_compartidas": dict(sitio=(26, *UTM)),
    "archicad_mapa": dict(mapa=(26, *UTM)),
    "junto_al_origen": dict(),
    "retranqueado": dict(sitio=(0, 9.0, 22.0, 0.0)),
}


@pytest.mark.parametrize("primero", CASOS)
@pytest.mark.parametrize("segundo", CASOS)
def test_cada_programa_cae_en_su_sitio(gui, tmp_path, primero, segundo):     # noqa: F811
    pytest.importorskip("ifcopenshell")
    import FreeCAD as App
    from redaire.gui import floors as fl
    doc = App.newDocument("coord")
    a = fl.make_floor(doc, "Sótano", -3200)
    b = fl.make_floor(doc, "Baja", 0)
    fl.load_plan(a, variante(tmp_path / "a.ifc", **CASOS[primero]), opts={"planta": "Sotano -1"})
    d = fl.load_plan(b, variante(tmp_path / "b.ifc", **CASOS[segundo]), opts={"planta": "Planta baja"})
    pa, pb = _centro_muro(a), _centro_muro(b)
    assert casi(pa, pb, 1.0), d.coordenadas
    assert math.hypot(*pa) < 1e5 and "Encajado con Sótano" in d.coordenadas
    assert not any("cotas" in w or "no cuadra" in w for w in d.warnings), d.warnings


def test_mover_el_plano_lleva_lo_del_ifc_y_la_exportacion_vuelve(gui, tmp_path):     # noqa: F811
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import FreeCAD as App
    from redaire.gui import coordenadas as C, floors as fl, zonas
    p = variante(tmp_path / "a.ifc", (26, *UTM))
    doc = App.newDocument("mueve")
    a, b = fl.make_floor(doc, "Sótano", -3200), fl.make_floor(doc, "Baja", 0)
    fl.load_plan(a, p, opts={"planta": "Sotano -1", "locales": True})
    fl.load_plan(b, p, opts={"planta": "Planta baja"})
    pilar = next(o for o in doc.Objects if getattr(o, "Tipo", "") == "pilar" and o.Planta == "Sótano")

    def medio(o):
        return sum(q.x for q in o.Puntos) / 4, sum(q.y for q in o.Puntos) / 4
    assert casi(medio(pilar), (5000, 3000), 1.0)                 # donde lo dibujó el arquitecto, no a 4 500 km
    datos, frase = C.de_exportacion(doc)
    q = G.Pose(**datos["pose"])
    col = ifcopenshell.open(p).by_type("IfcColumn")[0]
    import ifcopenshell.util.placement as up
    mundo = up.get_local_placement(col.ObjectPlacement) * 1000.0
    assert casi(q.aplica(medio(pilar)), (mundo[0][3], mundo[1][3]), 1.0) and "Ojo" not in frase
    assert q.z == pytest.approx(650000)
    # se giran y mueven los dos planos: los pilares y el local van con ellos, y al exportar todo sigue volviendo a su sitio
    sala = zonas.rooms(doc)[0].Puntos[0].x
    for f in (a, b):
        f.Giro += 40
        f.DesplazamientoX += 7000
        fl.reload(f)
    assert not casi(medio(pilar), (5000, 3000), 1000) and zonas.rooms(doc)[0].Puntos[0].x != sala
    assert casi(medio(pilar), _centro_muro(a), 1.0)
    datos, frase = C.de_exportacion(doc)
    assert casi(G.Pose(**datos["pose"]).aplica(medio(pilar)), (mundo[0][3], mundo[1][3]), 1.0) and "Ojo" not in frase
    # si solo se mueve una, se dice cuál
    b.DesplazamientoX += 300
    fl.reload(b)
    assert "Baja (300 mm)" in C.de_exportacion(doc)[1]


def test_avisa_de_cotas_y_de_archivo_que_cambia(gui, tmp_path):     # noqa: F811
    pytest.importorskip("ifcopenshell")
    import FreeCAD as App
    from redaire.gui import coordenadas as C, floors as fl
    doc = App.newDocument("cotas")
    a, b = fl.make_floor(doc, "Sótano", -3200), fl.make_floor(doc, "Baja", 150)
    p = variante(tmp_path / "a.ifc", (26, *UTM))
    assert C.de_exportacion(doc) == (None, "")
    fl.load_plan(a, p, opts={"planta": "Sotano -1"})
    d = fl.load_plan(b, p, opts={"planta": "Planta baja"})
    assert any("cotas" in w and "-150 mm" in w for w in d.warnings)
    era = _centro_muro(a)
    G._LEIDOS.clear()
    variante(tmp_path / "a.ifc")                                 # lo vuelven a mandar sin coordenadas compartidas
    d, _ = fl.reload(a)
    assert any("ha cambiado de coordenadas" in w for w in d.warnings)
    assert casi(_centro_muro(a), era, 1.0)
