# SPDX-License-Identifier: GPL-3.0-or-later
# Banco de trabajo RedAire para FreeCAD (se carga al arrancar FreeCAD).
import os

import FreeCADGui as Gui


class RedAireWorkbench(Gui.Workbench):
    """Banco de trabajo RedAire: registra comandos, barras y menú en FreeCAD."""
    MenuText = "RedAire Conductos"
    ToolTip = "RedAire Conductos: elige el uso (garaje, oficinas, gimnasio, colegio, viviendas…) y traza y calcula sus redes de aire"

    def __init__(self):
        import redaire
        base = os.path.dirname(os.path.dirname(os.path.abspath(redaire.__file__)))
        self.__class__.Icon = os.path.join(base, "icons", "RedAire_Network.svg")

    def Initialize(self):
        """Se llama una vez, al activar el banco por primera vez: crea barras y menús."""
        from redaire.gui import commands
        commands.register()
        from redaire.gui.toolbars import EXTRA_MENU, GROUPS
        for name, cmds in GROUPS:                  # una barra por grupo, como la cinta de EasyDuct
            if not cmds:
                continue
            self.appendToolbar(name, cmds)
            if name != "RedAire · Perfil":
                self.appendMenu(["RedAire", name.split("·")[-1].strip()], cmds)
        self.appendMenu(["RedAire", "Perfil"], ["RedAire_Profile_aire", "RedAire_Profile_agua",
                                                "RedAire_Profile_gas"])
        self.appendMenu("RedAire", EXTRA_MENU)
        # Herramientas de dibujo de Draft para trazar los ejes sin cambiar de banco
        try:
            import DraftTools  # noqa: F401
            self.appendToolbar("Dibujo", ["Draft_Line", "Draft_Wire", "Draft_Snap_Endpoint"])
        except Exception:
            pass

    def Activated(self):
        """Cada activación: barras del perfil elegido y, en segundo plano, si hay versión nueva."""
        try:
            from PySide import QtCore
            from redaire.gui import profiles
            QtCore.QTimer.singleShot(0, profiles.apply)       # cuando las barras ya existen
        except Exception:
            pass
        try:
            from redaire.gui import grid                  # cuadrícula de edificio (100 mm, gruesa cada metro)
            grid.apply()
        except Exception:
            pass
        try:
            from PySide import QtCore
            from redaire.gui import floors                # panel fijo de plantas, como en EasyDuct
            QtCore.QTimer.singleShot(0, floors.show_if_wanted)
            from redaire.gui import organizer              # organizador (plantas, sistemas, etiquetas, escenas)
            QtCore.QTimer.singleShot(50, organizer.show_if_wanted)
            from redaire.gui import guide_panel            # panel «Pasos» (modo guiado de dibujo)
            QtCore.QTimer.singleShot(100, guide_panel.show_if_wanted)
            from redaire.gui import start                  # «¿Qué vas a hacer?» al empezar
            QtCore.QTimer.singleShot(300, start.show_if_wanted)
        except Exception:
            pass
        try:
            from redaire.gui.help import check_in_background
            check_in_background()
        except Exception:
            pass

    def GetClassName(self):
        """Tipo C++ que FreeCAD usa para bancos escritos en Python."""
        return "Gui::PythonWorkbench"


Gui.addWorkbench(RedAireWorkbench())
