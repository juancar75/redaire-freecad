# SPDX-License-Identifier: GPL-3.0-or-later
"""Exportar a DXF y a IFC, guiado: un cuadro dice qué va a salir y deja elegir antes de escribir nada.

- **DXF** (plano por planta para GstarCAD/AutoCAD): plantas, capas (conductos y su leyenda siempre; zona de
  garaje, estructura, equipos, accesorios, admisión natural, detección, cuadros, Voronoi y CFD a elegir) y carpeta.
  Marcas cortas junto a cada elemento y leyenda aparte.
- **IFC**: lo que irá (tramos, montantes, pantalones, bloqueos, piezas, terminales, ventiladores, detección,
  cuadros, admisión natural, silenciadores, zonas como IfcSpace, vigas y pilares propios), con un sistema por
  circuito. Calcula, genera el modelo BIM y exporta de una vez.
"""
from __future__ import annotations

import os

import FreeCAD as App
import FreeCADGui as Gui

from ..core import plan_extras as px
from . import objects
from .qt import QtWidgets
from .route_tool import show_step, step_label


def _box(parent, title, entries):
    """Grupo de casillas: entries = [(clave, texto, marcada)]. Devuelve (grupo, {clave: casilla})."""
    g = QtWidgets.QGroupBox(title, parent)
    lay = QtWidgets.QVBoxLayout(g)
    out = {}
    for key, txt, on in entries:
        cb = QtWidgets.QCheckBox(txt)
        cb.setChecked(on)
        lay.addWidget(cb)
        out[key] = cb
    return g, out


def _buttons(dlg, ok_text, help_cmd):
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    bb.button(QtWidgets.QDialogButtonBox.Ok).setText(ok_text)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    from .whatsthis import add_help
    add_help(bb, help_cmd)
    return bb


# ------------------------------------------------------------------ DXF
def dxf_counts(doc):
    """{capa: nº de elementos} de lo que no es conducto (para que el técnico vea qué hay)."""
    from . import plan_extras
    n = {}
    for e in plan_extras.collect(doc, [k for k, _t, _on in px.LAYER_CHOICES]):
        n[e.layer] = n.get(e.layer, 0) + 1
    return n


class DxfDialog(QtWidgets.QDialog):
    def __init__(self, doc):
        super().__init__(Gui.getMainWindow())
        from . import floors as fl
        self.doc = doc
        self.setWindowTitle("RedAire · Exportar plano DXF")
        lay = QtWidgets.QVBoxLayout(self)
        self.step = step_label()
        lay.addWidget(self.step)
        show_step(self.step, "1) Marca las plantas.  2) Marca las capas que quieres además de los conductos.  "
                             "3) Elige la carpeta y pulsa «Exportar DXF». Sale un DXF por planta en las coordenadas "
                             "del plano de arquitectura, con marcas cortas y la leyenda aparte.")
        fls = fl.floors(doc)
        self.floor_box, self.floors = _box(self, "Plantas", [(f.Label, f"{f.Label} (suelo {f.Cota:.0f})", True)
                                                             for f in fls] or [("", "Todo (sin plantas)", True)])
        counts = dxf_counts(doc)
        ent = [(k, f"{t} ({counts.get(k, 0)})", on and counts.get(k, 0) > 0) for k, t, on in px.LAYER_CHOICES]
        self.layer_box, self.layers = _box(self, "Capas (además de conductos, rótulos, flechas y leyenda)", ent)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.floor_box)
        row.addWidget(self.layer_box)
        lay.addLayout(row)
        frow = QtWidgets.QHBoxLayout()
        default = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~")
        self.folder = QtWidgets.QLineEdit(default)
        pick = QtWidgets.QPushButton("Carpeta…")
        pick.clicked.connect(self._pick)
        frow.addWidget(QtWidgets.QLabel("Carpeta"))
        frow.addWidget(self.folder, 1)
        frow.addWidget(pick)
        lay.addLayout(frow)
        lay.addWidget(_buttons(self, "Exportar DXF", "RedAire_Labels"))

    def _pick(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Carpeta del DXF", self.folder.text())
        if d:
            self.folder.setText(d)

    def choice(self):
        floors = [k for k, cb in self.floors.items() if cb.isChecked()]
        return {"only_floors": None if floors == [""] else floors,
                "layers": [k for k, cb in self.layers.items() if cb.isChecked()],
                "folder": self.folder.text().strip() or None}


def dxf_dialog(doc, run: bool = True):
    """Cuadro guiado y exportación. Devuelve las rutas de los DXF (o None si se cancela)."""
    from .commands import plan_labels
    dlg = DxfDialog(doc)
    if run and dlg.exec() != QtWidgets.QDialog.Accepted:
        return None
    ch = dlg.choice()
    out = plan_labels(doc, folder=ch["folder"], layers=ch["layers"], only_floors=ch["only_floors"])
    if out is None:
        from .whatsthis import message
        message(Gui.getMainWindow(), "RedAire · DXF", "No hay nada que exportar: dibuja y calcula alguna red.",
                "RedAire_Labels", warning=True)
        return None
    from .whatsthis import message
    message(Gui.getMainWindow(), "RedAire · DXF",
            f"{len(out)} plano(s) DXF:\n" + "\n".join(out) +
            "\n\nInsértalos como referencia en el origen del plano de arquitectura (capas RA_*).", "RedAire_Labels")
    return out


# ------------------------------------------------------------------ IFC
def ifc_counts(doc) -> list:
    """[(texto, nº)] de lo que irá al IFC, para enseñárselo al técnico antes de exportar."""
    seg = mont = pant = lock = fits = terms = 0
    for n in doc.Objects:
        if objects.proxy_type(n) != "RedAire_Network" or n.Name not in objects.RESULTS:
            continue
        net, res = objects.RESULTS[n.Name]
        for s in res.segments.values():
            seg += 1
            a, b = net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz
            mont += abs(a[2] - b[2]) > 0.5 * max(s.length * 1000.0, 1.0)
            pant += getattr(s.section, "n", 1) > 1 if s.section is not None else 0
            lock += bool(getattr(s, "locked", False))
        fits += len(res.fittings)
        terms += len(res.terminals)
    c = {}
    for o in doc.Objects:
        t = objects.proxy_type(o)
        if t == "RedAire_CODetector":
            t = {"central": "central", "panel de alarma": "panel"}.get(objects.co_element(o), "detector")
        elif t == "RedAire_Structure":
            t = "estructura_bim" if getattr(o, "OrigenBIM", "") else "estructura"
        elif t == "RedAire_ExtraLoss":
            t = "silenciador" if getattr(o, "Silenciador", "no") not in ("no", "") else "compuerta"
        c[t] = c.get(t, 0) + 1
    rows = [("Tramos de conducto", seg), ("  de ellos montantes", mont), ("  pantalones", pant),
            ("  con medida bloqueada", lock), ("Piezas (codos, tes, transiciones…)", fits),
            ("Rejillas y difusores", terms), ("Ventiladores", c.get("RedAire_Source", 0)),
            ("Recuperadores", c.get("RedAire_Recovery", 0)), ("Silenciadores", c.get("silenciador", 0)),
            ("Compuertas", c.get("compuerta", 0)), ("Admisión natural", c.get("RedAire_NaturalOpening", 0)),
            ("Detectores CO / NO₂", c.get("detector", 0)), ("Centrales de detección", c.get("central", 0)),
            ("Paneles de alarma", c.get("panel", 0)), ("Cuadros (mando y bomberos)", c.get("RedAire_FanPanel", 0)),
            ("Zonas de garaje → IfcSpace", c.get("RedAire_GarageZone", 0)),
            ("Locales de zonas comunes → IfcSpace", c.get("RedAire_Room", 0)),
            ("Locales de vivienda → IfcSpace", c.get("RedAire_DwellingRoom", 0)),
            ("Vigas y pilares dibujados en RedAire", c.get("estructura", 0)),
            ("Vigas y pilares del modelo BIM (no se duplican)", c.get("estructura_bim", 0))]
    return [(t, n) for t, n in rows if n]


class IfcDialog(QtWidgets.QDialog):
    def __init__(self, doc):
        super().__init__(Gui.getMainWindow())
        self.doc = doc
        self.setWindowTitle("RedAire · Exportar IFC")
        lay = QtWidgets.QVBoxLayout(self)
        self.step = step_label()
        lay.addWidget(self.step)
        show_step(self.step, "1) Mira lo que va a salir.  2) Elige si van las zonas y la estructura propia.  "
                             "3) Pulsa «Exportar IFC» y elige el fichero. RedAire calcula, genera el modelo BIM y "
                             "exporta (IFC4, un sistema por circuito, propiedades de cálculo en cada elemento).")
        self.table = QtWidgets.QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Va al IFC", "Uds."])
        self.table.verticalHeader().setVisible(False)
        for t, n in ifc_counts(doc):
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, QtWidgets.QTableWidgetItem(t))
            self.table.setItem(r, 1, QtWidgets.QTableWidgetItem(str(n)))
        try:
            self.table.horizontalHeader().setStretchLastSection(True)
            self.table.resizeColumnsToContents()
        except Exception:
            pass
        lay.addWidget(self.table, 1)
        self.opt_box, self.opts = _box(self, "Opciones", [
            ("spaces", "Zonas de garaje como IfcSpace", True),
            ("structure", "Vigas y pilares dibujados en RedAire (los del modelo BIM nunca se duplican)", True)])
        lay.addWidget(self.opt_box)
        lay.addWidget(_buttons(self, "Exportar IFC", "RedAire_IFC"))


def ifc_dialog(doc, path=None, run: bool = True):
    """Cuadro guiado; calcula, genera el modelo BIM y exporta. Devuelve el resumen (o None si se cancela)."""
    from .bim import export_ifc, make_bim
    from .commands import auto_calculate
    auto_calculate(doc, show=False)
    dlg = IfcDialog(doc)
    if run and dlg.exec() != QtWidgets.QDialog.Accepted:
        return None
    if path is None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(Gui.getMainWindow(), "Exportar IFC", f"{doc.Label}.ifc",
                                                        "IFC (*.ifc)")
        if not path:
            return None
    with objects.undo_step(doc, "Modelo BIM"):
        bim = make_bim(doc, spaces=dlg.opts["spaces"].isChecked(), structure=dlg.opts["structure"].isChecked())
    info = export_ifc(doc, path)
    info["bim"] = bim
    App.Console.PrintMessage(f"RedAire: IFC {path}: {info.get('elementos', 0)} elementos\n")
    return info
