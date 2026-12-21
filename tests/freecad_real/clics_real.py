# SPDX-License-Identifier: GPL-3.0-or-later
"""Proyectos de principio a fin con la interfaz REAL de FreeCAD y CLICS DE VERDAD (eventos de ratón de Qt sobre
la vista 3D, sin pantalla):

    LANG=C.UTF-8 xvfb-run -a -s "-screen 0 3400x1600x24" freecad tests/freecad_real/clics_real.py

(pantalla ancha: con los paneles abiertos, la vista 3D se queda en ~600 px; más estrecha, cada píxel son
30-50 cm y los clics se enganchan a lo que no toca). REDAIRE_CLICS=garaje_completo corre solo ese recorrido.

Pulsa los botones como el técnico, siguiendo Pasos, y pincha en la vista con QTest (los eventos pasan por Coin
igual que con el ratón). Recorridos: sala de reuniones de zonas comunes sin recuperador (impulsor IM-, extractor
EX-, conductos desde sus bocas, rejillas KOOLAIR 20-DH y 22-5), basuras con compuerta cortafuegos con imán, y
garaje con extractor, rejillas y aporte natural. Apunta los cuadros que aparecen (título y texto) para revisar
que cada herramienta pregunta lo que necesita. Resultado en clics_real_result.txt.
"""
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
OUTF = os.path.join(ROOT, "clics_real_result.txt")
LOG, FAIL, SEEN = [], [], []
SAVED_DIR = []       # carpeta de las salidas (BC3, IFC, DXF)
CHOICE = []          # botón que se pulsa en el siguiente cuadro de opciones
HOOKS = {}           # parte del título del cuadro → función que rellena el cuadro como el técnico
METER = []           # por botón pulsado, segundos de máquina, clics, teclas, cuadros y campos
FIELDS = [0]         # campos (combos, números, textos, casillas) de los cuadros que se han abierto


def check(ok, msg):
    (LOG if ok else FAIL).append(("OK " if ok else "") + msg)


def pump(ms=60):
    from PySide import QtWidgets
    end = time.time() + ms / 1000
    while time.time() < end:
        QtWidgets.QApplication.processEvents()


def patch_dialogs(tmp):
    """Cuadros aceptados con lo propuesto; se apunta su título y su texto (lo que lee el técnico)."""
    from PySide6 import QtGui, QtWidgets as W

    def _texts(dlg):
        return " | ".join(x.text()[:160] for x in dlg.findChildren(W.QLabel) if x.text().strip())[:400]

    def ex(self, *a):
        SEEN.append(("cuadro", self.windowTitle(), _texts(self)))
        FIELDS[0] += sum(len(self.findChildren(k)) for k in (W.QComboBox, W.QAbstractSpinBox, W.QLineEdit,
                                                              W.QCheckBox))
        FIELDS[0] += sum(t.rowCount() * t.columnCount() for t in self.findChildren(W.QTableWidget))
        for key in [k for k in HOOKS if k in self.windowTitle()]:
            HOOKS.pop(key)(self)
            SEEN.append(("cuadro rellenado", self.windowTitle(), _texts(self)))
        want = CHOICE.pop(0) if CHOICE else ""
        if want:                                   # cuadros de botones (p. ej. detección de CO): pulsa ese
            b = next((b for b in self.findChildren(W.QPushButton) if b.text().startswith(want)), None)
            if b is not None:
                b.click()
                return 1
        return 1
    W.QDialog.exec = ex
    W.QDialog.exec_ = ex
    MB = W.QMessageBox

    def mbexec(self, *a):
        SEEN.append(("mensaje", self.windowTitle(), self.text()[:400]))
        return MB.StandardButton.Yes
    MB.exec = mbexec
    MB.exec_ = mbexec
    MB.clickedButton = lambda self: self.defaultButton()
    for n in ("warning", "information", "critical", "question"):
        setattr(MB, n, staticmethod(lambda *a, _n=n, **k: (SEEN.append((_n, a[1] if len(a) > 1 else "",
                                                                       (a[2] if len(a) > 2 else "")[:400])),
                                                          MB.StandardButton.Yes)[1]))
    ID = W.QInputDialog

    def _item(*a, **k):
        SEEN.append(("pregunta", a[1] if len(a) > 1 else "", (a[2] if len(a) > 2 else "")[:300]))
        items = a[3] if len(a) > 3 else k.get("items", [""])
        cur = a[4] if len(a) > 4 else 0
        return (items[cur] if items else ""), True
    ID.getItem = staticmethod(_item)
    ID.getText = staticmethod(lambda *a, **k: (SEEN.append(("pregunta", a[1] if len(a) > 1 else "", str(a[2:3]))),
                                              (k.get("text", a[4] if len(a) > 4 else ""), True))[1])
    ID.getInt = staticmethod(lambda *a, **k: (SEEN.append(("pregunta", a[1], a[2])), (a[3] if len(a) > 3 else 0, True))[1])
    ID.getDouble = staticmethod(lambda *a, **k: (SEEN.append(("pregunta", a[1], a[2])), (a[3] if len(a) > 3 else 0.0, True))[1])
    def _save(*a, **k):
        name = os.path.basename(str(a[2] if len(a) > 2 else k.get("dir", "")) or "salida.txt")
        return os.path.join(tmp, name or "salida.txt"), ""
    W.QFileDialog.getSaveFileName = staticmethod(_save)
    W.QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: tmp)
    SAVED_DIR.append(tmp)
    QtGui.QDesktopServices.openUrl = staticmethod(lambda *a, **k: True)


class Mouse:
    """Clics de verdad en la vista 3D: coordenadas del modelo (mm) → píxel → QTest."""

    def __init__(self):
        import FreeCADGui as Gui
        from PySide6 import QtOpenGLWidgets
        self.view = Gui.ActiveDocument.ActiveView
        mw = Gui.getMainWindow()
        gls = [g for g in mw.findChildren(QtOpenGLWidgets.QOpenGLWidget) if g.isVisible()]
        self.gl = max(gls, key=lambda g: g.width() * g.height())
        if self.gl.width() < 900:
            # paneles anchos (Pasos, tareas…): la vista se queda en ~550 px y cada píxel son 40 cm, y los clics se
            # enganchan a lo que no toca (fallo intermitente del garaje en la CI). Se estrechan los paneles.
            from PySide6 import QtCore, QtWidgets
            docks = [d for d in mw.findChildren(QtWidgets.QDockWidget) if d.isVisible() and not d.isFloating()
                     and mw.dockWidgetArea(d) in (QtCore.Qt.LeftDockWidgetArea, QtCore.Qt.RightDockWidgetArea)]
            if docks:
                mw.resizeDocks(docks, [320] * len(docks), QtCore.Qt.Horizontal)
                pump(200)
        a, b = self.view.getPoint(0, 0), self.view.getPoint(100, 0)
        LOG.append(f"  vista 3D: {self.gl.width()}×{self.gl.height()} px, {(b - a).Length / 100:.0f} mm/px")

    def px(self, x, y, z=0.0):
        """Píxel de la vista en planta: se invierte getPoint (lo que usan las herramientas) con tres puntos."""
        from PySide6 import QtCore
        p0, p1, p2 = (self.view.getPoint(0, 0), self.view.getPoint(100, 0), self.view.getPoint(0, 100))
        ax, ay = (p1.x - p0.x) / 100.0, (p1.y - p0.y) / 100.0      # mm por píxel en u
        bx, by = (p2.x - p0.x) / 100.0, (p2.y - p0.y) / 100.0      # mm por píxel en v
        det = ax * by - ay * bx
        dx, dy = x - p0.x, y - p0.y
        u = (dx * by - dy * bx) / det
        v = (ax * dy - ay * dx) / det
        return QtCore.QPoint(int(round(u)), int(round(self.gl.height() - v)))

    def move(self, x, y, z=0.0):
        from PySide6 import QtCore, QtGui, QtWidgets
        p = self.px(x, y, z)
        ev = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(p), QtCore.QPointF(self.gl.mapToGlobal(p)),
                               QtCore.Qt.NoButton, QtCore.Qt.NoButton, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(self.gl, ev)
        pump(40)

    def click(self, x, y, z=0.0):
        from PySide6 import QtCore, QtTest
        _count("clics")
        self.move(x, y, z)
        QtTest.QTest.mouseClick(self.gl, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, self.px(x, y, z))
        pump(80)

    def key(self, k):
        from PySide6 import QtCore, QtTest
        _count("teclas")
        QtTest.QTest.keyClick(self.gl, getattr(QtCore.Qt, k))
        pump(80)

    def where(self, x, y, z=0.0):
        """Punto del modelo que la vista da para ese píxel (comprueba que el ida y vuelta cuadra)."""
        p = self.px(x, y, z)
        q = self.view.getPoint(p.x(), self.gl.height() - p.y())
        return q


def frame(doc, x0, y0, x1, y1, z=0.0):
    """Encuadra la planta: caja provisional, vista superior, ajustar y borrarla."""
    import FreeCAD as App
    import FreeCADGui as Gui
    import Part
    b = doc.addObject("Part::Feature", "Encuadre")
    b.Shape = Part.makeBox(x1 - x0, y1 - y0, 10, App.Vector(x0, y0, z))
    doc.recompute()
    Gui.ActiveDocument.ActiveView.viewTop()
    Gui.SendMsgToActiveView("ViewFit")
    pump(200)
    doc.removeObject(b.Name)
    doc.recompute()
    pump(100)


def todo(doc, amb):
    from redaire.core import guide
    from redaire.gui import guide_panel
    d = guide.done_steps(guide_panel.state(doc))
    return [s.key for s in guide.steps_for(amb) if not s.optional and not d.get(s.key)]


def _count(what, n=1):
    """Suma un clic o una tecla al último botón pulsado (medición de tiempos)."""
    if METER:
        METER[-1][what] += n


def meter_close():
    """Cierra la medida del último botón: segundos de máquina hasta ahora y cuadros vistos desde que se pulsó."""
    if METER and METER[-1]["s"] is None:
        e = METER[-1]
        e["s"] = time.time() - e["t0"]
        e["cuadros"] = len(SEEN) - e["n0"]
        e["campos"] = FIELDS[0] - e["f0"]


#: tiempo del técnico, HIPÓTESIS de la medición (s): pulsar un botón, pinchar un punto sobre el plano, una tecla,
#: leer un cuadro o mensaje, y revisar un campo de un cuadro (cota alta: no todos se tocan)
HUMANO = {"boton": 2.0, "clic": 4.0, "tecla": 1.0, "cuadro": 4.0, "campo": 3.0}


def meter_report(ambiente, title, name=None):
    """Tabla por paso de Pasos: botones, clics, teclas, cuadros, campos, segundos de máquina y tiempo estimado del
    técnico (HUMANO). Va al LOG y a artefactos/tiempos_<ambiente>.md."""
    from redaire.core import guide
    meter_close()
    step_of = {}
    for st in guide.steps_for(ambiente):
        step_of.setdefault(st.command, st.title)
    rows, order = {}, []
    for e in METER:
        k = step_of.get(e["boton"], "Fuera de Pasos: " + e["boton"].replace("RedAire_", ""))
        if k not in rows:
            rows[k] = dict(botones=0, clics=0, teclas=0, cuadros=0, campos=0, s=0.0)
            order.append(k)
        r = rows[k]
        r["botones"] += 1
        for f in ("clics", "teclas", "cuadros", "campos"):
            r[f] += e[f]
        r["s"] += e["s"] or 0.0

    def human(r):
        return (HUMANO["boton"] * r["botones"] + HUMANO["clic"] * r["clics"] + HUMANO["tecla"] * r["teclas"]
                + HUMANO["cuadro"] * r["cuadros"] + HUMANO["campo"] * r["campos"])
    out = [f"# Tiempos: {title}", "",
           "| Paso | Botones | Clics | Teclas | Cuadros | Campos | Máquina (s) | Técnico estimado (s) |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    tot = dict(botones=0, clics=0, teclas=0, cuadros=0, campos=0, s=0.0)
    for k in order:
        r = rows[k]
        for f in tot:
            tot[f] += r[f]
        out.append(f"| {k} | {r['botones']} | {r['clics']} | {r['teclas']} | {r['cuadros']} | {r['campos']} | "
                   f"{r['s']:.0f} | {human(r):.0f} |")
    out.append(f"| **Total** | {tot['botones']} | {tot['clics']} | {tot['teclas']} | {tot['cuadros']} | "
               f"{tot['campos']} | {tot['s']:.0f} | {human(tot):.0f} |")
    out += ["", f"Técnico estimado = hipótesis {HUMANO} (s por acción). Máquina = lo que tarda RedAire en FreeCAD "
            "real con xvfb, sin el tiempo de pensar."]
    LOG.extend("  " + x for x in out)
    os.makedirs(os.path.join(ROOT, "artefactos"), exist_ok=True)
    with open(os.path.join(ROOT, "artefactos", f"tiempos_{name or ambiente}.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    METER.clear()


def press(name):
    from redaire.gui import commands
    meter_close()
    METER.append({"boton": name, "t0": time.time(), "n0": len(SEEN), "f0": FIELDS[0], "s": None, "clics": 0,
                  "teclas": 0, "cuadros": 0, "campos": 0})
    n0 = len(SEEN)
    cmd = commands.COMMANDS[name]
    if not cmd.IsActive():
        FAIL.append(f"{name} no está activo")
        return []
    cmd.Activated()
    pump(150)
    new = SEEN[n0:]
    with open(OUTF + ".progress", "a", encoding="utf-8") as pf:
        pf.write(name + "\n")
    for s in new:
        LOG.append(f"    [{name}] {s[0]} «{s[1]}»: {s[2][:220]}")
    return new


def sala():
    """Sala de reuniones de zonas comunes sin recuperador, con clics de verdad."""
    import FreeCAD as App
    import FreeCADGui as Gui
    from redaire.core import locales as L, plantas
    from redaire.gui import commands, floor_wizard, floors, objects, place_tool, route_tool, start, zonas
    LOG.append("== Sala de reuniones (zonas comunes) sin recuperador")
    doc = start.start(None, "zonas_comunes")
    App.setActiveDocument(doc.Name)
    floor_wizard.apply_plan(doc, plantas.plan(0, 1, baja=True, libre=2700.0))
    fl = floors.floors(doc)[0]
    floors.activate(fl)
    z = float(fl.Cota)
    pump(200)
    frame(doc, -1000, -1000, 12000, 8000, z)
    m = Mouse()
    q = m.where(4000, 3000, z)
    check(abs(q.x - 4000) < 60 and abs(q.y - 3000) < 60, f"ida y vuelta píxel↔modelo: {q.x:.0f}, {q.y:.0f}")
    LOG.append(f"  pasos al empezar: {todo(doc, 'zonas_comunes')}")
    # 1. local por clics
    press("RedAire_Room")
    for x, y in [(0, 0), (8000, 0), (8000, 6000), (0, 6000)]:
        m.click(x, y, z)
    m.key("Key_Return")
    pump(200)
    rs = zonas.rooms(doc)
    check(len(rs) == 1, f"local dibujado con 4 clics: {[(r.Label, round(r.Area, 1)) for r in rs]}")
    if not rs:
        return
    sala_ = rs[0]
    zonas.apply_rows(doc, {sala_.Name: {"Tipo": L.TYPES["reuniones"][0], "Personas": 12, "Altura": 2.7}})
    check(not sala_.ConRecuperador and zonas.fan_pair(sala_), f"{sala_.Label}: sin recuperador, impulsor+extractor")
    LOG.append(f"  siguiente: {zonas.next_hint(doc)[:200]}")
    LOG.append(f"  pasos: {todo(doc, 'zonas_comunes')}")
    # 2. extractor y 3. impulsor (paso «Recuperador o impulsor»)
    press("RedAire_Source")
    m.click(9000, 1000, z)
    press("RedAire_Recovery")
    m.click(9000, 5000, z)
    ex = zonas.fans_of(doc, sala_, "extractor")
    im = zonas.fans_of(doc, sala_, "impulsor")
    check(len(ex) == 1 and len(im) == 1, f"extractor {[o.Label for o in ex]} e impulsor {[o.Label for o in im]}")
    check(not [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Recovery"], "sin recuperador")
    LOG.append(f"  pasos: {todo(doc, 'zonas_comunes')}")
    # 4. conductos desde la boca de cada ventilador (el último circuito usado era extracción)
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/RedAire").SetString("Circuito", "extraccion")
    systems = []
    for pts in ([(9000, 5000), (4000, 5000)], [(9000, 1000), (4000, 1000)]):
        press("RedAire_Route")
        t = route_tool.ACTIVE[-1] if route_tool.ACTIVE else None
        for x, y in pts:
            m.click(x, y, z)
        systems.append(getattr(t, "system", None))
        if t is not None:
            LOG.append(f"    trazado: {t.panel.step.text()[:200] if hasattr(t, 'panel') else ''}")
        m.key("Key_Escape")
        pump(150)
        if t is not None and route_tool.ACTIVE and route_tool.ACTIVE[-1] is t:
            t.finish()
    check(systems == ["impulsion", "extraccion"], f"cada conducto toma el circuito de su boca: {systems}")
    # 5. rejillas
    for sysname, (x, y) in (("impulsion", (4000, 5000)), ("extraccion", (4000, 1000))):
        press("RedAire_Place")
        t = place_tool.ACTIVE[-1]
        i = t.panel.circuit.findData(sysname)
        if i >= 0:
            t.panel.circuit.setCurrentIndex(i)
        LOG.append(f"    rejilla {sysname}: modelo propuesto {t.panel.model.currentText() if hasattr(t.panel, 'model') else '?'}")
        m.move(x, y, z)
        LOG.append(f"    guía: {t.panel.step.text()[:200]}")
        m.click(x, y, z)
        t.finish()
        pump(150)
    kinds = {o.Modelo: o.Tipo for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"}
    check(kinds == {"KOOLAIR 22-5": "rejilla", "KOOLAIR 20-DH": "rejilla"}, f"rejillas de partida: {kinds}")
    LOG.append(f"  pasos: {todo(doc, 'zonas_comunes')}")
    # 6. comprobación
    press("RedAire_RoomCheck")
    commands.auto_calculate(doc, show=False)
    checks = zonas.check_all(doc)
    for c in checks:
        for it in c.items:
            LOG.append(f"    {c.room}: {it[0]}: {it[1]} {it[2][:120]}")
    nets = {n.TipoRed: n.Estado for n in commands._networks(doc)}
    check(set(nets) == {"impulsion", "extraccion"} and all(e.startswith("CÁLCULO") for e in nets.values()),
          f"redes: {nets}")
    for n in commands._networks(doc):
        _n, r = objects.RESULTS.get(n.Name, (None, None))
        if r is not None:
            LOG.append(f"    {n.Label}: avisos {r.warnings[:4]}")
    LOG.append(f"  pasos pendientes al final: {todo(doc, 'zonas_comunes')}")
    for b in [] if os.environ.get("REDAIRE_SIN_SALIDAS") else ("RedAire_Report", "RedAire_ExportBC3", "RedAire_Labels", "RedAire_IFC"):
        press(b)
    LOG.append(f"  pasos pendientes tras informe, BC3, DXF e IFC: {todo(doc, 'zonas_comunes')}")
    path = os.path.join(ROOT, "artefactos", "sala_reuniones_real.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)


def basuras():
    """Basuras con extractor, conducto, rejilla y compuerta cortafuegos con imán."""
    import FreeCAD as App
    from redaire.core import locales as L, plantas
    from redaire.gui import commands, damper_tool, floor_wizard, floors, objects, place_tool, route_tool, start, zonas
    LOG.append("== Basuras con compuerta cortafuegos con imán")
    doc = start.start(None, "zonas_comunes")
    App.setActiveDocument(doc.Name)
    floor_wizard.apply_plan(doc, plantas.plan(0, 1, baja=True, libre=2700.0))
    fl = floors.floors(doc)[0]
    floors.activate(fl)
    z = float(fl.Cota)
    frame(doc, -1000, -1000, 7000, 4000, z)
    m = Mouse()
    press("RedAire_Room")
    for x, y in [(0, 0), (3000, 0), (3000, 2500), (0, 2500)]:
        m.click(x, y, z)
    m.key("Key_Return")
    bas = zonas.rooms(doc)[0]
    zonas.apply_rows(doc, {bas.Name: {"Tipo": L.TYPES["basuras"][0], "Altura": 2.7}})
    LOG.append(f"  {bas.Label}: riesgo {getattr(bas, 'RiesgoDBSI', '')} pasos {todo(doc, 'zonas_comunes')}")
    press("RedAire_Source")
    m.click(4500, 1250, z)
    press("RedAire_Route")
    t = route_tool.ACTIVE[-1]
    m.click(4500, 1250, z)
    m.click(1500, 1250, z)
    m.key("Key_Escape")
    if route_tool.ACTIVE and route_tool.ACTIVE[-1] is t:
        t.finish()
    press("RedAire_Place")
    t = place_tool.ACTIVE[-1]
    m.click(1500, 1250, z)
    t.finish()
    pump(150)
    press("RedAire_FireDamper")
    tool = damper_tool.ACTIVE[-1]
    LOG.append(f"    guía: {tool.panel.step.text()[:200]}")
    m.move(3300, 1350, z)
    LOG.append(f"    cerca del muro: {tool.status} {tool.panel.step.text()[:200]} | {tool.panel.info.text()[:200]}")
    check(tool.status == "ok" and abs(tool.snap.point[0] - 3000) < 1, "la compuerta salta al muro del basuras")
    m.click(3300, 1350, z)
    cfs = damper_tool.existing(doc)
    from redaire.gui.fire_tool import _existing
    check(len(cfs) == 1, f"compuerta puesta: {[(c.Label, c.ResistenciaFuego) for c in _existing(doc)]}")
    m.move(3050, 1250, z)
    check(tool.status == "mal", f"segunda en el mismo paso: {tool.status} {tool.panel.step.text()[:120]}")
    tool.finish()
    commands.auto_calculate(doc, show=False)
    ext = commands._networks(doc)[0]
    _n, res = objects.RESULTS[ext.Name]
    check(any("FDR" in f.source and f.dp > 0 for f in res.fittings.values()), f"ΔP de la compuerta en la red {ext.Estado}")
    LOG.append(f"  pasos pendientes: {todo(doc, 'zonas_comunes')}")
    App.closeDocument(doc.Name)


def garaje():
    """Garaje de 40 plazas, 40 × 25 m, de principio a fin pulsando los botones de Pasos y con clics de verdad."""
    import FreeCAD as App
    from redaire.core import plantas
    from redaire.gui import ambientes, commands, floor_wizard, floors, objects, place_tool, route_tool, start
    LOG.append("== Garaje de 40 plazas")
    doc = start.start(None, "garaje")
    App.setActiveDocument(doc.Name)
    floor_wizard.apply_plan(doc, plantas.plan(1, 0, baja=False, libre=2900.0))
    f = floors.floors(doc)[0]
    floors.activate(f)
    z = float(f.Cota)
    frame(doc, -2000, -2000, 42000, 27000, z)
    m = Mouse()
    LOG.append(f"  pasos: {todo(doc, 'garaje')}")
    press("RedAire_GarageSetup")
    ambientes.apply_garage_rows(doc, {f.Label: {"Plazas": 40}})
    press("RedAire_GarageArea")
    for x, y in ((0, 0), (39900, 0), (39900, 24950), (0, 24950)):      # 995 m² (un píxel son ~3 cm)
        m.click(x, y, z)
    m.key("Key_Return")
    check(abs(float(f.SuperficieUtil) - 995.5) < 10.0, f"zona por clics: {float(f.SuperficieUtil):.1f} m²")
    LOG.append(f"  pasos: {todo(doc, 'garaje')}")
    for k, y in enumerate((7500, 17500)):
        if k == 1:                                 # algo seleccionado de antes (un ramal): no debe contar
            import FreeCADGui as Gui
            Gui.Selection.addSelection(doc.Name, next(o.Name for o in doc.Objects if o.Label.startswith("Ramal")))
        press("RedAire_GarageExtractor")
        m.click(500, y, z)
        press("RedAire_Route")
        t = route_tool.ACTIVE[-1]
        m.move(500, y, z)
        m.click(500, y, z)
        m.click(37000, y, z)
        LOG.append(f"    trazado: circuito {t.system}; {t.panel.step.text()[:160]}")
        m.key("Key_Escape")
        if route_tool.ACTIVE and route_tool.ACTIVE[-1] is t:
            t.finish()
        press("RedAire_Place")
        t = place_tool.ACTIVE[-1]
        for x in (5000, 13000, 21000, 29000, 37000):
            m.move(x, y + 500, z)
            if x == 37000:
                LOG.append(f"    guía en la punta: {t.panel.step.text()[-160:]}")
            m.click(x, y + 500, z)
        t.finish()
        pump(200)
    fans = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Source"]
    check(len(fans) == 2 and abs(fans[1].Placement.Base.y - fans[0].Placement.Base.y) > 5000,
          f"dos extractores donde se pinchó: {[tuple(round(v) for v in o.Placement.Base) for o in fans]}")
    terms = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]
    check(len(terms) == 10, f"{len(terms)} rejillas de extracción ({sorted({o.Modelo for o in terms})})")
    LOG.append(f"  pasos: {todo(doc, 'garaje')}")
    for x in (2000, 10000, 18000, 26000, 34000):
        for y in (0, 25000):
            press("RedAire_GarageNatural")
            m.click(x, y, z)
    nat = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_NaturalOpening"]
    check(len(nat) == 10, f"{len(nat)} rejillas de admisión natural 210-TA")
    CHOICE.append("Repartir detectores")
    press("RedAire_GarageCO")
    CHOICE.append("Central de detección")
    press("RedAire_GarageCO")
    m.click(1000, 1000, z)
    det = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_CODetector"]
    LOG.append(f"  detección: {sorted(getattr(o, 'Elemento', '?') for o in det)}")
    press("RedAire_FanPanel")
    m.click(1000, 2000, z)
    LOG.append(f"  pasos: {todo(doc, 'garaje')}")
    press("RedAire_GarageDistribute")
    nets = commands._networks(doc)
    LOG.append(f"  redes: {[(n.Label, n.Estado[:60]) for n in nets]}")
    for n in nets:
        _n, r = objects.RESULTS.get(n.Name, (None, None))
        if r is not None:
            LOG.append(f"    {n.Label}: avisos {r.warnings[:5]}")
            check(not [w for w in r.warnings if "fondo de saco" in w or "sin caudal" in w],
                  f"{n.Label}: sin fondo de saco")
    press("RedAire_GarageCheck")
    rep = ambientes.check_garage(doc)[0]
    big = float(f.SuperficieUtil) > 1000.0        # unos cm de más al pinchar: pide 11 aberturas en vez de 10
    bad = [(c.item, c.required, c.actual) for c in rep.checks if c.ok is False
           and not (big and c.item.startswith("Aberturas de"))]
    check(not bad, f"Comprobar CTE sin NO CUMPLE: {bad}")
    for b in [] if os.environ.get("REDAIRE_SIN_SALIDAS") else ("RedAire_Report", "RedAire_ExportBC3", "RedAire_Labels", "RedAire_IFC"):
        press(b)
    LOG.append(f"  pasos pendientes al final: {todo(doc, 'garaje')}")
    doc.saveAs(os.path.join(ROOT, "artefactos", "garaje_clics_real.FCStd"))
    App.closeDocument(doc.Name)


def _fans(doc):
    from redaire.gui import objects
    return [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Source"]


def _draw_net(doc, m, z, y, xs, place_dy=500, fan="RedAire_GarageExtractor", auto=False):
    """Equipo con clic, conducto desde su boca y rejillas a clic a lo largo de y (``auto``: con el botón
    «Rejillas a lo largo del conducto», que las propone)."""
    from redaire.gui import place_tool, route_tool
    press(fan)
    m.click(500, y, z)
    press("RedAire_Route")
    t = route_tool.ACTIVE[-1]
    m.move(500, y, z)
    m.click(500, y, z)
    m.click(xs[-1], y, z)
    LOG.append(f"    trazado: circuito {t.system}")
    m.key("Key_Escape")
    if route_tool.ACTIVE and route_tool.ACTIVE[-1] is t:
        t.finish()
    if auto:
        from redaire.gui import grille_layout_tool as glt, objects
        n0 = len([o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"])
        glt.ACTIVE.clear()
        press("RedAire_GrilleLayout")
        m.click((xs[0] + xs[-1]) / 2, y, z)
        pump(200)
        check(bool(glt.ACTIVE), "rejillas propuestas: el clic en el conducto abre la propuesta")
        if glt.ACTIVE:
            t = glt.ACTIVE[-1]
            LOG.append(f"    propuesta: {t.panel.step.text()[:220]} | {t.panel.info.text()[:400]}")
            n = t.layout.count
            t.panel.accept()
            pump(300)
            n1 = len([o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"])
            check(n1 - n0 > 0, f"rejillas propuestas puestas: {n1 - n0} de {n}")
            if n1 - n0 < n:                          # RedAire lo dice («no cabían en su sitio… ponlas con el imán»)
                LOG.append(f"  AVISO: {n - (n1 - n0)} rejilla(s) propuestas no cabían en su sitio")
        return
    press("RedAire_Place")
    t = place_tool.ACTIVE[-1]
    for x in xs:
        m.move(x, y + place_dy, z)
        m.click(x, y + place_dy, z)
    LOG.append(f"    rejillas: {t.panel.step.text()[-200:]}")
    t.finish()
    pump(200)


def _outlets_to_roof(dlg):
    """Como el técnico en «Salida del aire»: cada extractor a cubierta, 1,2 m sobre los edificios y 5 m al
    hueco más próximo (datos de la prueba)."""
    from PySide6 import QtWidgets as W
    cb, tipo = dlg.findChildren(W.QComboBox)[:2]
    spins = dlg.findChildren(W.QDoubleSpinBox)    # orden de PROPS: sobre edificios, …, distancia al hueco
    cb.setCurrentIndex(0)                         # el primero, y «Igual para los extractores que faltan»
    tipo.setCurrentText("cubierta")
    spins[0].setValue(1.2)
    spins[4].setValue(5.0)
    dlg.redaire_copy_to_rest()
    _count("clics", 4)                            # combo, dos números y el botón


def _set_folder(dlg, folder):
    """Carpeta del cuadro «Toda la documentación» (la prueba la deja en artefactos)."""
    from PySide6 import QtWidgets as W
    dlg.findChildren(W.QLineEdit)[0].setText(folder)


def garaje_completo():
    """Garaje de dos sótanos de principio a fin: Madrid con control de humo y admisión natural en el -1; otro
    municipio, con trabajadores y admisión mecánica (impulsor) en el -2. Silenciador, accesorios, conducto EI
    (sin compuertas), CO/NO₂, cuadros, Voronoi, comprobación, informe, BC3, DXF e IFC con IDS."""
    import FreeCAD as App
    from redaire.core import plantas
    from redaire.gui import ambientes, commands, floor_wizard, floors, objects, start
    LOG.append("== Garaje completo: dos sótanos (lo mismo en el mismo sitio en planta)")
    METER.clear()
    doc = start.start(None, "garaje")
    App.setActiveDocument(doc.Name)
    floor_wizard.apply_plan(doc, plantas.plan(2, 0, baja=False, libre=2900.0))
    fls = floors.floors(doc)
    LOG.append(f"  plantas: {[(f.Label, float(f.Cota)) for f in fls]}")
    press("RedAire_GarageSetup")
    s1 = next(f for f in fls if f.Label.endswith("1"))
    s2 = next(f for f in fls if f.Label.endswith("2"))
    rows = {s1.Label: {"Plazas": 40, "Municipio": "Madrid", "ControlHumo": True},
            s2.Label: {"Plazas": 30, "Municipio": "otro", "ControlHumo": False}}
    if any(c[0] == "Trabajadores" for c in ambientes.SETUP_COLS):
        rows[s2.Label]["Trabajadores"] = True
    ambientes.apply_garage_rows(doc, rows)
    for f, natural in ((s1, True), (s2, False)):
        LOG.append(f"  --- {f.Label}")
        floors.activate(f)
        z = float(f.Cota)
        frame(doc, -2000, -2000, 42000, 27000, z)
        m = Mouse()
        press("RedAire_GarageArea")
        for x, y in ((0, 0), (39900, 0), (39900, 24950), (0, 24950)):
            m.click(x, y, z)
        m.key("Key_Return")
        LOG.append(f"  superficie {float(f.SuperficieUtil):.0f} m²; pasos: {todo(doc, 'garaje')}")
        n0 = len(_fans(doc))
        # rejillas de extracción con «Rejillas a lo largo del conducto» (el camino normal; a mano, el impulsor)
        _draw_net(doc, m, z, 7500, (5000, 13000, 21000, 29000, 37000), auto=True)
        _draw_net(doc, m, z, 17500, (5000, 13000, 21000, 29000, 37000), auto=True)
        if natural:
            for x in (2000, 10000, 18000, 26000, 34000):
                for y in (0, 25000):
                    press("RedAire_GarageNatural")
                    m.click(x, y, z)
        else:
            _draw_net(doc, m, z, 12500, (6000, 14000, 22000, 30000), place_dy=-500, fan="RedAire_GarageImpulsor")
        fans = _fans(doc)[n0:]
        LOG.append(f"  ventiladores: {[(o.Label, getattr(o, 'FuncionGaraje', ''), getattr(o, 'Catalogo', ''), getattr(o, 'Modelo', ''), getattr(o, 'Montaje', '')) for o in fans]}")
        LOG.append(f"  pasos: {todo(doc, 'garaje')}")
        press("RedAire_Silencer")
        m.click(2500, 7500, z)
        sil = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_ExtraLoss"
               and getattr(o, "Silenciador", "no") not in ("no", "")]
        check(bool(sil), f"silenciador puesto: {[(o.Label, getattr(o, 'Modelo', '')) for o in sil]}")
        press("RedAire_FanAccessories")
        from redaire.gui import fire_duct_tool             # en garajes no hay compuertas: conducto EI
        fire_duct_tool.ACTIVE.clear()
        press("RedAire_FireDuct")
        if fire_duct_tool.ACTIVE:
            t = fire_duct_tool.ACTIVE[-1]
            m.click(9000, 7500, z)
            done = t.apply()
            check(bool(done), f"conducto EI en el tramo pinchado: {done}")
            LOG.append(f"    conducto EI: {t.panel.step.text()[-220:]}")
            t.finish()
        else:
            check(False, "conducto EI: no se abre la herramienta")
        CHOICE.append("Repartir detectores")
        press("RedAire_GarageCO")
        CHOICE.append("Central de detección")
        press("RedAire_GarageCO")
        m.click(1000, 1000, z)
        CHOICE.append("Paneles de alarma")
        press("RedAire_GarageCO")
        m.click(1000, 24000, z)
        m.key("Key_Escape")
        press("RedAire_FanPanel")
        m.click(1000, 2000, z)
        if natural:
            press("RedAire_FirePanel")
            m.click(1000, 3000, z)
        LOG.append(f"  pasos: {todo(doc, 'garaje')}")
    press("RedAire_GarageDistribute")
    nets = commands._networks(doc)
    check(len(nets) == len(_fans(doc)),              # una red por ventilador (la única de su circuito, sin Origen)
          f"cada ventilador, su red: {[(n.Label, getattr(n, 'Origen', '')) for n in nets]}")
    for n in nets:
        _n, r = objects.RESULTS.get(n.Name, (None, None))
        check(r is not None and not [w for w in r.warnings if "varios ventiladores" in w],
              f"{n.Label}: un solo ventilador")
        LOG.append(f"    {n.Label} [{getattr(n, 'Circuito', '')}]: {n.Estado[:50]}; avisos {r.warnings[:4] if r else '-'}")
    press("RedAire_GarageZones")
    HOOKS["Salida del aire"] = _outlets_to_roof
    press("RedAire_GarageOutlet")
    from redaire.gui import garage_outlet as gout
    exs = gout.extractors(doc)
    check(exs and all(gout.is_set(s) for s in exs), f"salida del aire dicha en los {len(exs)} extractores")
    LOG.append(f"  salida: {[(s.Label, s.SalidaAire) for s in exs]}; pasos: {todo(doc, 'garaje')}")
    press("RedAire_GarageCheck")
    for rep in ambientes.check_garage(doc):
        bad = [(c.item, c.required, c.actual) for c in rep.checks if c.ok is False]
        pend = [c.item for c in rep.checks if c.ok is None]
        LOG.append(f"  CTE {getattr(rep, 'floor', '?')}: NO CUMPLE {bad}; PENDIENTE {pend}")
    doc.saveAs(os.path.join(ROOT, "artefactos", "garaje_completo_antes_ifc.FCStd"))
    if os.environ.get("REDAIRE_TIEMPOS"):            # depuración: cuánto tarda cada componente BIM
        from redaire.gui import bim as _bim
        _orig = _bim._component

        def _timed(doc_, shape, el, group):
            t0 = time.time()
            r = _orig(doc_, shape, el, group)
            doc_.recompute()
            with open(OUTF + ".tiempos", "a", encoding="utf-8") as tf:
                tf.write(f"{time.time() - t0:7.2f} s  {el.ifc_type}  {el.name}  caras {len(shape.Faces)}\n")
            return r
        _bim._component = _timed
    if not os.environ.get("REDAIRE_SIN_SALIDAS"):      # «Toda la documentación»: un cuadro, todo de una vez
        t0 = time.time()
        import tempfile
        docs_dir = tempfile.mkdtemp(prefix="redaire_docs_")     # fuera de artefactos (la CI sube solo ficheros)
        HOOKS["Toda la documentación"] = lambda dlg: _set_folder(dlg, docs_dir)
        press("RedAire_AllDocs")
        LOG.append(f"    RedAire_AllDocs: {time.time() - t0:.0f} s")
        got = sorted(os.listdir(docs_dir)) if os.path.isdir(docs_dir) else []
        LOG.append(f"  documentación: {got}")
        for ext in (".html", ".bc3", ".dxf", ".ifc"):
            check(any(f.endswith(ext) for f in got), f"toda la documentación: sale el {ext}")
    LOG.append(f"  pasos pendientes al final: {todo(doc, 'garaje')}")
    meter_report("garaje", "garaje completo, dos sótanos de 1000 m² (40 y 30 plazas)")
    out = docs_dir if not os.environ.get("REDAIRE_SIN_SALIDAS") else ""
    for fn in sorted(os.listdir(out)) if out else []:
        LOG.append(f"  salida: {fn} ({os.path.getsize(os.path.join(out, fn))} B)")
        if fn.endswith(".bc3"):
            import shutil
            shutil.copy(os.path.join(out, fn), os.path.join(ROOT, "artefactos", "garaje_completo.bc3"))
        if fn.endswith(".ifc"):
            import shutil
            shutil.copy(os.path.join(out, fn), os.path.join(ROOT, "artefactos", "garaje_completo.ifc"))
    doc.saveAs(os.path.join(ROOT, "artefactos", "garaje_completo.FCStd"))
    App.closeDocument(doc.Name)


def _pick_start(uso, proyecto):
    """Cuadro de inicio «RedAire Conductos»: el uso y luego el tipo de proyecto, pulsando sus botones."""
    def hook(dlg):
        from PySide6 import QtWidgets as W
        for want in (uso, proyecto):
            b = next((b for b in dlg.findChildren(W.QPushButton) if b.text().startswith(want)), None)
            check(b is not None, f"inicio: botón «{want}»")
            if b is None:
                return
            b.click()
            pump(50)
            _count("clics")
    return hook


def _floor_wizard(path):
    """Asistente de plantas como el técnico: 1 sótano, siguiente, siguiente, «Elegir plano…» y Terminar."""
    def hook(dlg):
        from PySide6 import QtWidgets as W
        W.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path, ""))
        btn = {b.text(): b for b in dlg.findChildren(W.QPushButton)}
        nxt = btn.get("Siguiente >")
        nxt.click()
        pump(50)
        nxt.click()
        pump(50)
        pick = next(b for b in dlg.findChildren(W.QPushButton) if b.text().startswith("Elegir plano"))
        pick.click()
        pump(50)
        nxt.click()                                   # «Terminar»
        _count("clics", 4)
    return hook


def _garaje_menu_images(doc, z):
    """Imágenes para enseñar el garaje probado: planta, 3D y de cerca la última rejilla de cada red (en su tramo
    final, para ver que el conducto tiene el alto de la rejilla). Apunta la medida del tramo de cada una."""
    import FreeCAD as App
    import FreeCADGui as Gui
    from redaire.gui import objects
    import Part
    art = os.path.join(ROOT, "artefactos")
    v = Gui.ActiveDocument.ActiveView
    # qué se ve: lo que tapa la planta (macizos grandes) y lo que cae fuera de ella (puntos sueltos en la vista)
    hidden = []
    for o in doc.Objects:
        vo = getattr(o, "ViewObject", None)
        sh = getattr(o, "Shape", None)
        if vo is None or not vo.Visibility or sh is None or sh.isNull():
            continue
        bb = sh.BoundBox
        out = bb.XMin > 42000 or bb.XMax < -2000 or bb.YMin > 22000 or bb.YMax < -2000
        big = bb.XLength > 30000 and bb.YLength > 15000 and len(sh.Faces) > 0
        if out or big:
            LOG.append(f"    vista: {'fuera de la planta' if out else 'macizo que tapa la planta'}: {o.Label} "
                       f"({o.TypeId}, {getattr(o, 'Proxy', None).__class__.__name__}) caja "
                       f"{bb.XMin:.0f},{bb.YMin:.0f},{bb.ZMin:.0f} → {bb.XMax:.0f},{bb.YMax:.0f},{bb.ZMax:.0f}")
            if big:
                vo.Visibility = False
                hidden.append(o)

    def fit(x0, y0, z0, x1, y1, z1):
        box = doc.addObject("Part::Feature", "Encuadre")
        box.Shape = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, App.Vector(x0, y0, z0))
        doc.recompute()
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(box)
        Gui.SendMsgToActiveView("ViewSelection")
        Gui.Selection.clearSelection()
        pump(200)
        doc.removeObject(box.Name)
        doc.recompute()
        pump(100)
    v.viewTop()
    fit(-1000, -1000, z, 41000, 21000, z + 10)
    v.saveImage(os.path.join(art, "garaje_menu_planta.png"), 2400, 1300, "White")
    v.viewIsometric()
    fit(-1000, -1000, z, 41000, 21000, z + 3000)
    v.saveImage(os.path.join(art, "garaje_menu_3d.png"), 2400, 1500, "White")
    fans = _fans(doc)
    terms = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"
             and getattr(o, "Tipo", "") != "salida exterior"]
    for k, fan in enumerate(fans):
        fb = fan.Placement.Base
        mine = [t for t in terms if abs(t.Placement.Base.y - fb.y) < 1500 or k == 1 and t.Placement.Base.y < 9000]
        if not mine:
            continue
        last = max(mine, key=lambda t: (t.Placement.Base - fb).Length)
        b = last.Placement.Base
        for n in commands_networks(doc):
            _n, r = objects.RESULTS.get(n.Name, (None, None))
            if r is None:
                continue
            for tr in r.terminals.values():
                if tr.name == last.Label:
                    seg = r.segments.get(tr.route[-1]) if tr.route else None
                    LOG.append(f"    última rejilla de {n.Label}: {last.Label} {tr.size} en el tramo "
                               f"{seg.id if seg else '?'} {seg.section.label() if seg and seg.section else '?'}")
        v.viewIsometric()
        fit(b.x - 2500, b.y - 1500, b.z - 900, b.x + 2500, b.y + 1500, b.z + 600)
        v.saveImage(os.path.join(art, f"garaje_menu_rejilla_final_{k + 1}.png"), 1800, 1200, "White")
    for o in hidden:
        o.ViewObject.Visibility = True


def commands_networks(doc):
    from redaire.gui import commands
    return commands._networks(doc)


def garaje_menu():
    """Juancar (2026-12-20): «prueba el ambiente garaje en FreeCAD». Desde el menú, como el técnico: «Nuevo
    proyecto» → Garaje → Proyecto nuevo; asistente de plantas con el DXF; Reconoce el plano, Cuenta las plazas, zona
    pinchando dentro; dos extractores en la sala de ventiladores del plano (sala-plenum propuesta al colocarlos),
    conductos, rejillas propuestas, admisión natural, CO, cuadros, Repartir, sala de ventiladores (revisión y
    detalle DXF), vertical a cubierta, salida del aire, Voronoi, Comprobar CTE y toda la documentación."""
    import tempfile
    import FreeCAD as App
    import FreeCADGui as Gui
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    import planos_sinteticos as P
    from redaire.gui import (ambientes, arq_tool, commands, fan_room_tool, floors, grille_layout_tool as glt,
                             objects, riser_tool, route_tool, zone_tool)
    LOG.append("== Garaje desde el menú: DXF de 40 × 20 m con sala de ventiladores a plenum")
    METER.clear()
    tmp = tempfile.mkdtemp(prefix="redaire_menu_")
    path = os.path.join(tmp, "garaje_sala.dxf")
    with open(path, "w") as fh:
        fh.write(P.garaje_con_sala())
    n_docs = len(App.listDocuments())
    HOOKS["¿Qué vas a hacer?"] = _pick_start("Garaje", "Proyecto nuevo")
    press("RedAire_Start")
    doc = App.ActiveDocument
    check(len(App.listDocuments()) == n_docs + 1 and ambientes.current(doc) == "garaje",
          f"inicio: documento nuevo de garaje ({doc and doc.Label}, {doc and ambientes.current(doc)})")
    if doc is None or ambientes.current(doc) != "garaje":
        return
    LOG.append(f"  pasos: {todo(doc, 'garaje')}")
    HOOKS["Asistente de plantas"] = _floor_wizard(path)
    press("RedAire_GarageSetup")
    fls = floors.floors(doc)
    check(len(fls) == 1 and getattr(fls[0], "ArchivoDXF", ""), f"plantas con su DXF: "
          f"{[(f.Label, float(f.Cota), os.path.basename(getattr(f, 'ArchivoDXF', ''))) for f in fls]}")
    if not fls:
        return
    f = fls[0]
    floors.activate(f)
    z = float(f.Cota)
    frame(doc, -1000, -1000, 41000, 21000, z)
    m = Mouse()
    press("RedAire_ReadPlan")
    LOG.append(f"    capas: {arq_tool.saved_roles(f)}")
    arq_tool.LAST.clear()
    press("RedAire_CountParking")
    panel = arq_tool.LAST[-1] if arq_tool.LAST else None
    check(panel is not None and panel.n.value() == 24, f"plazas propuestas: {panel and panel.n.value()}")
    if panel is not None:
        panel.accept()
        pump(150)
    check(int(f.Plazas) == 24, f"plazas de la planta: {f.Plazas}")
    press("RedAire_GarageArea")
    m.key("Key_I")
    m.click(15000, 10000, z)
    m.key("Key_Return")
    pump(200)
    zs = zone_tool.zones_of(doc, f)
    # 40 × 20 = 800 m² menos la sala (6,2 × 6,2 = 38,4 m² con su muro) y el pilar: ~761 m²
    check(len(zs) == 1 and 740.0 < float(f.SuperficieUtil) < 800.0,
          f"zona pinchando dentro: {float(f.SuperficieUtil):.2f} m² (sin la sala de ventiladores)")
    LOG.append(f"  pasos: {todo(doc, 'garaje')}")
    # dos extractores dentro de la sala del plano: RedAire propone marcarla (y como plenum por su rótulo)
    nets_xy = (((37000, 17000), [(5000, 17000)]),
               ((37000, 15000), [(31000, 15000), (31000, 6000), (5000, 6000)]))
    for (fx, fy), pts in nets_xy:
        press("RedAire_GarageExtractor")
        m.click(fx, fy, z)
        press("RedAire_Route")
        t = route_tool.ACTIVE[-1]
        m.move(fx, fy, z)
        m.click(fx, fy, z)
        for x, y in pts:
            m.click(x, y, z)
        LOG.append(f"    trazado: circuito {t.system}; {t.panel.step.text()[:200]}")
        m.key("Key_Escape")
        if route_tool.ACTIVE and route_tool.ACTIVE[-1] is t:
            t.finish()
        glt.ACTIVE.clear()
        press("RedAire_GrilleLayout")
        mx, my = (pts[-1][0] + 20000) / 2, pts[-1][1]
        m.click(mx, my, z)
        pump(200)
        check(bool(glt.ACTIVE), f"rejillas propuestas en el conducto de y={my}")
        if glt.ACTIVE:
            g = glt.ACTIVE[-1]
            LOG.append(f"    propuesta: {g.panel.step.text()[:200]} | {g.panel.info.text()[:300]}")
            g.panel.accept()
            pump(300)
    rooms = fan_room_tool.rooms(doc)
    check(len(rooms) == 1 and bool(rooms[0].Plenum),
          f"sala de ventiladores propuesta al colocar el extractor: {[(r.Label, round(r.Area, 1), r.Plenum) for r in rooms]}")
    fans = _fans(doc)
    terms = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]
    LOG.append(f"  ventiladores: {[(o.Label, getattr(o, 'Catalogo', ''), getattr(o, 'Modelo', ''), getattr(o, 'Ubicacion', '')) for o in fans]}; rejillas {len(terms)}")
    check(len(fans) == 2, f"dos extractores: {len(fans)}")
    for x in (2000, 9000, 16000, 23000):
        for y in (0, 20000):
            press("RedAire_GarageNatural")
            m.click(x, y, z)
    CHOICE.append("Repartir detectores")
    press("RedAire_GarageCO")
    CHOICE.append("Central de detección")
    press("RedAire_GarageCO")
    m.click(1000, 1000, z)
    press("RedAire_FanPanel")
    m.click(1000, 2000, z)
    LOG.append(f"  pasos: {todo(doc, 'garaje')}")
    press("RedAire_GarageDistribute")
    nets = commands._networks(doc)
    for n in nets:
        _n, r = objects.RESULTS.get(n.Name, (None, None))
        LOG.append(f"    {n.Label}: {n.Estado[:80]}; avisos {r.warnings[:5] if r else '-'}")
        check(r is not None and not [w for w in r.warnings if "fondo de saco" in w or "sin caudal" in w],
              f"{n.Label}: calculada sin fondo de saco")
    press("RedAire_FanRoom")
    if rooms:
        res = fan_room_tool.analyze(doc, rooms[0])
        LOG.append(f"    sala: {[fan_room_tool.fr.row_text(x)[:160] for x, _sh in res][:12]}")
        out = fan_room_tool.export_detail(doc, rooms[0], res, os.path.join(tmp, "sala.dxf"))
        check(out is not None and os.path.exists(os.path.join(tmp, "sala.dxf")), "detalle DXF de la sala")
        chk = fan_room_tool.plenum_checks(doc, rooms[0])
        LOG.append(f"    sala-plenum: {chk}"[:600])
    Gui.Control.closeDialog()
    pump(100)
    # vertical del primer extractor a cubierta (sin plano de cubierta: estimada y avisada)
    n0 = len(riser_tool.roof_verticals(doc))
    press("RedAire_RoofRiser")
    m.click(37000, 17000, z + float(getattr(f, "AlturaInstalacion", 2500.0) or 2500.0))
    pump(300)
    vs = riser_tool.roof_verticals(doc)
    LOG.append(f"    vertical: {Gui.getMainWindow().statusBar().currentMessage()[:500]}")
    check(len(vs) == n0 + 1, f"vertical a cubierta: {[(v.Label, v.Origen, v.Forjados, round(v.CotaCubierta)) for v in vs]}")
    press("RedAire_GarageZones")
    HOOKS["Salida del aire"] = _outlets_to_roof
    press("RedAire_GarageOutlet")
    press("RedAire_GarageCheck")
    for rep in ambientes.check_garage(doc):
        bad = [(c.item, c.required, c.actual) for c in rep.checks if c.ok is False]
        pend = [c.item for c in rep.checks if c.ok is None]
        LOG.append(f"  CTE {getattr(rep, 'floor', '?')}: NO CUMPLE {bad}; PENDIENTE {pend}")
    docs_dir = tempfile.mkdtemp(prefix="redaire_docs_")
    HOOKS["Toda la documentación"] = lambda dlg: _set_folder(dlg, docs_dir)
    t0 = time.time()
    press("RedAire_AllDocs")
    got = sorted(os.listdir(docs_dir))
    LOG.append(f"    RedAire_AllDocs: {time.time() - t0:.0f} s; {got}")
    for ext in (".html", ".bc3", ".dxf", ".ifc"):
        check(any(x.endswith(ext) for x in got), f"toda la documentación: sale el {ext}")
    LOG.append(f"  pasos pendientes al final: {todo(doc, 'garaje')}")
    meter_report("garaje", "garaje desde el menú, un sótano de 800 m² con sala de ventiladores (24 plazas)", "garaje_menu")
    import shutil
    for fn in got:
        if fn.endswith((".bc3", ".ifc", ".html")):
            shutil.copy(os.path.join(docs_dir, fn), os.path.join(ROOT, "artefactos", "garaje_menu" + os.path.splitext(fn)[1]))
    shutil.copy(os.path.join(tmp, "sala.dxf"), os.path.join(ROOT, "artefactos", "garaje_menu_sala.dxf")) \
        if os.path.exists(os.path.join(tmp, "sala.dxf")) else None
    _garaje_menu_images(doc, z)
    doc.saveAs(os.path.join(ROOT, "artefactos", "garaje_menu.FCStd"))
    App.closeDocument(doc.Name)


def oficina():
    """Climatización de oficinas: recuperador guiado, conducto desde su boca de impulsión, difusores y cálculo."""
    import FreeCAD as App
    from redaire.core import plantas
    from redaire.gui import commands, floor_wizard, floors, objects, place_tool, route_tool, start
    LOG.append("== Oficina (climatización) con recuperador")
    doc = start.start(None, "clima_oficinas")
    App.setActiveDocument(doc.Name)
    floor_wizard.apply_plan(doc, plantas.plan(0, 1, baja=True, libre=2700.0))
    f = floors.floors(doc)[0]
    floors.activate(f)
    z = float(f.Cota)
    frame(doc, -2000, -2000, 16000, 10000, z)
    m = Mouse()
    LOG.append(f"  pasos: {todo(doc, '')}")
    press("RedAire_Recovery")
    m.click(1000, 4000, z)
    recs = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Recovery"]
    check(len(recs) == 1, f"recuperador: {[(o.Label, getattr(o, 'Catalogo', ''), getattr(o, 'Modelo', '')) for o in recs]}")
    LOG.append(f"  pasos: {todo(doc, '')}")
    if recs:
        from redaire.gui import objects as ob
        try:
            ports = ob.recovery_ports(recs[0])
            LOG.append(f"  bocas: {[(k, tuple(round(c) for c in v[0])) for k, v in ports.items()] if isinstance(ports, dict) else ports}")
        except Exception as e:   # noqa: BLE001
            LOG.append(f"  bocas: {e}")
    press("RedAire_Route")
    t = route_tool.ACTIVE[-1]
    LOG.append(f"    trazado: circuito {t.system}; {t.panel.step.text()[:200]}")
    m.key("Key_Escape")
    if route_tool.ACTIVE and route_tool.ACTIVE[-1] is t:
        t.finish()
    LOG.append(f"  pasos pendientes: {todo(doc, '')}")
    doc.saveAs(os.path.join(ROOT, "artefactos", "oficina_clics_real.FCStd"))
    App.closeDocument(doc.Name)


def flexible_difusor():
    """Oficina: conducto, difusores DF-RA (plenum con boca lateral), un lineal DF-LIT y una boca BEAK, colocados
    con clics; «Flexible a difusores», cálculo, documentación (BC3, IFC) y el flexible llegando a cada boca."""
    import math
    import FreeCAD as App
    import FreeCADGui as Gui
    from redaire.core import geom3d, plantas, termgeo
    from redaire.gui import commands, floor_wizard, floors, objects, place_tool, route_tool, start
    LOG.append("== Oficina: flexible a la boca de los difusores")
    doc = start.start(None, "clima_oficinas")
    App.setActiveDocument(doc.Name)
    floor_wizard.apply_plan(doc, plantas.plan(0, 1, baja=True, libre=2700.0))
    f = floors.floors(doc)[0]
    floors.activate(f)
    z = float(f.Cota)
    frame(doc, -1000, -1000, 11000, 7000, z)
    m = Mouse()
    press("RedAire_Source")
    m.click(500, 3000, z)
    press("RedAire_Route")
    t = route_tool.ACTIVE[-1]
    m.move(500, 3000, z)
    m.click(500, 3000, z)
    m.click(9500, 3000, z)
    m.key("Key_Escape")
    if route_tool.ACTIVE and route_tool.ACTIVE[-1] is t:
        t.finish()
    lines = [o for o in doc.Objects if o.TypeId == "Part::Feature" and hasattr(o.Shape, "Edges") and
             len(o.Shape.Edges) == 1 and not objects.proxy_type(o)]
    zd = [round(o.Shape.Edges[0].Vertexes[0].Point.z) for o in lines]
    LOG.append(f"  conducto a la cota {zd}")
    press("RedAire_Place")
    pt = place_tool.ACTIVE[-1]
    pn = pt.panel
    zc = (max(zd) if zd else z + 2450.0) - z            # eje del conducto sobre el suelo
    # cara del DF-RA a la cota de su boca lateral (llega en horizontal); lineal y boca, 450 mm bajo el eje (bajada)
    puestos = (("difusor", "KOOLAIR DF-RA", 300, [(3000, 4800), (6000, 4800)], zc - 150.0),
               ("difusor", "KOOLAIR DF-LIT-E-4.0", 200, [(4500, 1300)], zc - 450.0),
               ("boca", "KOOLAIR KVE (impulsión)", 100, [(8000, 1300)], zc - 450.0))
    CARAS = {}
    for kind, model, q, pts, cara in puestos:
        CARAS[model] = cara
        pn.kind.setCurrentIndex(max(pn.kind.findText(kind), 0))
        i = pn.model.findText(model)
        check(i >= 0, f"modelo {model} en la lista de impulsión")
        pn.model.setCurrentIndex(max(i, 0))
        pn.flow.setValue(q)
        pn.height.setValue(cara)
        for x, y in pts:
            m.move(x, y, z)
            m.click(x, y, z)
    LOG.append(f"    colocar: {pn.step.text()[-200:]} | {pn.status.text()[:300]}")
    pt.finish()
    pump(200)
    terms = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]
    check(len(terms) == 4, f"terminales colocados: {[(o.Label, o.Modelo) for o in terms]}")
    nets = commands._networks(doc)
    check(len(nets) == 1, f"una red: {[n.Label for n in nets]}")
    if not nets:
        return
    Gui.Selection.clearSelection()
    # Juancar (0.180.0): en climatización el flexible viene puesto y el botón está en la barra de trazado
    from redaire.gui import clima_local, toolbars
    barra = dict(toolbars._CLIMA).get("RedAire · Trazado climatización", [])
    check(all(c in barra for c in ("RedAire_Flex", "RedAire_ClimaLocal", "RedAire_ClimaReparto")),
          f"barra de trazado de climatización con flexible y locales: {barra}")
    check(bool(getattr(nets[0], "FlexibleDifusores", False)), "Flexible a difusores puesto por defecto en la red")
    # local climatizado de 60 m² con clics: 6 personas (DB-SI) × 12,5 l/s (IDA 2) = 270 m³/h en sus 4 difusores
    press("RedAire_ClimaLocal")
    for x, y in [(0, 0), (10000, 0), (10000, 6000), (0, 6000)]:
        m.click(x, y, z)
    m.key("Key_Return")
    pump(200)
    lcs = clima_local.locales(doc)
    check(len(lcs) == 1, f"local climatizado con 4 clics: {[(o.Label, round(o.Area, 1)) for o in lcs]}")
    if lcs:
        lc = lcs[0]
        LOG.append(f"  {lc.Label}: {lc.Area:.1f} m², {lc.PersonasCalculo} personas, aire exterior "
                   f"{lc.AireExterior:.0f} m³/h, caudal {lc.CaudalLocal:.0f} m³/h; {lc.Criterio[:160]}")
        check(str(lc.ViewObject.DisplayMode) not in ("", "-1"), f"{lc.Label} se ve en el modelo "
              f"(DisplayMode {lc.ViewObject.DisplayMode!r})")
        pers = math.ceil(round(lc.Area, 2) / 10.0)           # el clic engancha a ±40 mm: 60 m² o un poco más
        q = pers * 12.5 * 3.6
        each = math.ceil(q / 4 / 10.0) * 10
        check(abs(lc.Area - 60.0) < 1.0 and lc.PersonasCalculo == pers and abs(lc.CaudalLocal - q) < 1,
              f"local de {lc.Area:.1f} m²: {pers} personas (DB-SI 10 m²/p) y {q:.0f} m³/h (RITE IDA 2)")
        qs = sorted(round(float(o.Caudal)) for o in terms)
        LOG.append(f"  caudal de los difusores tras cerrar el local: {qs}")
        check(qs == [each] * 4, f"{q:.0f} m³/h repartidos en los 4 difusores a {each} m³/h: {qs}")
        LOG.append(f"  pasos: {todo(doc, 'clima_oficinas')}")
    press("RedAire_Calculate")
    net, res = objects.RESULTS.get(nets[0].Name, (None, None))
    check(res is not None, f"red calculada: {nets[0].Estado[:80]}")
    if res is None:
        return
    LOG.append(f"  flexibles: {res.flex}")
    ders = [(f.node, f.subtype, f.detail) for f in res.fittings.values() if f.kind == "derivacion" and f.path == "ramal"]
    LOG.append(f"  derivaciones a los difusores: {ders}")
    LOG.append(f"  avisos: {res.warnings}")
    from redaire.core.data import load_config
    pl = geom3d.plan(net, res, load_config())
    rc = []
    if getattr(nets[0], "TipoConducto", "") == "climaver":   # Juancar: cuadrado a redondo excéntrica, cara recta
        rc = [(g.node, g.subtype) for g in pl.fittings if g.kind == "reduccion" and g.section_out is not None
              and g.section_in.shape == "rectangular" and g.section_out.shape == "circular"]
        LOG.append(f"  paso de rectangular a circular: {rc}")
        mal = [nd for nd, sub in rc if not sub.startswith("excéntrica")]
        check(not mal, f"CLIMAVER: el paso a circular es una transformación excéntrica ({mal})")
        trm = [p.ref for p in res.une.pieces if p.kind == "transformacion"]
        LOG.append(f"  transformaciones medidas (UNE 100716 3.13): {trm}")
        check(len(trm) == len(rc), f"CLIMAVER: cada transformación entra en la medición ({len(trm)} de {len(rc)})")
        check(all(sub == "zapato" for _, sub, _ in ders), "CLIMAVER: cada salida circular al difusor es un zapato")
    tgs = {g.tid: g for g in termgeo.plan_terminals(net, res, pl)}
    for tid, tt in net.terminals.items():
        tr = res.terminals[tid]
        flex = [sid for sid in tr.route if res.segments[sid].material == "flexible"]
        last = tr.route[-1] if tr.route else None
        sg = pl.segments.get(last)
        g = tgs.get(tid)
        face = min(p.origin[2] for p in g.prims) if g and g.prims else None
        # dónde acaba el flexible y dónde está la boca del terminal (cuello más alto o boca lateral)
        end = sg.end if sg else None
        boca = max((p for p in g.prims if p.kind == "cyl"), key=lambda p: p.origin[2] + p.params[1] + p.params[2],
                   default=None) if g else None
        LOG.append(f"  {tr.name} {tr.model} {tr.size}: flexible {[(s, res.segments[s].section.label(), round(res.segments[s].length, 2)) for s in flex]}; "
                   f"fin del flexible {tuple(round(c) for c in end) if end else '-'}; cara a {face and round(face - z)} mm; "
                   f"{g.note[:120] if g else ''}")
        check(bool(flex), f"{tr.name}: le llega flexible")
        cara = CARAS.get(tr.model, 0.0)
        import re
        if tr.model == "KOOLAIR DF-RA" and g and "PDL-RE" in g.note:   # boca lateral centrada en D, al eje
            dd = re.search(r"×D(\d+)", g.note)
            cara = zc - float(dd.group(1)) / 2 if dd else cara
        check(face is not None and abs(face - z - cara) < 2, f"{tr.name}: cara a {cara:.0f} mm (pinchada)")
        if end and boca is not None:
            top = boca.origin[2] + boca.params[1] + boca.params[2] if abs(boca.frame[2][2]) > 0.9 else boca.origin[2]
            gap = math.dist(end, (boca.origin[0], boca.origin[1], top)) if abs(boca.frame[2][2]) > 0.9 else \
                math.dist(end, boca.origin)
            LOG.append(f"    flexible → boca: {gap:.0f} mm; Ø flexible {res.segments[last].section.a:.0f}, "
                       f"Ø boca {2 * boca.params[0]:.0f}")
            check(gap < 5, f"{tr.name}: el flexible llega a la boca ({gap:.0f} mm)")
    import tempfile
    docs_dir = tempfile.mkdtemp(prefix="redaire_docs_")
    HOOKS["Toda la documentación"] = lambda dlg: _set_folder(dlg, docs_dir)
    press("RedAire_AllDocs")
    got = sorted(os.listdir(docs_dir)) if os.path.isdir(docs_dir) else []
    LOG.append(f"  documentación: {got}")
    import shutil
    for fn in got:
        path = os.path.join(docs_dir, fn)
        if fn.endswith(".bc3"):
            txt = open(path, encoding="cp1252", errors="replace").read()
            lin = [x for x in txt.splitlines() if "lexible" in x]
            LOG.append(f"  BC3 flexible: {lin[:6]}")
            check(any("Conducto flexible" in x for x in lin), "BC3: partida de conducto flexible")
            shutil.copy(path, os.path.join(ROOT, "artefactos", "flexible_difusor.bc3"))
        if fn.endswith(".ifc"):
            try:
                import ifcopenshell
                ifc = ifcopenshell.open(path)
                segs = ifc.by_type("IfcDuctSegment")
                flx = [s for s in segs if str(getattr(s, "PredefinedType", "")) == "FLEXIBLESEGMENT"]
                fits = [s for s in ifc.by_type("IfcDuctFitting") if "flexible" in (s.Name or "")]
                ats = ifc.by_type("IfcAirTerminal")
                LOG.append(f"  IFC: {len(segs)} tramos, {len(flx)} flexibles, curvas de flexible {len(fits)}, "
                           f"{len(ats)} difusores; piezas {sorted({(x.Name or '')[:40] for x in ifc.by_type('IfcDuctFitting')})[:12]}")
                check(len(flx) >= 4, "IFC: tramos flexibles (FLEXIBLESEGMENT)")
                check(len(ats) == 4, "IFC: los 4 difusores")
            except Exception as e:   # noqa: BLE001
                FAIL.append(f"IFC del flexible: {e}")
            shutil.copy(path, os.path.join(ROOT, "artefactos", "flexible_difusor.ifc"))
    v = Gui.ActiveDocument.ActiveView
    v.viewIsometric()
    Gui.Selection.clearSelection()                    # encuadre: la red, sus difusores y el equipo
    for o in doc.Objects:
        if objects.proxy_type(o) in ("RedAire_Network", "RedAire_Terminal", "RedAire_Source"):
            Gui.Selection.addSelection(o)
    Gui.SendMsgToActiveView("ViewSelection")
    Gui.Selection.clearSelection()
    pump(300)
    v.saveImage(os.path.join(ROOT, "artefactos", "flexible_difusor_3d.png"), 1800, 1100, "White")
    for tid, tt in net.terminals.items():             # detalle de cada difusor con su flexible
        p = net.nodes[tt.node].xyz
        b = doc.addObject("Part::Feature", "Zoom")
        import Part
        b.Shape = Part.makeBox(1400, 1400, 900, App.Vector(p[0] - 700, p[1] - 700, z + 2400))
        doc.recompute()
        b.Visibility = True
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(b)
        Gui.SendMsgToActiveView("ViewSelection")
        Gui.Selection.clearSelection()
        doc.removeObject(b.Name)
        doc.recompute()
        v.viewAxonometric() if hasattr(v, "viewAxonometric") else None
        pump(300)
        v.saveImage(os.path.join(ROOT, "artefactos", f"flexible_{res.terminals[tid].name}.png"), 1200, 900, "White")
    import Part
    cerca = [(nd, "zapato") for nd, sub, _ in ders if sub == "zapato"]
    if getattr(nets[0], "TipoConducto", "") == "climaver":
        cerca += [(nd, "transformacion") for nd, _ in rc]
    for nd, que in cerca:                             # vista de cerca de cada pieza (zapato, tapa con manguito)
        p = net.nodes[nd].xyz
        for vista, nombre in (("viewIsometric", "iso"), ("viewTop", "planta"), ("viewFront", "alzado")):
            b = doc.addObject("Part::Feature", "Zoom")
            b.Shape = Part.makeBox(900, 900, 600, App.Vector(p[0] - 450, p[1] - 450, p[2] - 300))
            doc.recompute()
            getattr(v, vista)()
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(b)
            Gui.SendMsgToActiveView("ViewSelection")
            Gui.Selection.clearSelection()
            doc.removeObject(b.Name)
            doc.recompute()
            pump(300)
            v.saveImage(os.path.join(ROOT, "artefactos", f"cerca_{que}_{nd}_{nombre}.png"), 1600, 1200, "White")
    doc.saveAs(os.path.join(ROOT, "artefactos", "flexible_difusor.FCStd"))
    App.closeDocument(doc.Name)


def vivienda():
    """Ventilación de viviendas (VMC individual): locales por clics, datos, extractor, conducto, bocas y HS 3."""
    import FreeCAD as App
    from PySide6 import QtWidgets as W
    from redaire.core import plantas
    from redaire.gui import commands, floor_wizard, floors, objects, place_tool, plan_extras, route_tool, start
    from redaire.gui import viviendas
    LOG.append("== Vivienda (VMC individual, HS 3) de 1 dormitorio")
    doc = start.start(None, "ventilacion_viviendas")
    App.setActiveDocument(doc.Name)
    floor_wizard.apply_plan(doc, plantas.plan(0, 1, baja=True, libre=2500.0))
    f = floors.floors(doc)[0]
    floors.activate(f)
    z = float(f.Cota)
    frame(doc, -1000, -1000, 9000, 7000, z)
    m = Mouse()
    LOG.append(f"  pasos al empezar: {todo(doc, 'ventilacion_viviendas')}")
    orig = W.QInputDialog.getItem
    rooms_ = [("Dormitorio principal", [(0, 0), (3000, 0), (3000, 3000), (0, 3000)]),
              ("Salón-comedor / estar / estudio", [(3000, 0), (7000, 0), (7000, 3000), (3000, 3000)]),
              ("Cocina", [(0, 3000), (3000, 3000), (3000, 5000), (0, 5000)]),
              ("Baño", [(3000, 3000), (5000, 3000), (5000, 5000), (3000, 5000)])]
    for label, pts in rooms_:
        W.QInputDialog.getItem = staticmethod(lambda *a, _l=label, **k: (SEEN.append(("pregunta", a[1], a[2][:200])),
                                                                         (_l, True))[1])
        press("RedAire_DwRoom")
        for x, y in pts:
            m.click(x, y, z)
        m.key("Key_Return")
        pump(200)
    W.QInputDialog.getItem = orig
    rs = viviendas.rooms(doc)
    check(len(rs) == 4, f"locales: {[(o.Label, o.Vivienda, round(o.Area, 1), str(o.TipoLocal)) for o in rs]}")
    check(len(viviendas.dwellings(doc)) == 1, f"una sola vivienda: {viviendas.dwellings(doc)}")
    for o in rs:
        LOG.append(f"    {o.Label}: adm {o.CaudalAdmision} ext {o.CaudalExtraccion} l/s; {o.Abertura}")
    press("RedAire_DwSetup")
    # condiciones de obra (guía): sin indicar → PENDIENTE; luego los datos del cuadro (aireador, ventanas, campana)
    from redaire.core import viviendas as V
    (_v, _d, _st, _rows, _du, status, warns), = viviendas.check_all(doc)
    check(status == "PENDIENTE" and any("1,80 m" in w for w in warns), f"obra sin indicar: {status}")
    viviendas.apply_data(doc, {"viviendas": {"A": dict(viviendas.settings(doc, "A"), campana=V.KITCHEN_DUCT[1])},
                               "locales": {}, "obra": {o.Name: dict(h=2100, win=0.1 * o.Area) for o in rs}})
    LOG.append(f"  pasos: {todo(doc, 'ventilacion_viviendas')}")
    press("RedAire_Source")
    m.click(6000, 4000, z)
    press("RedAire_Route")
    t = route_tool.ACTIVE[-1] if route_tool.ACTIVE else None
    for x, y in ((6000, 4000), (1000, 4000)):
        m.click(x, y, z)
    m.key("Key_Escape")
    pump(150)
    if t is not None and route_tool.ACTIVE and route_tool.ACTIVE[-1] is t:
        t.finish()
    for x in (1500, 4000):
        press("RedAire_Place")
        t = place_tool.ACTIVE[-1]
        m.move(x, 4000, z)
        LOG.append(f"    guía boca: {t.panel.step.text()[:300]}")
        from redaire.gui import ambientes
        try:
            hint = ambientes.spacing_hint(doc, (x, 4000, z + 2400))
        except Exception as e:   # noqa: BLE001
            hint = f"excepción {e!r}"
        check("200 mm" in hint, f"guía del local bajo el ratón: {hint[:160]}")
        LOG.append(f"    altura {t.panel.height.value()}, circuito {getattr(t.panel, 'circuit', None) and t.panel.circuit.currentData()}")
        m.click(x, 4000, z)
        LOG.append(f"    estado: {t.panel.status.text()[:300]}")
        t.finish()
        pump(150)
    terms = [(o.Label, tuple(round(c) for c in o.Placement.Base), getattr(o, "Sistema", "")) for o in doc.Objects
             if objects.proxy_type(o) == "RedAire_Terminal"]
    LOG.append(f"  bocas: {terms}")
    commands.auto_calculate(doc, show=False)
    for n in doc.Objects:
        if objects.proxy_type(n) == "RedAire_Network" and n.Name in objects.RESULTS:
            net, res = objects.RESULTS[n.Name]
            LOG.append(f"  red {n.Label}: {getattr(n, 'TipoRed', '')}/{net.settings.system}; terminales "
                       f"{[(t.name, tuple(round(c) for c in net.nodes[t.node].xyz)) for t in res.terminals.values()]}")
    LOG.append(f"  pasos: {todo(doc, 'ventilacion_viviendas')}")
    press("RedAire_DwDistribute")
    press("RedAire_DwCheck")
    commands.auto_calculate(doc, show=False)
    for v, d, st, rows, ducts, status, warns in viviendas.check_all(doc):
        LOG.append(f"    vivienda {v}: {status}; tramos {[(n, round(q, 1), round(a), round(nd)) for n, q, a, nd, _ok in ducts]}")
        check(status == "CUMPLE", f"HS 3 vivienda {v}: {status} {warns}")
    ex = [e for e in plan_extras.collect(doc) if e.kind == "local_vivienda"]
    check(len(ex) == 4, f"locales en el DXF: {len(ex)}")
    LOG.append(f"  pasos pendientes: {todo(doc, 'ventilacion_viviendas')}")
    doc.saveAs(os.path.join(ROOT, "artefactos", "vivienda_clics_real.FCStd"))
    App.closeDocument(doc.Name)


def plano():
    """Reconocer plano (planos inventados de tests/planos_sinteticos.py): capas, contar plazas, zona de garaje
    pinchando dentro con clics de verdad y locales de vivienda desde sus rótulos."""
    import tempfile
    import FreeCAD as App
    import FreeCADGui as Gui
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    import planos_sinteticos as P
    from redaire.gui import arq_tool, floors, start, viviendas, zone_tool
    LOG.append("== Reconocer plano: garaje 40 × 20 m (24 plazas, una moto, un pilar) y vivienda de 3 locales")
    tmp = tempfile.mkdtemp(prefix="redaire_plano_")
    doc = start.start(None, "garaje")
    App.setActiveDocument(doc.Name)
    f = floors.make_floor(doc, "Sótano 1", -3000.0)
    path = os.path.join(tmp, "garaje.dxf")
    open(path, "w").write(P.garaje())
    floors.load_plan(f, path, "mm")
    floors.activate(f)
    z = float(f.Cota)
    frame(doc, -1000, -1000, 41000, 21000, z)
    m = Mouse()
    press("RedAire_ReadPlan")
    check(arq_tool.saved_roles(f).get("PLAZAS") == "plazas", f"capas: {arq_tool.saved_roles(f)}")
    press("RedAire_CountParking")
    panel = arq_tool.LAST[-1] if arq_tool.LAST else None
    check(panel is not None and panel.n.value() == 24, f"plazas propuestas: {panel and panel.n.value()}")
    LOG.append(f"    panel: {panel and panel.step.text()[:300]}")
    if panel is not None:
        panel.accept()
        pump(150)
    check(int(f.Plazas) == 24, f"plazas de la planta: {f.Plazas}")
    press("RedAire_GarageArea")
    m.key("Key_I")
    m.click(15000, 14000, z)
    m.key("Key_Return")
    pump(200)
    zs = zone_tool.zones_of(doc, f)
    check(len(zs) == 1 and abs(float(f.SuperficieUtil) - 799.8) < 1.0,
          f"zona pinchando dentro: {float(f.SuperficieUtil):.2f} m², descuento {zs and zs[0].Descuento}")
    check(doc.getObject("ContornoPropuesto") is None and doc.getObject("PlazasReconocidas") is None,
          "sin dibujos provisionales al terminar")
    App.closeDocument(doc.Name)

    doc = start.start(None, "ventilacion_viviendas")
    App.setActiveDocument(doc.Name)
    f = floors.make_floor(doc, "Planta 1", 3000.0)
    path = os.path.join(tmp, "vivienda.dxf")
    open(path, "w").write(P.vivienda())
    floors.load_plan(f, path, "mm")
    floors.activate(f)
    z = float(f.Cota)
    frame(doc, -1000, -1000, 11000, 9000, z)
    m = Mouse()
    press("RedAire_ReadPlan")
    press("RedAire_DwFromPlan")
    m.click(-500, -500, z)
    m.click(10500, 9000, z)
    pump(300)
    rs = viviendas.rooms(doc)
    check(len(rs) == 3, f"locales desde el plano: {[(o.Label, o.Vivienda, round(o.Area, 2)) for o in rs]}")
    Gui.Control.closeDialog()
    App.closeDocument(doc.Name)


def oficina_fancoil():
    """Juancar (2026-12-20): local de oficina de 20 m² con un fancoil, conducto de fibra (CLIMAVER), una te y dos
    difusores rotacionales de 16 ranuras (KOOLAIR DF-RA 16) con flexible. Planta, 3D, detalles, BC3 e IFC."""
    import FreeCAD as App
    import FreeCADGui as Gui
    from redaire.core import geom3d, plantas
    from redaire.core.data import load_config
    from redaire.gui import clima_local, commands, floor_wizard, floors, objects, place_tool, route_tool, start
    LOG.append("== Oficina de 20 m² con fancoil, CLIMAVER, te y dos DF-RA 16")
    doc = start.start(None, "clima_oficinas")
    App.setActiveDocument(doc.Name)
    floor_wizard.apply_plan(doc, plantas.plan(0, 1, baja=True, libre=2700.0))
    f = floors.floors(doc)[0]
    floors.activate(f)
    z = float(f.Cota)
    frame(doc, -1000, -1000, 6000, 5000, z)
    m = Mouse()
    QFC = 534.0                    # Daikin FWD04AT a velocidad baja (catálogo): caudal que mueve el fancoil
    HOOKS["Local 1"] = lambda dlg: [w.setValue(QFC) for w in dlg.findChildren(__import__("PySide6").QtWidgets.QDoubleSpinBox)]
    press("RedAire_ClimaLocal")
    for x, y in [(0, 0), (5000, 0), (5000, 4000), (0, 4000)]:
        m.click(x, y, z)
    m.key("Key_Return")
    pump(200)
    lcs = clima_local.locales(doc)
    check(len(lcs) == 1, f"local de 20 m²: {[(o.Label, round(o.Area, 1), o.CaudalLocal) for o in lcs]}")
    press("RedAire_Route")
    t = route_tool.ACTIVE[-1]
    for x, y in [(600, 2000), (2500, 2000)]:
        m.move(x, y, z)
        m.click(x, y, z)
    m.key("Key_Escape")
    if route_tool.ACTIVE and route_tool.ACTIVE[-1] is t:
        t.finish()
    for yb in (900, 3100):                         # la te: dos ramales opuestos desde el final del principal
        press("RedAire_Route")
        t = route_tool.ACTIVE[-1]
        for x, y in [(2500, 2000), (2500, yb)]:
            m.move(x, y, z)
            m.click(x, y, z)
        m.key("Key_Escape")
        if route_tool.ACTIVE and route_tool.ACTIVE[-1] is t:
            t.finish()
    press("RedAire_Fancoil")
    m.click(600, 2000, z)
    pump(200)
    fcs = [o for o in doc.Objects if getattr(o, "TipoEquipo", "") == "fancoil"]
    check(len(fcs) == 1, f"fancoil colocado: {[o.Label for o in fcs]}")
    if fcs:
        fcs[0].CatalogoFancoil = "FWD04AT"
    lines = [o for o in doc.Objects if o.TypeId == "Part::Feature" and hasattr(o.Shape, "Edges") and
             len(o.Shape.Edges) == 1 and not objects.proxy_type(o)]
    zc = max(round(o.Shape.Edges[0].Vertexes[0].Point.z) for o in lines) - z if lines else 2450.0
    press("RedAire_Place")
    pt = place_tool.ACTIVE[-1]
    pn = pt.panel
    pn.kind.setCurrentIndex(max(pn.kind.findText("difusor"), 0))
    pn.model.setCurrentIndex(max(pn.model.findText("KOOLAIR DF-RA"), 0))
    pn.flow.setValue(QFC / 2)
    pn.height.setValue(zc - 150.0)
    for x, y in [(2500, 900), (2500, 3100)]:
        m.move(x, y, z)
        m.click(x, y, z)
    pt.finish()
    pump(200)
    terms = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]
    for o in terms:
        o.Medida = "16"                            # 16 ranuras, como pide Juancar
    check(len(terms) == 2, f"dos difusores: {[(o.Label, o.Modelo, o.Medida) for o in terms]}")
    press("RedAire_ClimaReparto")
    nets = commands._networks(doc)
    check(len(nets) == 1, f"una red: {[n.Label for n in nets]}")
    if not nets:
        return
    LOG.append(f"  red: TipoConducto {getattr(nets[0], 'TipoConducto', '?')}, flexible {nets[0].FlexibleDifusores}")
    press("RedAire_Calculate")
    net, res = objects.RESULTS.get(nets[0].Name, (None, None))
    check(res is not None, f"red calculada: {nets[0].Estado[:80]}")
    if res is None:
        return
    LOG.append(f"  fancoil: {getattr(res.fancoil, 'text', '-')}")
    for sid, sg in res.segments.items():
        LOG.append(f"  {sid}: {sg.section.label()} {sg.q:.0f} m³/h {sg.length:.2f} m {getattr(sg, 'material', '')}")
    for k, fi in res.fittings.items():
        LOG.append(f"  pieza {k}: {fi.kind} {getattr(fi, 'subtype', '')} {getattr(fi, 'path', '')} {str(getattr(fi, 'detail', ''))[:120]}")
    pl = geom3d.plan(net, res, load_config())
    for g in pl.fittings:
        LOG.append(f"  3D {g.node}: {g.kind} {g.subtype} {getattr(g, 'note', '')[:120]}")
    LOG.append(f"  avisos: {res.warnings}")
    mm = getattr(res, "machine_mouth", None)
    LOG.append(f"  embocadura a máquina: {mm}")
    ders = [f for f in res.fittings.values() if f.kind == "derivacion"]
    check(len(ders) == 2 and all(f.subtype == "zapato" for f in ders), "la te: un zapato a cada lado del final")
    LOG.append(f"  registros: {[(g.id, g.seg, g.reason) for g in res.registros]}")
    check(not any("salida del equipo" in g.reason for g in res.registros), "sin registro a la salida del fancoil")
    check(mm is not None and any(g.kind == "embocadura" and g.subtype == "máquina" for g in pl.fittings),
          "embocadura del fancoil al conducto (calculada y dibujada)")
    fc = fcs[0] if fcs else None
    check(fc is not None and fc.Shape.Volume > 1e6, f"fancoil dibujado ({fc.Shape.Volume / 1e9 if fc else 0:.3f} m³)")
    LOG.append(f"  medición: {[(p.ref, p.kind, p.size, round(p.s, 2), p.unit, p.note[:60]) for p in res.une.pieces][:30]}")
    for o in terms:
        LOG.append(f"  {o.Label}: {o.Modelo} {o.Medida} {o.Caudal:.0f} m³/h")
    import shutil
    import tempfile
    docs_dir = tempfile.mkdtemp(prefix="redaire_docs_")
    HOOKS["Toda la documentación"] = lambda dlg: _set_folder(dlg, docs_dir)
    press("RedAire_AllDocs")
    for fn in sorted(os.listdir(docs_dir)):
        shutil.copy(os.path.join(docs_dir, fn), os.path.join(ROOT, "artefactos", "oficina_fancoil_" + fn))
        if fn.endswith(".bc3"):
            txt = open(os.path.join(docs_dir, fn), encoding="cp1252", errors="replace").read()
            LOG.append("  BC3: " + " | ".join(x[:110] for x in txt.splitlines() if x.startswith("~C"))[:3000])
    v = Gui.ActiveDocument.ActiveView
    Gui.Selection.clearSelection()
    for o in doc.Objects:
        if objects.proxy_type(o) in ("RedAire_Network", "RedAire_Terminal", "RedAire_Source", "RedAire_ClimaLocal"):
            Gui.Selection.addSelection(o)
    for vista, nombre in (("viewIsometric", "3d"), ("viewTop", "planta")):
        getattr(v, vista)()
        Gui.SendMsgToActiveView("ViewSelection")
        pump(300)
        if nombre == "3d":
            Gui.Selection.clearSelection()
            pump(100)
        v.saveImage(os.path.join(ROOT, "artefactos", f"oficina_fancoil_{nombre}.png"), 1800, 1200, "White")
    Gui.Selection.clearSelection()
    import Part
    for que, (x0, y0) in (("fancoil", (500, 2000)), ("te", (2500, 2000))):
        for vista, nombre in (("viewIsometric", "iso"), ("viewTop", "planta"), ("viewFront", "alzado")):
            b = doc.addObject("Part::Feature", "Zoom")
            b.Shape = Part.makeBox(1400, 1400, 700, App.Vector(x0 - 700, y0 - 700, z + zc - 350))
            doc.recompute()
            getattr(v, vista)()
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(b)
            Gui.SendMsgToActiveView("ViewSelection")
            Gui.Selection.clearSelection()
            doc.removeObject(b.Name)
            doc.recompute()
            pump(300)
            v.saveImage(os.path.join(ROOT, "artefactos", f"oficina_fancoil_cerca_{que}_{nombre}.png"), 1600, 1200,
                        "White")
    doc.recompute()
    doc.saveAs(os.path.join(ROOT, "artefactos", "oficina_fancoil.FCStd"))


def _fit_box(doc, x0, y0, z0, x1, y1, z1):
    """Encuadra la vista en una caja (provisional) sin tocar lo demás."""
    import FreeCAD as App
    import FreeCADGui as Gui
    import Part
    sel = [(o.Object.Name, list(o.SubElementNames)) for o in Gui.Selection.getSelectionEx()]
    box = doc.addObject("Part::Feature", "Encuadre")
    box.Shape = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, App.Vector(x0, y0, z0))
    doc.recompute()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(box)
    Gui.SendMsgToActiveView("ViewSelection")
    Gui.Selection.clearSelection()
    pump(200)
    doc.removeObject(box.Name)
    doc.recompute()
    for name, subs in sel:
        Gui.Selection.addSelection(doc.Name, name)
    pump(100)


def iman():
    """Juancar (2026-12-21): «¿Lo de los imanes funciona?». Garaje con un extractor y un conducto; «Colocar rejillas
    (imán)» con el ratón de verdad: lejos (nada), al lado (cara lateral), encima (abajo; T cambia a arriba), al
    otro lado, más allá de la punta libre (frontal), junto a otra (se aparta), Retroceso deshace, Esc termina y
    calcula; luego el botón otra vez, con lo que hayan dejado seleccionado los clics. Imágenes de cerca."""
    import FreeCAD as App
    import FreeCADGui as Gui
    from redaire.core import plantas
    from redaire.gui import ambientes, commands, floor_wizard, floors, magnet_tool, objects, route_tool, start
    LOG.append("== Rejillas con imán (garaje)")
    art = os.path.join(ROOT, "artefactos")
    doc = start.start(None, "garaje")
    App.setActiveDocument(doc.Name)
    floor_wizard.apply_plan(doc, plantas.plan(1, 0, baja=False, libre=2900.0))
    f = floors.floors(doc)[0]
    floors.activate(f)
    z = float(f.Cota)
    press("RedAire_GarageSetup")
    ambientes.apply_garage_rows(doc, {f.Label: {"Plazas": 20}})
    frame(doc, -1000, 1000, 21000, 9000, z)
    m = Mouse()
    Y = 5000
    press("RedAire_GarageExtractor")
    m.click(500, Y, z)
    press("RedAire_Route")
    t = route_tool.ACTIVE[-1]
    m.move(500, Y, z)
    m.click(500, Y, z)
    m.click(18000, Y, z)
    m.key("Key_Escape")
    LOG.append(f"  Esc en el trazado: {'termina' if not t.active else 'NO termina (sigue activo)'}"
               if hasattr(t, "active") else "  trazado sin atributo active")
    if route_tool.ACTIVE and route_tool.ACTIVE[-1] is t:
        t.finish()
    pump(200)
    Gui.Selection.clearSelection()
    press("RedAire_Terminal")
    pregunta = [s for s in SEEN if "Caudal por terminal" in str(s[2])]
    check(bool(magnet_tool.ACTIVE) and not pregunta, f"«Colocar rejillas (imán)» abre el imán: {len(magnet_tool.ACTIVE)}")
    if not magnet_tool.ACTIVE:
        return
    tool = magnet_tool.ACTIVE[-1]
    KEYS = []
    orig = tool.on_event

    def spy(info, _o=orig):
        if info.get("Type") == "SoKeyboardEvent":
            KEYS.append((info.get("Key"), info.get("State")))
        return _o(info)
    # el callback de Coin ya está puesto con el método original: se cambia por el espía
    tool.view.removeEventCallback("SoEvent", tool.cb)
    tool.cb = tool.view.addEventCallback("SoEvent", spy)
    LOG.append(f"  conductos que ve el imán: {[(d.name, round(d.w), round(d.h), d.end_a.kind, d.end_b.kind) for d in tool.ducts]}")
    if not tool.ducts:
        FAIL.append("el imán no ve ningún conducto")
        return
    du = tool.ducts[0]
    zc = du.a[2]
    pn = tool.panel
    LOG.append(f"  panel: modelo {pn.model.currentText()}, caudal {pn.flow.value():.0f}")

    def n_terms():
        return len([o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"])

    def hover(x, y, what):
        m.move(x, y, zc)
        pump(120)
        sn = tool.snap
        d = "nada" if sn is None else f"{sn.face} · {sn.status} · {sn.size} · centro " \
            f"{tuple(round(c) for c in sn.center)} · anclaje {sn.anchor or '-'}"
        LOG.append(f"    ratón {what} ({x:.0f}, {y:.0f}): {d}")
        return sn

    def put(x, y, what, want_face):
        n0 = n_terms()
        sn = hover(x, y, what)
        face = getattr(sn, "face", None)
        check(face is not None and face.startswith(want_face), f"{what}: cara {face} (esperada {want_face})")
        from PySide6 import QtCore, QtTest
        _count("clics")
        QtTest.QTest.mouseClick(m.gl, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, m.px(x, y, zc))
        pump(200)
        n1 = n_terms()
        check(n1 == n0 + 1, f"{what}: clic pone la rejilla ({n0} → {n1})")
        if n1 == n0 + 1 and sn is not None:
            tr = [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"][-1]
            b = tr.Placement.Base
            dd = ((b.x - sn.center[0]) ** 2 + (b.y - sn.center[1]) ** 2 + (b.z - sn.center[2]) ** 2) ** 0.5
            check(dd < 5, f"{what}: {tr.Label} donde la fantasma ({dd:.0f} mm)")
        sel = [o.ObjectName for o in Gui.Selection.getSelectionEx()]
        LOG.append(f"      tras el clic queda seleccionado: {sel}")
        return sn

    half = du.w / 2
    check(hover(6000, Y + 3000, "lejos") is None, "lejos del conducto no hay fantasma")
    sn = hover(4000, Y + half + 60, "al lado (izquierda)")
    v = Gui.ActiveDocument.ActiveView
    v.viewIsometric()
    _fit_box(doc, 2500, Y - 1200, zc - 900, 5500, Y + 1200, zc + 600)
    v.saveImage(os.path.join(art, "iman_fantasma_3d.png"), 1600, 1100, "White")
    v.viewTop()
    frame(doc, -1000, 1000, 21000, 9000, z)
    m = Mouse()
    put(4000, Y + half + 60, "al lado (izquierda)", "lateral")
    put(8000, Y, "encima del conducto", "abajo")
    m.key("Key_T")
    LOG.append(f"    teclas que llegan al imán: {KEYS}; cara interior en el panel: {pn.inner.currentText()}")
    sn = hover(10000, Y, "encima tras la tecla T")
    check(getattr(sn, "face", "") == "arriba", f"T cambia a arriba: {getattr(sn, 'face', None)}")
    pn.inner.setCurrentText("abajo")
    put(12000, Y - half - 60, "al otro lado (derecha)", "lateral")
    put(18000 + 400, Y, "más allá de la punta libre", "frontal")
    put(4100, Y + half + 60, "junto a la primera", "lateral")
    n0 = n_terms()
    m.key("Key_Backspace")
    check(n_terms() == n0 - 1, f"Retroceso deshace la última ({n0} → {n_terms()})")
    v.viewIsometric()
    _fit_box(doc, -500, Y - 1500, zc - 1000, 19000, Y + 1500, zc + 700)
    v.saveImage(os.path.join(art, "iman_puestas_3d.png"), 1800, 1000, "White")
    v.viewTop()
    frame(doc, -1000, 1000, 21000, 9000, z)
    m = Mouse()
    m.key("Key_Escape")
    pump(300)
    LOG.append(f"    teclas que llegan al imán: {KEYS}")
    esc_ok = not tool.active
    check(esc_ok, "Esc termina el imán")
    if not esc_ok:
        tool.finish(force_calc=True)       # como el botón «Terminar y calcular la red»
        pump(300)
    check(not doc.getObject("RedAire_Iman"), "la fantasma se borra al terminar")
    nets = commands._networks(doc)
    for n in nets:
        _n, r = objects.RESULTS.get(n.Name, (None, None))
        LOG.append(f"  {n.Label}: {n.Estado[:80]}")
        if r is not None:
            LOG.append(f"    terminales en el cálculo: {sorted((t.name, round(t.flow), t.size) for t in r.terminals.values())}")
            LOG.append(f"    avisos: {r.warnings[:5]}")
    check(len(nets) == 1 and nets[0].Estado.startswith("CÁLCULO"), f"red calculada: {[n.Estado[:40] for n in nets]}")
    for n in nets:                          # por qué: lo que ve la red
        LOG.append(f"  {n.Label}: LineasAuto={getattr(n, 'LineasAuto', None)} Lineas={[o.Label for o in (n.Lineas or [])]}")
        try:
            net, w = n.Proxy.build_network(n)
            LOG.append(f"    red: {len(net.nodes)} nudos, {len(net.segments)} tramos, {len(net.terminals)} terminales, "
                       f"fuente {getattr(net.source, 'node', None)}; avisos {w[:4]}")
        except Exception as e:  # noqa: BLE001
            LOG.append(f"    build_network: {type(e).__name__}: {e}")
    for o in doc.Objects:
        sh = getattr(o, "Shape", None)
        if o.TypeId == "Part::Feature" and sh is not None and not sh.isNull() and len(sh.Edges) == 1 \
                and not objects.proxy_type(o):
            e = sh.Edges[0]
            LOG.append(f"    línea {o.Label}: {tuple(round(c) for c in e.Vertexes[0].Point)} → "
                       f"{tuple(round(c) for c in e.Vertexes[-1].Point)} circuito {objects.line_system(o)!r}")
        elif objects.proxy_type(o) in ("RedAire_Terminal", "RedAire_Source"):
            LOG.append(f"    {objects.proxy_type(o)} {o.Label}: {tuple(round(c) for c in o.Placement.Base)}")
    # otra vez el botón, con lo que hayan dejado seleccionado los clics (el técnico no lo ha tocado)
    LOG.append(f"  seleccionado al volver a pulsar: {[(o.ObjectName, list(o.SubElementNames)) for o in Gui.Selection.getSelectionEx()]}")
    n0, t0 = len(SEEN), n_terms()
    press("RedAire_Terminal")
    q = [s for s in SEEN[n0:] if "Caudal por terminal" in str(s[2])]
    check(not q and magnet_tool.ACTIVE and magnet_tool.ACTIVE[-1].active and n_terms() == t0,
          f"2.ª vez «Colocar rejillas (imán)»: {'pregunta caudal y pone rejillas sin imán' if q else 'abre el imán'} "
          f"({t0} → {n_terms()} rejillas)")
    if magnet_tool.ACTIVE and magnet_tool.ACTIVE[-1].active:
        magnet_tool.ACTIVE[-1].finish()
    Gui.Selection.clearSelection()
    v.viewIsometric()
    _fit_box(doc, -500, Y - 1500, zc - 1000, 19000, Y + 1500, zc + 700)
    v.saveImage(os.path.join(art, "iman_resultado_3d.png"), 1800, 1000, "White")
    _fit_box(doc, 2800, Y - 1200, zc - 1000, 9000, Y + 1200, zc + 600)
    v.saveImage(os.path.join(art, "iman_resultado_cerca.png"), 1600, 1000, "White")
    doc.saveAs(os.path.join(art, "iman_clics_real.FCStd"))
    App.closeDocument(doc.Name)


def run():
    import tempfile
    import FreeCADGui as Gui
    patch_dialogs(tempfile.mkdtemp(prefix="redaire_clics_"))   # antes: el cuadro de inicio sale al activar
    import FreeCAD as App
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/RedAire").SetBool("EncadenarPasos", False)  # la prueba pulsa
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    Gui.activateWorkbench("RedAireWorkbench")
    mw = Gui.getMainWindow()
    mw.showMaximized()
    pump(400)
    os.makedirs(os.path.join(ROOT, "artefactos"), exist_ok=True)
    todos = (oficina, sala, basuras, garaje, garaje_completo, garaje_menu, flexible_difusor, vivienda, plano, oficina_fancoil, iman)
    pedidos = [x for x in os.environ.get("REDAIRE_CLICS", "").split(",") if x]
    for f in [f for f in todos if not pedidos or f.__name__ in pedidos]:
        try:
            f()
        except Exception:
            FAIL.append(f"{f.__name__}: excepción:\n" + traceback.format_exc())


def _hook(t, v, tb):
    FAIL.append(f"excepción en Qt: {t.__name__}: {v}\n" + "".join(traceback.format_tb(tb)[-4:]))


sys.excepthook = _hook
import faulthandler  # noqa: E402
_FH = open(OUTF + ".pila", "w")
faulthandler.dump_traceback_later(int(os.environ.get("REDAIRE_PILA_S", "240")), repeat=True, file=_FH)
try:
    run()
except Exception:
    FAIL.append("excepción:\n" + traceback.format_exc())
with open(OUTF, "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] + ["RESULTADO: " + ("TODO OK" if not FAIL else f"FALLOS {len(FAIL)}")]))
    fh.write("\n")
os._exit(0)
