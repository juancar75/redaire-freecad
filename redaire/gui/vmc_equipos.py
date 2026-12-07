# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco «RedAire VMC»: recuperador, colectores (plénums) y bocas de la vivienda de doble flujo.

Cuarta funcionalidad del banco (datos en ``core/vmc_equipos.py`` y ``catalogs/vmc_doble_flujo``). Todo guiado:

- **Recuperador de la vivienda**: pregunta modelo (con si cubre el caudal de la vivienda), orientación de la tapa de
  filtros y su altura; pinchas dónde va. Avisa si cae en un dormitorio o en el salón (manual: cuarto técnico).
- **Colectores de la vivienda**: plénum de impulsión y de extracción del catálogo, con cuántas toberas hacen falta;
  pinchas dónde va cada uno.
- **Bocas de los recintos**: tabla de las bocas que pide cada recinto (impulsión en los secos, extracción en los
  húmedos) con su caudal y la boca del catálogo que lo cubre; pinchas cada boca dentro de su recinto.

Objetos ``Part::FeaturePython`` de tipo ``RedAireVMC_Recuperador``, ``RedAireVMC_Colector`` y ``RedAireVMC_Boca``,
dentro del grupo de su vivienda. La red de conductos y su cálculo son las funcionalidades siguientes.
"""
from __future__ import annotations

import FreeCAD as App
import Part

from ..core import vmc as M
from ..core import vmc_equipos as E
from ..core.clash import point_in_poly
from . import objects
from . import vmc as V

T_REC = "RedAireVMC_Recuperador"
T_COL = "RedAireVMC_Colector"
T_BOCA = "RedAireVMC_Boca"
CMD_RECUP = "RedAireVMC_Recuperador"
CMD_COL = "RedAireVMC_Colectores"
CMD_BOCAS = "RedAireVMC_Bocas"
G = "Equipo"
ORIENTACIONES = {"Tapa de filtros hacia -Y (abajo en planta)": 0.0, "Tapa hacia +X (derecha)": 90.0,
                 "Tapa hacia +Y (arriba en planta)": 180.0, "Tapa hacia -X (izquierda)": 270.0}
PROHIBIDOS = ("dormitorio_principal", "dormitorio", "estar")     # manual DOMEO 210 FL, cap. 3
SRC_MANUAL = "Manual DOMEO 210 FL (S&P), cap. 3: en cuarto técnico cerrado y alejado de dormitorios y salones"


def _ro(obj, *props):
    for p in props:
        try:
            obj.setEditorMode(p, 1)
        except Exception:
            pass


def _of(doc, typ, viv=None):
    out = [o for o in (doc.Objects if doc else []) if objects.proxy_type(o) == typ]
    return out if viv is None else [o for o in out if o.Vivienda == viv.Label]


def recuperador_de(viv):
    r = _of(viv.Document, T_REC, viv)
    return r[0] if r else None


def colectores_de(viv):
    """{"impulsion": obj, "extraccion": obj} con los plénums colocados."""
    return {o.Lado: o for o in _of(viv.Document, T_COL, viv)}


def bocas_de(viv):
    return _of(viv.Document, T_BOCA, viv)


def _techo(viv):
    """(cota del suelo, altura libre) de la planta de la vivienda (mm)."""
    from . import floors as fl
    f = V.floor_of(viv)
    if f is None:
        return 0.0, 0.0
    return float(f.Cota), float(fl.altura_libre(f) or 0.0)


def recinto_en(viv, x, y):
    """Recinto de la vivienda que contiene el punto (o None)."""
    for o in V.recintos(viv.Document, viv):
        if point_in_poly((x, y), [(p.x, p.y) for p in o.Puntos]):
            return o
    return None


# ------------------------------------------------------------------ objetos
class Recuperador(objects._Proxy):
    """Recuperador de doble flujo de la vivienda: caja y sus cuatro toberas del catálogo."""
    TYPE = T_REC

    def __init__(self, obj):
        super().__init__(obj)
        add = obj.addProperty
        add("App::PropertyString", "Vivienda", G, "Vivienda a la que da servicio")
        add("App::PropertyString", "Fabricante", G, "Fabricante del catálogo")
        add("App::PropertyEnumeration", "Modelo", G, "Modelo del catálogo")
        obj.Modelo = E.recuperadores()
        add("App::PropertyFloat", "CaudalVivienda", G, "Caudal de la vivienda (m³/h): impulsión = extracción")
        add("App::PropertyString", "Cubre", G, "¿El caudal de la vivienda cabe en el máximo a 100 Pa del catálogo?")
        add("App::PropertyString", "Toberas", G, "Toberas (punta del cuello): ahí empieza cada conducto")
        add("App::PropertyString", "Recinto", G, "Recinto donde está")
        add("App::PropertyString", "Fuente", G, "De dónde salen los datos")
        _ro(obj, "Vivienda", "Fabricante", "CaudalVivienda", "Cubre", "Toberas", "Recinto", "Fuente")

    def execute(self, obj):
        d = E.recuperador(obj.Modelo, obj.Fabricante or None)
        m = d["medidas_mm"]
        L, W, H = float(m["ancho"]), float(m["fondo"]), float(m["alto"])
        parts = [Part.makeBox(L, W, H, App.Vector(-L / 2, -W / 2, 0))]
        for t in E.toberas(obj.Modelo, fabricante=obj.Fabricante or None).values():
            parts.append(Part.makeCylinder(t.d / 2, max(t.punta[2] - t.base[2], 1.0), App.Vector(*t.base)))
        shape = Part.makeCompound(parts)
        shape.Placement = obj.Placement
        obj.Shape = shape
        pl = obj.Placement
        tb = E.toberas(obj.Modelo, (pl.Base.x, pl.Base.y, pl.Base.z), _angle(pl), obj.Fabricante or None)
        obj.Toberas = " | ".join(f"{t.texto}: Ø{t.d:.0f} en ({t.punta[0]:.0f}, {t.punta[1]:.0f}, {t.punta[2]:.0f})"
                                 for t in tb.values())


def _angle(pl) -> float:
    import math
    r = pl.Rotation
    return math.degrees(r.Angle) * (1 if r.Axis.z >= 0 else -1)


class Colector(objects._Proxy):
    """Plénum (colector) de impulsión o de extracción de la vivienda."""
    TYPE = T_COL

    def __init__(self, obj):
        super().__init__(obj)
        add = obj.addProperty
        add("App::PropertyString", "Vivienda", G, "Vivienda a la que da servicio")
        add("App::PropertyString", "Lado", G, "impulsion / extraccion")
        add("App::PropertyString", "Funcion", G, "Impulsión o extracción")
        add("App::PropertyString", "Fabricante", G, "Fabricante del catálogo")
        add("App::PropertyString", "Modelo", G, "Modelo del catálogo")
        add("App::PropertyString", "Entrada", G, "Conexión al recuperador")
        add("App::PropertyString", "Salidas", G, "Toberas a las bocas")
        add("App::PropertyString", "PerdidaCarga", G, "Pérdida de carga del plénum")
        add("App::PropertyString", "Fuente", G, "De dónde salen los datos")
        _ro(obj, "Vivienda", "Lado", "Funcion", "Fabricante", "Modelo", "Entrada", "Salidas", "PerdidaCarga", "Fuente")

    def execute(self, obj):
        m = E.colectores(obj.Fabricante or None)[obj.Modelo]["medidas_mm"]
        L, W, H = float(m["largo"]), float(m["ancho"]), float(m["alto"])
        shape = Part.makeBox(L, W, H, App.Vector(-L / 2, -W / 2, 0))
        shape.Placement = obj.Placement
        obj.Shape = shape


class Boca(objects._Proxy):
    """Boca de impulsión o de extracción de un recinto (en el techo)."""
    TYPE = T_BOCA

    def __init__(self, obj):
        super().__init__(obj)
        add = obj.addProperty
        add("App::PropertyString", "Vivienda", G, "Vivienda")
        add("App::PropertyString", "Recinto", G, "Recinto al que sirve")
        add("App::PropertyString", "Lado", G, "impulsion / extraccion")
        add("App::PropertyString", "Funcion", G, "Impulsión o extracción")
        add("App::PropertyString", "Fabricante", G, "Fabricante del catálogo")
        add("App::PropertyEnumeration", "Modelo", G, "Boca del catálogo")
        obj.Modelo = list(E.bocas_catalogo())
        add("App::PropertyFloat", "Caudal", G, "Caudal de proyecto (l/s), del recinto")
        add("App::PropertyFloat", "CaudalM3h", G, "Caudal de proyecto (m³/h)")
        add("App::PropertyString", "Rango", G, "Rango de caudal de la boca con las aletas abiertas (catálogo)")
        add("App::PropertyFloat", "AberturaMinima", G, "Abertura mínima (cm²): CTE DB-HS 3 tabla 4.1, 4·q")
        add("App::PropertyString", "AreaLibre", G, "Área libre de la boca (el catálogo no la da)")
        add("App::PropertyString", "Estado", G, "Si la boca cubre su caudal")
        _ro(obj, "Vivienda", "Recinto", "Lado", "Funcion", "Fabricante", "Caudal", "CaudalM3h", "Rango",
            "AberturaMinima", "AreaLibre", "Estado")

    def onChanged(self, obj, prop):
        if prop == "Modelo" and hasattr(obj, "Estado"):
            _boca_estado(obj)

    def execute(self, obj):
        b = E.bocas_catalogo(obj.Fabricante or None)[obj.Modelo]
        _boca_estado(obj)
        disk = Part.makeCylinder(float(b["B"]) / 2, float(b["C"]), App.Vector(0, 0, -float(b["C"])))
        neck = Part.makeCylinder(float(b["d"]) / 2, 100.0, App.Vector(0, 0, 0))
        shape = Part.makeCompound([disk, neck])
        shape.Placement = obj.Placement
        obj.Shape = shape


def _boca_estado(obj) -> None:
    b = E.bocas_catalogo(obj.Fabricante or None).get(obj.Modelo)
    if not b:
        return
    obj.Rango = f"{b['q_min_m3h']}-{b['q_max_m3h']} m³/h"
    ok = E.en_rango(obj.Modelo, float(obj.CaudalM3h), obj.Fabricante or None)
    obj.Estado = "CUMPLE" if ok else f"FUERA DE RANGO ({E.fmt(obj.CaudalM3h)} m³/h)"


def _put(viv, obj):
    try:
        viv.addObject(obj)
    except Exception:
        pass


def _view(obj, color):
    if not App.GuiUp:
        return
    try:
        obj.ViewObject.ShapeColor = color
    except Exception:
        pass


def make_recuperador(viv, modelo, x, y, angulo=0.0, techo_mm=E.CARA_TECHO_MM, fabricante=None):
    """Coloca (o mueve) el recuperador de la vivienda con la base en (x, y) y la cara superior a ``techo_mm``
    del techo."""
    doc = viv.Document
    fab = fabricante or E.fabricantes()[0]
    obj = recuperador_de(viv)
    if obj is None:
        obj = doc.addObject("Part::FeaturePython", "RecuperadorVMC")
        Recuperador(obj)
        obj.Vivienda = viv.Label
        obj.Label = f"Recuperador {viv.Label}"
        _put(viv, obj)
        _view(obj, (0.85, 0.85, 0.88))
    obj.Fabricante = fab
    obj.Modelo = modelo
    cota, alt = _techo(viv)
    z = E.cota_recuperador(cota, alt, modelo, techo_mm, fab) if alt > 0 else cota
    obj.Placement = App.Placement(App.Vector(x, y, z), App.Rotation(App.Vector(0, 0, 1), float(angulo)))
    q = V.caudales(viv).m3h
    obj.CaudalVivienda = q
    op = next(o for o in E.opciones_recuperador(q, fab) if o.modelo == modelo)
    obj.Cubre = (f"Sí: {E.fmt(q)} m³/h ≤ {E.recuperador(modelo, fab)['q_max_100Pa_m3h']} m³/h a 100 Pa (la presión se "
                 "comprueba con la red)") if op.cubre else f"NO: {E.fmt(q)} m³/h supera el máximo del catálogo"
    r = recinto_en(viv, x, y)
    obj.Recinto = r.Label if r is not None else ""
    d = E.catalogo(fab)
    obj.Fuente = d["source"][:300]
    doc.recompute()
    return obj


def make_colector(viv, lado, x, y, techo_mm=0.0, fabricante=None):
    """Coloca (o mueve) el plénum de impulsión o de extracción con su cara superior a ``techo_mm`` del techo."""
    doc = viv.Document
    fab = fabricante or E.fabricantes()[0]
    obj = colectores_de(viv).get(lado)
    modelo = E.colector_de(lado, fab)
    d = E.colectores(fab)[modelo]
    if obj is None:
        obj = doc.addObject("Part::FeaturePython", "ColectorVMC")
        Colector(obj)
        obj.Vivienda = viv.Label
        obj.Lado = lado
        obj.Label = f"Colector {E.LADO_TXT[lado].lower()} {viv.Label}"
        _put(viv, obj)
        _view(obj, (0.7, 0.85, 1.0) if lado == "impulsion" else (1.0, 0.8, 0.6))
    obj.Fabricante = fab
    obj.Modelo = modelo
    obj.Funcion = E.LADO_TXT[lado]
    obj.Entrada = d["entrada"]
    obj.Salidas = " + ".join(f"{n}×{k}" for k, n in d["salidas"].items()) + f" ({d['salidas_nota']})"
    obj.PerdidaCarga = d["dp"]
    obj.Fuente = E.catalogo(fab)["colectores_fuente"]
    cota, alt = _techo(viv)
    z = cota + alt - float(techo_mm) - float(d["medidas_mm"]["alto"]) if alt > 0 else cota
    obj.Placement = App.Placement(App.Vector(x, y, z), App.Rotation())
    doc.recompute()
    return obj


def make_boca(viv, need: E.BocaNecesaria, x, y, modelo=None, fabricante=None):
    """Boca del recinto en el techo, en (x, y)."""
    doc = viv.Document
    fab = fabricante or E.fabricantes()[0]
    obj = doc.addObject("Part::FeaturePython", "BocaVMC")
    Boca(obj)
    obj.Vivienda = viv.Label
    obj.Recinto = need.recinto
    obj.Lado = need.lado
    obj.Funcion = E.LADO_TXT[need.lado]
    obj.Fabricante = fab
    obj.Label = f"Boca {E.LADO_TXT[need.lado].lower()} {need.recinto}"
    _put(viv, obj)
    _view(obj, (0.3, 0.5, 0.9) if need.lado == "impulsion" else (0.9, 0.5, 0.2))
    set_boca(obj, need, modelo or need.sugerida)
    cota, alt = _techo(viv)
    obj.Placement = App.Placement(App.Vector(x, y, cota + (alt if alt > 0 else 0.0)), App.Rotation())
    doc.recompute()
    return obj


def set_boca(obj, need: E.BocaNecesaria, modelo=None) -> None:
    obj.Caudal = need.q_ls
    obj.CaudalM3h = need.q_m3h
    obj.AberturaMinima = need.abertura_cm2
    obj.AreaLibre = "PENDIENTE: el catálogo no da el área libre de la boca"
    if modelo:
        obj.Modelo = modelo
    _boca_estado(obj)


def placed(viv):
    return [E.BocaColocada(b.Recinto, b.Lado, b.Modelo, float(b.Caudal)) for b in bocas_de(viv)]


def estado_bocas(viv):
    """(necesarias, que faltan, avisos) de la vivienda con sus caudales de ahora."""
    need = E.bocas_necesarias(V.caudales(viv))
    cols = colectores_de(viv)
    falta, av = E.comprobar_bocas(need, placed(viv),
                                  cols["impulsion"].Modelo if "impulsion" in cols else None,
                                  cols["extraccion"].Modelo if "extraccion" in cols else None)
    return need, falta, av


def update_bocas(viv) -> None:
    """Pone a las bocas colocadas el caudal de ahora de su recinto."""
    need = {(n.recinto, n.lado): n for n in E.bocas_necesarias(V.caudales(viv))}
    for b in bocas_de(viv):
        n = need.get((b.Recinto, b.Lado))
        if n is not None and abs(float(b.Caudal) - n.q_ls) > 1e-6:
            set_boca(b, n)


# ------------------------------------------------------------------ herramienta de clics
def _click_tool():
    from . import zone_tool

    class ClickTool(zone_tool.ZoneTool):
        """Pide uno o varios puntos en planta, uno detrás de otro, con su frase en el recuadro."""
        TITLE = "RedAire VMC"
        HELP = CMD_RECUP
        FINISH = "✖ Terminar"
        prompts = []                 # frases, una por clic
        on_point = None              # (tool, i, x, y) -> True si vale el punto
        on_end = None                # (tool) al terminar

        def __init__(self, doc, floor, view=None):
            self.i = 0
            self.done = []
            super().__init__(doc, floor, view)

        def hint(self):
            from .route_tool import show_step
            if self.i < len(self.prompts):
                show_step(self.panel.step, self.prompts[self.i])

        def on_event(self, info):
            t = info.get("Type")
            if t == "SoKeyboardEvent" and info.get("State") == "DOWN":
                if str(info.get("Key", "")).upper() in ("ESCAPE", "RETURN", "ENTER"):
                    self.finish()
                return
            if not (t == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" and info.get("State") == "DOWN"):
                return
            from .floors import draft_snap
            from .route_tool import plane_point
            pos = info["Position"]
            x, y, _ = plane_point(self.view, pos, self.z)
            x, y = draft_snap(pos, x, y, self.z)
            self.click(x, y)

        def click(self, x, y):
            if self.i >= len(self.prompts):
                return
            if not self.on_point(self, self.i, x, y):
                return                       # el aviso ya está en el recuadro
            self.done.append((x, y))
            self.i += 1
            if self.i >= len(self.prompts):
                self.finish()
            else:
                self.hint()

        def finish(self):
            self._stop()
            if self.on_end:
                self.on_end(self)
            return self.done

        def cancel(self):
            self.finish()
    return ClickTool


def _start_clicks(viv, title, help_cmd, prompts, on_point, on_end, view=None):
    from . import floors as fl
    floor = V.floor_of(viv)
    if floor is not None:
        fl.activate(floor)
    try:
        import FreeCADGui as Gui
        Gui.Selection.clearSelection()
    except Exception:
        pass
    cls = _click_tool()
    cls.TITLE, cls.HELP, cls.prompts = title, help_cmd, list(prompts)
    cls.on_point, cls.on_end = staticmethod(on_point), staticmethod(on_end)
    return cls(viv.Document, floor, view)


def _flash(tool, txt):
    from .route_tool import show_step
    show_step(tool.panel.step, txt)


# ------------------------------------------------------------------ comprobaciones previas
def _viv_lista(doc, cmd, title):
    """Vivienda elegida con sus caudales revisados (o None con el aviso de qué falta)."""
    import FreeCADGui as Gui
    if doc is None or not V.viviendas(doc):
        V._msg(title, "Aún no hay ninguna vivienda: pulsa «Nueva vivienda».", cmd, warning=True)
        return None
    viv = V.ask_vivienda(doc, Gui.getMainWindow())
    if viv is None:
        return None
    d = V.update_vivienda(viv)
    if d.avisos or not V.caudales_revisados(viv):
        V._msg(title, f"Antes revisa la vivienda {viv.Label} y acepta sus caudales («Datos de la vivienda» y "
               "«Caudales HS 3 de la vivienda»): el equipo y las bocas se eligen con esos caudales.", cmd, warning=True)
        return None
    if V.floor_of(viv) is None:
        V._msg(title, f"La planta «{viv.Planta}» de la vivienda ya no existe.", cmd, warning=True)
        return None
    return viv


# ------------------------------------------------------------------ recuperador
def ask_recuperador(viv, parent=None):
    """Cuadro del recuperador: (modelo, ángulo, distancia al techo) o None."""
    from .qt import QtWidgets
    q = V.caudales(viv).m3h
    ops = E.opciones_recuperador(q)
    cur = recuperador_de(viv)
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle(f"RedAire VMC · Recuperador de la vivienda {viv.Label}")
    lay = QtWidgets.QVBoxLayout(dlg)
    lay.addWidget(V._info(
        f"Caudal de la vivienda: <b>{E.fmt(q)} m³/h</b> (impulsión = extracción, HS 3). Fabricante: "
        f"<b>{E.fabricantes()[0]}</b>.<br>Va en un <b>cuarto técnico cerrado, alejado de dormitorios y salones</b>, "
        "mejor en la zona caliente de la casa (manual del fabricante). Soporte mural, con las cuatro toberas Ø125 "
        "arriba: impulsión, extracción, toma de aire nuevo y descarga."
        + ("<br>La vivienda ya tiene recuperador: lo que elijas lo cambia y el clic lo mueve." if cur else "")))
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)
    modelo = QtWidgets.QComboBox()
    modelo.addItems([o.texto for o in ops])
    sug = E.modelo_sugerido(q)
    names = [o.modelo for o in ops]
    modelo.setCurrentIndex(names.index(cur.Modelo) if cur is not None and cur.Modelo in names
                           else names.index(sug) if sug in names else 0)
    form.addRow("Modelo", modelo)
    orient = QtWidgets.QComboBox()
    orient.addItems(list(ORIENTACIONES))
    form.addRow("Orientación", orient)
    techo = QtWidgets.QSpinBox()
    techo.setRange(0, 3000)
    techo.setSingleStep(50)
    techo.setSuffix(" mm")
    techo.setValue(int(E.CARA_TECHO_MM))
    form.addRow("Cara superior bajo el techo", techo)
    lay.addWidget(QtWidgets.QLabel("<small>La presión disponible frente a la de la red se comprueba con el cálculo "
                                   "de pérdidas (funcionalidad 6).</small>"))
    V._buttons(dlg, lay, CMD_RECUP)
    if not V._exec(dlg):
        return None
    return names[modelo.currentIndex()], ORIENTACIONES[orient.currentText()], float(techo.value())


def after_recuperador(obj, viv) -> str:
    msg = f"{obj.Label}: {obj.Modelo}" + (f" en {obj.Recinto}" if obj.Recinto else " fuera de los recintos dibujados")
    msg += f". Cubre el caudal: {obj.Cubre}."
    rec = next((o for o in V.recintos(viv.Document, viv) if o.Label == obj.Recinto), None)
    if rec is not None and V.kind_of(rec) in PROHIBIDOS:
        msg += f" OJO: {SRC_MANUAL}; está en {M.KINDS[V.kind_of(rec)].lower()}."
    return msg + " Siguiente: «Colectores de la vivienda»."


def start_recuperador(doc=None, view=None, answers=None):
    """Botón «Recuperador de la vivienda»: modelo, orientación y altura; luego un clic donde va."""
    import FreeCADGui as Gui
    doc = doc or App.ActiveDocument
    title = "RedAire VMC · Recuperador"
    viv = _viv_lista(doc, CMD_RECUP, title)
    if viv is None:
        return None
    ans = answers or ask_recuperador(viv, Gui.getMainWindow())
    if ans is None:
        return None
    modelo, ang, techo = ans

    def on_point(tool, i, x, y):
        objects.begin(doc, "Recuperador")
        obj = make_recuperador(viv, modelo, x, y, ang, techo)
        objects.end(doc)
        tool.result = obj
        V._status(after_recuperador(obj, viv))
        return True

    return _start_clicks(viv, title, CMD_RECUP,
                         [f"Vivienda {viv.Label} · Pincha en planta dónde va el {modelo} (centro del equipo), en el "
                          "cuarto técnico. Esc para salir."], on_point, lambda t: None, view)


# ------------------------------------------------------------------ colectores
def ask_colectores(viv, parent=None):
    """Cuadro de los colectores: muestra plénums y toberas; devuelve la distancia al techo o None."""
    from .qt import QtWidgets
    need = E.bocas_necesarias(V.caudales(viv))
    ci, ce = E.colector_de("impulsion"), E.colector_de("extraccion")
    av = E.toberas_avisos(need, ci, ce)
    imp = sum(1 for n in need if n.lado == "impulsion")
    ext = sum(1 for n in need if n.lado == "extraccion" and not n.cocina)
    coc = sum(1 for n in need if n.cocina)
    cols = E.colectores()
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle(f"RedAire VMC · Colectores de la vivienda {viv.Label}")
    lay = QtWidgets.QVBoxLayout(dlg)
    lay.addWidget(V._info(
        "Red radial: cada boca va por su conducto a una tobera del plénum de su lado.<br>"
        f"<b>Impulsión</b>: {ci} ({cols[ci]['salidas_nota']}). Hacen falta <b>{imp}</b>.<br>"
        f"<b>Extracción</b>: {ce} ({cols[ce]['salidas_nota']}). Hacen falta <b>{ext}</b> Ø80"
        + (f" y <b>{coc}</b> de cocina en la Ø125" if coc else "") + ".<br>"
        "Pérdida de carga de los plénums: PENDIENTE (el catálogo no la da)."
        + ("<br><b>Ojo:</b> " + "<br>".join(av) if av else "")))
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)
    techo = QtWidgets.QSpinBox()
    techo.setRange(0, 3000)
    techo.setSingleStep(50)
    techo.setSuffix(" mm")
    techo.setValue(0)
    form.addRow("Cara superior bajo el techo", techo)
    lay.addWidget(QtWidgets.QLabel("<small>Luego pinchas dónde va cada uno: primero el de impulsión y después el de "
                                   "extracción, cerca del recuperador.</small>"))
    V._buttons(dlg, lay, CMD_COL)
    if not V._exec(dlg):
        return None
    return float(techo.value())


def start_colectores(doc=None, view=None, answers=None):
    """Botón «Colectores de la vivienda»: altura y dos clics (impulsión y extracción)."""
    import FreeCADGui as Gui
    doc = doc or App.ActiveDocument
    title = "RedAire VMC · Colectores"
    viv = _viv_lista(doc, CMD_COL, title)
    if viv is None:
        return None
    techo = answers if answers is not None else ask_colectores(viv, Gui.getMainWindow())
    if techo is None:
        return None
    lados = ("impulsion", "extraccion")

    def on_point(tool, i, x, y):
        objects.begin(doc, "Colector")
        obj = make_colector(viv, lados[i], x, y, techo)
        objects.end(doc)
        V._status(f"{obj.Label}: {obj.Modelo}, {obj.Salidas}.")
        return True

    def on_end(tool):
        if tool.i >= 2:
            V._status(f"Colectores de la vivienda {viv.Label} colocados. Siguiente: «Bocas de los recintos».")

    ci, ce = E.colector_de("impulsion"), E.colector_de("extraccion")
    return _start_clicks(viv, title, CMD_COL,
                         [f"Vivienda {viv.Label} · 1 · Pincha dónde va el colector de IMPULSIÓN ({ci}).",
                          f"Vivienda {viv.Label} · 2 · Pincha dónde va el colector de EXTRACCIÓN ({ce})."],
                         on_point, on_end, view)


# ------------------------------------------------------------------ bocas
def bocas_html(need, falta, avisos) -> str:
    import html as H
    falt = {(n.recinto, n.lado) for n in falta}
    rows = "".join(
        f"<tr><td>{H.escape(n.recinto)}</td><td>{E.LADO_TXT[n.lado]}</td>"
        f"<td align=right>{E.fmt(n.q_ls)} / {E.fmt(n.q_m3h)}</td><td>{n.sugerida}</td>"
        f"<td align=right>{E.fmt(n.abertura_cm2)}</td>"
        f"<td>{'falta' if (n.recinto, n.lado) in falt else '✓ colocada'}</td>"
        f"<td>{H.escape('; '.join(n.avisos))}</td></tr>" for n in need)
    head = ("<tr><th>Recinto</th><th>Boca</th><th>Caudal (l/s / m³/h)</th><th>Modelo</th>"
            "<th>Abertura mín. 4·q (cm²)</th><th>Estado</th><th>Notas</th></tr>")
    out = f"<table border=1 cellspacing=0 cellpadding=3>{head}{rows}</table>"
    if avisos:
        out += "<p style='color:#a05000'><b>Avisos:</b><br>• " + "<br>• ".join(H.escape(a) for a in avisos) + "</p>"
    cat = E.catalogo()
    out += (f"<p><small>Modelo: la boca más pequeña cuyo rango de caudal (aletas abiertas) incluye el del recinto. "
            f"{H.escape(cat['bocas_fuente'])} Abertura: {H.escape(E.SRC_TABLA41)}; área libre de la boca PENDIENTE "
            "(el catálogo no la da).</small></p>")
    return out


def ask_bocas(viv, parent=None):
    """Cuadro de las bocas: tabla con lo que falta; devuelve la lista de bocas a colocar o None."""
    from .qt import QtWidgets
    need, falta, av = estado_bocas(viv)
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle(f"RedAire VMC · Bocas de la vivienda {viv.Label}")
    dlg.resize(900, 420)
    lay = QtWidgets.QVBoxLayout(dlg)
    lay.addWidget(V._info(
        f"Una boca por recinto: <b>impulsión</b> en los secos y <b>extracción</b> en los húmedos, en el techo, con "
        f"el caudal del HS 3. {E.resumen_bocas(need, falta)}."
        + (f" Al aceptar pinchas, una a una, las <b>{len(falta)}</b> que faltan dentro de su recinto." if falta
           else " Están todas.")))
    txt = QtWidgets.QTextBrowser()
    txt.setHtml(bocas_html(need, falta, av))
    lay.addWidget(txt)
    V._buttons(dlg, lay, CMD_BOCAS)
    if not V._exec(dlg):
        return None
    return falta


def start_bocas(doc=None, view=None, answers=None):
    """Botón «Bocas de los recintos»: tabla de bocas y un clic dentro de cada recinto que no la tiene."""
    import FreeCADGui as Gui
    doc = doc or App.ActiveDocument
    title = "RedAire VMC · Bocas"
    viv = _viv_lista(doc, CMD_BOCAS, title)
    if viv is None:
        return None
    objects.begin(doc, "Bocas")
    update_bocas(viv)
    objects.end(doc)
    falta = answers if answers is not None else ask_bocas(viv, Gui.getMainWindow())
    if not falta:
        if falta is not None:
            _, f2, av = estado_bocas(viv)
            V._status(f"Vivienda {viv.Label}: bocas completas." + (" Avisos: " + av[0] if av else ""))
        return None

    def prompt(n):
        return (f"Vivienda {viv.Label} · Boca de {E.LADO_TXT[n.lado].upper()} de {n.recinto}: "
                f"{E.fmt(n.q_ls)} l/s ({E.fmt(n.q_m3h)} m³/h), {n.sugerida}. Pincha dentro del recinto. Esc para "
                "dejar el resto para luego.")

    def on_point(tool, i, x, y):
        n = falta[i]
        r = recinto_en(viv, x, y)
        if r is None or r.Label != n.recinto:
            _flash(tool, f"Ese punto no está dentro de {n.recinto}"
                   + (f" (está en {r.Label})" if r is not None else "") + ". " + prompt(n))
            return False
        objects.begin(doc, "Boca")
        obj = make_boca(viv, n, x, y)
        objects.end(doc)
        V._status(f"{obj.Label}: {obj.Modelo}, {E.fmt(obj.Caudal)} l/s, {obj.Estado}.")
        return True

    def on_end(tool):
        _, f2, av = estado_bocas(viv)
        V._status(f"Vivienda {viv.Label}: " + (f"faltan {len(f2)} bocas (vuelve a pulsar «Bocas de los recintos»)"
                                               if f2 else "bocas completas")
                  + (". Avisos: " + av[0] if av else "") + ".")

    return _start_clicks(viv, title, CMD_BOCAS, [prompt(n) for n in falta], on_point, on_end, view)
