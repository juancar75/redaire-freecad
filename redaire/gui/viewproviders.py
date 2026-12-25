# SPDX-License-Identifier: GPL-3.0-or-later
"""View providers: iconos y edición con doble clic."""
import FreeCADGui as Gui


class SimpleViewProvider:
    """Vista de ventilador, rejillas y pérdidas: solo icono."""
    def __init__(self, vobj, icon_path=""):
        vobj.Proxy = self
        self.icon_path = icon_path

    def attach(self, vobj):
        """Se llama al crear la vista."""
        self.Object = vobj.Object

    def getIcon(self):
        """Icono del árbol del documento."""
        return getattr(self, "icon_path", "")

    def dumps(self):
        """Nada que guardar de la vista."""
        return {"icon": getattr(self, "icon_path", "")}

    def loads(self, state):
        """Nada que restaurar."""
        self.icon_path = (state or {}).get("icon", "")

    __getstate__ = dumps

    def __setstate__(self, state):
        self.loads(state)


class NetworkViewProvider(SimpleViewProvider):
    """Vista de la red: doble clic abre los criterios; cuelga las líneas en el árbol."""
    def doubleClicked(self, vobj):
        """Doble clic en el árbol: abre el panel de criterios."""
        return self.setEdit(vobj, 0)

    def setEdit(self, vobj, mode=0):
        """Abre el panel de tareas de la red."""
        if mode != 0:
            return None
        from .bancos import activo
        if activo() not in ("", "RedAire"):        # desde RedAgua o RedGas la red de aire solo se ve
            return None
        from .panels import NetworkTaskPanel
        Gui.Control.showDialog(NetworkTaskPanel(vobj.Object))
        return True

    def unsetEdit(self, vobj, mode=0):
        """Cierra el panel de tareas."""
        Gui.Control.closeDialog()
        return True

    def claimChildren(self):
        """Hijos en el árbol: las líneas de eje de la red."""
        return list(getattr(self.Object, "Lineas", []))
