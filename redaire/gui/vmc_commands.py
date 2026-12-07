# SPDX-License-Identifier: GPL-3.0-or-later
"""Botones del banco «RedAire VMC» (doble flujo con recuperación de calor, una vivienda).

Están en ``commands.COMMANDS`` como los de RedAire (deshacer, «?» y pruebas de cada botón valen igual), pero solo
salen en las barras y el menú de RedAire VMC (``TOOLBARS``). Barras mínimas: solo lo que hay en sus Pasos.
"""
from __future__ import annotations

import FreeCAD as App

from .commands import COMMANDS as _ALL
from .commands import _Cmd


class CmdVMCPlantas(_Cmd):
    """RedAire VMC: planta de la vivienda (cota, altura libre y plano)."""
    ICON = "RedAire_Floors.svg"
    MENU = "Planta de la vivienda"
    TIP = ("Abre el panel de plantas y, si no hay ninguna, su asistente: cota del suelo, altura libre y plano "
           "(DXF, DWG, PDF o IFC) de la planta donde está la vivienda. Sin documento abierto, crea uno.")
    UNDO = ""

    def Activated(self):
        from . import vmc
        vmc.start_plantas(App.ActiveDocument)

    def IsActive(self):
        return True


class CmdVMCVivienda(_Cmd):
    """RedAire VMC: nueva vivienda (nombre, planta y dormitorios)."""
    ICON = "RedAireVMC_Vivienda.svg"
    MENU = "Nueva vivienda"
    TIP = ("Crea la vivienda: pregunta su nombre, su planta y cuántos dormitorios tiene (o los que dibujes). "
           "Sistema: doble flujo con recuperación de calor, una vivienda. Si aún no hay planta, abre antes el "
           "asistente de plantas.")

    def Activated(self):
        from . import vmc
        vmc.new_vivienda(App.ActiveDocument)

    def IsActive(self):
        return True


class CmdVMCRecinto(_Cmd):
    """RedAire VMC: dibujar un recinto de la vivienda."""
    ICON = "RedAireVMC_Recinto.svg"
    MENU = "Recinto de la vivienda"
    TIP = ("Pregunta de qué vivienda es (si hay varias), pinchas las esquinas del recinto sobre el plano (o "
           "seleccionas su polilínea cerrada) y, al cerrar, eliges qué es (dormitorio, salón, cocina, baño, "
           "pasillo…) y su nombre. Dice su función en el doble flujo: impulsión, extracción o paso.")

    def Activated(self):
        from . import vmc
        vmc.start_recinto(App.ActiveDocument)


class CmdVMCDatos(_Cmd):
    """RedAire VMC: datos de la vivienda (dormitorios y tabla de recintos con avisos)."""
    ICON = "RedAireVMC_Datos.svg"
    MENU = "Datos de la vivienda"
    TIP = ("Dormitorios de la vivienda y, por recinto, nombre, tipo, función, área y altura libre. Los avisos dicen "
           "lo que falta para poder calcular los caudales (sin recintos secos o húmedos, alturas PENDIENTES…).")

    def Activated(self):
        from . import vmc
        vmc.data_dialog(App.ActiveDocument)


class CmdVMCCaudales(_Cmd):
    """RedAire VMC: caudales del CTE DB-HS 3 de la vivienda."""
    ICON = "RedAireVMC_Caudales.svg"
    MENU = "Caudales HS 3 de la vivienda"
    TIP = ("Impulsión de cada recinto seco y extracción de cada húmedo (tabla 2.1 del HS 3 con el equilibrio de la "
           "vivienda), abertura de paso de cada puerta (tabla 4.1) y la campana de cocina de 50 l/s aparte, con sus "
           "fuentes. Al aceptar quedan revisados.")
    UNDO = ""

    def Activated(self):
        from . import vmc
        vmc.caudales_dialog(App.ActiveDocument)


class CmdVMCRecuperador(_Cmd):
    """RedAire VMC: colocar el recuperador de la vivienda."""
    ICON = "RedAireVMC_Recuperador.svg"
    MENU = "Recuperador de la vivienda"
    TIP = ("Elige el recuperador del catálogo (dice si cubre el caudal de la vivienda), su orientación y su altura, y "
           "pinchas dónde va: en un cuarto técnico, lejos de dormitorios y salón. Si ya hay uno, lo cambia o lo mueve.")

    def Activated(self):
        from . import vmc_equipos
        vmc_equipos.start_recuperador(App.ActiveDocument)


class CmdVMCColectores(_Cmd):
    """RedAire VMC: colocar los colectores (plénums) de impulsión y extracción."""
    ICON = "RedAireVMC_Colectores.svg"
    MENU = "Colectores de la vivienda"
    TIP = ("Plénum de impulsión y plénum de extracción del catálogo, con cuántas toberas hacen falta para las bocas "
           "de la vivienda. Pinchas dónde va cada uno: primero el de impulsión y luego el de extracción.")

    def Activated(self):
        from . import vmc_equipos
        vmc_equipos.start_colectores(App.ActiveDocument)


class CmdVMCBocas(_Cmd):
    """RedAire VMC: colocar las bocas de impulsión y extracción de los recintos."""
    ICON = "RedAireVMC_Bocas.svg"
    MENU = "Bocas de los recintos"
    TIP = ("Tabla de las bocas que pide cada recinto (impulsión en los secos, extracción en los húmedos) con su caudal "
           "del HS 3, la boca del catálogo que lo cubre y la abertura mínima. Luego pinchas cada boca que falta "
           "dentro de su recinto.")

    def Activated(self):
        from . import vmc_equipos
        vmc_equipos.start_bocas(App.ActiveDocument)


class CmdVMCPasos(_Cmd):
    """RedAire VMC: panel de pasos."""
    ICON = "RedAireVMC_Pasos.svg"
    MENU = "Pasos de la vivienda"
    TIP = "Abre el panel «RedAire VMC · Pasos»: qué toca hacer ahora y un botón para hacerlo."
    UNDO = ""

    def Activated(self):
        from . import vmc_pasos
        vmc_pasos.start()

    def IsActive(self):
        return True


COMMANDS = {
    "RedAireVMC_Pasos": CmdVMCPasos(),
    "RedAireVMC_Plantas": CmdVMCPlantas(),
    "RedAireVMC_Vivienda": CmdVMCVivienda(),
    "RedAireVMC_Recinto": CmdVMCRecinto(),
    "RedAireVMC_Datos": CmdVMCDatos(),
    "RedAireVMC_Caudales": CmdVMCCaudales(),
    "RedAireVMC_Recuperador": CmdVMCRecuperador(),
    "RedAireVMC_Colectores": CmdVMCColectores(),
    "RedAireVMC_Bocas": CmdVMCBocas(),
}

_ALL.update(COMMANDS)              # en el registro común aunque este módulo se importe antes que commands

#: barras del banco: (nombre, botones)
TOOLBARS = [("RedAire VMC · Vivienda", ["RedAireVMC_Pasos", "RedAireVMC_Plantas", "RedAireVMC_Vivienda",
                                         "RedAireVMC_Recinto", "RedAireVMC_Datos", "RedAireVMC_Caudales"]),
            ("RedAire VMC · Equipos", ["RedAireVMC_Recuperador", "RedAireVMC_Colectores", "RedAireVMC_Bocas"])]
#: menú «RedAire VMC»: lo de las barras y la ayuda de RedAire
MENU = [c for _n, cs in TOOLBARS for c in cs] + ["Separator", "RedAire_WhatsThis"]


def register() -> None:
    """Registra en FreeCAD los botones del banco y los de RedAire que usa (los que aún no estén registrados)."""
    import FreeCADGui as Gui
    from .commands import COMMANDS as ALL
    try:
        have = set(Gui.listCommands())
    except Exception:
        have = set()
    for name in list(COMMANDS) + ["RedAire_WhatsThis"]:
        if name not in have:
            Gui.addCommand(name, ALL[name])
