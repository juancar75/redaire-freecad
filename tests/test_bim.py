# SPDX-License-Identifier: GPL-3.0-or-later
"""Elementos BIM (sin FreeCAD) y retoque del IFC con IfcOpenShell."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import load_config, solve  # noqa: E402
from redaire.core.bim import PSET, network_elements  # noqa: E402
from redaire.core.geom3d import plan  # noqa: E402
from redaire.core.io_json import load_network  # noqa: E402


def _demo():
    net = load_network(os.path.join(ROOT, "examples", "oficina.json"))
    net.settings.floor, net.settings.circuit_name = "Planta 1", "UTA-01"
    res = solve(net)
    return net, res, plan(net, res, load_config())


def test_elements_types_and_props():
    net, res, pl = _demo()
    els = network_elements(net, res, pl, net.settings)
    kinds = {e.ifc_type for e in els}
    assert kinds == {"Duct Segment", "Duct Fitting", "Air Terminal"}
    assert sum(e.ifc_type == "Air Terminal" for e in els) == 7
    regs = [r for r in res.registros if r.a]
    assert regs and sum(e.ifc_type == "Duct Fitting" for e in els) == len(pl.fittings) + len(regs)
    reg = [e for e in els if e.key[0] == "reg"]
    assert reg and all(e.predefined == "USERDEFINED" and e.category == "registro" for e in reg)
    assert reg[0].ifc_properties()["TipoUsuario"].endswith("ACCESSPANEL")
    seg = [e for e in els if e.key == ("seg", "T1")][0]
    p = seg.ifc_properties()
    assert p["Circuito"] == f"{PSET};;IfcLabel;;Impulsión · Planta 1 · UTA-01"
    assert p["TipoPredefinido"].endswith(";;RIGIDSEGMENT")
    assert p["Caudal_m3h"] == f"{PSET};;IfcReal;;2450"
    bends = [e for e in els if e.predefined == "BEND"]
    assert bends and all("K" in e.props for e in bends)


def _make_ifc(path):
    """IFC mínimo como el de FreeCAD: productos con el Pset RedAire_Calculo."""
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.api
    import ifcopenshell.api.root
    f = ifcopenshell.file(schema="IFC4")
    proj = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="P")
    ifcopenshell.api.run("unit.assign_unit", f)
    site = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcSite")
    bld = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcBuilding")
    ifcopenshell.api.run("aggregate.assign_object", f, relating_object=proj, products=[site])
    ifcopenshell.api.run("aggregate.assign_object", f, relating_object=site, products=[bld])
    items = [("IfcDuctSegment", "T1", "Impulsión · P1", "VENTILATION", "RIGIDSEGMENT"),
             ("IfcDuctFitting", "Codo N2", "Impulsión · P1", "VENTILATION", "BEND"),
             ("IfcAirTerminal", "R1", "Extracción", "EXHAUST", "GRILLE"),
             ("IfcAirToAirHeatRecovery", "Rec", "Impulsión · P1 | Extracción", None, "NOTDEFINED")]
    for cls, name, circ, enum, pre in items:
        e = ifcopenshell.api.run("root.create_entity", f, ifc_class=cls, name=name)
        ps = ifcopenshell.api.run("pset.add_pset", f, product=e, name=PSET)
        vals = {"Circuito": circ, "TipoPredefinido": pre}
        if enum:
            vals["SistemaIfc"] = enum
        ifcopenshell.api.run("pset.edit_pset", f, pset=ps, properties=vals)
    f.write(path)


def test_ifc_postprocess_systems_and_types(tmp_path):
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.validate
    from redaire.ifc_post import postprocess
    path = str(tmp_path / "red.ifc")
    _make_ifc(path)
    summary = postprocess(path)
    assert {k: summary[k] for k in ("sistemas", "tipos", "puertos", "conexiones")} == \
        {"sistemas": ["Impulsión · P1", "Extracción"], "tipos": 4, "puertos": 0, "conexiones": 0}
    f = ifcopenshell.open(path)
    systems = {s.Name: s for s in f.by_type("IfcDistributionSystem")}
    assert systems["Impulsión · P1"].PredefinedType == "VENTILATION"
    assert systems["Extracción"].PredefinedType == "EXHAUST"
    members = {r.RelatingGroup.Name: sorted(o.Name for o in r.RelatedObjects) for r in f.by_type("IfcRelAssignsToGroup")}
    assert members["Impulsión · P1"] == ["Codo N2", "Rec", "T1"] and members["Extracción"] == ["R1", "Rec"]
    assert f.by_type("IfcDuctFitting")[0].PredefinedType == "BEND"
    assert len(f.by_type("IfcRelServicesBuildings")) == 2
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f, log)
    assert not [m for m in log.statements if m.get("level") == "error"], log.statements[:3]


def test_ifc_ports_and_connections(tmp_path):
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.api
    import ifcopenshell.validate
    from redaire.ifc_post import postprocess
    f = ifcopenshell.file(schema="IFC4")
    ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="P")
    ifcopenshell.api.run("unit.assign_unit", f)
    rows = [("IfcDuctSegment", "T1", "x:seg:T1", "a,SINK,0,0,0;b,SOURCE,1000,0,0", "b>x:fit:0#a"),
            ("IfcDuctFitting", "Codo", "x:fit:0", "a,SINK,1000,0,0;b,SOURCE,1200,200,0", "a>x:seg:T1#b;b>x:seg:T2#a"),
            ("IfcDuctSegment", "T2", "x:seg:T2", "a,SINK,1200,200,0;b,SOURCE,1200,2000,0", "a>x:fit:0#b")]
    for cls, name, pid, ports, conns in rows:
        e = ifcopenshell.api.run("root.create_entity", f, ifc_class=cls, name=name)
        ps = ifcopenshell.api.run("pset.add_pset", f, product=e, name=PSET)
        ifcopenshell.api.run("pset.edit_pset", f, pset=ps, properties={
            "Circuito": "Impulsión", "SistemaIfc": "VENTILATION", "IdRedAire": pid, "Puertos": ports,
            "Conexiones": conns, "TipoPredefinido": "NOTDEFINED"})
    path = str(tmp_path / "p.ifc")
    f.write(path)
    info = postprocess(path)
    assert info["puertos"] == 6 and info["conexiones"] == 2       # conexión declarada en los dos lados: una sola
    g = ifcopenshell.open(path)
    rels = g.by_type("IfcRelConnectsPorts")
    names = sorted(sorted((r.RelatingPort.Name, r.RelatedPort.Name)) for r in rels)
    assert names == [["a", "b"], ["a", "b"]]
    nests = {r.RelatingObject.Name: len(r.RelatedObjects) for r in g.by_type("IfcRelNests")}
    assert nests == {"T1": 2, "Codo": 2, "T2": 2}
    port = [p for p in g.by_type("IfcDistributionPort") if p.Name == "b"][0]
    assert port.SystemType == "VENTILATION" and port.PredefinedType == "DUCT"
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(g, log)
    assert not [m for m in log.statements if m.get("level") == "error"], log.statements[:3]


def _full_ifc(path, floor="Planta 1"):
    """IFC sintético con los datos que escribe RedAire: tramo, codo, terminal, compuerta, puertos."""
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.api
    f = ifcopenshell.file(schema="IFC4")
    proj = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="P")
    ifcopenshell.api.run("unit.assign_unit", f)
    site = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcSite")
    bld = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcBuilding", name="Edificio")
    ifcopenshell.api.run("aggregate.assign_object", f, relating_object=proj, products=[site])
    ifcopenshell.api.run("aggregate.assign_object", f, relating_object=site, products=[bld])
    common = {"Circuito": "Impulsión · P1", "SistemaIfc": "VENTILATION", "Planta": floor, "TipoRed": "Impulsión"}
    rows = [
        ("IfcDuctSegment", "T1 Ø250", {"IdRedAire": "x:seg:T1", "TipoPredefinido": "RIGIDSEGMENT",
                                        "Seccion": "Ø250", "Caudal_m3h": 600.0, "Velocidad_ms": 3.4,
                                        "Friccion_Pa_m": 0.6, "DP_friccion_Pa": 1.8,
                                        "DP_tramo_Pa": 1.8, "DP_acumulada_Pa": 1.8, "Material": "galvanizado", "Longitud_m": 3.0,
                                        "Puertos": "a,SINK,0,0,0;b,SOURCE,2900,0,0", "Conexiones": "b>x:fit:0#a"}),
        ("IfcDamper", "Cortafuegos N2", {"IdRedAire": "x:fit:0", "TipoPredefinido": "FIREDAMPER",
                                          "Tipo": "compuerta cortafuegos", "Seccion": "Ø250", "DP_Pa": 25.0,
                                          "Puertos": "a,SINK,2900,0,0;b,SOURCE,3100,0,0",
                                          "Conexiones": "a>x:seg:T1#b;b>x:seg:T2#a"}),
        ("IfcDuctSegment", "T2 Ø250", {"IdRedAire": "x:seg:T2", "TipoPredefinido": "RIGIDSEGMENT",
                                        "Seccion": "Ø250", "Caudal_m3h": 600.0, "Velocidad_ms": 3.4,
                                        "Friccion_Pa_m": 0.6, "DP_friccion_Pa": 1.8,
                                        "DP_tramo_Pa": 1.8, "DP_acumulada_Pa": 1.8, "Material": "galvanizado", "Longitud_m": 2.9,
                                        "Puertos": "a,SINK,3100,0,0;b,SOURCE,6000,0,0", "Conexiones": "b>x:term:R1#a"}),
        ("IfcAirTerminal", "R1 KOOLAIR 21-SVC", {"IdRedAire": "x:term:R1", "TipoPredefinido": "GRILLE",
                                                  "Caudal_m3h": 600.0, "DP_terminal_Pa": 29.3,
                                                  "Modelo": "KOOLAIR 21-SVC", "Medida": "425x75",
                                                  "Puertos": "a,SINK,6000,0,0", "Conexiones": "a>x:seg:T2#b"}),
    ]
    for cls, name, vals in rows:
        e = ifcopenshell.api.run("root.create_entity", f, ifc_class=cls, name=name)
        ifcopenshell.api.run("spatial.assign_container", f, relating_structure=bld, products=[e])
        ps = ifcopenshell.api.run("pset.add_pset", f, product=e, name=PSET)
        ifcopenshell.api.run("pset.edit_pset", f, pset=ps, properties={**common, **vals})
    f.write(path)


def test_ifc_storeys_standard_data_and_aux_props(tmp_path):
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.util.element as ue
    import ifcopenshell.validate
    from redaire.ifc_post import postprocess
    path = str(tmp_path / "full.ifc")
    _full_ifc(path)
    info = postprocess(path)
    assert info["plantas"] == ["Planta 1"] and info["conexiones"] == 3
    g = ifcopenshell.open(path)
    st = g.by_type("IfcBuildingStorey")
    assert [s.Name for s in st] == ["Planta 1"]
    assert all(ue.get_container(e) == st[0] for e in g.by_type("IfcElement"))
    seg = [e for e in g.by_type("IfcDuctSegment") if e.Name.startswith("T1")][0]
    q = ue.get_psets(seg)["Qto_DuctSegmentBaseQuantities"]
    import ifcopenshell.util.unit
    k = ifcopenshell.util.unit.calculate_unit_scale(g)        # unidad del fichero -> m
    assert q["Length"] * k == pytest.approx(3.0)
    assert q["GrossCrossSectionArea"] * k * k == pytest.approx(0.0490874, rel=1e-4)
    term = g.by_type("IfcAirTerminal")[0]
    ps = ue.get_psets(term)
    assert ps["Pset_AirTerminalOccurrence"]["AirFlowRate"] == pytest.approx(600 / 3600)
    assert ps["Pset_AirTerminalOccurrence"]["AirflowType"] == ["SUPPLYAIR"]
    assert ps["Pset_ManufacturerTypeInformation"] == {"Manufacturer": "KOOLAIR", "ModelLabel": "21-SVC 425x75",
                                                      "id": ps["Pset_ManufacturerTypeInformation"]["id"]}
    assert "Puertos" not in ps[PSET] and "Conexiones" not in ps[PSET] and ps[PSET]["IdRedAire"] == "x:term:R1"
    assert g.by_type("IfcDamper")[0].PredefinedType == "FIREDAMPER"
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(g, log)
    assert not [m for m in log.statements if m.get("level") == "error"], log.statements[:3]


def test_ids_passes_and_catches_missing_floor(tmp_path):
    ifcopenshell = pytest.importorskip("ifcopenshell")
    ids_mod = pytest.importorskip("ifctester.ids")
    from redaire.ifc_post import postprocess
    ids_path = os.path.join(ROOT, "docs", "ids", "redaire.ids")
    ok = str(tmp_path / "ok.ifc")
    _full_ifc(ok)
    postprocess(ok, context={"circuitos": [{"circuito": "Impulsión · P1", "red": "x", "props": {
        "Caudal_total_m3h": ("IfcReal", 600.0), "DP_critico_Pa": ("IfcReal", None)}}]})      # PENDIENTE: vale
    spec = ids_mod.open(ids_path, validate=True)
    spec.validate(ifcopenshell.open(ok))
    assert all(s.status is not False for s in spec.specifications), \
        [s.name for s in spec.specifications if s.status is False]
    bad = str(tmp_path / "sin_planta.ifc")
    _full_ifc(bad, floor="-")
    postprocess(bad)
    spec = ids_mod.open(ids_path)
    spec.validate(ifcopenshell.open(bad))
    failed = {s.name for s in spec.specifications if s.status is False}
    assert "Tramos de conducto" in failed and "Compuertas" in failed
    assert "Circuitos" in failed                                  # sin los totales del circuito


def test_color_categories():
    from redaire.core.colors import DEFAULT_COLORS, ifc_category, palette, terminal_category
    assert terminal_category("difusor", "KOOLAIR DF-RO") == "difusor"
    assert terminal_category("rejilla", "KOOLAIR 21-SVC") == "rejilla"
    assert terminal_category("rejilla", "KOOLAIR 20-SH") == "rejilla"
    assert terminal_category("toma exterior", "KOOLAIR 210-TA") == "toma"
    assert terminal_category("difusor", "manual") == "difusor"
    assert ifc_category("IfcDamper") == "compuerta" and ifc_category("IfcDuctFitting") == "conducto"
    assert ifc_category("IfcAirTerminal", "DIFFUSER") == "difusor"
    assert palette({"colores": {"difusor": [1, 0, 0]}})["difusor"] == (1.0, 0.0, 0.0)
    assert palette()["rejilla"] == DEFAULT_COLORS["rejilla"] != DEFAULT_COLORS["difusor"]
    net, res, pl = _demo()
    els = network_elements(net, res, pl, net.settings)
    assert {e.category for e in els if e.ifc_type == "Air Terminal"} == {"difusor"}
    assert {e.category for e in els if e.ifc_type != "Air Terminal"} == {"conducto", "registro"}


def test_ifc_covering_linked_to_duct(tmp_path):
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.api
    import ifcopenshell.validate
    from redaire.ifc_post import postprocess
    f = ifcopenshell.file(schema="IFC4")
    ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="P")
    ifcopenshell.api.run("unit.assign_unit", f)
    rows = [("IfcDuctSegment", "T1", {"Tramo": "T1", "TipoPredefinido": "RIGIDSEGMENT"}),
            ("IfcCovering", "Aislamiento T1", {"Cubre": "T1", "TipoPredefinido": "INSULATION",
                                               "Superficie_m2": 3.2, "Espesor_aislamiento_mm": 30.0})]
    for cls, name, vals in rows:
        e = ifcopenshell.api.run("root.create_entity", f, ifc_class=cls, name=name)
        ps = ifcopenshell.api.run("pset.add_pset", f, product=e, name=PSET)
        ifcopenshell.api.run("pset.edit_pset", f, pset=ps, properties={"Circuito": "Impulsión",
                                                                       "SistemaIfc": "VENTILATION", **vals})
    path = str(tmp_path / "c.ifc")
    f.write(path)
    assert postprocess(path)["aislamientos"] == 1
    g = ifcopenshell.open(path)
    r = g.by_type("IfcRelCoversBldgElements")[0]
    assert r.RelatingBuildingElement.Name == "T1" and r.RelatedCoverings[0].Name == "Aislamiento T1"
    assert g.by_type("IfcCovering")[0].PredefinedType == "INSULATION"
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(g, log)
    assert not [m for m in log.statements if m.get("level") == "error"], log.statements[:3]


def test_ifc_equipment_pipe_and_cable_ports(tmp_path):
    """Puertos de agua, condensados y eléctrica de un equipo: PIPE/CABLE con su sistema."""
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.api
    from redaire.ifc_post import postprocess
    f = ifcopenshell.file(schema="IFC4")
    ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="P")
    ifcopenshell.api.run("unit.assign_unit", f)
    e = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcFan", name="FC-1")
    ps = ifcopenshell.api.run("pset.add_pset", f, product=e, name=PSET)
    ifcopenshell.api.run("pset.edit_pset", f, pset=ps, properties={
        "Circuito": "Impulsión", "SistemaIfc": "VENTILATION", "IdRedAire": "x:fan", "TipoPredefinido": "NOTDEFINED",
        "Puertos": "b,SOURCE,0,0,0;agua_ida,SINK,0,300,2750,PIPE,CHILLEDWATER;"
                   "condensados,SOURCE,100,300,2660,PIPE,DRAINAGE;electrica,SINK,0,-300,2800,CABLE,ELECTRICAL",
        "Conexiones": "-"})
    path = str(tmp_path / "e.ifc")
    f.write(path)
    assert postprocess(path)["puertos"] == 4
    g = ifcopenshell.open(path)
    got = {p.Name: (p.PredefinedType, p.SystemType, p.FlowDirection) for p in g.by_type("IfcDistributionPort")}
    assert got == {"b": ("DUCT", "VENTILATION", "SOURCE"), "agua_ida": ("PIPE", "CHILLEDWATER", "SINK"),
                   "condensados": ("PIPE", "DRAINAGE", "SOURCE"), "electrica": ("CABLE", "ELECTRICAL", "SINK")}


def test_openbim_globalid_estables_y_plantas(tmp_path):
    """GlobalId estables (elemento, sistema, planta), Tag, plantas con cota y nombres/GUID de la arquitectura."""
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.api
    import ifcopenshell.validate
    from redaire.core.ifcguid import stable
    from redaire.ifc_post import postprocess

    def make(path):
        f = ifcopenshell.file(schema="IFC4")
        proj = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="P")
        ifcopenshell.api.run("unit.assign_unit", f)
        site = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcSite")
        bld = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcBuilding")
        ifcopenshell.api.run("aggregate.assign_object", f, relating_object=proj, products=[site])
        ifcopenshell.api.run("aggregate.assign_object", f, relating_object=site, products=[bld])
        e = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcAirTerminal", name="R-01")
        ps = ifcopenshell.api.run("pset.add_pset", f, product=e, name="RedAire_Calculo")
        ifcopenshell.api.run("pset.edit_pset", f, pset=ps, properties={
            "Circuito": "Impulsión", "SistemaIfc": "VENTILATION", "Planta": "Planta 1",
            "GuidRedAire": stable("doc", "red", "term:Terminal001")})
        f.write(path)
    arch_storey = ifcopenshell.guid.new()
    arch_bld = ifcopenshell.guid.new()
    ctx = {"doc": "doc", "plantas": {"Planta 1": {"cota": 3500.0, "guid": arch_storey}},
           "edificio": {"nombre": "Edificio A", "guid": arch_bld}, "proyecto": {"nombre": "Obra 24 vv"}}
    got = []
    for k in range(2):                              # dos exportaciones: los mismos GlobalId
        path = str(tmp_path / f"v{k}.ifc")
        make(path)
        info = postprocess(path, context=ctx)
        assert info["globalid_estables"] == 1
        f = ifcopenshell.open(path)
        t = f.by_type("IfcAirTerminal")[0]
        st = f.by_type("IfcBuildingStorey")[0]
        sy = f.by_type("IfcDistributionSystem")[0]
        got.append((t.GlobalId, st.GlobalId, sy.GlobalId))
        assert t.Tag == "R-01" and st.GlobalId == arch_storey
        assert abs(st.Elevation - 3500.0) < 1e-6 and f.by_type("IfcBuilding")[0].Name == "Edificio A"
        assert f.by_type("IfcBuilding")[0].GlobalId == arch_bld and f.by_type("IfcProject")[0].Name == "Obra 24 vv"
        logger = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(f, logger)
        assert not [s for s in logger.statements if "GlobalId" in str(s.get("message", ""))]
    assert got[0] == got[1] and got[0][0] == stable("doc", "red", "term:Terminal001")


def test_garaje_zona_estructura_y_plano():
    from redaire.core import plan_extras as px
    from redaire.core.bim import garage_element
    z = garage_element("zona", "Zona garaje S1", {"Area_m2": 1200.0})
    assert z.ifc_type == "Space" and z.props["Area_m2"] == ("IfcReal", 1200.0)
    assert garage_element("pilar", "P1", {}).ifc_type == "Column"
    ex = [px.Extra("detector", 1600, px.symbol("detector", (0, 0)), at=(0, 0), mark="D-01", data="CO+NO2"),
          px.Extra("detector", 1600, px.symbol("detector", (5, 0)), at=(5, 0), mark="D-02", data="CO+NO2"),
          px.Extra("zona", 5, [[(0, 0), (1, 0), (1, 1)]])]
    (title, head, rows), = px.legend(ex)
    assert ["D-01, D-02", "Detector (CO+NO2)", "2"] in rows
    assert len(px.by_floor(ex, [("S1", 0), ("PB", 3000)])["S1"]) == 3


def test_ifc_planta_ya_existente_no_cuelga_dos_veces(tmp_path):
    """Si los elementos ya están en la planta de su propiedad «Planta», no se cuelgan otra vez (IFC válido)."""
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.api
    import ifcopenshell.validate
    from redaire.ifc_post import postprocess
    path = str(tmp_path / "planta.ifc")
    _full_ifc(path)
    f = ifcopenshell.open(path)
    bld = f.by_type("IfcBuilding")[0]
    st = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcBuildingStorey", name="Planta 1")
    ifcopenshell.api.run("aggregate.assign_object", f, relating_object=bld, products=[st])
    ifcopenshell.api.run("spatial.assign_container", f, relating_structure=st, products=f.by_type("IfcElement"))
    f.write(path)
    postprocess(path)
    g = ifcopenshell.open(path)
    assert all(len(e.ContainedInStructure) == 1 for e in g.by_type("IfcElement"))
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(g, log)
    assert not [m for m in log.statements if m.get("level") == "error"], log.statements[:2]
