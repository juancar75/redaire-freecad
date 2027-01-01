# SPDX-License-Identifier: GPL-3.0-or-later
"""Plantas y plantillas DXF, DWG, PDF o IFC (como el panel «Edificio» de EasyDuct).

Cada **planta** es un grupo del documento con:
  * ``Cota``: cota absoluta del suelo (mm);
  * ``AlturaInstalacion``: altura del eje de los conductos sobre el suelo (mm);
  * ``AlturaTerminal``: altura de la cara de difusores y rejillas de techo sobre el suelo (mm);
  * su **plantilla**: el plano de arquitectura como líneas grises a la cota de la planta, con las capas
    elegidas y un origen común (para que las plantas cuadren entre sí). Formatos: DXF (``core/dxf.py``), DWG
    (pasado a DXF con el ODA File Converter o LibreDWG, ``core/dwg.py``), PDF vectorial a la escala 1:N que dice
    el técnico (``core/pdf_vec.py``) e IFC cortado a una altura sobre el suelo (``core/ifc_plan.py``; además
    vigas, pilares y locales de sus IfcSpace si se piden).

*Activar* una planta fija la altura de trabajo de *Dibujar conducto* (cota + instalación) y la de
la cara de los terminales (cota + terminal), y deja visible solo su plantilla. Las líneas de la
plantilla nunca se toman como eje de conducto (propiedad ``RedAirePlantilla``). Las redes
automáticas cuyas líneas están todas en una planta toman su nombre en ``Planta`` (desglose del
BC3 por planta).
"""
from __future__ import annotations

import os

import FreeCAD as App
import Part

from ..core import dxf
from . import objects

GROUP = "RedAire"
PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"
TEMPLATE_COLOR = (0.62, 0.62, 0.62)


def is_floor(o) -> bool:
    return bool(getattr(o, "RedAirePlanta", False))


def is_template(o) -> bool:
    return bool(getattr(o, "RedAirePlantilla", False))


def floors(doc):
    """Plantas del documento, de abajo arriba (ninguna si no hay documento)."""
    if doc is None:
        return []
    return sorted([o for o in doc.Objects if is_floor(o)], key=lambda o: o.Cota)


def is_roof(f) -> bool:
    """La planta es la cubierta del edificio (su cota es la cara superior del forjado de cubierta)."""
    return bool(getattr(f, "EsCubierta", False)) or "cubierta" in str(getattr(f, "Label", "")).lower()


def mark_roof(f, on: bool = True) -> None:
    if not hasattr(f, "EsCubierta"):
        f.addProperty("App::PropertyBool", "EsCubierta", GROUP,
                      "Plano de cubierta: su cota es la cara superior de la cubierta; las verticales salen aquí")
    f.EsCubierta = bool(on)


def make_floor(doc, name: str, cota: float = 0.0, instalacion: float = 2800.0, terminal: float = 2600.0):
    """Crea una planta (grupo con sus alturas)."""
    g = doc.addObject("App::DocumentObjectGroup", "Planta")
    g.Label = name
    g.addProperty("App::PropertyBool", "RedAirePlanta", GROUP, "Planta de RedAire")
    g.RedAirePlanta = True
    g.addProperty("App::PropertyFloat", "Cota", GROUP, "Cota absoluta del suelo (mm)")
    g.addProperty("App::PropertyFloat", "AlturaInstalacion", GROUP,
                  "Altura del eje de los conductos sobre el suelo (mm)")
    g.addProperty("App::PropertyFloat", "AlturaTerminal", GROUP,
                  "Altura de la cara de difusores y rejillas de techo sobre el suelo (mm)")
    g.addProperty("App::PropertyString", "ArchivoDXF", GROUP, "Plano de arquitectura de la planta (DXF, DWG, PDF o IFC)")
    g.addProperty("App::PropertyString", "Unidades", GROUP, "Unidades del DXF (auto, mm, cm, m)")
    g.addProperty("App::PropertyStringList", "Capas", GROUP, "Capas del DXF que se ven (vacío = todas)")
    g.addProperty("App::PropertyFloat", "OrigenX", GROUP, "Punto del DXF que va al origen (mm)")
    g.addProperty("App::PropertyFloat", "OrigenY", GROUP, "Punto del DXF que va al origen (mm)")
    g.Cota, g.AlturaInstalacion, g.AlturaTerminal = float(cota), float(instalacion), float(terminal)
    g.Unidades = "auto"
    ensure_props(g)
    try:                                           # proyecto de garaje: la planta nace con su grupo «Garaje»
        from . import ambientes
        if ambientes.is_garage(doc):
            ambientes.ensure_garage_props(g)
    except Exception:
        pass
    return g


def ensure_props(g) -> None:
    """Propiedades de colocación de la plantilla (también en plantas de versiones anteriores)."""
    if not hasattr(g, "AlturaLibrePaso"):
        g.addProperty("App::PropertyFloat", "AlturaLibrePaso", GROUP,
                      "Altura libre mínima bajo conductos y vigas (mm): 2200 en zonas de circulación (CTE DB-SUA 2, "
                      "1.1; 2100 en uso restringido). En garajes, la que pida la ordenanza municipal (Madrid, NN.UU. "
                      "7.5.14: 2300, puntualmente 2100 bajo conductos)")
        g.AlturaLibrePaso = 2200.0
    if not hasattr(g, "Escala"):
        g.addProperty("App::PropertyFloat", "Escala", GROUP, "Escala extra de la plantilla (1 = la de sus unidades)")
        g.Escala = 1.0
        g.addProperty("App::PropertyFloat", "Giro", GROUP, "Giro de la plantilla alrededor del origen (grados)")
        g.addProperty("App::PropertyFloat", "DesplazamientoX", GROUP, "Dónde queda el origen del DXF en el modelo (mm)")
        g.addProperty("App::PropertyFloat", "DesplazamientoY", GROUP, "Dónde queda el origen del DXF en el modelo (mm)")
    if not hasattr(g, "TipoPlano"):
        g.addProperty("App::PropertyString", "TipoPlano", GROUP, "Formato del plano de la planta: DXF, DWG, PDF o IFC")
        g.addProperty("App::PropertyString", "OpcionesPlano", GROUP,
                      "Cómo se leyó el plano (página y escala del PDF; planta y altura de corte del IFC), en JSON")


FORJADO = 300.0          # canto de forjado entre plantas al proponer cotas (criterio RedAire; la cota se edita)
LIBRE_DEFECTO = 2700.0   # altura libre propuesta para una planta nueva (mm); en garajes, 2500
MARGEN_TECHO = 100.0     # el eje de los conductos no se propone a menos de esto del techo (mm)


def _num(v) -> float:
    return float(getattr(v, "Value", v) or 0.0)


def altura_libre(f) -> float:
    """Altura libre suelo-techo de la planta (mm); 0 si no se ha dado."""
    return _num(getattr(f, "AlturaLibre", 0.0))


def ensure_libre(f) -> None:
    """La planta tiene su altura libre suelo-techo (también fuera de garajes y en plantas antiguas)."""
    if not hasattr(f, "AlturaLibre"):
        f.addProperty("App::PropertyLength", "AlturaLibre", GROUP, "Altura libre suelo-techo (mm) de la planta")


def suggest_floor(doc, below: bool, libre: float) -> tuple:
    """(nombre, cota) propuestos para una planta nueva: debajo de la más baja (sótano) o encima de la más alta.
    Debajo: suelo = suelo de la más baja − forjado − su altura libre. Encima: suelo = techo de la más alta + forjado."""
    fl = floors(doc)
    sot = sum(1 for f in fl if f.Cota < -1.0)
    if not fl:
        return ("Sótano 1", -(FORJADO + libre)) if below else ("Planta baja", 0.0)
    if below:
        return f"Sótano {sot + 1}", fl[0].Cota - FORJADO - libre
    top = fl[-1]
    return f"Planta {len(fl) - sot}", top.Cota + (altura_libre(top) or LIBRE_DEFECTO) + FORJADO


def fit_heights(floor) -> str:
    """Ajusta el eje de los conductos y la cara de los terminales a la altura libre de la planta, si se salen.
    El eje se propone a media altura entre la altura libre de paso y el techo. Devuelve el aviso ("" si nada)."""
    libre = altura_libre(floor)
    if libre <= 0:
        return ""
    ensure_props(floor)
    paso = float(getattr(floor, "AlturaLibrePaso", 2200.0) or 2200.0)
    msg = []
    if floor.AlturaInstalacion > libre - MARGEN_TECHO or floor.AlturaInstalacion <= 0:
        new = (libre + paso) / 2.0 if libre > paso + 2 * MARGEN_TECHO else libre - 2 * MARGEN_TECHO
        msg.append(f"eje de conductos de {floor.AlturaInstalacion:.0f} a {new:.0f} mm")
        floor.AlturaInstalacion = new
    if floor.AlturaTerminal > libre:
        msg.append(f"cara de terminales de {floor.AlturaTerminal:.0f} a {libre:.0f} mm")
        floor.AlturaTerminal = libre
    if libre < paso:
        msg.append(f"ojo: la altura libre ({libre:.0f}) es menor que la de paso exigida ({paso:.0f})")
    return (f"{floor.Label}: " + "; ".join(msg) + ".") if msg else ""


def set_cota(floor, cota: float) -> str:
    """Cambia la cota del suelo de la planta y lleva su plantilla DXF a la nueva cota. Devuelve el aviso."""
    cota = float(cota)
    dz = cota - float(floor.Cota)
    if abs(dz) < 0.5:
        return ""
    floor.Cota = cota
    t = template_of(floor)
    if t is not None:
        if floor.ArchivoDXF and os.path.exists(floor.ArchivoDXF):
            reload(floor)
        else:
            t.Placement.Base = t.Placement.Base + App.Vector(0, 0, dz)
    return f"{floor.Label}: suelo a la cota {cota:.0f} mm" + (" y su plano con él." if t is not None else ".")


def placement_args(floor) -> dict:
    """Parámetros de dxf.place_point de la planta."""
    ensure_props(floor)
    return dict(origin=(floor.OrigenX, floor.OrigenY), scale=floor.Escala or 1.0, angle_deg=floor.Giro,
                offset=(floor.DesplazamientoX, floor.DesplazamientoY))


def template_of(floor):
    return next((o for o in getattr(floor, "Group", []) or [] if is_template(o)), None)


def build_template(floor, drawing, layers=None):
    """Crea (o rehace) la plantilla de la planta con las capas pedidas. Devuelve el objeto."""
    doc = floor.Document
    old = template_of(floor)
    if old is not None:
        try:
            floor.Group = [o for o in floor.Group if o is not old]
        except Exception:
            pass
        doc.removeObject(old.Name)
    z = float(floor.Cota)
    kw = placement_args(floor)
    if getattr(floor, "CoordenadasIFC", ""):
        from . import coordenadas
        coordenadas.lleva_objetos(floor)           # las vigas, pilares y locales del IFC van con su plano
    data = {n: [[dxf.place_point(p, **kw) for p in pl] for pl in pls]
            for n, pls in drawing.layers.items() if layers is None or n in layers}
    wires = []
    for pls in data.values():
        for pl in pls:
            pts = [pl[0]] + [q for p, q in zip(pl, pl[1:]) if abs(q[0] - p[0]) + abs(q[1] - p[1]) > 1e-6]
            if len(pts) < 2:
                continue
            try:
                wires.append(Part.makePolygon([App.Vector(x, y, z) for x, y in pts]))
            except Exception:
                continue                       # polilínea degenerada
    o = doc.addObject("Part::Feature", "Plantilla")
    o.Label = f"Plantilla {floor.Label}"
    o.addProperty("App::PropertyBool", "RedAirePlantilla", GROUP, "Plantilla de arquitectura (no es eje)")
    o.RedAirePlantilla = True
    o.Shape = Part.makeCompound(wires)
    vo = getattr(o, "ViewObject", None)
    if vo is not None:
        try:
            vo.LineColor = TEMPLATE_COLOR
            vo.PointSize = 1
            vo.LineWidth = 1.0
        except Exception:
            pass
    floor.addObject(o)
    return o


PLAN_FILTER = "Planos (*.dxf *.dwg *.pdf *.ifc);;DXF (*.dxf);;DWG (*.dwg);;PDF (*.pdf);;IFC (*.ifc)"


def plan_kind(path: str) -> str:
    """DXF, DWG, PDF o IFC según la extensión del archivo."""
    ext = os.path.splitext(path or "")[1].lower().lstrip(".")
    return ext.upper() if ext in ("dxf", "dwg", "pdf", "ifc") else "DXF"


def plan_options(floor) -> dict:
    """Opciones con que se leyó el plano de la planta (vacío si no hay)."""
    import json
    try:
        return json.loads(getattr(floor, "OpcionesPlano", "") or "{}")
    except ValueError:
        return {}


def dwg_converter() -> str:
    """Conversor DWG → DXF: el elegido en RedAire, el de RedAire (renovado solo si hay versión nueva), el ODA que
    tenga FreeCAD o el primero que se encuentre."""
    from ..core import dwg
    chosen = ""
    oda = ""
    try:
        chosen = App.ParamGet(PARAMS).GetString("ConversorDWG", "")
        oda = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Draft").GetString("TeighaFileConverter", "")
    except Exception:
        pass
    if not chosen:
        _, msg = dwg.update_own()          # ¿hay un conversor de RedAire más nuevo? se trae solo
        if msg:
            App.Console.PrintMessage("RedAire: " + msg + "\n")
            try:
                import FreeCADGui as Gui
                Gui.getMainWindow().statusBar().showMessage("RedAire: " + msg, 15000)
            except Exception:
                pass
    return dwg.find(chosen, oda) or ""


def download_own_converter() -> str:
    """Descarga el conversor de RedAire (core/dwg.download_own) y lo apunta en la consola. ValueError si falla."""
    from ..core import dwg
    exe = dwg.download_own()
    App.Console.PrintMessage(f"RedAire: conversor de DWG descargado en {exe}.\n")
    return exe


def set_dwg_converter(path: str) -> None:
    try:
        App.ParamGet(PARAMS).SetString("ConversorDWG", path or "")
    except Exception:
        pass


def read_plan(path: str, units: str = "auto", opts: dict = None):
    """Lee el plano (DXF, DWG, PDF o IFC). Devuelve (Drawing, IfcPlan o None). ValueError si no se puede."""
    from ..core import dwg, ifc_plan, pdf_vec
    opts = opts or {}
    kind = plan_kind(path)
    if not os.path.exists(path):
        raise ValueError(f"no encuentro el archivo «{path}»")
    if kind == "PDF":
        return pdf_vec.read(path, int(opts.get("pagina", 1)), float(opts.get("escala", 100.0))), None
    if kind == "IFC":
        plan = ifc_plan.read(path, opts.get("planta_guid", ""), float(opts.get("corte", ifc_plan.CUT_H)),
                             opts.get("planta", ""))
        return plan.drawing, plan
    if kind == "DWG":
        exe = opts.get("conversor") or dwg_converter()
        tmp = dwg.convert(path, exe)
        d = dxf.read(tmp, None if units in ("", "auto") else units)
        d.warnings.insert(0, f"DWG pasado a DXF con {dwg.label(exe)}.")
        return d, None
    return dxf.read(path, None if units in ("", "auto") else units), None


def import_plan(floor, path: str, units: str = "auto", layers=None, opts: dict = None):
    """Lee el plano (DXF, DWG, PDF o IFC) y pone la plantilla en la planta. Devuelve (Drawing, objeto plantilla).
    Del IFC, el IfcPlan queda en ``Drawing.ifc`` para crear vigas, pilares y locales (:func:`ifc_objects`)."""
    import json
    ensure_props(floor)
    d, plan = read_plan(path, units, opts)
    d.ifc = plan
    if path != floor.ArchivoDXF and getattr(floor, "Alineada", ""):
        floor.Alineada = ""                        # plano nuevo: lo alineado era el de antes
    if plan is not None:
        from . import coordenadas
        coordenadas.coloca(floor, path, d, plan, opts or {})
    floor.ArchivoDXF = path
    floor.TipoPlano = plan_kind(path)
    floor.OpcionesPlano = json.dumps({k: v for k, v in (opts or {}).items() if k != "conversor"}, ensure_ascii=False)
    floor.Unidades = units or "auto"
    floor.Capas = sorted(layers) if layers else []
    o = build_template(floor, d, layers)
    if plan is not None:
        from . import arq_tool
        arq_tool.recuerda(floor, d)                # lo piden ahora la alineación y los locales: no se lee dos veces
    return d, o


def import_dxf(floor, path: str, units: str = "auto", layers=None, opts: dict = None):
    """Compatibilidad: igual que :func:`import_plan` (acepta DXF, DWG, PDF e IFC)."""
    return import_plan(floor, path, units, layers, opts)


def reload(floor):
    """Vuelve a leer el plano de la planta (tras cambiar capas, unidades u origen)."""
    if not floor.ArchivoDXF or not os.path.exists(floor.ArchivoDXF):
        raise ValueError(f"{floor.Label}: no encuentro el plano «{floor.ArchivoDXF}»")
    return import_plan(floor, floor.ArchivoDXF, floor.Unidades, list(floor.Capas) or None, plan_options(floor))


def ifc_objects(floor, plan, members: bool = True, spaces: bool = True) -> dict:
    """Crea (o pone al día, por GlobalId) las vigas y pilares de RedAire y los locales de los IfcSpace de la
    planta, colocados como su plano. Cotas: las del IFC relativas a su suelo, sobre la cota de la planta de RedAire. Devuelve
    {"vigas", "pilares", "locales"} con cuántos."""
    out = {"vigas": 0, "pilares": 0, "locales": 0}
    if plan is None:
        return out
    doc = floor.Document
    z = float(floor.Cota)
    kw = placement_args(floor)

    def pon(poly):
        return [dxf.place_point(p, **kw) for p in poly]
    if members and plan.members:
        from . import structure_tool as stt
        have = {getattr(o, "OrigenIFC", ""): o for o in doc.Objects if hasattr(o, "OrigenIFC")}
        for m in plan.members:
            o = have.get(m.guid)
            if o is None:
                o = stt.make_element(m.kind, pon(m.poly), floor, doc, name=m.name)
                o.addProperty("App::PropertyString", "OrigenIFC", "Estructura", "GlobalId del elemento en el IFC")
                o.OrigenIFC = m.guid
            else:
                o.Puntos = [App.Vector(x, y, z + m.z0) for x, y in pon(m.poly)]
            o.Suelo, o.Techo = z + m.z0, z + m.z1
            o.Descuelgue = (m.z1 - m.z0) if m.kind == "viga" else 0.0
            o.Proxy.execute(o)
            out["vigas" if m.kind == "viga" else "pilares"] += 1
    if spaces and plan.spaces:
        from . import zonas
        have = {getattr(o, "OrigenIFC", ""): o for o in doc.Objects if hasattr(o, "OrigenIFC")}
        for sp in plan.spaces:
            o = have.get(sp.guid)
            if o is None:
                o = zonas.make_room(pon(sp.poly), floor, doc)
                o.addProperty("App::PropertyString", "OrigenIFC", "Local", "GlobalId del IfcSpace del que sale")
                o.OrigenIFC = sp.guid
                o.Label = sp.name
                if hasattr(o, "EtiquetaPropuesta"):
                    o.EtiquetaPropuesta = o.Label
            else:
                o.Puntos = [App.Vector(x, y, z + 5.0) for x, y in pon(sp.poly)]
                o.Proxy.execute(o)
            out["locales"] += 1
    if getattr(floor, "CoordenadasIFC", ""):
        from . import coordenadas
        coordenadas.objetos_en(floor)
    doc.recompute()
    return out


# ---------------------------------------------------------------- alinear, escalar, girar, mover
def model_to_dxf(floor, q):
    """Punto del modelo (x, y) → punto del DXF (mm), con la colocación actual de la planta."""
    return dxf.unplace_point((q[0], q[1]), **placement_args(floor))


def set_origin(floor, picked, target=(0.0, 0.0)):
    """El punto pinchado de la plantilla pasa a estar en ``target`` (por defecto 0,0).

    Pinchando el mismo punto (un pilar, una esquina del núcleo) en cada planta, todas cuadran.
    """
    floor.OrigenX, floor.OrigenY = model_to_dxf(floor, picked)
    floor.DesplazamientoX, floor.DesplazamientoY = float(target[0]), float(target[1])
    return reload(floor)


def scale_by_points(floor, p1, p2, real_mm: float):
    """Escala la plantilla para que la distancia p1–p2 (pinchada) mida ``real_mm``."""
    import math
    d = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if d < 1e-6 or real_mm <= 0:
        raise ValueError("hacen falta dos puntos distintos y una medida mayor que 0")
    anchor = model_to_dxf(floor, p1)              # p1 se queda donde está
    k = real_mm / d
    floor.Escala = (floor.Escala or 1.0) * k
    floor.OrigenX, floor.OrigenY = anchor
    floor.DesplazamientoX, floor.DesplazamientoY = float(p1[0]), float(p1[1])
    return reload(floor)


def align_by_points(floor, p1, p2, target_deg: float = 0.0):
    """Gira la plantilla alrededor de p1 para que la línea p1→p2 quede a ``target_deg`` (0 = eje X)."""
    import math
    a = math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0]))
    anchor = model_to_dxf(floor, p1)
    floor.Giro = (floor.Giro + target_deg - a) % 360.0
    floor.OrigenX, floor.OrigenY = anchor
    floor.DesplazamientoX, floor.DesplazamientoY = float(p1[0]), float(p1[1])
    return reload(floor)


def move_by_points(floor, p_from, p_to):
    """Desplaza la plantilla (offset) de p_from a p_to."""
    ensure_props(floor)
    floor.DesplazamientoX += p_to[0] - p_from[0]
    floor.DesplazamientoY += p_to[1] - p_from[1]
    return reload(floor)


def activate(floor):
    """Planta de trabajo: alturas de trazado y de terminales, y solo su plantilla visible."""
    work = floor.Cota + floor.AlturaInstalacion
    face = floor.Cota + floor.AlturaTerminal
    try:
        p = App.ParamGet(PARAMS)
        p.SetFloat("AlturaTrabajo", float(work))
        p.SetFloat("AlturaTerminal", float(face))
        p.SetString("PlantaActiva", floor.Label)
    except Exception:
        pass
    for f in floors(floor.Document):
        t = template_of(f)
        if t is not None:
            try:
                t.Visibility = f is floor
            except Exception:
                pass
    return work, face


def clear_table(doc) -> list:
    """[(cota del suelo, altura libre mínima)] de las plantas (core.structure.floor_for)."""
    out = []
    for f in floors(doc):
        ensure_props(f)
        if is_roof(f):                              # sobre la cubierta no se pasa por debajo del conducto
            out.append((float(f.Cota), 0.0))
            continue
        out.append((float(f.Cota), float(f.AlturaLibrePaso or 0) or 2200.0))
    return out


def floor_for_z(doc, z: float, tol: float = 1.0):
    """Planta a la que pertenece la cota z (la más alta con Cota ≤ z), o None."""
    best = None
    for f in floors(doc):
        if f.Cota <= z + tol:
            best = f
    return best


def name_networks_by_floor(doc) -> None:
    """Planta de cada red desde las plantas del documento.

    Si todas sus líneas están en una planta, la red toma su nombre; si ocupa varias (montantes),
    queda vacía. Solo se toca la Planta puesta por RedAire (``PlantaAuto``): si la has escrito tú,
    se respeta.
    """
    if not floors(doc):
        return
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network":
            continue
        if not hasattr(n, "PlantaAuto"):
            n.addProperty("App::PropertyString", "PlantaAuto", GROUP, "Planta asignada por RedAire")
            n.setEditorMode("PlantaAuto", 2)
        cur = (getattr(n, "Planta", "") or "").strip()
        if cur and cur != n.PlantaAuto:
            continue                                   # escrita por el usuario
        lines = objects.auto_lines(doc, n) if getattr(n, "LineasAuto", False) else list(n.Lineas)
        names = set()
        for o in lines:
            for v in getattr(getattr(o, "Shape", None), "Vertexes", []) or []:
                f = floor_for_z(doc, v.Point.z)
                names.add(f.Label if f is not None else None)
        new = names.pop() if len(names) == 1 and None not in names else ""
        n.Planta = new
        n.PlantaAuto = new


# ---------------------------------------------------------------- pinchar puntos en la vista
class PickPoints:
    """Recoge n clics en la vista (con los enganches de Draft a la plantilla) a la cota z."""

    def __init__(self, view, n, z, done, status=None):
        self.view, self.n, self.z, self.done, self.status = view, n, z, done, status
        self.pts = []
        self.cb = view.addEventCallback("SoEvent", self.on_event)

    def on_event(self, info):
        t = info.get("Type")
        if t == "SoKeyboardEvent" and info.get("State") == "DOWN" and str(info.get("Key", "")).upper() == "ESCAPE":
            self.stop()
            if self.status:
                self.status("Cancelado.")
            return
        if not (t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN"):
            return
        from .route_tool import plane_point
        pos = info["Position"]
        x, y, _ = plane_point(self.view, pos, self.z)
        x, y = draft_snap(pos, x, y, self.z)
        self.pts.append((x, y))
        if self.status:
            self.status(f"Punto {len(self.pts)} de {self.n}: ({x:.0f}, {y:.0f})")
        if len(self.pts) >= self.n:
            self.stop()
            self.done(self.pts)

    def stop(self):
        try:
            self.view.removeEventCallback("SoEvent", self.cb)
        except Exception:
            pass
        try:
            import FreeCADGui as Gui
            Gui.Snapper.off()
        except Exception:
            pass


# ---------------------------------------------------------------- cuadros guiados
def _wt_message(parent, title, text, command="RedAire_Floors", warning=False):
    """Aviso con «? Ayuda» (whatsthis.message)."""
    from .whatsthis import message
    return message(parent, title, text, command, warning)


def _help_box(dlg, lay, key="RedAire_Floors"):
    from .qt import QtWidgets
    from .whatsthis import add_help
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    add_help(bb, key)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    return bb


def _info(text):
    from .qt import QtWidgets
    lab = QtWidgets.QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    return lab


def _mm_box(lo, hi, val):
    from .qt import QtWidgets
    sp = QtWidgets.QDoubleSpinBox()
    sp.setRange(lo, hi)
    sp.setDecimals(0)
    sp.setSingleStep(50)
    sp.setSuffix(" mm")
    sp.setValue(val)
    return sp


def _is_garage(doc) -> bool:
    try:
        from . import ambientes
        return ambientes.is_garage(doc)
    except Exception:
        return False


def new_floor_dialog(doc, parent=None):
    """Cuadro «Nueva planta»: debajo (sótano) o encima, nombre, cota del suelo y altura libre. La cota se propone
    a partir de las plantas que ya hay (forjado de 300 mm) y se corrige con la de los planos. Devuelve
    {name, cota, libre} o None."""
    from .qt import QtWidgets
    garage = _is_garage(doc)
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("RedAire · Nueva planta")
    lay = QtWidgets.QVBoxLayout(dlg)
    lay.addWidget(_info("Paso 1 de 2 · Di dónde está la planta. Cada planta lleva su cota de suelo y su altura "
                        "libre: el plano (DXF, DWG, PDF o IFC) se carga a esa cota, y los conductos, montantes, la comprobación de "
                        "altura libre, el CFD y el IFC usan las de cada planta. La cota propuesta supone un "
                        "forjado de 300 mm: pon la real de la sección."))
    form = QtWidgets.QFormLayout()
    pos = QtWidgets.QComboBox()
    pos.addItems(["Debajo de la más baja (sótano)", "Encima de la más alta",
                  "Cubierta del edificio (plano de cubierta, para las salidas de las verticales)"])
    pos.setCurrentIndex(0 if garage or any(f.Cota < -1 for f in floors(doc)) else 1)
    name = QtWidgets.QLineEdit()
    libre = _mm_box(1000, 20000, 2500.0 if garage else LIBRE_DEFECTO)
    cota = _mm_box(-100000, 500000, 0.0)
    form.addRow("Dónde", pos)
    form.addRow("Nombre", name)
    form.addRow("Altura libre suelo-techo", libre)
    form.addRow("Cota del suelo", cota)
    lay.addLayout(form)
    touched = {"name": False, "cota": False}

    def update(*_):
        nm, c = suggest_floor(doc, pos.currentIndex() == 0, libre.value())
        if pos.currentIndex() == 2:
            nm = "Cubierta"
        if not touched["name"]:
            name.blockSignals(True)
            name.setText(nm)
            name.blockSignals(False)
        if not touched["cota"]:
            cota.blockSignals(True)
            cota.setValue(c)
            cota.blockSignals(False)
    pos.currentIndexChanged.connect(update)
    libre.valueChanged.connect(update)
    name.textEdited.connect(lambda *_: touched.__setitem__("name", True))
    cota.valueChanged.connect(lambda *_: touched.__setitem__("cota", True))
    update()
    _help_box(dlg, lay)
    ok = dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()
    if not ok:
        return None
    return {"name": name.text().strip() or suggest_floor(doc, pos.currentIndex() == 0, libre.value())[0],
            "cota": cota.value(), "libre": libre.value(), "below": pos.currentIndex() == 0,
            "roof": pos.currentIndex() == 2}


def import_floor_dialog(fls, current=None, parent=None):
    """Cuadro «¿En qué planta cargas el plano?»: lista de plantas con su cota y la cota del suelo para
    confirmarla o corregirla antes de elegir el DXF. Devuelve (planta, cota) o None."""
    from .qt import QtWidgets
    if not fls:
        return None
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("RedAire · Cargar plano (DXF, DWG, PDF o IFC)")
    lay = QtWidgets.QVBoxLayout(dlg)
    lay.addWidget(_info("Paso 2 de 2 · Elige la planta del plano y comprueba la cota de su suelo: el plano se "
                        "coloca a esa cota. Si es otra, cámbiala aquí (el plano ya cargado, si lo hay, se mueve con "
                        "ella). Luego eliges el archivo."))
    form = QtWidgets.QFormLayout()
    cb = QtWidgets.QComboBox()
    cb.addItems([f"{f.Label} (suelo {f.Cota:.0f} mm" + (", ya tiene plano)" if template_of(f) is not None else ")")
                 for f in fls])
    cb.setCurrentIndex(fls.index(current) if current in fls else 0)
    cota = _mm_box(-100000, 500000, float(fls[cb.currentIndex()].Cota))
    cb.currentIndexChanged.connect(lambda i: cota.setValue(float(fls[i].Cota)))
    form.addRow("Planta", cb)
    form.addRow("Cota del suelo", cota)
    lay.addLayout(form)
    _help_box(dlg, lay)
    ok = dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()
    if not ok:
        return None
    return fls[cb.currentIndex()], cota.value()


def _exec(dlg):
    return dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()


def dwg_dialog(parent=None) -> str:
    """Sin conversor DWG → DXF: ofrece descargar el de RedAire con un clic (recomendado) y explica las otras salidas
    (ODA File Converter gratuito o «Guardar como» DXF desde GstarCAD/AutoCAD), y deja buscar el ejecutable.
    Devuelve la ruta del conversor o "" si se cancela."""
    from .qt import QtWidgets
    from ..core import dwg
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("RedAire · Cargar plano DWG")
    lay = QtWidgets.QVBoxLayout(dlg)
    lay.addWidget(_info("Para leer un DWG, RedAire lo pasa a DXF con un conversor. Todavía no tienes el de RedAire "
                        "en este equipo: pulsa «Descargar el conversor de RedAire» (se descarga una sola vez de "
                        "GitHub, unos pocos MB, sin instalar nada).\n\n" + dwg.HOW_TO))
    found = {"exe": ""}
    b_own = QtWidgets.QPushButton("⬇ Descargar el conversor de RedAire (recomendado)")
    b_own.setMinimumHeight(32)
    b_own.setDefault(True)
    lay.addWidget(b_own)
    status = QtWidgets.QLabel("")
    status.setWordWrap(True)
    lay.addWidget(status)
    row = QtWidgets.QHBoxLayout()
    b_find = QtWidgets.QPushButton("Buscar el conversor…")
    b_web = QtWidgets.QPushButton("Descargar ODA File Converter")
    row.addWidget(b_find)
    row.addWidget(b_web)
    lay.addLayout(row)

    def pick():
        path, _ = QtWidgets.QFileDialog.getOpenFileName(dlg, "redaire-dwg2dxf, ODAFileConverter o dwg2dxf", "",
                                                        "Programas (*)")
        if path:
            found["exe"] = path
            set_dwg_converter(path)
            dlg.accept()

    def web():
        try:
            from .qt import QtGui, QtCore
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(dwg.ODA_URL))
        except Exception:
            pass

    def own():
        from .qt import QtCore
        status.setText("Descargando el conversor de RedAire…")
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        QtWidgets.QApplication.processEvents()
        try:
            found["exe"] = download_own_converter()
        except ValueError as e:
            status.setText(f"No se pudo: {e}".split("\n")[0] + " Prueba con el ODA o guarda el plano como DXF.")
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        dlg.accept()

    b_own.clicked.connect(own)
    b_find.clicked.connect(pick)
    b_web.clicked.connect(web)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
    from .whatsthis import add_help
    add_help(bb, "RedAire_Floors")
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    _exec(dlg)
    return found["exe"]


PDF_SCALES = ["1:50", "1:75", "1:100", "1:150", "1:200", "1:250", "1:500"]


def pdf_dialog(path: str, floor=None, parent=None, prev: dict = None):
    """Página y escala 1:N del plano en PDF (las pone el técnico: el PDF no las dice). Devuelve opts o None."""
    from .qt import QtWidgets
    from ..core import pdf_vec
    prev = prev or {}
    try:
        n = pdf_vec.page_count(path)
    except (OSError, ValueError) as e:
        _wt_message(parent, "RedAire · Cargar plano PDF", f"No se pudo leer el PDF: {e}", "RedAire_Floors", True)
        return None
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("RedAire · Cargar plano PDF")
    lay = QtWidgets.QVBoxLayout(dlg)
    lay.addWidget(_info(
        "El PDF no guarda la escala del plano: dime a qué escala está impreso (lo pone el cajetín) y qué página es"
        + (f" de {floor.Label}" if floor is not None else "") + ". RedAire lee las líneas (no textos ni imágenes; "
        "un PDF escaneado no sirve) y, si el PDF trae capas (AutoCAD y GstarCAD las sacan al trazar), las respeta. "
        "Después comprueba la escala con «Escala por dos puntos» sobre una cota conocida."))
    form = QtWidgets.QFormLayout()
    page = QtWidgets.QSpinBox()
    page.setRange(1, max(1, n))
    page.setValue(min(max(1, int(prev.get("pagina", 1))), max(1, n)))
    form.addRow(f"Página (de {n})", page)
    sc = QtWidgets.QComboBox()
    sc.setEditable(True)
    sc.addItems(PDF_SCALES)
    sc.setCurrentText(f"1:{float(prev.get('escala', 100)):g}")
    form.addRow("Escala del plano", sc)
    lay.addLayout(form)
    _help_box(dlg, lay)
    while True:
        if not _exec(dlg):
            return None
        txt = sc.currentText().replace(" ", "").split(":")[-1].replace(",", ".")
        try:
            n_scale = float(txt)
            if n_scale <= 0:
                raise ValueError
            return {"pagina": page.value(), "escala": n_scale}
        except ValueError:
            _wt_message(dlg, "RedAire · Cargar plano PDF", "Escribe la escala como 1:100 (o solo 100).",
                        "RedAire_Floors", True)


def ifc_dialog(path: str, floor=None, parent=None, prev: dict = None):
    """Planta del IFC, altura de corte y qué crear (vigas y pilares; locales de los IfcSpace). Devuelve opts o None."""
    from .qt import QtWidgets
    from ..core import ifc_plan
    prev = prev or {}
    try:
        sts = ifc_plan.storeys(path)
    except ImportError:
        _wt_message(parent, "RedAire · Cargar plano IFC", "Para leer IFC hace falta ifcopenshell (viene con FreeCAD "
                    "1.0 o posterior y su banco BIM).", "RedAire_Floors", True)
        return None
    except Exception as e:
        _wt_message(parent, "RedAire · Cargar plano IFC", f"No se pudo leer el IFC: {e}", "RedAire_Floors", True)
        return None
    if not sts:
        _wt_message(parent, "RedAire · Cargar plano IFC", "El IFC no tiene plantas (IfcBuildingStorey).",
                    "RedAire_Floors", True)
        return None
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("RedAire · Cargar plano IFC")
    lay = QtWidgets.QVBoxLayout(dlg)
    lay.addWidget(_info(
        "Elige la planta del IFC que va" + (f" en {floor.Label} (suelo a {floor.Cota:.0f} mm)" if floor is not None
                                            else "") + ". RedAire corta muros, pilares, puertas y ventanas a la altura "
        "que digas sobre su suelo (como un plano de planta) y dibuja las vigas en proyección. Puede crear además las "
        "vigas y pilares de RedAire (avisos de descuelgue al trazar) y un local por cada espacio (IfcSpace)."))
    form = QtWidgets.QFormLayout()
    cb = QtWidgets.QComboBox()
    cb.addItems([f"{n} (cota {z:.0f} mm)" for n, z, g in sts])
    guid = prev.get("planta_guid") or (getattr(floor, "IfcGuidPlanta", "") if floor is not None else "")
    idx = next((i for i, t in enumerate(sts) if guid and t[2] == guid), None)
    if idx is None and floor is not None:
        idx = next((i for i, t in enumerate(sts) if t[0] == floor.Label), None)
    if idx is None and floor is not None:
        idx = min(range(len(sts)), key=lambda i: abs(sts[i][1] - float(floor.Cota)))
    cb.setCurrentIndex(idx or 0)
    form.addRow("Planta del IFC", cb)
    cut = _mm_box(100, 5000, float(prev.get("corte", ifc_plan.CUT_H)))
    form.addRow("Altura de corte sobre el suelo", cut)
    lay.addLayout(form)
    mem = QtWidgets.QCheckBox("Crear las vigas y pilares de RedAire con los del IFC (avisos al trazar)")
    mem.setChecked(bool(prev.get("vigas", True)))
    lay.addWidget(mem)
    spc = QtWidgets.QCheckBox("Crear un local por cada espacio del IFC (IfcSpace)")
    garage = floor is not None and getattr(floor, "Document", None) is not None and _is_garage(floor.Document)
    spc.setChecked(bool(prev.get("locales", not garage)))
    spc.setToolTip("Los locales salen con su nombre y contorno; su tipo y datos se ponen en «Datos de los locales».")
    lay.addWidget(spc)
    _help_box(dlg, lay)
    if not _exec(dlg):
        return None
    n, z, g = sts[cb.currentIndex()]
    return {"planta": n, "planta_guid": g, "cota_ifc": z, "corte": cut.value(),
            "vigas": mem.isChecked(), "locales": spc.isChecked()}


def ask_plan_options(path: str, floor=None, parent=None, prev: dict = None):
    """Lo que hace falta para leer el plano según su formato (nada para DXF). Devuelve opts o None si se cancela."""
    kind = plan_kind(path)
    if kind == "PDF":
        return pdf_dialog(path, floor, parent, prev)
    if kind == "IFC":
        return ifc_dialog(path, floor, parent, prev)
    if kind == "DWG":
        exe = dwg_converter() or dwg_dialog(parent)
        return {"conversor": exe} if exe else None
    return {}


def plan_message(floor, d, opts=None) -> str:
    """Frase del resultado de cargar el plano (y de lo creado desde el IFC)."""
    kind = getattr(floor, "TipoPlano", "") or "DXF"
    msg = (f"{floor.Label}: plano {kind} con {d.count} líneas en {len(d.layers)} capas ({d.units_src}), cargado a la "
           f"cota {floor.Cota:.0f} mm.")
    made = getattr(d, "creado", None)
    if made:
        bits = [f"{v} {k}" for k, v in made.items() if v]
        if bits:
            msg += " Del IFC: " + ", ".join(bits) + "."
            if made.get("locales"):
                msg += " Pon el tipo y los datos de cada local en «Datos de los locales»."
    if getattr(d, "coordenadas", ""):
        msg += " " + d.coordenadas
    if d.warnings:
        msg += " " + " ".join(d.warnings)
    return msg


def load_plan(floor, path: str, units: str = "auto", layers=None, opts: dict = None):
    """Carga el plano y, si es un IFC, crea lo que se pidió (vigas y pilares, locales). Devuelve el Drawing."""
    d, _ = import_plan(floor, path, units, layers, opts)
    plan = getattr(d, "ifc", None)
    if plan is not None:
        o = opts or {}
        d.creado = ifc_objects(floor, plan, bool(o.get("vigas", True)), bool(o.get("locales", False)))
        from . import coordenadas
        aviso = coordenadas.aviso_pilares(floor)
        if aviso:
            d.warnings.append(aviso)
    return d


# ---------------------------------------------------------------- panel
class FloorsPanel:
    """Panel de tarea: tabla de plantas (nombre, cotas) y botones de plantilla (DXF, DWG, PDF o IFC)."""

    COLS = ("Planta", "Cota suelo (mm)", "Altura libre (mm)", "Eje conductos (mm)", "Cara terminales (mm)", "Plantilla")

    def getStandardButtons(self):
        """Aceptar, Cancelar y Ayuda («?»: ficha de la herramienta)."""
        from .qt import QtWidgets
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        from .whatsthis import show
        show("RedAire_Floors")

    def __init__(self, doc, view=None):
        from .qt import QtWidgets
        self.doc = doc
        self.view = view
        self.pick = None
        self.form = w = QtWidgets.QWidget()
        w.setWindowTitle("RedAire · plantas y plantillas")
        lay = QtWidgets.QVBoxLayout(w)
        self.table = QtWidgets.QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(list(self.COLS))
        lay.addWidget(self.table)
        row = QtWidgets.QHBoxLayout()
        wiz = QtWidgets.QPushButton("Asistente de plantas: sótanos, cotas, altura libre y planos…")
        wiz.setToolTip("Te pregunta en orden cuántos sótanos hay, la cota y la altura libre de cada uno (o la "
                       "estima si no la sabes) y el plano de cada uno (DXF, DWG, PDF o IFC), y lo crea todo.")
        wiz.clicked.connect(self.wizard)
        lay.addWidget(wiz)
        for text, fn in (("Añadir planta", self.add), ("Quitar", self.remove),
                         ("Cargar plano (DXF, DWG, PDF, IFC)…", self.import_dialog), ("Capas…", self.layers_dialog),
                         ("Activar", self.activate_selected)):
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        ifc = QtWidgets.QPushButton("Plantas del IFC de arquitectura… (openBIM)")
        ifc.setToolTip("Crea o actualiza las plantas con los nombres, cotas y GlobalId del IFC del arquitecto; "
                       "el IFC de RedAire usará los mismos para federarse con él.")
        ifc.clicked.connect(self.ifc_dialog)
        lay.addWidget(ifc)
        form = QtWidgets.QFormLayout()
        self.units = QtWidgets.QComboBox()
        self.units.addItems(["auto"] + list(dxf.UNIT_NAMES))
        form.addRow("Unidades del DXF", self.units)
        self.ox = QtWidgets.QDoubleSpinBox()
        self.oy = QtWidgets.QDoubleSpinBox()
        for sp in (self.ox, self.oy):
            sp.setRange(-1e11, 1e11)                 # una UTM en mm pasa de 4·10⁹
            sp.setDecimals(0)
            sp.setSuffix(" mm")
        form.addRow("Origen X (punto del DXF que va a 0)", self.ox)
        form.addRow("Origen Y", self.oy)
        lay.addLayout(form)
        ali = QtWidgets.QPushButton("Alinear solas las plantas…")
        ali.setToolTip("Busca los pilares, ascensores y escaleras que se repiten en los planos y te propone cómo cuadrar "
                       "cada planta con la de referencia, con el error en milímetros. Lo ves superpuesto y lo confirmas.")
        ali.clicked.connect(self.align_dialog)
        lay.addWidget(ali)
        # alinear, escalar, girar y mover la plantilla de la planta seleccionada
        box = QtWidgets.QGroupBox("Colocar la plantilla (planta seleccionada)")
        bl = QtWidgets.QVBoxLayout(box)
        r1 = QtWidgets.QHBoxLayout()
        for text, fn in (("Origen: 1 clic", self.pick_origin), ("Mover: 2 clics", self.pick_move),
                         ("Alinear con X: 2 clics", self.pick_align)):
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(fn)
            r1.addWidget(b)
        bl.addLayout(r1)
        r2 = QtWidgets.QHBoxLayout()
        self.real = QtWidgets.QDoubleSpinBox()
        self.real.setRange(1, 1e7)
        self.real.setDecimals(0)
        self.real.setSuffix(" mm")
        self.real.setValue(5000)
        b = QtWidgets.QPushButton("Escala: 2 clics con esta medida real")
        b.clicked.connect(self.pick_scale)
        r2.addWidget(self.real)
        r2.addWidget(b)
        bl.addLayout(r2)
        vf = QtWidgets.QFormLayout()
        self.k = QtWidgets.QDoubleSpinBox()
        self.k.setRange(1e-6, 1e6)
        self.k.setDecimals(6)
        self.rot = QtWidgets.QDoubleSpinBox()
        self.rot.setRange(-360, 360)
        self.rot.setDecimals(3)
        self.rot.setSuffix(" °")
        self.dx = QtWidgets.QDoubleSpinBox()
        self.dy = QtWidgets.QDoubleSpinBox()
        for sp in (self.dx, self.dy):
            sp.setRange(-1e11, 1e11)
            sp.setDecimals(0)
            sp.setSuffix(" mm")
        vf.addRow("Escala", self.k)
        vf.addRow("Giro", self.rot)
        vf.addRow("Desplazamiento X", self.dx)
        vf.addRow("Desplazamiento Y", self.dy)
        ap = QtWidgets.QPushButton("Aplicar valores")
        ap.clicked.connect(self.apply_values)
        vf.addRow(ap)
        bl.addLayout(vf)
        lay.addWidget(box)
        self.table.currentCellChanged.connect(lambda *a: self.show_values())
        self.status = QtWidgets.QLabel("Empieza por el «Asistente de plantas»: te pregunta los sótanos, la cota y "
                                       "la altura libre de cada uno y su plano.")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.refresh()

    def refresh(self):
        from .qt import QtWidgets
        fl = floors(self.doc)
        self.table.setRowCount(len(fl))
        for r, f in enumerate(fl):
            t = template_of(f)
            libre = altura_libre(f)
            vals = (f.Label, f"{f.Cota:.0f}", f"{libre:.0f}" if libre else "—",
                    f"{f.AlturaInstalacion:.0f}", f"{f.AlturaTerminal:.0f}",
                    os.path.basename(f.ArchivoDXF) if t is not None else "—")
            active = f.Label == _active_label()
            for c, v in enumerate(vals):
                it = QtWidgets.QTableWidgetItem(("▶ " if active and c == 0 else "") + v if c == 0 else v)
                if active:
                    fnt = it.font()
                    fnt.setBold(True)
                    it.setFont(fnt)
                self.table.setItem(r, c, it)

    def show_values(self):
        f = self._selected()
        if f is None:
            return
        ensure_props(f)
        self.k.setValue(f.Escala or 1.0)
        self.rot.setValue(f.Giro)
        self.dx.setValue(f.DesplazamientoX)
        self.dy.setValue(f.DesplazamientoY)
        self.ox.setValue(f.OrigenX)
        self.oy.setValue(f.OrigenY)

    def _redo(self, f, fn, *args):
        try:
            d, _ = fn(f, *args)
        except (OSError, ValueError) as e:
            self.status.setText(f"No se pudo: {e}")
            return
        self.show_values()
        self.doc.recompute()
        self.status.setText(f"{f.Label}: escala {f.Escala:.6g}, giro {f.Giro:.2f}°, origen DXF "
                            f"({f.OrigenX:.0f}, {f.OrigenY:.0f}) en ({f.DesplazamientoX:.0f}, {f.DesplazamientoY:.0f}).")

    def apply_values(self):
        f = self._selected()
        if f is None or not f.ArchivoDXF:
            self.status.setText("Selecciona una planta con plantilla.")
            return
        ensure_props(f)
        f.Escala, f.Giro = self.k.value(), self.rot.value()
        f.DesplazamientoX, f.DesplazamientoY = self.dx.value(), self.dy.value()
        f.OrigenX, f.OrigenY = self.ox.value(), self.oy.value()
        self._redo(f, lambda fl: reload(fl))

    def _start_pick(self, n, what, done):
        f = self._selected()
        if f is None or template_of(f) is None:
            self.status.setText("Selecciona una planta con plantilla.")
            return None
        view = self.view
        if view is None:
            import FreeCADGui as Gui
            view = Gui.ActiveDocument.ActiveView
        if self.pick is not None:
            self.pick.stop()
        self.status.setText(what + " (Esc cancela)")
        self.pick = PickPoints(view, n, f.Cota, lambda pts: done(f, pts), self.status.setText)
        return self.pick

    def pick_origin(self):
        return self._start_pick(1, "Pincha el punto de referencia (el mismo en todas las plantas): irá a 0,0",
                                lambda f, p: self._redo(f, set_origin, p[0]))

    def pick_move(self):
        return self._start_pick(2, "Pincha el punto de la plantilla y luego dónde tiene que ir",
                                lambda f, p: self._redo(f, move_by_points, p[0], p[1]))

    def pick_align(self):
        return self._start_pick(2, "Pincha dos puntos de una línea que tenga que quedar en el eje X",
                                lambda f, p: self._redo(f, align_by_points, p[0], p[1]))

    def pick_scale(self):
        real = self.real.value()
        return self._start_pick(2, f"Pincha dos puntos que en realidad están a {real:.0f} mm",
                                lambda f, p: self._redo(f, scale_by_points, p[0], p[1], real))

    def _selected(self):
        fl = floors(self.doc)
        r = self.table.currentRow()
        return fl[r] if 0 <= r < len(fl) else (fl[0] if len(fl) == 1 else None)

    def _apply_table(self):
        """Pasa a las plantas lo editado en la tabla (nombre, cota, altura libre y alturas). Si cambia la cota, el
        plano DXF de la planta va con ella; si cambia la altura libre, el eje de conductos se ajusta a ella."""
        out = []
        for r, f in enumerate(floors(self.doc)):
            def num(c, cur):
                it = self.table.item(r, c)
                try:
                    return float((it.text() if it else "").replace(",", "."))
                except ValueError:
                    return cur
            it = self.table.item(r, 0)
            name = (it.text() if it else "").replace("▶", "").strip()
            if name and name != f.Label:
                if f.Label == _active_label():
                    _set_active_label(name)
                f.Label = name
            msgs = [set_cota(f, num(1, f.Cota))]
            f.AlturaInstalacion = num(3, f.AlturaInstalacion)
            f.AlturaTerminal = num(4, f.AlturaTerminal)
            libre = num(2, altura_libre(f))
            if abs(libre - altura_libre(f)) > 0.5:
                ensure_libre(f)
                f.AlturaLibre = libre
                if hasattr(f, "AlturaLibreEstimada"):
                    f.AlturaLibreEstimada = False
                msgs.append(fit_heights(f))
            out.extend(m for m in msgs if m)
        if out:
            self.status.setText(" ".join(out))
        return out

    def wizard(self):
        """Asistente de plantas (sótanos, cotas, alturas libres y DXF de cada una)."""
        from . import floor_wizard
        if self.doc is None:
            self.doc = App.newDocument()
        self._apply_table()
        msgs = floor_wizard.run(self.doc, self.form)
        self.refresh()
        if msgs is None:
            self.status.setText("Asistente cancelado: no se ha cambiado nada.")
            return None
        self.status.setText(" ".join(msgs) + " Siguiente: activa la planta de trabajo (doble clic) y sigue los Pasos.")
        return msgs

    def align_dialog(self):
        """Alinear solas las plantas: propuesta, superposición y confirmación (gui/alinear_tool.py)."""
        from . import alinear_tool
        self._apply_table()
        msg = alinear_tool.run(self.doc, self.form)
        self.refresh()
        self.show_values()
        self.status.setText(msg or "No se ha movido ningún plano.")
        return msg

    def add(self):
        """Añadir planta, guiado: nombre, debajo (sótano) o encima, cota del suelo y altura libre."""
        if self.doc is None:
            self.doc = App.newDocument()
        self._apply_table()
        opts = new_floor_dialog(self.doc, self.form)
        if not opts:
            self.status.setText("No se ha añadido ninguna planta.")
            return None
        with objects.undo_step(self.doc, "Añadir planta"):
            f = make_floor(self.doc, opts["name"], opts["cota"])
            ensure_libre(f)
            f.AlturaLibre = opts["libre"]
            fit = fit_heights(f)
            if opts.get("roof"):
                mark_roof(f)
                fit = ("Es la cubierta: su cota es la cara superior del forjado de cubierta. Carga su plano para ver "
                       "tomas, ventanas y castillete al sacar las verticales.")
        self.refresh()
        fl = floors(self.doc)
        self.table.setCurrentCell(fl.index(f), 0)
        self.status.setText(f"{f.Label} creada: suelo a {f.Cota:.0f} mm, altura libre {opts['libre']:.0f} mm, "
                            f"eje de conductos a {f.AlturaInstalacion:.0f} mm del suelo. {fit} "
                            "Siguiente: «Cargar plano…» (DXF, DWG, PDF o IFC) para ponerlo a esa cota.")
        return f

    def remove(self):
        f = self._selected()
        if f is None:
            return
        t = template_of(f)
        if t is not None:
            self.doc.removeObject(t.Name)
        self.doc.removeObject(f.Name)
        self.refresh()

    def import_dialog(self):
        from .qt import QtWidgets
        self._apply_table()
        if not floors(self.doc):
            self.status.setText("Aún no hay plantas: primero crea la planta del plano (nombre, cota y altura libre).")
            if self.add() is None:
                return None
        pick = import_floor_dialog(floors(self.doc), self._selected(), self.form)
        if not pick:
            self.status.setText("Importación cancelada.")
            return None
        f, cota = pick
        moved = set_cota(f, cota)
        self.refresh()
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self.form, f"Plano de {f.Label} (suelo a {f.Cota:.0f} mm): DXF, DWG, PDF o IFC", "", PLAN_FILTER)
        if not path:
            self.status.setText((moved + " " if moved else "") + "No se ha elegido ningún plano.")
            return None
        opts = ask_plan_options(path, f, self.form)
        if opts is None:
            self.status.setText(f"Carga del plano {plan_kind(path)} cancelada.")
            return None
        return self.do_import(f, path, None, opts)

    def do_import(self, f, path, layers=None, opts=None):
        f.OrigenX, f.OrigenY = self.ox.value(), self.oy.value()
        if opts is None:
            opts = plan_options(f) if path == f.ArchivoDXF else {}
        try:
            with objects.undo_step(self.doc, "Cargar plano"):
                d = load_plan(f, path, self.units.currentText(), layers, opts)
        except (OSError, ValueError) as e:
            self.status.setText(f"No se pudo leer: {e}")
            return None
        self.last = d
        msg = plan_message(f, d, opts)
        if sum(1 for x in floors(self.doc) if template_of(x) is not None) > 1:
            msg += " Siguiente: «Alinear solas las plantas…» para cuadrarlo con las demás."
        self.status.setText(msg)
        for w in d.warnings:
            App.Console.PrintWarning(f"RedAire plano: {w}\n")
        self.refresh()
        self.show_values()
        self.doc.recompute()
        return d

    def layers_dialog(self):
        from .qt import QtCore, QtWidgets
        f = self._selected()
        if f is None or not f.ArchivoDXF:
            self.status.setText("Carga antes el plano de la planta (DXF, DWG, PDF o IFC).")
            return
        try:
            d, _ = read_plan(f.ArchivoDXF, f.Unidades, plan_options(f))
        except (OSError, ValueError) as e:
            self.status.setText(f"No se pudo leer: {e}")
            return
        dlg = QtWidgets.QDialog(self.form)
        dlg.setWindowTitle(f"Capas de {os.path.basename(f.ArchivoDXF)}")
        v = QtWidgets.QVBoxLayout(dlg)
        lst = QtWidgets.QListWidget()
        shown = set(f.Capas) or set(d.layers)
        for name in sorted(d.layers):
            it = QtWidgets.QListWidgetItem(f"{name}  ({len(d.layers[name])})")
            it.setData(QtCore.Qt.UserRole, name)
            it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
            it.setCheckState(QtCore.Qt.Checked if name in shown else QtCore.Qt.Unchecked)
            lst.addItem(it)
        v.addWidget(lst)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        from .whatsthis import add_help
        add_help(bb, "RedAire_Floors")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec():
            keep = [lst.item(i).data(QtCore.Qt.UserRole) for i in range(lst.count())
                    if lst.item(i).checkState() == QtCore.Qt.Checked]
            self.do_import(f, f.ArchivoDXF, keep if len(keep) < len(d.layers) else None)

    def activate_selected(self):
        self._apply_table()
        f = self._selected()
        if f is None:
            return
        work, face = activate(f)
        self.status.setText(f"Planta activa: {f.Label}. Trazar a {work:.0f} mm; cara de terminales a {face:.0f} mm.")

    @objects.undoable("Plantas")
    def accept(self):
        """Aplica lo editado en la tabla (el panel sigue abierto, como en EasyDuct)."""
        self._apply_table()
        self.doc.recompute()
        self.refresh()
        return True

    def reject(self):
        return True

    def ifc_dialog(self):
        if self.doc is None:
            self.doc = App.newDocument()
        from . import openbim
        if openbim.dialog(self.doc):
            self.refresh()
            self.show_values()

    def set_doc(self, doc):
        """Cambio de documento activo: la tabla pasa a sus plantas."""
        if doc is self.doc:
            return
        self.doc = doc
        if doc is not None:
            self.refresh()
            self.show_values()
        else:
            self.table.setRowCount(0)


def draft_snap(pos, x: float, y: float, z: float, doc=None, **kw):
    """(x, y) del clic con los enganches de Draft (muros, pilares, la plantilla DXF…), pero solo si lo
    enganchado está en la misma planta que la cota de trabajo z. En un sótano de debajo, el extractor, los
    conductos y los cuadros del de encima están en el mismo sitio en planta: sin esto, el clic se iba a ellos."""
    try:
        import FreeCADGui as Gui
        sp = Gui.Snapper.snap(pos, active=True, **kw)
        info = getattr(Gui.Snapper, "snapInfo", None)
        if sp is None or not info:
            return x, y
        hit_z = info.get("z") if isinstance(info, dict) else None
        if hit_z is not None:
            from ..core.plantas import same_level
            cotas = [float(f.Cota) for f in floors(doc or App.ActiveDocument)]
            if not same_level(cotas, float(z), float(hit_z)):
                return x, y                          # es de otra planta: el punto se queda donde se pinchó
        return sp.x, sp.y
    except Exception:
        return x, y


def _active_label() -> str:
    try:
        return App.ParamGet(PARAMS).GetString("PlantaActiva", "")
    except Exception:
        return ""


def _set_active_label(name: str) -> None:
    try:
        App.ParamGet(PARAMS).SetString("PlantaActiva", name)
    except Exception:
        pass


def work_floor(doc, ask: bool = True, what: str = ""):
    """Planta en la que trabaja la herramienta: la activa si es de este documento; con una sola planta, esa.

    Si la planta activa no es de este documento (p. ej. quedó de otro archivo) y hay varias, **pregunta** cuál
    («Acompaña siempre al técnico»: nada de coger la primera en silencio) y la deja activa. ``what``: para qué
    se pide (sale en la pregunta). None si no hay plantas o el técnico cancela. Sin preguntar (``ask=False`` o sin
    interfaz) devuelve la primera, como antes, y lo dice en la consola."""
    fls = floors(doc)
    if not fls:
        return None
    lab = _active_label()
    f = next((x for x in fls if x.Label == lab), None)
    if f is not None:
        return f
    if len(fls) == 1:
        return fls[0]
    if not ask or not getattr(App, "GuiUp", False):
        App.Console.PrintMessage(f"RedAire: no hay planta activa en este documento; uso {fls[0].Label}. "
                                 "Elígela en «Plantas» (R, P).\n")
        return fls[0]
    import FreeCADGui as Gui
    from .qt import QtWidgets
    items = [f"{x.Label} (cota {float(x.Cota):.0f} mm)" for x in fls]
    txt = ("¿En qué planta trabajas" + (f" ({what})" if what else "") + "?\n"
           "No hay planta activa en este documento. La que elijas queda activa (se cambia en «Plantas», R, P).")
    item, ok = QtWidgets.QInputDialog.getItem(Gui.getMainWindow(), "RedAire · Planta de trabajo", txt, items, 0,
                                              False)
    if not ok or item not in items:
        return None
    f = fls[items.index(item)]
    activate(f)
    try:
        Gui.getMainWindow().statusBar().showMessage(f"RedAire: planta activa {f.Label}", 8000)
    except Exception:
        pass
    return f


_DOCK = None          # (QDockWidget, FloorsPanel, QTimer)
DOCK_PARAM = "PanelPlantas"


def _build_dock(doc):
    """Panel de plantas fijo (QDockWidget), como en EasyDuct: no desaparece al trabajar."""
    global _DOCK
    import FreeCADGui as Gui
    from .qt import QtCore, QtWidgets
    mw = Gui.getMainWindow()
    panel = FloorsPanel(doc)
    panel.show_values()
    # botón para aplicar lo escrito en la tabla y doble clic para activar la planta
    ap = QtWidgets.QPushButton("Aplicar cambios de la tabla")
    ap.clicked.connect(panel.accept)
    panel.form.layout().insertWidget(1, ap)
    panel.table.cellDoubleClicked.connect(lambda r, c: (panel.activate_selected(), panel.refresh()))
    dock = QtWidgets.QDockWidget("RedAire · Plantas", mw)
    dock.setObjectName("RedAirePlantas")
    scroll = QtWidgets.QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(panel.form)
    dock.setWidget(scroll)
    mw.addDockWidget(QtCore.Qt.LeftDockWidgetArea, dock)
    combo = mw.findChild(QtWidgets.QDockWidget, "Combo View") or mw.findChild(QtWidgets.QDockWidget, "Model")
    if combo is not None:
        try:
            mw.tabifyDockWidget(combo, dock)
        except Exception:
            pass

    def follow():                                     # documento activo y plantas nuevas o borradas
        try:
            d = App.ActiveDocument
            if d is not panel.doc:
                panel.set_doc(d)
            elif d is not None and panel.table.rowCount() != len(floors(d)) and panel.table.state() == QtWidgets.QAbstractItemView.NoState:
                panel.refresh()
        except Exception:
            pass
    timer = QtCore.QTimer(dock)
    timer.timeout.connect(follow)
    timer.start(1000)

    def visible(v):
        try:
            App.ParamGet(PARAMS).SetBool(DOCK_PARAM, bool(v))
        except Exception:
            pass
    dock.visibilityChanged.connect(visible)
    _DOCK = (dock, panel, timer)
    return _DOCK


def start(doc=None):
    """Abre (o trae delante) el panel fijo de plantas."""
    doc = doc or App.ActiveDocument
    if _DOCK is None:
        _build_dock(doc)
    dock, panel, _ = _DOCK
    panel.set_doc(doc)
    dock.show()
    dock.raise_()
    return panel


def show_if_wanted():
    """Al activar RedAire: el panel de plantas vuelve si estaba abierto (por defecto, sí)."""
    try:
        if App.ParamGet(PARAMS).GetBool(DOCK_PARAM, True):
            start()
    except Exception:
        pass
