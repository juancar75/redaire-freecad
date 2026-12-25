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


def resumen_html(nombre: str, descripcion: str, ambientes) -> str:
    """Texto de la ventana de inicio de un banco: qué ambientes tendrá y cuáles ya se pueden usar."""
    filas = "".join(
        f"<li><b>{escape(a.nombre)}</b>{'' if a.listo else ' (en preparación)'}<br>{escape(a.descripcion)}.<br>"
        f"<i>Normas: {escape(a.normas)}</i></li>" for a in ambientes)
    aviso = "" if any(a.listo for a in ambientes) else \
        "<p>Todavía no tiene herramientas de dibujo ni de cálculo.</p>"
    return f"<h3>{escape(nombre)}</h3><p>{escape(descripcion)}.</p>{aviso}<p>Ambientes previstos:</p><ul>{filas}</ul>"
