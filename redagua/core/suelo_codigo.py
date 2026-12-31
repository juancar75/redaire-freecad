# SPDX-License-Identifier: GPL-3.0-or-later
"""Códigos del suelo radiante: los mismos en el modelo, el plano, el DXF, las tablas, la medición y el IFC. Sin FreeCAD ni Qt.

Regla de Juancar (2026-12-31): todo identificado con su zona y su colector. Todos los códigos empiezan por el del colector (C1) o llevan su
número, y las dos últimas cifras son la salida (lo que es de un circuito) o la zona (lo que es de una sala):

========  ==============================  ==========  ===========================================
C1        colector                        CX1         su caja de conexiones
C1.03     circuito de la salida 3         Z1.02       zona 2 del colector C1 (y canal 2 de CX1)
C1.I03    puerto de impulsión 3           T1.02       termostato de esa zona
C1.R03    puerto de retorno 3             W1.02       su cable hasta la caja
CX1.A01b  borne 01b de la caja            MX1         módulo que amplía la caja, si hace falta
A1.03     cabezal del circuito C1.03      PA1.02      panel · BP1.02 banda perimetral · MO1.02 mortero
AR1       armario del colector            MA1         su marco con puerta · LL1 llaves de corte
GI1.03    curva guía de la ida            GR1.03      la del retorno
FI1.03    funda de la ida en una junta    JU1.02      segunda junta de las que lleva el colector C1
========  ==============================  ==========  ===========================================
"""
from __future__ import annotations

import re
from typing import Sequence

_PROPIOS = {"general-ida": "IG", "general-retorno": "RG", "purga-ida": "PI", "purga-retorno": "PR", "llenado-ida": "LI", "llenado-retorno": "LR"}


def numero(colector: str) -> str:
    """Lo que distingue a un colector en los demás códigos: C1 → 1; otro nombre, entero."""
    return colector[1:] if re.fullmatch(r"C\d+", colector) else colector


def circuito(colector: str, salida: int) -> str:
    """C1.03"""
    return f"{colector}.{salida:02d}"


def de(prefijo: str, colector: str, n: int) -> str:
    """Código de algo de una salida o de una zona: («T», «C1», 2) → T1.02"""
    return f"{prefijo}{numero(colector)}.{n:02d}"


def caja(colector: str) -> str:
    """CX1"""
    return "CX" + numero(colector)


def modulo(colector: str) -> str:
    """MX1"""
    return "MX" + numero(colector)


def propio(prefijo: str, colector: str) -> str:
    """Código de lo que hay uno por colector: («AR», «C1») → AR1"""
    return prefijo + numero(colector)


def puerto(colector: str, clave: str) -> str:
    """Código de un puerto del colector por su clave de ``suelo_trazado.puertos``: «C3-ida» → C1.I03."""
    m = re.fullmatch(r"C(\d+)-(ida|retorno)", clave)
    if m:
        return f"{colector}.{'I' if m.group(2) == 'ida' else 'R'}{int(m.group(1)):02d}"
    return f"{colector}.{_PROPIOS[clave]}"


def completo(codigo: str, zona: str, k: int = 1, n: int = 1) -> str:
    """«C1.03 · Salón 2/4»: circuito, zona y qué parte de la zona es."""
    return f"{codigo} · {zona}" + (f" {k}/{n}" if n > 1 else "")


def cad(codigo: str) -> str:
    """Código como nombre de bloque o de capa de CAD (en R12 no valen puntos ni espacios)."""
    return re.sub(r"[^A-Z0-9_$-]", "-", codigo.upper())[:31]


def siguiente(usados: Sequence[str]) -> str:
    """Primer C{n} libre."""
    n = 1
    while f"C{n}" in usados:
        n += 1
    return f"C{n}"
