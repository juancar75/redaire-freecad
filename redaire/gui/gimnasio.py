# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambiente de gimnasios: reparto del aire de cada sala, sus datos y la comprobación (cálculo en ``core/gimnasio.py`` y
``core/salidas_aire.py``).

- **Reparto**: el aire exterior de la sala va a sus rejillas de ventilación; el caudal por carga térmica, a los difusores
  de clima; y el retorno saca lo que se impulsa, más lo que entra de otras salas o menos lo que sale a ellas.
- **Datos del gimnasio**: un cuadro con todas las salas, el municipio y las distancias de cada expulsión a las ventanas.
- **Comprobar gimnasio**: informe por sala (caudal, equilibrio, trazado) y del conjunto (cruces, bocas del
  recuperador, codos que no se pueden fabricar, salidas de aire a la calle).
"""
from __future__ import annotations

import html
import math
import os

import FreeCAD as App

from ..core import clima_locales as CL
from ..core import gimnasio as GY
from ..core import salidas_aire as SA
from . import objects
from .qt import QtWidgets

AMBIENTE = "clima_gimnasio"
SIN_TIPO = "(elige el tipo de sala)"
SERVICIOS = ("según el equipo", "ventilación", "clima")
CMD_DATOS = "RedAire_GymSetup"
CMD_CHECK = "RedAire_GymCheck"
G_SALIDA = "Salida de aire"
RETORNOS = ("retorno", "extraccion")


def is_gym(doc) -> bool:
    """¿El proyecto es un gimnasio?"""
    try:
        from .ambientes import current
        return doc is not None and current(doc) == AMBIENTE
    except Exception:
        return False


# ------------------------------------------------------------------ propiedades
def ensure_local_props(obj) -> None:
    """Tipo de sala y transferencia de un local climatizado de un gimnasio (también en documentos anteriores)."""
    if hasattr(obj, "Sala"):
        return
    g = "Gimnasio"
    obj.addProperty("App::PropertyEnumeration", "Sala", g, "Tipo de sala: fija la actividad (CO2) y si es un local de "
                    "servicio. Sin tipo, solo cuenta la ocupación del DB-SI")
    obj.Sala = [SIN_TIPO] + GY.nombres()
    obj.Sala = SIN_TIPO
    obj.addProperty("App::PropertyFloat", "Transferencia", g, "Aire que entra de otras salas (+) o que sale a ellas (-), "
                    "m³/h: el retorno lo suma o lo resta")


def ensure_net_props(net) -> None:
    """Servicio de la red: ventilación o clima (en gimnasios conviven las dos en la misma sala)."""
    if not hasattr(net, "ServicioGimnasio"):
        net.addProperty("App::PropertyEnumeration", "ServicioGimnasio", "RedAire", "Ventilación o clima. Según el equipo: "
                        "es de clima si sale de un fancoil; si es una unidad de conductos puesta como ventilador, elige clima")
        net.ServicioGimnasio = list(SERVICIOS)
        net.ServicioGimnasio = SERVICIOS[0]


def ensure_outlet_props(t) -> None:
    """Distancias a ventanas de una rejilla de expulsión (0 = sin medir: PENDIENTE)."""
    if not hasattr(t, "VentanaMismaFachada"):
        t.addProperty("App::PropertyFloat", "VentanaMismaFachada", G_SALIDA, "m a la ventana más próxima de su fachada")
        t.addProperty("App::PropertyFloat", "VentanaOtraFachada", G_SALIDA, "m a la ventana más próxima de otra fachada")
        t.addProperty("App::PropertyFloat", "AlturaSobreAcera", G_SALIDA, "m de la acera a la parte baja de la rejilla")


def municipio(doc) -> str:
    """Municipio cuya ordenanza de salidas de aire se aplica."""
    from .openbim import project_info
    return (project_info(doc) or {}).get("municipio_salidas", SA.OTRO)


def set_municipio(doc, name: str) -> None:
    """Guarda en el proyecto el municipio de las salidas de aire."""
    from .openbim import project_info, set_project_info
    info = project_info(doc)
    info["municipio_salidas"] = name
    set_project_info(doc, info)


# ------------------------------------------------------------------ lo dibujado
def redes(doc):
    """[(objeto red, Network, Result)] de las redes ya calculadas."""
    return [(n, *objects.RESULTS[n.Name]) for n in doc.Objects
            if objects.proxy_type(n) == "RedAire_Network" and n.Name in objects.RESULTS]


def es_clima(red, net) -> bool:
    """¿La red es de clima? (la propiedad manda; si no, el equipo del que sale)."""
    ensure_net_props(red)
    s = str(red.ServicioGimnasio)
    return s == "clima" if s != SERVICIOS[0] else getattr(net.settings, "source_kind", "") == "fancoil"


def bocas(doc):
    """[(objeto terminal, core.gimnasio.Boca)] de las redes calculadas."""
    objs = [(o, tuple(o.Placement.Base)) for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal"]
    out = []
    for red, net, _res in redes(doc):
        clima, circ = es_clima(red, net), str(getattr(red, "TipoRed", "impulsion"))
        for t in net.terminals.values():
            p = net.nodes[t.node].xyz
            o = min(objs, key=lambda k: math.dist(k[1], p), default=None)
            if o is None or math.dist(o[1], p) > 50.0:
                continue
            at = [s.n2 if s.n1 == t.node else s.n1 for s in net.segments.values() if t.node in (s.n1, s.n2)]
            d = (0.0, 0.0, -1.0)
            if len(at) == 1:                               # mira hacia donde acaba su cuello
                v = [p[i] - net.nodes[at[0]].xyz[i] for i in range(3)]
                n = math.sqrt(sum(x * x for x in v)) or 1.0
                d = tuple(x / n for x in v)
            out.append((o[0], GY.Boca(o[0].Label, red.Label, circ, clima, tuple(p), float(o[0].Caudal), d)))
    return out


def tramos(doc):
    """[core.gimnasio.Tramo] de las redes calculadas."""
    out = []
    for red, net, res in redes(doc):
        clima, circ = es_clima(red, net), str(getattr(red, "TipoRed", "impulsion"))
        for s in res.segments.values():
            if s.section is None:
                continue
            a, b = s.section.a, s.section.b if s.section.shape != "circular" else s.section.a
            out.append(GY.Tramo(red.Label, circ, clima, net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz, a, b))
    return out


def expulsiones(doc):
    """[(objeto terminal, Boca)] de las redes de expulsión y de las extracciones que dan a la calle (salida exterior)."""
    return [(o, b) for o, b in bocas(doc)
            if b.circuito == "expulsion" or str(getattr(o, "Tipo", "")) == "salida exterior"]


# ------------------------------------------------------------------ reparto
def _calcula(doc) -> None:
    from .commands import auto_calculate
    auto_calculate(doc, show=False)


def reparto(doc) -> tuple:
    """Reparte el aire de cada sala. Devuelve ({local: texto}, [terminales de impulsión fuera de toda sala])."""
    from . import clima_local as cl
    if not redes(doc):
        _calcula(doc)
    todas, out, used = bocas(doc), {}, set()
    for lc in cl.locales(doc):
        lc.Proxy.execute(lc)
        mine = [(o, b) for o, b in todas if cl._inside(lc, b.xyz)]
        used.update(o.Name for o, _ in mine)
        sel = lambda clima, circ: [o for o, b in mine if b.clima == clima and b.circuito in circ]      # noqa: E731
        vi, vr, ci, cr = (sel(False, ("impulsion",)), sel(False, RETORNOS), sel(True, ("impulsion",)), sel(True, RETORNOS))
        partes, carga = [], float(lc.CaudalCarga)
        q = float(lc.AireExterior) if ci else float(lc.CaudalLocal)
        each = CL.por_difusor(q, len(vi)) if vi else 0.0
        for o in vi:
            o.Caudal = each
        if q > 0:
            partes.append(f"impulsión {len(vi)} × {each:.0f} m³/h" if vi else
                          f"necesita {q:.0f} m³/h y NO tiene rejillas de impulsión")
        tipo = GY.clave(str(lc.Sala)) or "suave"               # sin tipo: sala normal, sin mínimo de servicio
        ext = GY.extraccion_sala(tipo, cl.area_util(lc), each * len(vi), float(lc.Transferencia))
        for o in vr:
            o.Caudal = round(ext / len(vr), 1)
        if ext > 0:
            partes.append(f"retorno {len(vr)} × {ext / len(vr):.0f} m³/h" if vr else
                          f"debe sacar {ext:.0f} m³/h y NO tiene rejillas de retorno")
        if ci and carga > 0:
            ce = CL.por_difusor(carga, len(ci))
            for o in ci:
                o.Caudal = ce
            for o in cr:
                o.Caudal = round(ce * len(ci) / len(cr), 1)
            partes.append(f"clima {len(ci)} × {ce:.0f} m³/h")
        elif ci:
            partes.append("clima: escribe el caudal por carga térmica o el de cada difusor")
        out[lc.Label] = "; ".join(partes) or "sin aire que repartir"
    _exterior(doc, todas)
    fuera = [o.Label for o, b in todas if o.Name not in used and b.circuito == "impulsion"]
    if out:
        doc.recompute()
        _calcula(doc)
        from . import guide_panel
        guide_panel.mark(doc, "caudal_locales")
    return out, fuera


def _exterior(doc, todas) -> None:
    """Toma y expulsión de cada recuperador: todo lo que impulsa y todo lo que saca de las salas."""
    for rec in (o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Recovery"):
        de = lambda prop: [o for o, b in todas if getattr(rec, prop, None) is not None      # noqa: E731
                           and b.red == getattr(rec, prop).Label]
        for dentro, fuera in (("RedImpulsion", "RedAdmision"), ("RedRetorno", "RedExpulsion")):
            q, bs = sum(float(o.Caudal) for o in de(dentro)), de(fuera)
            for o in bs:
                if q > 0:
                    o.Caudal = round(q / len(bs), 1)


# ------------------------------------------------------------------ comprobación
def check_all(doc):
    """[(título, [(qué, estado, detalle, fuente)])]: una entrada por sala y las del conjunto."""
    from . import clima_local as cl
    todas, trs, out = bocas(doc), tramos(doc), []
    cfg = objects.load_config(objects.CONFIG_PATH)
    solo = [b for _, b in todas]
    pasa = 0.0
    for lc in cl.locales(doc):
        lc.Proxy.execute(lc)
        ensure_local_props(lc)
        tipo, area = GY.clave(str(lc.Sala)), cl.area_util(lc)
        pasa += float(lc.Transferencia)
        items = []
        if not tipo:
            items.append(("Tipo de sala", "PENDIENTE", "elige el tipo en «Datos del gimnasio»: sin él no se comprueba el CO2",
                          GY.SRC_CO2))
        else:
            r = cl.result(lc)
            mine = [b for b in solo if cl._inside(lc, b.xyz) and not b.clima]
            imp = sum(b.q for b in mine if b.circuito == "impulsion")
            ext = sum(b.q for b in mine if b.circuito in RETORNOS)
            need = r.aire_exterior_m3h
            if need > 0:
                ok = imp >= need - 1
                st = "NO CUMPLE" if not ok else "PENDIENTE" if r.estimada else "CUMPLE"
                items.append(("Aire exterior", st, f"{imp:.0f} m³/h impulsados, hacen falta {need:.0f}: {r.how}"
                              + (". Confirma las personas para darlo por cumplido" if ok and r.estimada else ""),
                              "; ".join(r.sources)))
            elif r.notes:
                items.append(("Aire exterior", "PENDIENTE", "; ".join(r.notes), GY.SRC_CO2))
            items += GY.equilibrio(tipo, area, imp, ext, float(lc.Transferencia), cfg)
        z0 = float(lc.Puntos[0].z) - 10.0
        en_planta = [t for t in trs if z0 <= t.p[2] <= z0 + 6000.0]
        items += GY.trazado([(p.x, p.y) for p in lc.Puntos], en_planta, [b for b in solo if cl._inside(lc, b.xyz)], cfg)
        out.append((f"{lc.Label}: {lc.Sala if tipo else 'sin tipo'}, {area:.1f} m²", items))
    out.append(("Conjunto de la instalación", _conjunto(doc, trs, todas, pasa)))
    ex = [SA.Salida(o.Label, b.q, b.xyz[:2], _ancho(o, doc), *(float(getattr(o, k, 0) or 0) for k in (
        "VentanaMismaFachada", "VentanaOtraFachada", "AlturaSobreAcera"))) for o, b in expulsiones(doc)]
    if ex:
        out.append((f"Salidas de aire a la calle ({municipio(doc)})", SA.comprobar(ex, municipio(doc))))
    return out


def _ancho(o, doc) -> float:
    """Ancho (mm) de la rejilla, de la medida calculada o la escrita; 0 si no se sabe."""
    for _red, net, res in redes(doc):
        for tid, t in net.terminals.items():
            if t.name == o.Label:
                try:
                    return float((res.terminals[tid].size or o.Medida or "0").lower().split("x")[0])
                except (KeyError, ValueError):
                    return 0.0
    return 0.0


def _conjunto(doc, trs, todas, pasa):
    """Cruces, versión de bocas de los recuperadores, codos que no se pueden fabricar y aire entre salas."""
    items = []
    if not trs:
        return [("Redes", "PENDIENTE", "no hay ninguna red calculada: dibuja los conductos y calcula", GY.SRC_TRAZADO)]
    if abs(pasa) > 1.0:
        items.append(("Aire entre salas", "REVISAR", f"las transferencias suman {pasa:+.0f} m³/h: lo que sale de una sala "
                      "tiene que entrar en otra", GY.SRC_TRAZADO))
    cs = GY.cruces(trs)
    if not cs:
        items.append(("Cruces entre conductos", "CUMPLE", "ninguno", GY.SRC_TRAZADO))
    for c in cs:
        items.append(("Cruce entre conductos", "REVISAR" if c.choque else "NOTA", c.texto, GY.SRC_TRAZADO))
    from ..core import equipment as eq
    for rec in (o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Recovery"):
        rec.Proxy.add_layouts(rec)
        lays = eq.families().get(rec.Familia, {}).get("layouts", {})
        dest = {}
        for prop, kind in objects.NET_LINKS:
            n = getattr(rec, prop, None)
            pts = [b.xyz for _, b in todas if n is not None and b.red == n.Label]
            if pts:
                dest[kind] = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        if len(lays) < 2 or len(dest) < 2:
            continue
        md, b = objects.recovery_model_data(rec), rec.Placement.Base
        ops = GY.elegir_bocas(lays, md.get("size_mm"), md.get("connection"), (b.x, b.y, b.z), objects.placement_angle(rec),
                              dest, md.get("port_offset_mm"))
        mia = next((o for o in ops if o.version == str(rec.VersionBocas)), ops[0])
        txt = "; ".join(f"{o.version}, {o.cruces} cruce(s)" for o in ops)
        items.append((f"Bocas de {rec.Label}", "CUMPLE" if mia.cruces <= ops[0].cruces else "REVISAR",
                      f"versión {mia.version} puesta. Uniendo en recta cada boca con sus rejillas: {txt}",
                      eq.families()[rec.Familia].get("layouts_source", "")))
    from ..core.geom3d import plan
    cfg = objects.load_config(objects.CONFIG_PATH)
    mal = [f"{red.Label} ({nudo})" for red, net, res in redes(doc) for nudo, _ in GY.codos_girados(plan(net, res, cfg), res)]
    items.append(("Codos fabricables", "REVISAR" if mal else "CUMPLE",
                  "giran la sección del conducto y no se pueden hacer: " + ", ".join(mal) if mal else
                  "ninguno gira la sección del conducto", GY.SRC_TRAZADO))
    return items


ORDEN = ("NO CUMPLE", "PENDIENTE", "REVISAR", "CUMPLE")
COLOR = {"CUMPLE": "#2a9d4b", "NO CUMPLE": "#d62828", "PENDIENTE": "#b06000", "REVISAR": "#b06000", "NOTA": "#555"}


def estado(items) -> str:
    """El peor estado de la lista (las notas no cuentan)."""
    return next((s for s in ORDEN if any(i[1] == s for i in items)), "CUMPLE")


def report_html(checks, path=None) -> str:
    """Informe HTML de la comprobación del gimnasio."""
    e = html.escape
    h = ["<html><head><meta charset='utf-8'><title>Ventilación de gimnasio</title><style>"
         "body{font-family:sans-serif;font-size:13px} table{border-collapse:collapse;margin-bottom:14px}"
         "td,th{border:1px solid #bbb;padding:3px 6px;text-align:left;vertical-align:top} th{background:#eef}"
         "</style></head><body><h1>Ventilación y clima de gimnasio</h1>",
         "<p>NO CUMPLE: norma. REVISAR: criterio de trazado, decide el técnico. PENDIENTE: falta un dato. La actividad y las "
         "personas estimadas de cada sala son hipótesis: confírmalas con el proyecto.</p>"]
    for title, items in checks:
        s = estado(items)
        h.append(f"<h2>{e(title)} · <span style='color:{COLOR[s]}'>{s}</span></h2><table><tr><th>Comprobación</th>"
                 "<th>Estado</th><th>Detalle</th><th>Fuente</th></tr>")
        h += [f"<tr><td>{e(q)}</td><td style='color:{COLOR[st]}'>{st}</td><td>{e(d)}</td><td>{e(f)}</td></tr>"
              for q, st, d, f in items]
        h.append("</table>")
    h.append("</body></html>")
    txt = "\n".join(h)
    if path:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(txt)
    return txt


def _aviso(text: str, command: str) -> None:
    import FreeCADGui as Gui
    from .whatsthis import message
    message(Gui.getMainWindow(), "RedAire · Gimnasio", text, command, True)


def run_check(doc):
    """Reparte, calcula y abre el informe del gimnasio."""
    from . import clima_local as cl
    if not cl.locales(doc):
        _aviso("No hay salas. Siguiente: «Local climatizado», y elige el tipo de cada una.", CMD_CHECK)
        return None
    objects.begin(doc, "Comprobar gimnasio")
    reparto(doc)
    checks = check_all(doc)
    objects.end(doc)
    import tempfile
    path = os.path.join(tempfile.gettempdir(), "redaire_gimnasio.html")
    report_html(checks, path)
    from . import guide_panel
    guide_panel.mark(doc, "comprobado")
    try:
        import webbrowser
        webbrowser.open("file://" + path)
    except Exception:
        pass
    App.Console.PrintMessage("RedAire: gimnasio: " + "; ".join(f"{t}: {estado(i)}" for t, i in checks)
                             + f". Informe en {path}\n")
    return checks


# ------------------------------------------------------------------ cuadro de datos
def _spin(value, dec=0, lo=0.0, hi=1e6, special=""):
    w = QtWidgets.QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(dec)
    if special:
        w.setSpecialValueText(special)
    w.setValue(float(value))
    return w


def _tabla(rows, heads):
    t = QtWidgets.QTableWidget(rows, len(heads))
    t.setHorizontalHeaderLabels(list(heads))
    return t


def ask_setup(doc) -> bool:
    """Cuadro con todas las salas, el municipio y las expulsiones. False si se cancela."""
    import FreeCADGui as Gui
    from . import clima_local as cl
    from .whatsthis import add_help
    lcs = cl.locales(doc)
    if not lcs:
        _aviso("No hay salas. Siguiente: «Local climatizado», una por sala del gimnasio.", CMD_DATOS)
        return False
    dlg = QtWidgets.QDialog(Gui.getMainWindow())
    dlg.setWindowTitle("RedAire · Datos del gimnasio")
    dlg.resize(980, 520)
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel("Tipo de cada sala (fija la actividad para el CO2), personas a la vez, caudal por carga térmica y "
                            "aire que pasa entre salas: + entra, - sale. Sin personas, RedAire las estima y lo dice.")
    info.setWordWrap(True)
    lay.addWidget(info)
    tab = _tabla(len(lcs), ("Sala", "m²", "Tipo", "Personas", "Carga (m³/h)", "Transferencia (m³/h)"))
    ws = []
    for i, lc in enumerate(lcs):
        ensure_local_props(lc)
        tab.setItem(i, 0, QtWidgets.QTableWidgetItem(lc.Label))
        tab.setItem(i, 1, QtWidgets.QTableWidgetItem(f"{cl.area_util(lc):.1f}"))
        tipo = QtWidgets.QComboBox()
        tipo.addItems([SIN_TIPO] + GY.nombres())
        tipo.setCurrentText(str(lc.Sala))
        w = (tipo, _spin(lc.Personas, special="estimadas"), _spin(lc.CaudalCarga, special="sin dato"),
             _spin(lc.Transferencia, lo=-1e6))
        for k, x in enumerate(w):
            tab.setCellWidget(i, 2 + k, x)
        ws.append((lc, w))
    tab.resizeColumnsToContents()
    lay.addWidget(tab)
    form = QtWidgets.QFormLayout()
    mun = QtWidgets.QComboBox()
    mun.addItems(SA.MUNICIPIOS)
    mun.setCurrentText(municipio(doc))
    form.addRow("Ordenanza de las salidas de aire", mun)
    lay.addLayout(form)
    exs, es = expulsiones(doc), []
    if exs:
        t2 = _tabla(len(exs), ("Expulsión", "m³/h", "Ventana en su fachada (m)", "Ventana en otra fachada (m)",
                               "Altura sobre la acera (m)"))
        for i, (o, b) in enumerate(exs):
            ensure_outlet_props(o)
            t2.setItem(i, 0, QtWidgets.QTableWidgetItem(o.Label))
            t2.setItem(i, 1, QtWidgets.QTableWidgetItem(f"{b.q:.0f}"))
            w = tuple(_spin(getattr(o, k), 2, special="sin medir") for k in (
                "VentanaMismaFachada", "VentanaOtraFachada", "AlturaSobreAcera"))
            for k, x in enumerate(w):
                t2.setCellWidget(i, 2 + k, x)
            es.append((o, w))
        t2.resizeColumnsToContents()
        lay.addWidget(t2)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    add_help(bb, CMD_DATOS)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    if not dlg.exec():
        return False
    objects.begin(doc, "Datos del gimnasio")
    for lc, (tipo, pers, carga, tr) in ws:
        lc.Sala, lc.Personas = tipo.currentText(), int(pers.value())
        lc.CaudalCarga, lc.Transferencia = carga.value(), tr.value()
        lc.Proxy.execute(lc)
    set_municipio(doc, mun.currentText())
    for o, w in es:
        o.VentanaMismaFachada, o.VentanaOtraFachada, o.AlturaSobreAcera = (x.value() for x in w)
    doc.recompute()
    if any(objects.proxy_type(o) == "RedAire_Terminal" for o in doc.Objects):
        reparto(doc)
    from . import guide_panel
    guide_panel.mark(doc, "gimnasio_datos")
    objects.end(doc)
    return True
