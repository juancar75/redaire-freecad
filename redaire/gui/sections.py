# SPDX-License-Identifier: GPL-3.0-or-later
"""Cortes horizontales en la vista 3D (como los planos de sección de SketchUp): dos planos de recorte de Coin
que dejan solo la franja de una planta, con el corte superior móvil (altura sobre el suelo). Solo cambian la
vista: no tocan el modelo, el cálculo ni el IFC."""
from __future__ import annotations

_CLIPS = {}            # vista → (plano inferior, plano superior)


def _view(view=None):
    if view is not None:
        return view
    import FreeCADGui as Gui
    return Gui.ActiveDocument.ActiveView


def set_cut(z_low=None, z_high=None, view=None) -> bool:
    """Recorta la vista por debajo de ``z_low`` y por encima de ``z_high`` (None = sin ese plano)."""
    try:
        from pivy import coin
    except Exception:
        return False
    v = _view(view)
    root = v.getSceneGraph()
    clear(v)
    nodes = []
    if z_low is not None:
        lo = coin.SoClipPlane()
        lo.plane.setValue(coin.SbPlane(coin.SbVec3f(0, 0, 1), float(z_low)))    # deja lo que está encima
        nodes.append(lo)
    if z_high is not None:
        hi = coin.SoClipPlane()
        hi.plane.setValue(coin.SbPlane(coin.SbVec3f(0, 0, -1), -float(z_high)))  # deja lo que está debajo
        nodes.append(hi)
    for n in reversed(nodes):
        root.insertChild(n, 0)
    _CLIPS[id(v)] = (v, nodes)
    return bool(nodes)


def clear(view=None) -> None:
    v = _view(view)
    old = _CLIPS.pop(id(v), None)
    if not old:
        return
    root = v.getSceneGraph()
    for n in old[1]:
        try:
            root.removeChild(n)
        except Exception:
            pass


def active() -> bool:
    return bool(_CLIPS)
