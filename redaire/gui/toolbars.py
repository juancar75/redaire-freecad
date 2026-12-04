# SPDX-License-Identifier: GPL-3.0-or-later
"""Barras de herramientas de RedAire por perfil (aire, agua, gas), agrupadas como la cinta de EasyDuct.

Sin FreeCAD: los nombres de barras y comandos; ``gui/profiles.py`` las enseña u oculta.
"""

#: perfiles: clave → (nombre, descripción)
PROFILES = {
    "aire": ("Red de aire", "Conductos de impulsión, retorno, extracción y ventilación"),
    "agua": ("Tuberías de agua", "Agua fría y caliente de climatización: 2 y 4 tubos, fancoils, bombas"),
    "gas": ("Tuberías de gas", "Instalaciones receptoras de gas"),
}

#: barras comunes a todos los perfiles (las de cada perfil van entre Edificio y Documentos)
COMMON_TOP = [("RedAire · Perfil", ["RedAire_Profile", "RedAire_CheatSheet"]), ("RedAire · Edificio", ["RedAire_Ambiente", "RedAire_Floors", "RedAire_Organizer", "RedAire_Components"])]
COMMON_BOTTOM = [
    ("RedAire · Documentos", ["RedAire_Report", "RedAire_Labels", "RedAire_Sheet", "RedAire_CutLine", "RedAire_ExportView",
                              "RedAire_Workshop", "RedAire_ExportBC3"]),
    ("RedAire · BIM", ["RedAire_BIM", "RedAire_IFC"]),
]
#: barras propias de cada perfil (agua y gas: en preparación)
BY_PROFILE = {
    "aire": [
        ("RedAire · Trazado", ["RedAire_Network", "RedAire_Route", "RedAire_Source", "RedAire_Fancoil",
                               "RedAire_Recovery", "RedAire_Diffuser", "RedAire_Flex", "RedAire_Terminal",
                               "RedAire_Series",
                               "RedAire_Place", "RedAire_Connect", "RedAire_ExtraLoss", "RedAire_CopyArea"]),
        ("RedAire · Cálculo", ["RedAire_Calculate", "RedAire_UpdateResults", "RedAire_Resize", "RedAire_Results",
                               "RedAire_Query", "RedAire_Warnings", "RedAire_Balance", "RedAire_Clash", "RedAire_FireDampers"]),
    ],
    "agua": [],
    "gas": [],
}

#: todas las barras en orden (para registrar); compatibilidad: GROUPS
GROUPS = COMMON_TOP + [g for p in PROFILES for g in BY_PROFILE[p]] + COMMON_BOTTOM
EXTRA_MENU = ["RedAire_Demo", "Separator", "RedAire_Help", "RedAire_Update"]


def all_commands():
    return [c for _, cs in GROUPS for c in cs] + [c for c in EXTRA_MENU if c != "Separator"]


def visible(profile: str):
    """Nombres de las barras que se ven con ese perfil."""
    own = BY_PROFILE.get(profile, BY_PROFILE["aire"])
    return [n for n, _ in COMMON_TOP + own + COMMON_BOTTOM]


def hidden(profile: str):
    """Barras de los otros perfiles (se ocultan)."""
    keep = set(visible(profile))
    return [n for n, _ in GROUPS if n not in keep]
