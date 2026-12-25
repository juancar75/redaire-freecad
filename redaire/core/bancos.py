# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que comparten los bancos hermanos de RedAire (RedAgua y RedGas): sus ambientes. Sin FreeCAD."""
from __future__ import annotations

from dataclasses import dataclass
from html import escape


@dataclass(frozen=True)
class Ambiente:
    """Un ambiente de trabajo de un banco hermano."""
    clave: str
    nombre: str
    descripcion: str
    normas: str
    listo: bool = False


CLAVE_META = "{banco}.ambiente"      # dato del documento de FreeCAD (Document.Meta) con el ambiente elegido


def resumen_html(nombre: str, descripcion: str, ambientes) -> str:
    """Texto de la ventana de inicio de un banco."""
    if not ambientes:
        pie = "<p>En preparación: sus ambientes están por decidir.</p>"
    elif not any(a.listo for a in ambientes):
        pie = "<p>¿Qué vas a hacer? En preparación: se puede elegir el ambiente, pero todavía no hay herramientas.</p>"
    else:
        pie = "<p>¿Qué vas a hacer?</p>"
    return f"<h3>{escape(nombre)}</h3><p>{escape(descripcion)}.</p>{pie}"


def ambiente_de(meta, banco: str, ambientes):
    """Ambiente elegido en un proyecto (``meta``: Document.Meta), o None si no hay o ya no existe."""
    clave = (meta or {}).get(CLAVE_META.format(banco=banco), "")
    return next((a for a in ambientes if a.clave == clave), None)
