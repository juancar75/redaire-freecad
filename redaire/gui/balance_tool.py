# SPDX-License-Identifier: GPL-3.0-or-later
"""Equilibrar redes (core/balance.py): propone por terminal la apertura de catálogo y la compuerta de
mariposa de su ramal, y al aplicar pone la apertura en el terminal y dibuja las compuertas de regulación
(«CR-…», pérdidas adicionales tipo compuerta de regulación, método mariposa) en el tramo que llega a cada
terminal. Las compuertas que puso el equilibrado anterior se quitan antes (marca RedAireEquilibrado)."""
from __future__ import annotations

import FreeCAD as App

from ..core.balance import balance
from . import objects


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

AUTO_PROP = "RedAireEquilibrado"


def networks_balance(doc):
    """[(red, Balance)] de las redes calculadas."""
    out = []
    for n in doc.Objects:
        if objects.proxy_type(n) == "RedAire_Network" and n.Name in objects.RESULTS:
            net, res = objects.RESULTS[n.Name]
            b = balance(res, net.settings.air_temp)
            if b is not None:
                out.append((n, b))
    return out


def _terminal_obj(doc, label):
    return next((o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Terminal" and o.Label == label), None)


def clear_auto(doc) -> int:
    """Quita las compuertas del equilibrado anterior y deja abiertos los terminales."""
    n = 0
    for o in list(doc.Objects):
        if getattr(o, AUTO_PROP, False) and objects.proxy_type(o) == "RedAire_ExtraLoss":
            doc.removeObject(o.Name)
            n += 1
    for o in doc.Objects:
        if objects.proxy_type(o) == "RedAire_Terminal" and getattr(o, "Apertura", ""):
            o.Apertura = ""
    return n


def apply(doc, items) -> dict:
    """Aplica [(red, Balance)]: aperturas y compuertas dibujadas a 1/3 del tramo desde su nudo de entrada."""
    made, opened = [], []
    for netobj, b in items:
        net, res = objects.RESULTS[netobj.Name]
        for it in b.items:
            if it.opening:
                t = _terminal_obj(doc, it.terminal)
                if t is not None:
                    if not hasattr(t, "Apertura"):
                        t.addProperty("App::PropertyString", "Apertura", "Terminal",
                                      "Apertura de regulación del catálogo (equilibrado); vacío = abierta")
                    t.Apertura = it.opening
                    opened.append(t.Label)
            if it.damper_angle is not None and it.segment in res.segments:
                sr = res.segments[it.segment]                # sentido del aire: de n_from a n_to
                a, c = net.nodes[sr.n_from].xyz, net.nodes[sr.n_to].xyz
                p = App.Vector(*(a[i] + (c[i] - a[i]) / 3.0 for i in range(3)))
                d = objects.make_extra_loss(p, 0.0, f"Regulación {it.terminal}", doc,
                                            kind="compuerta de regulación", method="mariposa",
                                            angle=round(float(it.damper_angle), 1))
                d.Label = f"CR-{it.terminal}"
                d.addProperty("App::PropertyBool", AUTO_PROP, "RedAire", "Compuerta puesta por el equilibrado")
                setattr(d, AUTO_PROP, True)
                made.append(d)
    return {"compuertas": made, "aperturas": opened}


def run(doc, passes: int = 2) -> dict:
    """Equilibra todas las redes calculadas: quita lo anterior, aplica y recalcula (dos pasadas: la segunda
    afina con las pérdidas reales de las compuertas ya dibujadas)."""
    from .commands import auto_calculate
    objects.begin(doc, "Equilibrar redes")
    try:
        clear_auto(doc)
        doc.recompute()
        auto_calculate(doc, show=False)
        out = {}
        for k in range(passes):
            items = networks_balance(doc)
            if k:
                clear_auto(doc)
                doc.recompute()
                auto_calculate(doc, show=False)
                items = networks_balance(doc)
            out = apply(doc, items)
            doc.recompute()
            auto_calculate(doc, show=False)
        objects.end(doc)
    except Exception:
        objects.end(doc, ok=False)
        raise
    after = networks_balance(doc)
    out["pendientes"] = [(n.Label, i.terminal, i.residual, "; ".join(i.notes))
                         for n, b in after for i in b.items if i.residual > b.tolerance or i.notes]
    out["fuera"] = [(n.Label, i.terminal, i.excess) for n, b in after for i in b.items]
    return out


def dialog(doc):
    """Resumen de la propuesta y botón Aplicar."""
    import FreeCADGui as Gui
    from .qt import QtWidgets
    items = networks_balance(doc)
    if not items:
        _wt_message(Gui.getMainWindow(), "RedAire · Equilibrar",
                                          "No hay redes calculadas con camino crítico.", "RedAire_Balance")
        return None
    lines = []
    for n, b in items:
        lines.append(f"<b>{n.Label}</b> (tolerancia {b.tolerance:.1f} Pa)")
        for i in b.items:
            lw = f", LwA {i.opening_lwa:.0f} dB(A)" if i.opening_lwa is not None else ""
            nt = f" — {'; '.join(i.notes)}" if i.notes else ""
            lines.append(f"&nbsp;&nbsp;{i.terminal}: sobran {i.excess:.1f} Pa → {i.action}{lw}{nt}")
        if b.ok:
            lines.append(f"&nbsp;&nbsp;Ya equilibrados: {', '.join(b.ok)}")
    box = QtWidgets.QMessageBox(Gui.getMainWindow())
    box.setWindowTitle("RedAire · Equilibrar")
    box.setText("<br>".join(lines))
    box.setInformativeText("¿Aplico? Pone las aperturas en los terminales y dibuja las compuertas de "
                           "regulación (CR-…) en cada ramal; quita las del equilibrado anterior.")
    box.setStandardButtons(QtWidgets.QMessageBox.Apply | QtWidgets.QMessageBox.Cancel)
    from .whatsthis import add_box_help
    add_box_help(box, "RedAire_Balance")
    if box.exec() != QtWidgets.QMessageBox.Apply:
        return None
    out = run(doc)
    msg = f"{len(out.get('compuertas', []))} compuertas y {len(out.get('aperturas', []))} aperturas."
    if out.get("pendientes"):
        msg += "<br>Sin resolver: " + "; ".join(f"{t} ({r:.0f} Pa) {n}" for _, t, r, n in out["pendientes"])
    _wt_message(Gui.getMainWindow(), "RedAire · Equilibrado aplicado", msg, "RedAire_Balance")
    return out
