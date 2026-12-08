# SPDX-License-Identifier: GPL-3.0-or-later
"""Garaje: «Salida del aire» de cada extractor (OCAS de Madrid art. 20 y anexo I; HS 3 3.2.1.4).

Un cuadro guiado: eliges el extractor, por dónde sale su aire (cubierta, zona pisable o calzada) y RedAire pide
solo los datos de ese caso, con la respuesta en vivo en el recuadro amarillo (core/garage_outlet.py). Lo que dice
el técnico se guarda en el extractor (grupo «Salida del aire») y lo usa Comprobar CTE.
"""
from __future__ import annotations

import FreeCAD as App

from ..core import garage_outlet as go
from . import objects

G = "Salida del aire"
#: propiedad → (tipo FreeCAD, descripción, campo del Outlet)
PROPS = {
    "SalidaAire": ("App::PropertyEnumeration", "Por dónde sale el aire: cubierta (anexo I), zona pisable (art. 20.2) "
                   "o calzada por rejilla (art. 20.3)", "tipo"),
    "SalidaSobreEdificios": ("App::PropertyFloat", "Cubierta: altura de la boca sobre el edificio propio y los de 15 m "
                             "(m)", "sobre_edificios_m"),
    "SalidaObstaculoAltura": ("App::PropertyFloat", "Cubierta: altura del obstáculo más desfavorable (torreón, "
                              "recinto de instalaciones) (m); 0 = ninguno", "obst_h_m"),
    "SalidaObstaculoDistancia": ("App::PropertyFloat", "Cubierta: distancia de la boca a ese obstáculo (m)",
                                 "obst_d_m"),
    "SalidaSobreObstaculo": ("App::PropertyFloat", "Cubierta: altura de la boca sobre ese obstáculo (m)",
                             "sobre_obst_m"),
    "SalidaCubiertaInclinada": ("App::PropertyBool", "Cubierta de 20° o más (anexo I.2)", "inclinada"),
    "SalidaDistanciaHueco": ("App::PropertyFloat", "Distancia de la boca a la toma, ventana o hueco receptor más "
                             "próximo (m)", "dist_hueco_m"),
    "SalidaAltura": ("App::PropertyFloat", "Zona pisable: altura de la boca sobre la zona pisable (m)", "altura_m"),
    "SalidaVertical": ("App::PropertyBool", "Zona pisable: conducto de flujo vertical", "vertical"),
    "SalidaProteccion": ("App::PropertyBool", "Zona pisable: protegida en un radio de 2,5 m", "proteccion"),
    "SalidaBajoRasante": ("App::PropertyBool", "Calzada: el garaje está bajo rasante", "bajo_rasante"),
    "SalidaRejillaM2": ("App::PropertyFloat", "Calzada: área libre de la rejilla de salida (m²)", "rejilla_m2"),
}
#: campos que se piden en cada caso (en este orden)
FIELDS = {
    "cubierta": ["SalidaDistanciaHueco", "SalidaCubiertaInclinada", "SalidaSobreEdificios", "SalidaObstaculoAltura",
                 "SalidaObstaculoDistancia", "SalidaSobreObstaculo"],
    "zona pisable": ["SalidaVertical", "SalidaAltura", "SalidaDistanciaHueco", "SalidaProteccion"],
    "calzada": ["SalidaBajoRasante", "SalidaRejillaM2"],
    "": [],
}


def ensure_props(src) -> None:
    """Grupo «Salida del aire» en el extractor (también en ficheros anteriores)."""
    for p, (typ, desc, _f) in PROPS.items():
        if not hasattr(src, p):
            src.addProperty(typ, p, G, desc)
            if p == "SalidaAire":
                src.SalidaAire = [t or "sin decir" for t in go.TIPOS]
                src.SalidaAire = "sin decir"


def extractors(doc):
    """Extractores del garaje (no impulsores)."""
    return [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Source"
            and str(getattr(o, "FuncionGaraje", "")) == "extractor"]


def outlet(src, q_m3h: float = 0.0) -> go.Outlet:
    """core.garage_outlet.Outlet con lo que dice el extractor ``src``."""
    o = go.Outlet(src.Label, q_m3h=q_m3h)
    if not hasattr(src, "SalidaAire"):
        return o
    for p, (_t, _d, f) in PROPS.items():
        v = getattr(src, p)
        if p == "SalidaAire":
            v = "" if v == "sin decir" else str(v)
        setattr(o, f, v)
    return o


def is_set(src) -> bool:
    """¿El técnico ya ha dicho por dónde sale el aire de este extractor?"""
    return str(getattr(src, "SalidaAire", "sin decir") or "sin decir") != "sin decir"


def _q(doc, src) -> float:
    """Caudal (m³/h) de la red del extractor, si está calculada."""
    for n in doc.Objects:
        if objects.proxy_type(n) == "RedAire_Network" and n.Name in objects.RESULTS \
                and getattr(getattr(n, "Proxy", None), "_source_obj", None) is src:
            return float(objects.RESULTS[n.Name][1].q_total or 0.0)
    return 0.0


def _madrid(doc, src) -> bool:
    """¿El extractor está en una planta de Madrid (OCAS)?"""
    from . import floors as fl
    f = fl.floor_for_z(doc, src.Placement.Base.z)
    if f is None:
        return False
    from .ambientes import _floor_data
    from ..core.garage import _municipio
    return _municipio(_floor_data(f)) == "Madrid"


def dialog(doc):
    """Cuadro guiado: extractor, por dónde sale el aire y sus datos, con la respuesta en vivo. Devuelve el
    número de extractores con la salida dicha, o None si se cancela."""
    import FreeCADGui as Gui
    from .qt import QtWidgets
    from .whatsthis import add_help, message
    exs = extractors(doc)
    mw = Gui.getMainWindow()
    if not exs:
        message(mw, "RedAire · Salida del aire", "Coloca antes los extractores del garaje (barra Trazado garaje → "
                "Extractor): la salida del aire es la de cada extractor.", "RedAire_GarageOutlet", True)
        return None
    for s in exs:
        ensure_props(s)
    dlg = QtWidgets.QDialog(mw)
    dlg.setWindowTitle("RedAire · Salida del aire (OCAS art. 20)")
    lay = QtWidgets.QVBoxLayout(dlg)
    info = QtWidgets.QLabel()
    info.setWordWrap(True)
    info.setStyleSheet("QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }")
    lay.addWidget(info)
    form = QtWidgets.QFormLayout()
    lay.addLayout(form)
    cb = QtWidgets.QComboBox()
    cb.addItems([s.Label + ("" if is_set(s) else "  (sin decir)") for s in exs])
    form.addRow("Extractor", cb)
    tipo = QtWidgets.QComboBox()
    tipo.addItems(["sin decir", "cubierta", "zona pisable", "calzada"])
    form.addRow("Sale a", tipo)
    widgets = {}
    for p in PROPS:
        if p == "SalidaAire":
            continue
        if PROPS[p][0] == "App::PropertyBool":
            w = QtWidgets.QCheckBox(PROPS[p][1].split(": ", 1)[-1])
            form.addRow(w)
        else:
            w = QtWidgets.QDoubleSpinBox()
            w.setRange(-100.0, 1000.0)
            w.setDecimals(2)
            form.addRow(PROPS[p][1].split(": ", 1)[-1], w)
        widgets[p] = w
    state = {"loading": False}

    def cur():
        return exs[cb.currentIndex()]

    def load(*_):
        state["loading"] = True
        s = cur()
        tipo.setCurrentText(str(s.SalidaAire))
        for p, w in widgets.items():
            v = getattr(s, p)
            if isinstance(w, QtWidgets.QCheckBox):
                w.setChecked(bool(v))
            else:
                w.setValue(float(v or 0.0))
        state["loading"] = False
        update()

    def save():
        s = cur()
        s.SalidaAire = tipo.currentText()
        for p, w in widgets.items():
            setattr(s, p, w.isChecked() if isinstance(w, QtWidgets.QCheckBox) else float(w.value()))

    def update(*_):
        t = "" if tipo.currentText() == "sin decir" else tipo.currentText()
        show = set(FIELDS[t])
        for p, w in widgets.items():
            w.setVisible(p in show)
            lab = form.labelForField(w)
            if lab is not None:
                lab.setVisible(p in show)
        if state["loading"]:
            return
        save()
        s = cur()
        madrid = _madrid(doc, s)
        o = outlet(s, _q(doc, s))
        intro = {"": "Elige por dónde sale el aire de este extractor.",
                 "cubierta": "Cubierta: a 3 m de tomas, ventanas y zonas con personas (HS 3, 3.2.1.4)"
                 + ("; en Madrid, 1 m sobre los edificios en 15 m y lejos de obstáculos (OCAS anexo I)." if madrid
                    else "."),
                 "zona pisable": "Zona pisable accesible al público (OCAS art. 20.2): flujo vertical, 2,5 m de "
                 "altura, 15 m al hueco receptor y protección en 2,5 m.",
                 "calzada": "A la calzada por rejilla (OCAS art. 20.3): solo bajo rasante y a 4 m/s como mucho."}[t]
        if not madrid and t in ("zona pisable", "calzada"):
            intro = "Fuera de Madrid la OCAS no aplica: la expulsión va a cubierta (HS 3, 3.2.1.4)."
        info.setText(f"{s.Label}: {intro} {go.hint(o, madrid)}")

    def copy_to_rest(*_):
        """Lo dicho para este extractor, a los que aún no tienen salida (el técnico lo pide con el botón)."""
        save()
        s = cur()
        n = 0
        for i, o in enumerate(exs):
            if o is s or is_set(o):
                continue
            for p in PROPS:
                setattr(o, p, getattr(s, p))
            cb.setItemText(i, o.Label)
            n += 1
        cb.setItemText(cb.currentIndex(), s.Label)
        update()
        info.setText(info.text() + f" Copiado a {n} extractor{'es' if n != 1 else ''} sin decir.")
        return n

    rest = QtWidgets.QPushButton("Igual para los extractores que faltan")
    rest.setToolTip("Copia por dónde sale el aire y sus datos a los extractores que aún están «sin decir».")
    rest.clicked.connect(copy_to_rest)
    form.addRow(rest)
    dlg.redaire_copy_to_rest = copy_to_rest         # para las pruebas
    cb.currentIndexChanged.connect(load)
    tipo.currentIndexChanged.connect(update)
    for w in widgets.values():
        (w.toggled if isinstance(w, QtWidgets.QCheckBox) else w.valueChanged).connect(update)
    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    add_help(bb, "RedAire_GarageOutlet")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    # al cancelar se vuelve a lo que había
    before = {s.Name: {p: getattr(s, p) for p in PROPS} for s in exs}
    load()
    ok = dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()
    if not ok:
        for s in exs:
            for p, v in before[s.Name].items():
                setattr(s, p, v)
        return None
    n = sum(1 for s in exs if is_set(s))
    try:
        from . import guide_panel
        guide_panel.refresh()
    except Exception:
        pass
    left = [s.Label for s in exs if not is_set(s)]
    App.Console.PrintMessage(f"RedAire: salida del aire dicha en {n} de {len(exs)} extractores"
                             + (f"; faltan: {', '.join(left)}" if left else "") + ".\n")
    return n
