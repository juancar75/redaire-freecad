# SPDX-License-Identifier: GPL-3.0-or-later
"""Barras de herramientas de RedAire (red de aire), agrupadas como la cinta de EasyDuct.

El agua y el gas son bancos aparte: ``redagua`` y ``redgas``.

Sin FreeCAD: los nombres de barras y comandos; ``gui/profiles.py`` las enseña u oculta.
"""

#: perfiles: clave → (nombre, descripción)
PROFILES = {
    "aire": ("Red de aire", "Conductos de impulsión, retorno, extracción y ventilación"),
}

#: barras comunes a todos los perfiles (las de cada perfil van entre Edificio y Documentos)
COMMON_TOP = [("RedAire · Inicio", ["RedAire_WhatsThis", "RedAire_Start", "RedAire_CheatSheet", "RedAire_Assistant"]), ("RedAire · Edificio", ["RedAire_Ambiente", "RedAire_Floors", "RedAire_AlignFloors", "RedAire_Structure", "RedAire_Organizer", "RedAire_Components", "RedAire_Library"])]
COMMON_BOTTOM = [
    ("RedAire · Documentos", ["RedAire_AllDocs", "RedAire_Report", "RedAire_Labels", "RedAire_Text", "RedAire_Dimension", "RedAire_Sheet", "RedAire_Joint", "RedAire_CutLine", "RedAire_ExportView",
                              "RedAire_Workshop", "RedAire_ExportBC3"]),
    ("RedAire · BIM", ["RedAire_BIM", "RedAire_IFC"]),
]
#: barras propias de cada perfil
BY_PROFILE = {
    "aire": [
        # dibujo, en el orden de trabajo (el panel «Pasos» sigue este orden)
        ("RedAire · Trazado", ["RedAire_Guide", "RedAire_Source", "RedAire_Route", "RedAire_Branch", "RedAire_Riser",
                               "RedAire_Place", "RedAire_Terminal"]),
        # retoques de una red ya dibujada
        ("RedAire · Editar red", ["RedAire_Network", "RedAire_Series", "RedAire_Connect", "RedAire_ExtraLoss",
                                  "RedAire_Silencer", "RedAire_FanAccessories", "RedAire_FittingChoice",
                                  "RedAire_FanRoom", "RedAire_FireDuct", "RedAire_CopyArea", "RedAire_LockSize"]),
        # difusores, flexibles, fancoils y recuperadores: climatización (no salen en un garaje)
        ("RedAire · Climatización", ["RedAire_Diffuser", "RedAire_Flex", "RedAire_Fancoil", "RedAire_Recovery",
                                     "RedAire_Simulate", "RedAire_Thermal"]),
        ("RedAire · Cálculo", ["RedAire_Calculate", "RedAire_UpdateResults", "RedAire_Resize", "RedAire_Results",
                               "RedAire_Query", "RedAire_Warnings", "RedAire_Balance", "RedAire_Clash", "RedAire_FireSectors", "RedAire_FireDampers", "RedAire_FireDamper",
                               "RedAire_Noise"]),
    ],
}

#: barras propias de un ambiente del proyecto (solo se ven con ese ambiente)
BY_AMBIENTE = {
    # garaje: su propia barra de dibujo (extractor e impulsor en vez de ventilador/UTA, y rejillas de
    # admisión natural) y la de reparto y comprobación CTE
    "garaje": [("RedAire · Trazado garaje", ["RedAire_Guide", "RedAire_GarageExtractor", "RedAire_GarageImpulsor",
                                            "RedAire_Route", "RedAire_Branch", "RedAire_Riser", "RedAire_RoofRiser", "RedAire_Place",
                                            "RedAire_GrilleLayout", "RedAire_Terminal", "RedAire_GarageNatural", "RedAire_Silencer", "RedAire_FireDuct",
                                            "RedAire_FanAccessories", "RedAire_FittingChoice", "RedAire_FanRoom"]),
               ("RedAire · Garaje", ["RedAire_GarageSetup", "RedAire_ReadPlan", "RedAire_CountParking", "RedAire_GarageArea", "RedAire_FloorSlope", "RedAire_GarageCO", "RedAire_FanPanel", "RedAire_FirePanel", "RedAire_GarageOutlet", "RedAire_GarageDistribute", "RedAire_GarageZones", "RedAire_GarageCFD", "RedAire_GarageCheck"])],
    # zonas comunes de viviendas: solo lo que sigue Pasos (lo demás, en el menú RedAire: ZONAS_MENU)
    "zonas_comunes": [("RedAire · Trazado zonas comunes", ["RedAire_Guide", "RedAire_Source", "RedAire_Recovery",
                                                         "RedAire_Route", "RedAire_Branch", "RedAire_RoofRiser",
                                                         "RedAire_Place"]),
                      ("RedAire · Zonas comunes", ["RedAire_Room", "RedAire_RoomSetup", "RedAire_RoomVent",
                                                   "RedAire_RoomCheck"]),
                      ("RedAire · Calcular zonas comunes", ["RedAire_Calculate", "RedAire_Results",
                                                           "RedAire_Warnings", "RedAire_FireDampers",
                                                           "RedAire_FireDamper",
                                                           "RedAire_Silencer", "RedAire_Noise"]),
                      ("RedAire · Documentos zonas comunes", ["RedAire_Report", "RedAire_Labels", "RedAire_Sheet", "RedAire_Joint",
                                                             "RedAire_ExportBC3"])],
}
# climatización (oficinas, residencias, viviendas) y ventilación de viviendas: como zonas comunes, solo lo que
# sigue Pasos y los equipos que aplican; lo poco usado, en el menú RedAire (MENU_IN_AMBIENTE)
_CLIMA = [("RedAire · Trazado climatización", ["RedAire_Guide", "RedAire_ClimaLocal", "RedAire_Source",
                                                "RedAire_Recovery", "RedAire_Fancoil", "RedAire_Route",
                                                "RedAire_Branch", "RedAire_Riser", "RedAire_Place", "RedAire_Flex",
                                                "RedAire_ClimaReparto"]),
          ("RedAire · Calcular climatización", ["RedAire_Calculate", "RedAire_Results", "RedAire_Warnings",
                                                "RedAire_Balance", "RedAire_FireDampers", "RedAire_FireDamper",
                                                "RedAire_Clash", "RedAire_Simulate", "RedAire_Thermal",
                                                "RedAire_Noise"]),
          ("RedAire · Documentos climatización", ["RedAire_Report", "RedAire_Labels", "RedAire_Sheet", "RedAire_Joint",
                                                  "RedAire_ExportBC3"])]
#: ambientes de climatización (comparten barras, pasos y menú)
CLIMAS = ("clima_oficinas", "clima_residencias", "clima_viviendas", "clima_gimnasio", "clima_colegio")
for _k in CLIMAS:
    BY_AMBIENTE[_k] = _CLIMA
BY_AMBIENTE["clima_gimnasio"] = [("RedAire · Gimnasio", ["RedAire_ArqLocales", "RedAire_GymSetup", "RedAire_TrazarLocal", "RedAire_GymCheck"])] + _CLIMA
BY_AMBIENTE["ventilacion_viviendas"] = [
    ("RedAire · Viviendas", ["RedAire_ReadPlan", "RedAire_DwFromPlan", "RedAire_DwRoom", "RedAire_DwSetup", "RedAire_DwDistribute", "RedAire_DwCheck"]),
    ("RedAire · Trazado ventilación", ["RedAire_Guide", "RedAire_Source", "RedAire_Recovery", "RedAire_Route",
                                       "RedAire_Branch", "RedAire_RoofRiser", "RedAire_Place"]),
    ("RedAire · Calcular ventilación", ["RedAire_Calculate", "RedAire_Results", "RedAire_Warnings",
                                        "RedAire_FireDampers", "RedAire_FireDamper", "RedAire_Noise"]),
    ("RedAire · Documentos ventilación", ["RedAire_Report", "RedAire_Labels", "RedAire_Sheet", "RedAire_Joint", "RedAire_ExportBC3"])]
# as-built de garaje: la red sale del DWG; luego, lo del garaje que aplica (datos, comprobar, CFD) y editar la red
BY_AMBIENTE["asbuilt_garaje"] = [
    ("RedAire · As-built", ["RedAire_Guide", "RedAire_AsBuiltLayers", "RedAire_AsBuiltBuild", "RedAire_AsBuiltAlign",
                            "RedAire_GarageExtractor", "RedAire_GarageImpulsor", "RedAire_Calculate",
                            "RedAire_Warnings", "RedAire_AsBuiltMeasure"]),
    ("RedAire · Garaje as-built", ["RedAire_GarageSetup", "RedAire_CountParking", "RedAire_GarageArea",
                                   "RedAire_GarageCheck", "RedAire_GarageZones", "RedAire_GarageCFD"]),
    ("RedAire · Modificar as-built", ["RedAire_Route", "RedAire_Branch", "RedAire_Place", "RedAire_Terminal",
                                      "RedAire_LockSize", "RedAire_Query", "RedAire_Results"]),
    ("RedAire · Documentos as-built", ["RedAire_Report", "RedAire_ExportBC3", "RedAire_Labels", "RedAire_Joint", "RedAire_IFC"])]
#: barras que sobran en un ambiente (garaje: sin UTA, fancoils ni recuperadores)
HIDE_IN_AMBIENTE = {
    "garaje": ["RedAire · Trazado", "RedAire · Climatización"],
    "zonas_comunes": ["RedAire · Trazado", "RedAire · Climatización", "RedAire · Editar red", "RedAire · Cálculo",
                      "RedAire · Documentos"],
}
for _k in CLIMAS + ("ventilacion_viviendas", "asbuilt_garaje"):
    HIDE_IN_AMBIENTE[_k] = ["RedAire · Trazado", "RedAire · Climatización", "RedAire · Editar red",
                            "RedAire · Cálculo", "RedAire · Documentos"]
#: botones de las barras ocultas que siguen en el menú RedAire en ese ambiente (poco usados, pero aplican)
MENU_IN_AMBIENTE = {
    "zonas_comunes": ["RedAire_Riser", "RedAire_Terminal", "RedAire_GarageNatural", "RedAire_FanAccessories",
                      "RedAire_FittingChoice", "RedAire_FanRoom", "RedAire_FireDuct", "RedAire_FireSectors", "RedAire_Network", "RedAire_Series",
                      "RedAire_Connect",
                      "RedAire_ExtraLoss", "RedAire_CopyArea", "RedAire_LockSize", "RedAire_UpdateResults",
                      "RedAire_Resize", "RedAire_Query", "RedAire_Balance", "RedAire_Clash", "RedAire_Text",
                      "RedAire_Dimension", "RedAire_CutLine", "RedAire_ExportView", "RedAire_Workshop"],
}

_MENU_RED = ["RedAire_Terminal", "RedAire_Network", "RedAire_Series", "RedAire_Connect", "RedAire_ExtraLoss",
             "RedAire_Silencer", "RedAire_FanAccessories", "RedAire_FittingChoice", "RedAire_FanRoom",
             "RedAire_FireDuct", "RedAire_FireSectors", "RedAire_CopyArea",
             "RedAire_LockSize", "RedAire_UpdateResults", "RedAire_Resize", "RedAire_Query", "RedAire_Text",
             "RedAire_Dimension", "RedAire_CutLine", "RedAire_ExportView", "RedAire_Workshop"]
for _k in CLIMAS:
    MENU_IN_AMBIENTE[_k] = ["RedAire_Diffuser"] + _MENU_RED
MENU_IN_AMBIENTE["asbuilt_garaje"] = ["RedAire_Riser", "RedAire_Silencer", "RedAire_GarageNatural",
                                      "RedAire_ReadPlan", "RedAire_Balance", "RedAire_Clash"] + _MENU_RED
# ventilación de viviendas (HS 3): sin fancoils, difusores de climatización, flexibles ni pérdidas térmicas
MENU_IN_AMBIENTE["ventilacion_viviendas"] = ["RedAire_Riser", "RedAire_Balance", "RedAire_Clash",
                                             "RedAire_Simulate"] + _MENU_RED

#: todas las barras en orden (para registrar); compatibilidad: GROUPS
#: (las de ambiente van antes: «Trazado garaje» queda donde estaría «Trazado»)
GROUPS = []
for _g in (COMMON_TOP + [g for a in BY_AMBIENTE for g in BY_AMBIENTE[a]] + [g for p in PROFILES for g in BY_PROFILE[p]]
           + COMMON_BOTTOM):
    if _g[0] not in [n for n, _ in GROUPS]:          # las tres climatizaciones comparten barras: una vez
        GROUPS.append(_g)
EXTRA_MENU = ["RedAire_Demo", "Separator", "RedAire_WhatsThis", "RedAire_Help", "RedAire_Update"]


def all_commands():
    """Comandos de las barras y del menú, sin repetir (una barra de ambiente puede repetir botones)."""
    out = []
    for c in [c for _, cs in GROUPS for c in cs] + [c for c in EXTRA_MENU if c != "Separator"]:
        if c not in out:
            out.append(c)
    return out


def visible(profile: str, ambiente: str = ""):
    """Nombres de las barras que se ven con ese perfil y ese ambiente del proyecto ("" = ninguno)."""
    own = BY_PROFILE.get(profile, BY_PROFILE["aire"]) + BY_AMBIENTE.get(ambiente, [])
    drop = set(HIDE_IN_AMBIENTE.get(ambiente, []))
    return [n for n, _ in COMMON_TOP + own + COMMON_BOTTOM if n not in drop]


def hidden(profile: str, ambiente: str = ""):
    """Barras de los otros perfiles y ambientes, y las que sobran en el ambiente (se ocultan)."""
    keep = set(visible(profile, ambiente))
    return [n for n, _ in GROUPS if n not in keep]


def toolbar_commands(profile: str, ambiente: str = ""):
    """Botones de las barras que se ven (lo que el técnico tiene delante)."""
    vis = set(visible(profile, ambiente))
    out = []
    for n, cs in GROUPS:
        if n in vis:
            out += [c for c in cs if c not in out]
    return out


def visible_commands(profile: str, ambiente: str = ""):
    """Comandos de las barras que se ven y del menú: los demás no salen en ese perfil/ambiente."""
    out = toolbar_commands(profile, ambiente)
    out += [c for c in MENU_IN_AMBIENTE.get(ambiente, []) if c not in out]
    return out + [c for c in EXTRA_MENU if c != "Separator" and c not in out]


def hidden_commands(profile: str, ambiente: str = ""):
    """Comandos que solo están en barras ocultas (p. ej. fancoil, UTA y recuperador en un garaje)."""
    keep = set(visible_commands(profile, ambiente))
    return [c for c in all_commands() if c not in keep]
