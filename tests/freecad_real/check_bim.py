# SPDX-License-Identifier: GPL-3.0-or-later
"""Prueba con FreeCAD REAL (CI): objetos RedAire reales, modelo BIM y exportación IFC.

1. Ejemplo oficina con los objetos paramétricos de verdad (recompute de FreeCAD).
2. Cuatro circuitos + recuperador + ventilador de catálogo.
3. Genera el BIM, exporta IFC, lo relee con IfcOpenShell y comprueba clases, tipos
   predefinidos, Psets, sistemas por circuito y validez del esquema.
"""
import faulthandler
import os
import sys
import traceback

faulthandler.enable(all_threads=False)        # pila de Python si algo revienta en C (IfcOpenShell)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "artefactos")
os.makedirs(OUT, exist_ok=True)
FAIL = []
LOG = []


def check(cond, msg):
    """Apunta un fallo sin parar."""
    LOG.append(("OK " if cond else "FALLO ") + msg)
    if not cond:
        FAIL.append(msg)


def run():
    """Casos."""
    import FreeCAD as App
    import Part
    import ifcopenshell
    import ifcopenshell.validate
    from redaire.gui import bim, commands, objects
    from redaire.gui.demo import build_demo

    # 1) ejemplo oficina
    doc = build_demo()
    net = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Network"][0]
    check(net.Estado.startswith("CÁLCULO"), f"oficina calculada: {net.Estado}")
    check(abs(net.PresionCritica - 48.3) < 0.1, f"oficina ΔP crítica {net.PresionCritica:.1f} Pa")
    net.Planta, net.Circuito = "Planta 1", "UTA-01"
    doc.recompute()
    bim.make_bim(doc)
    path = os.path.join(OUT, "oficina.ifc")
    ex = bim.export_ifc(doc, path)
    f = ifcopenshell.open(path)
    n = {c: len(f.by_type(c)) for c in ("IfcDuctSegment", "IfcDuctFitting", "IfcAirTerminal", "IfcFan", "IfcDistributionSystem")}
    LOG.append(f"oficina IFC: {n} {ex}")
    check(n["IfcAirTerminal"] == 7 and n["IfcFan"] == 1 and n["IfcDuctSegment"] >= 11, "oficina: clases IFC")
    check(n["IfcDistributionSystem"] == 1, "oficina: un sistema")
    import ifcopenshell.util.element as ue1            # los datos del cálculo llegan al IFC de FreeCAD y cuadran
    res1 = objects.RESULTS[net.Name][1]
    calc = {p["Tramo"]: p for p in (ue1.get_psets(e)["RedAire_Calculo"] for e in f.by_type("IfcDuctSegment"))}
    check(all(abs(p["DP_tramo_Pa"] - res1.segments[s].dp_total) < 0.01 and
              abs(p["DP_acumulada_Pa"] - res1.segments[s].dp_cum) < 0.01 for s, p in calc.items()),
          "oficina: ΔP de cada tramo en el IFC = cálculo")
    tot = ue1.get_psets(f.by_type("IfcDistributionSystem")[0]).get("RedAire_Circuito", {})
    check(abs(tot.get("DP_critico_Pa", 0) - 48.33) < 0.01 and tot.get("Caudal_total_m3h") == 2450,
          f"oficina: totales del circuito en el IFC ({tot.get('Caudal_total_m3h')} m³/h, {tot.get('DP_critico_Pa')} Pa)")
    check(all("RedAire_Circuito" in ue1.get_psets(e) for e in f.by_type("IfcElement")),
          "oficina: totales del circuito en cada elemento")
    fan = ue1.get_psets(f.by_type("IfcFan")[0])
    check(abs(fan["Pset_FanTypeCommon"]["NominalAirFlowRate"] * 3600 - 2450) < 0.1, "oficina: caudal estándar del ventilador")
    bends = [e for e in f.by_type("IfcDuctFitting") if e.PredefinedType == "BEND"]
    check(len(bends) >= 1, "oficina: codos con PredefinedType BEND")
    check(all(e.PredefinedType == "RIGIDSEGMENT" for e in f.by_type("IfcDuctSegment")), "tramos RIGIDSEGMENT")
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f, log)
    errs = [m for m in log.statements if m.get("level") == "error"]
    check(not errs, f"oficina: IFC válido ({len(errs)} errores) {errs[:2]}")
    # 1 bis) con el plano de un IFC en coordenadas reales, el IFC que sale cae sobre él
    import ifcopenshell.util.placement as up
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    import ifc_sinteticos
    from redaire.gui import floors
    arq = ifc_sinteticos.variante(os.path.join(OUT, "arquitectura.ifc"), (26, *ifc_sinteticos.UTM), None, (0.6, 0.8))
    p1 = floors.make_floor(doc, "Planta 1", 0.0)
    floors.load_plan(p1, arq, opts={"planta": "Planta baja", "vigas": False})
    path1 = os.path.join(OUT, "oficina_en_su_sitio.ifc")
    ex1 = bim.export_ifc(doc, path1)
    g, fa = ifcopenshell.open(path1), ifcopenshell.open(arq)
    sitio = up.get_local_placement(fa.by_type("IfcSite")[0].ObjectPlacement)
    antes = {e.GlobalId: up.get_local_placement(e.ObjectPlacement) for e in f.by_type("IfcElement")}
    mal = [e.Name for e in g.by_type("IfcElement") if e.GlobalId in antes and
           abs(up.get_local_placement(e.ObjectPlacement) - sitio @ antes[e.GlobalId]).max() > 1e-3]
    check(len(antes) > 20 and not mal, f"coordenadas: {len(antes)} elementos sobre la arquitectura {mal[:3]}")
    check(len(g.by_type("IfcSite")) == 1 and g.by_type("IfcSite")[0].GlobalId == fa.by_type("IfcSite")[0].GlobalId
          and "Coordenadas: las mismas" in ex1["coordenadas"], f"coordenadas: mismo emplazamiento ({ex1['coordenadas']})")
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(g, log)
    errs = [m for m in log.statements if m.get("level") == "error"]
    check(not errs, f"coordenadas: IFC válido ({len(errs)} errores) {errs[:2]}")
    ports = f.by_type("IfcDistributionPort")
    conns = f.by_type("IfcRelConnectsPorts")
    LOG.append(f"oficina puertos {len(ports)}, conexiones {len(conns)}")
    check(len(ports) > 0 and 2 * len(conns) == len(ports), "oficina: todas las bocas conectadas")
    for r in conns:
        a = r.RelatingPort.ObjectPlacement.RelativePlacement.Location.Coordinates
        b = r.RelatedPort.ObjectPlacement.RelativePlacement.Location.Coordinates
        d = sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5
        if d > 1.0:
            check(False, f"oficina: puertos conectados separados {d:.1f}")
            break
    t = f.by_type("IfcAirTerminal")[0]
    import ifcopenshell.util.system as usys
    try:
        conn = usys.get_connected_to(t) + usys.get_connected_from(t)
        check(len(conn) == 1, f"oficina: el terminal está conectado a {len(conn)} elemento(s)")
    except Exception as e:
        LOG.append(f"(sin util.system: {e})")

    # 2) cuatro circuitos + recuperador + ventilador CHGT
    doc2 = App.newDocument("recuperador")
    nets = {}
    for i, kind in enumerate(("impulsion", "admision", "retorno", "expulsion")):
        y = i * 3000
        o = doc2.addObject("Part::Feature", f"L{i}")
        o.Shape = Part.LineSegment(App.Vector(0, y, 2800), App.Vector(5000, y, 2800)).toShape()
        objects.make_terminal(App.Vector(5000, y, 2800), 1500, doc2)
        n_ = objects.make_network([o], doc2)
        n_.TipoRed = kind
        n_.Planta = "Cubierta"
        nets[kind] = n_
    rec = objects.make_recovery(App.Vector(-1000, 0, 2800), doc2)
    rec.Familia = "ARFIT ECOEVO 3"
    commands.auto_calculate(doc2, show=False)
    check(rec.Estado == "CUMPLE", f"recuperador: {rec.Estado} {rec.ModeloElegido}")
    bim.make_bim(doc2)
    path2 = os.path.join(OUT, "recuperador.ifc")
    ex2 = bim.export_ifc(doc2, path2)
    f2 = ifcopenshell.open(path2)
    systems = sorted(s.Name for s in f2.by_type("IfcDistributionSystem"))
    LOG.append(f"recuperador IFC: sistemas {systems}; {ex2}")
    check(len(systems) == 4, "recuperador: 4 sistemas")
    hr = f2.by_type("IfcAirToAirHeatRecovery")
    check(len(hr) == 1, "recuperador como IfcAirToAirHeatRecovery")
    groups = [r.RelatingGroup.Name for r in f2.by_type("IfcRelAssignsToGroup") if hr and hr[0] in r.RelatedObjects]
    check(len(groups) == 4, f"recuperador en los 4 sistemas: {groups}")
    hr_ports = [p for r in f2.by_type("IfcRelNests") if hr and r.RelatingObject == hr[0] for p in r.RelatedObjects]
    hr_conn = [r for r in f2.by_type("IfcRelConnectsPorts") if r.RelatingPort in hr_ports or r.RelatedPort in hr_ports]
    duct_ports = [p for p in hr_ports if p.PredefinedType == "DUCT"]
    other = sorted((p.Name, p.PredefinedType, p.SystemType) for p in hr_ports if p.PredefinedType != "DUCT")
    check(len(duct_ports) == 4 and len(hr_conn) == 4, f"recuperador: 4 bocas conectadas ({len(duct_ports)}, {len(hr_conn)})")
    check(other == [("condensados", "PIPE", "DRAINAGE"), ("electrica", "CABLE", "ELECTRICAL")],
          f"recuperador: conexiones eléctrica y de condensados ({other})")
    log2 = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f2, log2)
    errs2 = [m for m in log2.statements if m.get("level") == "error"]
    check(not errs2, f"recuperador: IFC válido ({len(errs2)} errores) {errs2[:2]}")

    # 3) compuerta cortafuegos en un tramo recto
    doc3 = App.newDocument("compuerta")
    lines = []
    for i, (a, b) in enumerate((((0, 0, 2800), (2000, 0, 2800)), ((2000, 0, 2800), (4000, 0, 2800)),
                                ((4000, 0, 2800), (6000, 0, 2800)))):
        o = doc3.addObject("Part::Feature", f"E{i}")
        o.Shape = Part.LineSegment(App.Vector(*a), App.Vector(*b)).toShape()
        lines.append(o)
    objects.make_terminal(App.Vector(6000, 0, 2800), 800, doc3)
    n3 = objects.make_network(lines, doc3)
    n3.Planta, n3.Circuito = "Sótano 1", "VEN-01"
    objects.make_source(App.Vector(0, 0, 2800), doc3)
    objects.make_extra_loss(App.Vector(4000, 0, 2800), 30.0, "CF-1", doc3,
                            kind="compuerta cortafuegos", length=350)
    objects.make_extra_loss(App.Vector(2000, 0, 2800), 0.0, "CR-1", doc3,
                            kind="compuerta de regulación", method="mariposa", angle=10)
    commands.auto_calculate(doc3, show=False)
    check(n3.Estado.startswith("CÁLCULO"), f"compuerta: red calculada ({n3.Estado})")
    bim.make_bim(doc3)
    path3 = os.path.join(OUT, "compuerta.ifc")
    ex3 = bim.export_ifc(doc3, path3)
    f3 = ifcopenshell.open(path3)
    dm = f3.by_type("IfcDamper")
    LOG.append(f"compuerta IFC: {ex3}")
    check(sorted(d.PredefinedType for d in dm) == ["BALANCINGDAMPER", "FIREDAMPER"],
          f"compuertas: IfcDamper FIREDAMPER y BALANCINGDAMPER ({[d.PredefinedType for d in dm]})")
    import ifcopenshell.util.element as ue
    for d in dm:
        dports = [p for r in f3.by_type("IfcRelNests") if r.RelatingObject == d for p in r.RelatedObjects]
        dconn = [r for r in f3.by_type("IfcRelConnectsPorts") if r.RelatingPort in dports or r.RelatedPort in dports]
        check(len(dports) == 2 and len(dconn) == 2, f"{d.Name}: 2 bocas conectadas ({len(dports)}, {len(dconn)})")
        check(d.Representation is not None, f"{d.Name}: con geometría")
        ps = ue.get_psets(d).get("RedAire_Calculo", {})
        LOG.append(f"{d.Name}: K={ps.get('K')} DP={ps.get('DP_Pa')} {ps.get('Fuente_DP')}")
        if d.PredefinedType == "BALANCINGDAMPER":
            check(abs((ps.get("K") or 0) - 0.52) < 1e-6 and "14-18 A" in str(ps.get("Fuente_DP")),
                  "compuerta de regulación: K de SMACNA 14-18 A")
    check([s.Name for s in f3.by_type("IfcBuildingStorey")] == ["Sótano 1"], "compuerta: planta Sótano 1")

    # 3b) garaje: zona como IfcSpace y pilar dibujado en RedAire como IfcColumn (0.121.0)
    from redaire.gui import floors as fl4, structure_tool as st4, zone_tool as zt4
    doc4 = App.newDocument("garaje_ifc")
    f4 = fl4.make_floor(doc4, "Sótano 1", 0, 2800, 2600)
    o = doc4.addObject("Part::Feature", "E0")
    o.Shape = Part.LineSegment(App.Vector(0, 0, 2800), App.Vector(6000, 0, 2800)).toShape()
    objects.make_terminal(App.Vector(6000, 0, 2800), 800, doc4)
    objects.make_source(App.Vector(0, 0, 2800), doc4)
    zt4.make_zone([(-1000, -3000), (8000, -3000), (8000, 3000), (-1000, 3000)], f4, doc4)
    st4.make_element("pilar", [(3000, 1000), (3300, 1000), (3300, 1300), (3000, 1300)], f4, doc4)
    # admisión natural (KOOLAIR 210-TA) y detector de CO: con su planta y, la rejilla, en el sistema «Admisión
    # natural» con su ΔP (IDS «Rejillas y difusores»; antes fallaba en todo garaje con admisión natural)
    an = objects.make_natural_opening(App.Vector(7000, 3000, 2800), doc4)
    an.Caudal, an.Medida = 1500.0, "1000x500"
    objects.make_co_detector(App.Vector(2000, 2000, 1500), doc4)
    commands.auto_calculate(doc4, show=False)
    info4 = bim.make_bim(doc4)
    LOG.append(f"garaje BIM: {info4}")
    path4 = os.path.join(OUT, "garaje.ifc")
    ex4 = bim.export_ifc(doc4, path4)
    LOG.append(f"garaje IFC: {ex4}")
    f4i = ifcopenshell.open(path4)
    check(len(f4i.by_type("IfcSpace")) == 1, f"garaje: zona como IfcSpace ({len(f4i.by_type('IfcSpace'))})")
    check(len(f4i.by_type("IfcColumn")) == 1, f"garaje: pilar como IfcColumn ({len(f4i.by_type('IfcColumn'))})")
    import ifcopenshell.util.element as ue4
    lv = [t for t in f4i.by_type("IfcAirTerminal") if t.PredefinedType == "LOUVRE"]
    st_of = {e.id(): r.RelatingStructure.Name for r in f4i.by_type("IfcRelContainedInSpatialStructure")
             for e in r.RelatedElements}
    sy_of = {e.id(): r.RelatingGroup.Name for r in f4i.by_type("IfcRelAssignsToGroup") for e in r.RelatedObjects}
    ps4 = ue4.get_psets(lv[0]).get("RedAire_Calculo", {}) if lv else {}
    check(lv and st_of.get(lv[0].id()) == "Sótano 1" and "Admisión natural" in sy_of.get(lv[0].id(), ""),
          f"garaje: admisión natural en su planta y su sistema ({st_of.get(lv[0].id()) if lv else None}, "
          f"{sy_of.get(lv[0].id()) if lv else None}, ΔP {ps4.get('DP_terminal_Pa')})")
    sens = f4i.by_type("IfcSensor")
    check(sens and st_of.get(sens[0].id()) == "Sótano 1", "garaje: detector de CO en su planta")
    dx4 = commands.plan_labels(doc4, OUT, open_it=False, texts=False)
    txt4 = open(dx4[0], encoding="cp1252").read() if dx4 else ""
    check("RA_ZONA_GARAJE" in txt4 and "RA_ESTRUCTURA" in txt4, "garaje: DXF con zona y estructura")

    # 4) requisitos IDS de RedAire (docs/ids/redaire.ids) sobre los tres IFC
    try:
        import ifctester.ids
    except ImportError as e:
        check(False, f"ifctester no disponible: {e}")
        return
    for name, fp in (("oficina", path), ("recuperador", path2), ("compuerta", path3)):
        spec = ifctester.ids.open(os.path.join(ROOT, "docs", "ids", "redaire.ids"), validate=True)
        spec.validate(ifcopenshell.open(fp))
        bad = [s.name for s in spec.specifications if s.status is False]
        LOG.append(f"IDS {name}: " + ", ".join(f"{s.name} {len(s.applicable_entities)}" for s in spec.specifications))
        check(not bad, f"IDS {name}: cumple ({bad})")


try:
    run()
except Exception:
    FAIL.append("excepción")
    LOG.append(traceback.format_exc())
text = "\n".join(LOG) + "\nRESULTADO: " + ("FALLOS " + str(len(FAIL)) if FAIL else "TODO OK") + "\n"
print(text)
open(os.path.join(ROOT, "freecad_bim_result.txt"), "w", encoding="utf-8").write(text)
sys.stdout.flush()
os._exit(1 if FAIL else 0)
