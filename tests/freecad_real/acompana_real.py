# SPDX-License-Identifier: GPL-3.0-or-later
"""Repaso «Acompaña siempre al técnico» (0.167.0) con la interfaz REAL de FreeCAD:

    LANG=C.UTF-8 xvfb-run -a -s "-screen 0 3400x1600x24" freecad tests/freecad_real/acompana_real.py

- con dos sótanos y la planta activa de otro archivo, «Colocar extractor» y «Rejilla natural» preguntan la planta
  (antes cogían la primera) y lo colocado queda a la cota de la elegida;
- «Colocar ventilador / UTA» en climatización pregunta equipo, fabricante, montaje y pérdidas;
- «Terminales en conducto» sin selección pide el clic en el conducto (no «selecciona primero»);
- los pasos nuevos salen en el panel Pasos de cada ambiente.
Resultado en acompana_real_result.txt.
"""
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
OUTF = os.path.join(ROOT, "acompana_real_result.txt")
LOG, FAIL, SEEN = [], [], []
ANSWER = []          # respuesta a la siguiente pregunta (getItem): índice


def check(ok, msg):
    (LOG if ok else FAIL).append(("OK " if ok else "") + msg)


def patch():
    from PySide6 import QtWidgets as W

    def ex(self, *a):
        SEEN.append(("cuadro", self.windowTitle()))
        combos = self.findChildren(W.QComboBox)
        if self.windowTitle().startswith("RedAire · UTA") or self.windowTitle().startswith("RedAire · Ventilador"):
            combos[1].setCurrentIndex(combos[1].findText("Casals BOX-RLF"))
            self.findChildren(W.QDoubleSpinBox)[0].setValue(150)
        return 1
    W.QDialog.exec = ex
    W.QDialog.exec_ = ex
    MB = W.QMessageBox
    MB.exec = lambda self, *a: (SEEN.append(("mensaje", self.windowTitle(), self.text()[:200])), MB.StandardButton.Yes)[1]

    def _item(*a, **k):
        SEEN.append(("pregunta", a[1], a[2][:120]))
        items = a[3]
        i = ANSWER.pop(0) if ANSWER else (a[4] if len(a) > 4 else 0)
        return items[i], True
    W.QInputDialog.getItem = staticmethod(_item)


def run():
    import FreeCAD as App
    import FreeCADGui as Gui
    patch()
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    Gui.activateWorkbench("RedAireWorkbench")
    from redaire.gui import ambientes, commands, floors, guide_panel, route_pick
    from redaire.core import guide

    # ---- garaje de dos sótanos, planta activa de otro archivo
    doc = App.newDocument("acompana_garaje")
    ambientes.set_current(doc, "garaje")
    f1 = floors.make_floor(doc, "Sótano -1", -3000.0)
    f2 = floors.make_floor(doc, "Sótano -2", -6000.0)
    floors._set_active_label("Planta de otro archivo")
    n0 = len(SEEN)
    ANSWER.append(1)                                     # de abajo arriba: Sótano -2, Sótano -1 → Sótano -1
    commands._pick_source_point("extractor")
    asked = [s for s in SEEN[n0:] if s[0] == "pregunta" and "Planta de trabajo" in s[1]]
    check(bool(asked), f"extractor: pregunta la planta ({asked[:1]})")
    check(floors._active_label() == "Sótano -1", f"queda activa la elegida ({floors._active_label()})")
    pk = getattr(commands._pick_source_point, "active", None)
    check(pk is not None, "después pide el clic en la planta")
    try:
        pk.done([(1000.0, 1000.0, 0.0)])
    except Exception:
        FAIL.append("done del clic:\n" + traceback.format_exc())
    ex = [o for o in doc.Objects if getattr(o, "FuncionGaraje", "") == "extractor"]
    z = ex[0].Placement.Base.z if ex else None
    check(bool(ex) and z is not None and -3000.0 <= z < 0.0, f"extractor a la cota del Sótano -1 (z = {z})")
    # ya activa: no vuelve a preguntar
    n0 = len(SEEN)
    commands.CmdGarageNatural().Activated()
    check(not [s for s in SEEN[n0:] if "Planta de trabajo" in str(s[1])], "rejilla natural: no repite la pregunta")
    try:
        commands.CmdGarageNatural.active.stop() if hasattr(commands.CmdGarageNatural.active, "stop") else None
    except Exception:
        pass
    keys = [s.key for s in guide.steps_for("garaje")]
    check("impulsor" in keys and "laminas" in keys, "Pasos del garaje: impulsor y láminas")

    # ---- climatización: ventilador / UTA con su cuadro
    doc2 = App.newDocument("acompana_clima")
    ambientes.set_current(doc2, "clima_oficinas")
    floors.make_floor(doc2, "Planta baja", 0.0)
    floors._set_active_label("Planta baja")
    commands._pick_source_point("")
    commands._pick_source_point.active.done([(0.0, 0.0, 0.0)])
    src = [o for o in doc2.Objects if getattr(getattr(o, "Proxy", None), "Type", "") == "RedAire_Source"]
    s = src[0] if src else None
    check(s is not None and s.Catalogo == "Casals BOX-RLF" and s.PerdidasInternas == 150,
          f"UTA: fabricante y pérdidas preguntados ({getattr(s, 'Catalogo', None)}, {getattr(s, 'PerdidasInternas', None)}, "
          f"{getattr(s, 'Label', None)})")
    check(any(x[0] == "cuadro" and "RedAire · " in x[1] for x in SEEN), "sale el cuadro del equipo")

    # ---- terminales en conducto: pide el clic
    import Draft
    Draft.make_wire([App.Vector(0, 0, 2700), App.Vector(6000, 0, 2700)]) if hasattr(Draft, "make_wire") else None
    doc2.recompute()
    Gui.Selection.clearSelection()
    n0 = len(SEEN)
    commands.COMMANDS["RedAire_Series"].Activated()
    rp = route_pick.STATE.get("active")
    bad = [x for x in SEEN[n0:] if "Selecciona primero" in str(x)]
    check(not bad, "terminales en conducto: no dice «selecciona primero»")
    check(rp is not None, "terminales en conducto: pide el clic en el conducto")
    if rp is not None:
        rp.stop()
    guide_panel.refresh() if hasattr(guide_panel, "refresh") else None
    keys = [x.key for x in guide.steps_for("clima_oficinas")]
    check("recuperador_equipo" in keys and "fancoil" in keys, "Pasos de climatización: recuperador y fancoil")


try:
    run()
except Exception:
    FAIL.append("excepción:\n" + traceback.format_exc())
with open(OUTF, "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + [f"VISTO {s}" for s in SEEN]
                       + ["RESULTADO: " + ("TODO OK" if not FAIL else f"FALLOS {len(FAIL)}")]) + "\n")
os._exit(0)
