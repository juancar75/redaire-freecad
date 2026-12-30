# SPDX-License-Identifier: GPL-3.0-or-later
"""Objetos paramétricos de FreeCAD: Ventilador, Terminal y Red de conductos."""
from __future__ import annotations

import math
import os

import FreeCAD as App
import Part

from ..core import Network, NetworkError, Settings, load_config, solve
from ..core import fabrication as fab
from ..core.geom import duct_frame
from ..core.model import POSITIVE_SYSTEMS, SHAPES, SYSTEM_LABELS, SYSTEM_VELOCITIES

ICONS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icons")
GROUP = "RedAire"
CONFIG_PATH = os.path.join(App.getUserAppDataDir(), "redaire_config.json")
LIBRARY_DIR = os.path.join(App.getUserAppDataDir(), "RedAire", "biblioteca")   # rejillas y ventiladores propios


def _init_library():
    from ..core import userlib
    userlib.set_dir(LIBRARY_DIR)


_init_library()

# Último resultado por red (no persistente: se regenera al recalcular)
RESULTS = {}

# ---------------------------------------------------------------- circuito de cada línea de eje
# Cada línea trazada lleva su circuito (impulsion, retorno...) en esta propiedad: las de un tipo
# van a su red y nunca se unen con las de otro aunque se toquen (como EasyDuct, que no deja
# conectar rejillas de impulsión a un conducto de extracción). Sin propiedad = línea antigua o
# dibujada con Draft: vale para cualquier circuito.
CIRCUIT_PROP = "RedAireCircuito"
# Color de la línea de eje por circuito (convención RedAire, solo visual)
PARAMS_RA = "User parameter:BaseApp/Preferences/Mod/RedAire"
SYSTEM_LINE_COLORS = {"impulsion": (0.15, 0.40, 0.90), "retorno": (0.15, 0.65, 0.30),
                      "extraccion": (0.90, 0.55, 0.10), "admision": (0.10, 0.70, 0.80),
                      "expulsion": (0.60, 0.30, 0.80)}


# ---- Deshacer / rehacer (Ctrl+Z / Ctrl+Y de FreeCAD) -------------------------------------------------------------
# Cada operación de RedAire es UN paso de deshacer, con su cálculo dentro: begin/end anidables (si ya hay un paso
# abierto por RedAire, el de dentro se suma a él, p. ej. «Copiar red» + el cálculo automático que la sigue).
_STEPS = {}


def begin(doc, name: str, lazy: bool = False) -> None:
    """Abre un paso de deshacer, o se suma al que ya está abierto (el paso se llama como el de fuera). Con
    ``lazy`` solo lo reserva: se abre con el primer begin de dentro (así un botón que solo abre una herramienta o
    un cuadro no deja un paso vacío en la lista de deshacer)."""
    if doc is None:
        return
    key = getattr(doc, "Name", id(doc))
    st = _STEPS.setdefault(key, [0, False, name])
    if not st[1] and not lazy:
        try:
            doc.openTransaction(st[2])
        except Exception:
            pass
        st[1] = True
    st[0] += 1


def end(doc, ok: bool = True) -> None:
    """Cierra el paso; lo guarda el de fuera (con ok=False en el de fuera, no se guarda: FreeCAD lo deshace)."""
    if doc is None:
        return
    key = getattr(doc, "Name", id(doc))
    st = _STEPS.get(key)
    if st is None:
        return
    st[0] -= 1
    if st[0] > 0:
        return
    _STEPS.pop(key, None)
    if st[1]:
        try:
            doc.commitTransaction() if ok else doc.abortTransaction()
        except Exception:
            pass


def _doc_of(args):
    for a in args:
        if hasattr(a, "openTransaction") and hasattr(a, "Objects"):
            return a
        for attr in ("doc", "Document", "obj"):
            d = getattr(a, attr, None)
            d = getattr(d, "Document", d) if d is not None and not hasattr(d, "openTransaction") else d
            if d is not None and hasattr(d, "openTransaction"):
                return d
    return App.ActiveDocument


def undoable(name: str):
    """Decorador: la función es un paso de deshacer (o se suma al que esté abierto)."""
    import functools

    def deco(f):
        @functools.wraps(f)
        def w(*a, **k):
            with undo_step(_doc_of(a), name):
                return f(*a, **k)
        return w
    return deco


class undo_step:
    """``with undo_step(doc, "Copiar red"):`` → un solo Ctrl+Z deshace todo lo de dentro (y error = no se guarda)."""

    def __init__(self, doc, name: str, lazy: bool = False):
        self.doc, self.name, self.lazy = doc, name, lazy

    def __enter__(self):
        begin(self.doc, self.name, self.lazy)
        return self

    def __exit__(self, et, ev, tb):
        end(self.doc, ok=et is None)
        return False


def line_system(o) -> str:
    """Circuito de una línea de eje ('' si no lo tiene)."""
    return getattr(o, CIRCUIT_PROP, "") or ""


def tag_line(o, system: str) -> None:
    """Marca la línea con su circuito y le pone el color del circuito."""
    if not system:
        return
    if not hasattr(o, CIRCUIT_PROP):
        o.addProperty("App::PropertyString", CIRCUIT_PROP, GROUP,
                      "Circuito del conducto: impulsion, retorno, extraccion, admision o expulsion")
    setattr(o, CIRCUIT_PROP, system)
    vo = getattr(o, "ViewObject", None)
    if vo is not None and system in SYSTEM_LINE_COLORS:
        try:
            vo.LineColor = SYSTEM_LINE_COLORS[system]
            vo.LineWidth = 3.0
        except Exception:
            pass


SIZE_GROUP = "RedAire · medida"
LINE_SHAPES = ["auto", "rectangular", "circular", "oval"]


def set_line_size(o, forma: str = "auto", ancho: float = 0.0, alto: float = 0.0, diametro: float = 0.0) -> None:
    """Forma y cotas fijadas de una línea de conducto (0 = libre, la calcula RedAire), como en EasyDuct."""
    if not hasattr(o, "RedAireForma"):
        o.addProperty("App::PropertyEnumeration", "RedAireForma", SIZE_GROUP,
                      "Forma del conducto en esta línea: auto (la de la red), rectangular, circular u oval")
        o.RedAireForma = LINE_SHAPES
        for prop, tip in (("RedAireAncho", "Ancho fijado (mm); 0 = lo calcula RedAire"),
                          ("RedAireAlto", "Alto fijado (mm), p. ej. por el falso techo; 0 = lo calcula RedAire"),
                          ("RedAireDiametro", "Diámetro fijado (mm); 0 = lo calcula RedAire")):
            o.addProperty("App::PropertyLength", prop, SIZE_GROUP, tip)
    o.RedAireForma = forma if forma in LINE_SHAPES else "auto"
    o.RedAireAncho, o.RedAireAlto, o.RedAireDiametro = float(ancho), float(alto), float(diametro)


def line_size_rule(o):
    """Regla de medida de la línea para Network.apply_line_sizes (None si no fija nada)."""
    if not hasattr(o, "RedAireForma"):
        return None
    forma = "" if o.RedAireForma == "auto" else str(o.RedAireForma)
    w, h, d = (float(getattr(o, k, 0) or 0) for k in ("RedAireAncho", "RedAireAlto", "RedAireDiametro"))
    if not forma:                                   # sin forma: la deducen las cotas
        forma = "circular" if d and not (w or h) else ("rectangular" if (w or h) else "")
    if not (forma or w or h or d):
        return None
    return {"forma": forma, "ancho": w, "alto": h, "diametro": d}


def system_of_line(doc, o) -> str:
    """Circuito de una línea: el suyo, o el TipoRed de la red que la usa ('' si no se sabe)."""
    tag = line_system(o)
    if tag:
        return tag
    for n in doc.Objects:
        if proxy_type(n) == "RedAire_Network" and o in (getattr(n, "Lineas", []) or []):
            return getattr(n, "TipoRed", "") or ""
    return ""


def lines_for_system(lines_objs, system: str):
    """Filtra [(línea, objeto)] a las del circuito dado (y las que no tienen circuito)."""
    if not system:
        return list(lines_objs)
    return [(ln, o) for ln, o in lines_objs if line_system(o) in ("", system)]


def models_for_system(system: str, types=None):
    """Modelos de catálogo que valen para el circuito (impulsión/expulsión o retorno/extracción/admisión)."""
    from ..core import terminals as tcat
    pos = system in POSITIVE_SYSTEMS if system else None
    out = []
    for m in tcat.models():
        cat = tcat.catalogs().get(m, {}) if m != "manual" else {}
        if types is not None and m != "manual" and cat.get("type") not in types:
            continue
        csys = cat.get("system", "")
        if pos is not None and csys in ("impulsion", "retorno") and (csys == "impulsion") != pos:
            continue
        out.append(m)
    return out


def icon(name: str) -> str:
    """Ruta absoluta de un icono de icons/."""
    return os.path.join(ICONS, name)


class _Proxy:
    """Base de los objetos Python de FreeCAD: guarda su tipo para reconocerlos al reabrir el .FCStd."""
    TYPE = ""

    def __init__(self, obj):
        obj.Proxy = self
        self.Type = self.TYPE

    # FreeCAD 1.x usa dumps/loads; versiones anteriores __getstate__/__setstate__
    def dumps(self):
        """Estado que FreeCAD guarda en el fichero (solo el tipo)."""
        return {"Type": self.Type}

    def loads(self, state):
        """Restaura el estado al abrir el fichero."""
        self.Type = (state or {}).get("Type", self.TYPE)

    __getstate__ = dumps

    def __setstate__(self, state):
        self.loads(state)


def parallel(src) -> int:
    """Ventiladores iguales en paralelo de un RedAire_Source (propiedad EnParalelo; 1 si no la tiene)."""
    try:
        return max(1, int(getattr(src, "EnParalelo", 1) or 1))
    except (TypeError, ValueError):
        return 1


def proxy_type(obj) -> str:
    """Tipo RedAire de un objeto ('RedAire_Terminal', ...) o '' si no es nuestro."""
    return getattr(getattr(obj, "Proxy", None), "Type", "")


# ----------------------------------------------------------------- Ventilador
def fan_sound_of(src, res):
    """Potencia sonora por bandas del ventilador de la red en su punto (core/fan_sound.py), o None."""
    if src is None:
        return None
    from ..core import fan_sound as fsnd
    own = fsnd.from_user(list(getattr(src, "EspectroLwA", []) or []))
    if own is not None:
        return own
    fs = getattr(res, "fan_selection", None)
    if fs is None or not fs.model:
        return None
    p = fs.available if fs.available is not None else fs.required
    return fsnd.from_catalog(fs.family, fs.model, fs.setting, fs.q, p or 0.0)


MOUNTINGS = ["colgado del techo", "apoyado en el suelo", "en pared o cubierta"]
LOCATIONS = ("inmerso en la zona de riesgo", "fuera de la zona de riesgo")


class Source(_Proxy):
    """Ventilador/UTA: origen de la red, con curva y pérdidas internas."""
    TYPE = "RedAire_Source"

    def __init__(self, obj):
        super().__init__(obj)
        obj.addProperty("App::PropertyString", "Nombre", GROUP, "Nombre del equipo").Nombre = "UTA"
        obj.addProperty("App::PropertyFloat", "PerdidasInternas", GROUP,
                        "Pa fijos del equipo: filtros, baterías, recuperador...").PerdidasInternas = 0.0
        obj.addProperty("App::PropertyFloatList", "CurvaCaudal", GROUP, "Curva del ventilador: caudales (m3/h)")
        obj.addProperty("App::PropertyFloatList", "CurvaPresion", GROUP, "Curva del ventilador: presiones (Pa)")
        self.add_fan_catalog_props(obj)

    @staticmethod
    def add_fan_catalog_props(obj):
        """Propiedades de ventilador de catálogo (también para ficheros antiguos)."""
        if not hasattr(obj, "PotenciaAbsorbida"):
            obj.addProperty("App::PropertyFloat", "PotenciaAbsorbida", GROUP,
                            "W eléctricos absorbidos en el punto de diseño (catálogo): da la SFP de la "
                            "UNE-EN 16798-3. 0 = sin dato")
        if not hasattr(obj, "Montaje"):
            obj.addProperty("App::PropertyEnumeration", "Montaje", GROUP,
                            "Cómo va el ventilador: colgado del techo (kit de suspensión en el BC3), apoyado en "
                            "el suelo (bancada con antivibratorios) o en pared/cubierta")
            obj.Montaje = list(MOUNTINGS)
        if not hasattr(obj, "Ubicacion"):
            obj.addProperty("App::PropertyEnumeration", "Ubicacion", GROUP,
                            "¿Va inmerso en la zona de riesgo (dentro del garaje, le alcanzan los humos) o fuera "
                            "(sala de ventiladores sectorizada, cubierta)? Fija la clase de humos exigida: UNE "
                            "100166 6.8-6.9 (la aportación fuera de la zona de riesgo no la necesita)")
            obj.Ubicacion = list(LOCATIONS)
        if not hasattr(obj, "EnParalelo"):
            obj.addProperty("App::PropertyInteger", "EnParalelo", GROUP,
                            "Ventiladores iguales en paralelo en este punto (p. ej. 2 cajas aspirando de la misma "
                            "sala-plenum, UNE 100166 5.3-9): cada uno mueve Q/n a la misma presión; el BC3 cuenta n")
            obj.EnParalelo = 1
        if not hasattr(obj, "EspectroLwA"):
            obj.addProperty("App::PropertyFloatList", "EspectroLwA", GROUP,
                            "Potencia sonora LwA de la ficha por banda de octava, 63-8000 Hz (8 valores). Vacío = "
                            "la del catálogo o estimada. La usa «Ruido»")
        if hasattr(obj, "Catalogo"):
            return
        from ..core import equipment as eq
        obj.addProperty("App::PropertyEnumeration", "ModeloVentilador", GROUP, "auto = el más pequeño que cumple")
        obj.addProperty("App::PropertyEnumeration", "Ajuste", GROUP,
                        "Ángulo de álabe (CHGT) o rpm (CVHT); auto = el menor que cumple")
        obj.addProperty("App::PropertyEnumeration", "TemperaturaHumos", GROUP,
                        "Certificación de desenfumado exigida (EN 12101-3); '-' = cualquiera")
        obj.TemperaturaHumos = ["-", "300ºC/2h", "400ºC/2h"]
        obj.addProperty("App::PropertyEnumeration", "Catalogo", GROUP,
                        "Ventilador de catálogo (S&P CVHT, CHGT...) o 'ninguno' (curva manual)")
        obj.Catalogo = ["ninguno"] + eq.fan_families("ventilador")
        Source.update_enums(obj)

    @staticmethod
    def update_enums(obj):
        """Modelos y ajustes posibles según el catálogo elegido (conserva lo elegido si vale)."""
        from ..core import equipment as eq
        if not hasattr(obj, "Catalogo"):
            return
        fams = ["ninguno"] + eq.fan_families("ventilador")          # series nuevas en ficheros antiguos
        try:
            if list(obj.getEnumerationsOfProperty("Catalogo") or []) != fams:
                curc = obj.Catalogo
                obj.Catalogo = fams
                obj.Catalogo = curc if curc in fams else "ninguno"
        except Exception:
            pass
        cat = eq.families().get(obj.Catalogo)
        models = ["auto"] + (list(cat["models"]) if cat else [])
        cur = obj.ModeloVentilador
        if list(obj.getEnumerationsOfProperty("ModeloVentilador") or []) != models:
            obj.ModeloVentilador = models
            obj.ModeloVentilador = cur if cur in models else "auto"
        md = cat["models"].get(obj.ModeloVentilador) if cat else None
        if md and "settings" in md:
            opts = ["auto"] + list(md["settings"])
        elif md and "rpm_range" in md:
            lo, hi = md["rpm_range"]
            opts = ["auto"] + [f"{n} rpm" for n in range(int(-(-lo // 50) * 50), int(hi) + 1, 50)]
        else:
            opts = ["auto"]
        cur = obj.Ajuste
        if list(obj.getEnumerationsOfProperty("Ajuste") or []) != opts:
            obj.Ajuste = opts
            obj.Ajuste = cur if cur in opts else "auto"

    def onChanged(self, obj, prop):
        """Al cambiar catálogo o modelo, cambian los modelos y ajustes posibles."""
        if prop in ("Catalogo", "ModeloVentilador"):
            self.update_enums(obj)
        elif prop == "Label" and getattr(obj, "Nombre", None) in ("", "UTA") \
                and not str(obj.Label).startswith("Ventilador"):
            obj.Nombre = obj.Label                    # renombrado: listados y lámina con su nombre (VE-01)

    def onDocumentRestored(self, obj):
        """Ficheros de versiones anteriores: añade las propiedades de catálogo."""
        self.add_fan_catalog_props(obj)

    def execute(self, obj):
        """Dibuja una caja de 600x600x400 mm en su posición."""
        s = Part.makeBox(600, 600, 400, App.Vector(-300, -300, -200))
        s.Placement = obj.Placement
        obj.Shape = s


# ----------------------------------------------------------------- Terminal
class Terminal(_Proxy):
    """Rejilla/difusor: caudal, tipo y modelo de catálogo (o manual con su ΔP)."""
    TYPE = "RedAire_Terminal"

    def __init__(self, obj):
        super().__init__(obj)
        obj.addProperty("App::PropertyFloat", "Caudal", GROUP, "Caudal (m3/h)").Caudal = 300.0
        obj.addProperty("App::PropertyFloat", "PerdidaPropia", GROUP,
                        "Pérdida de carga del terminal (Pa, catálogo)").PerdidaPropia = 20.0
        obj.addProperty("App::PropertyEnumeration", "Tipo", GROUP, "Tipo de terminal")
        obj.Tipo = ["difusor", "difusor lineal", "rejilla", "boca", "toma exterior", "salida exterior"]
        self.add_catalog_props(obj)

    @staticmethod
    def add_catalog_props(obj):
        """Añade Modelo/Medida/LwAMax (también a ficheros antiguos que no las tenían)."""
        from ..core import terminals as tcat
        kinds = ["difusor", "difusor lineal", "rejilla", "boca", "toma exterior", "salida exterior"]
        try:                                       # ficheros antiguos: tipos nuevos (difusor lineal)
            if hasattr(obj, "Tipo") and list(obj.getEnumerationsOfProperty("Tipo") or []) != kinds:
                cur = obj.Tipo
                obj.Tipo = kinds
                obj.Tipo = cur if cur in kinds else "difusor"
        except Exception:
            pass
        if not hasattr(obj, "Modelo"):
            obj.addProperty("App::PropertyEnumeration", "Modelo", GROUP,
                            "manual: usa PerdidaPropia; si no, selección por catálogo")
            obj.Modelo = tcat.models()
            obj.addProperty("App::PropertyString", "Medida", GROUP,
                            "Medida fija LxH (p. ej. 400x150). Vacío = selección automática")
            obj.addProperty("App::PropertyFloat", "LwAMax", GROUP,
                            "dB(A) máximo para la selección automática").LwAMax = 35.0

    def execute(self, obj):
        """Marcador pequeño (esfera Ø40) para poder seleccionarlo.

        La rejilla/difusor real (marco, lamas, placa) la dibuja la red al calcular, con la
        medida seleccionada y orientada según el conducto (core/termgeo.py).
        """
        self.add_catalog_props(obj)
        s = Part.makeSphere(20)
        s.Placement = obj.Placement
        obj.Shape = s


# ----------------------------------------------------------------- Pérdida adicional
class ExtraLoss(_Proxy):
    """Pérdida de carga adicional: Pa fijos en un punto de la ruta."""
    TYPE = "RedAire_ExtraLoss"

    def __init__(self, obj):
        super().__init__(obj)
        obj.addProperty("App::PropertyFloat", "Perdida", GROUP, "Pa, pérdida fija en este punto").Perdida = 50.0
        obj.addProperty("App::PropertyString", "Descripcion", GROUP,
                        "Batería, filtro, compuerta, silenciador...").Descripcion = "Pérdida adicional"
        self.add_damper_props(obj)

    @staticmethod
    def add_damper_props(obj):
        """Tipo (genérica o compuerta → IfcDamper) y Longitud (también en ficheros antiguos)."""
        from ..core.model import EXTRA_KINDS
        if not hasattr(obj, "Tipo"):
            obj.addProperty("App::PropertyEnumeration", "Tipo", GROUP,
                            "genérica, o compuerta: se dibuja en el conducto y va al BIM como IfcDamper")
            obj.Tipo = list(EXTRA_KINDS)
            obj.addProperty("App::PropertyLength", "Longitud", GROUP,
                            "Largo de la compuerta según catálogo (0 = largo de dibujo representativo)")
        if not hasattr(obj, "Metodo"):
            from ..core.smacna_fittings import DAMPER_METHODS
            obj.addProperty("App::PropertyEnumeration", "Metodo", GROUP,
                            "ΔP: catálogo (Perdida) o SMACNA 1990 Tabla 14-18 (regulación/motorizada)")
            obj.Metodo = list(DAMPER_METHODS)
            obj.addProperty("App::PropertyAngle", "Angulo", GROUP, "Cierre de la compuerta (0° = abierta)")
            obj.addProperty("App::PropertyInteger", "Lamas", GROUP,
                            "Nº de lamas (lamas paralelas/opuestas; eje de las lamas según el ancho)")

        if not hasattr(obj, "Silenciador"):
            from ..core import silencers as sil
            g = "Silenciador"
            obj.addProperty("App::PropertyEnumeration", "Silenciador", g,
                            "Silenciador circular de catálogo (S&P SIL-CZ / SIL-CZO, Casals SIL-C / SIL-CN): su ΔP sale de la ficha al "
                            "caudal del tramo; «no» = pérdida fija (Perdida)")
            obj.Silenciador = ["no"] + sil.families()
            obj.addProperty("App::PropertyEnumeration", "SilDiametro", g,
                            "Ø del silenciador; auto = el menor hasta el punto de 10 m/s de la ficha y no menor "
                            "que el conducto")
            obj.SilDiametro = ["auto"] + [str(d) for d in sil.all_sizes()]
            obj.addProperty("App::PropertyEnumeration", "SilLongitud", g, "Longitud L = 1, 1,5 o 2 veces el Ø")
            obj.SilLongitud = ["1,5·D", "1·D", "2·D"]

    def onDocumentRestored(self, obj):
        self.add_damper_props(obj)

    def execute(self, obj):
        """Genérica: cubo de 250 mm. Compuerta: marcador pequeño (la dibuja la red en el conducto).
        Silenciador: cilindro de su Ø exterior aproximado a lo largo del eje X (marcador)."""
        self.add_damper_props(obj)
        if getattr(obj, "Silenciador", "no") != "no":
            dn = 0.0 if obj.SilDiametro == "auto" else float(obj.SilDiametro)
            r = (dn or 500.0) / 2 + 60.0
            ld = {"1·D": 1.0, "1,5·D": 1.5, "2·D": 2.0}.get(obj.SilLongitud, 1.5)
            length = (dn or 500.0) * ld
            s = Part.makeCylinder(r, length, App.Vector(-length / 2, 0, 0), App.Vector(1, 0, 0))
            s.Placement = obj.Placement          # forma en local: con la forma en absoluto salía al doble
            obj.Shape = s
            return
        if getattr(obj, "Tipo", "genérica") == "genérica":
            s = Part.makeBox(250, 250, 250, App.Vector(-125, -125, -125))
        else:
            s = Part.makeSphere(20)
        s.Placement = obj.Placement
        obj.Shape = s


ITEM_TYPES = ("RedAire_Terminal", "RedAire_Source", "RedAire_ExtraLoss", "RedAire_FittingChoice")


# ----------------------------------------------------------------- Red
METHODS = ["friccion", "velocidad"]


class DuctNetwork(_Proxy):
    """Red de conductos: criterios (propiedades), cálculo en execute() y conductos 3D como forma."""
    TYPE = "RedAire_Network"

    def __init__(self, obj):
        super().__init__(obj)
        st = Settings()
        cfg = load_config(CONFIG_PATH)
        add = obj.addProperty
        add("App::PropertyLinkList", "Lineas", GROUP, "Líneas/polilíneas que forman el eje de la red")
        self.add_auto_props(obj)
        add("App::PropertyEnumeration", "TipoRed", GROUP,
            "Circuito: impulsión y expulsión (+); retorno, extracción y admisión (−)")
        obj.TipoRed = list(SYSTEM_VELOCITIES)
        add("App::PropertyFloat", "ClasePresion", GROUP, "Pa, clase de presión de construcción (SMACNA)").ClasePresion = st.pressure_class
        add("App::PropertyEnumeration", "ClaseEstanquidad", GROUP, "UNE-EN 1507 / 12237: A, B, C, D")
        obj.ClaseEstanquidad = ["A", "B", "C", "D"]
        obj.ClaseEstanquidad = "B"
        add("App::PropertyFloat", "SeparacionCuelgues", GROUP, "m, criterio propio. 0 = SMACNA C-10").SeparacionCuelgues = 0.0
        add("App::PropertyFloat", "LargoTubo", GROUP, "m, largo comercial del tubo helicoidal").LargoTubo = st.tube_length
        add("App::PropertyEnumeration", "Forma", GROUP, "Forma de conducto")
        obj.Forma = list(SHAPES)
        try:                         # Juancar: en garaje los conductos son rectangulares (también en fibra)
            from .ambientes import GARAJES, current
            amb = str(current(obj.Document) or "")
            if amb in GARAJES or amb.startswith("clima_"):
                obj.Forma = "rectangular"
        except Exception:
            pass
        add("App::PropertyEnumeration", "Metodo", GROUP, "friccion: pérdida constante + vmax; velocidad: solo vmax")
        obj.Metodo = METHODS
        add("App::PropertyFloat", "FriccionObjetivo", GROUP, "Pa/m").FriccionObjetivo = st.target_friction
        add("App::PropertyFloat", "VmaxTronco", GROUP, "m/s en tramos con varias salidas").VmaxTronco = st.vmax_main
        add("App::PropertyFloat", "VmaxRamal", GROUP, "m/s en ramales finales").VmaxRamal = st.vmax_branch
        add("App::PropertyFloat", "AlturaFija", GROUP, "mm (rect./oval). 0 = libre").AlturaFija = 0.0
        add("App::PropertyFloat", "RelacionMax", GROUP, "Relación de aspecto máxima").RelacionMax = st.max_aspect
        add_flex_props(obj)
        try:                                         # Juancar (oficinas): en climatización lo normal es el flexible
            from .ambientes import current
            if str(current(obj.Document) or "").startswith("clima_"):
                obj.FlexibleDifusores = True
            if str(current(obj.Document) or "") == "clima_gimnasio":
                obj.RegistroLejosRejilla = float(cfg["gimnasio"]["registro_rejilla_m"])
        except Exception:
            pass
        add("App::PropertyEnumeration", "Material", GROUP, "Material del conducto")
        obj.Material = sorted(cfg["materials"])
        obj.Material = st.material
        add("App::PropertyFloat", "Tolerancia", GROUP, "mm para unir extremos").Tolerancia = st.snap_tol
        add("App::PropertyBool", "Generar3D", GROUP, "Dibujar los conductos dimensionados").Generar3D = True
        add("App::PropertyEnumeration", "LibreriaAccesorios", GROUP,
            "smacna: SMACNA Duct Design 1990; generico: coeficientes de partida (VERIFICAR)")
        obj.LibreriaAccesorios = ["smacna", "generico"]
        add("App::PropertyEnumeration", "UnionTransversal", GROUP,
            "UNE 100716: vaina (0,024) / perfil integral 20 (0,120) / perfil integral 30 (0,170)")
        obj.UnionTransversal = ["vaina", "perfil20", "perfil30"]
        # resultados (solo lectura)
        add("App::PropertyString", "Estado", "Resultados", "Estado del cálculo")
        add("App::PropertyFloat", "CaudalTotal", "Resultados", "m3/h")
        add("App::PropertyFloat", "PresionCritica", "Resultados", "Pa del camino crítico (sin equipo)")
        add("App::PropertyFloat", "PresionVentilador", "Resultados", "Pa requeridos al ventilador")
        for p in ("Estado", "CaudalTotal", "PresionCritica", "PresionVentilador"):
            obj.setEditorMode(p, 1)

    @staticmethod
    def add_auto_props(obj):
        """Añade propiedades nuevas a ficheros antiguos: LineasAuto, Elementos, MedidasFijas,
        Planta, Circuito, y amplía TipoRed con admisión y expulsión."""
        if hasattr(obj, "TipoRed"):
            opts = list(obj.getEnumerationsOfProperty("TipoRed") or [])
            if opts != list(SYSTEM_VELOCITIES):
                cur = obj.TipoRed
                obj.TipoRed = list(SYSTEM_VELOCITIES)
                obj.TipoRed = cur if cur in SYSTEM_VELOCITIES else "impulsion"
        if not hasattr(obj, "Planta"):
            obj.addProperty("App::PropertyString", "Planta", GROUP,
                            "Planta o zona para el desglose de mediciones (p. ej. Sótano 1)")
            obj.addProperty("App::PropertyString", "Circuito", GROUP,
                            "Nombre del circuito (p. ej. UTA-01). Vacío = etiqueta de la red")
        if not hasattr(obj, "LineasAuto"):
            obj.addProperty("App::PropertyBool", "LineasAuto", GROUP,
                            "Usar todas las líneas rectas abiertas del documento como eje").LineasAuto = False
            obj.addProperty("App::PropertyLinkList", "Elementos", GROUP,
                            "Terminales y ventilador enlazados (para recalcular al cambiarlos)")
            obj.setEditorMode("Elementos", 2)
        if not hasattr(obj, "TipoConducto"):
            from ..core.insulation import DUCT_TYPES, MATERIALS
            obj.addProperty("App::PropertyEnumeration", "TipoConducto", GROUP,
                            "sin_aislar, aislado_exterior, doble_pared o aislado_interior")
            obj.TipoConducto = list(DUCT_TYPES)
            obj.addProperty("App::PropertyEnumeration", "MaterialAislamiento", GROUP,
                            "Aislante (λ y densidad representativos: VERIFICAR con la ficha)")
            obj.MaterialAislamiento = list(MATERIALS)
            obj.addProperty("App::PropertyFloat", "EspesorAislamiento", GROUP,
                            "mm. 0 = el mínimo del RITE IT 1.2.4.2.2 según ubicación y λ")
            obj.addProperty("App::PropertyEnumeration", "Ubicacion", GROUP,
                            "Conducto en el interior o en el exterior del edificio (RITE)")
            obj.Ubicacion = ["interior", "exterior"]
            obj.addProperty("App::PropertyBool", "AireTratado", GROUP,
                            "Aire calentado o enfriado: se comprueba el aislamiento RITE en impulsión (en garajes y "
                            "zonas comunes, ventilación con aire exterior sin tratar, sale desmarcado)")
            try:                                     # ventilación (garaje, zonas comunes): aire exterior sin tratar
                from .ambientes import current
                amb = current(obj.Document)
                obj.AireTratado = amb not in ("garaje", "asbuilt_garaje", "zonas_comunes")
                if str(amb or "").startswith("clima_"):  # Juancar: en climatización lo común es la fibra
                    obj.TipoConducto = "climaver"
            except Exception:
                obj.AireTratado = True
        if not hasattr(obj, "ParedDoble"):
            from ..core.insulation import DOUBLE_WALL, UNIONS
            obj.addProperty("App::PropertyEnumeration", "ParedDoble", GROUP,
                            "Pared doble: chapa interior-exterior (galva_galva, inox_galva, inox_inox)")
            obj.ParedDoble = list(DOUBLE_WALL)
            obj.addProperty("App::PropertyEnumeration", "UnionPreaislado", GROUP,
                            "Unión del conducto circular preaislado: manguitos o cierre rápido")
            obj.UnionPreaislado = list(UNIONS)
        if not hasattr(obj, "ProductoClimaver"):
            from ..core.climaver import PRODUCTS
            from ..core.insulation import DUCT_TYPES
            obj.addProperty("App::PropertyEnumeration", "ProductoClimaver", GROUP,
                            "Panel CLIMAVER (TipoConducto = climaver): neto, plus_r, a2_neto, a2_plus, apta, a2_apta, star")
            obj.ProductoClimaver = list(PRODUCTS)
            try:                                 # ficheros anteriores: la lista de tipos no tenía climaver
                cur = obj.TipoConducto
                obj.TipoConducto = list(DUCT_TYPES)
                obj.TipoConducto = cur
            except Exception:
                pass
        if not hasattr(obj, "CriterioNC"):
            from ..core.acoustic import LOCATIONS
            obj.addProperty("App::PropertyFloat", "CriterioNC", GROUP,
                            "Ruido admisible en la sala (NC/RC 25, 35, 45...). 0 = sin criterio acústico. "
                            "Limita la velocidad: tabla 3-1 de la guía ASHRAE de conductos").CriterioNC = 0.0
            obj.addProperty("App::PropertyEnumeration", "UbicacionConducto", GROUP,
                            "Dónde va el conducto, para el criterio acústico: patinillo (o falso techo de "
                            "placa), techo_registrable o visto")
            obj.UbicacionConducto = list(LOCATIONS)
            obj.UbicacionConducto = "techo_registrable"
        if not hasattr(obj, "MedicionAislamiento"):
            obj.addProperty("App::PropertyEnumeration", "MedicionAislamiento", GROUP,
                            "Aislamiento y CLIMAVER: une92315 (cara exterior, con piezas) o ejes (entre ejes, "
                            "sin piezas, como CYPE)")
            obj.MedicionAislamiento = ["une92315", "ejes"]
            obj.addProperty("App::PropertyFloat", "MermaPanel", GROUP,
                            "% de merma del panel CLIMAVER (va al rendimiento del recurso, no a la medición)").MermaPanel = 10.0
        if not hasattr(obj, "CargaAdicionalSoporte"):
            obj.addProperty("App::PropertyFloat", "CargaAdicionalSoporte", GROUP,
                            "kg por soporte que se suman al conducto (UNE-EN 12236 6: persona para limpieza, "
                            "componentes no colgados aparte, cargas exteriores). 0 = no se suma")
        if not hasattr(obj, "LargoPiezaRect"):
            obj.addProperty("App::PropertyFloat", "LargoPiezaRect", GROUP,
                            "m, largo de la pieza recta rectangular del taller. 0 = según la unión "
                            "(vaina 1,25 · perfil 20 1,36 · perfil 30 1,31; VERIFICAR con el taller)")
        if not hasattr(obj, "SistemaLineas"):
            obj.addProperty("App::PropertyString", "SistemaLineas", GROUP,
                            "Red automática: circuito de las líneas que toma (vacío = líneas sin circuito)")
        if not hasattr(obj, "ClasePresionAuto"):
            obj.addProperty("App::PropertyBool", "ClasePresionAuto", GROUP,
                            "Clase de presión de construcción según la presión máxima de la curva del ventilador "
                            "(SMACNA: la menor clase que la cubre). Desactívala para fijar ClasePresion a mano"
                            ).ClasePresionAuto = True
        if not hasattr(obj, "Origen"):
            obj.addProperty("App::PropertyString", "Origen", GROUP,
                            "Red automática con varios ventiladores del mismo circuito: nombre del ventilador "
                            "cuyas líneas (las unidas a él) toma esta red. Vacío = las del circuito")
            obj.setEditorMode("Origen", 1)
        if not hasattr(obj, "MedidasFijas"):
            obj.addProperty("App::PropertyStringList", "MedidasFijas", GROUP,
                            "Tramos con medida fijada: 'x,y,z;x,y,z=medida' (mm). Se editan en Tramos")

    # ---------------------------------------------------------- datos
    def settings(self, obj) -> Settings:
        """Traduce las propiedades del objeto a core.Settings."""
        return Settings(shape=obj.Forma, method=obj.Metodo, target_friction=obj.FriccionObjetivo,
                        vmax_main=obj.VmaxTronco, vmax_branch=obj.VmaxRamal,
                        fixed_height=obj.AlturaFija or None, max_aspect=obj.RelacionMax,
                        material=obj.Material, snap_tol=obj.Tolerancia,
                        flex_terminals=bool(getattr(obj, "FlexibleDifusores", False)),
                        flex_compression=float(getattr(obj, "CompresionFlexible", 4.0)),
                        access_panels=bool(getattr(obj, "RegistrosLimpieza", True)),
                        panel_clear_m=float(getattr(obj, "RegistroLejosRejilla", 0.0) or 0.0),
                        system=getattr(obj, "TipoRed", "impulsion"),
                        pressure_class=getattr(obj, "ClasePresion", 500.0),
                        hanger_spacing=getattr(obj, "SeparacionCuelgues", 0.0) or None,
                        tube_length=getattr(obj, "LargoTubo", 3.0) or 3.0,
                        leak_class=getattr(obj, "ClaseEstanquidad", "B") or "B",
                        floor=getattr(obj, "Planta", "") or "",
                        circuit_name=circuit_name(obj),
                        duct_type=getattr(obj, "TipoConducto", "sin_aislar") or "sin_aislar",
                        insulation_mm=float(getattr(obj, "EspesorAislamiento", 0.0) or 0.0),
                        insulation_material=getattr(obj, "MaterialAislamiento", "lana_mineral_manta")
                        or "lana_mineral_manta",
                        location=getattr(obj, "Ubicacion", "interior") or "interior",
                        treated_air=bool(getattr(obj, "AireTratado", True)),
                        double_wall=getattr(obj, "ParedDoble", "galva_galva") or "galva_galva",
                        union=getattr(obj, "UnionPreaislado", "manguitos") or "manguitos",
                        climaver=getattr(obj, "ProductoClimaver", "neto") or "neto",
                        climaver_elbow=getattr(obj, "CodoClimaver", "tres piezas") or "tres piezas",
                        guide=getattr(obj, "EjeGuia", "centro") or "centro",
                        ins_measure=getattr(obj, "MedicionAislamiento", "une92315") or "une92315",
                        nc=float(getattr(obj, "CriterioNC", 0.0) or 0.0),
                        duct_zone=getattr(obj, "UbicacionConducto", "techo_registrable") or "techo_registrable",
                        panel_waste_pct=float(getattr(obj, "MermaPanel", 10.0)))

    def onDocumentRestored(self, obj):
        """Al abrir un .FCStd: pone al día las propiedades de ficheros de versiones anteriores."""
        self.add_auto_props(obj)
        add_flex_props(obj)

    def build_network(self, obj):
        """Construye el core.Network desde el documento: ejes, rejillas, ventilador, pérdidas y medidas fijas.

        Si no hay ventilador lo pone en el único extremo libre sin rejilla; si hay varios, error claro.
        Devuelve (network, avisos).
        """
        self.add_auto_props(obj)
        warnings = []
        doc = obj.Document
        auto = bool(getattr(obj, "LineasAuto", False))
        line_objs = auto_lines(doc, obj) if auto else list(obj.Lineas)
        lines = []
        size_rules = []
        for o in line_objs:
            if not hasattr(o, "Shape"):
                continue
            rule = line_size_rule(o)
            for e in o.Shape.Edges:
                if "Line" not in type(e.Curve).__name__:
                    warnings.append(f"{o.Label}: arista curva ignorada (usa tramos rectos)")
                    continue
                a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
                lines.append(((a.x, a.y, a.z), (b.x, b.y, b.z)))
                if rule:
                    size_rules.append((lines[-1][0], lines[-1][1], rule))
        if not lines:
            raise NetworkError("No hay líneas de eje: dibuja la ruta con Línea o Polilínea (Draft)")

        items = [o for o in doc.Objects if proxy_type(o) in ITEM_TYPES]
        pts = [tuple(o.Placement.Base) for o in items if proxy_type(o) != "RedAire_FittingChoice"]  # pieza: en un nudo
        collar_locks, collar_pts = equipment_collars(obj, lines)   # cuello del equipo: la transformación sale sola
        try:                                         # sala-plenum: la red se corta en su muro
            from .fan_room_tool import plenum_split_points
            plen_pts = plenum_split_points(doc, lines)
        except Exception:
            plen_pts = []
        net = Network.from_lines(lines, self.settings(obj), split_points=pts + collar_pts + plen_pts)
        if collar_locks:
            net.lock_sizes(collar_locks)
        try:                                         # vigas y pilares dibujados: alto máximo bajo viga
            from .structure_tool import elements as _struct
            net.structure = _struct(doc)
        except Exception:
            net.structure = []
        try:                                         # altura libre de paso bajo los conductos (DB-SUA 2)
            from .floors import clear_table
            net.floors_clear = clear_table(doc)
        except Exception:
            net.floors_clear = []
        try:                                         # suelo en pendiente: solo aviso de altura libre
            from .slope_tool import slopes as _slopes
            net.slopes = _slopes(doc)
        except Exception:
            net.slopes = []
        if size_rules:                               # forma y cotas fijadas al dibujar (o en la línea)
            net.apply_line_sizes(size_rules)
        user_locks = get_locks(obj)                  # «Fijar medidas» del panel de resultados: manda
        if user_locks:
            net.lock_sizes(user_locks)

        sources = []
        for o in items:
            pt = tuple(o.Placement.Base)
            if net.find_node(pt, 500.0 if proxy_type(o) == "RedAire_FittingChoice" else None) is None:
                others = [n for n in doc.Objects if proxy_type(n) == "RedAire_Network" and n is not obj]
                if auto and not others:
                    warnings.append(f"{o.Label} no está sobre la ruta: se ignora")
                continue  # pertenece a otra red
            if proxy_type(o) == "RedAire_ExtraLoss":
                lng = float(getattr(o, "Longitud", 0) or 0)
                silv = getattr(o, "Silenciador", "no") or "no"
                sil_t = None
                if silv != "no":
                    dn = None if o.SilDiametro == "auto" else int(o.SilDiametro)
                    sil_t = (silv, dn, {"1·D": 1.0, "1,5·D": 1.5, "2·D": 2.0}.get(o.SilLongitud, 1.5))
                net.add_extra_loss(pt, o.Perdida, o.Descripcion or o.Label,
                                   getattr(o, "Tipo", "genérica") or "genérica", lng or None,
                                   getattr(o, "Metodo", "catálogo") or "catálogo",
                                   float(getattr(o, "Angulo", 0) or 0), int(getattr(o, "Lamas", 0) or 0) or None,
                                   sil_t)
            elif proxy_type(o) == "RedAire_FittingChoice":
                v = lambda p: float(getattr(o, p, 0) or 0) or None  # noqa: E731
                net.add_fitting_choice(pt, o.Pieza, v("RD"), int(getattr(o, "Gajos", 0) or 0) or None,
                                       v("AnguloTransicion"), v("K"), o.Descripcion or o.Label)
            elif proxy_type(o) == "RedAire_Terminal":
                tt = net.add_terminal(pt, o.Caudal, o.PerdidaPropia, o.Tipo, o.Label,
                                      getattr(o, "Modelo", "manual") or "manual",
                                      (getattr(o, "Medida", "") or "").strip() or None,
                                      getattr(o, "LwAMax", 35.0) or 35.0)
                tt.opening = (getattr(o, "Apertura", "") or "").strip()
                tt.face = (getattr(o, "Cara", "") or "").strip()     # rejilla en la chapa: abajo / lateral
            else:
                sources.append(o)
        if len(sources) > 1:
            warnings.append("Hay varios ventiladores en la red; se usa " + sources[0].Label)
        self._source_obj = sources[0] if sources else None
        if sources:
            s = sources[0]
            p = s.Placement.Base
            curve = list(zip(s.CurvaCaudal, s.CurvaPresion))
            net.set_source((p.x, p.y, p.z), s.Nombre or s.Label, curve, s.PerdidasInternas)
            if getattr(s, "TipoEquipo", "") == "fancoil":    # boca de impulsión → embocadura a máquina
                add_fancoil_props(s)
                net.settings.machine_mouth, net.settings.machine_mouth_src = fancoil_mouth(s)
                net.settings.source_kind = "fancoil"
            try:                                     # ventilador en una sala-plenum (core/plenum.py)
                from .fan_room_tool import plenum_of
                net.plenum = plenum_of(doc, net, (p.x, p.y, p.z))
                disc = fan_discharge(s)
                body = fan_body_segs(net, disc) if disc else set()
                if body:                             # la vertical sale de la descarga: el tramo por la caja no es conducto
                    net.fan_body = {"segs": body, "label": "caja del ventilador"}
                    if net.plenum:
                        net.plenum["segs"] = set(net.plenum["segs"]) - body
            except Exception as e:
                warnings.append(f"Sala-plenum: no se pudo comprobar ({e})")
        elif net.terminals:
            used = {t.node for t in net.terminals.values()}
            ends = net.free_ends(exclude=used)
            boca = _boca_recuperador(doc, net, ends)
            if boca:                                 # sale de una boca de recuperador: ya se sabe cuál es el equipo
                net.set_source(net.nodes[boca[0]].xyz, boca[1])
            elif len(ends) == 1:
                n = net.nodes[ends[0]]
                net.set_source(n.xyz, "Equipo (automático)")
                warnings.append(f"Equipo colocado en el único extremo libre ({n.x:.0f}, {n.y:.0f}, {n.z:.0f}) mm. "
                                "Para fijar curva o pérdidas internas usa 'Colocar ventilador'.")
            elif not ends:
                raise NetworkError("No queda ningún extremo libre para el equipo: "
                                   "colócalo con 'Colocar ventilador'")
            else:
                raise NetworkError(f"Hay {len(ends)} extremos sin rejilla: coloca el equipo con "
                                   "'Colocar ventilador' o pon rejillas en los que sobran")
        return net, warnings

    # ---------------------------------------------------------- clase de presión según el ventilador
    @staticmethod
    def fan_pressure_max(src, res):
        """(Pa, de dónde sale) presión estática máxima que puede dar el ventilador de la red; (None, '') sin datos."""
        if src is None:
            return None, ""
        fs = getattr(res, "fan_selection", None)
        if fs is not None and fs.model:
            from ..core import equipment as eq
            p = eq.fan_max_pressure(fs.family, fs.model, fs.setting)
            if p:
                return p, f"{fs.model} {fs.setting or ''}".strip()
        curve = [float(x) for x in (getattr(src, "CurvaPresion", None) or []) if x is not None]
        if curve and max(curve) > 0:
            return max(curve), "curva del ventilador"
        return None, ""

    def _auto_pressure_class(self, obj, net, cfg, res, src, warnings):
        """ClasePresionAuto: la clase SMACNA de construcción (espesores, estanquidad) es la menor que cubre la
        presión máxima de la curva del ventilador (presión de diseño de funcionamiento). Recalcula si cambia."""
        if not getattr(obj, "ClasePresionAuto", False):
            return res
        p_max, what = self.fan_pressure_max(src, res)
        if p_max is None:
            res.pressure_class_src = "fijada en la red (sin curva del ventilador)"
            return res
        cls = float(fab.class_for(p_max))
        if abs(cls - net.settings.pressure_class) > 0.5:
            fs = getattr(res, "fan_selection", None)
            net.settings.pressure_class = cls
            res = solve(net, cfg)
            res.warnings[:0] = warnings
            if fs is not None:
                res.fan_selection = fs
        res.pressure_class_src = (f"según el ventilador: presión máxima de su curva {p_max:.0f} Pa ({what}) → "
                                  f"clase SMACNA {cls:.0f} Pa")
        if abs(float(getattr(obj, "ClasePresion", 0) or 0) - cls) > 0.5:
            obj.ClasePresion = cls
        return res

    # ---------------------------------------------------------- recálculo
    def execute(self, obj):
        """Recalcula (FreeCAD lo llama al cambiar algo enlazado): resuelve, guarda resultados y dibuja 3D."""
        net = None
        try:
            net, warnings = self.build_network(obj)
            cfg = load_config(CONFIG_PATH)
            cfg["library"] = getattr(obj, "LibreriaAccesorios", None) or cfg.get("library", "smacna")
            if getattr(obj, "UnionTransversal", None):
                cfg["une100716"]["union"] = obj.UnionTransversal
            if getattr(obj, "CargaAdicionalSoporte", 0) and obj.CargaAdicionalSoporte > 0:
                cfg.setdefault("soportes", {})["carga_adicional_kg"] = float(obj.CargaAdicionalSoporte)
            if getattr(obj, "LargoPiezaRect", 0) and obj.LargoPiezaRect > 0:
                cfg["une100716"]["max_piece_length"] = float(obj.LargoPiezaRect)
            res = solve(net, cfg)
        except (NetworkError, ValueError) as e:
            if net is not None and not net.terminals:   # a medio dibujar (p. ej. arranques del recuperador)
                obj.Estado = ("PENDIENTE: aún sin rejillas. Sigue el conducto desde su punta y pon las rejillas "
                              "(Colocar y conectar)")
            else:
                obj.Estado = f"ERROR: {e}"
            RESULTS.pop(obj.Name, None)
            obj.Shape = Part.Shape()
            return
        res.warnings[:0] = warnings
        src = getattr(self, "_source_obj", None)
        if src is not None and getattr(src, "Catalogo", "ninguno") != "ninguno":
            from ..core import equipment as eq
            res.fan_selection = eq.check_fan(src.Catalogo, src.ModeloVentilador, src.Ajuste,
                                             res.q_total / parallel(src), res.fan_dp_required, src.TemperaturaHumos)
        res = self._auto_pressure_class(obj, net, cfg, res, src, warnings)
        res.fan_sound = fan_sound_of(src, res)
        fs_ = getattr(res, "fan_selection", None)
        if src is not None and fs_ is not None and fs_.model:   # accesorios: avisos (boca libre, ΔP sin dato)
            try:
                from ..core import equipment as eq
                from ..core import fan_accessories as fa
                from ..core.model import POSITIVE_SYSTEMS
                positive = net.settings.system in POSITIVE_SYSTEMS
                from ..core import fan_geom as fg
                data = ((eq.families().get(src.Catalogo) or {}).get("models") or {}).get(fs_.model)
                box_ = fg.fan_box(src.Catalogo, fs_.model, data)
                sg0 = next((x for x in res.segments.values() if x.n_from == net.source.node), None)
                accs0 = fa.accessories(src.Catalogo, fs_.model, data)
                flags = {k: bool(getattr(src, k, v)) for k, v in fa.initial_flags(accs0, positive).items()}
                flags["AccTransicion"] = bool(getattr(src, "AccTransicion", False))
                _, chosen = fa.fan_set(src.Catalogo, fs_.model, data, positive, flags, box_,
                                       sg0.section if sg0 is not None else None, getattr(src, "BocaLibre", "libre"))
                res.warnings += [f"{src.Nombre or src.Label}: {w}" for w in fa.problems(chosen, positive)]
                extra = fa.accessory_dp(chosen, positive, res.q_total / parallel(src))
                if extra and res.fan_dp_required is not None:   # persiana PER-CR: su ΔP de catálogo se suma a la que pide la red
                    add = sum(dp for _c, dp, _n in extra)
                    res.fan_dp_required += add
                    res.fan_selection = eq.check_fan(src.Catalogo, src.ModeloVentilador, src.Ajuste,
                                                     res.q_total / parallel(src), res.fan_dp_required, src.TemperaturaHumos)
                    res.fan_sound = fan_sound_of(src, res)
                    res.warnings += [f"{src.Nombre or src.Label}: {c}: ΔP {dp:.0f} Pa sumada a la presión del "
                                     f"ventilador ({n})" for c, dp, n in extra]
            except Exception:
                pass
        if src is not None and getattr(res, "fan_selection", None) is not None and parallel(src) > 1:
            res.fan_selection.qty = float(parallel(src))     # n ventiladores iguales en paralelo (BC3: n ud)
        if src is not None and float(getattr(src, "PotenciaAbsorbida", 0) or 0) > 0:
            res.fan_power_w = float(src.PotenciaAbsorbida)
        if src is not None and getattr(src, "TipoEquipo", "") == "fancoil":
            from ..core import equipment as eq
            add_fancoil_props(src)
            model = getattr(src, "CatalogoFancoil", "manual")
            if model != "manual":
                speeds = eq.fancoil_speeds(model)
                cat = eq.fancoil_catalogs()[model]
                src.ModeloFancoil = f"{cat['fabricante']} {cat.get('codigo', model)}"
            else:
                qs, ps = list(src.CaudalesFancoil), list(src.PresionesFancoil)
                speeds = [(FANCOIL_SPEEDS[i], qs[i] if i < len(qs) else 0, ps[i] if i < len(ps) else 0)
                          for i in range(len(FANCOIL_SPEEDS))]
            res.fancoil = eq.check_fancoil(res.q_total, res.fan_dp_required, speeds, src.VelocidadFancoil)
            if model != "manual" and res.fancoil.q_nom:
                res.fancoil.water = eq.fancoil_water(model, res.fancoil.speed)
                res.fancoil.text += f" — {model}: {res.fancoil.water}"
            if model != "manual":                     # frío real al caudal de la red (tablas del fabricante)
                res.fancoil.cooling = eq.fancoil_cooling(model, res.q_total, src.AireFancoil, src.AguaFriaFancoil)
                if res.fancoil.cooling:
                    res.fancoil.text += " — " + eq.cooling_text(res.fancoil.cooling)
                    if res.fancoil.cooling["nota"]:
                        res.warnings.append(f"{src.Nombre or src.Label}: frío, {res.fancoil.cooling['nota']}")
                res.fancoil.heating = eq.fancoil_heating(model, res.q_total, src.AireCalorFancoil,
                                                         src.AguaCalienteFancoil)
                if res.fancoil.heating:
                    res.fancoil.text += " — " + eq.heating_text(res.fancoil.heating)
            if res.fancoil.ok is not True:
                res.warnings.append(f"{src.Nombre or src.Label}: {res.fancoil.text}")
        RESULTS[obj.Name] = (net, res)
        if src is not None and getattr(src, "TipoEquipo", "") != "fancoil":
            fan_body(src)
            try:
                obj.purgeTouched()
            except Exception:
                pass
        elif src is not None:
            fancoil_body(src)
        obj.Estado = res.status
        obj.CaudalTotal = res.q_total
        obj.PresionCritica = res.dp_critical or 0.0
        obj.PresionVentilador = res.fan_dp_required or 0.0
        if obj.Generar3D:
            from ..core.geom3d import plan
            pl = plan(net, res, cfg)
            pairs = element_solids(net, res, cfg, pl)
            obj.Shape = Part.makeCompound([sh for _, sh in pairs]) if pairs else Part.Shape()
            paint(obj, net, pairs, pl, cfg, res)
        else:
            obj.Shape = Part.Shape()


def face_colors(net, pairs, pl, cfg=None, res=None):
    """Color de cada cara del compuesto de la red, en el orden de element_solids."""
    from ..core.colors import element_category, palette
    pal = palette(cfg)
    colors = []
    for key, sh in pairs:
        cat = element_category(key, net, res)
        if key[0] == "fit" and pl.fittings[key[1]].kind == "compuerta":
            cat = "compuerta"
        elif key[0] == "fit" and pl.fittings[key[1]].subtype == "flexible":
            cat = "flexible"                       # curva hecha con el propio flexible
        colors += [pal[cat]] * len(sh.Faces)
    return colors


FACE_MAP: dict = {}     # nombre de la red → [(clave, 1.ª cara, n.º de caras, color por tipo, rótulo, info)]
STYLE_PARAM = "Estilo3D"


def _part_label(key, pl, res):
    """Rótulo e info de un elemento del compuesto de la red, para el organizador."""
    k = key[0]
    if k == "seg":
        s = getattr(res, "segments", {}).get(key[1]) if res is not None else None
        info = ""
        if s is not None and getattr(s, "section", None) is not None:
            info = f"{s.section.label()} · {s.q:.0f} m³/h · {s.v:.1f} m/s"
        return f"Tramo {key[1]}", info
    if k == "fit":
        f = pl.fittings[key[1]]
        return (getattr(f, "name", "") or f.kind).capitalize(), f.kind
    if k == "reg":
        return "Registro de limpieza", "UNE-EN 12097"
    if k == "tapa":
        return f"Tapa {key[1]}", "extremo cerrado"
    if k == "ins":
        return f"Aislamiento {key[1] if len(key) > 1 else ''}".strip(), ""
    if k == "term":
        return f"Terminal {key[1]}", ""
    return " ".join(str(x) for x in key), ""


def record_faces(obj, net, pairs, pl, cfg=None, res=None):
    """Guarda qué caras del compuesto son de cada elemento (organizador y estilos)."""
    from ..core.colors import element_category, palette
    pal = palette(cfg)
    out, start = [], 1
    for key, sh in pairs:
        cat = element_category(key, net, res)
        if key[0] == "fit" and pl.fittings[key[1]].kind == "compuerta":
            cat = "compuerta"
        elif key[0] == "fit" and pl.fittings[key[1]].subtype == "flexible":
            cat = "flexible"
        n = len(sh.Faces)
        label, info = _part_label(key, pl, res)
        out.append((key, start, n, pal[cat], label, info))
        start += n
    FACE_MAP[obj.Name] = out
    return out


def current_style() -> str:
    try:
        return App.ParamGet(PARAMS_RA).GetString(STYLE_PARAM, "tipo") or "tipo"
    except Exception:
        return "tipo"


def apply_style(obj, style: str = None) -> bool:
    """Pinta la red con el estilo (tipo, circuito, velocidad, estado) sin recalcular."""
    from ..core.organizer import element_color
    entry = FACE_MAP.get(obj.Name)
    if not App.GuiUp or not entry:
        return False
    style = style or current_style()
    circuit = SYSTEM_LINE_COLORS.get(getattr(obj, "TipoRed", ""), (0.6, 0.6, 0.6))
    res = (RESULTS.get(obj.Name) or (None, None))[1]
    cols = []
    for key, _, n, base, _, _ in entry:
        cols += [element_color(style, key, base, circuit, getattr(obj, "Estado", ""), res)] * n
    try:
        if len(cols) == len(obj.Shape.Faces):
            obj.ViewObject.DiffuseColor = [c + (0.0,) for c in cols]
            return True
    except Exception:
        pass
    return False


def paint(obj, net, pairs, pl, cfg=None, res=None):
    """Colores de la red con el estilo elegido (por defecto, por tipo de elemento)."""
    if not pairs:
        return
    try:
        record_faces(obj, net, pairs, pl, cfg, res)
    except Exception:
        return
    if App.GuiUp:
        apply_style(obj)


def build_ducts(net, res, cfg=None):
    """Compuesto 3D de la red: tramos recortados, codos y reducciones (plan de core/geom3d.py).

    Cada pieza que falle (geometría degenerada) se avisa en la consola y no impide el resto.
    """
    solids = [s for _, s in element_solids(net, res, cfg)]
    return Part.makeCompound(solids) if solids else Part.Shape()


def element_solids(net, res, cfg=None, pl=None):
    """Sólidos de cada elemento: [(('seg', id) | ('fit', índice del plan), sólido)]."""
    from ..core.geom3d import plan
    pl = pl or plan(net, res, cfg or load_config(CONFIG_PATH))
    out = []
    for sg in pl.segments.values():
        if sg.length < 1.0:
            continue
        try:
            sec = sg.section
            st_ = getattr(res, "settings", None)
            if st_ is not None and getattr(st_, "duct_type", "") == "climaver" and sec.shape == "rectangular":
                from ..core.climaver import product
                from ..core.insulation import enlarged_section
                sec = enlarged_section(sec, product(st_.climaver)["e"])     # panel: medida exterior
            solid = duct_solid(App.Vector(*sg.start), App.Vector(*sg.end), sec, sg.frame)
            rs = res.segments.get(sg.seg)
            if rs is not None and getattr(rs, "material", "") == "flexible" and sec.shape == "circular":
                solid = flex_solid(solid, App.Vector(*sg.start), App.Vector(*sg.end), sec.a)
            out.append((("seg", sg.seg), solid))
        except Exception as e:  # geometría degenerada: no impide el cálculo
            App.Console.PrintWarning(f"RedAire: no se pudo dibujar {sg.seg}: {e}\n")
    # aislamiento de los tramos rectos (el de las piezas, más abajo con fitting_insulation)
    st = getattr(res, "settings", None) or getattr(net, "settings", None)
    if st is not None and getattr(st, "duct_type", "sin_aislar") not in ("sin_aislar", "climaver"):
        from ..core.insulation import shell_sections
        for sg in pl.segments.values():
            s = res.segments.get(sg.seg)
            if sg.length < 1.0 or s is None or not s.insulation_mm:
                continue
            sh = shell_sections(sg.section, s.insulation_mm, st.duct_type)
            if sh is None:
                continue
            try:
                a, b = App.Vector(*sg.start), App.Vector(*sg.end)
                out.append((("ins", sg.seg), duct_solid(a, b, sh[0], sg.frame).cut(duct_solid(a, b, sh[1], sg.frame))))
            except Exception as e:
                App.Console.PrintWarning(f"RedAire: no se pudo dibujar el aislamiento de {sg.seg}: {e}\n")
    if st is not None and getattr(st, "duct_type", "sin_aislar") not in ("sin_aislar", "climaver"):
        out += fitting_insulation(pl, res, st)
    cv_e = None
    if st is not None and getattr(st, "duct_type", "") == "climaver":
        from ..core.climaver import product
        cv_e = product(st.climaver)["e"]                     # piezas de panel: medida exterior, como los tramos
    for i, f in enumerate(pl.fittings):
        if cv_e:
            f = climaver_outer(f, cv_e)
        try:
            if f.kind == "codo":
                out.append((("fit", i), elbow_solid(f)))
            elif f.kind == "derivacion":
                sol = fitting_solid(f)
                if sol is not None:
                    out.append((("fit", i), sol))
            elif f.kind == "compuerta":
                out.append((("fit", i), damper_solid(f)))
            elif f.kind in ("reduccion", "embocadura"):
                out.append((("fit", i), fitting_solid(f)))
        except Exception as e:
            App.Console.PrintWarning(f"RedAire: no se pudo dibujar {f.kind} en {f.node}: {e}\n")
    from ..core.measure_une import capped_ends
    for sid, node in capped_ends(net, res):          # tapa del extremo cerrado (UNE 100716 3.14 / 100717 4.15)
        sg = pl.segments.get(sid)
        if sg is None or sg.length < 1.0:
            continue
        try:
            a, b = App.Vector(*sg.start), App.Vector(*sg.end)
            u = b - a
            u.normalize()
            face = _placed(section_face(sg.section), (b.x, b.y, b.z), sg.frame)
            out.append((("tapa", sid), face.extrude(u * TAPA_MM)))
        except Exception as e:
            App.Console.PrintWarning(f"RedAire: no se pudo dibujar la tapa de {sid}: {e}\n")
    from ..core.geom3d import panels
    ins_on = st is not None and getattr(st, "duct_type", "sin_aislar") not in ("sin_aislar", "climaver")
    for pg in panels(net, res, pl, ins_on):
        try:
            out.append((("reg", pg.rid), panel_solid(pg)))
        except Exception as e:
            App.Console.PrintWarning(f"RedAire: no se pudo dibujar el registro {pg.rid}: {e}\n")
    from ..core.termgeo import plan_terminals
    tgs = plan_terminals(net, res, pl)
    hidden = {sid for tg in tgs for sid in tg.hide}
    if hidden:                                   # cuellos dentro de la rejilla de conducto circular
        out = [(k, sh) for k, sh in out if not (k[0] in ("seg", "ins") and k[1] in hidden)]
    for tg in tgs:
        try:
            parts = [prim_solid(p) for p in tg.prims]
            if parts:
                out.append((("term", tg.tid), Part.makeCompound(parts)))
            if tg.note:
                App.Console.PrintMessage(f"RedAire 3D terminal {tg.tid}: {tg.note}\n")
        except Exception as e:
            App.Console.PrintWarning(f"RedAire: no se pudo dibujar el terminal {tg.tid}: {e}\n")
    for n in pl.notes:
        App.Console.PrintMessage(f"RedAire 3D: {n}\n")
    plen = {sid for sid, sr in res.segments.items() if getattr(sr, "plenum", "")}
    if plen:                                     # sala-plenum: dentro de la sala no hay conducto (core/plenum.py)
        walls = {res.segments[s_].n_to for s_ in plen}
        inner = {res.segments[s_].n_from for s_ in plen} | {res.segments[s_].n_to for s_ in plen}
        inner -= {n_ for n_ in walls if any(sr.n_from == n_ and sid not in plen for sid, sr in res.segments.items())}
        fit_in = {i for i, f in enumerate(pl.fittings) if f.node in inner}
        fit_ins = {f"fit{i}" for i in fit_in}
        out = [(k, sh) for k, sh in out if not ((k[0] in ("seg", "ins") and (k[1] in plen or k[1] in fit_ins))
                                               or (k[0] == "fit" and k[1] in fit_in))]
    return out


GUIDES = ("centro", "arriba", "abajo")   # eje guía del trazado (core.model.Settings.guide)
TAPA_MM = 2.0            # dibujo: grueso de la tapa del extremo (representativo)
PANEL_MM = 15.0          # dibujo: grueso del marco del registro (representativo)


def panel_solid(pg):
    """Registro: placa A x B (A según el eje) de PANEL_MM hacia fuera de la cara del conducto."""
    u, v, n = App.Vector(*pg.u), App.Vector(*pg.v), App.Vector(*pg.normal)
    c = App.Vector(*pg.center)
    p0 = c - u * (pg.a / 2) - v * (pg.b / 2)
    pts = [p0, p0 + u * pg.a, p0 + u * pg.a + v * pg.b, p0 + v * pg.b, p0]
    return Part.Face(Part.makePolygon(pts)).extrude(n * PANEL_MM)


FLEX_PITCH_MM = 60.0     # dibujo: paso de los anillos del flexible (representativo)


def flex_solid(tube, a, b, d):
    """Flexible: el tubo y anillos de su espiral cada FLEX_PITCH_MM (solo dibujo, compuesto sin fusionar)."""
    L = (b - a).Length
    if L < 2 * FLEX_PITCH_MM:
        return tube
    u = (b - a).normalize()
    rings = []
    n = int(L // FLEX_PITCH_MM)
    for k in range(1, n):
        c = a + u * (k * L / n)
        rings.append(Part.makeTorus(d / 2, min(6.0, d * 0.03), c, u))
    return Part.makeCompound([tube] + rings)


def fitting_solid(f):
    """Sólido de una pieza del plan 3D (codo, reducción o cuerpo de te); None si no aplica."""
    if f.kind == "codo":
        return elbow_solid(f)
    if f.kind == "derivacion":
        # cuerpo recto del tronco (si tiene largo) y el codo de 90° de cada ramal (bifurcación, UNE 100716 3.9)
        a, b = App.Vector(*f.start), App.Vector(*f.end)
        parts = [duct_solid(a, b, f.section_in, f.frame_in)] if (b - a).Length >= 1.0 else []
        for e in getattr(f, "branch_elbows", []) or []:
            try:
                parts.append(zapato_solid(e) if e.kind == "zapato" else elbow_solid(e))
            except Exception as ex:
                App.Console.PrintWarning(f"RedAire: no se pudo dibujar el codo del ramal en {f.node}: {ex}\n")
        if not parts:
            return None
        if len(parts) == 1:
            return parts[0]
        try:
            sol = parts[0].fuse(parts[1:]).removeSplitter()
            if sol.isValid():
                return sol
        except Exception:
            pass
        return Part.makeCompound(parts)
    if f.kind == "reduccion" and _is_pantalon(f):
        return pantalon_solid(f)
    if f.kind in ("reduccion", "embocadura"):
        w0 = _placed(section_face(f.section_in), f.start, f.frame_in).OuterWire
        w1 = _placed(section_face(f.section_out), f.end, f.frame_out).OuterWire
        return Part.makeLoft([w0, w1], True)
    return None


def zapato_solid(f):
    """Zapato CLIMAVER (manual 2.4.4): prisma de alto el del ramal cuya planta, en el plano principal-ramal, es un
    trapecio: la cara de aguas abajo a 90° y la de aguas arriba a 45°, con la base en la pared del principal
    (ancho del ramal + largo del zapato). Entra 2 mm en el principal para que se fundan en un sólido."""
    from ..core.geom3d import _extent
    d = App.Vector(*f.frame_in[2])
    u = App.Vector(*f.axis)
    n = u.cross(d)
    n.normalize()
    wb = 2 * _extent(f.frame_in, f.section_in, tuple(u))
    hb = 2 * _extent(f.frame_in, f.section_in, tuple(n))
    lz = f.radius
    base = App.Vector(*f.start)
    pts = [base - d * 2 + u * (wb / 2), base + d * lz + u * (wb / 2), base + d * lz - u * (wb / 2),
           base - u * (wb / 2 + lz), base - d * 2 - u * (wb / 2 + lz)]
    pts = [p - n * (hb / 2) for p in pts]
    face = Part.Face(Part.makePolygon(pts + [pts[0]]))
    shoe = face.extrude(n * hb)
    if f.subtype == "corona" and f.section_out is not None:      # tapa del zapato con el manguito corona Ø (3.3)
        from ..core.climaver import CORONA_LARGO_MM
        r = f.section_out.a / 2
        collar = Part.makeCylinder(r, CORONA_LARGO_MM + 2.0, base + d * (lz - 2.0), d)
        try:
            sol = shoe.fuse(collar).removeSplitter()
            if sol.isValid():
                return sol
        except Exception:
            pass
        return Part.makeCompound([shoe, collar])
    return shoe


def fitting_insulation(pl, res, st):
    """Capa de aislamiento de codos, reducciones y cuerpos de te: la misma pieza con la sección
    aislada menos la pieza (exterior y pared doble) o la pieza menos la sección libre (interior)."""
    import copy
    from ..core.insulation import shell_sections
    e = float(getattr(st, "insulation_mm", 0.0) or 0.0)
    if e <= 0:
        e = max((s.insulation_mm or 0.0 for s in res.segments.values()), default=0.0)
    out = []
    if e <= 0:
        return out
    for i, f in enumerate(pl.fittings):
        if f.kind not in ("codo", "reduccion", "derivacion", "embocadura"):
            continue
        try:
            si = shell_sections(f.section_in, e, st.duct_type)
            so = shell_sections(f.section_out or f.section_in, e, st.duct_type)
            if si is None or so is None:
                continue
            big, small = copy.copy(f), copy.copy(f)
            big.section_in, big.section_out = si[0], so[0]
            small.section_in, small.section_out = si[1], so[1]
            a, b = fitting_solid(big), fitting_solid(small)
            if a is not None and b is not None:
                out.append((("ins", f"fit{i}"), a.cut(b)))
        except Exception as ex:
            App.Console.PrintWarning(f"RedAire: no se pudo dibujar el aislamiento de {f.kind} en {f.node}: {ex}\n")
    return out


def elbow_solid(f):
    """Codo por revolución; si el radio no llega a 0,55 del lado (no cabe entre nudos) o la
    revolución falla, codo a inglete: dos tramos rectos que se cortan en el vértice."""
    from ..core.geom3d import elbow_end, transport
    # lado de la sección en el plano del codo (hacia el centro de curvatura)
    c = [f.center[i] - f.start[i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in c)) or 1.0
    c = [v / n for v in c]
    x, y = f.frame_in[0], f.frame_in[1]
    a = f.section_in.a
    b = f.section_in.b if f.section_in.shape != "circular" else a
    side = abs(sum(x[i] * c[i] for i in range(3))) * a + abs(sum(y[i] * c[i] for i in range(3))) * b
    if f.subtype == "tres piezas":
        return three_piece_elbow(f, side)
    if f.subtype == "reducción" and f.section_out is not None and f.section_out != f.section_in:
        try:
            return reducing_elbow(f)
        except Exception as ex:
            App.Console.PrintWarning(f"RedAire: codo reducción en {f.node} sin dibujar entero: {ex}\n")
    if f.subtype == "tacón":
        return heel_elbow(f, side)
    if f.radius >= 0.5 * side + 1.0:
        try:
            face = _placed(section_face(f.section_in), f.start, f.frame_in)
            sol = face.revolve(App.Vector(*f.center), App.Vector(*f.axis), f.angle_deg)
            if sol.isValid() and sol.Volume > 0:
                return sol
        except Exception:
            pass
    App.Console.PrintMessage(f"RedAire 3D: codo en {f.node} dibujado a inglete (no cabe el radio)\n")
    half = math.radians(f.angle_deg) / 2
    t = f.radius * math.tan(half)
    z = App.Vector(*f.frame_in[2])
    a = App.Vector(*f.start)
    vtx = a + z * t
    b = App.Vector(*elbow_end(f))
    u_out = b - vtx
    pieces = []
    ext = side / 2 * math.tan(half)            # alarga cada brazo para cerrar la esquina
    if (vtx - a).Length + ext > 1e-6:
        pieces.append(duct_solid(a, vtx + z * ext, f.section_in, f.frame_in))
    if u_out.Length > 1e-6:
        u = App.Vector(u_out)
        u.normalize()
        fr = transport(f.frame_in, (u.x, u.y, u.z))
        pieces.append(duct_solid(vtx - u * ext, b, f.section_in, fr))
    return Part.makeCompound(pieces)


REDUCING_ELBOW_STEPS = 8   # dibujo: secciones intermedias del codo reducción


def reducing_elbow(f):
    """Codo reducción de la UNE 100716 (3.5, fig. 4): una pieza curva cuya sección pasa de la de entrada a la de
    salida a lo largo del codo (loft de secciones rectangulares giradas alrededor del eje de curvatura)."""
    import dataclasses
    c = App.Vector(*f.center)
    ax = App.Vector(*f.axis)
    s0 = App.Vector(*f.start)
    x0, y0, z0 = (App.Vector(*v) for v in f.frame_in)
    rot_end = App.Rotation(ax, f.angle_deg)
    # qué lado de la salida corresponde al lado A de la entrada (los ejes de salida pueden ir cambiados)
    a_out, b_out = f.section_out.a, f.section_out.b
    if f.frame_out is not None and abs(rot_end.multVec(x0).dot(App.Vector(*f.frame_out[0]))) < 0.5:
        a_out, b_out = b_out, a_out
    wires = []
    for k in range(REDUCING_ELBOW_STEPS + 1):
        t = k / REDUCING_ELBOW_STEPS
        rot = App.Rotation(ax, f.angle_deg * t)
        p = c + rot.multVec(s0 - c)
        fr = tuple((v.x, v.y, v.z) for v in (rot.multVec(x0), rot.multVec(y0), rot.multVec(z0)))
        sec = dataclasses.replace(f.section_in, a=f.section_in.a + (a_out - f.section_in.a) * t,
                                  b=f.section_in.b + (b_out - f.section_in.b) * t)
        wires.append(_placed(section_face(sec), (p.x, p.y, p.z), fr).OuterWire)
    return Part.makeLoft(wires, True)


def pantalon_solid(f):
    """Pantalón de la UNE 100716 (3.12, fig. 11): cada parte de la boca común pasa a su pierna (un loft por
    pierna, fusionados), con la separación entre piernas abierta como en la figura."""
    import dataclasses
    si, so = f.section_in, f.section_out
    common_in = getattr(si, "n", 1) <= 1
    common, legs = (si, so) if common_in else (so, si)
    n = legs.n
    one, env = legs.single(), legs.envelope()
    lap = 2.0                                      # mm: las partes de la boca común se solapan para fundirse
    parts = []
    for i in range(n):
        x0 = -common.a / 2 + i * common.a / n - (lap if i > 0 else 0.0)
        x1 = -common.a / 2 + (i + 1) * common.a / n + (lap if i < n - 1 else 0.0)
        dx_l = -env.a / 2 + one.a / 2 + i * (env.a - one.a) / (n - 1)
        fc = section_face(dataclasses.replace(common, a=x1 - x0))
        fc.translate(App.Vector((x0 + x1) / 2, 0, 0))
        fl = section_face(one)
        fl.translate(App.Vector(dx_l, 0, 0))
        w_c = _placed(fc, f.start if common_in else f.end, f.frame_in if common_in else f.frame_out).OuterWire
        w_l = _placed(fl, f.end if common_in else f.start, f.frame_out if common_in else f.frame_in).OuterWire
        parts.append(Part.makeLoft([w_c, w_l] if common_in else [w_l, w_c], True))
    try:
        sol = parts[0].fuse(parts[1:]).removeSplitter()
        if sol.isValid():
            return sol
    except Exception:
        pass
    return Part.makeCompound(parts)


def _is_pantalon(f) -> bool:
    return f.section_out is not None and (getattr(f.section_in, "n", 1) > 1) != (getattr(f.section_out, "n", 1) > 1)


def heel_elbow(f, side):
    """Codo que no cabe con radio. En chapa, el codo recto de la UNE 100716 (3.4, fig. 3): garganta y talón en
    escuadra. En CLIMAVER, codo de tacón: talón achaflanado (chaflán de lado mitad del ancho, dibujo).
    Prisma del polígono en el plano del codo: arranque, garganta, salida y la esquina (o el chaflán)."""
    from ..core.geom3d import elbow_end
    half = math.radians(f.angle_deg) / 2
    t = f.radius * math.tan(half)
    s0, s3 = App.Vector(*f.start), App.Vector(*elbow_end(f))
    z_in = App.Vector(*f.frame_in[2])
    n = App.Vector(*f.center) - s0                  # hacia el interior del codo
    n.normalize()
    vtx = s0 + z_in * t
    d = s3 - vtx
    d.normalize()
    th = math.radians(f.angle_deg)
    n_out = n * math.cos(th) - z_in * math.sin(th)   # interior en la salida (perpendicular a d)
    w = side / 2
    po = s0 - n * w + z_in * (2 * t)                 # talón: esquina exterior (Po en la línea exterior)
    if getattr(f, "climaver", False):
        c = min(w, t)
        pts = [s0 - n * w, po - z_in * c, po + d * c, s3 - n_out * w, s0 + n * w]
    else:
        pts = [s0 - n * w, po, s3 - n_out * w, s0 + n * w]
    ax = App.Vector(*f.axis)
    ax.normalize()
    a = f.section_in.a
    b = f.section_in.b
    x, y = App.Vector(*f.frame_in[0]), App.Vector(*f.frame_in[1])
    h = abs(x.dot(ax)) * a + abs(y.dot(ax)) * b       # lado perpendicular al plano del codo
    base = [p - ax * (h / 2) for p in pts]
    face = Part.Face(Part.makePolygon(base + [base[0]]))
    return face.extrude(ax * h)


def climaver_outer(f, e):
    """Copia de la pieza con sus secciones rectangulares a medida exterior del panel CLIMAVER."""
    import dataclasses
    from ..core.insulation import enlarged_section
    big = lambda sec: enlarged_section(sec, e) if sec is not None and sec.shape == "rectangular" else sec
    return dataclasses.replace(f, section_in=big(f.section_in), section_out=big(f.section_out),
                               branch_elbows=[climaver_outer(x, e) for x in getattr(f, "branch_elbows", []) or []])


def three_piece_elbow(f, side):
    """Codo CLIMAVER de tres piezas (manual CLIMAVER 2026, anexo III p. 101): dos ingletes de la mitad
    del ángulo y una pieza central según la bisectriz; cada pieza es un sólido reglado entre las secciones
    cortadas por los planos de inglete. El primer y el último trozo alargan los brazos hasta el inglete."""
    from ..core.geom3d import elbow_end, transport
    if f.section_in.shape != "rectangular":
        return elbow_solid_mitre(f, side)
    half = math.radians(f.angle_deg) / 2
    t = f.radius * math.tan(half)
    g = side / 2 * math.tan(half / 2) + 10.0          # el inglete no corta el final del brazo
    if t <= g + 1.0:
        return elbow_solid_mitre(f, side)
    p0, p3 = App.Vector(*f.start), App.Vector(*elbow_end(f))
    z_in = App.Vector(*f.frame_in[2])
    vtx = p0 + z_in * t
    z_out = p3 - vtx
    z_out.normalize()
    u = z_in + z_out
    u.normalize()
    j1, j2 = p0 + z_in * g, p3 - z_out * g
    n1, n2 = z_in + u, u + z_out
    n1.normalize()
    n2.normalize()
    fr_u = transport(f.frame_in, (u.x, u.y, u.z))
    fr_o = transport(f.frame_in, (z_out.x, z_out.y, z_out.z))
    a, b = f.section_in.a, f.section_in.b

    def cut(P, d, fr, n):
        x, y = App.Vector(*fr[0]), App.Vector(*fr[1])
        pts = []
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            o = x * (sx * a / 2) + y * (sy * b / 2)
            pts.append(P + o + d * (-(o.dot(n)) / d.dot(n)))
        return Part.makePolygon(pts + [pts[0]])

    pieces = [Part.makeLoft([cut(p0, z_in, f.frame_in, z_in), cut(j1, z_in, f.frame_in, n1)], True, True),
              Part.makeLoft([cut(j1, u, fr_u, n1), cut(j2, u, fr_u, n2)], True, True),
              Part.makeLoft([cut(j2, z_out, fr_o, n2), cut(p3, z_out, fr_o, z_out)], True, True)]
    mid = (j2 - j1).Length
    if mid < 150.0:
        App.Console.PrintMessage(f"RedAire 3D: codo de tres piezas en {f.node} con pieza central de "
                                 f"{mid:.0f} mm (< 150 mm, manual CLIMAVER anexo III p. 101)\n")
    return Part.makeCompound(pieces)


def elbow_solid_mitre(f, side):
    """Respaldo: el codo normal (revolución o inglete)."""
    import dataclasses
    return elbow_solid(dataclasses.replace(f, subtype=""))


DAMPER_FLANGE = 30.0   # mm, REPRESENTATIVO: vuelo del marco/brida de la compuerta sobre el conducto
DAMPER_FLANGE_T = 10.0  # mm, REPRESENTATIVO: grueso de cada brida


def damper_solid(f):
    """Compuerta en línea: cuerpo con la sección del conducto, bridas en los extremos y eje de lama."""
    a, b = App.Vector(*f.start), App.Vector(*f.end)
    d = b - a
    L = d.Length
    u = App.Vector(d)
    u.normalize()
    parts = [duct_solid(a, b, f.section_in, f.frame_in)]
    big = max(f.section_in.a, f.section_in.b or f.section_in.a)
    k = (big + 2 * DAMPER_FLANGE) / big
    t = min(DAMPER_FLANGE_T, L / 4)
    for p0 in (a, b - u * t):
        face = section_face(f.section_in)
        face.scale(k)
        parts.append(_placed(face, (p0.x, p0.y, p0.z), f.frame_in).extrude(u * t))
    # eje de la lama, atravesando el cuerpo según el ancho (x local)
    x = App.Vector(*f.frame_in[0])
    mid = a + u * (L / 2)
    r = min(8.0, L / 10)
    parts.append(Part.makeCylinder(r, big + 2 * DAMPER_FLANGE, mid - x * (big / 2 + DAMPER_FLANGE), x))
    return Part.makeCompound(parts)


def prim_solid(p):
    """Sólido de una primitiva de core/termgeo.py (caja o cilindro) en coordenadas globales."""
    V = App.Vector
    if p.kind == "box":
        x0, y0, z0, dx, dy, dz, ang = p.params
        s = Part.makeBox(dx, dy, dz, V(x0, y0, z0))
        if ang:
            s.rotate(V(0, 0, 0), V(0, 0, 1), ang)
    elif p.kind == "prism":
        pts, z0, h = p.params
        poly = [V(x, y, z0) for x, y in pts]
        s = Part.Face(Part.makePolygon(poly + [poly[0]])).extrude(V(0, 0, h))
    else:
        r, z0, h = p.params
        s = Part.makeCylinder(r, h, V(0, 0, z0))
    return _placed(s, p.origin, p.frame)


def section_face(sec, split: bool = False):
    """Cara de la sección en el plano XY con centro en el origen (circular, rectangular u oval).

    Pantalón (sec.n > 1): con ``split`` las n caras separadas (tramo recto: n conductos); sin él, el bulto
    de los n (transiciones, codos: la pieza de bifurcación/unión se dibuja como su envolvente)."""
    if getattr(sec, "n", 1) > 1:
        if not split:
            return section_face(sec.envelope())
        one, env = sec.single(), sec.envelope()
        faces = []
        for i in range(sec.n):
            dx = -env.a / 2 + one.a / 2 + i * (env.a - one.a) / (sec.n - 1)
            if one.shape == "circular":
                faces.append(Part.Face(Part.Wire(Part.makeCircle(one.a / 2, App.Vector(dx, 0, 0)))))
            else:                                   # pantalón rectangular (el que hace el solver)
                faces.append(Part.makePlane(one.a, one.b, App.Vector(dx - one.a / 2, -one.b / 2, 0)))
        return Part.makeCompound(faces)
    V = App.Vector
    if sec.shape == "circular":
        return Part.Face(Part.Wire(Part.makeCircle(sec.a / 2)))
    w, h = sec.a, sec.b
    if sec.shape == "rectangular":
        return Part.makePlane(w, h, V(-w / 2, -h / 2, 0))
    r, c = h / 2, (w - h) / 2
    if c <= 1e-6:
        return Part.Face(Part.Wire(Part.makeCircle(r)))
    edges = [Part.LineSegment(V(-c, -r, 0), V(c, -r, 0)).toShape(),
             Part.Arc(V(c, -r, 0), V(c + r, 0, 0), V(c, r, 0)).toShape(),
             Part.LineSegment(V(c, r, 0), V(-c, r, 0)).toShape(),
             Part.Arc(V(-c, r, 0), V(-c - r, 0, 0), V(-c, -r, 0)).toShape()]
    return Part.Face(Part.Wire(edges))


def _matrix(origin, frame):
    """Matriz que lleva los ejes locales (x ancho, y alto, z eje) al punto origin."""
    x, y, z = frame
    return App.Matrix(x[0], y[0], z[0], origin[0],
                      x[1], y[1], z[1], origin[1],
                      x[2], y[2], z[2], origin[2],
                      0, 0, 0, 1)


def _placed(shape, origin, frame):
    """Copia de shape movida a origin con los ejes frame (la geometría queda en coordenadas globales)."""
    out = shape.copy()
    out.transformShape(_matrix(tuple(origin), frame))
    return out


def duct_solid(a, b, sec, frame=None):
    """Sólido de un tramo recto entre a y b con su sección orientada según frame."""
    d = b - a
    if frame is None:
        frame = duct_frame((d.x, d.y, d.z))
    face = _placed(section_face(sec, split=True), (a.x, a.y, a.z), frame)
    return face.extrude(d)


# ----------------------------------------------------------------- creación
ACC_GROUP = "Accesorios"


def fan_accessories(src, positive: bool, box=None):
    """Accesorios de montaje del ventilador de catálogo (core/fan_accessories.py) con sus casillas: crea las
    que falten (marcadas según el catálogo y la boca con conducto; la transición, sin marcar), enseña solo
    las del modelo y devuelve (todos, marcados)."""
    from ..core import fan_accessories as fa
    from .commands import fan_accessory_state
    accs, _ = fan_accessory_state(src, box, positive)
    init = fa.initial_flags(accs, positive)
    mine = {a.prop for a in accs}
    for a in accs:
        if not hasattr(src, a.prop):
            src.addProperty("App::PropertyBool", a.prop, ACC_GROUP, f"{fa.ROLES[a.role][1]}: {a.code} ({a.source})")
            setattr(src, a.prop, init[a.prop])
    opts = fa.free_options(accs, positive)
    ask = False
    if not hasattr(src, "BocaLibre"):
        ask = True
        src.addProperty("App::PropertyEnumeration", "BocaLibre", ACC_GROUP,
                        "Qué lleva la boca sin la red (en impulsión/admisión la aspiración; en extracción la "
                        "descarga): libre, conducto (con su acoplamiento), persiana, visera o rejilla del catálogo")
    if list(src.getEnumerationsOfProperty("BocaLibre") or []) != opts:
        cur = src.BocaLibre if src.getEnumerationsOfProperty("BocaLibre") else "libre"
        src.BocaLibre = opts
        src.BocaLibre = cur if cur in opts else "libre"
    if ask:
        _ask_free_mouth(src, opts, positive)
    hidden = set(fa.controlled_props(positive))
    for prop, _ in fa.ROLES.values():
        if hasattr(src, prop):
            try:
                src.setEditorMode(prop, 0 if prop in mine and prop not in hidden else 2)
            except Exception:
                pass
    return fan_accessory_state(src, box, positive)


def _ask_free_mouth(src, opts, positive):
    """Al elegir el ventilador de catálogo, pregunta qué lleva la boca libre (después del recálculo en
    curso). Sin interfaz (pruebas, FreeCADCmd) o al abrir un archivo, no pregunta: queda «libre»."""
    if not App.GuiUp or getattr(src.Document, "Restoring", False) or "Restore" in str(getattr(src, "State", "")):
        return
    try:
        from .qt import QtCore, QtWidgets
        import FreeCADGui as Gui
    except Exception:
        return
    boca = "aspiración" if positive else "descarga"
    red = "impulsión o admisión" if positive else "extracción"

    def ask():
        try:
            item, ok = QtWidgets.QInputDialog.getItem(
                Gui.getMainWindow(), "RedAire · Boca libre del ventilador",
                f"{src.Nombre or src.Label} ({red}): la red va por la otra boca.\n"
                f"¿Qué lleva la {boca}?\n\nconducto = acoplamiento elástico a otro conducto; "
                "persiana, visera o rejilla = las del catálogo para este modelo.",
                opts, 0, False)
            if ok and item in opts:
                src.BocaLibre = item
                src.Document.recompute()
        except Exception:
            pass
    QtCore.QTimer.singleShot(0, ask)


def _accessory_solids(box, chosen, positive):
    """Sólidos de los accesorios marcados en los ejes de la caja."""
    from ..core import fan_accessories as fa
    V = App.Vector
    out = []
    for _, kind, d in fa.prims(box, chosen, positive):
        try:
            if kind == "box":
                x0, y0, z0, dx, dy, dz = d
                out.append(Part.makeBox(dx, dy, dz, V(x0, y0, z0)))
            elif kind == "hollow":
                x0, w, h, L, zc = d
                xs = min(x0, x0 + L)
                outer = Part.makeBox(abs(L), w, h, V(xs, -w / 2, zc - h / 2))
                t = fa.FRAME_WALL
                inner = Part.makeBox(abs(L) + 2, w - 2 * t, h - 2 * t, V(xs - 1, -w / 2 + t, zc - h / 2 + t))
                out.append(outer.cut(inner))
            elif kind == "cyl":
                x0, r, L, zc = d
                out.append(Part.makeCylinder(r, abs(L), V(x0, 0, zc), V(1 if L > 0 else -1, 0, 0)))
            elif kind == "loft":
                x0, sg, m, d, L, zc = d

                def _wire(sec, x):
                    shape, a, b = sec
                    if shape == "circular":
                        return Part.Wire(Part.makeCircle(a / 2, V(x, 0, zc), V(1, 0, 0)))
                    pts = [V(x, -a / 2, zc - b / 2), V(x, a / 2, zc - b / 2), V(x, a / 2, zc + b / 2),
                           V(x, -a / 2, zc + b / 2)]
                    return Part.makePolygon(pts + [pts[0]])
                out.append(Part.makeLoft([_wire(m, x0), _wire(d, x0 + sg * L)], True, True))
            elif kind == "wedge":
                x0, sg, w, h, d1, d2, zc = d
                pts = [V(x0, -w / 2, zc - h / 2), V(x0 + sg * d1, -w / 2, zc - h / 2),
                       V(x0 + sg * d2, -w / 2, zc + h / 2), V(x0, -w / 2, zc + h / 2)]
                face = Part.Face(Part.makePolygon(pts + [pts[0]]))
                out.append(face.extrude(V(0, w, 0)))
        except Exception:
            continue
    return out


#: separación libre entre cajas iguales en paralelo (mm): criterio RedAire (Twin City FE-3500 pide ½ D del
#: rodete a la pared; entre dos cajas, para montaje y mantenimiento)
PARALLEL_GAP_MM = 500.0


#: fondo del colector de descarga que junta las bocas de impulsión de las cajas en paralelo (mm): criterio RedAire
COLLECTOR_MM = 400.0


def fan_discharge(src):
    """Boca de descarga del ventilador de catálogo (o del colector de sus cajas en paralelo), en extracción: lo que
    hay detrás de la caja, por donde sale el aire hacia la vertical. {"point": (x, y, z), "poly": huella de las
    cajas y el colector [(x, y)], "z0", "z1", "collector": bool} o None sin caja de catálogo."""
    try:
        from .commands import fan_frame
        fr_ = fan_frame(src)
    except Exception:
        fr_ = None
    if fr_ is None:
        return None
    box, c, air, positive = fr_
    if positive:                                  # impulsión: la red ya sale de la boca de impulsión
        return None
    k = parallel(src)
    sign = 1.0 if getattr(src, "LadoParalelo", "izquierda") == "izquierda" else -1.0
    step = box.W + PARALLEL_GAP_MM
    col = COLLECTOR_MM if k > 1 else 0.0
    left = (-air[1], air[0])
    lat = sign * (k - 1) * step / 2.0
    dz = float(box.outlet[2]) if len(box.outlet) > 2 else 0.0
    pt = (c[0] + air[0] * (box.L / 2 + col) + left[0] * lat, c[1] + air[1] * (box.L / 2 + col) + left[1] * lat,
          c[2] + dz)
    lo, hi = min(0.0, sign * (k - 1) * step) - box.W / 2, max(0.0, sign * (k - 1) * step) + box.W / 2
    poly = [(c[0] + air[0] * a + left[0] * b, c[1] + air[1] * a + left[1] * b)
            for a, b in ((-box.L / 2, lo), (box.L / 2 + col + 1.0, lo), (box.L / 2 + col + 1.0, hi), (-box.L / 2, hi))]
    return {"point": pt, "poly": poly, "z0": c[2] - box.H / 2 - 1.0, "z1": c[2] + box.H / 2 + 1.0,
            "collector": k > 1, "span": hi - lo, "lat": lat, "box": box, "air": air, "center": c}


def fan_body_segs(net, disc) -> set:
    """Tramos de la red dentro de la caja del ventilador (y su colector): el aire va por el ventilador."""
    from ..core.clash import point_in_poly
    out = set()
    if not disc:
        return out
    for sid, sg in net.segments.items():
        a, b = net.nodes[sg.n1].xyz, net.nodes[sg.n2].xyz
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2)
        if point_in_poly(m[:2], disc["poly"]) and disc["z0"] <= m[2] <= disc["z1"]:
            out.add(sid)
    return out


def _has_discharge(src) -> bool:
    """¿Sale una vertical (descarga) de este ventilador? (alguna red calculada con tramos dentro de su caja)."""
    b = src.Placement.Base
    for net, _res in RESULTS.values():
        if net.source is not None and getattr(net, "fan_body", None) and \
                math.dist(net.nodes[net.source.node].xyz, (b.x, b.y, b.z)) < 5.0:
            return True
    return False


def fan_body(src):
    """Caja del ventilador de catálogo (core/fan_geom.py) en su sitio, con la boca en el punto de arranque
    de la red; sin caja de catálogo, la genérica de 600x600x400."""
    try:
        from .commands import fan_frame
        fr = fan_frame(src)
    except Exception:
        fr = None
    if fr is None:
        return
    box, c, air, positive = fr
    try:
        b = src.Placement.Base
        s = Part.makeBox(box.L, box.W, box.H, App.Vector(-box.L / 2, -box.W / 2, -box.H / 2))
        _, chosen = fan_accessories(src, positive, box)
        extra = _accessory_solids(box, chosen, positive)
        if extra:
            s = Part.makeCompound([s] + extra)
        k = parallel(src)
        if k > 1:                                    # n cajas iguales en paralelo, una al lado de otra
            if not hasattr(src, "LadoParalelo"):
                src.addProperty("App::PropertyEnumeration", "LadoParalelo", GROUP,
                                "Hacia qué lado (mirando en el sentido del aire) se ponen las otras cajas en "
                                "paralelo")
                src.LadoParalelo = ["izquierda", "derecha"]
            sign = 1.0 if getattr(src, "LadoParalelo", "izquierda") == "izquierda" else -1.0
            step = box.W + PARALLEL_GAP_MM
            units = []
            for i in range(k):
                u = s.copy()
                u.translate(App.Vector(0, sign * i * step, 0))
                units.append(u)
            if _has_discharge(src):                  # colector de descarga que junta las bocas hacia la vertical
                span = (k - 1) * step + box.W
                y0 = min(0.0, sign * (k - 1) * step) - box.W / 2
                units.append(Part.makeBox(COLLECTOR_MM, span, box.H, App.Vector(box.L / 2, y0, -box.H / 2)))
            s = Part.makeCompound(units)             # una sub-forma por caja (el IFC las separa; el colector, aparte)
        if not hasattr(src, "AccesoriosMontaje"):
            src.addProperty("App::PropertyStringList", "AccesoriosMontaje", ACC_GROUP,
                            "Accesorios marcados (código del catálogo); se miden en el BC3 sin precio")
            src.setEditorMode("AccesoriosMontaje", 1)
        src.AccesoriosMontaje = [f"{a.qty} x {a.code}" if a.qty > 1 else a.code for a in chosen]
        m = App.Matrix()                             # giro y traslado dentro de la geometría (relativa al punto)
        m.rotateZ(math.atan2(air[1], air[0]))
        m.move(App.Vector(c[0] - b.x, c[1] - b.y, c[2] - b.z))
        s = s.transformGeometry(m)                   # en la geometría, no en la Placement de la forma
        s.Placement = App.Placement(b, App.Rotation())
        src.Shape = s
        if not hasattr(src, "CajaCatalogo"):
            src.addProperty("App::PropertyString", "CajaCatalogo", GROUP, "Caja del ventilador dibujada (catálogo)")
        src.CajaCatalogo = f"{box.family} {box.model}: {box.L:.0f} x {box.W:.0f} x {box.H:.0f} mm ({box.source})"
        src.purgeTouched()          # solo cambia su dibujo: el cálculo de la red no depende de él
    except Exception:
        pass


def fancoil_mouth(src):
    """(«ancho x alto», fuente) de la boca de impulsión del fancoil: la escrita en BocaImpulsion o, si no, la cara
    del aparato (ancho × alto del catálogo) como HIPÓTESIS a VERIFICAR con el plano del fabricante. ("", "") si no
    hay ni una ni otra."""
    txt = (getattr(src, "BocaImpulsion", "") or "").lower().replace(" ", "").replace("×", "x")
    try:
        w, h = (float(x) for x in txt.split("x"))
        if w > 0 and h > 0:
            return f"{w:.0f}x{h:.0f}", "boca escrita por el técnico (BocaImpulsion)"
    except ValueError:
        pass
    from ..core import equipment as eq
    dims = (eq.fancoil_catalogs().get(getattr(src, "CatalogoFancoil", "manual"), {}) or {}).get("medidas_mm")
    if not dims:
        return "", ""
    return (f"{float(dims['ancho']):.0f}x{float(dims['alto']):.0f}",
            "HIPÓTESIS: cara del aparato (ancho × alto del catálogo); VERIFICAR la boca con el plano del fabricante "
            "y escribirla en BocaImpulsion")


def fancoil_body(src):
    """Cuerpo del fancoil de catálogo (ancho × fondo × alto) detrás de su boca de impulsión, que está en el punto de
    arranque de la red; el aire sale por la cara de delante."""
    try:
        from .commands import fancoil_frame
        fr = fancoil_frame(src)
    except Exception:
        fr = None
    if fr is None:
        return
    try:
        cat, c, ux, _side = fr
        d = cat["medidas_mm"]
        Lf, Wf, Hf = float(d["fondo"]), float(d["ancho"]), float(d["alto"])
        b = src.Placement.Base
        s = Part.makeBox(Lf, Wf, Hf, App.Vector(-Lf / 2, -Wf / 2, -Hf / 2))
        m = App.Matrix()
        m.rotateZ(math.atan2(ux[1], ux[0]))
        m.move(App.Vector(c[0] - b.x, c[1] - b.y, c[2] - b.z))
        s = s.transformGeometry(m)
        s.Placement = App.Placement(b, App.Rotation())
        src.Shape = s
        src.purgeTouched()
    except Exception:
        pass


#: función del ventilador en un garaje → (nombre del objeto, circuito de la red que sale de él)
GARAGE_FANS = {"extractor": ("Extractor", "extraccion"), "impulsor": ("Impulsor", "admision")}


def make_source(point, doc=None, role: str = ""):
    """Crea el objeto Ventilador en point. ``role`` (garaje): «extractor» o «impulsor»: toma ese nombre,
    lo guarda en *FuncionGaraje* y deja el circuito de trazado en extracción o admisión."""
    doc = doc or App.ActiveDocument
    name, circ = GARAGE_FANS.get(role, ("Ventilador", ""))
    obj = doc.addObject("Part::FeaturePython", name)
    Source(obj)
    if role in GARAGE_FANS:
        obj.Nombre = ""                            # listados y láminas con su etiqueta (Extractor, Impulsor001…)
        obj.addProperty("App::PropertyString", "FuncionGaraje", GROUP,
                        "Garaje: extractor (red de extracción) o impulsor (red de admisión)")
        obj.FuncionGaraje = role
        obj.Label = name
        try:
            App.ParamGet("User parameter:BaseApp/Preferences/Mod/RedAire").SetString("Circuito", circ)
        except Exception:
            pass
    obj.Placement = App.Placement(App.Vector(point), App.Rotation())
    _view(obj, "RedAire_Source.svg", (0.2, 0.4, 0.8))
    return obj


# ----------------------------------------------------------------- Rejilla de admisión natural (garaje)
NATURAL_MODELS = ["KOOLAIR 210-TA", "KOOLAIR V60 (intumescente EI 120)", "KOOLAIR 25-H", "KOOLAIR 25-H-MI", "manual"]
V60 = "KOOLAIR V60 (intumescente EI 120)"


class NaturalOpening(_Proxy):
    """Rejilla o hueco de admisión natural de un garaje: sin conducto ni ventilador. Por defecto la
    persiana KOOLAIR 210-TA de catálogo (superficie útil = su área frontal Af, ΔP de su curva como toma);
    «manual»: ancho × alto × % de área libre de otra ficha. Cuenta en la comprobación CTE (aberturas de
    admisión y superficie útil de huecos) y va al BC3 (capítulo RA3)."""
    TYPE = "RedAire_NaturalOpening"
    G = "Admisión natural"

    def __init__(self, obj):
        super().__init__(obj)
        self.ensure_props(obj)

    @classmethod
    def ensure_props(cls, obj):
        """Propiedades (también en ficheros de la 0.93.0, que no tenían modelo de catálogo)."""
        g = cls.G
        if not hasattr(obj, "Ancho"):
            obj.addProperty("App::PropertyLength", "Ancho", g, "Ancho de la rejilla o del hueco (mm)")
            obj.addProperty("App::PropertyLength", "Alto", g, "Alto de la rejilla o del hueco (mm)")
            obj.addProperty("App::PropertyFloat", "AreaLibrePct", g,
                            "Solo «manual»: % de área libre de la ficha (100 en un hueco sin rejilla). "
                            "0 = sin dato: la superficie útil queda PENDIENTE")
            obj.addProperty("App::PropertyAngle", "Giro", g, "Giro en planta (grados): orientación de la fachada")
            obj.addProperty("App::PropertyFloat", "SuperficieUtilM2", g,
                            "Calculada: Af del catálogo (210-TA) o ancho × alto × % libre (manual), m²")
            obj.setEditorMode("SuperficieUtilM2", 1)
            obj.Ancho, obj.Alto = 1000.0, 500.0
        if not hasattr(obj, "ModeloRejilla"):
            old = getattr(obj, "Modelo", "") if hasattr(obj, "Modelo") else ""
            obj.addProperty("App::PropertyEnumeration", "ModeloRejilla", g,
                            "KOOLAIR 210-TA (catálogo) o manual (ancho, alto y % libre de otra ficha)")
            obj.ModeloRejilla = NATURAL_MODELS
            obj.ModeloRejilla = "manual" if (old or getattr(obj, "AreaLibrePct", 0)) else "KOOLAIR 210-TA"
            obj.addProperty("App::PropertyString", "Medida", g,
                            "210-TA: medida LxH del catálogo; vacío = la elige «Repartir caudal» (v ≤ 2,5 m/s)")
            obj.addProperty("App::PropertyFloat", "Caudal", g, "Caudal de admisión que entra por ella (m³/h)")
            obj.addProperty("App::PropertyFloat", "VelocidadFrontal", g, "Calculada: m/s en el área frontal")
            obj.addProperty("App::PropertyFloat", "PerdidaCarga", g, "Calculada: ΔP como toma (Pa), curva del catálogo")
            for p in ("VelocidadFrontal", "PerdidaCarga"):
                obj.setEditorMode(p, 1)
        if list(obj.getEnumerationsOfProperty("ModeloRejilla") or []) != NATURAL_MODELS:   # V60 (0.142), 25-H (0.147)
            cur = obj.ModeloRejilla
            obj.ModeloRejilla = NATURAL_MODELS
            obj.ModeloRejilla = cur
        if not hasattr(obj, "Posicion"):
            obj.addProperty("App::PropertyEnumeration", "Posicion", g,
                            "Ventilación natural de un local: hueco inferior (entrada) o superior (salida)")
            obj.Posicion = ["inferior", "superior"]
        if list(obj.getEnumerationsOfProperty("Posicion") or []) != ["inferior", "superior", "mixta"]:
            cur = obj.Posicion                     # 0.159: abertura mixta (HS 3 3.1.2.1 y 3.1.3.1)
            obj.Posicion = ["inferior", "superior", "mixta"]
            obj.Posicion = cur
        if not hasattr(obj, "Funcion"):            # garaje con ventilación natural (HS 3 3.1.4.1)
            from ..core.garage_natural import FACHADAS, FUNCIONES
            obj.addProperty("App::PropertyEnumeration", "Funcion", g,
                            "Garaje: admisión (con extracción mecánica), mixta (ventilación natural, HS 3 3.1.4.1) o "
                            "extracción natural (garajes de ≤ 5 plazas y ≤ 100 m²)")
            obj.Funcion = list(FUNCIONES)
            obj.Funcion = "admisión"
            obj.addProperty("App::PropertyEnumeration", "Fachada", g,
                            "Garaje con ventilación natural: fachada A, la opuesta B o la equidistante (si A y B "
                            "distan más de 30 m)")
            obj.Fachada = ["sin decir"] + list(FACHADAS)
            obj.Fachada = "sin decir"

    def onDocumentRestored(self, obj):
        self.ensure_props(obj)

    def area(self, obj):
        """Superficie útil en m², o None si falta un dato (210-TA sin medida; manual sin % libre)."""
        v = lambda p: float(getattr(getattr(obj, p, 0), "Value", getattr(obj, p, 0)) or 0)  # noqa: E731
        if getattr(obj, "ModeloRejilla", "manual") == "KOOLAIR 210-TA":
            from ..core.terminals import louver_area
            med = (getattr(obj, "Medida", "") or "").strip()
            try:
                return louver_area(med) if med else None
            except (ValueError, IndexError):
                return None
        if getattr(obj, "ModeloRejilla", "") in ("KOOLAIR 25-H", "KOOLAIR 25-H-MI"):   # Ak de su tabla
            from ..core.locales import h25_sizes
            med = (getattr(obj, "Medida", "") or "").strip().replace(" ", "")
            ak = dict(h25_sizes(obj.ModeloRejilla)).get(med)
            return ak / 1e4 if ak else None
        if getattr(obj, "ModeloRejilla", "") == V60:              # KOOLAIR serie V: libre = 60 % nominal
            from ..core.locales import V60_FREE
            from ..core.terminals import parse_size
            med = (getattr(obj, "Medida", "") or "").strip()
            try:
                L, H = parse_size(med) if med else (v("Ancho"), v("Alto"))
            except (ValueError, IndexError):
                return None
            return L * H / 1e6 * V60_FREE if L > 0 and H > 0 else None
        from ..core.garage import natural_area
        return natural_area(v("Ancho"), v("Alto"), float(getattr(obj, "AreaLibrePct", 0) or 0))

    def execute(self, obj):
        """Placa vertical de ancho × 50 × alto en su posición, girada en planta; con 210-TA y caudal,
        velocidad frontal y ΔP de la ficha."""
        self.ensure_props(obj)
        med = (getattr(obj, "Medida", "") or "").strip()
        if obj.ModeloRejilla == "KOOLAIR 210-TA" and med:
            from ..core.terminals import parse_size, select
            try:
                L, H = parse_size(med)
                obj.Ancho, obj.Alto = float(L), float(H)
                sel = select("KOOLAIR 210-TA", obj.Caudal, med) if obj.Caudal > 0 else None
            except (ValueError, IndexError, KeyError):
                sel = None
            obj.VelocidadFrontal = round(sel.vk, 2) if sel is not None and sel.vk is not None else 0.0
            obj.PerdidaCarga = round(sel.dp, 1) if sel is not None else 0.0
        elif obj.ModeloRejilla in (V60, "KOOLAIR 25-H", "KOOLAIR 25-H-MI") and med:
            from ..core.terminals import parse_size
            try:
                L, H = parse_size(med)
                obj.Ancho, obj.Alto = float(L), float(H)
            except (ValueError, IndexError):
                pass
        a = self.area(obj)
        obj.SuperficieUtilM2 = round(a, 4) if a is not None else 0.0
        w = float(getattr(obj.Ancho, "Value", obj.Ancho) or 1.0)
        h = float(getattr(obj.Alto, "Value", obj.Alto) or 1.0)
        # placa en coordenadas propias, centrada, con la colocación del objeto: así FreeCAD no la mueve dos veces
        # al recalcular ni pierde la colocación si se llama a execute fuera del recálculo (FreeCAD real)
        pl = App.Placement(obj.Placement.Base, App.Rotation(App.Vector(0, 0, 1),
                                                            float(getattr(obj.Giro, "Value", obj.Giro) or 0.0)))
        s = Part.makeBox(w, 50, h, App.Vector(-w / 2, -25, -h / 2))
        s.Placement = pl
        obj.Shape = s
        obj.Placement = pl


# ----------------------------------------------------------------- Detección de CO (garaje)
class CODetector(_Proxy):
    """Detección de gases de un garaje (core/gas_detection.py): detector de CO o de CO + NO₂, la central de
    detección o un panel de alarma óptico-acústico («Atmósfera peligrosa — No acceder», UNE 100166 4.24).
    Cuentan en la comprobación del garaje, van al BC3 (con el cableado de bus) y al IFC."""
    TYPE = "RedAire_CODetector"
    ELEMENTS = ["detector", "central", "panel de alarma"]
    GASES = ["CO", "CO + NO2"]

    def __init__(self, obj, central: bool = False):
        super().__init__(obj)
        g = "Detección de CO"
        obj.addProperty("App::PropertyBool", "Central", g, "Central de detección (no es un detector)")
        obj.Central = bool(central)
        obj.addProperty("App::PropertyLength", "AlturaSobreSuelo", g,
                        "Altura del detector sobre el suelo de su planta (mm); OCAS art. 19.4: 1,5 a 2 m")
        obj.AlturaSobreSuelo = 1700.0
        obj.addProperty("App::PropertyString", "Modelo", g, "Marca y modelo (para el BC3)")
        co_props(obj, "central" if central else "detector")

    def onDocumentRestored(self, obj):
        co_props(obj)                                    # ficheros anteriores a la 0.110

    def onChanged(self, obj, prop):
        """Elemento y la casilla Central (ficheros anteriores) van a la par."""
        if prop == "Elemento" and hasattr(obj, "Central"):
            c = obj.Elemento == "central"
            if bool(obj.Central) != c:
                obj.Central = c

    def execute(self, obj):
        """Caja pequeña (detector 120x120x60; central 400x300x120; panel 500x80x250) en su posición."""
        el = co_element(obj)
        w, d, h = {"central": (400, 120, 300), "panel de alarma": (500, 80, 250)}.get(el, (120, 120, 60))
        s = Part.makeBox(w, d, h, App.Vector(-w / 2, -d / 2, -h / 2))
        s.Placement = obj.Placement              # forma en local: con la forma en absoluto salía al doble
        obj.Shape = s


def co_props(obj, element: str = ""):
    """Propiedades de la 0.110 (elemento y gases), también en ficheros anteriores."""
    g = "Detección de CO"
    if not hasattr(obj, "Elemento"):
        obj.addProperty("App::PropertyEnumeration", "Elemento", g,
                        "detector, central de detección o panel de alarma óptico-acústico (UNE 100166 4.24)")
        obj.Elemento = CODetector.ELEMENTS
        obj.Elemento = element or ("central" if getattr(obj, "Central", False) else "detector")
    if not hasattr(obj, "Gases"):
        obj.addProperty("App::PropertyEnumeration", "Gases", g,
                        "Gases que mide el detector: CO (CTE, OCAS) o CO + NO2 (UNE 100166 4.23; Madrid y "
                        "Alcobendas según el proyectista)")
        obj.Gases = CODetector.GASES
        obj.Gases = "CO"


def co_element(obj) -> str:
    """'detector', 'central' o 'panel de alarma' (ficheros anteriores: por la casilla Central)."""
    el = getattr(obj, "Elemento", "")
    if el:
        return el
    return "central" if getattr(obj, "Central", False) else "detector"


class FittingChoice(_Proxy):
    """Pieza especial elegida a mano en un codo o cambio de sección de la ruta (core FittingChoice): su K
    sustituye a la de la pieza automática de ese nudo en el cálculo."""
    TYPE = "RedAire_FittingChoice"

    def __init__(self, obj, piece: str = "codo de radio"):
        super().__init__(obj)
        from ..core.model import FITTING_PIECES
        g = "Pieza especial"
        obj.addProperty("App::PropertyEnumeration", "Pieza", g,
                        "codo de radio (R/D o R/W), codo de gajos (circular), codo a inglete, transición (θ) o "
                        "K manual del fabricante")
        obj.Pieza = list(FITTING_PIECES)
        obj.Pieza = piece
        obj.addProperty("App::PropertyFloat", "RD", g, "R/D (circular) o R/W (rectangular) del codo")
        obj.RD = 1.5
        obj.addProperty("App::PropertyInteger", "Gajos", g, "Nº de gajos del codo de gajos (3, 4 o 5)")
        obj.Gajos = 5
        obj.addProperty("App::PropertyFloat", "AnguloTransicion", g, "Ángulo total θ (°) de la transición")
        obj.AnguloTransicion = 30.0
        obj.addProperty("App::PropertyFloat", "K", g, "K del catálogo (sobre la velocidad de salida)")
        obj.addProperty("App::PropertyString", "Descripcion", g, "Nombre de la pieza en el informe")

    def execute(self, obj):
        """Marcador: esfera de 150 mm en el nudo."""
        s = Part.makeSphere(150.0)
        s.Placement = obj.Placement              # forma en local: con la forma en absoluto salía al doble
        obj.Shape = s


def make_fitting_choice(point, doc=None, piece: str = "codo de radio"):
    """Pieza especial elegida a mano en el nudo de point."""
    doc = doc or App.ActiveDocument
    obj = doc.addObject("Part::FeaturePython", "PiezaEspecial")
    FittingChoice(obj, piece)
    obj.Label = "PE"
    obj.Placement = App.Placement(App.Vector(point), App.Rotation())
    _view(obj, "RedAire_FittingChoice.svg", (0.2, 0.6, 0.9))
    return obj


class FanPanel(_Proxy):
    """Cuadro eléctrico de mando y protección de los extractores e impulsores de un garaje. Manda la central
    de CO (HS 3 3.1.4.2-7) y, con control de humo, la detección de incendios (SI 3-8). Va al BC3 (ud, sin precio)."""
    TYPE = "RedAire_FanPanel"
    STARTS = ["variador de frecuencia", "estrella-triángulo", "arrancador suave", "directo"]

    KINDS = ["mando", "bomberos"]

    def __init__(self, obj, kind: str = "mando"):
        super().__init__(obj)
        g = "Cuadro de mando"
        obj.addProperty("App::PropertyEnumeration", "TipoCuadro", g,
                        "mando = cuadro de mando y protección de los ventiladores; bomberos = cuadro de mando "
                        "manual para bomberos junto al acceso, que manda sobre el de mando")
        obj.TipoCuadro = self.KINDS
        obj.TipoCuadro = kind
        obj.addProperty("App::PropertyString", "Modelo", g,
                        "Marca y referencia (para el BC3); por defecto DEMARO, el que usa el proyectista: "
                        "añade la referencia de su catálogo")
        obj.Modelo = "DEMARO"
        obj.addProperty("App::PropertyEnumeration", "Arranque", g, "Arranque de los motores")
        obj.Arranque = self.STARTS
        obj.addProperty("App::PropertyBool", "ControlHumo", g,
                        "Mando de emergencia para evacuación de humo (DB-SI 3-8): prioridad sobre la central de "
                        "CO, sin térmicas que paren el motor y alimentación con fuente de emergencia")
        obj.ControlHumo = True
        obj.addProperty("App::PropertyInteger", "Ventiladores", g,
                        "Extractores e impulsores que manda; 0 = todos los del garaje")

    def execute(self, obj):
        """Armario 600x250x800 (bomberos: caja 400x150x500) en su posición (marcador)."""
        w, d, h = (400, 150, 500) if getattr(obj, "TipoCuadro", "mando") == "bomberos" else (600, 250, 800)
        s = Part.makeBox(w, d, h, App.Vector(-w / 2, -d / 2, -h / 2))
        s.Placement = obj.Placement              # forma en local: con la forma en absoluto salía al doble
        obj.Shape = s


def make_fan_panel(point, doc=None, kind: str = "mando"):
    """Cuadro eléctrico de mando de los ventiladores del garaje (o el de bomberos) en point."""
    doc = doc or App.ActiveDocument
    obj = doc.addObject("Part::FeaturePython", "CuadroBomberos" if kind == "bomberos" else "CuadroMando")
    FanPanel(obj, kind)
    obj.Label = "CB" if kind == "bomberos" else "CM"
    if kind == "bomberos":
        obj.Arranque = "directo"            # no aplica: el arranque lo hace el cuadro de mando
    obj.Placement = App.Placement(App.Vector(point), App.Rotation())
    _view(obj, "RedAire_FirePanel.svg" if kind == "bomberos" else "RedAire_FanPanel.svg",
          (0.9, 0.15, 0.1) if kind == "bomberos" else (0.95, 0.75, 0.2))
    return obj


def make_silencer(point, doc=None, family: str = "S&P SIL-CZ"):
    """Silenciador circular de catálogo en point (una pérdida adicional con su ficha)."""
    doc = doc or App.ActiveDocument
    obj = doc.addObject("Part::FeaturePython", "Silenciador")
    ExtraLoss(obj)
    obj.Perdida = 0.0
    obj.Descripcion = "Silenciador"
    obj.Silenciador = family
    obj.Label = "SIL"
    obj.Placement = App.Placement(App.Vector(point), App.Rotation())
    _view(obj, "RedAire_Silencer.svg", (0.55, 0.55, 0.6))
    return obj


def make_co_detector(point, doc=None, central: bool = False, element: str = "", gases: str = "CO"):
    """Crea un detector de gases (CO o CO + NO2), la central o un panel de alarma en point."""
    doc = doc or App.ActiveDocument
    element = element or ("central" if central else "detector")
    name = {"central": "CentralCO", "panel de alarma": "PanelAlarmaCO"}.get(element, "DetectorCO")
    obj = doc.addObject("Part::FeaturePython", name)
    CODetector(obj, element == "central")
    obj.Elemento = element
    if element == "detector":
        obj.Gases = gases if gases in CODetector.GASES else "CO"
    obj.Label = {"central": "CCO", "panel de alarma": "PAL"}.get(element, "DCN" if obj.Gases == "CO + NO2" else "DCO")
    obj.AlturaSobreSuelo = {"central": 1500.0, "panel de alarma": 2200.0}.get(element, 1700.0)
    obj.Placement = App.Placement(App.Vector(point), App.Rotation())
    _view(obj, "RedAire_GarageCO.svg", (0.95, 0.55, 0.1) if element == "panel de alarma" else (0.85, 0.2, 0.2))
    return obj


def make_natural_opening(point, doc=None):
    """Crea una rejilla de admisión natural en point (garaje)."""
    doc = doc or App.ActiveDocument
    obj = doc.addObject("Part::FeaturePython", "RejillaNatural")
    NaturalOpening(obj)
    obj.Label = "AN"
    obj.Placement = App.Placement(App.Vector(point), App.Rotation())
    _view(obj, "RedAire_GarageNatural.svg", (0.3, 0.75, 0.4))
    return obj


FANCOIL_SPEEDS = ["V1", "V2", "V3"]


FANCOIL_SPEED_NAMES = ["auto", "baja", "media", "alta"] + FANCOIL_SPEEDS


def add_fancoil_props(obj):
    """Datos del fancoil: modelo de catálogo (Daikin FWD...) o manual (presión disponible por velocidad)."""
    if not hasattr(obj, "TipoEquipo"):
        obj.addProperty("App::PropertyString", "TipoEquipo", GROUP, "ventilador o fancoil").TipoEquipo = "fancoil"
        obj.addProperty("App::PropertyString", "ModeloFancoil", GROUP, "Marca y modelo del fancoil")
        obj.addProperty("App::PropertyEnumeration", "VelocidadFancoil", GROUP,
                        "Velocidad de trabajo; auto = la más baja que cumple")
        obj.addProperty("App::PropertyFloatList", "CaudalesFancoil", GROUP,
                        "Manual: caudal nominal por velocidad V1, V2, V3 (m3/h), del fabricante")
        obj.addProperty("App::PropertyFloatList", "PresionesFancoil", GROUP,
                        "Manual: presión estática disponible por velocidad V1, V2, V3 (Pa), del fabricante")
    if not hasattr(obj, "CatalogoFancoil"):
        from ..core import equipment as eq
        obj.addProperty("App::PropertyEnumeration", "CatalogoFancoil", GROUP,
                        "Modelo de catálogo (Daikin FWD-AF 4 tubos, FWD-AT 2 tubos...) o 'manual'")
        obj.CatalogoFancoil = ["manual"] + list(eq.fancoil_catalogs())
        cur = obj.VelocidadFancoil
        obj.VelocidadFancoil = FANCOIL_SPEED_NAMES
        obj.VelocidadFancoil = cur if cur in FANCOIL_SPEED_NAMES else "auto"
    if not hasattr(obj, "BocaImpulsion"):
        obj.addProperty("App::PropertyString", "BocaImpulsion", GROUP,
                        "Boca de impulsión del fancoil «ancho x alto» (mm) del plano del fabricante; vacío = la cara "
                        "del aparato (HIPÓTESIS). La embocadura a máquina va de ella al primer tramo")
    if not hasattr(obj, "AireFancoil"):
        from ..core import equipment as eq
        obj.addProperty("App::PropertyEnumeration", "AireFancoil", GROUP,
                        "Aire a la entrada de la batería, °C BS/BH (tablas de frío del fabricante)")
        obj.AireFancoil = list(eq.FANCOIL_AIR)
        obj.addProperty("App::PropertyEnumeration", "AguaFriaFancoil", GROUP,
                        "Agua fría entrada/salida, °C (tablas de frío del fabricante)")
        obj.AguaFriaFancoil = list(eq.FANCOIL_WATER)
    if not hasattr(obj, "AireCalorFancoil"):
        from ..core import equipment as eq
        obj.addProperty("App::PropertyEnumeration", "AireCalorFancoil", GROUP,
                        "Aire a la entrada en calefacción, °C (tablas de calor del fabricante)")
        obj.AireCalorFancoil = list(eq.FANCOIL_HEAT_AIR)
        obj.addProperty("App::PropertyEnumeration", "AguaCalienteFancoil", GROUP,
                        "Agua caliente entrada/salida, °C (tablas de calor del fabricante)")
        obj.AguaCalienteFancoil = list(eq.FANCOIL_HEAT_WATER)


def make_fancoil(point, doc=None):
    """Fancoil (unidad terminal con ventilador): origen de su red de conductos, con su presión disponible."""
    doc = doc or App.ActiveDocument
    obj = doc.addObject("Part::FeaturePython", "Fancoil")
    Source(obj)
    add_fancoil_props(obj)
    n = sum(1 for o in doc.Objects if getattr(o, "TipoEquipo", "") == "fancoil")
    obj.Nombre = f"FC-{n:02d}"
    obj.Label = obj.Nombre
    obj.Placement = App.Placement(App.Vector(point), App.Rotation())
    _view(obj, "RedAire_Fancoil.svg", (0.25, 0.55, 0.75))
    return obj


TERMINAL_ICON = {"difusor": "RedAire_Diffuser.svg"}


def make_terminal(point, flow, doc=None, kind=None):
    """Crea un Terminal en point con el caudal dado (kind: difusor, rejilla, boca, toma exterior)."""
    doc = doc or App.ActiveDocument
    obj = doc.addObject("Part::FeaturePython", "Terminal")
    Terminal(obj)
    obj.Caudal = float(flow)
    if kind:
        obj.Tipo = kind
    obj.Placement = App.Placement(App.Vector(point), App.Rotation())
    _view(obj, TERMINAL_ICON.get(getattr(obj, "Tipo", ""), "RedAire_Terminal.svg"), (0.9, 0.5, 0.1))
    return obj


def make_network(lines, doc=None):
    """Crea una RedConductos con las líneas dadas."""
    doc = doc or App.ActiveDocument
    obj = doc.addObject("Part::FeaturePython", "RedConductos")
    DuctNetwork(obj)
    obj.Lineas = list(lines)
    _view(obj, "RedAire_Network.svg", (0.75, 0.75, 0.78), network=True)
    return obj


def make_auto_network(doc=None, system: str = ""):
    """Red que toma como eje las líneas libres del documento de ese circuito (o sin circuito)."""
    doc = doc or App.ActiveDocument
    obj = make_network([], doc)
    obj.LineasAuto = True
    DuctNetwork.add_auto_props(obj)
    obj.SistemaLineas = system
    if system:
        obj.TipoRed = system
        obj.Label = f"Red {SYSTEM_LABELS.get(system, system)}"
    sync_network(obj)
    return obj


#: marcas provisionales de las herramientas (trazado, imán, tramos elegidos, vista previa...): líneas sin caras que
#: NO son eje de conducto. Si una herramienta calcula con su marca puesta, la marca no debe crear otra red.
TEMP_MARKS = ("RedAire_Conectando", "RedAire_Iman", "RedAire_Trazando", "RedAire_TramosElegidos", "RedAire_TramosEI",
              "RedAire_PropuestaRejillas", "RedAire_ImanCF", "RedAire_VistaPrevia")

_SKIP_TYPES = ("RedAire_Network", "RedAire_Terminal", "RedAire_Source", "RedAire_ExtraLoss", "RedAire_FittingChoice",
               "RedAire_Recovery", "RedAire_GarageZone", "RedAire_Structure")


def circuit_name(net_obj) -> str:
    """Nombre del circuito: la propiedad Circuito, o la etiqueta de la red si se ha renombrado."""
    name = (getattr(net_obj, "Circuito", "") or "").strip()
    if name:
        return name
    label = getattr(net_obj, "Label", "") or ""
    return "" if label.startswith("RedConductos") else label


def auto_lines(doc, net_obj=None):
    """Objetos del documento que valen como eje: solo aristas rectas, sin caras.

    Excluye las líneas que ya son de otra red creada con líneas seleccionadas (circuitos
    separados: impulsión, retorno... en el mismo documento). Para una red automática, solo las de
    su circuito (``SistemaLineas``; vacío = las que no tienen circuito).
    """
    owned = set()
    for n in doc.Objects:
        if proxy_type(n) == "RedAire_Network" and n is not net_obj and not getattr(n, "LineasAuto", False):
            owned |= {o.Name for o in n.Lineas}
    want = None
    if net_obj is not None and getattr(net_obj, "LineasAuto", False):
        own = getattr(net_obj, "SistemaLineas", "") or ""      # red automática: solo su circuito
        # red automática antigua (sin circuito): sus líneas sin circuito y las nuevas de su TipoRed
        want = {own} if own else {"", getattr(net_obj, "TipoRed", "") or ""}
    out = []
    for o in doc.Objects:
        if proxy_type(o) in _SKIP_TYPES or o.Name in owned:
            continue
        if want is not None and line_system(o) not in want:
            continue
        if getattr(o, "BancoRed", "") not in ("", "RedAire"):
            continue                                   # tubería de RedAgua o RedGas: no es eje de conducto
        if getattr(o, "RedAirePlantilla", False) or getattr(o, "RedAirePlanta", False):
            continue                                   # plantilla de arquitectura o su planta: no es eje
        if hasattr(o, "Group") or getattr(o, "TypeId", "") in ("App::DocumentObjectGroup", "App::Part"):
            continue                                   # contenedores: su forma es la de lo que llevan dentro
        if getattr(o, "RedAireClave", ""):
            continue                                   # etiqueta o flecha de RedAire: no es eje
        if str(getattr(o, "Name", "")).startswith(TEMP_MARKS):
            continue                                   # marca provisional de una herramienta: no es eje
        sh = getattr(o, "Shape", None)
        edges = getattr(sh, "Edges", None) if sh is not None else None
        if not edges or getattr(sh, "Faces", None):
            continue
        if not all("Line" in type(getattr(e, "Curve", None)).__name__ for e in edges):
            continue
        out.append(o)
    if want is not None:
        out = _own_component(doc, net_obj, out)
    return out


# ------------------------------------------------- varias redes de un mismo circuito (un ventilador cada una)
_JOIN_TOL = 5.0           # mm: extremos que se tocan, o extremo sobre otra línea (te)


def _segments(o):
    out = []
    for e in getattr(o.Shape, "Edges", []) or []:
        v = getattr(e, "Vertexes", None)
        if v:
            a, b = v[0].Point, v[-1].Point
            out.append(((a.x, a.y, a.z), (b.x, b.y, b.z)))
    return out


def _on_segment(p, a, b, tol=_JOIN_TOL) -> bool:
    ab = [y - x for x, y in zip(a, b)]
    L2 = sum(c * c for c in ab)
    if L2 < 1e-9:
        return math.dist(p, a) <= tol
    t = max(0.0, min(1.0, sum((pc - ac) * c for pc, ac, c in zip(p, a, ab)) / L2))
    return math.dist(p, tuple(ac + t * c for ac, c in zip(a, ab))) <= tol


def line_components(objs) -> list:
    """Grupos de líneas unidas entre sí (extremo con extremo, o extremo sobre otra línea: una te)."""
    segs = {o.Name: _segments(o) for o in objs}
    parent = {o.Name: o.Name for o in objs}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    names = [o.Name for o in objs]
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if find(a) == find(b):
                continue
            if any(_on_segment(p, *sb) for sa in segs[a] for p in sa for sb in segs[b]) or \
               any(_on_segment(p, *sa) for sb in segs[b] for p in sb for sa in segs[a]):
                parent[find(a)] = find(b)
    groups = {}
    for o in objs:
        groups.setdefault(find(o.Name), []).append(o)
    return list(groups.values())


#: circuito de la red -> boca del recuperador de la que sale
_BOCA_DE = {"extraccion": "retorno"}


def _source_point(src, system: str = ""):
    """Punto del que sale la red: el del ventilador o, en un recuperador, la boca de ese circuito."""
    if proxy_type(src) == "RedAire_Recovery":
        b = recovery_ports(src).get(_BOCA_DE.get(system, system))
        if b is not None:
            return tuple(b.tip)
    p = src.Placement.Base
    return (p.x, p.y, p.z)


def _component_of(src, comps, system: str = ""):
    p = _source_point(src, system)
    for c in comps:
        if any(_on_segment(p, *sg) for o in c for sg in _segments(o)):
            return c
    return None


def _own_component(doc, net_obj, lines):
    """Red automática con Origen: solo las líneas unidas a su ventilador. Sin Origen: las que no son de
    ninguna de las otras redes automáticas de su circuito que tienen Origen."""
    others = [n for n in doc.Objects if proxy_type(n) == "RedAire_Network" and n is not net_obj
              and getattr(n, "LineasAuto", False) and getattr(n, "Origen", "")
              and (getattr(n, "SistemaLineas", "") or "") == (getattr(net_obj, "SistemaLineas", "") or "")]
    mine = doc.getObject(getattr(net_obj, "Origen", "") or "") if getattr(net_obj, "Origen", "") else None
    if mine is None and not others:
        return lines
    comps = line_components(lines)
    sysk = getattr(net_obj, "SistemaLineas", "") or getattr(net_obj, "TipoRed", "") or ""
    if mine is not None:
        c = _component_of(mine, comps, sysk)
        return list(c) if c else []
    taken = set()
    for n in others:
        s = doc.getObject(n.Origen)
        c = _component_of(s, comps, sysk) if s is not None else None
        if c:
            taken |= {o.Name for o in c}
    return [o for o in lines if o.Name not in taken]


def split_by_fan(doc, net_obj) -> list:
    """Si la red automática de un circuito tiene varios grupos de conductos sueltos, cada uno con su
    ventilador (p. ej. dos redes de extracción en la misma planta de garaje), le da a cada grupo su propia
    red automática (Origen = su ventilador). Devuelve las redes nuevas."""
    if not getattr(net_obj, "LineasAuto", False) or getattr(net_obj, "Origen", ""):
        return []
    lines = auto_lines(doc, net_obj)
    comps = line_components(lines)
    if len(comps) < 2:
        return []
    fans = [o for o in doc.Objects if proxy_type(o) in ("RedAire_Source", "RedAire_Recovery")]
    sysk = getattr(net_obj, "SistemaLineas", "") or getattr(net_obj, "TipoRed", "") or ""
    # un ventilador es de una sola red; un recuperador, de una por circuito (cada boca, la suya)
    owned = {getattr(n, "Origen", "") for n in doc.Objects
             if proxy_type(n) == "RedAire_Network" and getattr(n, "Origen", "")
             and ((getattr(n, "SistemaLineas", "") or getattr(n, "TipoRed", "") or "") == sysk
                  or proxy_type(doc.getObject(n.Origen)) != "RedAire_Recovery")}
    with_fan = []
    for c in comps:
        f = next((s for s in fans if s.Name not in owned and _component_of(s, [c], sysk)), None)
        if f is not None:
            with_fan.append(f)
    if len(with_fan) < 2:
        return []
    net_obj.Origen = with_fan[0].Name
    new = []
    for f in with_fan[1:]:
        n = make_auto_network(doc, getattr(net_obj, "SistemaLineas", "") or "")
        n.Origen = f.Name
        for prop in ("TipoRed", "Forma", "Planta"):
            if hasattr(net_obj, prop) and hasattr(n, prop):
                try:
                    setattr(n, prop, getattr(net_obj, prop))
                except Exception:
                    pass
        new.append(n)
    return new


def orphan_fan_networks(doc) -> list:
    """Ventiladores con conductos que no son de ninguna red: p. ej. los extractores del sótano 2 cuando las
    redes de extracción del sótano 1 ya tienen cada una su Origen (y ninguna recoge lo demás del circuito).
    A cada uno le da su red automática (Origen = él, del circuito de sus conductos). Devuelve las nuevas."""
    nets = [n for n in doc.Objects if proxy_type(n) == "RedAire_Network" and getattr(n, "LineasAuto", False)]
    owned = {getattr(n, "Origen", "") for n in nets if getattr(n, "Origen", "")}
    catch_all = {getattr(n, "SistemaLineas", "") or "" for n in nets if not getattr(n, "Origen", "")}
    fans = [o for o in doc.Objects if proxy_type(o) == "RedAire_Source" and o.Name not in owned]
    if not fans:
        return []
    by_sys = {}
    for o in auto_lines(doc):
        by_sys.setdefault(line_system(o), []).append(o)
    new = []
    for sysk, lines in by_sys.items():
        if sysk in catch_all or not any(getattr(n, "SistemaLineas", "") == sysk for n in nets):
            continue            # una red sin Origen del circuito ya las recoge (o se creará la del circuito)
        comps = line_components(lines)
        taken = []                    # grupos de conductos que ya son de una red (con su ventilador)
        for n in nets:
            src = doc.getObject(getattr(n, "Origen", "") or "")
            c = _component_of(src, comps) if src is not None and (getattr(n, "SistemaLineas", "") or "") == sysk \
                else None
            if c:
                taken.append({o.Name for o in c})
        for f in fans:
            c = _component_of(f, comps) if f.Name not in owned else None
            if c is None or any({o.Name for o in c} & t for t in taken):
                continue              # sin conductos, o unidos a los de otra red (dos ventiladores en una red)
            taken.append({o.Name for o in c})
            n = make_auto_network(doc, sysk)
            n.Origen = f.Name
            owned.add(f.Name)
            new.append(n)
    return new


def sync_network(net):
    """Enlaza líneas, terminales y ventilador para que FreeCAD recalcule al cambiarlos."""
    doc = net.Document
    DuctNetwork.add_auto_props(net)
    if net.LineasAuto:
        net.Lineas = auto_lines(doc, net)
    net.Elementos = [o for o in doc.Objects if proxy_type(o) in ITEM_TYPES]


def make_extra_loss(point, dp, name="", doc=None, kind="genérica", length=0.0, method="catálogo",
                    angle=0.0, blades=0):
    """Crea una PerdidaAdicional en point con dp Pa (kind: genérica o tipo de compuerta).

    method distinto de "catálogo": la ΔP sale de SMACNA 1990 Tabla 14-18 (angle, blades).
    """
    doc = doc or App.ActiveDocument
    obj = doc.addObject("Part::FeaturePython", "PerdidaAdicional" if kind == "genérica" else "Compuerta")
    ExtraLoss(obj)
    obj.Perdida = float(dp)
    obj.Tipo = kind
    obj.Longitud = float(length or 0)
    obj.Metodo = method
    obj.Angulo = float(angle or 0)
    obj.Lamas = int(blades or 0)
    if name:
        obj.Descripcion = name
        obj.Label = name
    obj.Placement = App.Placement(App.Vector(point), App.Rotation())
    _view(obj, "RedAire_ExtraLoss.svg", (0.8, 0.2, 0.2))
    return obj


# ----------------------------------------------------------------- medidas fijadas
def _fmt_pt(p):
    """Punto en texto 'x,y,z' (mm enteros) para MedidasFijas."""
    return ",".join(f"{round(c)}" for c in p)


def get_locks(net_obj):
    """Lee MedidasFijas -> {clave de tramo: medida}. Ignora líneas mal escritas."""
    from ..core.model import seg_key
    out = {}
    for line in getattr(net_obj, "MedidasFijas", []) or []:
        try:
            geo, lab = line.split("=", 1)
            a, b = (tuple(float(c) for c in part.split(",")) for part in geo.split(";"))
        except ValueError:
            continue
        out[seg_key(a, b)] = lab.strip()
    return out


def _write_locks(net_obj, locks):
    """Escribe el diccionario de medidas fijas en la propiedad MedidasFijas."""
    net_obj.MedidasFijas = [f"{_fmt_pt(a)};{_fmt_pt(b)}={lab}" for (a, b), lab in sorted(locks.items())]


def set_lock(net_obj, p1, p2, label):
    """Fija (label) o libera (label vacío) la medida de un tramo."""
    from ..core.model import seg_key
    from ..core.section import parse_lock
    DuctNetwork.add_auto_props(net_obj)
    locks = get_locks(net_obj)
    k = seg_key(p1, p2)
    if label and label.strip():
        parse_lock(label)  # valida (también '500x?' / '?x300': una sola cota bloqueada)
        locks[k] = label.strip()
    else:
        locks.pop(k, None)
    _write_locks(net_obj, locks)


@undoable("Fijar medidas")
def lock_all(net_obj):
    """Fija la medida actual de todos los tramos (Actualizar resultados sin redimensionar)."""
    data = RESULTS.get(net_obj.Name)
    if data is None:
        return 0
    from ..core.model import seg_key
    DuctNetwork.add_auto_props(net_obj)
    net, res = data
    locks = get_locks(net_obj)
    for s in res.segments.values():
        if s.section is not None:
            locks[seg_key(net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz)] = s.section.label()
    _write_locks(net_obj, locks)
    return len(locks)


@undoable("Redimensionar")
def clear_locks(net_obj):
    """Borra todas las medidas fijas (Dimensionar todo de nuevo)."""
    DuctNetwork.add_auto_props(net_obj)
    net_obj.MedidasFijas = []


def _view(obj, icon_name, color, network=False):
    """Asigna view provider, icono y color (solo con interfaz gráfica)."""
    if not App.GuiUp:
        return
    from .viewproviders import NetworkViewProvider, SimpleViewProvider
    vp = obj.ViewObject
    (NetworkViewProvider if network else SimpleViewProvider)(vp, icon(icon_name))
    vp.ShapeColor = color
    if network:
        vp.Transparency = 40


# ----------------------------------------------------------------- Recuperador
EQUIP_RESULTS = {}   # nombre del objeto -> core.equipment.RecoveryResult (no persistente)
NET_LINKS = (("RedImpulsion", "impulsion"), ("RedAdmision", "admision"),
             ("RedRetorno", "retorno"), ("RedExpulsion", "expulsion"))


class Recovery(_Proxy):
    """Recuperador de calor de catálogo: une las redes de impulsión, admisión, retorno y expulsión.

    Cada ventilador debe vencer sus dos redes en serie (ver core/equipment.py). Las redes se
    enlazan por propiedad; al crearlo se enlazan solas por su tipo de red.
    """
    TYPE = "RedAire_Recovery"

    def __init__(self, obj):
        super().__init__(obj)
        from ..core import equipment as eq
        add = obj.addProperty
        add("App::PropertyEnumeration", "Familia", GROUP, "Fabricante y serie del catálogo")
        obj.Familia = eq.fan_families("recuperador")
        add("App::PropertyEnumeration", "Modelo", GROUP, "auto = el más pequeño que cumple")
        add("App::PropertyEnumeration", "FiltroImpulsion", GROUP, "Filtración del lado de impulsión")
        add("App::PropertyEnumeration", "FiltroExtraccion", GROUP, "Filtración del lado de extracción")
        for prop, kind in NET_LINKS:
            add("App::PropertyLink", prop, GROUP, f"Red de {kind}")
        add("App::PropertyString", "Estado", "Resultados", "CUMPLE / NO CUMPLE / FUERA DE CURVA / PENDIENTE")
        add("App::PropertyString", "ModeloElegido", "Resultados", "Modelo comprobado")
        add("App::PropertyFloat", "MargenImpulsion", "Resultados", "Pa disponibles sobrantes (impulsión)")
        add("App::PropertyFloat", "MargenExtraccion", "Resultados", "Pa disponibles sobrantes (extracción)")
        for p in ("Estado", "ModeloElegido", "MargenImpulsion", "MargenExtraccion"):
            obj.setEditorMode(p, 1)
        self.add_hours(obj)
        self.update_enums(obj)
        add("App::PropertyString", "Bocas", "Resultados", "Bocas del equipo (punta del cuello): ahí empieza cada red")
        if not hasattr(obj, "AjustarABocas"):
            obj.addProperty("App::PropertyBool", "AjustarABocas", GROUP,
                            "El primer tramo de cada red toma la medida de la boca del equipo; la "
                            "transformación a la medida de la red va en el nudo siguiente").AjustarABocas = True
        obj.setEditorMode("Bocas", 1)

    @staticmethod
    def add_layouts(obj):
        """Versión de bocas (RH, LH…) si la serie las tiene en su catálogo; también en documentos antiguos."""
        from ..core import equipment as eq
        vs = list(eq.families().get(obj.Familia, {}).get("layouts", {}))
        if not hasattr(obj, "VersionBocas"):
            if not vs:
                return
            obj.addProperty("App::PropertyEnumeration", "VersionBocas", GROUP,
                            "Versión del catálogo: en qué lado del equipo van las bocas. Se pide así al fabricante")
        opts = vs or ["única"]
        if list(obj.getEnumerationsOfProperty("VersionBocas") or []) != opts:
            cur = str(getattr(obj, "VersionBocas", "") or "")
            obj.VersionBocas = opts
            obj.VersionBocas = cur if cur in opts else opts[0]

    @staticmethod
    def add_hours(obj):
        """Horas anuales de funcionamiento (RITE tabla 2.4.5.1); también en documentos antiguos."""
        if not hasattr(obj, "HorasFuncionamiento"):
            obj.addProperty("App::PropertyInteger", "HorasFuncionamiento", GROUP,
                            "Horas anuales de funcionamiento: tabla 2.4.5.1 del RITE, de referencia (exigible solo en piscinas climatizadas); 0 = sin definir")

    @staticmethod
    def update_enums(obj):
        """Rellena Modelo y filtros con los de la familia elegida (conserva lo elegido si vale)."""
        from ..core import equipment as eq
        cat = eq.families().get(obj.Familia)
        if not cat:
            return
        for prop, opts in (("Modelo", ["auto"] + sorted(cat["models"], key=lambda m: cat["models"][m]["q_nominal"])),
                           ("FiltroImpulsion", cat["sides"]["impulsion"]),
                           ("FiltroExtraccion", cat["sides"]["extraccion"])):
            cur = getattr(obj, prop, None)
            setattr(obj, prop, list(opts))
            setattr(obj, prop, cur if cur in opts else opts[-1 if prop == "FiltroImpulsion" else 0])
        Recovery.add_layouts(obj)

    def onChanged(self, obj, prop):
        """Al cambiar de familia, cambian los modelos y filtros posibles."""
        if prop == "Familia" and hasattr(obj, "FiltroExtraccion"):
            self.update_enums(obj)

    def execute(self, obj):
        """Comprueba los dos ventiladores con los resultados de las redes enlazadas y dibuja la caja."""
        from ..core import equipment as eq
        nets = {}
        for prop, kind in NET_LINKS:
            n = getattr(obj, prop, None)
            nets[kind] = RESULTS[n.Name][1] if n is not None and n.Name in RESULTS else None
        self.add_hours(obj)
        r = eq.check(obj.Familia, obj.Modelo, obj.FiltroImpulsion, obj.FiltroExtraccion, nets,
                     obj.HorasFuncionamiento or None)
        EQUIP_RESULTS[obj.Name] = r
        obj.Estado = r.status
        obj.ModeloElegido = r.model or ""
        obj.MargenImpulsion = r.fans["impulsion"].margin or 0.0
        obj.MargenExtraccion = r.fans["extraccion"].margin or 0.0
        obj.Shape = recovery_shape(obj, r.model)


def recovery_model_data(obj, model=None) -> dict:
    """Datos de catálogo del modelo del recuperador (el comprobado o el elegido)."""
    from ..core import equipment as eq
    cat = eq.families().get(obj.Familia, {}).get("models", {})
    name = model or (getattr(obj, "ModeloElegido", "") or None) or (obj.Modelo if obj.Modelo != "auto" else None)
    if name not in cat:
        name = min(cat, key=lambda m: cat[m]["q_nominal"]) if cat else None
    return cat.get(name, {}) if name else {}


def recovery_layout(obj) -> dict:
    """Disposición de bocas de la versión elegida ({} = la genérica de core/recovery_geom.py)."""
    from ..core import equipment as eq
    return eq.families().get(obj.Familia, {}).get("layouts", {}).get(str(getattr(obj, "VersionBocas", "") or ""), {})


def placement_angle(obj) -> float:
    """Giro en planta del objeto (grados)."""
    rot = getattr(obj.Placement, "Rotation", None)
    if rot is None or not hasattr(rot, "Angle"):
        return 0.0
    return math.degrees(rot.Angle) * (1 if rot.Axis.z >= 0 else -1)


def recovery_ports(obj, model=None):
    """Bocas del recuperador en coordenadas del documento (core/recovery_geom.py)."""
    from ..core import recovery_geom as rg
    md = recovery_model_data(obj, model)
    ang, b = placement_angle(obj), obj.Placement.Base
    return rg.ports(md.get("size_mm"), md.get("connection"), (b.x, b.y, b.z), ang, recovery_layout(obj) or None,
                    md.get("port_offset_mm"))


def _boca_recuperador(doc, net, ends):
    """(nudo, nombre) del extremo libre que está en una boca de un recuperador; None si no hay uno y solo uno. Los demás
    extremos libres son tapas tras la última rejilla."""
    hits = [(n, f"{o.Label} ({side})") for o in doc.Objects if proxy_type(o) == "RedAire_Recovery"
            for side, p in recovery_ports(o).items() for n in ends if math.dist(net.nodes[n].xyz, p.tip) <= 5.0]
    return hits[0] if len(hits) == 1 else None


def recovery_shape(obj, model=None):
    """Caja del recuperador con sus cuatro bocas (cuellos circulares o rectangulares)."""
    from ..core import recovery_geom as rg
    md = recovery_model_data(obj, model)
    L, W, H = (float(v) for v in (md.get("size_mm") or rg.DEFAULT_SIZE))
    parts = [Part.makeBox(L, W, H, App.Vector(-L / 2, -W / 2, -H / 2))]
    for p in rg.ports(md.get("size_mm"), md.get("connection"), layout=recovery_layout(obj) or None,
                      offset_mm=md.get("port_offset_mm")).values():
        sx = 1 if p.direction[0] > 0 else -1
        x0 = p.face[0]
        if p.shape == "circular":
            c = Part.makeCylinder(p.d / 2, rg.SPIGOT, App.Vector(x0, p.face[1], 0), App.Vector(sx, 0, 0))
        else:
            xa = x0 if sx > 0 else x0 - rg.SPIGOT
            c = Part.makeBox(rg.SPIGOT, p.w, p.h, App.Vector(xa, p.face[1] - p.w / 2, -p.h / 2))
        parts.append(c)
    shape = Part.makeCompound(parts)
    shape.Placement = obj.Placement
    if hasattr(obj, "Bocas"):
        obj.Bocas = rg.ports_text(recovery_ports(obj, model))
    return shape


def make_recovery(point=None, doc=None):
    """Crea un Recuperador en point y enlaza sus redes por tipo (si hay una de cada)."""
    doc = doc or App.ActiveDocument
    obj = doc.addObject("Part::FeaturePython", "Recuperador")
    Recovery(obj)
    obj.Placement = App.Placement(App.Vector(point or App.Vector()), App.Rotation())
    link_recovery(obj)
    _view(obj, "RedAire_Recovery.svg", (0.55, 0.6, 0.65))
    return obj


COLLAR_MM = 300.0    # mm, criterio: tramo del cuello con la medida de la boca antes de la transformación


def add_flex_props(obj):
    """Propiedades de la conexión flexible a difusores (también en ficheros antiguos)."""
    if not hasattr(obj, "FlexibleDifusores"):
        obj.addProperty("App::PropertyBool", "FlexibleDifusores", GROUP,
                        "Conexión flexible (tipo Biflex) de la derivación a cada difusor: RITE IT 1.3.4.2.10.3 "
                        "(máx. 1,5 m), pérdidas ASHRAE con compresión")
    if not hasattr(obj, "CompresionFlexible"):
        obj.addProperty("App::PropertyFloat", "CompresionFlexible", GROUP,
                        "Compresión del flexible en % (criterio: 4 %, ASHRAE Duct Systems Design Guide 2019 pág. 33)")
        obj.CompresionFlexible = 4.0
    if not hasattr(obj, "CodoClimaver"):
        from ..core.climaver import ELBOW_TYPES
        obj.addProperty("App::PropertyEnumeration", "CodoClimaver", GROUP,
                        "Codo CLIMAVER por el Método del Tramo Recto: redondo (K 0,75) o de tres piezas (K 0,60), "
                        "manual CLIMAVER 2026 anexo III, tabla 2 p. 105")
        obj.CodoClimaver = list(ELBOW_TYPES)
        obj.CodoClimaver = "tres piezas"         # Método del Tramo Recto (manual CLIMAVER)
    if not hasattr(obj, "EjeGuia"):
        obj.addProperty("App::PropertyEnumeration", "EjeGuia", GROUP,
                        "Eje guía del trazado: la línea dibujada es el eje (centro) o la cara de arriba o de abajo "
                        "del conducto, que se mantiene en toda la red; las reducciones salen excéntricas")
        obj.EjeGuia = list(GUIDES)
        obj.EjeGuia = "centro"
    if not hasattr(obj, "RegistrosLimpieza"):
        obj.addProperty("App::PropertyBool", "RegistrosLimpieza", GROUP,
                        "Registros de inspección y limpieza automáticos según UNE-EN 12097 (4.3 y 4.4: "
                        "junto a compuertas y componentes, cada 7,5 m, 2.º cambio de sección o de dirección)")
        obj.RegistrosLimpieza = True
    if not hasattr(obj, "RegistroLejosRejilla"):
        obj.addProperty("App::PropertyFloat", "RegistroLejosRejilla", GROUP,
                        "Sin registro a menos de estos metros de una rejilla (se quita la rejilla para inspeccionar), "
                        "si no hay una compuerta por medio; 0 = no se aplica. En gimnasios nace en 2,5 m")


def equipment_collars(net_obj, lines):
    """Tramo de arranque en la boca de un recuperador enlazado: los primeros ``COLLAR_MM`` de la
    línea que sale de la boca (o la mitad si es más corta) llevan la medida de la boca (Ø315,
    570x375...); en el nudo siguiente el cálculo pone la transformación a la medida de la red, con
    su ΔP, medición, 3D, BC3 e IFC. Devuelve ({clave de tramo: medida}, [puntos de corte])."""
    from ..core.model import seg_key
    doc = getattr(net_obj, "Document", None)
    locks, cuts = {}, []
    if doc is None:
        return locks, cuts
    for rec in doc.Objects:
        if proxy_type(rec) != "RedAire_Recovery" or not getattr(rec, "AjustarABocas", True):
            continue
        for prop, kind in NET_LINKS:
            linked = getattr(rec, prop, None)
            if linked is None or linked.Name != net_obj.Name:      # los envoltorios de FreeCAD no son «is»
                continue
            p = recovery_ports(rec).get(kind)
            if p is None:
                continue
            label = f"Ø{p.d:.0f}" if p.shape == "circular" else f"{p.w:.0f}x{p.h:.0f}"
            for a, b in lines:
                for e, o in ((a, b), (b, a)):
                    if sum((x - y) ** 2 for x, y in zip(e, p.tip)) > 25.0 ** 2:
                        continue
                    L = math.dist(e, o)
                    if L < 1.0:
                        continue
                    d = min(COLLAR_MM, L / 2)
                    c = tuple(x + (y - x) * d / L for x, y in zip(e, o))
                    cuts.append(c)
                    locks[seg_key(e, c)] = label
    return locks, cuts


def start_lines(obj, sides=None, length: float = 600.0):
    """Arranque de red en las bocas del recuperador: una línea de ``length`` mm desde la punta de
    cada cuello, hacia fuera y con su circuito, para seguir trazando desde ahí."""
    doc = obj.Document
    made = []
    for side, p in recovery_ports(obj).items():
        if sides is not None and side not in sides:
            continue
        a = App.Vector(*p.tip)
        b = a + App.Vector(*p.direction) * float(length)
        o = doc.addObject("Part::Feature", f"Arranque_{side}")
        o.Shape = Part.LineSegment(a, b).toShape()
        o.Label = f"Arranque {SYSTEM_LABELS.get(side, side)}"
        tag_line(o, side)
        made.append(o)
    return made


def _own_fan(net, rec) -> bool:
    """La red ya sale de otro ventilador (p. ej. la extracción exclusiva del basuras): no es del recuperador."""
    o = net.Document.getObject(str(getattr(net, "Origen", "") or "")) if getattr(net, "Origen", "") else None
    if o is not None and proxy_type(o) == "RedAire_Recovery":
        return o.Name != rec.Name                   # varias redes del circuito: cada una es de su recuperador
    if o is None:                                   # red automática de un solo ventilador: el de su último cálculo
        o = getattr(getattr(net, "Proxy", None), "_source_obj", None)
    if o is None:                                   # sin calcular: un ventilador del circuito ya colocado
        sys_ = getattr(net, "SistemaLineas", "") or getattr(net, "TipoRed", "")
        o = next((x for x in net.Document.Objects if proxy_type(x) == "RedAire_Source"
                  and str(getattr(x, "FuncionGaraje", "")) == {"extraccion": "extractor", "admision": "impulsor"}
                  .get(sys_, "-")), None)
    return o is not None and o is not rec and proxy_type(o) != "RedAire_Recovery"


def link_recovery(obj):
    """Enlaza las redes vacías por su TipoRed (retorno o extracción para el lado de extracción)."""
    doc = obj.Document
    nets = [n for n in doc.Objects if proxy_type(n) == "RedAire_Network"]
    want = {"RedImpulsion": ("impulsion",), "RedAdmision": ("admision",),
            "RedRetorno": ("retorno", "extraccion"), "RedExpulsion": ("expulsion",)}
    for prop, kinds in want.items():
        if getattr(obj, prop, None) is None:
            cands = [n for n in nets if getattr(n, "TipoRed", "") in kinds and not _own_fan(n, obj)]
            if len(cands) == 1:
                setattr(obj, prop, cands[0])
