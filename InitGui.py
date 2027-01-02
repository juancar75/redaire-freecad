# SPDX-License-Identifier: GPL-3.0-or-later
# RedIFC: bancos de trabajo RedAire y RedAgua para FreeCAD (RedGas, apartado) (se carga al arrancar FreeCAD).
import os

import FreeCADGui as Gui


class RedAireWorkbench(Gui.Workbench):
    """Banco de trabajo RedAire: registra comandos, barras y menú en FreeCAD."""
    MenuText = "RedAire Conductos"
    ToolTip = "RedIFC · RedAire Conductos: elige el uso (garaje, oficinas, gimnasio, colegio, viviendas…) y traza y calcula sus redes de aire"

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
            if name != "RedAire · Inicio":
                self.appendMenu(["RedAire", name.split("·")[-1].strip()], cmds)
        self.appendMenu("RedAire", EXTRA_MENU)
        # Herramientas de dibujo de Draft para trazar los ejes sin cambiar de banco
        try:
            import DraftTools  # noqa: F401
            self.appendToolbar("Dibujo", ["Draft_Line", "Draft_Wire", "Draft_Snap_Endpoint"])
        except Exception:
            pass

    def Activated(self):
        """Cada activación: barras del ambiente y, en segundo plano, si hay versión nueva."""
        try:
            from redaire.gui import bancos                # lo de RedAgua y RedGas se ve, pero no se toca
            bancos.poner_candado()
        except Exception:
            pass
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


class RedAguaWorkbench(Gui.Workbench):
    """Banco RedAgua: redes de tuberías de agua. De momento, solo la estructura (ver ``redagua/``)."""
    MenuText = "RedAgua"
    ToolTip = "RedIFC · RedAgua: redes de tuberías de agua (suelo radiante y PCI con BIE, en pruebas)"

    def __init__(self):
        import redagua
        self.__class__.Icon = redagua.ICONO

    def Initialize(self):
        """Una vez, al activarlo por primera vez: su barra y su menú."""
        import redagua
        from redaire.gui import bancos
        cmds = bancos.register(redagua)
        self.appendToolbar("RedAgua · Inicio", cmds)
        self.appendMenu("RedAgua", cmds)
        from redagua.gui import suelo
        cmds = suelo.register()
        self.appendToolbar("RedAgua · Suelo radiante (en pruebas)", cmds)
        self.appendMenu(["RedAgua", "Suelo radiante (en pruebas)"], cmds)
        from redagua.gui import pci_tools
        cmds = pci_tools.register()
        self.appendToolbar("RedAgua · PCI con BIE (en pruebas)", cmds)
        self.appendMenu(["RedAgua", "PCI con BIE (en pruebas)"], cmds)

    def Activated(self):
        """Mismo proyecto que RedAire: plantas a la vista y lo de los otros bancos, solo para ver."""
        try:
            from PySide import QtCore
            import redagua
            from redaire.gui import bancos, floors
            bancos.poner_candado()
            bancos.hide_redaire_docks()
            QtCore.QTimer.singleShot(0, floors.show_if_wanted)
            QtCore.QTimer.singleShot(300, lambda b=redagua: bancos.al_entrar(b))
        except Exception:
            pass

    def Deactivated(self):
        """Al cambiar de banco: RedAire recupera los paneles que tenía abiertos."""
        try:
            from redaire.gui import bancos
            bancos.restore_redaire_docks()
        except Exception:
            pass

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(RedAguaWorkbench())


class RedGasWorkbench(Gui.Workbench):
    """Banco RedGas: redes de tuberías de gas. De momento, solo la estructura (ver ``redgas/``)."""
    MenuText = "RedGas"
    ToolTip = "RedIFC · RedGas: redes de tuberías de gas, refrigerante y combustible (en preparación)"

    def __init__(self):
        import redgas
        self.__class__.Icon = redgas.ICONO

    def Initialize(self):
        """Una vez, al activarlo por primera vez: su barra y su menú."""
        import redgas
        from redaire.gui import bancos
        cmds = bancos.register(redgas)
        self.appendToolbar("RedGas · Inicio", cmds)
        self.appendMenu("RedGas", cmds)

    def Activated(self):
        """Mismo proyecto que RedAire: plantas a la vista y lo de los otros bancos, solo para ver."""
        try:
            from PySide import QtCore
            import redgas
            from redaire.gui import bancos, floors
            bancos.poner_candado()
            bancos.hide_redaire_docks()
            QtCore.QTimer.singleShot(0, floors.show_if_wanted)
            QtCore.QTimer.singleShot(300, lambda b=redgas: bancos.al_entrar(b))
        except Exception:
            pass

    def Deactivated(self):
        """Al cambiar de banco: RedAire recupera los paneles que tenía abiertos."""
        try:
            from redaire.gui import bancos
            bancos.restore_redaire_docks()
        except Exception:
            pass

    def GetClassName(self):
        return "Gui::PythonWorkbench"


if __import__("redgas").VISIBLE:          # apartado de momento (ver redgas/__init__.py)
    Gui.addWorkbench(RedGasWorkbench())
