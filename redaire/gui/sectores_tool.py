# SPDX-License-Identifier: GPL-3.0-or-later
"""«Sectores de incendio»: propone sobre el plano de la planta los sectores, los locales de riesgo especial, las escaleras y
los vestíbulos, y el técnico los confirma (cálculo en ``core/sectores.py``).

- **Propone, no decide**: la sectorización es del proyecto. Lo que el plano no dice se pregunta en el cuadro: datos del
  edificio, cuartos sin rótulo, cuartos que el DB-SI no clasifica (dentro del sector o aparte, y con qué EI) y puertas que
  dan a algo que no se reconoce (¿un vestíbulo?). Lo que quede sin contestar se guarda en *Dudas*.
- Cada zona es un objeto ``RedAire_FireZone`` con sus recintos y sus paredes con EI. Al volver a abrir el cuadro se
  conserva lo elegido.
- Sus paredes cuentan como muros de sector en «Sectorización: compuertas cortafuegos» (:func:`sector_walls`); van al DXF
  (capa RA_SECTORES) y al IFC (IfcSpatialZone FIRESAFETY).
"""
from __future__ import annotations

import copy
import json
import math
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Tuple

import FreeCAD as App
import Part

from ..core import arq
from ..core import plano_locales as PL
from ..core import sectores as S
from ..core.trazar_local import Duda
from ..ifc_post import ZONA_RGB as COLOR
from . import objects
from .qt import QtCore, QtWidgets

TYPE = "RedAire_FireZone"
CMD = "RedAire_FireSectors"
PROP = "DatosIncendio"
TITULO = "RedAire · Sectores de incendio"
#: cómo se compartimenta una zona: (dentro del sector que la rodea, EI que pone el técnico)
MODOS: List[Tuple[str, bool, int]] = [("Según la norma", False, 0), ("Dentro del sector que lo rodea", True, 0)] + \
    [(f"Aparte, EI {n}", False, n) for n in S.EI_ELEGIBLES]
SI_NO = [("(sin decir)", None), ("Sí", True), ("No", False)]


# ------------------------------------------------------------------ objeto
class FireZone(objects._Proxy):
    """Sector, local de riesgo especial, escalera o vestíbulo de una planta."""
    TYPE = TYPE

    def __init__(self, obj):
        super().__init__(obj)
        g = "Sector de incendio"
        for t, n, ayuda in (
                ("String", "Planta", "Planta a la que pertenece"), ("String", "Uso", "Uso de la zona"),
                ("String", "Clase", "Sector, riesgo especial, escalera, vestíbulo…"),
                ("String", "Nivel", "Riesgo especial: bajo, medio o alto (DB-SI, SI 1, tabla 2.1)"),
                ("String", "Resistencia", "EI de sus paredes y techos; PENDIENTE si falta un dato"),
                ("String", "PuertasEI", "Puertas que pide la norma"),
                ("Bool", "Vestibulo", "Necesita vestíbulo de independencia"),
                ("String", "Sector", "Sector del edificio al que pertenece; el mismo nombre en varias plantas es un solo sector"),
                ("Float", "SuperficieUtil", "m²"), ("Float", "SuperficieConstruida", "m², útil más tabiques (aproximada)"),
                ("Bool", "Confirmado", "El técnico ha confirmado el uso"),
                ("String", "Motivo", "Por qué"), ("String", "Fuente", "Norma de la que sale"),
                ("StringList", "Dudas", "Lo que queda por decidir o comprobar"),
                ("String", "Recintos", "Contornos (interno)"), ("String", "Limites", "Paredes con EI (interno)"),
                ("String", "Elegido", "Lo que ha elegido el técnico (interno)")):
            obj.addProperty(f"App::Property{t}", n, g, ayuda)
            obj.setEditorMode(n, 2 if "(interno)" in ayuda else 1)
        obj.addProperty("App::PropertyBool", "RedAirePlantilla", "RedAire", "Dibujo auxiliar (no es eje)")
        obj.RedAirePlantilla = True

    def execute(self, obj):
        """Una cara por recinto, sin los que tiene dentro."""
        caras = []
        for r in recintos(obj):
            try:
                c = _cara(r["contorno"], r["z"])
                if r["huecos"]:
                    c = c.cut(Part.makeCompound([_cara(h, r["z"]) for h in r["huecos"]]))
            except Exception:                        # contorno que se cruza: al menos su línea
                c = _linea(r["contorno"], r["z"])
            caras.append(c)
        if caras:
            obj.Shape = Part.makeCompound(caras)


def _linea(pts, z):
    v = [App.Vector(x, y, z) for x, y in pts]
    return Part.makePolygon(v + [v[0]])


def _cara(pts, z):
    return Part.Face(_linea(pts, z))


def recintos(obj) -> List[dict]:
    """[{contorno, huecos, z, nombre}] de la zona, en coordenadas del modelo."""
    try:
        return json.loads(obj.Recintos or "[]")
    except ValueError:
        return []


def limites(obj) -> List[list]:
    """[[x0, y0, x1, y1, zona del otro lado o '', EI]] de la zona."""
    try:
        return json.loads(obj.Limites or "[]")
    except ValueError:
        return []


def _elegido(obj) -> dict:
    try:
        return json.loads(obj.Elegido or "{}")
    except ValueError:
        return {}


def zonas_de(doc, planta=None) -> list:
    """Zonas de incendio del documento, o de una planta."""
    return [o for o in doc.Objects if objects.proxy_type(o) == TYPE and (planta is None or o.Planta == planta.Label)]


def codigo(obj) -> str:
    """«S-1», «R-2»… de su rótulo."""
    return (obj.Label or "").split(" ")[0]


# ------------------------------------------------------------------ leer
@dataclass
class Lectura:
    """Lo leído de una planta, en coordenadas del modelo, antes de que el técnico decida."""
    planta: object
    salas: List[S.Sala]
    puertas: List[S.Puerta]
    zonas: List[S.Zona]                          # agrupadas, sin evaluar
    datos: S.Datos
    capas: str = ""
    confirmadas: bool = False                    # el técnico ya aceptó qué es cada capa
    dibujos: int = 1                             # cuántos dibujos separados trae el plano
    entre_plantas: object = None                 # ¿los sectores siguen en otras plantas? None = sin decir
    varias_plantas: bool = False
    con: Dict[int, int] = field(default_factory=dict)        # {zona: zona con la que va}
    confirmado: Dict[int, bool] = field(default_factory=dict)


def _guardado(f) -> dict:
    try:
        return json.loads(getattr(f, PROP, "") or "{}")
    except ValueError:
        return {}


def _datos_de(doc, f) -> S.Datos:
    """Lo que ya se dijo en esta planta; lo del edificio, de cualquier otra. Bajo rasante se propone por la cota."""
    from . import floors
    d = _guardado(f).get("datos")
    if d:
        return S.Datos(**d)
    otra = next((x["datos"] for x in map(_guardado, floors.floors(doc)) if x.get("datos")), {})
    return S.Datos(otra.get("uso_principal", ""), float(f.Cota) < -1.0, otra.get("altura_evacuacion_m"), otra.get("rociadores"),
                   floors.altura_libre(f) / 1000.0)


def _nucleos(d, roles) -> list:
    """Escaleras, ascensores y patinillos dibujados, si esta versión los reconoce (core/alinear.py)."""
    try:
        from ..core import alinear
        return [(n.tipo, n.centro) for n in alinear.rasgos(d, roles).nucleos]
    except Exception:
        return []


def leer(doc, planta=None, elige_dibujo=None) -> Lectura:
    """Lee el plano de la planta y propone sus zonas. ``elige_dibujo([m²…])`` → índice, si el plano trae varios dibujos
    separados. Lanza :class:`Duda` si no hay plano o no sale ningún recinto."""
    from . import arq_tool, floors, zone_tool
    fls = floors.floors(doc)
    f = planta or (fls[0] if len(fls) == 1 else floors.work_floor(doc, ask=False))
    if f is None or not arq_tool.has_plan(f):
        raise Duda("No hay plano que leer: carga el DXF, DWG o PDF de la planta en «Plantas».")
    d = arq_tool.drawing(f)
    roles, ok = arq_tool.roles_of(f, d)
    k = float(getattr(f, "Escala", 1.0) or 1.0)
    todas, como = arq.boundary_layers(d, roles)
    muros = [p for n in todas for p in d.layers.get(n, [])]
    cajas_m = [S.Sala(0, p).caja for p in muros if p]
    if cajas_m:
        lado = k * max(max(c[2] for c in cajas_m) - min(c[0] for c in cajas_m), max(c[3] for c in cajas_m) - min(c[1] for c in cajas_m))
        if lado < 2000.0:
            raise Duda(f"El plano mide {lado / 1000:.2f} m de lado: mira en «Plantas» las unidades con que se cargó.".replace(".", ",", 1))
    sup = [p for n, r in roles.items() if r == "superficies" for p in d.layers.get(n, [])]
    rs = PL.recintos(sup, 0.0, 1.0 / k ** 2) if sup else []
    if rs:
        como = "capas de superficies"
    else:
        rs = [r for r in PL.recintos(muros, 0.0, 1.0 / k ** 2)]
    en_dxf = [r.contorno for r in rs]
    contornos = [arq_tool.to_model(f, c) for c in en_dxf]
    idx = [i for i, c in enumerate(contornos) if not S.es_pared(c)]
    if not idx:
        raise Duda("En el plano no se cierra ningún recinto. Mira en «Reconocer plano» qué capas son los muros, las puertas y los "
                   "contornos de superficie.")
    grupos = [[idx[i] for i in g] for g in S.dibujos([contornos[i] for i in idx])]
    previas = [r["contorno"] for o in zonas_de(doc, f) for r in recintos(o)] + \
        [[(p.x, p.y) for p in z.Puntos] for z in zone_tool.zones_of(doc, f)]
    cual = 0
    if len(grupos) > 1:
        ya = [sum(1 for c in previas if any(arq.point_in_polygon(PL.punto_dentro(c), contornos[i]) for i in g)) for g in grupos]
        if max(ya):
            cual = ya.index(max(ya))
        elif elige_dibujo is not None:
            cual = elige_dibujo([(S.Sala(0, contornos[g[0]]).caja[0], max(arq.polygon_area(contornos[i]) for i in g) / 1e6)
                                 for g in grupos])
            if cual is None:
                raise Duda("")
    sale = grupos[cual]
    contornos, en_dxf = [contornos[i] for i in sale], [en_dxf[i] for i in sale]
    cajas = [S.Sala(0, c).caja for c in contornos]
    caja = (min(c[0] for c in cajas) - 3000, min(c[1] for c in cajas) - 3000, max(c[2] for c in cajas) + 3000,
            max(c[3] for c in cajas) + 3000)

    def cae(p):
        return caja[0] <= p[0] <= caja[2] and caja[1] <= p[1] <= caja[3]
    nombres = [PL.nombre_en(c, d.texts, roles) for c in en_dxf]
    hojas = [q for n, r in roles.items() if r in ("puertas", "ventanas") for p in d.layers.get(n, []) if len(p) > 2
             for q in [arq_tool.to_model(f, p)] if cae(q[0])]
    plazas = [q for q in arq_tool.to_model(f, arq.count_parking(d, roles).plazas) if cae(q)]
    nucleos = [(t, arq_tool.to_model(f, [c])[0]) for t, c in _nucleos(d, roles)]

    def recinto_en(p):
        q, m = arq_tool.to_dxf(f, [p])[0], 5000.0 / k      # solo lo de alrededor: el plano entero tarda segundos por puerta
        cerca = [pl for pl, c in zip([p for p in muros if p], cajas_m)
                 if c[0] <= q[0] + m and q[0] - m <= c[2] and c[1] <= q[1] + m and q[1] - m <= c[3]]
        reg = arq.region_at(cerca, q, 10000.0 / k, 10000.0 / k)
        return arq_tool.to_model(f, reg.outline) if reg is not None else None
    salas = S.salas_de(contornos, nombres)
    nuevos = S.recupera(S.puertas_de(hojas, salas), salas, recinto_en)
    datos = _datos_de(doc, f)
    salas = S.salas_de(contornos + nuevos, nombres + [""] * len(nuevos))
    puertas = S.puertas_de(hojas, salas)
    _recuerda_usos(doc, f, salas)
    S.reconoce(salas, puertas, plazas, nucleos)
    lec = Lectura(f, salas, puertas, S.agrupa(salas, puertas), datos, como, ok, len(grupos), _guardado(f).get("entre_plantas"),
                  len(fls) > 1)
    for p in puertas:                                # lo que ya se dijo de las puertas a algo sin reconocer
        for x, y, dice in _guardado(f).get("puertas", []):
            if p.sala is not None and math.dist(p.punto, (x, y)) < 300.0:
                p.dice = dice if dice in S.DETRAS else ""
    _recuerda_zonas(doc, f, lec)
    return lec


def _recuerda_usos(doc, f, salas) -> None:
    """El uso de los recintos que el técnico ya confirmó en esta planta."""
    for o in zonas_de(doc, f):
        e = _elegido(o)
        if not e.get("confirmado") and not e.get("cambiado"):
            continue
        for r in recintos(o):
            n = S.sala_en(PL.punto_dentro(r["contorno"]), salas)
            for s in salas:
                if s.n == n and e.get("uso") in S.USOS:
                    s.uso, s.porque = e["uso"], "lo ha dicho el técnico"


def _recuerda_zonas(doc, f, lec: Lectura) -> None:
    """Vuelve a poner en cada zona lo elegido: compartimentación, dato, con cuál va y si está confirmada."""
    de, previas = {k: z for z in lec.zonas for k in z.salas}, []
    for o in zonas_de(doc, f):
        e, zs = _elegido(o), []
        for r in recintos(o):
            z = de.get(S.sala_en(PL.punto_dentro(r["contorno"]), lec.salas))
            if z is not None and z not in zs:
                zs.append(z)
        zs = [z for z in zs if z.uso == e.get("uso", z.uso)]
        if zs:
            previas.append((e, zs))
    num: Dict[int, int] = {}                         # los números no cambian: pueden estar ya en un plano entregado
    for e, zs in previas:
        if e.get("n") and e["n"] not in num.values() and zs[0].n not in num:
            num[zs[0].n] = e["n"]
    libre = iter(i for i in range(1, 10 ** 6) if i not in num.values())
    for z in lec.zonas:
        z.n = num[z.n] if z.n in num else next(libre)
    for e, zs in previas:
        for z in zs:
            z.dentro, z.ei_tecnico, z.dato = bool(e.get("dentro")), int(e.get("ei", 0)), float(e.get("dato", 0.0))
            lec.confirmado[z.n] = bool(e.get("confirmado"))
            if z is not zs[0]:
                lec.con[z.n] = zs[0].n


def evalua(lec: Lectura) -> List[S.Zona]:
    """Las zonas con lo elegido hasta ahora, evaluadas. No cambia la lectura."""
    salas = copy.deepcopy(lec.salas)
    por = {s.n: s for s in salas}
    zs = copy.deepcopy(lec.zonas)
    for z in zs:
        for k in z.salas:
            por[k].uso = z.uso
            if lec.confirmado.get(z.n):
                por[k].supuesto = False
    uso = {z.n: z.uso for z in zs}
    zs = S.une(zs, {a: b for a, b in lec.con.items() if uso.get(a) == uso.get(b)})
    return S.evalua(zs, salas, lec.puertas, lec.datos)


# ------------------------------------------------------------------ crear
def _sector(z: S.Zona, lec: Lectura) -> str:
    if z.clase != "sector":
        return ""
    if not lec.varias_plantas or lec.entre_plantas:
        return S.USOS[z.uso]
    return f"{S.USOS[z.uso]} · {lec.planta.Label}" if lec.entre_plantas is False else ""


def crear(doc, lec: Lectura) -> str:
    """Crea o pone al día las zonas de la planta con lo elegido. Devuelve lo hecho y lo que queda en duda."""
    f, zs = lec.planta, evalua(lec)
    por, nombre = {s.n: s for s in lec.salas}, {z.n: z for z in zs}
    lims: Dict[int, list] = {}
    for x in S.limites(zs, lec.salas):
        lims.setdefault(x.zona, []).append([round(v, 1) for v in (*x.a, *x.b)] + [
            nombre[x.otra].nombre if x.otra is not None else "", x.ei])
    z0 = float(f.Cota) + 8.0
    libres = zonas_de(doc, f)

    def huecos(s):
        """Contornos que hay dentro de la sala, sin repetir los que están dentro de otro."""
        dentro = [o for o in lec.salas if o is not s and o.bruta < s.bruta and s.contiene(PL.punto_dentro(o.contorno))]
        return [o.contorno for o in dentro if not any(q is not o and q.bruta > o.bruta and q.contiene(PL.punto_dentro(o.contorno))
                                                     for q in dentro)]
    hechas = []
    objects.begin(doc, "Sectores de incendio")
    try:
        if not hasattr(f, PROP):
            f.addProperty("App::PropertyString", PROP, "RedAire", "Datos del edificio para los sectores de incendio (interno)")
            f.setEditorMode(PROP, 2)
        setattr(f, PROP, json.dumps({
            "datos": asdict(lec.datos), "entre_plantas": lec.entre_plantas,
            "puertas": [[round(p.punto[0], 1), round(p.punto[1], 1), p.dice] for p in lec.puertas if p.sala and p.dice]},
            ensure_ascii=False))
        orig = {z.n: z for z in lec.zonas}
        for z in zs:
            mayor = max((por[k] for k in z.salas), key=lambda s: s.neta)
            p = PL.punto_dentro(mayor.contorno)
            o = next((o for o in libres if any(
                arq.point_in_polygon(p, r["contorno"]) and not any(arq.point_in_polygon(p, h) for h in r["huecos"])
                for r in recintos(o))), None)
            if o is not None:
                libres.remove(o)                     # se reutiliza: así conserva su GlobalId en el IFC
            else:
                o = doc.addObject("Part::FeaturePython", "ZonaIncendio")
                FireZone(o)
                objects._view(o, "RedAire_FireSectors.svg", COLOR[z.clase])
            o.Label = f"{z.nombre} · {f.Label}"       # con la planta: FreeCAD no admite dos rótulos iguales
            o.Planta, o.Uso, o.Clase, o.Nivel = f.Label, S.USOS[z.uso] if z.uso else "", z.clase, z.nivel
            o.Resistencia, o.PuertasEI, o.Vestibulo = z.resistencia, z.puertas, z.vestibulo
            o.SuperficieUtil, o.SuperficieConstruida = round(z.util_m2, 2), round(z.construida_m2, 2)
            o.Confirmado, o.Motivo, o.Fuente = bool(lec.confirmado.get(z.n)), z.porque, z.fuente
            o.Sector = _sector(z, lec)
            o.Dudas = z.dudas + (["di si es el mismo sector que el de otras plantas"] if z.clase == "sector" and not o.Sector else [])
            o.Recintos = json.dumps([{"nombre": por[k].nombre, "z": z0, "contorno": [[round(c, 1) for c in q] for q in
                                                                                  por[k].contorno],
                                      "huecos": [[[round(c, 1) for c in q] for q in h] for h in huecos(por[k])]}
                                     for k in z.salas], ensure_ascii=False)
            o.Limites = json.dumps(lims.get(z.n, []), ensure_ascii=False)
            o.Elegido = json.dumps({"n": z.n, "uso": z.uso, "dentro": z.dentro, "ei": z.ei_tecnico, "dato": z.dato,
                                    "confirmado": bool(lec.confirmado.get(z.n)),
                                    "cambiado": any(por[k].uso != orig[z.n].uso for k in z.salas)})
            try:
                o.ViewObject.ShapeColor, o.ViewObject.Transparency = COLOR[z.clase], 60
                o.ViewObject.LineColor, o.ViewObject.LineWidth = tuple(c * 0.6 for c in COLOR[z.clase]), 3.0
            except Exception:
                pass
            o.Proxy.execute(o)
            hechas.append(o)
        for o in libres:                             # zonas de antes que ya no están
            doc.removeObject(o.Name)
        doc.recompute()
    except Exception:
        objects.end(doc, ok=False)
        raise
    objects.end(doc)
    try:
        from . import guide_panel
        guide_panel.refresh()
    except Exception:
        pass
    return resumen(doc, f, hechas)


def resumen(doc, f, zs) -> str:
    """Las zonas de la planta en palabras, con lo que queda en duda y el total de cada sector que sigue en otras plantas."""
    out = [f"{f.Label}: {len(zs)} zonas. {S.AVISO}"]
    for o in zs:
        t = f"{o.Label}: {o.SuperficieUtil:.0f} m² útiles"
        t += f", riesgo especial {o.Nivel}" if o.Clase == "riesgo" else ""
        out.append(t + (f", {o.Resistencia}" if o.Resistencia else "") + ".")
        out += [f"    ? {d}" for d in o.Dudas]
    tot: Dict[str, list] = {}
    for o in zonas_de(doc):
        if o.Sector:
            tot.setdefault(o.Sector, []).append(o)
    out += [f"Sector {n}: {sum(o.SuperficieConstruida for o in os):.0f} m² en {len(os)} plantas." for n, os in tot.items()
            if len({o.Planta for o in os}) > 1]
    out.append("Los forjados no salen de una planta: marca los que separan sectores en «ForjadoSectoriza», en la planta.")
    return "\n".join(out)


# ------------------------------------------------------------------ para las demás herramientas
def sector_walls(doc, notes=None) -> list:
    """Paredes con EI de las zonas para «Compuertas cortafuegos»: [(nombre, polilínea, z0, z1, resistencia)]. Las que dan a algo
    sin reconocer (puede ser la calle o el terreno) no se cruzan: se dice cuántos metros son."""
    from . import floors
    out, notes = [], notes if notes is not None else []
    fls = floors.floors(doc)
    for f in fls:
        arriba = [float(g.Cota) for g in fls if float(g.Cota) > float(f.Cota) + 1.0]
        z0 = float(f.Cota) - 5.0
        z1 = min(arriba) - 5.0 if arriba else float(f.Cota) + (floors.altura_libre(f) or 3000.0)
        fuera = 0.0
        for o in zonas_de(doc, f):
            for x0, y0, x1, y1, otra, ei in limites(o):
                if not otra:
                    fuera += math.dist((x0, y0), (x1, y1)) / 1000
                    continue
                out.append((f"pared entre {o.Label} y {otra}", [(x0, y0), (x1, y1)], z0, z1, f"EI {ei}" if ei else ""))
        if fuera:
            notes.append(f"{f.Label}: {fuera:.0f} m de pared de los sectores dan a algo que el plano no deja reconocer. Si no es la "
                         "calle o el terreno, comprueba a mano los conductos que la crucen")
    return out


def _centro(o):
    """Un punto de dentro del recinto mayor de la zona, para su marca."""
    rs = recintos(o)
    r = max(rs, key=lambda r: arq.polygon_area(r["contorno"]), default=None)
    if r is None:
        return None
    p = PL.punto_dentro(r["contorno"])
    if not any(arq.point_in_polygon(p, h) for h in r["huecos"]):
        return p
    xs, ys = [q[0] for q in r["contorno"]], [q[1] for q in r["contorno"]]
    for i in range(1, 20):                           # el centro cae en un núcleo: otro punto del recinto
        for j in range(1, 20):
            q = (min(xs) + (max(xs) - min(xs)) * j / 20, min(ys) + (max(ys) - min(ys)) * i / 20)
            if arq.point_in_polygon(q, r["contorno"]) and not any(arq.point_in_polygon(q, h) for h in r["huecos"]):
                return q
    return p


def extras(doc) -> list:
    """Las zonas para el plano DXF: sus paredes con EI, o su contorno si no tienen, y su marca."""
    from ..core import plan_extras as px
    out = []
    for o in zonas_de(doc):
        rs = recintos(o)
        e = _elegido(o)
        if not rs or e.get("dentro") or e.get("uso") == "sin_riesgo":       # es parte del sector que la rodea
            continue
        ls = [[(a, b), (c, d)] for a, b, c, d, _o, _e in limites(o)]
        pls = ls or [[tuple(p) for p in r["contorno"]] + [tuple(r["contorno"][0])] for r in rs]
        dato = ", ".join(t for t in (o.Uso or "uso por decir", f"riesgo {o.Nivel}" if o.Clase == "riesgo" else "", o.Resistencia,
                                     f"{o.SuperficieUtil:.0f} m² útiles", "con dudas por resolver" if o.Dudas else "") if t)
        out.append(px.Extra("sector", rs[0]["z"], pls, closed=False, at=_centro(o),
                            mark=f"{codigo(o)} {o.Resistencia}".strip(), data=dato))
    return out


def solido(doc, o):
    """Volumen de la zona para el IFC: sus recintos con la altura libre de su planta (sin ella, hasta la de encima; 3 m si no
    hay), como los demás espacios."""
    from . import floors
    f = next((x for x in floors.floors(doc) if x.Label == o.Planta), None)
    h = floors.altura_libre(f) if f is not None else 0.0
    if h <= 0:
        arriba = [float(g.Cota) for g in floors.floors(doc) if f is not None and float(g.Cota) > float(f.Cota) + 1.0]
        h = min(arriba) - float(f.Cota) if arriba else 3000.0
    if getattr(o, "Shape", None) is None or not o.Shape.Faces:
        o.Proxy.execute(o)
    return Part.makeCompound([c.extrude(App.Vector(0, 0, h)) for c in o.Shape.Faces])


def datos_ifc(o) -> dict:
    """Lo que lleva cada zona en el IFC."""
    return {"Planta": o.Planta, "Codigo": codigo(o), "Uso": o.Uso or "PENDIENTE", "ClaseIncendio": o.Clase, "RiesgoEspecial": o.Nivel,
            "FireRating": o.Resistencia, "Puertas": o.PuertasEI, "VestibuloIndependencia": "Sí" if o.Vestibulo else "No",
            "SectorIncendio": o.Sector, "Area_m2": float(o.SuperficieUtil), "AreaConstruida_m2": float(o.SuperficieConstruida),
            "Estado": "Confirmado por el técnico" if o.Confirmado else "Propuesta sin confirmar", "Motivo": o.Motivo,
            "Norma": o.Fuente, "Dudas": "; ".join(o.Dudas)}


# ------------------------------------------------------------------ cuadro
class Cuadro(QtWidgets.QDialog):
    """Datos del edificio, las zonas propuestas y las puertas que dan a algo sin reconocer. Cada cambio recalcula."""
    COLS = ["Zona", "Qué es", "Va con", "m² útiles", "Compartimentación", "kW, kVA o m³", "Pide la norma", "Confirmo", "Dudas"]

    def __init__(self, doc, lec: Lectura, parent=None):
        super().__init__(parent)
        from .whatsthis import add_help
        self.lec, self._lleno = lec, False
        self.setWindowTitle(f"{TITULO} · {lec.planta.Label}")
        self.resize(1280, 700)
        lay = QtWidgets.QVBoxLayout(self)
        info = QtWidgets.QLabel(
            f"Esto es lo que propongo, con el contorno de las {lec.capas}; los números están en la vista. Di qué es lo que está en "
            "amarillo y corrige lo que no sea. Lo que no contestes queda apuntado como duda. " + S.AVISO
            + ("" if lec.confirmadas else " Las capas del plano aún no están confirmadas: hazlo en «Reconocer plano»."))
        info.setWordWrap(True)
        lay.addWidget(info)
        d, fila = lec.datos, QtWidgets.QHBoxLayout()
        self.uso = self._lista([(S.USOS[k], k) for k in ("",) + tuple(S.SECTOR_MAX)], d.uso_principal)
        self.bajo = self._lista(SI_NO, d.bajo_rasante)
        self.bajo.setToolTip("Lo propongo por la cota de la planta: cámbialo si no es así.")
        self.roc = self._lista(SI_NO, d.rociadores)
        self.evac = self._num(d.altura_evacuacion_m if d.altura_evacuacion_m is not None else -1.0, -1.0, 200.0, " m")
        self.libre = self._num(d.altura_libre_m, 0.0, 30.0, " m")
        self.sigue = self._lista(SI_NO, lec.entre_plantas)
        self.sigue.setToolTip("Por ejemplo, un garaje de varias plantas unidas por la rampa es un solo sector.")
        campos = [("Uso principal del edificio", self.uso), ("Planta bajo rasante", self.bajo),
                  ("Altura de evacuación del edificio", self.evac), ("Rociadores en todo el sector", self.roc),
                  ("Altura libre de la planta", self.libre)]
        if lec.varias_plantas:
            campos.append(("Los sectores siguen en otras plantas", self.sigue))
        for t, w in campos:
            c = QtWidgets.QVBoxLayout()
            e = QtWidgets.QLabel(t)
            e.setWordWrap(True)
            c.addWidget(e)
            c.addWidget(w)
            fila.addLayout(c)
        lay.addLayout(fila)
        self.tab = QtWidgets.QTableWidget(len(lec.zonas), len(self.COLS))
        self.tab.setHorizontalHeaderLabels(self.COLS)
        self.tab.verticalHeader().setVisible(False)
        self.tab.setWordWrap(True)
        for c, w in enumerate((55, 210, 90, 65, 210, 85, 190, 65, 200)):
            self.tab.setColumnWidth(c, w)
        self.tab.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.tab, 3)
        self.filas = []
        for i, z in enumerate(lec.zonas):
            uso = self._lista([(t, k) for k, t in S.USOS.items()], z.uso)
            con, modo = QtWidgets.QComboBox(), self._lista([(t, (a, n)) for t, a, n in MODOS], (z.dentro, z.ei_tecnico))
            dato, si = self._num(z.dato, 0.0, 100000.0, ""), QtWidgets.QCheckBox()
            si.setChecked(bool(lec.confirmado.get(z.n)))
            for c, w in ((1, uso), (2, con), (4, modo), (5, dato), (7, si)):
                self.tab.setCellWidget(i, c, w)
            con.currentIndexChanged.connect(self.cambia)
            si.toggled.connect(self.cambia)
            self.filas.append((z, uso, con, modo, dato, si))
        self.sin = [p for p in lec.puertas if p.sala is not None]
        self.pt = QtWidgets.QTableWidget(len(self.sin), 3)
        self.pt.setHorizontalHeaderLabels(["Puerta", "Está en", "Al otro lado, sin reconocer, hay"])
        self.pt.verticalHeader().setVisible(False)
        self.pt.setColumnWidth(1, 420)
        self.pt.horizontalHeader().setStretchLastSection(True)
        self.detras = []
        for i, p in enumerate(self.sin):
            w = self._lista([(t, k) for k, t in S.DETRAS.items()], p.dice)
            self._celda(self.pt, i, 0, f"P{i + 1}")
            self.pt.setCellWidget(i, 2, w)
            self.detras.append(w)
        if self.sin:
            lay.addWidget(QtWidgets.QLabel("Estas puertas dan a algo que el plano no deja reconocer. ¿Qué hay detrás?"))
            lay.addWidget(self.pt, 1)
        else:
            self.pt.hide()
        self.pie = QtWidgets.QLabel()
        lay.addWidget(self.pie)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        add_help(bb, CMD)
        lay.addWidget(bb)
        self._lleno = True
        self.cambia()

    def _lista(self, opciones, valor):
        w = QtWidgets.QComboBox()
        w.valores = [v for _t, v in opciones]
        w.addItems([t for t, _v in opciones])
        w.setCurrentIndex(next((i for i, v in enumerate(w.valores) if v == valor and type(v) is type(valor)), 0))
        w.currentIndexChanged.connect(self.cambia)
        w.wheelEvent = lambda ev: ev.ignore()        # que la rueda mueva la tabla y no cambie un uso sin querer
        return w

    def _num(self, v, a, b, sufijo):
        w = QtWidgets.QDoubleSpinBox()
        w.setRange(a, b)
        w.setDecimals(2 if sufijo else 0)
        w.setSuffix(sufijo)
        w.setSpecialValueText("(sin dato)")
        w.setKeyboardTracking(False)
        w.setValue(v)
        w.valueChanged.connect(self.cambia)
        w.wheelEvent = lambda ev: ev.ignore()
        return w

    @staticmethod
    def _celda(tab, i, c, t, color=None):
        it = tab.item(i, c)
        if it is None:
            it = QtWidgets.QTableWidgetItem()
            it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
            tab.setItem(i, c, it)
        it.setText(t)
        it.setToolTip(t)
        from .qt import QtGui
        it.setBackground(QtGui.QBrush(QtGui.QColor(255, 243, 176)) if color else QtGui.QBrush())
        if color:
            it.setForeground(QtGui.QBrush(QtGui.QColor(60, 50, 0)))
        else:
            it.setData(QtCore.Qt.ForegroundRole, None)

    def leer(self) -> None:
        """Pasa a la lectura lo que dice el cuadro."""
        v, lec = lambda w: w.valores[w.currentIndex()], self.lec
        ev = self.evac.value()
        lec.datos = S.Datos(v(self.uso), v(self.bajo), ev if ev >= 0 else None, v(self.roc), self.libre.value())
        lec.entre_plantas = v(self.sigue)
        for z, uso, con, modo, dato, si in self.filas:
            z.uso, (z.dentro, z.ei_tecnico), z.dato = v(uso), v(modo), dato.value()
            lec.confirmado[z.n] = si.isChecked()
        usos = {z.n: z.uso for z in lec.zonas}
        if all(hasattr(f[2], "valores") for f in self.filas):
            lec.con = {z.n: con.valores[con.currentIndex()] for z, _u, con, *_r in self.filas
                       if con.currentIndex() > 0 and usos.get(con.valores[con.currentIndex()]) == z.uso}
            lec.con = {a: b for a, b in lec.con.items() if b not in lec.con}       # sin cadenas: la otra manda
        for p, w in zip(self.sin, self.detras):
            p.dice = v(w)

    def cambia(self, *_a) -> None:
        """Recalcula y repinta."""
        if not self._lleno:
            return
        self._lleno = False
        try:
            self.leer()
            por, n_dudas = {z.n: z for z in evalua(self.lec)}, 0
            sala_de = {k: z.n for z in self.lec.zonas for k in z.salas}
            for i, (z, _uso, con, _modo, dato, _si) in enumerate(self.filas):
                e = por.get(z.n)
                iguales = [o.n for o in self.lec.zonas if o is not z and z.uso and o.uso == z.uso]
                con.clear()
                con.valores = [None] + iguales
                con.addItems(["(ella sola)"] + [str(n) for n in iguales])
                con.setCurrentIndex(con.valores.index(self.lec.con[z.n]) if z.n in self.lec.con else 0)
                con.setEnabled(bool(iguales))
                dato.setEnabled(z.uso in S._ESCALA or z.uso == "ct")
                if e is None:                        # va con otra
                    for c, t in ((0, str(z.n)), (3, ""), (6, f"→ zona {self.lec.con[z.n]}"), (8, "")):
                        self._celda(self.tab, i, c, t)
                    continue
                pide = " · ".join(t for t in (f"riesgo {e.nivel}" if e.clase == "riesgo" else "", e.resistencia, e.puertas) if t)
                n_dudas += len(e.dudas)
                for c, t in ((0, e.nombre.split(" ")[0]), (3, f"{e.util_m2:.1f}".replace(".", ",")), (6, pide or e.porque),
                             (8, "; ".join(e.dudas))):
                    self._celda(self.tab, i, c, t, c in (0, 8) and bool(e.dudas))
            for i, p in enumerate(self.sin):
                z = por.get(self.lec.con.get(sala_de.get(p.sala), sala_de.get(p.sala)))
                self._celda(self.pt, i, 1, z.nombre if z else f"sala {p.sala}", not p.dice)
            self.pie.setText(f"{len(por)} zonas. Quedan {n_dudas} dudas: se guardan con cada zona." if n_dudas else
                             f"{len(por)} zonas, sin dudas.")
            self.tab.resizeRowsToContents()
        finally:
            self._lleno = True


def _en_vista(doc, lec: Lectura) -> list:
    """El número y el contorno de cada zona, y las puertas dudosas, en la vista 3D mientras se elige."""
    por, z, out = {s.n: s for s in lec.salas}, float(lec.planta.Cota) + 20.0, []

    def rotulo(t, p, color):
        a = doc.addObject("App::Annotation", "TmpNumero")
        a.LabelText, a.Position = [t], App.Vector(*p, z)
        out.append(a.Name)
        try:
            a.ViewObject.FontSize, a.ViewObject.TextColor = 20, color
        except Exception:
            pass
    clases = {x.n: x.clase for x in evalua(lec)}
    for zn in lec.zonas:
        c = COLOR.get(clases.get(zn.n, "duda"))
        for k in zn.salas:
            o = doc.addObject("Part::Feature", "TmpRecinto")
            o.Shape = _linea(por[k].contorno, z)
            out.append(o.Name)
            try:
                o.ViewObject.LineColor, o.ViewObject.LineWidth = c, 4.0
            except Exception:
                pass
        rotulo(str(zn.n), PL.punto_dentro(max((por[k] for k in zn.salas), key=lambda s: s.neta).contorno), (0.8, 0.1, 0.0))
    for i, p in enumerate([p for p in lec.puertas if p.sala is not None]):
        rotulo(f"P{i + 1}", p.punto, (0.1, 0.2, 0.8))
    return out


def _pregunta_dibujo(opciones):
    """¿Cuál de los dibujos del plano es la planta? ``opciones``: [(x, m² del recinto mayor)]."""
    import FreeCADGui as Gui
    orden = sorted(range(len(opciones)), key=lambda i: opciones[i][0])
    items = [f"{j + 1}, contando desde la izquierda (recinto mayor: {opciones[i][1]:.0f} m²)" for j, i in enumerate(orden)]
    t, ok = QtWidgets.QInputDialog.getItem(Gui.getMainWindow(), TITULO, f"El plano trae {len(items)} dibujos separados. ¿En cuál "
                                           "pongo los sectores? Mejor el de arquitectura.", items, 0, False)
    return orden[items.index(t)] if ok and t in items else None


def _aviso(text: str, warning: bool = False) -> None:
    import FreeCADGui as Gui
    from .whatsthis import message
    message(Gui.getMainWindow(), TITULO, text, CMD, warning)


def start(doc=None):
    """Botón: lee el plano, propone las zonas, pregunta lo que falta y las crea."""
    import FreeCADGui as Gui
    from . import arq_tool
    doc = doc or App.ActiveDocument
    f = arq_tool._need_plan(doc, CMD)
    if f is None:
        return None
    tmp, mal = [], False
    try:
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)

        def elige(ops):
            QtWidgets.QApplication.restoreOverrideCursor()
            try:
                return _pregunta_dibujo(ops)
            finally:
                QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            lec = leer(doc, f, elige)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        tmp = _en_vista(doc, lec)
        dlg = Cuadro(doc, lec, Gui.getMainWindow())
        si = dlg.exec()
        for n in tmp:
            doc.removeObject(n)
        tmp = []
        if not si:
            return None
        txt = crear(doc, lec)
    except (Duda, OSError, ValueError) as e:
        txt, mal = str(e), True
    finally:
        for n in tmp:
            doc.removeObject(n)
    if not txt:                                      # ha cancelado la pregunta del dibujo
        return None
    App.Console.PrintMessage(f"RedAire: {txt}\n")
    dudas = txt.count("\n    ? ")
    _aviso(txt if mal or len(txt) < 1500 else f"{f.Label}: {len(zonas_de(doc, f))} zonas pintadas en la planta, con {dudas} dudas por "
           f"resolver, apuntadas en cada zona (propiedad «Dudas»). El detalle está en la vista de informe. {S.AVISO}", mal)
    return txt
