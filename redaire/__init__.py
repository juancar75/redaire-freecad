# SPDX-License-Identifier: GPL-3.0-or-later
"""RedAire: trazado y cálculo de redes de conductos de aire para FreeCAD.

`core` es el motor (sin FreeCAD), `gui` la integración con FreeCAD. Ver docs/ARCHITECTURE.md.
La versión debe coincidir con <version> de package.xml (lo comprueba un test).
"""
__version__ = "0.189.0"
#: nombre del conjunto (RedAire + RedAgua; RedGas, apartado): lo que se instala y se actualiza. Los nombres internos siguen siendo
#: los de siempre (carpeta Mod/RedAire, paquetes, preferencias y propiedades) para no romper instalaciones ni proyectos.
CONJUNTO = "RedIFC"
