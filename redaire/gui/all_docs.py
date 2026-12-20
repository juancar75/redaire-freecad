# SPDX-License-Identifier: GPL-3.0-or-later
"""«Toda la documentación»: informe, BC3, DXF por planta e IFC de una vez, en una carpeta.

Un solo cuadro (carpeta y qué sale, todo marcado), sin un cuadro por documento: calcula, escribe cada uno con
las opciones por defecto de su botón (DXF: todas las plantas y las capas por defecto; IFC: zonas como IfcSpace y
la estructura propia) y dice al final qué ha salido y qué no, con su motivo. Marca sus pasos en Pasos.
Los botones de cada documento siguen ahí para quien quiera elegir plantas, capas u opciones.
"""
from __future__ import annotations

import os

import FreeCAD as App

from . import objects

#: lo que sale (clave, texto del cuadro, paso de Pasos que marca)
DOCS = (("informe", "Informe de cálculo (HTML)", "informe"),
        ("bc3", "Mediciones BC3 (Presto)", "bc3"),
        ("dxf", "Plano DXF por planta (capas por defecto)", "planos"),
        ("ifc", "Modelo IFC (zonas como IfcSpace y estructura propia)", "ifc"))


def default_folder(doc) -> str:
    """Carpeta del documento guardado, o la personal."""
    fn = getattr(doc, "FileName", "") or ""
    return os.path.dirname(fn) if fn else os.path.expanduser("~")


def export_all(doc, folder: str, which=None) -> dict:
    """Escribe lo pedido (``which``: claves de DOCS; None = todo) en ``folder``. Devuelve {clave: (ruta o lista
    de rutas, None) | (None, motivo)}. No abre nada ni pregunta: lo que falla se dice en el resumen."""
    from .commands import _networks, auto_calculate, calculate_and_report, plan_labels
    which = [k for k, _t, _s in DOCS] if which is None else list(which)
    os.makedirs(folder, exist_ok=True)
    base = os.path.join(folder, doc.Label)
    auto_calculate(doc, show=False)
    out = {}
    nets = [n for n in _networks(doc) if n.Name in objects.RESULTS]
    for key in which:
        try:
            if not nets:
                raise ValueError("no hay ninguna red calculada")
            if key == "informe":
                out[key] = (calculate_and_report(doc, path=base + "_informe.html", open_it=False), None)
            elif key == "bc3":
                from .panels import export_bc3_dialog
                out[key] = (export_bc3_dialog(nets, path=base + ".bc3"), None)
            elif key == "dxf":
                paths = plan_labels(doc, folder=folder, open_it=False)
                out[key] = (paths, None) if paths else (None, "nada que exportar")
            elif key == "ifc":
                from .bim import export_ifc, make_bim
                with objects.undo_step(doc, "Modelo BIM"):
                    make_bim(doc, spaces=True, structure=True)
                info = export_ifc(doc, base + ".ifc")
                out[key] = (base + ".ifc", info.get("aviso") or None)
        except Exception as e:                          # se dice en el resumen; lo demás sigue saliendo
            out[key] = (None, str(e))
    return out


def summary(out: dict) -> str:
    """Texto del resumen: qué ha salido (y dónde) y qué no."""
    names = {k: t.split(" (")[0] for k, t, _s in DOCS}
    lines = []
    for k, (path, why) in out.items():
        if path:
            paths = path if isinstance(path, (list, tuple)) else [path]
            lines.append(f"✓ {names[k]}: " + ", ".join(os.path.basename(p) for p in paths)
                         + (f" ({why})" if why else ""))
        else:
            lines.append(f"✗ {names[k]}: {why}")
    return "\n".join(lines)


def mark_done(doc, out: dict) -> None:
    """Pasos hechos en el panel Pasos (los que han salido)."""
    from . import guide_panel
    steps = {k: s for k, _t, s in DOCS}
    for k, (path, _why) in out.items():
        if path:
            guide_panel.mark(doc, steps[k])


def dialog(doc, run: bool = True):
    """Cuadro único: carpeta y qué sale (todo marcado). Exporta y enseña el resumen. Devuelve el resultado de
    export_all, o None si se cancela."""
    import FreeCADGui as Gui
    from .qt import QtWidgets
    from .whatsthis import add_help, message
    mw = Gui.getMainWindow()
    dlg = QtWidgets.QDialog(mw)
    dlg.setWindowTitle("RedAire · Toda la documentación")
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel("Calcula y saca de una vez el informe, el BC3, un DXF por planta y el IFC en la "
                            "carpeta. Para elegir plantas, capas u opciones, usa el botón de cada uno.")
    info.setWordWrap(True)
    info.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    lay.addWidget(info)
    checks = {}
    for k, t, _s in DOCS:
        cb = QtWidgets.QCheckBox(t)
        cb.setChecked(True)
        lay.addWidget(cb)
        checks[k] = cb
    row = QtWidgets.QHBoxLayout()
    folder = QtWidgets.QLineEdit(default_folder(doc))
    pick = QtWidgets.QPushButton("Carpeta…")

    def _pick():
        d = QtWidgets.QFileDialog.getExistingDirectory(dlg, "Carpeta de la documentación", folder.text())
        if d:
            folder.setText(d)
    pick.clicked.connect(_pick)
    row.addWidget(QtWidgets.QLabel("Carpeta"))
    row.addWidget(folder, 1)
    row.addWidget(pick)
    lay.addLayout(row)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    bb.button(QtWidgets.QDialogButtonBox.Ok).setText("Sacar la documentación")
    add_help(bb, "RedAire_AllDocs")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    if run and not (dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()):
        return None
    which = [k for k, cb in checks.items() if cb.isChecked()]
    if not which:
        return None
    out = export_all(doc, folder.text().strip() or default_folder(doc), which)
    mark_done(doc, out)
    App.Console.PrintMessage("RedAire · documentación:\n" + summary(out) + "\n")
    message(mw, "RedAire · Toda la documentación", summary(out) + f"\n\nCarpeta: {folder.text().strip()}",
            "RedAire_AllDocs", warning=any(not p for p, _w in out.values()))
    return out
