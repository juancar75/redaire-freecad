# SPDX-License-Identifier: GPL-3.0-or-later
"""RedAire, RedAgua y RedGas sobre el mismo proyecto.

Regla de Juancar (2026-12-25): los tres usan los mismos planos de base; lo dibujado en uno se ve en los otros,
pero solo se modifica desde el suyo.

* Base común: plantas, planos, vigas, pilares y pendientes del suelo. Se tocan desde cualquiera de los tres.
* Lo demás tiene dueño (``banco_de``). Lo que cree RedAgua o RedGas lleva la propiedad ``BancoRed`` (``marcar``).
* Con uno de los tres bancos activo, lo de otro no se deja seleccionar (``Candado``): en FreeCAD borrar, mover o
  cambiar propiedades parte de la selección. No se guarda nada en el proyecto. En los demás bancos no actúa.

Botones propios de RedAgua y RedGas: Inicio, Plantas y Buscar actualizaciones.
"""
from __future__ import annotations

import os

import FreeCAD as App
import FreeCADGui as Gui

from ..core.bancos import resumen_html
from .objects import proxy_type
from .qt import QtCore, QtWidgets

#: clase del banco de FreeCAD → nombre
BANCOS = {"RedAireWorkbench": "RedAire", "RedAguaWorkbench": "RedAgua", "RedGasWorkbench": "RedGas"}
PROP = "BancoRed"
#: paneles propios de RedAire y su preferencia (si el técnico lo quiere abierto); el de Plantas es común
DOCKS = {"RedAireOrganizador": "PanelOrganizador", "RedAirePasos": "PanelPasos"}
PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"
_ICONS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icons")
_escondidos = []


class CmdInicio:
    """Ventana de inicio del banco: sus ambientes y en qué estado está cada uno."""

    def __init__(self, banco):
        self.banco = banco

    def GetResources(self):
        return {"Pixmap": self.banco.ICONO, "MenuText": f"Inicio de {self.banco.NOMBRE}",
                "ToolTip": f"Qué ambientes tendrá {self.banco.NOMBRE} y con qué normas"}

    def IsActive(self):
        return True

    def Activated(self):
        QtWidgets.QMessageBox.information(
            Gui.getMainWindow(), self.banco.NOMBRE,
            resumen_html(self.banco.NOMBRE, self.banco.DESCRIPCION, self.banco.AMBIENTES))


class CmdPlantas:
    """Panel de plantas y planos de base: el mismo de RedAire."""

    def GetResources(self):
        return {"Pixmap": os.path.join(_ICONS, "RedAire_Floors.svg"), "MenuText": "Plantas y planos",
                "ToolTip": "Las plantas y los planos de base del proyecto, los mismos en RedAire, RedAgua y RedGas"}

    def IsActive(self):
        return True

    def Activated(self):
        from . import floors
        if App.ActiveDocument is None:
            App.newDocument("Proyecto")
        floors.start()


class CmdActualizar:
    """Busca una versión nueva. RedAire, RedAgua y RedGas se instalan y actualizan juntos."""

    def GetResources(self):
        return {"Pixmap": os.path.join(_ICONS, "RedAire_Update.svg"), "MenuText": "Buscar actualizaciones",
                "ToolTip": "Busca una versión nueva de RedAire, RedAgua y RedGas (se actualizan juntos)"}

    def IsActive(self):
        return True

    def Activated(self):
        from .help import check_and_install
        check_and_install()


# ------------------------------------------------------------------ de quién es cada cosa
def activo() -> str:
    """'RedAire', 'RedAgua' o 'RedGas' si uno de ellos es el banco activo; '' con cualquier otro."""
    try:
        return BANCOS.get(type(Gui.activeWorkbench()).__name__, "")
    except Exception:
        return ""


def marcar(obj, banco: str) -> None:
    """Apunta en el objeto que es de RedAgua o RedGas (se guarda con el proyecto)."""
    if not hasattr(obj, PROP):
        obj.addProperty("App::PropertyString", PROP, "Banco", "Banco que lo ha dibujado: solo se modifica desde él")
        obj.setEditorMode(PROP, 1)
    setattr(obj, PROP, banco)


def banco_de(obj) -> str:
    """Banco dueño de un objeto; '' si es base común (plantas, planos, estructura) o no es de ninguno."""
    propio = getattr(obj, PROP, "")
    if propio:
        return propio
    if getattr(obj, "RedAirePlanta", False) or getattr(obj, "RedAirePlantilla", False):
        return ""
    if proxy_type(obj).startswith("RedAire_"):
        return "RedAire"
    if any(proxy_type(n) == "RedAire_Network" and obj in (getattr(n, "Lineas", None) or [])
           for n in getattr(obj, "InList", None) or []):
        return "RedAire"                      # eje dibujado con Draft que es de una red de conductos
    from .organizer import TAG_PROP           # las etiquetas del organizador se le ponen a cualquier objeto
    for p in getattr(obj, "PropertiesList", None) or []:
        if p != TAG_PROP and obj.getGroupOfProperty(p) == "RedAire":
            return "RedAire"
    return ""


def ajenos(objs, banco: str) -> list:
    """Los objetos que no se pueden modificar desde ``banco``."""
    return [o for o in objs if banco_de(o) not in ("", banco)] if banco else []


class Candado:
    """Observador de la selección: quita de ella lo que es de otro banco y lo dice en la barra de estado."""

    def __init__(self):
        self.pendiente = False

    def addSelection(self, *a):
        self._luego()

    def setSelection(self, *a):
        self._luego()

    def _luego(self):
        # fuera del aviso de FreeCAD: cambiar la selección dentro de su propio aviso no es seguro
        if not self.pendiente and activo():
            self.pendiente = True
            QtCore.QTimer.singleShot(0, self.filtrar)

    def filtrar(self):
        self.pendiente = False
        banco = activo()
        fuera = ajenos(Gui.Selection.getSelection(), banco)
        for o in fuera:
            Gui.Selection.removeSelection(o)
        if fuera:
            otros = " y ".join(sorted({banco_de(o) for o in fuera}))
            Gui.getMainWindow().statusBar().showMessage(
                f"{banco}: «{fuera[0].Label}» es de {otros}. Aquí se ve, pero solo se modifica desde {otros}.", 6000)
        return fuera


_candado = None


def poner_candado():
    """Lo llama cada uno de los tres bancos al activarse; solo hay un observador."""
    global _candado
    if _candado is None:
        _candado = Candado()
        Gui.Selection.addObserver(_candado)
    return _candado


def register(banco) -> list:
    """Registra los botones de un banco y devuelve sus nombres, en el orden de la barra."""
    cmds = {f"{banco.NOMBRE}_Inicio": CmdInicio(banco), f"{banco.NOMBRE}_Plantas": CmdPlantas(),
            f"{banco.NOMBRE}_Actualizar": CmdActualizar()}
    for name, cmd in cmds.items():
        Gui.addCommand(name, cmd)
    return list(cmds)


def hide_redaire_docks():
    """Esconde los paneles de RedAire. Esconderlos apaga su preferencia (``visibilityChanged``): se deja encendida
    otra vez para que vuelvan al activar RedAire. Los que el técnico tenía cerrados no se tocan."""
    mw = Gui.getMainWindow()
    for name, pref in DOCKS.items():
        dock = mw.findChild(QtWidgets.QDockWidget, name)
        if dock is not None and not dock.isHidden():
            dock.hide()
            App.ParamGet(PARAMS).SetBool(pref, True)
            _escondidos.append(name)


def restore_redaire_docks():
    """Vuelve a enseñar los paneles que escondió ``hide_redaire_docks``."""
    mw = Gui.getMainWindow()
    while _escondidos:
        dock = mw.findChild(QtWidgets.QDockWidget, _escondidos.pop())
        if dock is not None:
            dock.show()
