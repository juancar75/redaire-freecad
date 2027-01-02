# SPDX-License-Identifier: GPL-3.0-or-later
"""Compuertas cortafuegos en los pasos por elementos de sectorización (core/fire.py).

En las **redes de humos de garaje** no se ponen compuertas (cerrarían la extracción de humos): el tramo que cruza
queda con conducto EI (foseado de placa rosa, EI 60 o la del elemento si es mayor; DB-SI SI 3-8 c y SI 1 3.2 b),
ver gui/fire_duct_tool.py. Lo que sigue vale para las demás redes.

Busca dónde cruzan los conductos calculados los muros de sector de la plantilla DXF y los forjados marcados
como sectorizadores, y al aplicar dibuja en cada cruce una **compuerta cortafuegos** (pérdida adicional tipo
compuerta cortafuegos, rótulo CF-…, propiedad *ResistenciaFuego* «EI 90 (i↔o)»). Su ΔP sale sola de la KOOLAIR
FDR-3G (circular) o FDS-3G (rectangular) a la medida del conducto (core/fire_dampers.py); si se escribe otra en
*Perdida*, manda esa. No se duplican: si ya hay una
compuerta cortafuegos a menos de 300 mm del cruce, se deja la que hay.
"""
from __future__ import annotations

import FreeCAD as App

from ..core import fire
from . import objects
from .clash_tool import ensure_floor_props, floor_layers


def _wt_message(parent, title, text, command="", warning=False):
    """Aviso con «? Ayuda» (whatsthis.message); el botón en marcha da la ficha si no se indica."""
    from .whatsthis import message
    if not command:
        try:
            from .commands import _CURRENT
            command = _CURRENT[0]
        except Exception:
            pass
    return message(parent, title, text, command, warning)

AUTO_PROP = "RedAireSectorizacion"
NEAR_MM = 300.0
SOLADO_MM = 150.0            # hasta dónde baja el solado bajo la cota de la planta (criterio RedAire, solo para ver los tubos del suelo)


def _ducts(doc):
    out = []
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        for sid, sr in res.segments.items():
            sec = sr.section
            if sec is None:
                continue
            p, q = net.nodes[sr.n_from].xyz, net.nodes[sr.n_to].xyz
            out.append((f"{n.Label} {sid}", (n.Name, ("seg", sid)), p, q, sec.shape, sec.a,
                        sec.b if sec.shape != "circular" else sec.a, sec.label()))
    return out


def find_walls(doc, notes=None):
    """(muros, forjados) de sectorización: capas de sector de la plantilla, paredes de los locales de riesgo
    especial y forjados marcados ForjadoSectoriza (ver core/fire.crossings)."""
    from . import floors as fl
    notes = notes if notes is not None else []
    for f in fl.floors(doc):
        ensure_floor_props(f)
    walls = []
    fls, ns = floor_layers(doc)
    notes += ns
    for f, layers, cota, ceiling in fls:
        listed = list(getattr(f, "CapasSectores", []) or [])
        rating = getattr(f, "ResistenciaSector", "") or ""
        for lay, pls in layers.items():
            if fire.is_sector_layer(lay, listed):
                walls += [(lay, pl, cota, ceiling, rating) for pl in pls]
    try:                                           # locales de riesgo especial (zonas comunes): son sector
        from .zonas import sector_walls
        walls += sector_walls(doc)
    except Exception:
        pass
    try:                                           # salas de ventiladores que el técnico marcó como sector (EI t)
        from .fan_room_tool import sector_walls as fan_room_walls
        walls += fan_room_walls(doc)
    except Exception:
        pass
    try:                                           # sectores confirmados con «Sectores de incendio»
        from .sectores_tool import sector_walls as zone_walls
        walls += zone_walls(doc, notes)
    except Exception as e:
        notes.append(f"No he podido usar los sectores de «Sectores de incendio» ({e}): revísalos a mano")
    slabs = [(f.Label, float(f.Cota), getattr(f, "ResistenciaSector", "") or "")
             for f in fl.floors(doc) if getattr(f, "ForjadoSectoriza", False)]
    return walls, slabs


def _pipes(doc) -> list:
    """Tuberías dibujadas en RedAgua: [(nombre, [puntos], Ø exterior con su aislamiento, mm)]. Las del suelo radiante, la red general
    de la bomba de calor, las de los fancoils, con sus desagües, y las de las BIE."""
    import json
    out = []
    if any(objects.proxy_type(o) == "RedAgua_Generador" for o in doc.Objects):
        from redagua.core import tuberias
        from redagua.gui import suelo_piezas
        out += tuberias.lineas(suelo_piezas.con_generador(doc, suelo_piezas.inventarios(doc)))
    for o in doc.Objects:
        if objects.proxy_type(o) != "RedAgua_PciRed":
            continue
        from redagua.core import pci_normas
        from redagua.gui import pci
        if pci.trazada(o):
            out += [(f"BIE T{k:02d}", [tuple(p) for p in t.pts], pci_normas.EN10255_M[t.dn][0]) for k, t in enumerate(pci.red_de(o).tramos, 1)]
    for o in doc.Objects:
        if objects.proxy_type(o) != "RedAgua_SueloTubos":
            continue
        for c in json.loads(getattr(o, "Circuitos", "") or "[]"):
            sala = doc.getObject(c.get("sala", ""))
            d = float(getattr(sala, "Diametro", 0.0) or 0.0)
            for lado in ("ida", "retorno"):
                if c.get(lado):
                    out.append((f"{o.Label}, salida {c.get('salida', '?')}, {lado}", [tuple(p) for p in c[lado]], d))
    return out


def pipe_notes(doc, walls, slabs) -> list:
    """Qué tuberías cruzan un sector y qué pide la norma en su paso (SI 1, 3.2): no llevan compuerta."""
    if not walls and not slabs:
        return []
    bajo = [(n, pl, z0 - SOLADO_MM, z1, r) for n, pl, z0, z1, r in walls]       # los tubos del suelo van en el mortero, bajo la pared
    try:
        cs = fire.pipe_crossings(_pipes(doc), bajo, slabs)
    except Exception as e:
        return [f"No he podido leer las tuberías ({e}): compruébalas a mano"]
    if not cs:
        return []
    out = [f"Tubería {c.pipe} (Ø{c.diameter:.0f}) cruza {c.element}, {c.rating}: {fire.SELLADO}" for c in cs if not c.exenta]
    sin = [c for c in cs if c.exenta and c.diameter <= 0]
    n = sum(1 for c in cs if c.exenta) - len(sin)
    if n:
        out.append(f"{n} pasos de tubería por sectores con 50 cm² de sección o menos: la norma no les pide obturación (SI 1, 3.2)")
    if sin:
        out.append(f"{len(sin)} pasos de tubería por sectores sin diámetro: PENDIENTE")
    return out


def find(doc):
    """(cruces, avisos)."""
    notes = []
    walls, slabs = find_walls(doc, notes)
    if not walls and not slabs:
        notes.append("No hay muros de sector (capas SECTOR, EI 90… o CapasSectores) ni forjados sectorizadores "
                     "(ForjadoSectoriza en la planta). «Sectores de incendio» los propone desde el plano")
    cs = fire.sin_repetir(fire.crossings(_ducts(doc), walls, slabs))
    notes += pipe_notes(doc, walls, slabs)
    if any(c.rating == "PENDIENTE" for c in cs):
        notes.append("Resistencia PENDIENTE en algún cruce: ponla en el nombre de la capa (EI 90) o en la planta "
                     "(ResistenciaSector)")
    return cs, notes


def _existing(doc):
    return [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_ExtraLoss"
            and getattr(o, "Tipo", "") == "compuerta cortafuegos"]


def apply(doc, cs) -> list:
    """Dibuja una compuerta cortafuegos en cada cruce que no tenga ya una cerca."""
    have = [o.Placement.Base for o in _existing(doc)]
    made = []
    k = len(_existing(doc))
    for c in cs:
        p = App.Vector(*c.point)
        if any((p - h).Length <= NEAR_MM for h in have):
            continue
        k += 1
        d = objects.make_extra_loss(p, 0.0, f"Cortafuegos {c.rating} (i↔o) · {c.element}", doc,
                                    kind="compuerta cortafuegos")
        d.Label = f"CF-{k:02d}"
        d.addProperty("App::PropertyString", "ResistenciaFuego", "Sectorización",
                      f"Resistencia exigida ({fire.SOURCE})")
        d.ResistenciaFuego = f"{c.rating} (i↔o)" if c.rating != "PENDIENTE" else "PENDIENTE"
        d.addProperty("App::PropertyBool", AUTO_PROP, "Sectorización", "Puesta por la comprobación de sectorización")
        setattr(d, AUTO_PROP, True)
        have.append(p)
        made.append(d)
    return made


def split_smoke(doc, cs):
    """(cruces de redes de humos de garaje → conducto EI, resto → compuerta). En las redes de humos no se ponen
    compuertas: DB-SI SI 3-8 c pide conducto EI 60 al atravesar otros sectores (core/fire_duct.py)."""
    from .fire_duct_tool import is_smoke
    smoke = {n.Name for n in doc.Objects if objects.proxy_type(n) == "RedAire_Network" and is_smoke(n)}
    return [c for c in cs if c.ref[0] in smoke], [c for c in cs if c.ref[0] not in smoke]


def run(doc, place: bool = True) -> dict:
    from .commands import auto_calculate
    from .fire_duct_tool import mark_crossings
    cs, notes = find(doc)
    made, marked = [], []
    smoke, other = split_smoke(doc, cs)
    if place and cs:
        objects.begin(doc, "Sectorización")
        made = apply(doc, other)
        marked = mark_crossings(doc, smoke)
        doc.recompute()
        try:
            auto_calculate(doc, show=False)
        finally:
            objects.end(doc)
    return {"cruces": cs, "compuertas": made, "conductos_ei": marked, "avisos": notes}


def dialog(doc):
    import FreeCADGui as Gui
    from .qt import QtWidgets
    cs, notes = find(doc)
    from ..core import fire_duct as fd
    smoke, _other = split_smoke(doc, cs)
    ids = {id(c) for c in smoke}
    lines = [f"{c.duct} ({c.size}, {c.area_cm2:.0f} cm²) cruza {c.element} → "
             + (f"conducto EI: foseado {fd.need_sector(c.rating, True).text} (red de humos, sin compuerta)"
                if id(c) in ids else c.damper) for c in cs]
    lines += [f"Aviso: {n}" for n in notes]
    box = QtWidgets.QMessageBox(Gui.getMainWindow())
    box.setWindowTitle("RedAire · Sectorización")
    box.setText(f"{len(cs)} pasos por elementos de sectorización ({fire.SOURCE}).")
    box.setDetailedText("\n".join(lines) or "Ninguno")
    if cs:
        txt = ("¿Lo aplico? En las redes de humos de garaje NO van compuertas (cerrarían la extracción): el tramo que "
               "cruza el sector queda con conducto EI 60 o más, foseado de placa rosa (DB-SI SI 3-8 c); cámbialo con "
               "«Conducto EI (foseado)» si va por fuera (Jeremias SV-FT). " if smoke else "¿Lo aplico? ")
        if len(smoke) < len(cs):
            txt += ("En las demás redes dibujo las compuertas cortafuegos (CF-…) que falten: KOOLAIR FDR-3G (circular) o "
                    "FDS-3G (rectangular) a la medida del conducto, con la ΔP de su ficha al caudal del tramo. Si usas "
                    "otra, escribe su ΔP en «Perdida».")
        box.setInformativeText(txt)
        box.setStandardButtons(QtWidgets.QMessageBox.Apply | QtWidgets.QMessageBox.Cancel)
    from .whatsthis import add_box_help
    add_box_help(box, "RedAire_FireDampers")
    if box.exec() == QtWidgets.QMessageBox.Apply and cs:
        from .fire_duct_tool import mark_crossings
        objects.begin(doc, "Sectorización")
        made = apply(doc, [c for c in cs if id(c) not in ids])
        marked = mark_crossings(doc, smoke)
        doc.recompute()
        from .commands import auto_calculate
        try:
            auto_calculate(doc)
        finally:
            objects.end(doc)
        _wt_message(Gui.getMainWindow(), "RedAire · Sectorización",
                    f"{len(made)} compuertas cortafuegos dibujadas y {len(marked)} tramos con conducto EI.",
                    "RedAire_FireDampers")
    return cs
