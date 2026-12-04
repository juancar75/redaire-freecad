# SPDX-License-Identifier: GPL-3.0-or-later
"""Sustituto mínimo de FreeCADGui para los tests de la GUI."""
from PySide6 import QtWidgets


class _Control:
    def __init__(self):
        self.dialog = None

    def showDialog(self, d):
        self.dialog = d

    def closeDialog(self):
        self.dialog = None


Control = _Control()
_MW = None


def getMainWindow():
    global _MW
    if _MW is None:
        _MW = QtWidgets.QMainWindow()
    return _MW


class _Sel:
    def getSelectionEx(self):
        return []

    def getSelection(self):
        return []

    def clearSelection(self):
        pass

    def addSelection(self, *a):
        pass

    def addObserver(self, obs):
        pass

    def removeObserver(self, obs):
        pass


Selection = _Sel()
