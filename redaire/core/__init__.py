# SPDX-License-Identifier: GPL-3.0-or-later
"""Motor de cálculo de redes de conductos de RedAire (sin dependencias de FreeCAD)."""
from .data import load_config
from .model import Network, Settings
from .solver import NetworkError, Result, solve

__all__ = ["Network", "Settings", "solve", "Result", "NetworkError", "load_config"]
