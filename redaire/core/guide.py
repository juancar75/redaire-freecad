# SPDX-License-Identifier: GPL-3.0-or-later
"""Modo guiado: qué paso toca para dibujar y calcular una red, y qué decir en cada momento.

Sin FreeCAD (se prueba sin pantalla). La GUI usa esto en dos sitios:

- **panel «Pasos»** (``gui/guide_panel.py``): lista fija de pasos (equipo → conducto → ramales →
  rejillas → calcular → revisar), con el que toca resaltado y un botón para hacerlo;
- **Dibujar conducto / Sacar ramal** (``gui/route_tool.py``): la frase grande del panel y de la barra
  de estado, que cambia según cuántos puntos se han pinchado y sobre qué está el ratón.

Aquí no hay datos técnicos: solo textos de interfaz y el orden de trabajo (el de EasyDuct: trazar
la red, poner rejillas y difusores sobre el conducto, calcular, informe).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Step:
    """Un paso del dibujo de una red."""
    key: str
    title: str
    help: str
    command: str            # comando de FreeCAD que lo hace
    optional: bool = False


#: pasos en orden de trabajo
STEPS: List[Step] = [
    Step("equipo", "Coloca el ventilador o la UTA",
         "Clic en la planta donde va el equipo: es el origen de la red.", "RedAire_Source"),
    Step("conducto", "Dibuja el conducto principal",
         "Pincha en la boca del equipo y luego cada punto del recorrido. Codos y medidas salen solos.",
         "RedAire_Route"),
    Step("ramales", "Saca los ramales",
         "Pincha sobre un conducto: ahí sale la te. Luego los puntos del ramal.",
         "RedAire_Branch", optional=True),
    Step("terminales", "Pon rejillas y difusores",
         "Pincha donde va cada rejilla o difusor: se conecta solo al conducto más cercano.",
         "RedAire_Place"),
    Step("calcular", "Calcula la red",
         "Dimensiona, pone piezas y saca presiones. Se repite solo al terminar cada trazado.",
         "RedAire_Calculate"),
    Step("revisar", "Revisa avisos y saca el informe",
         "Marca en rojo lo que no cumple; después, el informe y el BC3.", "RedAire_Warnings"),
]


def done_steps(state: Dict) -> Dict[str, bool]:
    """Qué pasos están hechos según el modelo.

    ``state``: ``equipos`` (ventiladores, UTA, fancoils, recuperadores), ``lineas`` (tramos de eje),
    ``tes`` (ramales que salen de un tramo), ``terminales`` (rejillas y difusores) y ``calculada``
    (hay resultados de cálculo al día).
    """
    eq = state.get("equipos", 0) > 0
    ln = state.get("lineas", 0) > 0
    te = state.get("tes", 0) > 0
    tm = state.get("terminales", 0) > 0
    calc = bool(state.get("calculada")) and ln
    return {"equipo": eq, "conducto": ln, "ramales": te, "terminales": tm,
            "calcular": calc, "revisar": False}


def next_step(state: Dict) -> Step:
    """Primer paso obligatorio sin hacer (los opcionales, como los ramales, no bloquean)."""
    done = done_steps(state)
    for s in STEPS:
        if not s.optional and not done[s.key]:
            return s
    return STEPS[-1]


# ------------------------------------------------------------------ trazado
MODES = ("conducto", "ramal")

#: sobre qué está el ratón → qué pasará al pinchar
HOVER = {
    "boca": "boca del equipo: el conducto sale de aquí",
    "extremo": "final de un conducto: sigue desde aquí",
    "en tramo": "sobre un conducto: aquí saldrá una te",
    "eje X": "alineado con el eje X",
    "eje Y": "alineado con el eje Y",
    "eje de la boca": "en el eje de la boca del equipo",
    "libre": "punto libre",
}

KEYS = ("Teclas: X / Y fijan el eje · A automático · U / D montante arriba / abajo · "
        "Retroceso deshace · Enter o Esc termina")


def starts_branch(kind: str) -> bool:
    """Un ramal solo puede empezar sobre un conducto (tramo o extremo) o en la boca de un equipo."""
    return kind in ("en tramo", "extremo", "boca")


def route_hint(mode: str, n_points: int, hover: Optional[str] = None) -> str:
    """Frase grande con lo que hay que hacer ahora en Dibujar conducto / Sacar ramal.

    ``n_points``: puntos ya pinchados; ``hover``: tipo de enganche bajo el ratón (``Snap.kind``).
    """
    if n_points == 0:
        if mode == "ramal":
            txt = "1 · Pincha SOBRE un conducto donde sale el ramal (ahí se pone la te)."
            if hover and not starts_branch(hover):
                txt += " Acércate a un conducto: aquí no hay ninguno."
        else:
            txt = ("1 · Pincha el ORIGEN: la boca del ventilador, el final de un conducto "
                   "o un punto libre.")
    elif n_points == 1:
        txt = ("2 · Pincha el SIGUIENTE punto, o teclea la longitud en mm y Enter "
               "(va hacia donde apunta el ratón).")
    else:
        txt = ("3 · Sigue pinchando puntos (los codos salen solos). Para TERMINAR: "
               "Enter, Esc o Aceptar, y se calcula.")
    if hover and hover in HOVER and not (mode == "ramal" and n_points == 0 and not starts_branch(hover)):
        txt += f"\nRatón: {HOVER[hover]}."
    return txt


def after_route(state: Dict) -> str:
    """Mensaje al terminar un trazado: qué hacer después."""
    s = next_step(state)
    if s.key in ("calcular", "revisar"):
        return "Red calculada. Siguiente: revisa los avisos (R, W) y saca el informe."
    return f"Siguiente paso: {s.title.lower()}."
