# SPDX-License-Identifier: GPL-3.0-or-later
"""Organizador del proyecto (como el Esquema de SketchUp), ordenado como el IFC.

Panel fijo con pestañas:
  - Plantas: planta (IfcBuildingStorey) → red → clase IFC → elementos.
  - Sistemas: circuito (IfcDistributionSystem) → red → clase IFC → elementos.
  - Etiquetas: etiquetas libres (fase, zona, existente / nuevo...) con su ojo.
  - Escenas: vistas guardadas (cámara, planta activa, visibilidad, estilo y rayos X).
Arriba: buscador, estilo del 3D (tipo, circuito, velocidad, estado) y rayos X.

Ojo (casilla) en plantas, sistemas, redes, objetos y etiquetas; clic selecciona (un tramo o una pieza:
sus caras de la red) y centra la vista; doble clic cambia el nombre.
"""
from __future__ import annotations

import json

import FreeCAD as App

from ..core import organizer as org
from ..core.model import SYSTEM_LABELS
from . import objects

TAG_PROP = "RedAireEtiquetas"
SCENES_OBJ = "RedAire_Escenas"


# ------------------------------------------------------------------ datos (sin Qt)
def networks(doc):
    return [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Network"] if doc else []


def _source(net):
    try:
        return net.Proxy._source_obj
    except Exception:
        return None


def network_node(net) -> org.Node:
    """Red → grupos por clase IFC: equipos, terminales y compuertas (objetos) y tramos y piezas (caras)."""
    estado = getattr(net, "Estado", "") or "sin calcular"
    node = org.Node(net.Label, "red", net.Name, info=estado, ref=(net.Name, None))
    items, classes = [], {}
    seen = set()
    objs = [o for o in [_source(net)] if o is not None] + list(getattr(net, "Elementos", []) or [])
    for o in objs:
        if o is None or o.Name in seen:
            continue
        seen.add(o.Name)
        cls = org.object_ifc_class(objects.proxy_type(o), getattr(o, "TipoEquipo", ""),
                                   getattr(o, "Tipo", "") or getattr(o, "TipoPerdida", ""))
        info = ""
        if objects.proxy_type(o) == "RedAire_Terminal":
            info = f"{getattr(o, 'Modelo', '')} · {float(getattr(o, 'Caudal', 0) or 0):.0f} m³/h"
        elif objects.proxy_type(o) == "RedAire_Source":
            info = getattr(o, "ModeloVentilador", "") or getattr(o, "Catalogo", "")
        n = org.Node(o.Label, "objeto", o.Name, info=info.strip(" ·"),
                     ref=(net.Name, ("term", o.Label)) if objects.proxy_type(o) == "RedAire_Terminal" else ())
        items.append(n)
        classes[id(n)] = cls
    for key, start, count, _, label, info in objects.FACE_MAP.get(net.Name, []):
        if key[0] in ("term", "fan", "rec"):
            continue                                 # ya salen como objetos
        fit_kind = info if key[0] == "fit" else ""
        n = org.Node(label, "parte", net.Name, tuple(f"Face{i}" for i in range(start, start + count)), info,
                     ref=(net.Name, key))
        items.append(n)
        classes[id(n)] = org.key_ifc_class(key, fit_kind)
    node.children = org.group_children(items, classes)
    return node


def floors_tree(doc):
    """Plantas → redes (las redes sin planta, al final)."""
    from . import floors as fl
    out, used = [], set()
    nets = networks(doc)
    for f in fl.floors(doc):
        n = org.Node(f.Label, "planta", f.Name, info=f"suelo {f.Cota:.0f} mm · IfcBuildingStorey")
        t = fl.template_of(f)
        if t is not None:
            n.children.append(org.Node("Plantilla DXF", "objeto", t.Name, info=getattr(f, "ArchivoDXF", "")))
        for net in nets:
            if getattr(net, "Planta", "") == f.Label:
                n.children.append(network_node(net))
                used.add(net.Name)
        out.append(n)
    rest = [network_node(n) for n in nets if n.Name not in used]
    if rest:
        out.append(org.Node("Sin planta", "planta", info="se exporta en la planta por defecto", children=rest))
    return out


def systems_tree(doc):
    """Circuitos (IfcDistributionSystem) → redes, aunque crucen plantas."""
    from ..core.bim import SYSTEM_ENUM
    out = {}
    for net in networks(doc):
        sysk = getattr(net, "TipoRed", "") or "sin circuito"
        lab = SYSTEM_LABELS.get(sysk, sysk).capitalize()
        node = out.setdefault(sysk, org.Node(lab, "sistema", info=f"IfcDistributionSystem · {SYSTEM_ENUM.get(sysk, '—')}"))
        nn = network_node(net)
        nn.info = f"{getattr(net, 'Planta', '') or 'sin planta'} · {nn.info}"
        node.children.append(nn)
    return list(out.values())


def tags_of(o):
    return list(getattr(o, TAG_PROP, []) or [])


@objects.undoable("Etiquetas")
def set_tags(o, tags):
    if not hasattr(o, TAG_PROP):
        o.addProperty("App::PropertyStringList", TAG_PROP, "RedAire",
                      "Etiquetas libres del elemento (fase, zona, existente / nuevo / desmontar...); van al IFC")
    setattr(o, TAG_PROP, sorted(set(t for t in tags if t)))


def tags_tree(doc):
    """Etiquetas → objetos que la llevan."""
    out = {}
    for o in doc.Objects if doc else []:
        for t in tags_of(o):
            out.setdefault(t, org.Node(t, "etiqueta")).children.append(org.Node(o.Label, "objeto", o.Name))
    for n in out.values():
        n.info = f"{len(n.children)} elementos"
    return [out[k] for k in sorted(out)]


def node_objects(doc, node) -> list:
    """Objetos de FreeCAD bajo un nodo (para el ojo): la red con sus equipos, terminales y plantilla."""
    names = []

    def walk(n):
        if n.obj and n.kind in ("red", "objeto", "planta") and n.obj not in names:
            names.append(n.obj)
        for c in n.children:
            walk(c)
    walk(node)
    out = []
    for nm in names:
        o = doc.getObject(nm)
        if o is None:
            continue
        if getattr(o, "RedAirePlanta", False):
            continue                                       # el grupo de la planta no se oculta él mismo
        out.append(o)
        if objects.proxy_type(o) == "RedAire_Network":
            out += [x for x in objects.auto_lines(doc, o)] if getattr(o, "LineasAuto", False) else list(o.Lineas)
    return out


def set_visible(doc, node, on: bool) -> int:
    n = 0
    for o in node_objects(doc, node):
        try:
            o.ViewObject.Visibility = bool(on)
            n += 1
        except Exception:
            pass
    return n


def card(doc, node) -> str:
    """Ficha HTML del nodo: red, tramo o terminal calculados ('' si no hay datos)."""
    if node is None or not node.ref or node.ref[0] not in objects.RESULTS:
        return ""
    net_name, key = node.ref
    _, res = objects.RESULTS[net_name]
    net = doc.getObject(net_name) if doc else None
    if key is None:
        return org.card_html(org.network_card(res, net.Label if net else net_name, getattr(net, "Estado", "")))
    if key[0] == "seg" and key[1] in res.segments:
        return org.card_html(org.segment_card(res.segments[key[1]]))
    if key[0] == "term":
        tr = next((t for tid, t in res.terminals.items() if tid == key[1] or t.name == key[1]), None)
        if tr is not None:
            return org.card_html(org.terminal_card(tr))
    return ""


def report(doc, node, path: str) -> str:
    """Informe CSV (Excel) de lo que hay bajo el nodo: redes, tramos y terminales calculados."""
    items = []
    for net_name, keys in org.scope(node).items():
        if net_name not in objects.RESULTS:
            continue
        net = doc.getObject(net_name)
        items.append((net.Label if net else net_name, objects.RESULTS[net_name][1], keys))
    return org.write_csv(path, org.report_rows(items), f"{doc.Label} · {node.label}")


# ------------------------------------------------------------------ estilos y rayos X
def apply_style(doc, style: str) -> int:
    try:
        App.ParamGet(objects.PARAMS_RA).SetString(objects.STYLE_PARAM, style)
    except Exception:
        pass
    return sum(1 for n in networks(doc) if objects.apply_style(n, style))


def set_xray(doc, on: bool) -> None:
    for o in doc.Objects if doc else []:
        if objects.proxy_type(o) in ("RedAire_Network", "RedAire_Source", "RedAire_Recovery"):
            try:
                o.ViewObject.Transparency = org.XRAY_TRANSPARENCY if on else 0
            except Exception:
                pass


# ------------------------------------------------------------------ escenas
def _scenes_obj(doc, create=False):
    o = doc.getObject(SCENES_OBJ) if doc else None
    if o is None and create:
        o = doc.addObject("App::FeaturePython", SCENES_OBJ)
        o.addProperty("App::PropertyStringList", "Escenas", "RedAire", "Vistas guardadas (JSON por escena)")
        o.Label = "Escenas RedAire"
        try:
            o.ViewObject.ShowInTree = False
        except Exception:
            pass
    return o


def scenes(doc) -> list:
    o = _scenes_obj(doc)
    out = []
    for line in (getattr(o, "Escenas", []) if o is not None else []):
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def _write_scenes(doc, lst):
    o = _scenes_obj(doc, create=True)
    o.Escenas = [json.dumps(s, ensure_ascii=False) for s in lst]


def capture(doc, name: str, camera: str = "", style: str = "", xray: bool = False) -> dict:
    """Escena: cámara, planta activa, objetos ocultos de RedAire, estilo y rayos X."""
    from . import floors as fl
    hidden = []
    for o in doc.Objects:
        if objects.proxy_type(o) or fl.is_template(o):
            try:
                if not o.ViewObject.Visibility:
                    hidden.append(o.Name)
            except Exception:
                pass
    return {"nombre": name, "camara": camera, "planta": fl._active_label(), "ocultos": hidden,
            "estilo": style or objects.current_style(), "rayosx": bool(xray)}


@objects.undoable("Guardar escena")
def save_scene(doc, scene: dict) -> None:
    lst = [s for s in scenes(doc) if s.get("nombre") != scene["nombre"]] + [scene]
    _write_scenes(doc, lst)


@objects.undoable("Borrar escena")
def delete_scene(doc, name: str) -> None:
    _write_scenes(doc, [s for s in scenes(doc) if s.get("nombre") != name])


def restore(doc, scene: dict, view=None) -> None:
    """Va a la escena: visibilidad, planta activa, estilo, rayos X y cámara."""
    from . import floors as fl
    hidden = set(scene.get("ocultos", []))
    for o in doc.Objects:
        if objects.proxy_type(o) or fl.is_template(o):
            try:
                o.ViewObject.Visibility = o.Name not in hidden
            except Exception:
                pass
    f = next((x for x in fl.floors(doc) if x.Label == scene.get("planta")), None)
    if f is not None:
        fl.activate(f)
        for o in doc.Objects:                            # activar deja solo su plantilla: se respeta la escena
            if fl.is_template(o):
                try:
                    o.ViewObject.Visibility = o.Name not in hidden
                except Exception:
                    pass
    apply_style(doc, scene.get("estilo", "tipo"))
    set_xray(doc, bool(scene.get("rayosx")))
    if view is not None and scene.get("camara"):
        try:
            view.setCamera(scene["camara"])
        except Exception:
            pass


# ------------------------------------------------------------------ panel (Qt)
_DOCK = None


class OrganizerPanel:
    """Pestañas Plantas / Sistemas / Etiquetas / Escenas con buscador, estilo y rayos X."""

    def getStandardButtons(self):
        """Aceptar, Cancelar y Ayuda («?»: ficha de la herramienta)."""
        from .qt import QtWidgets
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Help

    def helpRequested(self):
        from .whatsthis import show
        show("RedAire_Organizer")

    def __init__(self, doc):
        from .qt import QtWidgets
        self.doc = doc
        self.form = w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        top = QtWidgets.QHBoxLayout()
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Buscar: R-0, 20-DH, T12, extracción…")
        self.search.textChanged.connect(lambda *_: self.refresh())
        top.addWidget(self.search)
        lay.addLayout(top)
        st = QtWidgets.QHBoxLayout()
        self.style = QtWidgets.QComboBox()
        for k in org.STYLES:
            self.style.addItem(org.STYLE_LABELS[k], k)
        i = self.style.findData(objects.current_style())
        self.style.setCurrentIndex(max(0, i))
        self.style.currentIndexChanged.connect(lambda *_: apply_style(self.doc, self.style.currentData()))
        self.xray = QtWidgets.QCheckBox("Rayos X")
        self.xray.toggled.connect(lambda on: set_xray(self.doc, on))
        st.addWidget(QtWidgets.QLabel("Estilo"))
        st.addWidget(self.style, 1)
        st.addWidget(self.xray)
        lay.addLayout(st)
        # corte horizontal (plano de sección): aísla una planta; el corte superior se mueve con la barra
        from .qt import QtCore
        ct = QtWidgets.QHBoxLayout()
        self.cut = QtWidgets.QCheckBox("Corte")
        self.cut.setToolTip("Deja solo la franja de la planta activa (o la elegida en el árbol)")
        self.cut.toggled.connect(lambda *_: self.apply_cut())
        self.cut_h = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.cut_h.setRange(0, 100)
        self.cut_h.setValue(100)
        self.cut_h.setToolTip("Altura del corte superior dentro de la planta")
        self.cut_h.valueChanged.connect(lambda *_: self.apply_cut())
        self.cut_lbl = QtWidgets.QLabel("")
        ct.addWidget(self.cut)
        ct.addWidget(self.cut_h, 1)
        ct.addWidget(self.cut_lbl)
        lay.addLayout(ct)
        self.tabs = QtWidgets.QTabWidget()
        self.trees = {}
        for key in ("plantas", "sistemas", "etiquetas"):
            t = QtWidgets.QTreeWidget()
            t.setHeaderLabels(["Nombre", "Datos"])
            t.setColumnWidth(0, 220)
            t.itemChanged.connect(self._checked)
            t.itemClicked.connect(self._clicked)
            t.itemDoubleClicked.connect(self._rename)
            self.trees[key] = t
        self.tabs.addTab(self.trees["plantas"], "Plantas")
        self.tabs.addTab(self.trees["sistemas"], "Sistemas")
        tag_page = QtWidgets.QWidget()          # etiquetas: su árbol y los botones debajo
        tl = QtWidgets.QVBoxLayout(tag_page)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.trees["etiquetas"])
        tr = QtWidgets.QHBoxLayout()
        self.tag_edit = QtWidgets.QLineEdit()
        self.tag_edit.setPlaceholderText("Fase 1, Zona A, Existente, Nuevo, Desmontar…")
        tr.addWidget(self.tag_edit, 1)
        for text, fn in (("Poner a la selección", self.tag_add), ("Quitar", self.tag_remove)):
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(fn)
            tr.addWidget(b)
        tl.addLayout(tr)
        self.tabs.addTab(tag_page, "Etiquetas")
        # escenas
        sc = QtWidgets.QWidget()
        sl = QtWidgets.QVBoxLayout(sc)
        self.scene_list = QtWidgets.QListWidget()
        self.scene_list.itemDoubleClicked.connect(lambda *_: self.scene_go())
        sl.addWidget(self.scene_list)
        sr = QtWidgets.QHBoxLayout()
        for text, fn in (("Guardar vista actual", self.scene_save), ("Ir", self.scene_go),
                         ("Actualizar", self.scene_update), ("Borrar", self.scene_delete),
                         ("Lámina", self.scene_sheet)):
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(fn)
            sr.addWidget(b)
        sl.addLayout(sr)
        self.tabs.addTab(sc, "Escenas")
        lay.addWidget(self.tabs, 1)
        self.card = QtWidgets.QTextBrowser()             # ficha del elemento (como «Info. de la entidad»)
        self.card.setMaximumHeight(170)
        self.card.setPlaceholderText("Ficha: clic en una red, un tramo o un terminal.")
        lay.addWidget(self.card)
        rb = QtWidgets.QPushButton("Informe de lo seleccionado (Excel, CSV)")
        rb.clicked.connect(self.report_selected)
        lay.addWidget(rb)
        self._current = None
        self.status = QtWidgets.QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self._nodes = {}
        self._busy = False
        self._sig = None
        self.refresh()

    # -------------------------------------------------- árbol
    def signature(self):
        d = self.doc
        if d is None:
            return None
        return (d.Name, len(d.Objects), tuple((n.Label, getattr(n, "Estado", ""), getattr(n, "Planta", ""))
                                              for n in networks(d)),
                tuple(len(objects.FACE_MAP.get(n.Name, [])) for n in networks(d)),
                tuple((o.Name, o.Label, tuple(tags_of(o))) for o in d.Objects if tags_of(o)))

    def refresh(self, force=True):
        from .qt import QtCore, QtWidgets
        sig = self.signature()
        if not force and sig == self._sig:
            return
        self._sig = sig
        self._busy = True
        self._nodes = {}
        text = self.search.text().strip()
        data = {"plantas": floors_tree(self.doc) if self.doc else [],
                "sistemas": systems_tree(self.doc) if self.doc else [],
                "etiquetas": tags_tree(self.doc) if self.doc else []}
        for key, roots in data.items():
            tree = self.trees[key]
            tree.clear()

            def add(parent, n):
                if not n.find(text):
                    return
                it = QtWidgets.QTreeWidgetItem([n.label, n.info])
                if n.kind in ("planta", "sistema", "red", "objeto", "etiqueta") and (n.obj or n.children):
                    it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
                    it.setCheckState(0, QtCore.Qt.Checked if self._visible(n) else QtCore.Qt.Unchecked)
                self._nodes[id(it)] = n
                it.setData(0, QtCore.Qt.UserRole, id(it))
                if parent is None:
                    tree.addTopLevelItem(it)
                else:
                    parent.addChild(it)
                for c in n.children:
                    add(it, c)
                if text or n.kind in ("planta", "sistema"):
                    it.setExpanded(True)
            for r in roots:
                add(None, r)
        self._refresh_scenes()
        self._busy = False
        nets = networks(self.doc)
        self.status.setText(f"{len(nets)} redes. Clic: selecciona · doble clic: renombra · casilla: muestra u oculta."
                            if self.doc else "Abre o crea un documento.")

    def _visible(self, n):
        if self.doc is None:
            return True
        objs = node_objects(self.doc, n)
        try:
            return not objs or any(o.ViewObject.Visibility for o in objs)
        except Exception:
            return True

    def node(self, it):
        return self._nodes.get(id(it))

    def _checked(self, it, col):
        from .qt import QtCore
        if self._busy or col != 0 or self.doc is None:
            return
        n = self.node(it)
        if n is None:
            return
        set_visible(self.doc, n, it.checkState(0) == QtCore.Qt.Checked)

    def _clicked(self, it, col=0):
        n = self.node(it)
        self._current = n
        try:
            self.card.setHtml(card(self.doc, n) if n is not None else "")
        except Exception:
            self.card.setHtml("")
        if n is None or self.doc is None or not n.obj:
            return
        try:
            import FreeCADGui as Gui
            Gui.Selection.clearSelection()
            if n.sub:
                Gui.Selection.addSelection(self.doc.Name, n.obj, list(n.sub))
            else:
                Gui.Selection.addSelection(self.doc.Name, n.obj)
            Gui.SendMsgToActiveView("ViewSelection")
        except Exception:
            pass

    def _rename(self, it, col=0):
        from .qt import QtWidgets
        n = self.node(it)
        if n is None or self.doc is None or not n.obj or n.kind == "parte":
            return
        o = self.doc.getObject(n.obj)
        if o is None:
            return
        name, ok = QtWidgets.QInputDialog.getText(self.form, "Cambiar nombre", "Nombre", text=o.Label)
        if ok and name.strip():
            o.Label = name.strip()
            self.refresh()

    def cut_floor(self):
        """Planta del corte: la elegida en el árbol de plantas o, si no, la activa."""
        from . import floors as fl
        n = self._current
        if n is not None and n.kind == "planta" and n.obj:
            o = self.doc.getObject(n.obj)
            if o is not None:
                return o.Label
        return fl._active_label() or (fl.floors(self.doc)[0].Label if fl.floors(self.doc) else "")

    def apply_cut(self):
        from . import floors as fl
        from . import sections
        if self.doc is None:
            return
        if not self.cut.isChecked():
            sections.clear()
            self.cut_lbl.setText("")
            return
        name = self.cut_floor()
        slab = org.floor_slab([(f.Label, f.Cota) for f in fl.floors(self.doc)], name)
        if slab is None:
            self.cut_lbl.setText("sin plantas")
            return
        z0, z1 = slab
        top = z0 + (z1 - z0) * self.cut_h.value() / 100.0
        ok = sections.set_cut(z0, top)
        self.cut_lbl.setText(f"{name}: hasta {top - z0:.0f} mm" if ok else "no disponible")

    def report_selected(self, path=None):
        """CSV de lo que hay bajo el nodo elegido (planta, sistema, red, grupo o elemento)."""
        import os
        import re
        import tempfile
        from .qt import QtCore, QtGui
        n = self._current
        if n is None or self.doc is None or not org.scope(n):
            self.status.setText("Elige en el árbol una planta, un sistema, una red, un grupo o un elemento calculado.")
            return None
        if path is None:
            folder = os.path.dirname(self.doc.FileName) if getattr(self.doc, "FileName", "") else tempfile.gettempdir()
            slug = re.sub(r"[^\w-]+", "_", n.label).strip("_") or "seleccion"
            path = os.path.join(folder, f"{self.doc.Label}_informe_{slug}.csv")
        out = report(self.doc, n, path)
        self.status.setText(f"Informe: {out}")
        try:
            if App.GuiUp:
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(out))
        except Exception:
            pass
        return out

    # -------------------------------------------------- etiquetas
    def _selected_objects(self):
        try:
            import FreeCADGui as Gui
            return [s.Object for s in Gui.Selection.getSelectionEx()]
        except Exception:
            return []

    def tag_add(self):
        tag = self.tag_edit.text().strip()
        sel = self._selected_objects()
        if not tag or not sel:
            self.status.setText("Escribe la etiqueta y selecciona en la vista o en el árbol los elementos.")
            return
        for o in sel:
            set_tags(o, tags_of(o) + [tag])
        self.status.setText(f"«{tag}» puesta a {len(sel)} elementos.")
        self.refresh()

    def tag_remove(self):
        tag = self.tag_edit.text().strip()
        for o in self._selected_objects():
            if tag in tags_of(o):
                set_tags(o, [t for t in tags_of(o) if t != tag])
        self.refresh()

    # -------------------------------------------------- escenas
    def _refresh_scenes(self):
        self.scene_list.clear()
        for s in scenes(self.doc) if self.doc else []:
            self.scene_list.addItem(s.get("nombre", ""))

    def _camera(self):
        try:
            import FreeCADGui as Gui
            return Gui.ActiveDocument.ActiveView.getCamera()
        except Exception:
            return ""

    def scene_save(self, name=None):
        from .qt import QtWidgets
        if self.doc is None:
            return
        if not name:
            name, ok = QtWidgets.QInputDialog.getText(self.form, "Guardar escena", "Nombre de la escena",
                                                      text=f"Escena {len(scenes(self.doc)) + 1}")
            if not ok or not name.strip():
                return
        save_scene(self.doc, capture(self.doc, name.strip(), self._camera(), self.style.currentData(),
                                     self.xray.isChecked()))
        self._refresh_scenes()

    def _current_scene(self):
        it = self.scene_list.currentItem()
        return next((s for s in scenes(self.doc) if it is not None and s.get("nombre") == it.text()), None)

    def scene_go(self):
        s = self._current_scene()
        if s is None:
            return
        view = None
        try:
            import FreeCADGui as Gui
            view = Gui.ActiveDocument.ActiveView
        except Exception:
            pass
        self.xray.blockSignals(True)
        self.xray.setChecked(bool(s.get("rayosx")))
        self.xray.blockSignals(False)
        self.style.blockSignals(True)
        self.style.setCurrentIndex(max(0, self.style.findData(s.get("estilo", "tipo"))))
        self.style.blockSignals(False)
        restore(self.doc, s, view)
        self.refresh()

    def scene_update(self):
        s = self._current_scene()
        if s is not None:
            self.scene_save(s["nombre"])

    def scene_delete(self):
        s = self._current_scene()
        if s is not None:
            delete_scene(self.doc, s["nombre"])
            self._refresh_scenes()

    def scene_sheet(self):
        """Lámina con cajetín (PDF y DXF) de la escena elegida: su planta y solo sus redes visibles."""
        s = self._current_scene()
        if s is None:
            self.status.setText("Elige una escena de la lista.")
            return
        from .commands import plan_sheets
        out = plan_sheets(self.doc, scenes=[s])
        self.status.setText(f"Lámina: {out[0]}" if out else "No hay redes calculadas visibles en esa escena.")

    def set_doc(self, doc):
        if doc is not self.doc:
            self.doc = doc
            self.refresh()


def start(doc=None):
    """Abre (o trae delante) el organizador, acoplado junto al panel de plantas."""
    global _DOCK
    import FreeCADGui as Gui
    from .qt import QtCore, QtWidgets
    doc = doc or App.ActiveDocument
    if _DOCK is None:
        mw = Gui.getMainWindow()
        panel = OrganizerPanel(doc)
        dock = QtWidgets.QDockWidget("RedAire · Organizador", mw)
        dock.setObjectName("RedAireOrganizador")
        dock.setWidget(panel.form)
        mw.addDockWidget(QtCore.Qt.LeftDockWidgetArea, dock)
        other = mw.findChild(QtWidgets.QDockWidget, "RedAirePlantas")
        if other is not None:
            try:
                mw.tabifyDockWidget(other, dock)
            except Exception:
                pass

        def follow():
            try:
                d = App.ActiveDocument
                if d is not panel.doc:
                    panel.set_doc(d)
                else:
                    panel.refresh(force=False)
            except Exception:
                pass
        timer = QtCore.QTimer(dock)
        timer.timeout.connect(follow)
        timer.start(1500)

        def visible(v):
            try:
                App.ParamGet(objects.PARAMS_RA).SetBool("PanelOrganizador", bool(v))
            except Exception:
                pass
        dock.visibilityChanged.connect(visible)
        _DOCK = (dock, panel, timer)
    dock, panel, _ = _DOCK
    panel.set_doc(doc)
    dock.show()
    dock.raise_()
    return panel


def show_if_wanted():
    """Al activar RedAire: el organizador vuelve si estaba abierto (por defecto, sí)."""
    try:
        if App.ParamGet(objects.PARAMS_RA).GetBool("PanelOrganizador", True):
            start()
    except Exception:
        pass
