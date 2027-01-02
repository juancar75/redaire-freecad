# SPDX-License-Identifier: GPL-3.0-or-later
"""Plano conjunto: la arquitectura en gris y encima lo de todos los bancos, cada sistema en su color (ver ``core/conjunto.py``).

Cada banco da lo suyo. RedAire, aquí. Los demás, con un módulo ``<paquete>.gui.conjunto`` que tenga ``sistemas(doc, planta_de)`` →
{nombre de planta: [conjunto.Sistema]}, donde ``planta_de(z)`` dice de qué planta es una cota. Si un banco no lo tiene, lo que haya
dibujado sale entero en un solo color: nada desaparece en silencio.

El plano de arquitectura se vuelve a leer del archivo de la planta (DXF, DWG, PDF o IFC cortado), con las capas que se ven. Si el archivo
ya no está, sale la plantilla del modelo, sin textos. No se escribe nunca en él.
"""
from __future__ import annotations

import importlib
import json
import os
import re

import FreeCAD as App
import FreeCADGui as Gui

from ..core import conjunto as cj
from ..core import dxf, pdf_out, sheet
from . import objects
from .qt import QtGui, QtWidgets
from .route_tool import show_step, step_label

PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"
OTROS = {"RedAgua": "redagua", "RedGas": "redgas"}              # banco → su paquete
#: lo de RedAire que no son conductos: tipo (core/plan_extras) → clave, nombre, color y capa
EXTRAS = {**dict.fromkeys(("natural",), ("natural", "Admisión natural", (0.0, 0.55, 0.25), "RA_NATURAL")),
          **dict.fromkeys(("detector", "central", "panel de alarma"), ("deteccion", "Detección de CO y NO2", (0.85, 0.10, 0.10), "RA_DETECCION")),
          **dict.fromkeys(("cuadro", "bomberos"), ("electrico", "Cuadros eléctricos", (0.75, 0.60, 0.0), "RA_ELECTRICO")),
          **dict.fromkeys(("silenciador", "compuerta", "pieza"), ("accesorios", "Silenciadores y compuertas", (0.45, 0.30, 0.15), "RA_ACCESORIOS")),
          **dict.fromkeys(("equipo",), ("equipos", "Ventiladores y recuperadores", (0.15, 0.15, 0.15), "RA_EQUIPOS"))}


def reparto(doc):
    """(nombres de las plantas de abajo arriba, función cota → planta). Sin plantas, todo en ''."""
    from . import floors as fl
    cs = [(f.Label, float(f.Cota)) for f in fl.floors(doc)]

    def planta_de(z: float) -> str:
        nombre = cs[0][0] if cs else ""
        for n, c in cs:
            if c <= z + 1.0:
                nombre = n
        return nombre
    return [n for n, _ in cs] or [""], planta_de


class _Monton:
    """Sistemas de un banco por planta, que se crean al usarlos."""

    def __init__(self, banco: str):
        self.banco, self.d = banco, {}

    def de(self, planta, clave, nombre, color, capa) -> cj.Sistema:
        return self.d.setdefault(planta, {}).setdefault(clave, cj.Sistema(f"{self.banco}:{clave}", nombre, self.banco, color, capa))

    def salida(self) -> dict:
        return {p: list(d.values()) for p, d in self.d.items()}


# ------------------------------------------------------------------ RedAire
def _de_redaire(doc, planta_de, avisos) -> dict:
    """Conductos por circuito, equipos y accesorios de RedAire."""
    from ..core import labels, load_config
    from ..core.model import SYSTEM_LABELS
    from . import commands, detail, plan_extras
    m = _Monton("RedAire")
    commands.auto_calculate(doc, show=False)
    todas = commands._networks(doc)
    nets = [n for n in todas if n.Name in objects.RESULTS]
    for n in todas:
        if n.Name not in objects.RESULTS:
            avisos.append(f"La red «{n.Label}» no se ha podido calcular y no sale.")
    tipo = {n.Name: getattr(n, "TipoRed", "") or "impulsion" for n in nets}

    def red(planta, nombre):
        k = tipo.get(nombre, "impulsion")
        return m.de(planta, k, SYSTEM_LABELS.get(k, k), objects.SYSTEM_LINE_COLORS.get(k, (0.15, 0.40, 0.90)), f"RA_{k.upper()}")

    def equipos(planta):
        return m.de(planta, *EXTRAS["equipo"])
    dibujadas, cajas = set(), []
    try:
        for cat, sh, d in detail._elements(doc):
            if cat in ("ins", "reg"):                            # aislamiento y registros: en el plano de conductos
                continue
            bb = sh.BoundBox
            planta = planta_de(bb.Center.z)
            lineas = [q for q in detail._project(sh, App.Rotation()) if len(q) >= 2]
            if "net" in d:
                s = red(planta, d["net"].Name)
                if lineas:
                    dibujadas.add(d["net"].Name)
            else:
                s = equipos(planta)
                if lineas:
                    cajas.append((bb.XMin, bb.YMin, bb.XMax, bb.YMax))
            s.lineas += lineas
    except Exception as e:
        App.Console.PrintWarning(f"RedAire: planta de sólidos no disponible ({e}); dibujo simplificado\n")
    for n in nets:
        vo = getattr(n, "ViewObject", None)
        if vo is not None and not getattr(vo, "Visibility", True):
            avisos.append(f"La red «{n.Label}» está oculta en el modelo y no sale. Hazla visible si la quieres.")
            nets = [x for x in nets if x is not n]
    if nets:
        cfg = load_config(objects.CONFIG_PATH)
        cfg = dict(cfg, etiquetas=dict(labels._cfg(cfg), modo="completo", tramo="{medida}", montante="{medida}", terminal="", equipo="{nombre}",
                                       altura_texto=250.0))
        its = commands.apply_adjustments(commands._label_items(doc, nets, cfg)[0], commands.label_adjustments(doc))
    else:
        its = []
    rotulados = []                                               # equipos que ya llevan su nombre
    for it in its:
        planta, nombre = planta_de(it.z), it.key.split(":")[0]
        s = equipos(planta) if it.kind in ("equipo", "equipo_caja") else red(planta, nombre)
        if it.kind == "flecha":
            (a, _), punta = labels.arrow_shape(it)
            if not it.hidden:
                s.flechas.append(((it.x, it.y), (punta[0][0] - a[0], punta[0][1] - a[1])))
            continue
        if nombre not in dibujadas and it.axis is not None:      # sin sólidos: el contorno del conducto
            s.lineas += _contorno(it.axis[0], it.axis[1], it.width)
        if nombre not in dibujadas and it.kind == "terminal" and it.node_xy:
            x, y = it.node_xy
            s.lineas.append([(x - 150, y - 150), (x + 150, y - 150), (x + 150, y + 150), (x - 150, y + 150), (x - 150, y - 150)])
        if it.text and not it.hidden:
            if it.kind in ("equipo", "equipo_caja"):
                rotulados.append((it.x, it.y))
            s.rotulos.append(cj.Rotulo(" ".join(it.text.split("\n")), it.x, it.y, it.angle))
    from ..core import plan_extras as px
    for e in plan_extras.collect(doc, {px.KINDS[k][0] for k in EXTRAS}):
        if e.kind not in EXTRAS:
            continue
        if e.kind == "equipo" and e.at and any(a - 500 <= e.at[0] <= c + 500 and b - 500 <= e.at[1] <= d + 500 for a, b, c, d in cajas):
            continue                                             # ya está dibujado con su caja
        s = m.de(planta_de(e.z), *EXTRAS[e.kind])
        s.lineas += [list(q) + ([q[0]] if e.closed else []) for q in e.polys]
        if e.mark and e.at and not (e.kind == "equipo" and any(abs(x - e.at[0]) + abs(y - e.at[1]) < 2000 for x, y in rotulados)):
            s.rotulos.append(cj.Rotulo(e.mark, e.at[0], e.at[1] + 450.0))
    return m.salida()


def _contorno(a, b, ancho):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = (dx * dx + dy * dy) ** 0.5 or 1.0
    ox, oy = -dy / n * ancho / 2, dx / n * ancho / 2
    return [[(a[0] + ox, a[1] + oy), (b[0] + ox, b[1] + oy)], [(a[0] - ox, a[1] - oy), (b[0] - ox, b[1] - oy)]]


# ------------------------------------------------------------------ los demás bancos
def _de_otro(doc, banco: str, paquete: str, planta_de, avisos) -> dict:
    """Lo de otro banco, con su propio módulo si lo tiene. Lo que ese módulo no conoce sale en un solo color: nada se calla."""
    from .bancos import PROP
    suyos = [o for o in doc.Objects if getattr(o, PROP, "") == banco]
    if not suyos:
        return {}
    propio: dict = {}
    try:
        propio = importlib.import_module(f"{paquete}.gui.conjunto").sistemas(doc, planta_de)
        if any(not s.vacio for ss in propio.values() for s in ss):
            suyos = [o for o in suyos if not type(getattr(o, "Proxy", None)).__module__.startswith(paquete + ".")]
    except ModuleNotFoundError as e:
        if e.name != f"{paquete}.gui.conjunto":
            avisos.append(f"Lo de {banco} sale en un solo color: {e}")
    except Exception as e:
        avisos.append(f"Lo de {banco} sale en un solo color: {e}")
    m = _Monton(banco)
    for o in suyos:
        sh = getattr(o, "Shape", None)
        vo = getattr(o, "ViewObject", None)
        if sh is None or sh.isNull() or not getattr(vo, "Visibility", True):
            continue
        s = m.de(planta_de(sh.BoundBox.Center.z), "todo", f"{banco}, lo demás" if propio else banco, (0.80, 0.12, 0.10), f"{banco.upper()}")
        for e in sh.Edges:
            try:
                q = [(p.x, p.y) for p in (e.discretize(Deflection=1.0) if e.Curve.TypeId != "Part::GeomLine" else [v.Point for v in e.Vertexes])]
            except Exception:
                continue
            if len(q) >= 2 and max(abs(x - q[0][0]) + abs(y - q[0][1]) for x, y in q) > 0.5:
                s.lineas.append(q)
    for planta, ss in m.salida().items():
        propio.setdefault(planta, []).extend(ss)
    return propio


def recoge(doc):
    """({planta: [Sistema]} con lo de todos los bancos y un color distinto para cada uno, avisos)."""
    plantas, planta_de = reparto(doc)
    avisos, out = [], {p: [] for p in plantas}
    partes = [_de_redaire(doc, planta_de, avisos)] + [_de_otro(doc, b, p, planta_de, avisos) for b, p in OTROS.items()]
    for d in partes:
        for planta, ss in d.items():
            out.setdefault(planta, []).extend(s for s in ss if not s.vacio)
    unicos = {}                                                  # el mismo sistema, del mismo color en todas las plantas
    for ss in out.values():
        for s in ss:
            unicos.setdefault(s.clave, s)
    cj.reparte_colores(list(unicos.values()), colores_elegidos())
    for ss in out.values():
        for s in ss:
            s.color = unicos[s.clave].color
    return out, avisos


# ------------------------------------------------------------------ arquitectura
def arquitectura(floor) -> cj.Arquitectura:
    """Plano de base de la planta, colocado en el modelo, con las capas que se ven."""
    from . import floors as fl
    if floor is None:
        return cj.Arquitectura(avisos=["El proyecto no tiene plantas: el plano sale sin arquitectura. Créalas en «Plantas y planos»."])
    kw = fl.placement_args(floor)
    ruta = getattr(floor, "ArchivoDXF", "")
    motivo = f"no encuentro «{ruta}»"
    if ruta and os.path.exists(ruta):
        try:
            d, _ = fl.read_plan(ruta, floor.Unidades, fl.plan_options(floor))
            ve = set(floor.Capas or [])
            a = cj.Arquitectura({n: [[dxf.place_point(p, **kw) for p in pl] for pl in pls] for n, pls in d.layers.items() if not ve or n in ve})
            for t in d.texts:
                if not ve or t.layer in ve:
                    x, y = dxf.place_point(t.pos, **kw)
                    a.textos.append(cj.TextoArq(t.text, x, y, t.height * kw["scale"], getattr(t, "angle", 0.0) + kw["angle_deg"]))
            a.avisos += [f"{floor.Label}: {w}" for w in d.warnings if w.startswith("No se dibujan")]
            return a
        except Exception as e:
            motivo = str(e)
    from .commands import _arch_polys
    q = _arch_polys(floor)
    if q:
        return cj.Arquitectura({"PLANO": q}, avisos=[f"{floor.Label}: uso la plantilla del modelo, sin textos ni capas ({motivo})."])
    return cj.Arquitectura(avisos=[f"{floor.Label}: sin plano de arquitectura. Cárgalo en «Plantas y planos»."])


# ------------------------------------------------------------------ preferencias del técnico
def colores_elegidos() -> dict:
    try:
        return {k: tuple(v) for k, v in json.loads(App.ParamGet(PARAMS).GetString("ConjuntoColores", "") or "{}").items()}
    except Exception:
        return {}


def guarda_color(clave: str, color) -> None:
    d = colores_elegidos()
    d[clave] = [round(c, 3) for c in color]
    App.ParamGet(PARAMS).SetString("ConjuntoColores", json.dumps(d))


def tono_elegido() -> str:
    try:
        t = App.ParamGet(PARAMS).GetString("ConjuntoTono", "medio")
    except Exception:
        t = "medio"
    return t if t in cj.TONOS else "medio"


# ------------------------------------------------------------------ salida
def exporta(doc, carpeta: str, recogido=None, plantas=None, claves=None, tono: str = "medio", papel: str = "auto", escala: int = 0,
            toda: bool = False, textos: bool = True, formatos=("dxf", "pdf")):
    """Un DXF y un PDF por planta con instalaciones. ``plantas`` y ``claves`` (sistemas): None = todo. Devuelve (rutas, avisos)."""
    from ..core import load_config
    from . import floors as fl
    from .commands import sheet_info
    por_planta, avisos = recogido or recoge(doc)
    avisos, rutas = list(avisos), []
    cfg = load_config(objects.CONFIG_PATH)
    os.makedirs(carpeta, exist_ok=True)
    fls = {f.Label: f for f in fl.floors(doc)}
    n = 0
    for planta, ss in por_planta.items():
        if plantas is not None and planta not in plantas:
            continue
        ss = [s for s in ss if claves is None or s.clave in claves]
        if not ss:
            avisos.append(f"{planta or 'Plano'}: no hay instalaciones de las elegidas y no se ha sacado.")
            continue
        n += 1
        f = fls.get(planta)
        arq = arquitectura(f)
        avisos += arq.avisos
        info = {**sheet_info(doc, cfg, planta, n), "numero": f"PC-{n:02d}", "programa": f"RedIFC {__import__('redaire').__version__}",
                "plano": "Plano conjunto de instalaciones" + (f" · {planta}" if planta else "")}
        h = cj.lamina(arq, ss, info, tono, papel, escala, toda, cfg, textos)
        avisos += [f"{planta or 'Plano'}: {a}" for a in h.notes]
        slug = re.sub(r"[^\w-]+", "_", planta).strip("_") or "planta"
        base = os.path.join(carpeta, f"{doc.Label}_conjunto_{slug}")
        if "dxf" in formatos:
            kw = fl.placement_args(f) if f is not None else dict(scale=1.0, angle_deg=0.0)
            rutas.append(cj.escribe_dxf(base + ".dxf", arq, ss, lambda q, a=kw: dxf.unplace_point(q, **a), kw["scale"], kw["angle_deg"],
                                        h.scale, tono, textos, float(sheet._cfg(cfg)["texto_mm"])))
        if "pdf" in formatos:
            rutas.append(pdf_out.write(h, base + ".pdf", info["plano"]))
    return rutas, list(dict.fromkeys(avisos))


# ------------------------------------------------------------------ cuadro
class Cuadro(QtWidgets.QDialog):
    """Plantas, sistemas con su color, gris del plano, papel y escala, y carpeta."""

    def __init__(self, doc, recogido, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        from .whatsthis import add_help
        self.setWindowTitle("RedIFC · Plano conjunto")
        lay = QtWidgets.QVBoxLayout(self)
        paso = step_label()
        lay.addWidget(paso)
        show_step(paso, "1) Marca las plantas y los sistemas.  2) Cambia un color o el gris, si quieres.  3) Elige la carpeta y pulsa «Sacar plano». "
                        "Por cada planta sale la arquitectura en gris con las instalaciones encima. El archivo del arquitecto no se toca.")
        por_planta = recogido[0]
        fila = QtWidgets.QHBoxLayout()
        self.plantas, self.sistemas, self.botones = {}, {}, {}
        g = QtWidgets.QGroupBox("Plantas")
        gl = QtWidgets.QVBoxLayout(g)
        for p, ss in por_planta.items():
            c = QtWidgets.QCheckBox((p or "Todo (sin plantas)") + ("" if ss else " (sin instalaciones)"))
            c.setChecked(bool(ss))
            c.setEnabled(bool(ss))
            gl.addWidget(c)
            self.plantas[p] = c
        gl.addStretch(1)
        fila.addWidget(g)
        g = QtWidgets.QGroupBox("Sistemas y su color")
        gl = QtWidgets.QGridLayout(g)
        unicos = {s.clave: s for ss in por_planta.values() for s in ss}
        for i, s in enumerate(unicos.values()):
            c = QtWidgets.QCheckBox(f"{s.banco} · {s.nombre}")
            c.setChecked(True)
            b = QtWidgets.QPushButton()
            b.setToolTip("Cambiar el color. Se recuerda para los próximos planos")
            b.setFixedWidth(46)
            b.clicked.connect(lambda *_, k=s.clave: self.cambia_color(k))
            gl.addWidget(c, i, 0)
            gl.addWidget(b, i, 1)
            self.sistemas[s.clave], self.botones[s.clave] = c, b
        gl.setRowStretch(len(unicos), 1)
        fila.addWidget(g, 1)
        lay.addLayout(fila)
        self.por_planta = por_planta
        for k, s in unicos.items():
            self._pinta(k, s.color)
        form = QtWidgets.QFormLayout()
        self.tono = QtWidgets.QComboBox()
        for k, (nombre, _, _) in cj.TONOS.items():
            self.tono.addItem(nombre, k)
        self.tono.setCurrentIndex(list(cj.TONOS).index(tono_elegido()))
        self.textos = QtWidgets.QCheckBox("Con los textos del plano (nombres de salas…)")
        self.textos.setChecked(True)
        self.papel = QtWidgets.QComboBox()
        for t, k in [("Automático", "auto")] + [(p, p) for p in sheet.PAPERS]:
            self.papel.addItem(t, k)
        self.escala = QtWidgets.QComboBox()
        for t, k in [("Automática", 0)] + [(f"1:{e}", e) for e in sheet.SCALES]:
            self.escala.addItem(t, k)
        self.encuadre = QtWidgets.QComboBox()
        self.encuadre.addItem("Las instalaciones y 2 m alrededor", False)
        self.encuadre.addItem("El plano de arquitectura entero", True)
        for t, w in (("Gris de la arquitectura", self.tono), ("", self.textos), ("Papel", self.papel), ("Escala", self.escala), ("Qué se ve en el PDF", self.encuadre)):
            form.addRow(t, w)
        lay.addLayout(form)
        fila = QtWidgets.QHBoxLayout()
        self.dxf, self.pdf = QtWidgets.QCheckBox("DXF (AutoCAD, GstarCAD)"), QtWidgets.QCheckBox("PDF para imprimir")
        for c in (self.dxf, self.pdf):
            c.setChecked(True)
            fila.addWidget(c)
        fila.addStretch(1)
        lay.addLayout(fila)
        fila = QtWidgets.QHBoxLayout()
        self.carpeta = QtWidgets.QLineEdit(os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~"))
        b = QtWidgets.QPushButton("Carpeta…")
        b.clicked.connect(self._elige_carpeta)
        fila.addWidget(QtWidgets.QLabel("Carpeta"))
        fila.addWidget(self.carpeta, 1)
        fila.addWidget(b)
        lay.addLayout(fila)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.button(QtWidgets.QDialogButtonBox.Ok).setText("Sacar plano")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        add_help(bb, "RedAire_Joint")
        lay.addWidget(bb)

    def _pinta(self, clave, color):
        r, g, b = (int(round(c * 255)) for c in color)
        self.botones[clave].setStyleSheet(f"QPushButton {{ background: rgb({r},{g},{b}); border: 1px solid #555; min-height: 16px; }}")

    def cambia_color(self, clave):
        """Color de un sistema, en todas las plantas, y se recuerda."""
        ss = [s for v in self.por_planta.values() for s in v if s.clave == clave]
        q = QtWidgets.QColorDialog.getColor(QtGui.QColor.fromRgbF(*ss[0].color), self, f"Color de {ss[0].nombre}")
        if not q.isValid():
            return
        color = (q.redF(), q.greenF(), q.blueF())
        for s in ss:
            s.color = color
        guarda_color(clave, color)
        self._pinta(clave, color)

    def _elige_carpeta(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Carpeta del plano conjunto", self.carpeta.text())
        if d:
            self.carpeta.setText(d)

    def eleccion(self) -> dict:
        return {"plantas": [k for k, c in self.plantas.items() if c.isChecked()], "claves": {k for k, c in self.sistemas.items() if c.isChecked()},
                "tono": self.tono.currentData(), "papel": self.papel.currentData(), "escala": self.escala.currentData(),
                "toda": self.encuadre.currentData(), "textos": self.textos.isChecked(),
                "formatos": [k for k, c in (("dxf", self.dxf), ("pdf", self.pdf)) if c.isChecked()]}


def dialogo(doc, run: bool = True):
    """Cuadro y exportación. Devuelve las rutas, o None si se cancela o no hay nada que sacar."""
    from .whatsthis import message
    recogido = recoge(doc)

    def di(txt, mal=False):
        message(Gui.getMainWindow(), "RedIFC · Plano conjunto", txt, "RedAire_Joint", warning=mal)
    if not any(recogido[0].values()):
        di("Todavía no hay instalaciones que sacar.\n" + "\n".join(recogido[1]), True)
        return None
    d = Cuadro(doc, recogido)
    if run and d.exec() != QtWidgets.QDialog.Accepted:
        return None
    e = d.eleccion()
    App.ParamGet(PARAMS).SetString("ConjuntoTono", e["tono"])
    try:
        rutas, avisos = exporta(doc, d.carpeta.text().strip() or os.path.expanduser("~"), recogido, **e)
    except OSError as err:
        di(f"No he podido escribir en esa carpeta: {err}", True)
        return None
    di((f"{len(rutas)} archivo(s):\n" + "\n".join(rutas) if rutas else "No ha salido ningún plano: marca alguna planta, algún sistema y DXF o PDF.")
       + ("\n\nA tener en cuenta:\n" + "\n".join("- " + a for a in avisos) if avisos else ""), not rutas)
    return rutas or None
