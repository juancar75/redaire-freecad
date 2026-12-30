# SPDX-License-Identifier: GPL-3.0-or-later
"""«Trazar local»: el técnico dice por qué paredes va el aire y RedAire dibuja los conductos y pone las rejillas.

La propuesta sale de ``core/trazar_local.py`` (ventilación por el perímetro, clima del centro a las paredes); aquí se
pasa al documento, se reparte el caudal y se calcula. Se usa desde el botón (un cuadro con listas) y desde el
asistente Claude (herramienta ``trazar_local``), con los mismos datos: :class:`Orden`.

- **Corregir es repetir**: lo dibujado para un local lleva su nombre interno en la propiedad ``TrazadoDe``; al trazarlo
  otra vez se quita y se pone lo nuevo, en un solo paso de deshacer. Lo que haya dibujado el técnico a mano no se toca.
- **Nada en silencio**: lo que no se dijo sale en «Supuesto»; lo que no se puede decidir es una pregunta (``Duda``).
- Hoy, una máquina por local y sin la toma ni la expulsión: se dice siempre en el resultado.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

import FreeCAD as App
import Part

from ..core import gimnasio as GY
from ..core import plano_locales as PL
from ..core import trazar_local as TL
from ..core.data import DEFAULTS
from . import objects
from .qt import QtWidgets

CMD = "RedAire_TrazarLocal"
MARCA = "TrazadoDe"
MODELOS = {"impulsion": "KOOLAIR 20-DH", "retorno": "KOOLAIR 20-45-H"}      # de partida; se cambian en la orden
NUEVO = "(poner uno nuevo)"
Duda = TL.Duda


@dataclass
class Orden:
    """Lo que dice el técnico de un local. Vacío o 0 = no lo ha dicho."""
    local: str = ""
    pared_impulsion: str = ""
    pared_retorno: str = ""
    recuperador: str = ""             # nombre del que ya está puesto
    modelo: str = ""                  # modelo del catálogo, para poner uno nuevo
    junto_a: str = ""                 # pared junto a la que va el nuevo
    altura_m: float = 0.0             # del eje de los conductos sobre el suelo del local
    unidad_clima: str = ""            # fancoil o unidad de conductos ya puesta
    altura_clima_m: float = 0.0
    alto_conducto_m: float = 0.0      # alto de la sección, igual en todo el recorrido
    rejillas_impulsion: int = 0
    rejillas_retorno: int = 0
    rejillas_clima: int = 0
    rejilla_impulsion: str = ""       # modelo del catálogo de rejillas
    rejilla_retorno: str = ""
    tipo_sala: str = ""
    personas: int = 0


# ------------------------------------------------------------------ lo que hay en el documento
def _busca(objs, nombre: str, que: str):
    """El objeto por su nombre visible (o parte de él). Duda si no está o si valen varios."""
    n = TL._norm(nombre)
    c = [o for o in objs if TL._norm(o.Label) == n] or [o for o in objs if n and n in TL._norm(o.Label)]
    if len(c) == 1:
        return c[0]
    hay = ", ".join(o.Label for o in (c or objs)) or "ninguno"
    raise Duda(f"¿Qué {que}? {'Valen varios' if c else 'Hay'}: {hay}.")


def _suelo(lc) -> float:
    return float(lc.Puntos[0].z) - 5.0


def _poly(lc):
    """Contorno del local para trazar, con las paredes rectas (sin pilares ni quiebros pequeños)."""
    return PL.alisa([(p.x, p.y) for p in lc.Puntos])


def paredes(doc, lc):
    """Paredes del local, con los demás locales de su planta como vecinos."""
    from . import clima_local as cl
    otros = {o.Label: [(p.x, p.y) for p in o.Puntos] for o in cl.locales(doc)
             if o.Name != lc.Name and abs(_suelo(o) - _suelo(lc)) < 500.0}
    v = [(p.x, p.y) for p in getattr(lc, "Ventanas", ()) or ()]
    return TL.paredes(_poly(lc), otros, list(zip(v[::2], v[1::2])))


def _equipos(doc, clima: bool):
    if not clima:
        return [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Recovery"]
    return [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Source"]


def texto_locales(doc) -> str:
    """Locales con sus paredes, su aire y las máquinas puestas: lo que hace falta para dar la orden."""
    from . import clima_local as cl
    out = []
    for lc in cl.locales(doc):
        lc.Proxy.execute(lc)
        out.append(f"{lc.Label}: {cl.area_util(lc):.1f} m², {getattr(lc, 'Sala', '') or 'sin tipo'}, aire exterior "
                   f"{float(lc.AireExterior):.0f} m³/h, carga {float(lc.CaudalCarga):.0f} m³/h\n  "
                   + "\n  ".join(p.texto for p in paredes(doc, lc)))
    if not out:
        return "No hay locales dibujados: «Local climatizado» (I y un clic dentro saca el contorno del plano)."
    out.append("Recuperadores: " + (", ".join(o.Label for o in _equipos(doc, False)) or "ninguno"))
    out.append("Unidades de clima: " + (", ".join(o.Label for o in _equipos(doc, True)) or "ninguna"))
    return "\n".join(out)


# ------------------------------------------------------------------ máquina
def _modelo(nombre: str):
    """(familia, modelo) del catálogo de recuperadores."""
    from ..core import equipment as eq
    n = TL._norm(nombre).replace(" ", "")
    todos = [(f, m) for f in eq.fan_families("recuperador") for m in eq.families()[f]["models"]]
    c = [t for t in todos if TL._norm(t[1]).replace(" ", "") == n] or \
        [t for t in todos if n and n in TL._norm(" ".join(t)).replace(" ", "")]
    if len(c) != 1:
        raise Duda(f"¿Qué recuperador? {'Valen varios' if c else 'No encuentro'} «{nombre}»: "
                   + ", ".join(f"{f} {m}" for f, m in (c or todos)[:12]) + ".")
    return c[0]


def _pon_recuperador(doc, lc, o: Orden, ps, cota: float):
    """Recuperador nuevo junto a la pared pedida, con impulsión y retorno mirando al local."""
    fam, mod = _modelo(o.modelo)
    if not o.junto_a:
        raise Duda(f"¿Junto a qué pared va el recuperador? {TL._opciones(ps)}.")
    w = TL.buscar_pared(o.junto_a, ps)
    rec = objects.make_recovery(App.Vector(0, 0, cota), doc)
    rec.Familia, rec.Modelo = fam, mod
    rec.Label = f"Recuperador {lc.Label}"
    rec.Proxy.add_layouts(rec)
    lay = objects.recovery_layout(rec)
    (x, y), ang = TL.sitio_maquina(w, objects.recovery_model_data(rec).get("size_mm"), lay["impulsion"][0] if lay else 1)
    rec.Placement = App.Placement(App.Vector(x, y, cota), App.Rotation(App.Vector(0, 0, 1), ang))
    _marca(rec, lc)
    return rec


def _recuperador(doc, lc, o: Orden):
    recs = _equipos(doc, False)
    if o.recuperador:
        return _busca(recs, o.recuperador, "recuperador")
    mio = [r for r in recs if getattr(r, MARCA, "") == lc.Name]
    if mio:
        return mio[0]
    if len(recs) == 1:
        return recs[0]
    raise Duda("¿De qué recuperador sale? " + ("Hay: " + ", ".join(r.Label for r in recs) + "." if recs else
               "No hay ninguno puesto: di el modelo y junto a qué pared va."))


# ------------------------------------------------------------------ dibujo
def _marca(o, lc) -> None:
    if not hasattr(o, MARCA):
        o.addProperty("App::PropertyString", MARCA, objects.GROUP, "Local para el que lo dibujó «Trazar local»: al trazarlo "
                      "otra vez se sustituye. Vacío = lo dibujado a mano no se toca")
    setattr(o, MARCA, lc.Name)


def _suyos(doc, lc):
    return [o for o in doc.Objects if getattr(o, MARCA, "") == lc.Name and objects.proxy_type(o) != "RedAire_Recovery"]


def _borra(doc, lc) -> None:
    for n in [x.Name for x in _suyos(doc, lc)]:
        doc.removeObject(n)


def _alto(o: Orden) -> float:
    """Alto de la sección (mm): el que se dice o el de la configuración."""
    c = {**DEFAULTS["gimnasio"], **(objects.load_config(objects.CONFIG_PATH).get("gimnasio") or {})}
    return (o.alto_conducto_m or c["alto_trazado_m"]) * 1000.0


def _vigas(doc, tr: TL.Trazado, alto: float) -> list:
    """Avisos: conductos que tocan una viga o cercha, o que pasan del techo de su planta."""
    from . import structure_tool as ST
    from ..core import structure as st
    els, malas = [e for e in ST.elements(doc) if e.kind == "viga"], {}
    for _c, a, b, _k in tr.tramos:
        for e in els:
            if max(a[2], b[2]) + alto / 2 > e.z0 and min(a[2], b[2]) - alto / 2 < e.z1 and st.axis_crosses(a[:2], b[:2], e.poly):
                malas[e.name] = e.z0
    if not malas:
        return []
    z = min(malas.values())
    return [f"el conducto toca {len(malas)} viga(s) o cercha(s): {', '.join(sorted(malas)[:6])}. Para pasar por debajo, el eje va "
            f"como mucho a {(z - alto / 2 - st.CLEARANCE) / 1000:.2f} m de cota ({st.CLEARANCE:.0f} mm libres, criterio)".replace(".", ",", 1)]


def _dibuja(doc, lc, tr: TL.Trazado, o: Orden) -> None:
    V, num, alto = App.Vector, {}, _alto(o)
    for circ, a, b, _clima in tr.tramos:
        x = doc.addObject("Part::Feature", circ)
        x.Shape = Part.LineSegment(V(*a), V(*b)).toShape()
        objects.tag_line(x, circ)
        objects.set_line_size(x, "rectangular", alto=alto)
        _marca(x, lc)
    for r in tr.rejillas:
        x = doc.addObject("Part::Feature", r.circuito)
        x.Shape = Part.LineSegment(V(*r.eje), V(*r.boca)).toShape()
        objects.tag_line(x, r.circuito)
        _marca(x, lc)
        t = objects.make_terminal(V(*r.boca), r.q, doc, kind="rejilla")
        t.Modelo = (o.rejilla_impulsion if r.circuito == "impulsion" else o.rejilla_retorno) or MODELOS[r.circuito]
        k = "C" if r.clima else r.circuito[0].upper()
        num[k] = num.get(k, 0) + 1
        t.Label = f"{lc.Label} {k}{num[k]}"
        _marca(t, lc)
    doc.recompute()


def _ocupadas(doc, lc, boca) -> bool:
    """¿Sale ya de esa boca un conducto que no es de este local?"""
    p = App.Vector(*boca)
    for x in doc.Objects:
        if getattr(x, objects.CIRCUIT_PROP, "") and getattr(x, MARCA, "") != lc.Name and getattr(x, "Shape", None) is not None:
            if any((v.Point - p).Length < 5.0 for v in x.Shape.Vertexes):
                return True
    return False


def _anchos(doc, lc) -> dict:
    """Ancho mayor ya calculado (mm) de los conductos con rejillas del local, sin sus cuellos: {(circuito, clima): ancho}."""
    from . import gimnasio as G
    rejas = [t.Placement.Base for t, _b in G.bocas(doc)]
    mias = {b.red: (b.circuito, b.clima) for t, b in G.bocas(doc) if getattr(t, MARCA, "") == lc.Name}
    out = {}
    for t in G.tramos(doc):
        if t.red in mias and t.horizontal and not any((App.Vector(*x) - q).Length < 5.0 for x in (t.p, t.q) for q in rejas):
            out[mias[t.red]] = max(out.get(mias[t.red], 0.0), t.ancho)
    return out


def _propuesta(doc, lc, o: Orden, anchos: dict) -> TL.Trazado:
    """La propuesta del local con lo que dice la orden y lo que hay en el documento."""
    from . import clima_local as cl
    cfg, ps = objects.load_config(objects.CONFIG_PATH), paredes(doc, lc)
    poly, tr = _poly(lc), TL.Trazado()
    if o.pared_impulsion or o.pared_retorno or not o.unidad_clima:
        q = float(lc.AireExterior)
        tipo = GY.clave(str(getattr(lc, "Sala", "")))
        ext = GY.extraccion_sala(tipo or "suave", cl.area_util(lc), q, float(getattr(lc, "Transferencia", 0) or 0))
        if not o.pared_impulsion and q > 0:
            raise Duda(f"¿Por qué pared va la impulsión de {lc.Label}? {TL._opciones(ps)}.")
        nuevo = bool(o.modelo) and not o.recuperador
        cota = _suelo(lc) + o.altura_m * 1000.0 if o.altura_m else 0.0
        if nuevo:
            for r in [r for r in _equipos(doc, False) if getattr(r, MARCA, "") == lc.Name]:
                doc.removeObject(r.Name)
            if not cota:
                raise Duda("¿A qué altura va el eje de los conductos y de la máquina, en metros sobre el suelo?")
            rec = _pon_recuperador(doc, lc, o, ps, cota)
        else:
            rec = _recuperador(doc, lc, o)
        if not cota:
            cota = float(rec.Placement.Base.z)
            tr.supuestos.append(f"altura del eje, la de la máquina: {(cota - _suelo(lc)) / 1000:.2f} m".replace(".", ","))
        wi = TL.buscar_pared(o.pared_impulsion, ps) if q > 0 else None
        if o.pared_retorno:
            wr = TL.buscar_pared(o.pared_retorno, ps, wi)
        else:
            wr = TL.de_enfrente(wi, ps) if wi else None
            if wr:
                tr.supuestos.append(f"retorno por la pared de enfrente ({wr.texto})")
        rec.Proxy.add_layouts(rec)
        from ..core import equipment as eq
        vers = list(eq.families().get(rec.Familia, {}).get("layouts", {})) if nuevo else []
        mejor = None
        for v in vers or [None]:                      # máquina nueva: la versión de bocas que menos cruza
            if v:
                rec.VersionBocas = v
            pt, redes = objects.recovery_ports(rec), {}
            for circ, w, qq, n in (("impulsion", wi, q, o.rejillas_impulsion), ("retorno", wr, ext, o.rejillas_retorno)):
                if w is None or qq <= 0:
                    continue
                if _ocupadas(doc, lc, pt[circ].tip):
                    raise Duda(f"La boca de {TL.NOMBRE[circ].lower()} de {rec.Label} ya tiene conductos de otro sitio. Por ahora «Trazar "
                               "local» lleva una máquina por local: di otra máquina o une este local a mano.")
                redes[circ] = {"pared": w, "q": qq, "boca": pt[circ].tip, "sentido": pt[circ].direction, "n": n,
                               "ancho": anchos.get((circ, False), 0.0)}
            if not redes:
                raise Duda(f"{lc.Label} no tiene aire que repartir: elige su tipo de sala o escribe las personas.")
            t = TL.ventilacion(poly, redes, cota, cfg)
            largo = sum(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5 for _c, a, b, _k in t.tramos)
            if mejor is None or (t.cruces, largo) < mejor[0]:
                mejor = ((t.cruces, largo), v, t)
        if mejor[1]:
            rec.VersionBocas = mejor[1]
            tr.supuestos.append(f"versión de bocas {mejor[1]}, la que menos cruza")
        tr.suma(mejor[2])
        tr.cruces = mejor[2].cruces
    if o.unidad_clima:
        u = _busca(_equipos(doc, True), o.unidad_clima, "unidad de clima")
        qc = float(lc.CaudalCarga)
        if qc <= 0:
            raise Duda(f"¿Qué caudal de clima lleva {lc.Label}? Escribe su «Caudal por carga térmica».")
        b, d = u.Placement.Base, u.Placement.Rotation.multVec(App.Vector(1, 0, 0))
        if _ocupadas(doc, lc, (b.x, b.y, b.z)):
            raise Duda(f"{u.Label} ya tiene conductos de otro sitio: quítalos o di otra unidad.")
        zc = _suelo(lc) + o.altura_clima_m * 1000.0 if o.altura_clima_m else float(b.z)
        tr.suma(TL.clima(poly, qc, (b.x, b.y, b.z), (d.x, d.y), zc, o.rejillas_clima, anchos.get(("impulsion", True), 0.0), cfg))
        tr.avisos.append("Clima: el retorno a la unidad no se dibuja.")
    tr.avisos += TL.comprobar(tr, poly)
    return tr


def trazar(doc, o: Orden) -> str:
    """Dibuja el local, reparte, calcula y devuelve lo hecho, lo supuesto y lo que hay que mirar. Si falta algo lanza
    ``Duda`` y el documento queda como estaba."""
    from . import clima_local as cl
    from . import gimnasio as G
    lcs = cl.locales(doc)
    if not lcs:
        raise Duda("No hay locales: dibújalos antes con «Local climatizado» (I y un clic dentro saca el contorno).")
    lc = _busca(lcs, o.local, "local") if o.local or len(lcs) > 1 else lcs[0]
    for circ, m in (("impulsion", o.rejilla_impulsion), ("retorno", o.rejilla_retorno)):
        if m and m not in objects.models_for_system(circ):
            raise Duda(f"No tengo la rejilla «{m}» para {circ}. Hay: {', '.join(objects.models_for_system(circ))}.")
    objects.begin(doc, f"Trazar {lc.Label}")
    antes = {k: getattr(lc, k) for k in ("Sala", "Personas") if hasattr(lc, k)}
    try:
        if o.tipo_sala and hasattr(lc, "Sala"):
            k = next((k for k in GY.SALAS if TL._norm(o.tipo_sala) in TL._norm(GY.SALAS[k].nombre) or k == o.tipo_sala), "")
            if not k:
                raise Duda(f"¿Qué tipo de sala es? {'; '.join(GY.nombres())}.")
            lc.Sala = GY.SALAS[k].nombre
        if o.personas:
            lc.Personas = int(o.personas)
        lc.Proxy.execute(lc)
        tr = _propuesta(doc, lc, o, {})
        _borra(doc, lc)
        _dibuja(doc, lc, tr, o)
        cl.reparto(doc)
        anchos = _anchos(doc, lc)
        cfg = objects.load_config(objects.CONFIG_PATH)
        # con el ancho ya calculado, el conducto se arrima bien a la pared (la primera vez, el ancho era estimado)
        q = {(r.circuito, r.clima): 0.0 for r in tr.rejillas}
        for r in tr.rejillas:
            q[(r.circuito, r.clima)] += r.q
        if any(abs(a - TL.ancho_estimado(q[k], cfg)) > 1.0 for k, a in anchos.items() if k in q):
            if o.modelo and not o.recuperador:                       # la máquina ya está puesta
                o = Orden(**{**o.__dict__, "recuperador": f"Recuperador {lc.Label}"})
            dicho = tr.supuestos
            tr = _propuesta(doc, lc, o, anchos)
            tr.supuestos = dicho + [s for s in tr.supuestos if s not in dicho]
            _borra(doc, lc)
            _dibuja(doc, lc, tr, o)
            cl.reparto(doc)
        txt = _resumen(doc, lc, tr, o, G)
    except Exception:
        for k, v in antes.items():
            setattr(lc, k, v)
        objects.end(doc, ok=False)
        raise
    objects.end(doc)
    from . import guide_panel
    for paso in ("conducto", "terminales"):
        guide_panel.mark(doc, paso)
    return txt


def _estructura(doc):
    from . import structure_tool as ST
    return ST.elements(doc)


def _resumen(doc, lc, tr: TL.Trazado, o: Orden, G) -> str:
    out = [f"Trazado {lc.Label}."]
    for k, nom in ((("impulsion", False), "Impulsión"), (("retorno", False), "Retorno"), (("impulsion", True), "Clima")):
        rs = [r for r in tr.rejillas if (r.circuito, r.clima) == k]
        ts = [t for t in doc.Objects if getattr(t, MARCA, "") == lc.Name and objects.proxy_type(t) == "RedAire_Terminal"
              and t.Label.startswith(f"{lc.Label} {'C' if k[1] else k[0][0].upper()}")]
        if rs:
            m = sum(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** .5
                    for c, a, b, cl_ in tr.tramos if (c, cl_) == k) / 1000
            out.append(f"{nom}: {len(rs)} rejillas {ts[0].Modelo}, {sum(float(t.Caudal) for t in ts):.0f} m³/h, "
                       f"{m:.1f} m de conducto, eje a {(rs[0].eje[2] - _suelo(lc)) / 1000:.2f} m")
    sup = list(tr.supuestos)
    if not o.alto_conducto_m:
        sup.append(f"alto del conducto, {_alto(o):.0f} mm en todo el recorrido (HIPÓTESIS)")
    tr.avisos += _vigas(doc, tr, _alto(o))
    if not any(e.kind == "viga" for e in _estructura(doc)):
        tr.avisos.append("No hay vigas ni cerchas en el modelo: no se ha comprobado el paso por debajo («Locales del plano»).")
    if not (o.rejilla_impulsion and o.rejilla_retorno):
        sup.append("modelo de rejilla de partida: KOOLAIR; di otro si lo prefieres")
    if not getattr(lc, "Personas", 0):
        sup.append("personas estimadas: escribe las del proyecto")
    out.append("Supuesto: " + "; ".join(sup) + ".")
    pend = [f"{q}: {d}" for t, items in G.check_all(doc) if t.startswith(lc.Label + ":") or t.startswith("Conjunto")
            for q, s, d, _f in items if s in ("REVISAR", "NO CUMPLE")]
    redes = {b.red for t, b in G.bocas(doc) if getattr(t, MARCA, "") == lc.Name}
    pend += [f"{n.Label}: {w}" for n, _net, res in G.redes(doc) if n.Label in redes for w in res.warnings]
    out += ["Para mirar:"] + [f"- {x}" for x in tr.avisos + pend] if tr.avisos + pend else ["Sin nada que revisar en el trazado."]
    if any(not r.clima for r in tr.rejillas):
        out.append("Falta: la toma y la expulsión de la máquina a la calle.")
    return "\n".join(out)


# ------------------------------------------------------------------ imagen
def _encuadra(v, lc, vista: str) -> None:
    """Centra la cámara en el local, con lo que tiene encima, y ajusta el tamaño a la imagen (2000 x 1300)."""
    giro = App.Rotation() if vista == "planta" else App.Rotation(App.Vector(0, 0, 1), 45) * App.Rotation(App.Vector(1, 0, 0), 55)
    d, alto = giro.multVec(App.Vector(0, 0, -1)), 6000.0
    x, y = [p.x for p in lc.Puntos], [p.y for p in lc.Puntos]
    c = App.Vector((min(x) + max(x)) / 2, (min(y) + max(y)) / 2, _suelo(lc) + alto / 2)
    w, h = max(x) - min(x), max(y) - min(y)
    ver_w, ver_h = (w, h) if abs(d.z) > 0.99 else ((w + h) * 0.71, (w + h) * 0.41 + alto * 0.82)
    lejos, cam, eje = (w + h) * 2 + 50000.0, v.getCamera(), giro.Axis
    p = c - App.Vector(d).normalize() * lejos
    for campo, valor in (("position", f"{p.x} {p.y} {p.z}"),
                         ("orientation", f"{eje.x} {eje.y} {eje.z} {giro.Angle}"), ("focalDistance", lejos), ("nearDistance", 1.0),
                         ("farDistance", 2 * lejos), ("height", max(ver_h, ver_w * 1300.0 / 2000.0) * 1.12)):
        cam = re.sub(rf"(?m)^(\s*{campo}\s+).*$", lambda m: m.group(1) + str(valor), cam)      # noqa: B023
    v.setCamera(cam)


def imagen(doc, lc, path: str = "", vista: str = "planta") -> str:
    """Imagen del local (PNG o JPG, según la extensión) tal como está en la vista 3D. Devuelve la ruta."""
    import FreeCADGui as Gui
    v = getattr(Gui.getDocument(doc.Name), "ActiveView", None) if App.GuiUp else None
    if v is None or not hasattr(v, "saveImage"):
        raise Duda("Para sacar la imagen abre la vista 3D del documento en FreeCAD.")
    if not path:
        nom = "".join(c if c.isalnum() else "_" for c in lc.Label)
        path = os.path.join(os.path.dirname(doc.FileName) if doc.FileName else os.path.expanduser("~"), f"{nom}_{vista}.png")
    cam, sel = v.getCamera(), Gui.Selection.getSelection()
    tipo, cubo = v.getCameraType(), App.ParamGet("User parameter:BaseApp/Preferences/View")
    con_cubo = cubo.GetBool("ShowNaviCube", True)
    tapan = [o for o in doc.Objects if vista == "planta" and objects.proxy_type(o) == "RedAire_Structure" and o.ViewObject.Visibility]
    try:
        Gui.Selection.clearSelection()
        cubo.SetBool("ShowNaviCube", False)
        for o in tapan:                               # vigas y cerchas quedan encima de los conductos
            o.ViewObject.Visibility = False
        v.setCameraType("Orthographic")
        _encuadra(v, lc, vista)
        Gui.updateGui()
        v.saveImage(path, 2000, 1300, "White")
    finally:
        cubo.SetBool("ShowNaviCube", con_cubo)
        for o in tapan:
            o.ViewObject.Visibility = True
        v.setCameraType(tipo)
        v.setCamera(cam)
        for s in sel:
            Gui.Selection.addSelection(s)
    return path


# ------------------------------------------------------------------ cuadro
def _aviso(text: str) -> None:
    import FreeCADGui as Gui
    from .whatsthis import message
    message(Gui.getMainWindow(), "RedAire · Trazar local", text, CMD, True)


def _combo(items, primero=""):
    w = QtWidgets.QComboBox()
    w.addItems(([primero] if primero else []) + list(items))
    return w


def _metros(v=0.0):
    w = QtWidgets.QDoubleSpinBox()
    w.setRange(0.0, 30.0)
    w.setDecimals(2)
    w.setSuffix(" m")
    w.setSpecialValueText("la de la máquina")
    w.setValue(v)
    return w


def ask(doc):
    """Cuadro «Trazar local». Devuelve la Orden, o None si se cancela o no hay locales."""
    import FreeCADGui as Gui
    from . import clima_local as cl
    from .whatsthis import add_help
    from ..core import equipment as eq
    lcs = cl.locales(doc)
    if not lcs:
        _aviso("No hay locales. Siguiente: «Local climatizado», uno por sala (I y un clic dentro saca el contorno del plano).")
        return None
    dlg = QtWidgets.QDialog(Gui.getMainWindow())
    dlg.setWindowTitle("RedAire · Trazar local")
    form = QtWidgets.QFormLayout(dlg)
    info = QtWidgets.QLabel("Di por qué paredes va el aire y RedAire dibuja los conductos y pone las rejillas: la ventilación "
                            "por el perímetro y el clima del centro a las paredes. Si lo repites, sustituye lo anterior.")
    info.setWordWrap(True)
    form.addRow(info)
    sel = [o for o in Gui.Selection.getSelection() if o in lcs]
    local = _combo([o.Label for o in lcs])
    local.setCurrentText((sel or lcs)[0].Label)
    imp, ret = QtWidgets.QComboBox(), QtWidgets.QComboBox()
    maq = _combo([o.Label for o in _equipos(doc, False)] + [NUEVO])
    mod = _combo([f"{f} {m}" for f in eq.fan_families("recuperador") for m in eq.families()[f]["models"]])
    junto, alto = QtWidgets.QComboBox(), _metros()
    clima = _combo([o.Label for o in _equipos(doc, True)], "(sin clima)")
    altoc = _metros()

    def cambia(*_a):
        ps = paredes(doc, next(o for o in lcs if o.Label == local.currentText()))
        for w, primero in ((imp, "(elige la pared)"), (ret, "(la de enfrente)"), (junto, "(elige la pared)")):
            w.clear()
            w.addItems([primero] + [p.texto for p in ps])

    def maquina(*_a):
        for w in (mod, junto):
            w.setEnabled(maq.currentText() == NUEVO)
    local.currentTextChanged.connect(cambia)
    maq.currentTextChanged.connect(maquina)
    cambia()
    maquina()
    for t, w in (("Local", local), ("Impulsión por la pared", imp), ("Retorno por la pared", ret), ("Recuperador", maq),
                 ("Modelo del nuevo", mod), ("Junto a la pared", junto), ("Altura del eje", alto),
                 ("Unidad de clima", clima), ("Altura del eje del clima", altoc)):
        form.addRow(t, w)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    add_help(bb, CMD)
    form.addRow(bb)
    if not dlg.exec():
        return None
    num = lambda w: w.currentText().split(":")[0] if w.currentIndex() > 0 else ""      # noqa: E731
    nuevo = maq.currentText() == NUEVO
    return Orden(local=local.currentText(), pared_impulsion=num(imp), pared_retorno=num(ret),
                 recuperador="" if nuevo else maq.currentText(), modelo=mod.currentText() if nuevo else "",
                 junto_a=num(junto), altura_m=alto.value(),
                 unidad_clima=clima.currentText() if clima.currentIndex() > 0 else "", altura_clima_m=altoc.value())


def start(doc=None):
    """Botón: pide la orden, traza y enseña lo hecho (o la pregunta que falta)."""
    doc = doc or App.ActiveDocument
    o = ask(doc)
    if o is None:
        return None
    try:
        txt = trazar(doc, o)
    except Duda as e:
        txt = str(e)
    App.Console.PrintMessage(f"RedAire: {txt}\n")
    _aviso(txt)
    return txt
