# SPDX-License-Identifier: GPL-3.0-or-later
"""Locales climatizados (oficinas, colegios, gimnasios, residencias) y el caudal de sus difusores.

- **Local climatizado**: contorno por clics, pinchando dentro (plano) o de una polilínea cerrada del DXF. Al
  cerrarlo pregunta la zona de ocupación del DB-SI, las personas (si el proyecto las da) y el caudal por carga
  térmica (si lo tienes). Calcula personas, aire exterior (RITE, IDA del uso) y caudal del local
  (``core/clima_locales.py``).
- **Caudal por local**: el caudal de cada local, a partes iguales en sus difusores de impulsión; avisa de los
  locales sin difusores y de los difusores fuera de todo local. Se lanza solo al cerrar un local.
"""
from __future__ import annotations

import FreeCAD as App
import Part

from ..core import clima_locales as CL
from ..core import garage as gar
from ..core.clash import point_in_poly
from . import objects
from .qt import QtWidgets

TYPE = "RedAire_ClimaLocal"
G = "Local climatizado"
CMD = "RedAire_ClimaLocal"
CMD_REPARTO = "RedAire_ClimaReparto"


def _ambiente(doc) -> str:
    try:
        from .ambientes import current
        return current(doc) or ""
    except Exception:
        return ""


class ClimaLocal(objects._Proxy):
    """Local climatizado: contorno, zona de ocupación, personas y carga; calcula su caudal (solo lectura)."""
    TYPE = TYPE

    def __init__(self, obj):
        super().__init__(obj)
        ensure_props(obj)

    def onDocumentRestored(self, obj):
        ensure_props(obj)

    def execute(self, obj):
        ensure_props(obj)
        pts = list(obj.Puntos)
        if len(pts) < 3:
            return
        obj.Area = round(gar.polygon_area([(p.x, p.y) for p in pts]) / 1e6, 2)
        w = Part.makePolygon(pts + [pts[0]])
        try:
            obj.Shape = Part.Face(w)
        except Exception:
            obj.Shape = w
        r = result(obj)
        obj.PersonasCalculo = int(r.personas)
        obj.AireExterior = round(r.aire_exterior_m3h, 0)
        obj.CaudalLocal = round(r.q_m3h, 0)
        obj.Criterio = (r.how or "; ".join(r.notes))[:300]


def ensure_props(obj) -> None:
    add = obj.addProperty
    if not hasattr(obj, "Puntos"):
        add("App::PropertyVectorList", "Puntos", G, "Esquinas del contorno (cerrado)")
        add("App::PropertyString", "Planta", G, "Planta a la que pertenece")
        add("App::PropertyFloat", "Area", G, "Área del contorno (m²)")
        add("App::PropertyFloat", "SuperficieUtil", G, "Superficie útil que manda (m²): 0 = la del contorno")
        add("App::PropertyEnumeration", "Zona", G, "Zona de ocupación del CTE DB-SI, SI 3, tabla 2.1")
        zs = CL.zonas(_ambiente(obj.Document)) or ["(sin zona: viviendas)"]
        obj.Zona = zs
        obj.Zona = zs[0]
        add("App::PropertyInteger", "Personas", G, "Ocupación del proyecto (0 = la del DB-SI, estimada)")
        add("App::PropertyFloat", "CaudalCarga", G,
            "Caudal por carga térmica (m³/h) del cálculo de cargas; 0 = solo el aire exterior del RITE")
        r = "Resultado"
        for p, t, d in (("PersonasCalculo", "App::PropertyInteger", "Personas con las que se calcula"),
                        ("AireExterior", "App::PropertyFloat", "Aire exterior mínimo (m³/h): RITE IT 1.1.4.2.3"),
                        ("CaudalLocal", "App::PropertyFloat", "Caudal del local (m³/h) que se reparte en sus difusores"),
                        ("Criterio", "App::PropertyString", "Cómo sale el caudal")):
            add(t, p, r, d)
            obj.setEditorMode(p, 1)
        obj.setEditorMode("Area", 1)
        add("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
        obj.RedAirePlantilla = True
    if _ambiente(obj.Document) == "clima_gimnasio":
        from . import gimnasio
        gimnasio.ensure_local_props(obj)


def area_util(obj) -> float:
    """m² del local: la superficie útil escrita o, si no, la del contorno."""
    return float(getattr(obj, "SuperficieUtil", 0) or 0) or float(getattr(obj, "Area", 0) or 0)


def result(obj) -> CL.CaudalLocal:
    """Caudal del local: en un gimnasio, el de su tipo de sala; si no, el de la ocupación y el IDA del uso."""
    area = area_util(obj)
    if hasattr(obj, "Sala"):
        from ..core import gimnasio as GY
        if GY.clave(str(obj.Sala)):
            return GY.caudal_sala(str(obj.Sala), area, int(obj.Personas or 0), float(obj.CaudalCarga or 0),
                                  objects.load_config(objects.CONFIG_PATH))
    return CL.caudal_local(_ambiente(obj.Document), area, int(getattr(obj, "Personas", 0) or 0),
                           str(getattr(obj, "Zona", "") or ""), float(getattr(obj, "CaudalCarga", 0) or 0))


def locales(doc):
    return [o for o in (doc.Objects if doc else []) if objects.proxy_type(o) == TYPE]


def make_local(points, floor=None, doc=None):
    """Local con sus esquinas [(x, y)] a la cota del suelo de ``floor``."""
    doc = doc or App.ActiveDocument
    z = float(floor.Cota) + 5.0 if floor is not None else 0.0
    obj = doc.addObject("Part::FeaturePython", "LocalClima")
    ClimaLocal(obj)
    obj.Puntos = [App.Vector(x, y, z) for x, y in points]
    obj.Planta = floor.Label if floor is not None else ""
    obj.Label = f"Local {len(locales(doc))}" + (f" {obj.Planta}" if obj.Planta else "")
    objects._view(obj, "RedAire_ClimaLocal.svg", (0.6, 0.85, 0.65))     # sin view provider no se ve (DisplayMode -1)
    try:
        obj.ViewObject.ShapeColor = (0.6, 0.85, 0.65)
        obj.ViewObject.Transparency = 75
        obj.ViewObject.LineColor = (0.1, 0.5, 0.2)
        obj.ViewObject.LineWidth = 3.0
    except Exception:
        pass
    obj.Proxy.execute(obj)
    doc.recompute()
    return obj


def local_hint(n_points: int, area_m2: float = 0.0, ambiente: str = "") -> str:
    if n_points == 0:
        return ("1 · Pincha las esquinas del local climatizado sobre el plano (o I y un clic dentro: el contorno sale "
                "del plano). También puedes cancelar, seleccionar una polilínea cerrada y volver a pulsar.")
    if n_points < 3:
        return f"2 · Sigue por el contorno: {n_points} esquina(s). Hacen falta al menos 3."
    r = CL.caudal_local(ambiente, area_m2)
    return (f"3 · {n_points} esquinas: {area_m2:.1f} m². Con la ocupación del DB-SI: {r.personas} personas → "
            f"{r.aire_exterior_m3h:.0f} m³/h de aire exterior. Pincha la primera esquina o Enter para cerrar.")


def _tool_class():
    from . import zone_tool

    class LocalTool(zone_tool.ZoneTool):
        TITLE = "RedAire · local climatizado"
        HELP = CMD
        FINISH = "✔ Cerrar el local"

        def hint(self):
            from .route_tool import show_step
            area = gar.polygon_area(self.pts) / 1e6 if len(self.pts) >= 3 else 0.0
            show_step(self.panel.step, local_hint(len(self.pts), area, _ambiente(self.doc)))

        def finish(self):
            from .route_tool import show_step
            if len(self.pts) < 3:
                show_step(self.panel.step, "Faltan esquinas: pincha al menos 3 (o Esc para salir).")
                return None
            self._stop()
            objects.begin(self.doc, "Local climatizado")
            self.result = make_local(self.pts, self.floor, self.doc)
            objects.end(self.doc)
            after_draw(self.doc, self.result)
            return self.result
    return LocalTool


def ask_data(obj) -> bool:
    """Cuadro del local: zona de ocupación, personas y carga térmica. False si se cancela."""
    import FreeCADGui as Gui
    dlg = QtWidgets.QDialog(Gui.getMainWindow())
    dlg.setWindowTitle(f"RedAire · {obj.Label}")
    lay = QtWidgets.QFormLayout(dlg)
    info = QtWidgets.QLabel(f"{obj.Area:.1f} m². El caudal sale de la ocupación y de la categoría IDA del uso (RITE). "
                            "Si el proyecto da las personas o el caudal por carga térmica, escríbelos.")
    info.setWordWrap(True)
    lay.addRow(info)
    zona = QtWidgets.QComboBox()
    zona.addItems(list(obj.getEnumerationsOfProperty("Zona")))
    zona.setCurrentText(str(obj.Zona))
    lay.addRow("Zona (DB-SI, SI 3 tabla 2.1)", zona)
    sala = transf = None
    if hasattr(obj, "Sala"):                          # gimnasio: el tipo de sala manda sobre la zona
        sala = QtWidgets.QComboBox()
        sala.addItems(list(obj.getEnumerationsOfProperty("Sala")))
        sala.setCurrentText(str(obj.Sala))
        lay.insertRow(1, "Tipo de sala", sala)
        zona.setToolTip("Solo cuenta si no eliges el tipo de sala")
    pers = QtWidgets.QSpinBox()
    pers.setRange(0, 100000)
    pers.setSpecialValueText("la del DB-SI")
    pers.setValue(int(obj.Personas))
    lay.addRow("Personas del proyecto", pers)
    carga = QtWidgets.QDoubleSpinBox()
    carga.setRange(0, 1e6)
    carga.setDecimals(0)
    carga.setSuffix(" m³/h")
    carga.setSpecialValueText("solo aire exterior")
    carga.setValue(float(obj.CaudalCarga))
    lay.addRow("Caudal por carga térmica", carga)
    if sala is not None:
        transf = QtWidgets.QDoubleSpinBox()
        transf.setRange(-1e6, 1e6)
        transf.setDecimals(0)
        transf.setSuffix(" m³/h")
        transf.setValue(float(obj.Transferencia))
        lay.addRow("Aire de otras salas (+ entra, - sale)", transf)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addRow(bb)
    if not dlg.exec():
        return False
    obj.Zona = zona.currentText()
    obj.Personas = pers.value()
    obj.CaudalCarga = carga.value()
    if sala is not None:
        obj.Sala, obj.Transferencia = sala.currentText(), transf.value()
    obj.Proxy.execute(obj)
    return True


def after_draw(doc, obj) -> None:
    try:
        import FreeCADGui as Gui
        if Gui.getMainWindow() is not None:
            ask_data(obj)
    except Exception:
        pass
    App.Console.PrintMessage(f"RedAire: {obj.Label}: {obj.Area:.1f} m², {obj.Criterio}\n")
    if any(_impulsion_terminals(doc)):
        reparto(doc)
    try:
        from . import guide_panel
        guide_panel.refresh()
    except Exception:
        pass


def start(doc=None, view=None):
    from . import floors as fl
    from . import zone_tool
    doc = doc or App.ActiveDocument
    fls = fl.floors(doc)
    floor = fl.work_floor(doc, what="local")
    if fls and floor is None:
        return None
    pts = zone_tool.selected_closed_wire(zone_tool.MIN_ROOM_MM2)
    if pts:
        objects.begin(doc, "Local climatizado")
        r = make_local(pts, floor, doc)
        objects.end(doc)
        after_draw(doc, r)
        return r
    return _tool_class()(doc, floor, view)


# ------------------------------------------------------------------ reparto
def _impulsion_terminals(doc):
    """Terminales de impulsión (objeto, (x, y, z)) por su posición en el modelo."""
    out = []
    for o in doc.Objects:
        if objects.proxy_type(o) != "RedAire_Terminal":
            continue
        net = next((n for n in getattr(o, "InList", []) if objects.proxy_type(n) == "RedAire_Network"), None)
        sysk = (getattr(net, "TipoRed", "") or getattr(net, "Sistema", "")) if net is not None else ""
        if str(sysk) and str(sysk) not in ("impulsion", "impulsión"):
            continue
        p = o.Placement.Base
        out.append((o, (p.x, p.y, p.z)))
    return out


def _inside(local, xyz) -> bool:
    z0 = float(local.Puntos[0].z) - 10.0
    return z0 <= xyz[2] <= z0 + 6000.0 and point_in_poly((xyz[0], xyz[1]), [(p.x, p.y) for p in local.Puntos])


def reparto(doc, show: bool = False) -> dict:
    """Caudal de cada local en sus difusores de impulsión. {local: (n difusores, m³/h cada uno, caudal del local)}.
    En un gimnasio, también el retorno y el clima (gui/gimnasio.py): {local: texto}."""
    from . import gimnasio
    if gimnasio.is_gym(doc) and locales(doc):
        out, fuera = gimnasio.reparto(doc)
        _informa("\n".join([f"{k}: {v}" for k, v in out.items()]
                           + ([f"Rejillas fuera de toda sala (caudal a mano): {', '.join(fuera[:8])}"] if fuera else [])), show)
        return out
    terms = _impulsion_terminals(doc)
    out, used = {}, set()
    for lc in locales(doc):
        lc.Proxy.execute(lc)
        mine = [o for o, xyz in terms if _inside(lc, xyz)]
        used.update(o.Name for o in mine)
        each = CL.por_difusor(float(lc.CaudalLocal), len(mine))
        for o in mine:
            o.Caudal = each
        out[lc.Label] = (len(mine), each, float(lc.CaudalLocal))
    fuera = [o.Label for o, _ in terms if o.Name not in used]
    if out:
        doc.recompute()
        try:
            from .commands import auto_calculate
            auto_calculate(doc, show=False)
        except Exception:
            pass
        from . import guide_panel
        guide_panel.mark(doc, "caudal_locales")
    _informa(reparto_text(out, fuera), show)
    return out


def _informa(msg: str, show: bool) -> None:
    """El reparto, a la consola y, si se pide, en un cuadro."""
    App.Console.PrintMessage(f"RedAire: {msg}\n")
    if show:
        try:
            import FreeCADGui as Gui
            QtWidgets.QMessageBox.information(Gui.getMainWindow(), "RedAire · Caudal por local", msg)
        except Exception:
            pass


def reparto_text(out: dict, fuera) -> str:
    if not out:
        return ("No hay locales climatizados: dibújalos con «Local climatizado» (su caudal sale de la ocupación y "
                "del IDA del uso) o escribe el caudal de cada difusor a mano.")
    lines = []
    for name, (n, each, q) in out.items():
        lines.append(f"{name}: {q:.0f} m³/h → {n} × {each:.0f} m³/h" if n else
                     f"{name}: {q:.0f} m³/h, SIN difusores dentro: pon al menos uno")
    if fuera:
        lines.append(f"Difusores fuera de todo local (caudal a mano): {', '.join(fuera[:8])}"
                     + ("…" if len(fuera) > 8 else ""))
    lines.append(CL.SRC_REPARTO)
    return "\n".join(lines)
