# SPDX-License-Identifier: GPL-3.0-or-later
"""IFC inventados para las pruebas: un edificio de dos plantas y el mismo con otros orígenes. Sin pytest: también los usa
la prueba con FreeCAD real."""
import math

UTM = (440000.0, 4474000.0, 650.0)                           # m, inventadas


def make_ifc(path):
    """IFC4 en metros: dos plantas (−3,20 y 0,00) con un muro, un pilar, una viga y un espacio cada una."""
    import ifcopenshell
    import ifcopenshell.api as api
    import numpy as np
    f = ifcopenshell.file(schema="IFC4")
    proj = api.run("root.create_entity", f, ifc_class="IfcProject", name="Prueba")
    api.run("unit.assign_unit", f, units=[api.run("unit.add_si_unit", f, unit_type="LENGTHUNIT")])
    ctx = api.run("context.add_context", f, context_type="Model")
    body = api.run("context.add_context", f, context_type="Model", context_identifier="Body",
                   target_view="MODEL_VIEW", parent=ctx)
    site = api.run("root.create_entity", f, ifc_class="IfcSite", name="Sitio")
    bld = api.run("root.create_entity", f, ifc_class="IfcBuilding", name="Edificio")
    api.run("aggregate.assign_object", f, products=[site], relating_object=proj)
    api.run("aggregate.assign_object", f, products=[bld], relating_object=site)

    def mat(x, y, z):
        return np.array([[1, 0, 0, x], [0, 1, 0, y], [0, 0, 1, z], [0, 0, 0, 1.0]])

    for name, z in (("Sotano -1", -3.2), ("Planta baja", 0.0)):
        s = api.run("root.create_entity", f, ifc_class="IfcBuildingStorey", name=name)
        s.Elevation = z
        api.run("geometry.edit_object_placement", f, product=s, matrix=mat(0, 0, z))
        api.run("aggregate.assign_object", f, products=[s], relating_object=bld)

        def put(el, rep, x=0.0, y=0.0, dz=0.0, contain=True):
            api.run("geometry.assign_representation", f, product=el, representation=rep)
            api.run("geometry.edit_object_placement", f, product=el, matrix=mat(x, y, z + dz))
            if contain:
                api.run("spatial.assign_container", f, products=[el], relating_structure=s)
            else:
                api.run("aggregate.assign_object", f, products=[el], relating_object=s)

        w = api.run("root.create_entity", f, ifc_class="IfcWall", name="Muro")
        put(w, api.run("geometry.add_wall_representation", f, context=body, length=10, height=3, thickness=0.2))
        c = api.run("root.create_entity", f, ifc_class="IfcColumn", name="P1")
        prof = f.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=0.4, YDim=0.3)
        put(c, api.run("geometry.add_profile_representation", f, context=body, profile=prof, depth=3), 5, 3)
        b = api.run("root.create_entity", f, ifc_class="IfcBeam", name="V1")
        put(b, api.run("geometry.add_wall_representation", f, context=body, length=6, height=0.5, thickness=0.3),
            0, 5, 2.5)
        sp = api.run("root.create_entity", f, ifc_class="IfcSpace", name="L1")
        sp.LongName = "Cuarto de basuras"
        put(sp, api.run("geometry.add_wall_representation", f, context=body, length=4, height=2.8, thickness=3),
            1, 0.2, contain=False)
    f.write(str(path))
    return path


def variante(path, sitio=None, mapa=None, norte=None):
    """El edificio de make_ifc con otro origen. ``sitio``: (giro, E, N, H) del IfcSite en m; ``mapa``: IfcMapConversion."""
    import ifcopenshell
    make_ifc(path)
    f = ifcopenshell.open(str(path))
    if sitio:
        g, e, n, h = sitio
        a = math.radians(g)
        raices = [p for p in f.by_type("IfcLocalPlacement") if p.PlacementRelTo is None]
        pl = f.createIfcLocalPlacement(None, f.createIfcAxis2Placement3D(
            f.createIfcCartesianPoint((e, n, h)), None, f.createIfcDirection((math.cos(a), math.sin(a), 0.0))))
        for p in raices:
            p.PlacementRelTo = pl
        f.by_type("IfcSite")[0].ObjectPlacement = pl
    ctx = next(c for c in f.by_type("IfcGeometricRepresentationContext") if c.ContextType == "Model")
    if norte:
        ctx.TrueNorth = f.createIfcDirection(norte)
    if mapa:
        g, e, n, h = mapa
        crs = f.createIfcProjectedCRS(Name="EPSG:25830", MapUnit=f.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE"))
        f.createIfcMapConversion(ctx, crs, e, n, h, math.cos(math.radians(g)), math.sin(math.radians(g)), 1.0)
    f.write(str(path))
    return str(path)
