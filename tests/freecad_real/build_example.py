# SPDX-License-Identifier: GPL-3.0-or-later
"""Ejemplos de muestra con FreeCAD REAL (CI).

1. ``ejemplo_redaire``: oficina con difusores DF-RO conectados por su plenum.
2. ``ejemplo_rect_rejillas``: conducto rectangular con rejillas KOOLAIR 20-DH en los laterales
   (cuello de la medida de la rejilla) y una al final.
4. ``ejemplo_terminales_en_conducto``: comando *Terminales en conducto* (5 rejillas 20-DH en los
   laterales de un tronco rectangular, repartidas de golpe) y *Calcular e informe* (HTML).
5. ``ejemplo_recuperador``: recuperador Luymar UR-2200-EC con sus cuatro redes trazadas desde sus
   bocas: impulsión y retorno con rejillas 20-DH, admisión y expulsión a persianas 210-TA.
   ``ejemplo_climaver``: la misma instalación en conducto de fibra CLIMAVER Neto (codos de tres piezas).
3. ``ejemplo_accesorios_rect``: muestrario de piezas rectangulares (te, cruz, reducción, codos de
   90º y 45º y codo a montante), con una vista de detalle de cada una.

Cada uno genera ``artefactos/<nombre>.ifc`` (IFC4 con sistema, plantas, puertos y datos de
cálculo) y ``artefactos/<nombre>.png`` (vista general y detalle), y se comprueba con el IDS de
RedAire. Se publican en la pre-release «geometria-ci».
"""
import math
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "artefactos")
os.makedirs(OUT, exist_ok=True)
LOG, FAIL = [], []


def check(cond, msg):
    LOG.append(("OK " if cond else "FALLO ") + msg)
    if not cond:
        FAIL.append(msg)


def build(export=True):
    import FreeCAD as App
    import Part
    from redaire.gui import commands, objects, place_tool
    V = App.Vector
    doc = App.newDocument("EjemploRedAire")
    # conducto principal a 3200 mm (falso techo a 2600), partido donde va la compuerta
    for i, (a, b) in enumerate((((0, 0, 3200), (1200, 0, 3200)), ((1200, 0, 3200), (12000, 0, 3200)))):
        o = doc.addObject("Part::Feature", f"Principal{i}")
        o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
    src = objects.make_source(V(0, 0, 3200), doc)
    src.Label = "UTA-01"
    objects.make_extra_loss(V(1200, 0, 3200), 0.0, "Compuerta de regulación", doc,
                            kind="compuerta de regulación", method="mariposa", angle=0)
    # rejilla de conducto al final del principal
    g = objects.make_terminal(V(12000, 0, 3200), 300, doc)
    g.Tipo, g.Modelo = "rejilla", "KOOLAIR 21-SVC"
    g.Label = "R-01"
    # seis difusores DF-RO en el falso techo (cara a 2600) conectados por la boca de su plenum
    lines = place_tool.existing_lines(doc)
    k = 0
    for x in (2500, 6000, 9500):
        for y in (2600, -2600):
            k += 1
            t = objects.make_terminal(V(x, y, 2600), 250, doc)
            t.Tipo, t.Modelo, t.Label = "difusor", "KOOLAIR DF-RO", f"D-{k:02d}"
            made, notes = place_tool.connect_terminal_obj(doc, t, lines)
            LOG.append(f"{t.Label}: {len(made)} tramos de ramal {notes}")
    net = commands.auto_calculate(doc, show=False)
    net.Planta, net.Circuito = "Planta 1", "UTA-01"
    doc.recompute()
    if not export:
        return doc
    export_and_check(doc, net, "ejemplo_redaire", {"difusor": 6, "rejilla": 1}, n_damper=1,
                     detail=("Detalle: difusor DF-RO con plenum y conexión lateral",
                             (5000, 1000, 2300, 7000, 3200, 3400)))


def build_flex():
    """El mismo ejemplo de difusores DF-RO con la conexión flexible (tipo Biflex) de cada difusor."""
    from redaire.gui import commands, objects
    build_doc = build(export=False)
    net = commands._networks(build_doc)[0]
    net.FlexibleDifusores = True
    commands.auto_calculate(build_doc, show=False)
    build_doc.recompute()
    _, res = objects.RESULTS[net.Name]
    flex = [s for s in res.segments.values() if s.material == "flexible"]
    LOG.extend(f"  flexible {x['terminal']}: Ø{x['d']:.0f} {x['m']:.2f} m" for x in res.flex)
    LOG.extend(f"  {s.id} {s.section.label()} R={s.r:.2f} Pa/m ({s.flex_src})" for s in flex[:2])
    check(len(res.flex) == 6 and all(x["m"] <= 1.5 + 1e-6 for x in res.flex),
          f"flexible: 6 conexiones de ≤ 1,5 m ({[x['m'] for x in res.flex]})")
    check(all(s.flex_pdcf > 1 for s in flex), "flexible: pérdidas con PDCF de compresión")
    export_and_check(build_doc, net, "ejemplo_flexible", {"difusor": 6, "rejilla": 1}, n_damper=1,
                     detail=("Detalle: difusor DF-RO con conexión flexible", (5000, 1000, 2300, 7000, 3200, 3400)))
    import ifcopenshell
    f = ifcopenshell.open(os.path.join(OUT, "ejemplo_flexible.ifc"))
    nf = sum(1 for e in f.by_type("IfcDuctSegment") if e.PredefinedType == "FLEXIBLESEGMENT")
    check(nf >= 6, f"flexible: {nf} IfcDuctSegment FLEXIBLESEGMENT en el IFC")
    # ficheros del ejemplo: modelo, vista en planta con cortes y presupuesto
    from redaire.gui import detail
    from redaire.core import load_config
    from redaire.core.bc3 import write_bc3
    from redaire.core.tarifa import from_config
    detail.make_cut((2000.0, 1300.0, 3200.0), (3000.0, 1300.0, 3200.0), build_doc)      # A: ramal en chapa
    detail.make_cut((4000.0, -500.0, 3200.0), (4000.0, 500.0, 3200.0), build_doc)       # B: principal
    build_doc.recompute()
    dxf, det = detail.export_view(build_doc, None, os.path.join(OUT, "ejemplo_flexible_vista.dxf"))
    check(os.path.exists(dxf) and len(det.cuts) == 2, f"flexible: DXF con {len(det.marks)} marcas y 2 cortes")
    tar = from_config(load_config(objects.CONFIG_PATH))
    bc3 = os.path.join(OUT, "ejemplo_flexible.bc3")
    n_p = write_bc3([(res, objects.RESULTS[net.Name][0].settings)], bc3, "Ejemplo flexible", tarifa=tar)
    txt = open(bc3, encoding="cp1252", errors="replace").read()
    check("Conducto flexible" in txt and "Manguito para flexible" in txt, f"flexible: BC3 con {n_p} partidas")
    build_doc.saveAs(os.path.join(OUT, "ejemplo_flexible.FCStd"))


def build_rect():
    """Conducto rectangular de 600x300 a 3000 mm con rejillas 20-DH en los dos laterales."""
    import FreeCAD as App
    import Part
    from redaire.gui import commands, objects
    V = App.Vector
    doc = App.newDocument("EjemploRectRejillas")
    z, stub = 3000, 450          # cuello: del eje del conducto a la cara de la rejilla (mm)
    segs = [((0, 0, z), (13000, 0, z))]
    pos = []
    for i, x in enumerate((3000, 6000, 9000, 12000)):
        y = stub if i % 2 == 0 else -stub
        segs.append(((x, 0, z), (x, y, z)))
        pos.append((x, y, z))
    pos.append((13000, 0, z))    # una más al final del conducto
    for i, (a, b) in enumerate(segs):
        o = doc.addObject("Part::Feature", f"Eje{i}")
        o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
    src = objects.make_source(V(0, 0, z), doc)
    src.Label = "UTA-02"
    for k, p in enumerate(pos, 1):
        t = objects.make_terminal(V(*p), 450, doc)
        t.Tipo, t.Modelo, t.Label = "rejilla", "KOOLAIR 20-DH", f"R-{k:02d}"
    net = commands.auto_calculate(doc, show=False)
    net.Forma, net.AlturaFija = "rectangular", 300.0
    net.VmaxTronco, net.VmaxRamal, net.FriccionObjetivo = 4.0, 3.0, 0.5
    net.Planta, net.Circuito = "Planta 1", "UTA-02"
    doc.recompute()
    export_and_check(doc, net, "ejemplo_rect_rejillas", {"rejilla": 5}, n_damper=0,
                     detail=("Detalle: rejillas 20-DH en los laterales del conducto",
                             (2400, -900, 2500, 6600, 900, 3500)))


def build_insulated():
    """El conducto rectangular con rejillas, aislado por fuera con 30 mm: IfcCovering unido a cada tramo."""
    import FreeCAD as App
    import Part
    from redaire.gui import commands, objects
    V = App.Vector
    doc = App.newDocument("EjemploConductoAislado")
    z = 3000
    segs = [((0, 0, z), (9000, 0, z)), ((3000, 0, z), (3000, 450, z)), ((6000, 0, z), (6000, -450, z))]
    for i, (a, b) in enumerate(segs):
        o = doc.addObject("Part::Feature", f"Eje{i}")
        o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
    objects.make_source(V(0, 0, z), doc).Label = "UTA-03"
    for k, p in enumerate(((3000, 450, z), (6000, -450, z), (9000, 0, z)), 1):
        t = objects.make_terminal(V(*p), 450, doc)
        t.Tipo, t.Modelo, t.Label = "rejilla", "KOOLAIR 20-DH", f"R-{k:02d}"
    net = commands.auto_calculate(doc, show=False)
    net.Forma, net.AlturaFija = "rectangular", 300.0
    net.VmaxTronco, net.VmaxRamal, net.FriccionObjetivo = 4.0, 3.0, 0.5
    net.TipoConducto, net.EspesorAislamiento = "aislado_exterior", 30.0
    net.Planta, net.Circuito = "Planta 1", "UTA-03"
    doc.recompute()
    name = "ejemplo_conducto_aislado"
    export_and_check(doc, net, name, {"rejilla": 3}, n_damper=0,
                     detail=("Detalle: conducto con aislamiento exterior de 30 mm", (2000, -900, 2400, 7000, 900, 3600)))
    import ifcopenshell
    f = ifcopenshell.open(os.path.join(OUT, f"{name}.ifc"))
    cov = f.by_type("IfcCovering")
    rels = f.by_type("IfcRelCoversBldgElements")
    check(cov and all(c.PredefinedType == "INSULATION" for c in cov), f"{name}: {len(cov)} IfcCovering INSULATION")
    check(len(rels) == len(cov) and all(r.RelatingBuildingElement.is_a(("IfcDuctSegment", "IfcDuctFitting")[0])
                                        or r.RelatingBuildingElement.is_a("IfcDuctFitting") for r in rels)
          and any(r.RelatingBuildingElement.is_a("IfcDuctFitting") for r in rels),
          f"{name}: cada aislamiento unido a su conducto o pieza ({len(rels)})")


def build_climaver():
    """La misma red en CLIMAVER Neto: conducto de panel (medida exterior en 3D), sin IfcCovering."""
    import FreeCAD as App
    import Part
    from redaire.gui import commands, objects
    V = App.Vector
    doc = App.newDocument("EjemploClimaver")
    z = 3000
    segs = [((0, 0, z), (9000, 0, z)), ((3000, 0, z), (3000, 450, z)), ((6000, 0, z), (6000, -450, z))]
    for i, (a, b) in enumerate(segs):
        o = doc.addObject("Part::Feature", f"Eje{i}")
        o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
    objects.make_source(V(0, 0, z), doc).Label = "UTA-04"
    for k, p in enumerate(((3000, 450, z), (6000, -450, z), (9000, 0, z)), 1):
        t = objects.make_terminal(V(*p), 450, doc)
        t.Tipo, t.Modelo, t.Label = "rejilla", "KOOLAIR 20-DH", f"R-{k:02d}"
    net = commands.auto_calculate(doc, show=False)
    net.Forma, net.AlturaFija = "rectangular", 300.0
    net.VmaxTronco, net.VmaxRamal, net.FriccionObjetivo = 4.0, 3.0, 0.5
    net.TipoConducto, net.ProductoClimaver = "climaver", "neto"
    net.Planta, net.Circuito = "Planta 1", "UTA-04"
    doc.recompute()
    name = "ejemplo_climaver"
    export_and_check(doc, net, name, {"rejilla": 3}, n_damper=0,
                     detail=("Detalle: conducto CLIMAVER Neto 25 mm", (2000, -900, 2400, 7000, 900, 3600)))
    import ifcopenshell
    import ifcopenshell.util.element as ue
    f = ifcopenshell.open(os.path.join(OUT, f"{name}.ifc"))
    prods = {ue.get_psets(d).get("RedAire_Calculo", {}).get("Producto") for d in f.by_type("IfcDuctSegment")}
    check(not f.by_type("IfcCovering") and "CLIMAVER Neto" in prods, f"{name}: conducto CLIMAVER sin IfcCovering {prods}")


def build_magnet():
    """Rejillas con imán (sin ratón: el mismo cálculo con rayos): lateral, abajo y frontal."""
    import FreeCAD as App
    import Part
    from redaire.core import magnet
    from redaire.gui import commands, magnet_tool, objects
    V = App.Vector
    doc = App.newDocument("EjemploRejillasIman")
    z = 3000
    ln = doc.addObject("Part::Feature", "Conducto")
    ln.Shape = Part.LineSegment(V(0, 0, z), V(9000, 0, z)).toShape()
    objects.make_source(V(0, 0, z), doc).Label = "UTA-05"
    ducts = magnet_tool.build_ducts(doc)
    check(len(ducts) == 1 and "provisional" in ducts[0].name, f"imán: conducto sin calcular ({ducts[0].name})")
    model, q = "KOOLAIR 20-DH", 300.0
    size = lambda face, du, rot: magnet.catalog_size(model, q, 35.0, face, du, rot)
    down = (0.0, 0.0, -1.0)
    faces = []
    for x, y in ((3000.0, 330.0), (6000.0, 40.0), (9150.0, 0.0)):
        sn = magnet.snap(ducts, (x, y, 10000.0), down, 200.0, size)
        faces.append(sn.face)
        magnet_tool.create_grille(doc, sn, ducts[sn.duct], model, q)
        ducts = magnet.split(ducts, sn)
    check(faces == ["lateral izquierda", "abajo", "frontal"], f"imán: caras {faces}")
    net = commands.auto_calculate(doc, show=False)
    net.Forma, net.AlturaFija = "rectangular", 300.0
    net.VmaxTronco, net.VmaxRamal, net.FriccionObjetivo = 4.0, 3.0, 0.5
    net.Planta, net.Circuito = "Planta 1", "UTA-05"
    doc.recompute()
    _, res = objects.RESULTS[net.Name]
    notes = " | ".join(str(getattr(t, "fit_note", "")) for t in res.terminals.values())
    check("abajo:" in notes and "lateral:" in notes, f"imán: reglas de cara en el cálculo ({notes[:200]})")
    export_and_check(doc, net, "ejemplo_rejillas_iman", {"rejilla": 3}, n_damper=0,
                     detail=("Detalle: rejillas con imán (lateral, abajo y frontal)", (2000, -900, 2300, 9300, 900, 3700)))


def build_fittings():
    """Muestrario de piezas rectangulares: te, cruz, reducciones, codo 90º, dos codos 45º y montante."""
    import FreeCAD as App
    import Part
    from redaire.gui import commands, objects
    V = App.Vector
    doc = App.newDocument("EjemploAccesoriosRect")
    z = 3000
    segs = [((0, 0, z), (6000, 0, z)),
            ((2500, 0, z), (2500, 2000, z)),                                  # te
            ((4500, 0, z), (4500, 1800, z)), ((4500, 0, z), (4500, -1800, z)),  # cruz
            ((6000, 0, z), (6000, 3000, z)),                                  # codo 90º
            ((6000, 3000, z), (7500, 4500, z)), ((7500, 4500, z), (9500, 4500, z)),  # codos 45º
            ((9500, 4500, z), (9500, 4500, 1500))]                            # codo a montante
    for i, (a, b) in enumerate(segs):
        o = doc.addObject("Part::Feature", f"Eje{i}")
        o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
    src = objects.make_source(V(0, 0, z), doc)
    src.Label = "UTA-03"
    for k, (p, q) in enumerate((((2500, 2000, z), 400), ((4500, 1800, z), 400),
                                ((4500, -1800, z), 400), ((9500, 4500, 1500), 600)), 1):
        t = objects.make_terminal(V(*p), q, doc)
        t.Tipo, t.Modelo, t.Label = "rejilla", "KOOLAIR 20-DH", f"R-{k:02d}"
    net = commands.auto_calculate(doc, show=False)
    net.Forma = "rectangular"
    net.VmaxTronco, net.VmaxRamal, net.FriccionObjetivo = 4.0, 3.0, 0.5
    net.Planta, net.Circuito = "Planta 1", "UTA-03"
    doc.recompute()
    _, res = objects.RESULTS[net.Name]
    for f in sorted(res.fittings.values(), key=lambda f: f.id):
        LOG.append(f"  {f.id} {f.kind} {f.path} {f.size_in}->{f.size_out} {f.angle} ΔP={f.dp} {f.source}")
    export_and_check(doc, net, "ejemplo_accesorios_rect", {"rejilla": 4}, n_damper=0, detail=[
        ("Te (derivación a 90º) y reducción", (1500, -700, 2500, 3500, 1200, 3500)),
        ("Cruz y reducción", (3600, -1100, 2500, 5400, 1100, 3500)),
        ("Codo 90º", (5300, -600, 2500, 6700, 900, 3500)),
        ("Dos codos 45º", (5600, 2400, 2500, 8300, 5000, 3500)),
        ("Codo a montante (vertical)", (8800, 3900, 1300, 10200, 5100, 3500))])


def build_series():
    """Gesto EasyDuct: trazar el conducto, seleccionarlo, poner N rejillas, calcular e informe."""
    import FreeCAD as App
    import Part
    from redaire.gui import commands, objects, series_tool
    V = App.Vector
    doc = App.newDocument("EjemploTerminalesEnConducto")
    main = doc.addObject("Part::Feature", "Tronco")
    main.Shape = Part.LineSegment(V(0, 0, 3000), V(15000, 0, 3000)).toShape()
    objects.make_source(V(0, 0, 3000), doc).Label = "UTA-04"
    made, notes = series_tool.apply(doc, [(((0, 0, 3000), (15000, 0, 3000)), main)], "rejilla",
                                    "KOOLAIR 20-DH", 5, 450, "alterno", 2500, 1000, 450, 0, 0)
    LOG.append(f"terminales en conducto: {[t.Label for t in made]} {notes}")
    net = commands.auto_calculate(doc, show=False)
    net.Forma, net.AlturaFija = "rectangular", 300.0
    net.VmaxTronco, net.VmaxRamal, net.FriccionObjetivo = 4.0, 3.0, 0.5
    net.Planta, net.Circuito = "Planta 1", "UTA-04"
    doc.recompute()
    path = commands.calculate_and_report(doc, os.path.join(OUT, "ejemplo_terminales_en_conducto_informe.html"),
                                         open_it=False)
    check(bool(path) and "camino crítico" in open(path, encoding="utf-8").read(), f"informe HTML: {path}")
    files = commands.workshop_files(doc, OUT, open_it=False)
    check(bool(files) and all(os.path.exists(f) for f in files), f"despiece de taller: {files}")
    dx = commands.plan_labels(doc, OUT, open_it=False)
    texts = doc.getObject(commands.LABELS_GROUP)
    check(bool(dx) and all(os.path.exists(f) for f in dx) and texts is not None and len(texts.Group) >= 5,
          f"etiquetas ({len(texts.Group) if texts else 0}) y DXF de planta: {dx}")
    t = next(o for o in texts.Group if getattr(o, "RedAireClave", ""))
    key = t.RedAireClave
    pl = t.Placement
    pl.Base = pl.Base + App.Vector(500, 0, 0)
    t.Placement = pl
    commands.plan_labels(doc, OUT, open_it=False)
    t2 = next(o for o in doc.getObject(commands.LABELS_GROUP).Group if getattr(o, "RedAireClave", "") == key)
    check(abs((t2.Placement.Base - t2.RedAireAuto).x - 500) < 1e-6, "etiqueta movida a mano: se conserva al rehacer")
    from redaire.gui import inspect_tool
    nm = inspect_tool.show_marks(doc, True)
    check(nm == 0 or doc.getObject(inspect_tool.MARKS) is not None, f"marcas de avisos: {nm}")
    inspect_tool.show_marks(doc, False)
    export_and_check(doc, net, "ejemplo_terminales_en_conducto", {"rejilla": 5}, n_damper=0,
                     detail=("Detalle: rejillas repartidas en el conducto", (1800, -900, 2500, 8200, 900, 3500)))


def _sample_dxf(path):
    """DXF de prueba (m): muros de un local 20 × 12 m, tabique, puerta en bloque y un arco."""
    def ent(kind, *pairs):
        return f"0\n{kind}\n" + "".join(f"{c}\n{v}\n" for c, v in pairs)
    walls = ent("LWPOLYLINE", (8, "MUROS"), (90, 4), (70, 1), (10, 0), (20, 0), (10, 20), (20, 0),
                (10, 20), (20, 12), (10, 0), (20, 12))
    wall2 = ent("LINE", (8, "TABIQUES"), (10, 10), (20, 0), (11, 10), (21, 9))
    block = (ent("BLOCK", (2, "PUERTA"), (10, 0), (20, 0)) + ent("LINE", (8, "0"), (10, 0), (20, 0), (11, 0.9), (21, 0))
             + ent("ARC", (8, "0"), (10, 0), (20, 0), (40, 0.9), (50, 0), (51, 90)) + ent("ENDBLK"))
    ins = ent("INSERT", (8, "CARPINTERIA"), (2, "PUERTA"), (10, 10), (20, 9), (50, 90))
    text = ("0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n6\n0\nENDSEC\n"
            f"0\nSECTION\n2\nBLOCKS\n{block}0\nENDSEC\n0\nSECTION\n2\nENTITIES\n{walls}{wall2}{ins}0\nENDSEC\n0\nEOF\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def build_floors():
    """Plantas con plantilla DXF real (Part): no entran como eje y la red toma el nombre de su planta."""
    import FreeCAD as App
    import Part
    from redaire.gui import commands, floors, objects, series_tool
    V = App.Vector
    doc = App.newDocument("EjemploPlantas")
    path = os.path.join(OUT, "plantilla_prueba.dxf")
    _sample_dxf(path)
    p0 = floors.make_floor(doc, "Planta baja", 0, 3000, 2600)
    p1 = floors.make_floor(doc, "Planta 1", 3500, 3000, 2600)
    for f in (p0, p1):
        d, tpl = floors.import_dxf(f, path)
        check(d.scale_to_mm == 1000 and len(tpl.Shape.Edges) > 10,
              f"plantilla {f.Label}: {len(tpl.Shape.Edges)} aristas, capas {sorted(d.layers)}")
        check(abs(tpl.Shape.BoundBox.ZMin - f.Cota) < 1e-6 and abs(tpl.Shape.BoundBox.XMax - 20000) < 1,
              f"plantilla {f.Label} a su cota y en mm ({tpl.Shape.BoundBox})")
    work, _ = floors.activate(p1)
    main = doc.addObject("Part::Feature", "Tronco")
    main.Shape = Part.LineSegment(V(1000, 6000, work), V(19000, 6000, work)).toShape()
    objects.tag_line(main, "impulsion")
    objects.make_source(V(1000, 6000, work), doc)
    series_tool.apply(doc, [(((1000, 6000, work), (19000, 6000, work)), main)], "rejilla", "KOOLAIR 20-DH",
                      4, 400, "alterno", 3000, 1500, 450, 0, 0)
    check(not any(floors.is_template(o) for o in objects.auto_lines(doc)), "las plantillas no son ejes")
    net = commands.auto_calculate(doc, show=False)
    net.Forma, net.AlturaFija = "rectangular", 300.0
    net.VmaxTronco, net.VmaxRamal, net.FriccionObjetivo = 4.0, 3.0, 0.5
    doc.recompute()
    check(net.Planta == "Planta 1", f"la red toma la planta: «{net.Planta}», {net.Estado}")


def build_recovery(climaver=False):
    """Recuperador con sus cuatro redes: impulsión y retorno con rejillas, admisión y expulsión a fachada.
    ``climaver``: la misma instalación en conducto de fibra CLIMAVER (codos de tres piezas MTR)."""
    import FreeCAD as App
    import Part
    from redaire.gui import bim, commands, objects
    V = App.Vector
    doc = App.newDocument("EjemploClimaver" if climaver else "EjemploRecuperador")
    z = 3000.0
    rec = objects.make_recovery(V(0, 0, z), doc)
    rec.Label = "REC-01"
    rec.Familia = "Luymar UR-EC"
    rec.Modelo, rec.FiltroImpulsion, rec.FiltroExtraccion = "UR-2200-EC", "F6+F8", "F6"
    rec.HorasFuncionamiento = 3000
    bocas = objects.recovery_ports(rec)
    LOG.append("bocas: " + ", ".join(f"{k} {tuple(round(c) for c in p.tip)}" for k, p in bocas.items()))

    def poly(system, pts):
        """Polilínea de ejes (un objeto por tramo) del circuito; devuelve el último tramo."""
        last = None
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            last = doc.addObject("Part::Feature", f"{system}_{i}")
            last.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
            objects.tag_line(last, system)
        return last

    def tip(side):
        return bocas[side].tip

    q, n_g = 1600.0, 5
    from redaire.core import series
    last_neck = {}
    for system, model in (("impulsion", "KOOLAIR 20-DH"), ("retorno", "KOOLAIR 20-45-H")):
        x0, y0, _ = tip(system)
        y = 3000.0 if system == "impulsion" else -3000.0
        a, b = (x0 + 600, y, z), (13000.0, y, z)
        lay = series.layout(a, b, n_g, "rejilla", "alterno", 1500, 1500, 450, 0, None)
        roots = [it.lines[0][0] for it in lay.items]
        poly(system, [tip(system), (x0 + 600, y0, z)] + [a] + roots)   # el tronco acaba en el último cuello
        for k, it in enumerate(lay.items):
            ln = doc.addObject("Part::Feature", f"{system}_cuello{k}")
            ln.Shape = Part.LineSegment(V(*it.lines[0][0]), V(*it.lines[0][1])).toShape()
            objects.tag_line(ln, system)
            t = objects.make_terminal(V(*it.point), q / n_g, doc, kind="rejilla")
            t.Modelo = model
            t.Label = f"{'RI' if system == 'impulsion' else 'RR'}-{k + 1:02d}"
        last_neck[system] = lay.items[-1].lines[0]
    xa, ya, _ = tip("admision")
    xe, ye, _ = tip("expulsion")
    poly("admision", [tip("admision"), (xa - 2000, ya, z)])
    poly("expulsion", [tip("expulsion"), (xe - 900, ye, z), (xe - 900, -2600, z), (xe - 2000, -2600, z)])
    for system, pt in (("admision", (xa - 2000, ya, z)), ("expulsion", (xe - 2000, -2600, z))):
        t = objects.make_terminal(V(*pt), q, doc, kind="toma exterior")
        if "KOOLAIR 210-TA" in (t.getEnumerationsOfProperty("Modelo") or []):
            t.Modelo = "KOOLAIR 210-TA"
        t.Label = "TOMA-AE" if system == "admision" else "TOMA-EXP"
    commands.auto_calculate(doc, show=False)
    nets = commands._networks(doc)
    for n in nets:
        n.Forma, n.AlturaFija = "rectangular", 300.0
        n.VmaxTronco, n.VmaxRamal, n.FriccionObjetivo = 4.0, 3.0, 0.5
        n.Planta, n.Circuito = "Planta 1", f"REC-01 {n.TipoRed}"
        if climaver:                                    # fibra: CLIMAVER Neto 25 mm, codos de tres piezas
            n.TipoConducto, n.ProductoClimaver, n.CodoClimaver = "climaver", "neto", "tres piezas"
        elif n.TipoRed == "impulsion":                  # aire tratado: aislada (RITE IT 1.2.4.2.2)
            n.TipoConducto, n.EspesorAislamiento = "aislado_exterior", 30.0
        if n.TipoRed == "retorno":                      # la última rejilla va de frente en su cuello
            objects.set_lock(n, *last_neck["retorno"], "400x300")
    commands.auto_calculate(doc, show=False)
    doc.recompute()
    for n in nets:
        LOG.append(f"  red {n.Label} ({n.TipoRed}): {n.Estado}, ΔP {getattr(n, 'PresionCritica', 0):.1f} Pa")
        if n.Name in objects.RESULTS:
            _, rs = objects.RESULTS[n.Name]
            LOG.extend([f"    aviso: {w}" for w in rs.warnings[:12]])
            LOG.extend([f"    pieza {f.id} {f.kind} {f.size_in}->{f.size_out} ΔP={f.dp} {f.source}"
                    for f in rs.fittings.values() if f.dp is None])
    check(len(nets) == 4 and all(n.Estado.startswith("CÁLCULO") for n in nets),
          f"recuperador: cuatro redes calculadas {[n.Estado[:40] for n in nets]}")
    check(all(getattr(rec, p) is not None for p, _ in objects.NET_LINKS), "recuperador: enlazado a las cuatro redes")
    from redaire.core import equipment as eq
    r = objects.EQUIP_RESULTS.get(rec.Name)
    for row in eq.summary_rows(r) if r else []:
        LOG.append(f"  {row[0]}: {row[1]}")
    for n in nets:                                   # transformación de la boca del equipo a la red
        _, rs = objects.RESULTS[n.Name]
        tr = [f for f in rs.fittings.values() if f.kind == "reduccion" and f.size_in == "Ø315"]
        check(len(tr) == 1 and tr[0].dp is not None,
              f"{n.TipoRed}: transformación Ø315 → {tr[0].size_out if tr else '?'} "
              f"ΔP {tr[0].dp if tr else None} ({tr[0].source if tr else '-'})")
    embs = []
    for n in nets:                                   # embocaduras de rejilla/persiana con su ΔP
        _, rs = objects.RESULTS[n.Name]
        embs += [f"{t.name} {t.emb_face}→{t.emb_size} L{t.emb_len:.0f} ΔP {t.emb_dp:.2f}" for t in rs.terminals.values()
                 if t.emb_size and t.emb_dp is not None]
    check(len(embs) >= 3, "embocaduras: " + "; ".join(embs))
    for n in nets:                                   # codos de tacón donde no cabe el de radio
        _, rs = objects.RESULTS[n.Name]
        tac = [f"{x.node} {x.size_in} K {x.k:.2f}" for x in rs.fittings.values() if x.subtype == "tacón"]
        LOG.append(f"  {n.TipoRed}: codos de tacón {tac}")
    regs = []
    for n in nets:                                   # registros UNE-EN 12097
        _, rs = objects.RESULTS[n.Name]
        regs += [f"{n.TipoRed} {r.id} {r.seg}@{r.pos_m} {r.size} {r.face}: {r.reason}" for r in rs.registros]
    LOG.extend("  registro " + x for x in regs)
    check(len(regs) >= 4 and all("PENDIENTE" not in x for x in regs), f"registros UNE-EN 12097: {len(regs)}")
    check(rec.Estado == "CUMPLE", f"recuperador: {rec.Estado}, márgenes {rec.MargenImpulsion:.0f}/{rec.MargenExtraccion:.0f} Pa")
    check(rec.Shape.isValid() and len(rec.Shape.Solids) == 5, f"recuperador: caja y 4 bocas ({len(rec.Shape.Solids)} sólidos)")
    check("Ø315" in rec.Bocas, f"bocas: {rec.Bocas}")
    bim.make_bim(doc)
    name = "ejemplo_climaver" if climaver else "ejemplo_recuperador"
    path = os.path.join(OUT, f"{name}.ifc")
    LOG.append(f"IFC: {bim.export_ifc(doc, path)}")
    import ifcopenshell
    f = ifcopenshell.open(path)
    check(len(f.by_type("IfcAirToAirHeatRecovery")) == 1 and len(f.by_type("IfcAirTerminal")) == 12
          and len(f.by_type("IfcDistributionSystem")) >= 4,
          f"{name}: IFC con recuperador, 12 terminales y 4 sistemas")
    rec_ports = {p.Name: p.PredefinedType for p in f.by_type("IfcDistributionPort")
                 if p.Name in ("electrica", "condensados")}
    check(rec_ports == {"electrica": "CABLE", "condensados": "PIPE"},
          f"{name}: conexión eléctrica y de condensados del recuperador en el IFC ({rec_ports})")
    emb_ifc = [e for e in f.by_type("IfcDuctFitting") if e.Name and e.Name.startswith("Embocadura")]
    check(len(emb_ifc) >= 3, f"{name}: {len(emb_ifc)} embocaduras en el IFC")
    import re as _re
    bad = [e.Name for e in f.by_type("IfcDuctSegment") + f.by_type("IfcDuctFitting")
           if _re.search(r"Ø31[6-9]|x30[1-9]\b", e.Name or "")]
    check(not bad, f"{name}: nombres IFC sin renombrar por FreeCAD ({bad[:4]})")
    reg_ifc = [e for e in f.by_type("IfcDuctFitting") if e.PredefinedType == "USERDEFINED" and e.ObjectType == "ACCESSPANEL"]
    check(len(reg_ifc) == len(regs), f"{name}: {len(reg_ifc)} registros en el IFC (ACCESSPANEL)")
    cov = f.by_type("IfcCovering")
    covered = sum(len(r.RelatedCoverings) for r in f.by_type("IfcRelCoversBldgElements"))
    fit_cov = [r for r in f.by_type("IfcRelCoversBldgElements") if r.RelatingBuildingElement.is_a("IfcDuctFitting")]
    if climaver:                                     # el panel ya es el aislamiento: sin IfcCovering
        mats = {m.Name for m in f.by_type("IfcMaterial")}
        check(not cov, f"{name}: CLIMAVER sin IfcCovering (materiales {sorted(mats)[:6]})")
        for n in nets:
            _, rs = objects.RESULTS[n.Name]
            cods = [x for x in rs.fittings.values() if x.kind == "codo" and x.shape == "rectangular"]
            check(all(("anexo III" in x.source) != (x.subtype == "tacón") for x in cods),
                  f"{n.TipoRed}: {len(cods)} codos CLIMAVER (MTR con K de Isover; de tacón con SMACNA 14-10D)")
            ifc_seg = [e for e in f.by_type("IfcDuctSegment") if "Espesor_mm" in str(
                [p.Name for r in e.IsDefinedBy if r.is_a("IfcRelDefinesByProperties")
                 for p in getattr(r.RelatingPropertyDefinition, "HasProperties", [])])]
            check(not ifc_seg or n.TipoRed in ("admision", "expulsion", "impulsion", "retorno") and
                  all("Ø" in (e.Name or "") for e in ifc_seg),
                  f"{name}: sin espesor de chapa en los tramos de panel ({len(ifc_seg)} con espesor: bocas de chapa)")
    else:
        check(cov and covered == len(cov) and fit_cov,
              f"{name}: {len(cov)} aislamientos, todos unidos (a piezas: {len(fit_cov)})")
    from redaire.core.colors import element_category, palette
    from redaire.core.geom3d import plan
    from redaire.core import load_config
    cfg = load_config(objects.CONFIG_PATH)
    pal = palette(cfg)
    solids = [(sol, (0.55, 0.6, 0.65)) for sol in rec.Shape.Solids]
    for n in nets:
        net_c, res = objects.RESULTS[n.Name]
        pl = plan(net_c, res, cfg)
        for key, sh in objects.element_solids(net_c, res, cfg, pl):
            cat = "compuerta" if key[0] == "fit" and pl.fittings[key[1]].kind == "compuerta" else element_category(key, net_c)
            solids += [(sol, pal[cat]) for sol in sh.Solids]
    # ejes de corte y vista en planta a DXF (lo que hace «Exportar vista» con la cámara en planta)
    from redaire.gui import detail
    detail.make_cut((6000.0, 2200.0, z), (6000.0, 3800.0, z), doc)                 # A: impulsión aislada
    cb = detail.make_cut((0.0, -1200.0, z), (0.0, 1200.0, z), doc)                 # B: por el recuperador
    cb.InvertirVista = True
    doc.recompute()
    dxf_path, det = detail.export_view(doc, None, os.path.join(OUT, f"{name}_vista.dxf"))
    txt = open(dxf_path, encoding="cp1252").read()
    lays = ("RA_DET_CONDUCTOS", "RA_DET_AISLAMIENTO", "RA_DET_EQUIPOS", "RA_DET_TERMINALES", "RA_DET_RAYADO",
            "RA_DET_SECCION", "RA_DET_CORTE", "RA_DET_REGISTROS")
    if climaver:                                     # el panel es el conducto: sin capa de aislamiento aparte
        lays = tuple(k for k in lays if k != "RA_DET_AISLAMIENTO")
    n_lay = {k: txt.count("\n" + k + "\n") for k in lays}
    LOG.append(f"DXF vista: {n_lay}")
    LOG.extend(f"  marca {m.num}: {m.text}" for m in det.marks)
    LOG.extend(f"  corte {c.letter}: {c.notes}" for c in det.cuts)
    check(all(n_lay[k] > 0 for k in n_lay), f"DXF de la vista con todas las capas ({dxf_path})")
    check(len(det.cuts) == 2 and (climaver or any("aislamiento" in n for n in det.cuts[0].notes)),
          f"corte A: {det.cuts[0].notes}")
    check(len(det.marks) >= 8, f"{len(det.marks)} marcas en la leyenda")
    from redaire.gui import commands as _cmds               # lámina con cajetín (PDF y DXF) y etiquetas al día
    zs = _cmds.service_zones(doc)
    LOG.extend(f"  {z.ref} {z.owner} {z.purpose} {z.depth:.0f} mm{' PENDIENTE' if z.pending else ''} "
               f"interfiere {z.clashes}" for z in zs)
    check(len(zs) == 1, f"{name}: {len(zs)} zona de mantenimiento del recuperador (lado del cuadro eléctrico)")
    eps = _cmds.equipment_ports(doc)
    LOG.extend(f"  {p.code} {p.owner} {p.name} {p.size} ({p.point[0]:.0f}, {p.point[1]:.0f}, {p.point[2]:.0f})"
               for _, ps in eps for p in ps)
    check(any(p.kind == "electrica" for _, ps in eps for p in ps), f"{name}: conexiones de equipos {len(eps)}")
    sheets = _cmds.plan_sheets(doc, OUT, open_it=False)
    check(bool(sheets) and all(open(p, "rb").read(5) == b"%PDF-" for p in sheets),
          f"{name}: láminas {[os.path.basename(p) for p in sheets or []]}")
    lam = open(sheets[0][:-4] + ".dxf", encoding="cp1252", errors="replace").read() if sheets else ""
    check("RA_PUERTOS_ELEC" in lam, f"{name}: conexiones de equipos en la lámina")
    for p in sheets or []:
        os.replace(p, os.path.join(OUT, f"{name}_lamina.pdf"))
        os.replace(p[:-4] + ".dxf", os.path.join(OUT, f"{name}_lamina.dxf"))
        break
    from redaire.core.bc3 import write_bc3                # presupuesto de las cuatro redes con la tarifa
    from redaire.core.tarifa import from_config
    tar = from_config(cfg)
    items = [(objects.RESULTS[n.Name][1], objects.RESULTS[n.Name][0].settings) for n in nets]
    bc3_path = os.path.join(OUT, f"{name}.bc3")
    n_p = write_bc3(items, bc3_path, f"Ejemplo {name}", tarifa=tar)
    btxt = open(bc3_path, encoding="cp1252", errors="replace").read()
    want = "Puerta de acceso en conducto de lana mineral" if climaver else "Registro de inspección y limpieza"
    check(want in btxt, f"{name}: BC3 con {n_p} partidas y los registros («{want}»)")
    doc.saveAs(os.path.join(OUT, f"{name}.FCStd"))      # para abrirlo en FreeCAD con RedAire
    check(os.path.exists(os.path.join(OUT, f"{name}.FCStd")), f"{name}.FCStd guardado")
    render(solids, os.path.join(OUT, f"{name}.png"),
           [("Detalle: recuperador y arranque de sus cuatro redes", App.BoundBox(-3500, -3300, 2400, 2500, 3300, 3600))])


def export_and_check(doc, net, name, colors, n_damper, detail):
    """Exporta el IFC, lo valida (esquema e IDS), comprueba colores y dibuja el PNG."""
    import FreeCAD as App
    from redaire.gui import bim, objects
    check(net.Estado.startswith("CÁLCULO"), f"ejemplo calculado: {net.Estado}, ΔP crítica {net.PresionCritica:.1f} Pa")
    _, res = objects.RESULTS[net.Name]
    for t in sorted(res.terminals.values(), key=lambda t: t.name):
        LOG.append(f"  {t.name} {t.model} {t.size} Q={t.q:.0f} ΔP={t.dp_terminal} LwA={t.lwa}")
    check(net.Shape.isValid(), f"ejemplo: geometría válida ({len(net.Shape.Solids)} sólidos)")
    bim.make_bim(doc)
    path = os.path.join(OUT, f"{name}.ifc")
    info = bim.export_ifc(doc, path)
    LOG.append(f"IFC: {info}")
    import ifcopenshell
    import ifcopenshell.validate
    f = ifcopenshell.open(path)
    n = {c: len(f.by_type(c)) for c in ("IfcDuctSegment", "IfcDuctFitting", "IfcAirTerminal", "IfcDamper",
                                        "IfcFan", "IfcDistributionPort", "IfcRelConnectsPorts")}
    LOG.append(f"clases: {n}")
    nt = sum(colors.values())
    check(n["IfcAirTerminal"] == nt and n["IfcDamper"] == n_damper,
          f"{name}: {nt} terminales y {n_damper} compuertas")
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f, log)
    errs = [m for m in log.statements if m.get("level") == "error"]
    check(not errs, f"ejemplo: IFC válido ({len(errs)} errores) {errs[:2]}")
    try:
        import ifctester.ids
        spec = ifctester.ids.open(os.path.join(ROOT, "docs", "ids", "redaire.ids"))
        spec.validate(f)
        bad = [s.name for s in spec.specifications if s.status is False]
        for sp in spec.specifications:
            if sp.status is False:
                for r in sp.requirements:
                    for fl in getattr(r, "failures", [])[:3]:
                        LOG.append(f"  IDS {sp.name}: {r.to_string('requirement', sp, r) if hasattr(r, 'to_string') else r} -> {fl}")
        check(not bad, f"ejemplo: cumple el IDS ({bad})")
    except ImportError:
        LOG.append("(sin ifctester)")
    got = info.get("colores", {})
    check(all(got.get(k) == v for k, v in colors.items()), f"{name}: colores por tipo en el IFC {got}")
    from redaire.core.colors import element_category, palette
    from redaire.core.geom3d import plan
    from redaire.core import load_config
    cfg = load_config(objects.CONFIG_PATH)
    net_c, _ = objects.RESULTS[net.Name]
    pl = plan(net_c, res, cfg)
    pairs = objects.element_solids(net_c, res, cfg, pl)
    pal = palette(cfg)
    solids = []
    for key, sh in pairs:
        cat = "compuerta" if key[0] == "fit" and pl.fittings[key[1]].kind == "compuerta" else element_category(key, net_c, res)
        if key[0] == "fit" and pl.fittings[key[1]].subtype == "flexible":
            cat = "flexible"
        solids += [(sol, pal[cat]) for sol in sh.Solids]
    details = detail if isinstance(detail, list) else [detail]
    render(solids, os.path.join(OUT, f"{name}.png"), [(t, App.BoundBox(*b)) for t, b in details])


def _visible_faces(sol, others, eye=None):
    """Caras de ``sol`` que no quedan tapadas por otro sólido pegado a ellas: la cara interior de
    la capa de aislamiento (dentro, el conducto) y la cara del conducto que cubre el aislamiento.
    matplotlib ordena por profundidad media de cada triángulo y, con caras coincidentes, mezcla las
    dos y salen vetas: solo para la imagen del CI, el modelo no cambia."""
    out = []
    for f in sol.Faces:
        try:
            c = f.CenterOfMass
            u, v = f.Surface.parameter(c)
            n = f.normalAt(u, v)
        except Exception:
            out.append(f)
            continue
        if eye is not None and "Plane" in type(f.Surface).__name__:
            out_n = n if sol.isInside(c - n * 2.0, 0.1, True) else n * -1.0    # normal hacia fuera
            if out_n.dot(eye) < -1e-3:
                continue                         # cara plana de espaldas a la cámara
        hidden = False
        for d in (2.0, -2.0):
            q, r = c + n * d, c - n * d
            if not sol.isInside(r, 0.1, True):
                continue                         # r tiene que caer dentro del propio sólido
            for o in others:
                bb = o.BoundBox
                if bb.isInside(q) and o.isInside(q, 0.1, True):
                    hidden = True
                    break
            if hidden:
                break
        if not hidden:
            out.append(f)
    return out


def render(solids, path, details):
    """Vista general y detalle de un difusor (matplotlib, sin pantalla), con los colores por tipo."""
    import FreeCAD as App
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    views = [("Red completa", None, 60.0)] + [(t, b, 8.0) for t, b in details]
    cols_n = 2 if len(views) <= 2 else 3
    rows_n = (len(views) + cols_n - 1) // cols_n
    fig = plt.figure(figsize=(8 * cols_n, 8 * rows_n))
    for i, (title, box, tol) in enumerate(views, 1):
        ax = fig.add_subplot(rows_n, cols_n, i, projection="3d")
        tris, cols = [], []
        shown = [(sol, rgb) for sol, rgb in solids if box is None or sol.BoundBox.intersect(box)]
        el, az = math.radians(28), math.radians(-55)
        eye = App.Vector(math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
        for k, (sol, rgb) in enumerate(shown):
            for fc in _visible_faces(sol, [o for j, (o, _) in enumerate(shown) if j != k], eye):
                pts, faces = fc.tessellate(tol)
                for t in faces:
                    tris.append([(pts[a].x, pts[a].y, pts[a].z) for a in t])
                    cols.append(rgb)
        try:                                         # sombreado por cara, sin aristas de triángulos
            coll = Poly3DCollection(tris, facecolors=cols, linewidth=0, shade=True)
        except TypeError:                            # matplotlib < 3.7
            coll = Poly3DCollection(tris, facecolors=cols, edgecolor="#4a5a68", linewidth=0.03, alpha=0.95)
        ax.add_collection3d(coll)
        bb = box
        if bb is None:
            bb = App.BoundBox()
            for sol, _ in solids:
                bb.add(sol.BoundBox)
        c = ((bb.XMin + bb.XMax) / 2, (bb.YMin + bb.YMax) / 2, (bb.ZMin + bb.ZMax) / 2)
        r = max(bb.XLength, bb.YLength, bb.ZLength) / 2
        ax.set_xlim(c[0] - r, c[0] + r)
        ax.set_ylim(c[1] - r, c[1] + r)
        ax.set_zlim(c[2] - r, c[2] + r)
        ax.set_title(title, fontsize=11)
        ax.view_init(elev=28, azim=-55)
        ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path, dpi=120)


def build_fans():
    """Ventiladores de catálogo con su caja: CVHT en impulsión y CHGT en extracción (zonas y conexiones)."""
    import FreeCAD as App
    import Part
    from redaire.gui import commands, objects
    V = App.Vector
    for fam, model, tipo, dims in (("S&P CVHT", "CVHT-9/9", "impulsion", (783, 759, 592)),
                                   ("S&P CHGT", "CHGT/4-400-6 (300ºC/2h - 400ºC/2h)", "extraccion", (520, 509, 509)),
                                   ("S&P TD-SILENT", "TD-1000/200 SILENT 3V", "impulsion", (568, 327, 264))):
        doc = App.newDocument("Ventilador" + fam.split()[-1].replace("-", ""))
        z = 3000
        for i, (a, b) in enumerate((((0, 0, z), (3000, 0, z)), ((3000, 0, z), (6000, 0, z)),
                                    ((6000, 0, z), (6000, 1500, z)), ((3000, 0, z), (3000, -1500, z)))):
            o = doc.addObject("Part::Feature", f"Eje{i}")
            o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
        src = objects.make_source(V(0, 0, z), doc)
        src.Label = "V-01"
        terms = []
        for k, p in enumerate(((3000, -1500, z), (6000, 1500, z)), 1):   # rejillas al final de cada ramal
            t = objects.make_terminal(V(*p), 600, doc)
            t.Tipo = "rejilla"
            t.Label = f"R-{k:02d}"
            terms.append(t)
        net = commands.auto_calculate(doc, show=False)
        if hasattr(net, "TipoRed"):
            net.TipoRed = tipo
        for t in terms:                         # rejilla de catálogo: con su embocadura al conducto
            t.Modelo = "KOOLAIR 20-DH" if tipo == "impulsion" else "KOOLAIR 20-45-H"
        doc.recompute()
        src.Catalogo = fam
        objects.Source.update_enums(src)
        if model in src.getEnumerationsOfProperty("ModeloVentilador"):
            src.ModeloVentilador = model
        doc.recompute()
        # accesorios de montaje (casillas): uno de boca libre en cada ejemplo, para verlo dibujado
        free = {"S&P CVHT": ["libre", "conducto", "visera"], "S&P CHGT": ["libre", "conducto", "persiana", "visera"],
                "S&P TD-SILENT": ["libre", "conducto", "rejilla"]}[fam]
        opts = list(src.getEnumerationsOfProperty("BocaLibre"))
        check(opts == free, f"{fam}: opciones de la boca libre {opts}")
        src.BocaLibre = {"S&P CVHT": "visera", "S&P CHGT": "persiana", "S&P TD-SILENT": "libre"}[fam]
        if fam == "S&P TD-SILENT":
            src.AccEnderezador = True
        if fam != "S&P CHGT" and hasattr(src, "AccTransicion"):   # transición boca → conducto (opción)
            src.AccTransicion = True
        doc.recompute()
        doc.recompute()
        bb = src.Shape.Solids[0].BoundBox            # la caja; los accesorios van detrás en la compuesta
        got = (round(bb.XLength), round(bb.YLength), round(bb.ZLength))
        acc = list(getattr(src, "AccesoriosMontaje", []))
        LOG.append(f"  accesorios {acc}; sólidos {len(src.Shape.Solids)}")
        want = {"S&P CVHT": ["ACOP RECT F400 9/9 IMP", "4 x PAVZ-60 SH 75", "CVA-9"],
                "S&P CHGT": ["ACOP RECT CHGT/CGT-400 F400", "PER-CR CHGT/CGT-400"],
                "S&P TD-SILENT": ["MCA - 800-1000 S", "MPC-800-1000 S"]}[fam]
        check(all(w in acc for w in want), f"{fam}: accesorios marcados {acc}")
        inline = {"S&P CVHT": 143, "S&P CHGT": 130, "S&P TD-SILENT": 131.5}[fam]
        tr = fam != "S&P CHGT"
        check(any(a.startswith("TR ") for a in acc) == tr, f"{fam}: transición {'marcada' if tr else 'sin marcar'}")
        check((bb.XMax < -inline - 100) if tr else abs(bb.XMax + inline) < 1.0,
              f"{fam}: la caja se retira lo que mide el accesorio en línea ({bb.XMax:.0f} mm)")
        LOG.append(f"{fam}: {getattr(src, 'CajaCatalogo', '')} caja {got}")
        check(got == dims, f"{fam}: caja del catálogo {got} (esperada {dims})")
        check(src.Shape.BoundBox.XMax <= 1.0,
              f"{fam}: cuerpo y accesorios quedan detrás del arranque de la red (XMax {src.Shape.BoundBox.XMax:.0f})")
        touched = [o.Label for o in doc.Objects if "Touched" in o.State]
        check(not touched, f"{fam}: sin objetos pendientes de recalcular tras dibujar la caja {touched}")
        zs = [z_ for z_ in commands.service_zones(doc) if z_.owner in (src.Nombre, src.Label)]
        LOG.extend(f"  {z_.ref} {z_.purpose} {z_.depth:.0f} mm {z_.source}" for z_ in zs)
        check(len(zs) == (2 if "CHGT" in fam else 1), f"{fam}: {len(zs)} zonas de mantenimiento")
        eps = [p for o, ps in commands.equipment_ports(doc) if o is src for p in ps]
        check(any(p.kind == "electrica" for p in eps), f"{fam}: conexión eléctrica del motor")
        bpath = os.path.join(OUT, f"ventilador_{fam.split()[-1]}.bc3")
        btxt = _bc3(net, bpath)
        check(f"Ventilador {fam}" in btxt, f"{fam}: partida del ventilador en el BC3 (RA5, sin precio)")
        check(all(w.split(" x ")[-1] in btxt for w in want), f"{fam}: accesorios en el BC3")
        _, res_ = objects.RESULTS[net.Name]
        emb = [t.name for t in res_.terminals.values() if t.emb_size]
        LOG.append(f"  rejillas {[(t.name, t.model, t.size, t.emb_size) for t in res_.terminals.values()]}")
        check(len(emb) == 2, f"{fam}: las dos rejillas emboquilladas {emb}")
        _fan_pictures(doc, net, src, f"ventilador_{fam.split()[-1]}")


def _fan_pictures(doc, net, src, name):
    """PNG (red + ventilador con sus accesorios) e IFC del ejemplo de ventilador."""
    import FreeCAD as App
    from redaire.core import load_config
    from redaire.core.colors import element_category, palette
    from redaire.core.geom3d import plan
    from redaire.gui import bim, objects
    cfg = load_config(objects.CONFIG_PATH)
    net_c, res = objects.RESULTS[net.Name]
    pl = plan(net_c, res, cfg)
    pal = palette(cfg)
    solids = [(sol, pal[element_category(k, net_c, res)]) for k, sh in objects.element_solids(net_c, res, cfg, pl)
              for sol in sh.Solids]
    sols = src.Shape.Solids
    solids += [(sols[0], pal["equipo"])] + [(x, (0.20, 0.20, 0.22)) for x in sols[1:]]   # accesorios: gris oscuro
    b = src.Shape.BoundBox
    det = App.BoundBox(b.XMin - 300, b.YMin - 300, b.ZMin - 300, b.XMax + 600, b.YMax + 300, b.ZMax + 300)
    render(solids, os.path.join(OUT, f"{name}.png"), [(f"{src.Label}: caja (azul) y accesorios (gris oscuro); rejillas en azul claro", det)])
    try:
        bim.make_bim(doc)
        LOG.append(f"  IFC: {bim.export_ifc(doc, os.path.join(OUT, f'{name}.ifc'))}")
    except Exception as e:
        LOG.append(f"  IFC no exportado: {e}")


def _bc3(net, path):
    """BC3 de una red como lo escribe el botón (con su capítulo de equipos), sin diálogo."""
    from redaire.core.bc3 import write_bc3
    from redaire.gui import objects, panels
    res, net_m = objects.RESULTS[net.Name][1], objects.RESULTS[net.Name][0]
    write_bc3([(res, net_m.settings)], path, "Ejemplo", equipment=panels.bc3_equipment([net]))
    return open(path, encoding="cp1252", errors="replace").read()


def build_fancoil_bc3():
    """Fancoil Daikin FWD de catálogo: partida ud en RA5 del BC3, con velocidad y frío, sin precio."""
    import FreeCAD as App
    import Part
    from redaire.gui import commands, objects
    V = App.Vector
    doc = App.newDocument("FancoilBC3")
    z = 2700
    for i, (a, b) in enumerate((((0, 0, z), (4000, 0, z)), ((4000, 0, z), (4000, 1500, z)))):
        o = doc.addObject("Part::Feature", f"Eje{i}")
        o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
    fc = objects.make_fancoil(V(0, 0, z), doc)
    fc.Label = "FC-01"
    for k, p in enumerate(((2000, 0, z), (4000, 1500, z)), 1):
        t = objects.make_terminal(V(*p), 400, doc)
        t.Label = f"D-{k:02d}"
    net = commands.auto_calculate(doc, show=False)
    fc.CatalogoFancoil = "FWD08AT"
    doc.recompute()
    path = os.path.join(OUT, "fancoil.bc3")
    txt = _bc3(net, path)
    line = next((ln for ln in txt.splitlines() if ln.startswith("~C|RA5.")), "")
    LOG.append(f"  fancoil BC3: {line[:120]}")
    check("Fancoil Daikin" in line, "fancoil: partida en RA5 del BC3")
    check(line.split("|")[4] in ("", "0"), "fancoil: sin precio")
    check("FC-01" in txt and "velocidad" in txt, "fancoil: medición con su rótulo y punto de trabajo")


def build_organizer():
    """Organizador: caras de cada elemento = caras de la red; planta → red → clase IFC; etiquetas al IFC."""
    import FreeCAD as App
    import Part
    from redaire.gui import bim, commands, floors, objects, organizer
    V = App.Vector
    doc = App.newDocument("Organizador")
    p1 = floors.make_floor(doc, "Planta 1", 0.0)
    z = p1.Cota + p1.AlturaInstalacion
    for i, (a, b) in enumerate((((0, 0, z), (4000, 0, z)), ((4000, 0, z), (4000, 2500, z)),
                                ((2000, 0, z), (2000, -2000, z)))):
        o = doc.addObject("Part::Feature", f"Eje{i}")
        o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
        objects.tag_line(o, "impulsion")
    objects.make_source(V(0, 0, z), doc)
    for k, p in enumerate(((4000, 2500, z), (2000, -2000, z)), 1):
        t = objects.make_terminal(V(*p), 500, doc)
        t.Tipo, t.Label = "rejilla", f"R-{k:02d}"
    net = commands.auto_calculate(doc, show=False)
    for t in [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]:
        t.Modelo = "KOOLAIR 20-DH"
    doc.recompute()
    fm = objects.FACE_MAP.get(net.Name, [])
    nf = sum(c for _, _, c, _, _, _ in fm)
    check(fm and nf == len(net.Shape.Faces), f"organizador: caras por elemento {nf} = caras de la red {len(net.Shape.Faces)}")
    tree = organizer.floors_tree(doc)
    groups = [g.info for g in tree[0].children[0].children] if tree and tree[0].children else []
    LOG.append(f"  organizador: {tree[0].label if tree else '-'} → {groups}")
    check({"IfcFan", "IfcAirTerminal", "IfcDuctSegment", "IfcDuctFitting"} <= set(groups),
          "organizador: planta → red → clases IFC")
    t1 = doc.getObjectsByLabel("R-01")[0]
    organizer.set_tags(t1, ["Fase 1"])
    organizer.set_tags(net, ["Zona A"])
    bim.make_bim(doc)
    path = os.path.join(OUT, "organizador.ifc")
    bim.export_ifc(doc, path)
    txt = open(path, encoding="utf-8", errors="replace").read()
    check("Fase 1" in txt and "Zona A" in txt, "organizador: etiquetas libres en el IFC")
    # escenas → láminas: una por escena, con su nombre; una escena con la red oculta no da lámina
    from redaire.gui import commands as _c
    organizer.save_scene(doc, {"nombre": "Impulsión P1", "camara": "", "planta": "Planta 1", "ocultos": [],
                               "estilo": "velocidad", "rayosx": False})
    organizer.save_scene(doc, {"nombre": "Vacía", "camara": "", "planta": "Planta 1", "ocultos": [net.Name],
                               "estilo": "tipo", "rayosx": False})
    pdfs = _c.plan_sheets(doc, OUT, open_it=False, scenes=organizer.scenes(doc))
    LOG.append(f"  láminas de escenas: {[os.path.basename(x) for x in pdfs or []]}")
    dxf = (pdfs or [""])[0][:-4] + ".dxf"
    check(pdfs and len(pdfs) == 1 and "escena_Impulsi" in pdfs[0], "escenas: una lámina por escena con redes")
    check(os.path.exists(dxf) and "Impulsión P1" in open(dxf, encoding="cp1252", errors="replace").read(),
          "escenas: el nombre de la escena en el cajetín")
    # componentes: guardar la rama con su terminal e insertarla en otra planta
    import tempfile
    from redaire.gui import components
    components.library_dir = lambda d=tempfile.mkdtemp(): d
    p2 = floors.make_floor(doc, "Planta 2", 3500.0)
    sel = [doc.getObject("Eje2"), doc.getObjectsByLabel("R-02")[0]]
    cpath = components.save(doc, sel, "Rama tipo")
    made = components.insert(doc, components.load(cpath), 9000.0, 0.0, p2.Cota)
    doc.recompute()
    zs = sorted({round(v.Point.z) for m in made if not objects.proxy_type(m) for v in m.Shape.Vertexes})
    LOG.append(f"  componente: {[m.Label for m in made]} a z {zs}")
    check(len(made) == 2 and zs == [round(z + 3500)], "componentes: insertado en la planta 2 a su altura")


def build_balance():
    """Equilibrado: boca KVE cercana con apertura y compuerta CR dibujada; el exceso queda en tolerancia."""
    import FreeCAD as App
    import Part
    from redaire.core.balance import balance
    from redaire.gui import balance_tool, commands, objects
    V = App.Vector
    doc = App.newDocument("Equilibrado")
    z = 2800
    for i, (a, b) in enumerate((((0, 0, z), (3000, 0, z)), ((3000, 0, z), (3000, 1500, z)),
                                ((3000, 0, z), (28000, 0, z)))):
        o = doc.addObject("Part::Feature", f"Eje{i}")
        o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
        objects.tag_line(o, "extraccion")
    objects.make_source(V(0, 0, z), doc)
    for k, p in enumerate(((3000, 1500, z), (28000, 0, z)), 1):
        t = objects.make_terminal(V(*p), 150, doc, kind="boca")
        t.Label, t.Modelo = f"B-0{k}", "KOOLAIR KVE"
        t.Medida = "KVE-125"
    net = commands.auto_calculate(doc, show=False)
    before = balance(objects.RESULTS[net.Name][1])
    out = balance_tool.run(doc)
    net = commands._networks(doc)[0]
    after = balance(objects.RESULTS[net.Name][1])
    LOG.append(f"  equilibrado: antes {[(i.terminal, round(i.excess, 1), i.action) for i in before.items]}; "
               f"después {[(i.terminal, round(i.excess, 1)) for i in after.items]}; estado {net.Estado}")
    check([d.Label for d in out["compuertas"]] == ["CR-B-01"], "equilibrado: compuerta CR-B-01 dibujada")
    check(all(i.excess <= after.tolerance + 1.0 for i in after.items), "equilibrado: excesos dentro de tolerancia")
    path = commands.calculate_and_report(doc, os.path.join(OUT, "equilibrado.html"), open_it=False)
    check(path and "Equilibrado" in open(path, encoding="utf-8").read(), "equilibrado: tabla en el informe")
    # openBIM: dos exportaciones con un recálculo entre medias → los mismos GlobalId; planta con su cota; IDS
    import ifcopenshell
    from redaire.gui import bim, floors
    floors.make_floor(doc, "Planta 1", 0.0)
    gids = []
    for k in range(2):
        commands.auto_calculate(doc, show=False)
        bim.make_bim(doc)
        p = os.path.join(OUT, f"equilibrado_v{k}.ifc")
        info = bim.export_ifc(doc, p)
        f = ifcopenshell.open(p)
        gids.append(sorted(e.GlobalId for e in f.by_type("IfcElement") if not e.is_a("IfcDistributionPort")))
        st = f.by_type("IfcBuildingStorey")
    LOG.append(f"  openBIM: {len(gids[0])} elementos; estables {info.get('globalid_estables')}; IDS {info.get('ids')}")
    check(gids[0] == gids[1] and len(gids[0]) > 5, "openBIM: los mismos GlobalId en dos exportaciones")
    check(st and st[0].Elevation is not None, "openBIM: la planta lleva su cota (Elevation)")
    check(info.get("ids", {}).get("ok") in (True, None), f"openBIM: IDS desde RedAire {info.get('ids')}")
    doc.saveAs(os.path.join(OUT, "equilibrado.FCStd"))


def _clash_dxf(path):
    """DXF (mm): muro en x = 8000, pilar 400x400 en (4000, 0) y viga 300 de ancho en x = 12000."""
    def ent(kind, *pairs):
        return f"0\n{kind}\n" + "".join(f"{c}\n{v}\n" for c, v in pairs)

    def rect(layer, x0, y0, x1, y1):
        return ent("LWPOLYLINE", (8, layer), (90, 4), (70, 1), (10, x0), (20, y0), (10, x1), (20, y0),
                   (10, x1), (20, y1), (10, x0), (20, y1))
    body = (ent("LINE", (8, "MUROS"), (10, 8000), (20, -3000), (11, 8000), (21, 3000))
            + ent("LINE", (8, "SECTOR EI90"), (10, 10000), (20, -3000), (11, 10000), (21, 3000))
            + rect("PILARES", 3800, -200, 4200, 200) + rect("VIGAS", 11850, -3000, 12150, 3000))
    with open(path, "w", encoding="utf-8") as f:
        f.write("0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n"
                f"0\nSECTION\n2\nENTITIES\n{body}0\nENDSEC\n0\nEOF\n")


def build_clash():
    """Interferencias: conducto por un pilar y bajo una viga, cruce con otra red y paso de muro."""
    import FreeCAD as App
    import Part
    from redaire.gui import clash_tool, commands, floors, objects
    V = App.Vector
    doc = App.newDocument("Interferencias")
    path = os.path.join(OUT, "interferencias.dxf")
    _clash_dxf(path)
    f = floors.make_floor(doc, "Planta 1", 0.0, 2800, 2600)
    floors.import_dxf(f, path, "mm")
    floors.make_floor(doc, "Planta 2", 3200.0)
    clash_tool.ensure_floor_props(f)
    f.CantoVigas = 600                          # fondo de viga a 2600: el conducto a 2800 choca
    z = 2800
    for i, (a, b, sysk) in enumerate((((0, 0, z), (15000, 0, z), "impulsion"),
                                      ((6000, -4000, z), (6000, 4000, z), "extraccion"))):
        o = doc.addObject("Part::Feature", f"Eje{i}")
        o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
        objects.tag_line(o, sysk)
    objects.make_source(V(0, 0, z), doc)
    t = objects.make_terminal(V(15000, 0, z), 900, doc)
    t.Tipo, t.Label = "rejilla", "R-01"
    s2 = objects.make_source(V(6000, -4000, z), doc)
    s2.Label = "V-02"
    t2 = objects.make_terminal(V(6000, 4000, z), 600, doc)
    t2.Tipo, t2.Label = "rejilla", "R-02"
    commands.auto_calculate(doc, show=False)
    LOG.append("  redes: " + "; ".join(f"{n.Label}: {[o.Label for o in objects.auto_lines(doc, n)]}"
                                       for n in commands._networks(doc)))
    rep = clash_tool.run(doc)
    kinds = sorted({c.b.kind for c in rep.clashes} | {c.a.kind + "-" + c.b.kind for c in rep.clashes
                                                     if c.b.kind == "conducto"})
    LOG.append(f"  interferencias: {[c.text for c in rep.clashes]}; muros {[(w.duct.name, w.hole) for w in rep.walls]}")
    check("pilar" in kinds and "viga" in kinds and "conducto-conducto" in kinds,
          f"interferencias: pilar, viga y cruce de redes ({kinds})")
    check(len(rep.walls) == 1, f"interferencias: un paso de muro ({len(rep.walls)})")
    check(len(commands._networks(doc)) == 2, "plantilla DXF de solo líneas rectas: la planta no entra como eje")
    csv = clash_tool.write_csv(doc, rep, os.path.join(OUT, "interferencias.csv"))
    check("PASOS DE MURO" in open(csv, encoding="utf-8-sig").read(), "interferencias: CSV")
    bcfp = clash_tool.write_bcf(doc, rep, os.path.join(OUT, "interferencias.bcfzip"))
    from redaire.core import bcf as _bcf
    titles = _bcf.read_titles(bcfp)
    import zipfile
    with zipfile.ZipFile(bcfp) as z:
        n_comp = sum(z.read(n).decode().count("IfcGuid=") for n in z.namelist() if n.endswith(".bcfv"))
    check(len(titles) == len(rep.clashes) + len(rep.walls) and n_comp >= len(rep.clashes),
          f"BCF: {len(titles)} incidencias con {n_comp} GlobalId")
    g = next((o for o in doc.Objects if getattr(o, clash_tool.MARKS, False)), None)
    check(g is not None and len(g.Group) == len(rep.clashes), "interferencias: marcas rojas")
    # sectorización: el muro «SECTOR EI90» pide compuerta cortafuegos EI 90 (i↔o); ΔP de la KOOLAIR a su medida
    from redaire.gui import fire_tool
    out = fire_tool.run(doc)
    cf = out["compuertas"]
    LOG.append(f"  sectorización: {[(c.duct, c.element, c.rating) for c in out['cruces']]}; {[d.Label for d in cf]}")
    check(len(cf) == 1 and cf[0].ResistenciaFuego == "EI 90 (i↔o)", "sectorización: compuerta CF-01 EI 90")
    imp = next(n for n in commands._networks(doc) if "Impul" in n.Label)
    check("INCOMPLETO" not in imp.Estado and "KOOLAIR FD" in (objects.RESULTS[imp.Name][1].fittings[next(
        k for k, f in objects.RESULTS[imp.Name][1].fittings.items() if f.subtype == "compuerta cortafuegos")].detail),
          f"sectorización: la compuerta toma la ΔP de la KOOLAIR FDR-3G/FDS-3G ({imp.Estado})")
    check(not fire_tool.run(doc)["compuertas"], "sectorización: no se duplica")
    cf[0].Perdida = 35.0
    doc.recompute()
    commands.auto_calculate(doc, show=False)
    imp = next(n for n in commands._networks(doc) if "Impul" in n.Label)
    check("INCOMPLETO" not in imp.Estado, f"sectorización: con la ΔP de la ficha se completa ({imp.Estado})")
    doc.saveAs(os.path.join(OUT, "interferencias.FCStd"))


def build_garage():
    """Ambiente garaje: sótano de 20 plazas y 550 m², dos redes de extracción con CHGT, reparto y CTE."""
    import FreeCAD as App
    import Part
    from redaire.gui import ambientes, commands, floors, objects
    V = App.Vector
    doc = App.newDocument("Garaje")
    f = floors.make_floor(doc, "Sótano -1", -3200.0, 2700, 2500)
    floors.make_floor(doc, "Planta baja", 0.0)
    ambientes.apply(doc, "garaje")
    f.Plazas, f.SuperficieUtil, f.AlturaLibre = 20, 550.0, 2900.0
    z = -3200.0 + 2700.0
    for r, y in enumerate((0.0, 12000.0)):            # dos redes, tres rejillas cada una, a 9 m
        o = doc.addObject("Part::Feature", f"Eje{r}")
        o.Shape = Part.LineSegment(V(0, y, z), V(27000, y, z)).toShape()
        objects.tag_line(o, "extraccion")
        net = objects.make_network([o], doc)
        net.TipoRed, net.Label = "extraccion", f"Red garaje {r + 1}"
        s = objects.make_source(V(0, y, z), doc)
        s.Label = f"V-0{r + 1}"
        for k, x in enumerate((9000.0, 18000.0, 27000.0)):
            t = objects.make_terminal(V(x, y, z), 500, doc)
            t.Tipo, t.Label = "rejilla", f"R-{r}{k}"
    commands.auto_calculate(doc, show=False)
    for n in commands._networks(doc):
        src = n.Proxy._source_obj
        src.Catalogo = "S&P CHGT"
    LOG.append("  garaje: redes " + str([(n.Label, getattr(n, "Planta", ""), n.Estado)
                                          for n in commands._networks(doc)]))
    out = ambientes.distribute_garage(doc)
    LOG.append(f"  garaje: reparto {out}")
    check(out.get("Sótano -1", (0, 0))[0] == 6 and out["Sótano -1"][1] == 1800.0,
          "garaje: 6 aberturas × 1800 m³/h (150 l/s·plaza × 20)")
    reps = ambientes.check_garage(doc)
    st = {c.item: c.state for c in reps[0].checks}
    LOG.append("  garaje: " + "; ".join(f"{c.item} {c.state}" for c in reps[0].checks))
    check(st.get("Caudal de extracción") == "CUMPLE" and st.get("Redes de conductos de extracción en la planta") == "CUMPLE",
          "garaje: caudal y dos redes")
    check(st.get("Aberturas de extracción") == "CUMPLE", "garaje: 6 aberturas para 550 m²")
    check(st.get("Separación entre aberturas de extracción más próximas") == "CUMPLE",
          "garaje: aberturas a 9 m (< 10 m)")
    check(st.get("Aberturas de extracción cerca del techo") == "CUMPLE", "garaje: rejillas a 0,2 m del techo")
    check(all(st.get(f"Ventilador V-0{i}") == "CUMPLE" for i in (1, 2)), "garaje: CHGT 400ºC/2h cumple F300 60")
    path = ambientes.report_html(doc, reps, os.path.join(OUT, "garaje_CTE.html"))
    check("CUMPLE" in open(path, encoding="utf-8").read(), "garaje: informe HTML")
    doc.saveAs(os.path.join(OUT, "garaje.FCStd"))


def _garage_dxf(path):
    """DXF (mm) del sótano de ejemplo: 40 x 25 m, muro perimetral, pilares y 40 plazas de 2,5 x 5 m."""
    def ent(kind, *pairs):
        return f"0\n{kind}\n" + "".join(f"{c}\n{v}\n" for c, v in pairs)

    def rect(layer, x0, y0, x1, y1):
        return ent("LWPOLYLINE", (8, layer), (90, 4), (70, 1), (10, x0), (20, y0), (10, x1), (20, y0),
                   (10, x1), (20, y1), (10, x0), (20, y1))
    body = rect("MUROS", 0, 0, 40000, 25000) + rect("MUROS", -300, -300, 40300, 25300)
    body += rect("RAMPA", 36000, 25300, 39500, 31000)
    for x in (7500, 15000, 22500, 30000):
        for y in (5000, 10000, 15000, 20000):
            body += rect("PILARES", x - 200, y - 200, x + 200, y + 200)
    k = 0
    for y0, y1, xs in ((0, 5000, range(16)), (20000, 25000, range(14)), (10000, 15000, range(2, 12))):
        for i in xs:
            body += rect("PLAZAS", i * 2500, y0, (i + 1) * 2500, y1)
            k += 1
            body += ent("TEXT", (8, "PLAZAS"), (10, i * 2500 + 900), (20, (y0 + y1) / 2), (40, 400), (1, k))
    with open(path, "w", encoding="utf-8") as f:
        f.write("0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n"
                f"0\nSECTION\n2\nENTITIES\n{body}0\nENDSEC\n0\nEOF\n")
    return k


def build_garage_project():
    """Proyecto de ejemplo completo de garaje: 40 plazas, 1000 m², dos redes de extracción y una de admisión."""
    import FreeCAD as App
    import Part
    from redaire.core import load_config
    from redaire.core.colors import element_category, palette
    from redaire.core.geom3d import plan
    from redaire.gui import ambientes, bim, clash_tool, commands, floors, objects
    V = App.Vector
    doc = App.newDocument("GarajeEjemplo")
    dxf = os.path.join(OUT, "garaje_ejemplo_arquitectura.dxf")
    n_plazas = _garage_dxf(dxf)
    f = floors.make_floor(doc, "Sótano -1", -3200.0, 2600, 2600)
    floors.import_dxf(f, dxf, "mm")
    floors.make_floor(doc, "Planta baja", 0.0)
    ambientes.apply(doc, "garaje")
    f.Plazas, f.SuperficieUtil, f.AlturaLibre = n_plazas, 1000.0, 2900.0
    z = -3200.0 + 2600.0                                  # eje de conductos a 0,3 m del techo
    redes = []
    # extracción: dos redes por los pasillos (y = 7,5 y 17,5 m), cinco rejillas cada 8 m; CHGT F400
    for r, y in enumerate((7500.0, 17500.0)):
        o = doc.addObject("Part::Feature", f"EjeExt{r}")
        o.Shape = Part.LineSegment(V(2000, y, z), V(36000, y, z)).toShape()
        objects.tag_line(o, "extraccion")
        net = objects.make_network([o], doc)
        net.TipoRed, net.Label, net.Forma = "extraccion", f"Extracción {r + 1}", "rectangular"
        s = objects.make_source(V(2000, y, z), doc)
        s.Label = f"VE-0{r + 1}"
        for k, x in enumerate((4000.0, 12000.0, 20000.0, 28000.0, 36000.0)):
            t = objects.make_terminal(V(x, y, z), 600, doc)
            t.Tipo, t.Label = "rejilla", f"RE-{r + 1}{k + 1}"
        redes.append((net, s))
    # admisión mecánica: una red por el centro (y = 12,5 m), diez rejillas (1 por cada 100 m²)
    o = doc.addObject("Part::Feature", "EjeAdm")
    o.Shape = Part.LineSegment(V(38000, 12500, z), V(2000, 12500, z)).toShape()
    objects.tag_line(o, "admision")
    net = objects.make_network([o], doc)
    net.TipoRed, net.Label, net.Forma = "admision", "Admisión", "rectangular"
    s = objects.make_source(V(38000, 12500, z), doc)
    s.Label = "VA-01"
    adm = []
    for k in range(10):
        t = objects.make_terminal(V(2000 + k * 3800.0, 12500, z), 500, doc)
        t.Tipo, t.Label = "rejilla", f"RA-{k + 1:02d}"
        adm.append(t)
    redes.append((net, s))
    commands.auto_calculate(doc, show=False)
    for net, s in redes:
        s.Catalogo = "S&P CHGT"
        objects.Source.update_enums(s)
    doc.recompute()
    for net, s in redes:                                   # boca libre de los ventiladores: persiana
        if hasattr(s, "BocaLibre") and "persiana" in (s.getEnumerationsOfProperty("BocaLibre") or []):
            s.BocaLibre = "persiana"
    LOG.append("  garaje ejemplo: ventiladores " + str([(s.Label, getattr(s, "ModeloVentilador", ""),
                                                        hasattr(s, "BocaLibre")) for _, s in redes]))
    for t in [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]:
        t.Modelo = "KOOLAIR 20-DH" if t.Label.startswith("RA") else "KOOLAIR 22-5"   # 2160 m³/h: 22-5
    doc.recompute()
    out = ambientes.distribute_garage(doc)                 # 150 l/s·plaza (control de humo)
    q_ext = n_plazas * 150.0
    for t in adm:                                         # admisión: 100 l/s·plaza (≤ 120), menos que la extracción
        t.Caudal = math.ceil(n_plazas * 100.0 * 3.6 / len(adm) / 10.0) * 10.0
    doc.recompute()
    commands.auto_calculate(doc, show=False)
    LOG.append(f"  garaje ejemplo: {n_plazas} plazas, reparto {out}")
    LOG.append("  garaje ejemplo: " + "; ".join(f"{n.Label} {n.Estado} {getattr(s, 'ModeloVentilador', '')}"
                                                 for n, s in redes))
    for n, s in redes:
        res_ = objects.RESULTS[n.Name][1]
        fs = getattr(res_, "fan_selection", None)
        LOG.append(f"  {n.Label}: q {res_.q_total} dp {getattr(res_, 'dp_critical', '')} "
                   f"ventilador {getattr(fs, 'model', None)}; avisos {list(res_.warnings)[:8]}")
    check(out.get("Sótano -1", (0, 0, 0))[0] == 10 and abs(out["Sótano -1"][2] - q_ext) < 1,
          f"garaje ejemplo: 10 rejillas de extracción para {q_ext:.0f} l/s")
    reps = ambientes.check_garage(doc)
    st = {c.item: c.state for c in reps[0].checks}
    LOG.append("  garaje ejemplo: " + "; ".join(f"{c.item} {c.state}" for c in reps[0].checks))
    for item in ("Caudal de extracción", "Aberturas de extracción", "Separación entre aberturas de extracción más próximas",
                 "Aberturas de extracción cerca del techo", "Redes de conductos de extracción en la planta"):
        check(st.get(item) == "CUMPLE", f"garaje ejemplo: {item} {st.get(item)}")
    check(not [k for k, v in st.items() if v == "NO CUMPLE"], "garaje ejemplo: nada NO CUMPLE")
    check(all(st.get(f"Ventilador {s.Label}") == "CUMPLE" for _, s in redes), "garaje ejemplo: ventiladores CHGT F300 60")
    check(all("INCOMPLETO" not in n.Estado for n, _ in redes), "garaje ejemplo: las tres redes calculadas")
    ambientes.report_html(doc, reps, os.path.join(OUT, "garaje_ejemplo_CTE.html"))
    rep = clash_tool.run(doc)
    LOG.append(f"  garaje ejemplo: interferencias {[c.text for c in rep.clashes]}")
    check(not rep.clashes, f"garaje ejemplo: sin interferencias con pilares ({len(rep.clashes)})")
    sheets = commands.plan_sheets(doc, OUT, open_it=False)
    for p in sheets or []:
        os.replace(p, os.path.join(OUT, "garaje_ejemplo_lamina.pdf"))
        os.replace(p[:-4] + ".dxf", os.path.join(OUT, "garaje_ejemplo_lamina.dxf"))
        break
    check(bool(sheets), "garaje ejemplo: lámina PDF y DXF")
    lam = open(os.path.join(OUT, "garaje_ejemplo_lamina.dxf"), encoding="cp1252", errors="replace").read()
    check("Ventilación de garaje" in lam and "VE-01" in lam, "garaje ejemplo: título y nombres de los ventiladores")
    from redaire.core.bc3 import write_bc3
    from redaire.gui import panels
    nets = [n for n, _ in redes]
    write_bc3([(objects.RESULTS[n.Name][1], objects.RESULTS[n.Name][0].settings) for n in nets],
              os.path.join(OUT, "garaje_ejemplo.bc3"), "Garaje ejemplo", equipment=panels.bc3_equipment(nets))
    try:
        bim.make_bim(doc)
        LOG.append(f"  IFC: {bim.export_ifc(doc, os.path.join(OUT, 'garaje_ejemplo.ifc'))}")
    except Exception as e:
        LOG.append(f"  IFC no exportado: {e}")
    cfg = load_config(objects.CONFIG_PATH)
    pal = palette(cfg)
    solids = []
    for n, s in redes:
        net_c, res = objects.RESULTS[n.Name]
        pl = plan(net_c, res, cfg)
        solids += [(sol, pal[element_category(k, net_c, res)])
                   for k, sh in objects.element_solids(net_c, res, cfg, pl) for sol in sh.Solids]
        sols = s.Shape.Solids
        solids += [(sols[0], pal["equipo"])] + [(x, (0.20, 0.20, 0.22)) for x in sols[1:]]
    render(solids, os.path.join(OUT, "garaje_ejemplo.png"),
           [("Detalle: VE-01 con persiana y primera rejilla", App.BoundBox(-500, 6000, -1500, 6000, 9000, 0))])
    doc.saveAs(os.path.join(OUT, "garaje_ejemplo.FCStd"))


def build_garage_plano():
    """Garaje como el plano de un garaje real (sótano -1): 30 plazas, Su 1020,65 m², H 3,26 m,
    18 rejillas de 900 m³/h en dos redes y admisión natural con 1,53 m² de huecos. RedAire debe dar los
    caudales del plano: HS 12.960, SI 16.200 (elegido), OCAS 23.291 y REBT 15.310 m³/h."""
    import FreeCAD as App
    import Part
    from redaire.gui import ambientes, commands, floors, objects
    V = App.Vector
    doc = App.newDocument("GarajeTipoPlano")
    dxf = os.path.join(OUT, "garaje_plano_arquitectura.dxf")
    with open(dxf, "w", encoding="utf-8") as fh:
        fh.write("0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n"
                 "0\nLWPOLYLINE\n8\nMUROS\n90\n4\n70\n1\n10\n0\n20\n0\n10\n41000\n20\n0\n10\n41000\n20\n24900\n"
                 "10\n0\n20\n24900\n0\nENDSEC\n0\nEOF\n")
    f = floors.make_floor(doc, "Sótano -1", -3600.0, 2960, 2960)
    floors.import_dxf(f, dxf, "mm")
    floors.make_floor(doc, "Planta baja", 0.0)
    ambientes.apply(doc, "garaje")
    f.Plazas, f.SuperficieUtil, f.AlturaLibre, f.HuecosAdmisionM2 = 30, 1020.65, 3260.0, 1.53
    z = -3600.0 + 2960.0
    redes = []
    for r, y in enumerate((6000.0, 18000.0)):
        o = doc.addObject("Part::Feature", f"EjeR{r + 1}")
        o.Shape = Part.LineSegment(V(1500, y, z), V(39000, y, z)).toShape()
        objects.tag_line(o, "extraccion")
        net = objects.make_network([o], doc)
        net.TipoRed, net.Label, net.Forma = "extraccion", f"R{r + 1} Extracción", "rectangular"
        s = objects.make_source(V(1500, y, z), doc)
        s.Label = f"EX-0{r + 1}"
        for k in range(9):
            t = objects.make_terminal(V(3000 + k * 4500.0, y, z), 300, doc)
            t.Tipo, t.Label = "rejilla", f"R{r + 1}-EX-01-{k + 1}"
        redes.append((net, s))
    commands.auto_calculate(doc, show=False)
    for net, s in redes:
        s.Catalogo = "S&P CHGT"
        objects.Source.update_enums(s)
    for t in [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]:
        t.Modelo = "KOOLAIR 20-45-H"
    doc.recompute()
    out = ambientes.distribute_garage(doc)
    LOG.append(f"  garaje_plano: reparto {out}")
    check(out.get("Sótano -1", (0, 0))[:2] == (18, 900.0), "garaje_plano: 18 rejillas × 900 m³/h como el plano")
    sizes = {t.Medida for t in doc.Objects if objects.proxy_type(t) == "RedAire_Terminal"}
    check(len(sizes) == 1, f"garaje_plano: una sola medida de rejilla {sizes}")
    for n, _ in redes:
        res_ = objects.RESULTS[n.Name][1]
        mid = [t.name for t in res_.terminals.values() if t.emb_size and not t.name.endswith("-9")]
        check(not mid, f"garaje_plano: rejillas en línea sin embocadura {mid}")
    from redaire.core import garage as gar
    cs = {c.key: round(c.q_ls * 3.6) for c in gar.criteria(ambientes._floor_data(f)) if c.key != "UNE 100166"}
    LOG.append(f"  garaje_plano: criterios {cs}")
    check(cs == {"CTE DB-HS": 12960, "CTE DB-SI": 16200, "OCAS": 23291, "REBT": 15310},
          "garaje_plano: caudales HS, SI, OCAS y REBT del plano")
    reps = ambientes.check_garage(doc)
    st = {c.item: c.state for c in reps[0].checks}
    LOG.append("  garaje_plano: " + "; ".join(f"{c.item} {c.state}" for c in reps[0].checks))
    check(st.get("Huecos de admisión natural (superficie útil)") == "CUMPLE", "garaje_plano: 1,53 m² ≥ 1,44 m²")
    check(not [k for k, v in st.items() if v == "NO CUMPLE"], "garaje_plano: nada NO CUMPLE")
    ambientes.report_html(doc, reps, os.path.join(OUT, "garaje_plano_CTE.html"))
    try:
        LOG.append(f"  garaje_plano: ambiente {ambientes.current(doc)!r}; cuadro {ambientes.sheet_table(doc, 'Sótano -1')}")
    except Exception as e:
        LOG.append(f"  garaje_plano: cuadro ERROR {e!r}")
    sheets = commands.plan_sheets(doc, OUT, open_it=False)
    LOG.append(f"  garaje_plano: láminas {sheets}")
    for p in sheets or []:
        os.replace(p, os.path.join(OUT, "garaje_plano_lamina.pdf"))
        os.replace(p[:-4] + ".dxf", os.path.join(OUT, "garaje_plano_lamina.dxf"))
        break
    lam = open(os.path.join(OUT, "garaje_plano_lamina.dxf"), encoding="cp1252", errors="replace").read()
    check("CAUDALES GARAJE" in lam and "criterio elegido" in lam and "23.291" in lam,
          "garaje_plano: cuadro de caudales en la lámina")
    doc.saveAs(os.path.join(OUT, "garaje_plano.FCStd"))


def build_lineales():
    """Difusores lineales DF-LIT-E-4.0 con plenum PFL-RL y una boca KVE, todos con flexible (Biflex)."""
    import FreeCAD as App
    import Part
    from redaire.gui import commands, objects
    V = App.Vector
    doc = App.newDocument("EjemploLineales")
    z, zt = 3000, 2600
    segs = [((0, 0, z), (6500, 0, z)), ((2000, 0, z), (2000, 0, zt)), ((4500, 0, z), (4500, 0, zt)),
            ((6500, 0, z), (6500, 0, zt)), ((3200, 0, z), (3200, 900, z)), ((3200, 900, z), (3200, 900, zt))]
    for i, (a, b) in enumerate(segs):
        o = doc.addObject("Part::Feature", f"Eje{i}")
        o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
    objects.make_source(V(0, 0, z), doc).Label = "UTA-06"
    for name, p, q, model, kind in (("DL-01", (2000, 0, zt), 260, "KOOLAIR DF-LIT-E-4.0", "difusor lineal"),
                                    ("DL-02", (4500, 0, zt), 260, "KOOLAIR DF-LIT-E-4.0", "difusor lineal"),
                                    ("DL-03", (6500, 0, zt), 260, "KOOLAIR DF-LIT-E-4.0", "difusor lineal"),
                                    ("B-01", (3200, 900, zt), 120, "KOOLAIR KVE (impulsión)", "boca")):
        t = objects.make_terminal(V(*p), q, doc, kind=kind)
        t.Modelo, t.Label = model, name
    net = commands.auto_calculate(doc, show=False)
    net.Planta, net.Circuito = "Planta 1", "UTA-06"
    doc.recompute()
    _, res = objects.RESULTS[net.Name]
    flex = [s for s in res.segments.values() if s.material == "flexible"]
    LOG.extend(f"  {s.id} flexible {s.section.label()} {s.length:.2f} m" for s in flex)
    check(len(flex) >= 4, f"lineales: {len(flex)} tramos de flexible (3 difusores lineales y 1 boca)")
    check(all(abs(s.section.a - (125.0 if s.q <= 120 else 160.0)) < 1 for s in flex),
          "lineales: flexibles del Ø de la boca del plenum / de la boca")
    export_and_check(doc, net, "ejemplo_lineales", {"difusor": 3, "rejilla": 1}, n_damper=0,
                     detail=("Detalle: difusores lineales DF-LIT-E-4.0 con plenum y boca KVE, con flexible",
                             (1000, -1000, 1900, 7200, 1400, 3300)))
    doc.saveAs(os.path.join(OUT, "ejemplo_lineales.FCStd"))
    # copiar toda la zona a otra planta (como EasyDuct): misma altura sobre el suelo
    from redaire.gui import copy_area, floors
    p1 = floors.make_floor(doc, "Planta 1", 0.0)
    p2 = floors.make_floor(doc, "Planta 2", 3500.0)
    sel = [o for o in doc.Objects if copy_area.is_line(o) or objects.proxy_type(o) in copy_area.KINDS]
    made, dz = copy_area.run(doc, sel, 1000.0, 0.0, p2)
    doc.recompute()
    terms = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]
    nets = [n for n in commands._networks(doc) if n.Name in objects.RESULTS]
    LOG.append(f"  copia: {len(made)} objetos, dz {dz:.0f}; terminales {sorted(t.Label for t in terms)}; "
               f"redes {[(n.Label, n.Estado[:60]) for n in commands._networks(doc)]}")
    check(dz == 3500.0 and len(terms) == 8, f"copia a la planta 2: {len(terms)} terminales, dz {dz:.0f}")
    check(len(nets) == 2 and all(n.Estado.startswith("CÁLCULO") for n in nets), "copia: dos redes calculadas")
    up = [t for t in terms if abs(t.Placement.Base.z - 6100.0) < 1.0]
    check(len(up) == 4 and {t.Modelo for t in up} == {"KOOLAIR DF-LIT-E-4.0", "KOOLAIR KVE (impulsión)"},
          "copia: terminales a 2,6 m sobre la planta 2 con su modelo")
    check(p1 is not None, "plantas creadas")


def build_svc():
    """Rejillas 21-SVC en la pared de un conducto circular (como las pone el imán), dos enfrentadas en la misma
    te (cruz, como la extracción de garaje a dos caras) y una al final."""
    import FreeCAD as App
    import Part
    from redaire.gui import commands, objects
    V = App.Vector
    doc = App.newDocument("EjemploSVC")
    z = 3000
    segs = [((0, 0, z), (8000, 0, z)), ((2000, 0, z), (2000, 260, z)), ((4000, 0, z), (4000, -260, z)),
            ((6000, 0, z), (6000, 260, z)), ((2000, 0, z), (2000, -260, z))]       # R-05 enfrente de R-01 (cruz)
    for i, (a, b) in enumerate(segs):
        o = doc.addObject("Part::Feature", f"Eje{i}")
        o.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
    objects.make_source(V(0, 0, z), doc).Label = "UTA-07"
    for k, p in enumerate(((2000, 260, z), (4000, -260, z), (6000, 260, z), (8000, 0, z), (2000, -260, z)), 1):
        t = objects.make_terminal(V(*p), 300, doc, kind="rejilla")
        t.Modelo, t.Label = "KOOLAIR 21-SVC", f"R-{k:02d}"
    net = commands.auto_calculate(doc, show=False)
    net.Planta, net.Circuito = "Planta 1", "UTA-07"
    doc.recompute()
    from redaire.core.termgeo import plan_terminals
    from redaire.core.geom3d import plan
    from redaire.core import load_config
    netc, res = objects.RESULTS[net.Name]
    tgs = plan_terminals(netc, res, plan(netc, res, load_config(objects.CONFIG_PATH)))
    LOG.extend(f"  {g.tid} {g.mount} oculta {g.hide} {g.note}" for g in tgs)
    check(sum(1 for g in tgs if g.hide) == 4, "SVC: 4 rejillas sobre la pared del conducto (cuello oculto)")
    check(any("cruz" in w for w in res.warnings), "SVC: R-01 y R-05 enfrentadas en la misma te (cruz)")
    export_and_check(doc, net, "ejemplo_svc", {"rejilla": 5}, n_damper=0,
                     detail=("Detalle: rejillas 21-SVC en la pared del conducto circular",
                             (1400, -700, 2500, 4600, 700, 3500)))
    doc.saveAs(os.path.join(OUT, "ejemplo_svc.FCStd"))


def build_fan_room():
    """Sala de ventiladores pequeña: extractor CHGT, dos codos a 300 mm (piezas muy juntas) y salida por el muro.
    La revisión marca lo que no cabe o RedAire achica, y saca el detalle DXF con planta y cortes."""
    import FreeCAD as App
    import Part
    from redaire.gui import commands, fan_room_tool, objects
    V = App.Vector
    doc = App.newDocument("SalaVentiladores")
    z = 1800.0
    o = doc.addObject("Part::Feature", "EjeSala")
    o.Shape = Part.makePolygon([V(600, 1200, z), V(2200, 1200, z), V(2200, 1500, z), V(9000, 1500, z)])
    objects.tag_line(o, "extraccion")
    net = objects.make_network([o], doc)
    net.TipoRed, net.Label, net.Forma = "extraccion", "Extracción sala", "rectangular"
    s = objects.make_source(V(600, 1200, z), doc)
    s.Label = "VE-S"
    t = objects.make_terminal(V(9000, 1500, z), 9000, doc)
    t.Tipo, t.Label = "rejilla", "R-S1"
    commands.auto_calculate(doc, show=False)
    s.Catalogo = "S&P CHGT"
    objects.Source.update_enums(s)
    doc.recompute()
    commands.auto_calculate(doc, show=False)
    room = fan_room_tool.make_room([(0, 0), (3000, 0), (3000, 2500), (0, 2500)], None, 2400.0, doc, "EI 90")
    doc.recompute()
    wps = fan_room_tool.room_passes(doc, room)
    LOG.extend("  sala: " + w.text() for w in wps)
    check(len(wps) == 1 and wps[0].where == "muro" and abs(wps[0].point[0] - 3000) < 1,
          "sala: un paso por el muro x = 3000 (el conducto que sale)")
    check(bool(wps) and "EI 90 (i↔o)" in wps[0].fire, "sala EI 90: el paso pide compuerta EI 90 (DB-SI SI 1)")
    check(len(fan_room_tool.draw_passes(doc, wps)) == 1, "sala: hueco dibujado")
    items = fan_room_tool.bc3_items(doc)
    check(len(items) == 1 and "Hueco de paso" in items[0][0].summary, "sala: hueco medido en el BC3")
    res = fan_room_tool.analyze(doc, room)
    for p, _ in res:
        LOG.append("  sala: " + fan_room_tool.fr.row_text(p))
    kinds = {p.kind for p, _ in res}
    check({"ventilador", "codo", "tramo"} <= kinds, f"sala: ventilador, codos y tramos dentro ({sorted(kinds)})")
    check(any(p.status != "ok" for p, _ in res if p.kind == "codo"),
          "sala: los dos codos a 300 mm salen achicados o chocando")
    check(not any(p.kind == "tramo" and p.status == "no cabe" and "muro" in " ".join(p.why) for p, _ in res),
          "sala: el tramo que sale por el muro no es un fallo")
    made = fan_room_tool.draw_overlay(doc, res)
    check(len(made) == sum(1 for p, _ in res if p.status != "ok"), "sala: un sólido de color por pieza con aviso")
    fan_room_tool.clear_overlay(doc)
    out = fan_room_tool.export_detail(doc, room, res, os.path.join(OUT, "sala_ventiladores_detalle.dxf"))
    check(out is not None and os.path.getsize(out[0]) > 1000, "sala: detalle DXF escrito")
    if out:
        txt = open(out[0], encoding="latin-1").read()
        check(len(out[1].cuts) >= 2 and all(c.loops for c in out[1].cuts[:2]), "sala: cortes A-A y B-B con sección")
        check("RA_DET_EQUIPOS" in txt and "RA_DET_MARCAS" in txt, "sala: ventilador y marcas en el DXF")
        LOG.append(f"  sala: {len(out[1].marks)} marcas, cortes {[c.letter for c in out[1].cuts]}")
        check(any("Paso por el muro" in m.text for m in out[1].marks), "sala: el paso con su hueco en la leyenda")
    doc.saveAs(os.path.join(OUT, "sala_ventiladores.FCStd"))
    # sala sector EI 90: «Compuertas cortafuegos» la ve como muro de sector y pone la compuerta en el paso
    from redaire.gui import fire_tool
    cs, _ = fire_tool.find(doc)
    check(len(cs) == 1 and "90" in cs[0].rating, f"sala EI 90: sectorización ve el paso ({[c.rating for c in cs]})")
    fire_tool.run(doc)
    wps = fan_room_tool.room_passes(doc, room)
    check(bool(wps) and "ya hay compuerta" in wps[0].fire, "sala EI 90: con la compuerta puesta, el paso queda bien")
    # red de humos de garaje: sin compuertas, conducto EI (DB-SI SI 3-8 c) en el tramo que cruza la sala EI 90
    for d in fire_tool._existing(doc):
        doc.removeObject(d.Name)
    if not hasattr(s, "FuncionGaraje"):
        s.addProperty("App::PropertyString", "FuncionGaraje", "RedAire", "")
    s.FuncionGaraje = "extractor"
    doc.recompute()
    commands.auto_calculate(doc, show=False)
    from redaire.gui import fire_duct_tool, panels, plan_extras as gpx
    wps = fan_room_tool.room_passes(doc, room)
    check(bool(wps) and "sin compuerta: conducto EI 90" in wps[0].fire, f"humos: el paso pide conducto EI ({wps[0].fire if wps else ''})")
    out = fire_tool.run(doc)
    check(not out["compuertas"] and len(out["conductos_ei"]) == 1, f"humos: sin compuerta, conducto EI ({out['conductos_ei']})")
    prot = fire_duct_tool.protected(doc)
    check(len(prot) == 1 and prot[0][4].ei == 90 and prot[0][4].product == "placa_yeso", "humos: foseado EI 90 de placa rosa")
    wps = fan_room_tool.room_passes(doc, room)
    check("ya lleva conducto EI" in wps[0].fire, "humos: con el conducto EI, el paso queda bien")
    items = [it for it, _c in fire_duct_tool.bc3_items(doc)]
    check(len(items) == 1 and items[0].unit == "ml" and "placa rosa" in items[0].summary, "humos: partida BC3 en ml")
    check(any(e.kind == "ei" for e in gpx.collect(doc)), "humos: el tramo EI va al plano DXF")
    check(any(getattr(it, "kind", "") == "conducto EI" for it, _c in panels.bc3_equipment(commands._networks(doc))),
          "humos: la partida entra en el BC3 de la red")
    # sala-plenum: el ventilador aspira de la sala; la red se corta en el muro x = 3000 (descarga ζ = 1)
    room.Plenum = True
    doc.recompute()
    commands.auto_calculate(doc, show=False)
    nobj = next(n for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network")
    pnet, pres = objects.RESULTS[nobj.Name]
    inside = [sr for sr in pres.segments.values() if getattr(sr, "plenum", "")]
    check(bool(inside) and all(sr.dp_friction == 0 and sr.sheet_m2 == 0 for sr in inside),
          f"plenum: tramos de la sala sin rozamiento ni chapa ({len(inside)})")
    exits = [f for f in pres.fittings.values() if f.subtype == "descarga a sala-plenum"]
    check(len(exits) == 1 and exits[0].k == 1.0, "plenum: descarga ζ = 1 en el muro")
    pc = fan_room_tool.plenum_checks(doc, room)
    for title, c, extra in pc:
        LOG.append("  plenum: " + title)
        LOG.extend("    " + r.status + " " + r.text[:140] for r in (c.rows if c else []))
        LOG.extend("    ! " + t for t in extra)
    check(len(pc) == 1 and pc[0][1] is not None and pc[0][1].v_mouth > 0 and pc[0][1].s_min_m2 > 0,
          "plenum: comprobaciones de la sala (velocidades y sección libre)")
    check(bool(pc) and pc[0][1] is not None and "Ø523" in pc[0][0], "plenum: boca del CHGT de catálogo (Ø523)")
    check(all(r.status != "mal" for _t, c, _e in pc for r in (c.rows if c else [])), "plenum: nunca rojo")
    w = fan_room_tool.plenum_cfd_write(doc, room)
    check(w is not None and os.path.exists(os.path.join(w[0], "Allrun")), "plenum: caso CFD de la sala escrito")
    if w is not None:                       # la CI sube artefactos/* como ficheros: sin carpetas
        import shutil
        shutil.rmtree(w[0], ignore_errors=True)
    check(any("Sala-plenum" in (e.data or "") for e in gpx.collect(doc) if e.kind == "local"),
          "plenum: la sala sale en el DXF como sala-plenum")


def build_recovery_climaver():
    """El ejemplo del recuperador en conducto de fibra CLIMAVER."""
    build_recovery(climaver=True)


for fn in (build, build_rect, build_insulated, build_climaver, build_magnet, build_fittings, build_series, build_floors,
           build_recovery, build_recovery_climaver, build_flex, build_fans, build_fancoil_bc3, build_organizer, build_balance, build_clash, build_garage, build_garage_project, build_garage_plano, build_lineales, build_svc, build_fan_room):
    try:
        LOG.append(f"=== {fn.__name__}")
        fn()
    except Exception:
        FAIL.append(f"excepción en {fn.__name__}")
        LOG.append(traceback.format_exc())
text = "\n".join(LOG) + "\nRESULTADO: " + ("FALLOS " + str(len(FAIL)) if FAIL else "TODO OK") + "\n"
print(text)
open(os.path.join(ROOT, "ejemplo_result.txt"), "w", encoding="utf-8").write(text)
sys.stdout.flush()
os._exit(1 if FAIL else 0)
