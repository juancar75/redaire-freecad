# SPDX-License-Identifier: GPL-3.0-or-later
"""«Locales del plano»: lee la arquitectura de la planta de una vez (locales, ventanas, vigas y cerchas).

Juancar (2026-12-30): «que se reconozcan los locales, paredes, alturas, vigas, cerchas, ventanas y arquitectura en general
para que sepas ventilar y climatizar los locales». La lectura está en ``core/plano_locales.py``; aquí se propone, el
técnico pone nombre a lo que no lo tenga y se crean los locales climatizados, las vigas y las alturas de la planta.

- **Las alturas se preguntan**: una planta 2D no dice la altura libre ni a qué altura queda la cara de abajo de las vigas.
  Sin la segunda no se crean vigas, y se dice.
- **No repite**: un local que ya está dibujado en ese sitio se queda como está.
- Se usa desde el botón (:func:`start`) y desde el asistente Claude (``leer_plano`` y ``crear_locales``).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List

import FreeCAD as App

from ..core import arq
from ..core import gimnasio as GY
from ..core import plano_locales as PL
from ..core.trazar_local import Duda, _norm
from . import objects
from .qt import QtCore, QtWidgets

CMD = "RedAire_ArqLocales"
VIGA_VISTA = 3000.0          # mm: con esto de largo, varias franjas en una capa sin reconocer hacen pensar en vigas


@dataclass
class Lectura:
    """Lo leído del plano de una planta, en coordenadas del modelo."""
    planta: object
    recintos: List[PL.Recinto] = field(default_factory=list)
    ventanas: Dict[int, list] = field(default_factory=dict)      # {número de recinto: trozos de pared con ventana}
    vigas: Dict[str, List[PL.Viga]] = field(default_factory=dict)      # {capa: franjas}
    capas: str = ""                                              # de dónde salen los contornos
    confirmadas: bool = False                                    # el técnico ya aceptó qué es cada capa


def _m(pts, f):
    from . import arq_tool
    return arq_tool.to_model(f, pts)


def leer(doc, planta=None, hueco_m: float = 0.0) -> Lectura:
    """Lee el plano de la planta (la activa si no se dice). Lanza :class:`Duda` si no tiene plano o no salen locales."""
    from . import arq_tool, floors
    fls = floors.floors(doc)
    f = planta or (fls[0] if len(fls) == 1 else floors.work_floor(doc, ask=False))
    if f is None or not arq_tool.has_plan(f):
        raise Duda("No hay plano que leer: carga el DXF, DWG o PDF de la planta en «Plantas»." if len(fls) < 2 or f is not None
                   else "¿Qué planta leo? Hay: " + ", ".join(x.Label for x in fls) + ".")
    d = arq_tool.drawing(f)
    roles, ok = arq_tool.roles_of(f, d)
    capas, como = arq.boundary_layers(d, roles)
    k = float(getattr(f, "Escala", 1.0) or 1.0)
    rs = PL.recintos([p for n in capas for p in d.layers.get(n, [])], (hueco_m * 1000.0 or PL.HUECO_MM) / k, PL.MIN_M2 / k ** 2)
    if not rs:
        raise Duda("En el plano no se cierra ningún local. Mira en «Reconocer plano» qué capas son los muros, o dibuja los "
                   "locales con «Local climatizado».")
    vent = [p for n in capas if roles.get(n) == "ventanas" for p in d.layers.get(n, [])]
    lec = Lectura(f, rs, capas=como, confirmadas=ok)
    for r in rs:
        r.nombre = PL.nombre_en(r.contorno, d.texts, roles)
        lec.ventanas[r.n] = [tuple(_m(s, f)) for s in PL.ventanas_en(r.contorno, vent)]
        r.contorno, r.abiertos, r.area_m2 = _m(r.contorno, f), [tuple(_m(s, f)) for s in r.abiertos], r.area_m2 * k ** 2
    dichas = [n for n in d.layers if roles.get(n) == "vigas"]
    for n in dichas or [n for n in d.layers if roles.get(n, "otros") == "otros" and len(d.layers[n]) < 3000]:
        vs = PL.vigas(d.layers[n])
        if dichas or sum(1 for v in vs if v.largo * k >= VIGA_VISTA) >= 3:
            lec.vigas[n] = [PL.Viga(*_m((v.a, v.b), f), v.ancho * k) for v in vs]
    return lec


def _libre(f) -> float:
    h = getattr(f, "AlturaLibre", 0)
    return float(getattr(h, "Value", h) or 0)


def texto(lec: Lectura) -> str:
    """Lo leído y lo que falta por saber, para el técnico."""
    num = lambda x: f"{x:.1f}".replace(".", ",")      # noqa: E731
    out = [f"{lec.planta.Label}: {len(lec.recintos)} locales, con el contorno de las {lec.capas}."
           + ("" if lec.confirmadas else " Las capas son propuestas: se confirman en «Reconocer plano».")]
    for r in lec.recintos:
        t = f"{r.n}: {r.nombre or '(sin nombre en el plano)'}, {num(r.area_m2)} m²"
        if r.abiertos:
            t += ", abierto en " + " + ".join(num(math.dist(*s) / 1000) for s in r.abiertos[:6]) + " m (cerrado con una línea)"
        v = sum(math.dist(*s) for s in lec.ventanas.get(r.n, ())) / 1000
        out.append(t + (f", {num(v)} m de ventanas o carpintería" if v else ""))
    for n, vs in lec.vigas.items():
        largas = [v for v in vs if v.largo >= VIGA_VISTA]
        out.append(f"Capa «{n}»: {len(largas)} franjas de viga o cercha de hasta {num(max((v.largo for v in vs), default=0) / 1000)} m "
                   f"y {', '.join(sorted({f'{v.ancho:.0f}' for v in largas}))} mm de ancho.")
    falta = [] if all(r.nombre for r in lec.recintos) else ["qué locales son los que no tienen nombre (por su número)"]
    if not _libre(lec.planta):
        falta.append("altura libre de la planta")
    falta.append("altura libre bajo vigas o cerchas" if lec.vigas else "si hay vigas o cerchas: en el plano no se ven")
    out.append("Una planta 2D no lo dice, hay que preguntarlo: " + "; ".join(falta) + ".")
    return "\n".join(out)


def crear(doc, lec: Lectura, nombres: Dict[int, str], altura_libre_m: float = 0.0, altura_vigas_m: float = 0.0,
          capa_vigas: str = "") -> str:
    """Crea los locales nombrados {número: nombre}, con su tipo de sala propuesto y sus ventanas; pone la altura libre de la
    planta y las vigas. Todo en un paso de deshacer."""
    from . import ambientes, clima_local as cl, floors, gimnasio, structure_tool as ST
    por_n, f = {r.n: r for r in lec.recintos}, lec.planta
    malos = [str(n) for n in nombres if n not in por_n]
    if malos:
        raise Duda(f"No hay locales con el número {', '.join(malos)}: van del 1 al {len(lec.recintos)}.")
    libre = altura_libre_m * 1000.0 or _libre(f)
    capa = capa_vigas or (next(iter(lec.vigas)) if len(lec.vigas) == 1 else "")
    if capa and capa not in lec.vigas:
        raise Duda(f"En la capa «{capa}» no veo vigas. Hay: {', '.join(lec.vigas) or 'ninguna'}.")
    if altura_vigas_m and not capa:
        raise Duda("¿En qué capa están las vigas o cerchas? " + (", ".join(lec.vigas) or "No veo ninguna en el plano") + ".")
    if altura_vigas_m and not libre:
        raise Duda("¿Qué altura libre tiene la planta, del suelo al techo o a la cubierta?")
    if altura_vigas_m * 1000.0 >= libre > 0:
        raise Duda("La altura bajo las vigas tiene que ser menor que la altura libre de la planta.")
    ya = {o.Name: [(p.x, p.y) for p in o.Puntos] for o in cl.locales(doc) if o.Planta == f.Label}
    out, hechos, sup = [], [], []
    objects.begin(doc, "Locales del plano")
    try:
        for n, nombre in nombres.items():
            r = por_n[n]
            if any(arq.point_in_polygon(r.centro, p) for p in ya.values()):
                out.append(f"{nombre or n}: ya hay un local dibujado ahí, no se toca.")
                continue
            lc = cl.make_local(r.contorno, f, doc)
            lc.Label = nombre or r.nombre or f"Local {n}"
            lc.addProperty("App::PropertyVectorList", "Ventanas", "Arquitectura", "Trozos de pared con ventana o carpintería, "
                           "leídos del plano (de dos en dos puntos)")
            lc.Ventanas = [App.Vector(p[0], p[1], 0) for s in lec.ventanas.get(n, ()) for p in s]
            lc.setEditorMode("Ventanas", 1)
            if ambientes.current(doc) == "clima_gimnasio":
                gimnasio.ensure_local_props(lc)
                k = GY.sala_del_rotulo(lc.Label)
                if k:
                    lc.Sala = GY.SALAS[k].nombre
                    sup.append(f"{lc.Label}, {lc.Sala}")
            lc.Proxy.execute(lc)
            hechos.append(f"{lc.Label} ({cl.area_util(lc):.0f} m²)")
        if altura_libre_m:
            floors.ensure_libre(f)
            f.AlturaLibre = libre
            for e in [o for o in doc.Objects if objects.proxy_type(o) == ST.TYPE and o.Planta == f.Label]:
                e.Techo = ST.ceiling_of(f)
        nv = 0
        if capa and altura_vigas_m:
            for o in [o for o in doc.Objects if getattr(o, "CapaPlano", "") == capa and o.Planta == f.Label]:
                doc.removeObject(o.Name)
            for v in lec.vigas[capa]:
                if v.largo < VIGA_VISTA:
                    continue
                o = ST.make_element("viga", arq_huella(v), f, doc, libre - altura_vigas_m * 1000.0)
                o.addProperty("App::PropertyString", "CapaPlano", "Estructura", "Capa del plano de la que se ha leído")
                o.CapaPlano = capa
                nv += 1
    except Exception:
        objects.end(doc, ok=False)
        raise
    doc.recompute()
    objects.end(doc)
    if hechos:
        out.insert(0, "Locales creados: " + ", ".join(hechos) + ".")
    if sup:
        out.append("Tipo de sala supuesto por el nombre: " + "; ".join(sup) + ". Cámbialo en «Datos del gimnasio».")
    if nv:
        out.append(f"{nv} vigas o cerchas a {altura_vigas_m:.2f} m del suelo por debajo.".replace(".", ",", 1))
    elif lec.vigas:
        out.append("Vigas y cerchas sin crear: falta a qué altura queda su cara de abajo.")
    if not libre:
        out.append("Falta la altura libre de la planta.")
    try:
        from . import guide_panel
        guide_panel.refresh()
    except Exception:
        pass
    return "\n".join(out) or "Nada que crear: di el nombre de cada local por su número."


def arq_huella(v: PL.Viga):
    """Huella en planta de una viga leída del plano."""
    from ..core.structure import beam_footprint
    return beam_footprint(v.a, v.b, v.ancho)


def numeros(texto_: str, lec: Lectura) -> Dict[int, str]:
    """{número: nombre} de lo que escribe el técnico: «4 Hybrid, 5 Musculación». Vacío = los que ya tienen nombre."""
    if not texto_.strip():
        return {r.n: r.nombre for r in lec.recintos if r.nombre}
    out = {}
    for t in texto_.replace(";", ",").replace("\n", ",").split(","):
        w = t.replace(":", " ").replace("=", " ").split(None, 1)
        if not w:
            continue
        if not w[0].isdigit():
            c = [r for r in lec.recintos if r.nombre and _norm(r.nombre) == _norm(t)]
            if len(c) != 1:
                raise Duda(f"No sé qué local es «{t.strip()}»: di su número y su nombre, como «4 Hybrid».")
            out[c[0].n] = c[0].nombre
        else:
            out[int(w[0])] = w[1].strip() if len(w) > 1 else ""
    return out


# ------------------------------------------------------------------ números sobre el plano y cuadro
def _numeros_en_vista(doc, lec: Lectura) -> list:
    """Pone el número y el contorno de cada recinto en la vista 3D mientras se elige. Devuelve los nombres para quitarlos."""
    import Part
    out, z = [], float(lec.planta.Cota) + 20.0
    for r in lec.recintos:
        p = [App.Vector(x, y, z) for x, y in r.contorno]
        o = doc.addObject("Part::Feature", "TmpRecinto")
        o.Shape = Part.makePolygon(p + [p[0]])
        t = doc.addObject("App::Annotation", "TmpNumero")
        t.LabelText = [str(r.n)]
        t.Position = App.Vector(*r.centro, z)
        out += [o.Name, t.Name]
        try:
            o.ViewObject.LineColor, o.ViewObject.LineWidth = (0.9, 0.2, 0.1), 4.0
            t.ViewObject.FontSize, t.ViewObject.TextColor = 22, (0.8, 0.1, 0.0)
        except Exception:
            pass
    return out


def ask(doc, lec: Lectura):
    """Cuadro con los locales leídos. Devuelve los argumentos de :func:`crear`, o None si se cancela."""
    import FreeCADGui as Gui
    from .whatsthis import add_help
    dlg = QtWidgets.QDialog(Gui.getMainWindow())
    dlg.setWindowTitle(f"RedAire · Locales del plano · {lec.planta.Label}")
    dlg.resize(820, 560)
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel("Estos son los locales que veo, con su número en la vista. Escribe el nombre de los que quieras crear; "
                            "los que dejes sin nombre no se crean. Donde una sala está abierta a otra, la he cerrado con una "
                            "línea. Las alturas no vienen en una planta: escríbelas tú.")
    info.setWordWrap(True)
    lay.addWidget(info)
    tab = QtWidgets.QTableWidget(len(lec.recintos), 5)
    tab.setHorizontalHeaderLabels(["Nº", "Nombre", "m²", "Abierto (m)", "Ventanas (m)"])
    for i, r in enumerate(lec.recintos):
        v = sum(math.dist(*s) for s in lec.ventanas.get(r.n, ())) / 1000
        ab = sum(math.dist(*s) for s in r.abiertos) / 1000
        for j, t in enumerate((str(r.n), r.nombre, f"{r.area_m2:.1f}", f"{ab:.1f}" if ab else "", f"{v:.1f}" if v else "")):
            it = QtWidgets.QTableWidgetItem(t if j == 1 else t.replace(".", ","))
            if j != 1:
                it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
            tab.setItem(i, j, it)
    tab.setColumnWidth(1, 300)
    lay.addWidget(tab)
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)

    def metros(v=0.0):
        w = QtWidgets.QDoubleSpinBox()
        w.setRange(0.0, 40.0)
        w.setSuffix(" m")
        w.setSpecialValueText("(sin dato)")
        w.setValue(v)
        return w
    libre, bajo, capa = metros(_libre(lec.planta) / 1000), metros(), QtWidgets.QComboBox()
    capa.addItems(["(no crear vigas)"] + list(lec.vigas))
    capa.setCurrentIndex(1 if len(lec.vigas) == 1 else 0)
    form.addRow("Altura libre, del suelo al techo", libre)
    form.addRow("Vigas o cerchas, en la capa", capa)
    form.addRow("Altura libre bajo vigas o cerchas", bajo)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    add_help(bb, CMD)
    lay.addWidget(bb)
    if not dlg.exec():
        return None
    nom = {r.n: tab.item(i, 1).text().strip() for i, r in enumerate(lec.recintos)}
    con = capa.currentIndex() > 0
    return dict(nombres={n: t for n, t in nom.items() if t}, altura_libre_m=libre.value(),
                altura_vigas_m=bajo.value() if con else 0.0, capa_vigas=capa.currentText() if con else "")


def _aviso(text: str, warning: bool = True) -> None:
    import FreeCADGui as Gui
    from .whatsthis import message
    message(Gui.getMainWindow(), "RedAire · Locales del plano", text, CMD, warning)


def start(doc=None):
    """Botón: lee el plano, enseña lo que ve y crea lo que se nombre."""
    from . import arq_tool
    doc = doc or App.ActiveDocument
    f = arq_tool._need_plan(doc, CMD)
    if f is None:
        return None
    tmp = []
    try:
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            lec = leer(doc, f)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        tmp = _numeros_en_vista(doc, lec)
        dicho = ask(doc, lec)
        for n in tmp:
            doc.removeObject(n)
        tmp = []
        if dicho is None:
            return None
        txt = crear(doc, lec, **dicho)
    except (Duda, OSError, ValueError) as e:
        txt = str(e)
    finally:
        for n in tmp:
            doc.removeObject(n)
    App.Console.PrintMessage(f"RedAire: {txt}\n")
    _aviso(txt)
    return txt
