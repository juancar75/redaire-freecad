# SPDX-License-Identifier: GPL-3.0-or-later
"""Importa Qt igual que FreeCAD (PySide shim), con alternativas fuera de FreeCAD."""
try:
    from PySide import QtCore, QtGui, QtWidgets  # noqa: F401  (FreeCAD 0.21 / 1.x)
except ImportError:  # pragma: no cover
    try:
        from PySide6 import QtCore, QtGui, QtWidgets  # noqa: F401
    except ImportError:
        from PySide2 import QtCore, QtGui, QtWidgets  # noqa: F401

__all__ = ["QtCore", "QtGui", "QtWidgets"]
