# SPDX-License-Identifier: GPL-3.0-or-later
"""Cuadrícula del plano de trabajo a escala de edificio, como EasyDuct: 100 mm entre líneas y una línea
gruesa cada metro. Se pone una sola vez, al activar RedAire, y solo si la cuadrícula de Draft está con los
valores de fábrica de FreeCAD (1 mm): si el usuario ya la ha cambiado, no se toca."""
import FreeCAD as App

DRAFT = "User parameter:BaseApp/Preferences/Mod/Draft"
OWN = "User parameter:BaseApp/Preferences/Mod/RedAire"
SPACING_MM = 100.0        # entre líneas finas
EVERY = 10                # línea gruesa cada 10 finas = cada metro
SIZE = 200                # líneas de la cuadrícula: 20 m de lado
FACTORY = (0.0, 1.0)      # mm: «1 mm» de fábrica (0 = sin valor guardado)


def spacing_mm(text: str) -> float:
    """«1 mm», «0,1 m», «100» → mm (0 si no se entiende)."""
    t = (text or "").strip().lower().replace(",", ".")
    if not t:
        return 0.0
    for unit, f in (("mm", 1.0), ("cm", 10.0), ("m", 1000.0)):
        if t.endswith(unit):
            try:
                return float(t[:-len(unit)].strip()) * f
            except ValueError:
                return 0.0
    try:
        return float(t)
    except ValueError:
        return 0.0


def apply(force: bool = False) -> bool:
    """Pone la cuadrícula de edificio si toca. Devuelve True si la ha cambiado."""
    own = App.ParamGet(OWN)
    if own.GetBool("CuadriculaPuesta", False) and not force:
        return False
    d = App.ParamGet(DRAFT)
    cur = spacing_mm(d.GetString("gridSpacing", ""))
    own.SetBool("CuadriculaPuesta", True)
    if not force and cur not in FACTORY:
        return False                                   # la ha cambiado el usuario: se respeta
    d.SetString("gridSpacing", f"{SPACING_MM:g} mm")
    d.SetInt("gridEvery", EVERY)
    d.SetInt("gridSize", SIZE)
    try:                                               # que la vista abierta la redibuje ya
        import FreeCADGui as Gui
        sn = getattr(Gui, "Snapper", None)
        if sn is not None and hasattr(sn, "setGrid"):
            sn.setGrid()
    except Exception:
        pass
    return True
