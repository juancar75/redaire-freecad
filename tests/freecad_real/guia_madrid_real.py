# SPDX-License-Identifier: GPL-3.0-or-later
"""Guía de ventilación del Ayto. de Madrid con FreeCAD REAL (sin interfaz):

    LANG=C.UTF-8 freecadcmd tests/freecad_real/guia_madrid_real.py

1. Garaje con ventilación natural (HS 3 3.1.4.1): 40 plazas, mixtas en dos fachadas opuestas a 40 m con su
   equidistante, Repartir caudal (medidas 210-TA con 8·qv) y Comprobar CTE; guardar y reabrir.
2. Garaje mecánico con un extractor y su «Salida del aire» a la calzada (OCAS art. 20.3).
Resultado en guia_madrid_result.txt («RESULTADO: TODO OK»).
"""
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
FAIL = []
LOG = []


def check(cond, msg):
    LOG.append(("OK " if cond else "FALLO ") + msg)
    if not cond:
        FAIL.append(msg)


def natural(tmp):
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.core import guide, plantas
    from redaire.gui import ambientes, floor_wizard, floors, guide_panel, objects
    doc = App.newDocument("GarajeNatural")
    ambientes.apply(doc, "garaje")
    floor_wizard.apply_plan(doc, plantas.plan(1, 0, baja=False, libre=2600.0))
    f = floors.floors(doc)[0]
    ambientes.apply_garage_rows(doc, {f.Label: {"Plazas": 40, "SuperficieUtil": 1000.0, "Ventilacion": "natural",
                                                "AparcamientoAbierto": "sí", "AlturaLibre": 2600.0}})
    from redaire.gui import zone_tool
    zone_tool.make_zone([(0, 0), (40000, 0), (40000, 25000), (0, 25000)], f, doc)
    z = float(f.Cota) + 2000.0
    spots = [("A", 0, 8000), ("A", 0, 17000), ("B (opuesta a A)", 40000, 8000), ("B (opuesta a A)", 40000, 17000),
             ("equidistante", 20000, 25000), ("equidistante", 20000, 0)]
    for fa, x, y in spots:
        o = objects.make_natural_opening(Vector(x, y, z), doc)
        o.Funcion, o.Fachada = "mixta", fa
    doc.recompute()
    out = ambientes.distribute_garage(doc)
    LOG.append(f"  repartir: {out}")
    nat = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_NaturalOpening"]
    check(all(o.Medida for o in nat), "medidas 210-TA: " + ", ".join(o.Medida for o in nat))
    rep = ambientes.check_garage(doc)[0]
    st = {c.item: c.state for c in rep.checks}
    LOG.append(f"  CTE: {st}")
    check(st.get("Aberturas mixtas en dos fachadas opuestas") == "CUMPLE", "mixtas en A y B")
    check(st.get("Abertura equidistante") == "CUMPLE", "equidistante (A y B a 40 m)")
    check(all(st.get(f"Área de las mixtas de la fachada {t}") == "CUMPLE" for t in ("A", "B", "equidistante")),
          "8·qv en cada fachada")
    check("Caudal de extracción" not in st, "natural: sin caudal de extracción")
    d = guide.done_steps(guide_panel.state(doc))
    check(d["equipo"] and d["co"] and d["salida"], "Pasos: sin extractores ni CO en natural")
    path = os.path.join(tmp, "garaje_natural.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    d2 = App.openDocument(path)
    n2 = [o for o in d2.Objects if objects.proxy_type(o) == "RedAire_NaturalOpening"]
    f2 = floors.floors(d2)[0]
    check(f2.Ventilacion == "natural" and {o.Fachada for o in n2} >= {"A", "B (opuesta a A)", "equidistante"},
          "reabierto con ventilación natural y fachadas")
    App.closeDocument(d2.Name)


def outlet():
    import FreeCAD as App
    from FreeCAD import Vector
    from redaire.core import garage_outlet as go, plantas
    from redaire.gui import ambientes, floor_wizard, floors, garage_outlet, guide_panel, objects
    doc = App.newDocument("GarajeSalida")
    ambientes.apply(doc, "garaje")
    floor_wizard.apply_plan(doc, plantas.plan(1, 0, baja=False, libre=2600.0))
    f = floors.floors(doc)[0]
    ambientes.apply_garage_rows(doc, {f.Label: {"Plazas": 20, "SuperficieUtil": 500.0, "Municipio": "Madrid"}})
    ex = objects.make_source(Vector(0, 0, float(f.Cota) + 2400), doc, role="extractor")
    garage_outlet.ensure_props(ex)
    check(guide_panel.state(doc).get("extractores") == 1, "Pasos cuenta el extractor")
    ex.SalidaAire, ex.SalidaBajoRasante, ex.SalidaRejillaM2 = "calzada", True, 0.5
    o = garage_outlet.outlet(ex, 9000.0)
    c = {x.item: x.state for x in go.check(o)}
    check(c.get(f"{ex.Label}: velocidad de salida por la rejilla") == "NO CUMPLE", f"calzada a 5 m/s: {c}")
    check(guide_panel.state(doc).get("salidas") == 1, "Pasos: salida dicha")
    App.closeDocument(doc.Name)


def main():
    import tempfile
    tmp = tempfile.mkdtemp(prefix="redaire_guia_")
    for fn in (natural, outlet):
        try:
            fn(tmp) if fn is natural else fn()
        except Exception:
            FAIL.append(f"{fn.__name__}: " + traceback.format_exc())
    res = "\n".join(LOG + ["FALLOS:"] + FAIL + ["RESULTADO: " + ("TODO OK" if not FAIL else "FALLOS")])
    with open(os.path.join(ROOT, "guia_madrid_result.txt"), "w", encoding="utf-8") as fh:
        fh.write(res + "\n")
    print(res)


main()
