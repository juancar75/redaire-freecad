# SPDX-License-Identifier: GPL-3.0-or-later
"""Cuadro «Barrido del aire (CFD)»: todo el CFD sin salir de RedAire.

Guía al técnico paso a paso, con el recuadro amarillo de siempre:
  1. OpenFOAM: si no está, lo descarga e instala (Windows) con barra de avance; luego lo busca solo.
  2. Caso: lo monta con lo dibujado y avisa (rejillas, admisión, alcance de las rejillas de impulsión).
  3. Cálculo: en segundo plano, con fase, iteración, residuos y botón para cancelar. Se puede cerrar el cuadro y
     seguir trabajando: al terminar, RedAire avisa y dibuja.
  4. Resultado en la vista de FreeCAD: velocidad a 1,7 m, flechas, cortes y líneas de corriente, con casillas
     para encender y apagar cada capa.
"""
from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui

from ..core import cfd_case as cc
from . import cfd, foam
from .qt import QtCore, QtWidgets

YELLOW = "QLabel { background: #fff4d6; border: 1px solid #e0b44c; border-radius: 4px; padding: 6px; }"
STATE = {"dialog": None, "timer": None, "download": None, "installer": False}

LAYERS = (("Velocidad a 1,7 m", ("CFD_quieto_", "CFD_lento_", "CFD_bien_")),
          ("Flechas", ("CFD_flechas_",)),
          ("Cortes verticales", tuple(f"CFD_corte{a}_{i}_" for a in "XY" for i in range(3))),
          ("Líneas de corriente", tuple(f"CFD_lineas_{i}_" for i in range(3))))


def guide_text(step: str, floor_label: str = "") -> str:
    """Frase del recuadro amarillo según el paso."""
    return {
        "foam": "Paso 1 de 4 · OpenFOAM. RedAire lo necesita para calcular el aire. Si no lo tienes, pulsa "
                "«Instalar OpenFOAM»: se descarga e instala solo (deja las opciones por defecto del instalador).",
        "install": "Paso 1 de 4 · Completa el instalador de OpenFOAM que se ha abierto (opciones por defecto). "
                   "RedAire lo detecta solo al terminar; si no, pulsa «Comprobar de nuevo».",
        "case": f"Paso 2 de 4 · Revisa el caso de {floor_label}: rejillas, admisión y alcance. Si algo falta, "
                "dibújalo y vuelve a abrir este cuadro. Si está bien, pulsa «Calcular».",
        "run": "Paso 3 de 4 · Calculando. Puedes cerrar este cuadro y seguir trabajando: RedAire te avisa al "
               "terminar. Los residuos deben ir bajando.",
        "result": "Paso 4 de 4 · Resultado en la vista. Rojo: aire casi quieto (< 0,10 m/s), acerca o añade "
                  "rejillas. Enciende y apaga las capas con las casillas.",
        "error": "El cálculo se ha parado. Lee el motivo debajo; suele ser la geometría (zona abierta, rejilla "
                 "fuera de la zona) o la malla.",
    }[step]


def progress_text(pr: cc.Progress) -> str:
    txt = pr.stage
    if pr.iteration is not None:
        txt += f" · iteración {pr.iteration} de {pr.total or cc.ITERATIONS}"
    if pr.residuals:
        txt += " · residuos " + ", ".join(f"{k} {v:.1e}" for k, v in sorted(pr.residuals.items()))
    return txt


class Panel(QtWidgets.QDialog):
    def __init__(self, doc, floor, case, info, throws):
        super().__init__(Gui.getMainWindow())
        self.doc, self.floor, self.case = doc, floor, case
        self.setWindowTitle(f"RedAire · Barrido del aire (CFD) · {floor.Label}")
        self.setModal(False)
        self.resize(620, 560)
        lay = QtWidgets.QVBoxLayout(self)
        self.guide = QtWidgets.QLabel()
        self.guide.setWordWrap(True)
        self.guide.setStyleSheet(YELLOW)
        lay.addWidget(self.guide)
        # 1. OpenFOAM
        box = QtWidgets.QGroupBox("1 · OpenFOAM")
        bl = QtWidgets.QVBoxLayout(box)
        self.foam_lbl = QtWidgets.QLabel()
        self.foam_lbl.setWordWrap(True)
        bl.addWidget(self.foam_lbl)
        row = QtWidgets.QHBoxLayout()
        self.btn_install = QtWidgets.QPushButton("Instalar OpenFOAM")
        self.btn_check = QtWidgets.QPushButton("Comprobar de nuevo")
        row.addWidget(self.btn_install)
        row.addWidget(self.btn_check)
        row.addStretch(1)
        bl.addLayout(row)
        self.dl_bar = QtWidgets.QProgressBar()
        self.dl_bar.setVisible(False)
        bl.addWidget(self.dl_bar)
        lay.addWidget(box)
        # 2. caso
        box2 = QtWidgets.QGroupBox("2 · Caso")
        b2 = QtWidgets.QVBoxLayout(box2)
        self.case_txt = QtWidgets.QPlainTextEdit()
        self.case_txt.setReadOnly(True)
        self.case_txt.setPlainText(case_text(floor, info, throws))
        b2.addWidget(self.case_txt)
        lay.addWidget(box2, 1)
        # 3. cálculo
        box3 = QtWidgets.QGroupBox("3 · Cálculo")
        b3 = QtWidgets.QVBoxLayout(box3)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setRange(0, 1000)
        self.stage = QtWidgets.QLabel("Sin lanzar")
        self.stage.setWordWrap(True)
        b3.addWidget(self.bar)
        b3.addWidget(self.stage)
        row3 = QtWidgets.QHBoxLayout()
        self.btn_run = QtWidgets.QPushButton("Calcular")
        self.btn_cancel = QtWidgets.QPushButton("Cancelar cálculo")
        row3.addWidget(self.btn_run)
        row3.addWidget(self.btn_cancel)
        row3.addStretch(1)
        b3.addLayout(row3)
        lay.addWidget(box3)
        # 4. resultado
        box4 = QtWidgets.QGroupBox("4 · Resultado en la vista")
        b4 = QtWidgets.QVBoxLayout(box4)
        self.result = QtWidgets.QLabel("")
        self.result.setWordWrap(True)
        b4.addWidget(self.result)
        row4 = QtWidgets.QHBoxLayout()
        self.checks = []
        for label, prefixes in LAYERS:
            cb = QtWidgets.QCheckBox(label)
            cb.setChecked(True)
            cb.toggled.connect(lambda on, pf=prefixes: self.show_layer(pf, on))
            row4.addWidget(cb)
            self.checks.append(cb)
        b4.addLayout(row4)
        lay.addWidget(box4)
        close = QtWidgets.QPushButton("Cerrar")
        close.clicked.connect(self.close)
        from .whatsthis import help_button
        rowc = QtWidgets.QHBoxLayout()
        rowc.addWidget(help_button("RedAire_GarageCFD"))
        rowc.addStretch(1)
        rowc.addWidget(close)
        lay.addLayout(rowc)
        self.btn_install.clicked.connect(self.install)
        self.btn_check.clicked.connect(self.refresh)
        self.btn_run.clicked.connect(self.run)
        self.btn_cancel.clicked.connect(self.cancel)
        self.refresh()

    # ---- estado
    def refresh(self):
        f = foam.find()
        self.foam_lbl.setText("\n".join(foam.status_lines(f)))
        running = self.floor.Name in cfd.RUNS
        dl = STATE["download"]
        downloading = dl is not None and not dl.finished
        self.btn_install.setVisible(foam.can_install() and (f is None or f.foundation))
        self.btn_install.setEnabled(not downloading)
        self.btn_run.setEnabled(f is not None and not running)
        self.btn_cancel.setEnabled(running)
        has = any(self.doc.getObject(p + self.floor.Name) for _l, pfs in LAYERS for p in pfs)
        for cb in self.checks:
            cb.setEnabled(bool(has))
        if running:
            self.guide.setText(guide_text("run"))
        elif has and self.result.text():
            self.guide.setText(guide_text("result"))
        elif f is None:
            self.guide.setText(guide_text("install" if STATE["installer"] else "foam"))
        else:
            self.guide.setText(guide_text("case", self.floor.Label))
        return f

    def show_layer(self, prefixes, on):
        for p in prefixes:
            o = self.doc.getObject(p + self.floor.Name)
            if o is not None:
                try:
                    o.ViewObject.Visibility = on
                except Exception:
                    pass

    # ---- acciones
    def install(self):
        dl = foam.Download().start()
        STATE["download"] = dl
        self.dl_bar.setVisible(True)
        self.dl_bar.setRange(0, 0)
        _ensure_timer()
        self.refresh()

    def run(self):
        msg = cfd.launch(self.doc, self.floor, self.case)
        self.stage.setText(msg)
        self.result.setText("")
        _ensure_timer()
        self.refresh()

    def cancel(self):
        cfd.cancel(self.floor)
        self.stage.setText("Cálculo cancelado")
        self.bar.setValue(0)
        self.refresh()

    # ---- llamado por el temporizador
    def tick_download(self, dl):
        if dl.total:
            self.dl_bar.setRange(0, 1000)
            self.dl_bar.setValue(int(1000 * dl.done / dl.total))
        self.dl_bar.setFormat(dl.text())
        self.foam_lbl.setText(dl.text())

    def tick_run(self, pr: cc.Progress):
        self.bar.setValue(int(1000 * pr.fraction))
        self.stage.setText(progress_text(pr))

    def finished(self, text: str, ok: bool):
        self.bar.setValue(1000 if ok else self.bar.value())
        self.stage.setText("Terminado" if ok else "Parado con error")
        self.result.setText(text)
        self.refresh()
        if not ok:
            self.guide.setText(guide_text("error"))


def case_text(floor, info, throws) -> str:
    msg = (f"{info['grilles']} rejillas ({info['q_ext']:.0f} m³/h de extracción, {info['q_imp']:.0f} de "
           f"aportación), {info['openings']} aberturas de admisión natural, {info['cells']} celdas de fondo.")
    for w in info["warnings"]:
        msg += "\n⚠ " + w
    tt = cfd.throws_text(throws)
    if tt:
        msg += "\n\n" + tt
    return msg


def _tick():
    dlg = STATE["dialog"]
    alive = dlg is not None
    dl = STATE["download"]
    busy = False
    if dl is not None:
        if not dl.finished:
            busy = True
            if alive:
                dlg.tick_download(dl)
        else:
            STATE["download"] = None
            if dl.error:
                _info(dl.error)
            else:
                foam.run_installer(dl.dest)
                STATE["installer"] = True
            if alive:
                dlg.dl_bar.setVisible(False)
                dlg.refresh()
    if STATE["installer"]:
        f = foam.find()
        if f is not None and not f.foundation:
            STATE["installer"] = False
            if f.root:
                foam.save_dir(f.root)
            if alive:
                dlg.refresh()
        else:
            busy = True
    for name, (p, case) in list(cfd.RUNS.items()):
        busy = True
        src = dlg.doc if alive else App.ActiveDocument
        floor = src.getObject(name) if src is not None else None
        if alive and dlg.floor.Name == name:
            dlg.tick_run(cc.progress(case))
        if p.poll() is None or floor is None:
            continue
        doc = floor.Document
        out = cfd.poll(doc, floor)
        if out is None:
            continue
        ok = not out.startswith("OpenFOAM se ha parado")
        App.Console.PrintMessage("RedAire CFD: " + out + "\n")
        if alive and dlg.floor.Name == name and dlg.isVisible():
            dlg.finished(out, ok)
        else:
            _info(out)
    if not busy and STATE["timer"] is not None:
        STATE["timer"].stop()


def _info(text):
    from .whatsthis import message                  # con su «? Ayuda», como todo aviso de RedAire
    message(Gui.getMainWindow(), "RedAire · Barrido del aire (CFD)", text, "RedAire_GarageCFD")


def _ensure_timer():
    t = STATE["timer"]
    if t is None:
        t = QtCore.QTimer()
        t.timeout.connect(_tick)
        STATE["timer"] = t
    if not t.isActive():
        t.start(2000)


def open_panel(doc, floor, case, info, throws):
    old = STATE["dialog"]
    if old is not None:
        try:
            old.close()
        except Exception:
            pass
    dlg = Panel(doc, floor, case, info, throws)
    STATE["dialog"] = dlg
    dlg.show()
    if cfd.RUNS or STATE["download"] is not None:
        _ensure_timer()
    return dlg
