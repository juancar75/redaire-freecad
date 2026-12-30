# SPDX-License-Identifier: GPL-3.0-or-later
"""Datos por defecto: medidas normalizadas, materiales, accesorios y chapa.

TODO lo marcado como VERIFICAR son valores habituales de partida, no extraídos
de la norma. Se pueden sobrescribir con un JSON (ver `load_config`).
"""
from __future__ import annotations

import copy
import json
import os

DEFAULTS = {
    # Librería de coeficientes de piezas: "smacna" (Duct Design 1990) o "generico" (VERIFICAR)
    "library": "smacna",
    # UNE-EN 1506:2007 tabla 1: diámetros recomendados (ISO 7807) y complementarios (mm)
    "circular_diameters": [80, 100, 125, 150, 160, 200, 250, 300, 315, 355, 400, 450, 500, 560,
                           630, 710, 800, 900, 1000, 1120, 1250],
    # Rectangular: "UNE-EN 1505" (pares de lados de su tabla 1) o "paso 50" (cualquier par de rect_sides)
    "rect_series": "UNE-EN 1505",
    # Lados para "paso 50" (fabricación libre, cada 50 mm)
    "rect_sides": [100, 150, 200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700,
                   750, 800, 900, 1000, 1100, 1200, 1400, 1600, 1800, 2000],
    # Oval plano: ejes menores habituales (mm)
    "oval_minor": [100, 150, 200, 250, 300, 350, 400],

    # Rugosidad absoluta (mm). VERIFICAR con fabricante.
    "materials": {
        "galvanizado": {"roughness_mm": 0.09, "sheet": True},
        "acero_inox": {"roughness_mm": 0.05, "sheet": True},
        "panel_lana_vidrio": {"roughness_mm": 0.9, "sheet": False},   # ASHRAE DSDG 2019 pág. 20: fibrous glass rigid
        "espuma_elastomerica": {"roughness_mm": 0.9, "sheet": False},   # cara interior del aislado por dentro: VERIFICAR
        # flexible de fibra y alambre totalmente desplegado: «medium rough», ε = 0,003 ft = 0,91 mm (ASHRAE Duct
        # Systems Design Guide 2019, tabla de rugosidades pág. 20 y fig. 2-3 pág. 34); la compresión se
        # aplica con el factor PDCF (core/flexible.py). La UNE-EN 13180 no da pérdidas de carga.
        "flexible": {"roughness_mm": 0.91, "sheet": False},
        "pvc": {"roughness_mm": 0.03, "sheet": False},
    },

    # Conexión flexible a difusores (core/flexible.py)
    "flexible": {
        "compresion_pct": 4.0,     # criterio: máx. 4 % (ASHRAE Duct Systems Design Guide 2019, pág. 33)
        "k_curva": 3.3,            # curvas de flexible: K de 0,9 a 3,3 sin tendencia (íd. pág. 35): lado seguro
        "long_max_m": 1.5,         # RITE IT 1.3.4.2.10.3
    },

    # Accesorios. Los K de aquí solo se usan con "library": "generico" (VERIFICAR).
    "fittings": {
        "rect_elbow_rw": 1.0,         # SMACNA 14-10F: R/W de codos rectangulares (criterio HVACDUCT4)
        # Radio de codos circulares: "UNE-EN 1506" (tabla 3: R = D; 100 mm hasta Ø100) o
        # "SMACNA C-7" (R/D según velocidad). Los gajos siguen SMACNA IG C-7.
        "round_elbow_radius": "UNE-EN 1506",
        "contraction_angle": 30.0,    # SMACNA 14-12A: ángulo supuesto de las reducciones
        "codo_circular_90": 0.30,     # codo de gajos, r/D ~ 1.5
        "codo_rectangular_90": 0.20,  # codo con radio, r/W ~ 1
        "codo_oval_90": 0.25,
        # factor de ángulo para codos (interpolado)
        "angle_factor": [[0, 0.0], [30, 0.45], [45, 0.60], [60, 0.78], [90, 1.0], [180, 1.4]],
        "derivacion_ramal": 0.80,     # referido a la velocidad del ramal
        "derivacion_recto": 0.15,     # paso recto, referido a velocidad de salida
        "reduccion": 0.05,            # referido a velocidad de salida
        "min_angle_deg": 10.0,        # por debajo no se considera codo
    },

    # Medición por piezas de rectangular (UNE 100716:2012). union: vaina | perfil20 | perfil30
    "une100716": {
        "union": "vaina",
        "reduction_length": 0.30,     # m, largo de fabricación de reducciones/transformaciones (la norma no lo fija)
        # Largo de la pieza recta de taller (m). Ni la UNE 100716 ni ANFACA lo fijan: lo pone cada
        # fabricante con su chapa (1250 mm de ancho) menos lo que ocupa la unión. Valores de
        # ejemplo de catálogos: vaina 1230-1250 (AIRTUB 1250), perfil integral 20 → 1360 y
        # perfil 30 → 1310 (Aislamientos Aragón). VERIFICAR con el taller de la obra.
        "piece_length": {"vaina": 1.25, "perfil20": 1.36, "perfil30": 1.31},
        "max_piece_length": None,     # m; si se pone, manda sobre piece_length (todas las uniones)
        "min_rest_length": 0.30,      # m, criterio: un resto más corto se reparte con la pieza anterior
    },
    # Medición por piezas de circular y oval (UNE 100717:2013), en ml
    "une100717": {
        "tee_body_extra": 0.10,       # m, criterio de fabricación (la norma no lo fija): cuerpo de te L1 = Ø ramal + esto
        "tap_length": 0.10,           # m, criterio de fabricación (la norma no lo fija): largo del injerto (L2)
        "reduction_length": 0.30,     # m, criterio de fabricación (la norma no lo fija): largo de reducciones
    },
    # Medición de chapa. Espesores: SMACNA (ver fabrication.py); aquí solo la serie comercial
    # a la que se redondea hacia arriba el espesor nominal SMACNA.
    "sheet": {
        "overlap_pct": 0.0,           # % adicional por solapes y juntas (criterio propio)
        "steel_density": 7850.0,      # kg/m3
        "commercial_thickness": [0.5, 0.6, 0.7, 0.8, 1.0, 1.2, 1.5, 2.0],  # mm, VERIFICAR con taller
    },
    # Colores por tipo (RGB 0-1); vacío = los de core/colors.py. Ej.: "difusor": [0.95, 0.55, 0.15]
    "colores": {},
    # Soportes (SMACNA DCS 2005 5-1M/5-3M rectangular, IG C-10 circular; comprobaciones UNE-EN 12236).
    # carga_adicional_kg: lo que la UNE-EN 12236 (6 c, e, f) pide sumar y no da en número:
    # persona para limpieza/mantenimiento, componentes no colgados aparte, cargas exteriores.
    # 0 = no se suma (decide el proyectista). Por vano/soporte.
    "soportes": {"carga_adicional_kg": 0.0},
    # Colocación de rejillas (criterio RedAire, ninguna norma lo fija): recto mínimo antes de una
    # rejilla desde un codo, te, reducción o compuerta, en veces el lado mayor del conducto
    "rejillas": {"dist_min_piezas": 1.5},
    # Tarifa de fabricante para valorar el BC3 (core/tarifa.py): PVP de tarifa y descuento visible
    # como factor en la descomposición. archivo vacío = BC3 sin precios. MetalAir 2026 dice
    # «precios netos» (cond. 6º): descuento 0 % salvo el que se pacte.
    "tarifa": {"archivo": "metalair_2026", "descuento_pct": 0.0},
    "tarifa_paneles": {"archivo": "isover_2026", "descuento_pct": 0.0},   # CLIMAVER
    # etiquetas de planta (core/labels.py): plantillas y tamaños en mm de modelo (criterio)
    "etiquetas": {"modo": "leyenda",          # leyenda: marcas en planta + tabla; completo: textos largos
                  "tramo_marca": "{id}", "montante_marca": "{id}", "terminal_marca": "{nombre}",
                  "equipo_marca": "{nombre}",
                  "tramo": "{medida}\n{caudal} m³/h · {v} m/s",
                  "montante": "Montante {medida}\n{caudal} m³/h",
                  "terminal": "{nombre} {modelo}\n{medida} · {caudal} m³/h",
                  "equipo": "{nombre}\n{caudal} m³/h · {dp} Pa",
                  "altura_texto": 150.0, "largo_min_m": 0.60, "separacion": 100.0},
    # láminas con cajetín (core/sheet.py): formato, escala (0 = automática), texto en mm de papel y datos
    # del cajetín que no estén en el documento (Empresa y Creado por del documento van primero)
    "lamina": {"papel": "auto", "escala": 0, "texto_mm": 2.5, "escala_max_preferida": 100, "escala_max": 200,
               "entorno_mm": 2000.0, "prefijo": "C", "empresa": "", "autor": "", "titulacion": ""},
    # Ambiente de gimnasios (core/gimnasio.py): criterios propios, HIPÓTESIS del proyectista, no de norma
    "gimnasio": {
        "pared_max_m": 0.60,          # hueco máximo entre el conducto con rejillas y la pared a la que va pegado
        "cortocircuito_m": 3.0,       # separación mínima entre impulsión y retorno en la misma pared
        "boca_clima_m": 1.5,          # separación mínima de una rejilla de ventilación a un difusor de clima
        "clima_centro_rel": 0.20,     # desvío máximo del centro de los difusores de clima, sobre el lado de la sala
        "equilibrio_rel": 0.05,       # diferencia admitida entre el aire que entra y el que sale de una sala
        "co2_l_s_met": 0.00417,       # l/s de CO2 por persona y met (0,005 l/s a 1,2 met)
        "registro_rejilla_m": 2.5,    # sin registro a menos de esta distancia de una rejilla desmontable
        # «Trazar local» (core/trazar_local.py): HIPÓTESIS para la primera propuesta; el cálculo dimensiona después
        "q_rejilla_imp": 450.0,       # m³/h por rejilla de impulsión: de aquí sale cuántas se ponen
        "q_rejilla_ret": 650.0,       # m³/h por rejilla de retorno
        "q_rejilla_clima": 800.0,     # m³/h por rejilla de clima
        "holgura_pared_m": 0.075,     # hueco entre la cara interior del conducto y la pared (panel y montaje)
        "v_trazado_ms": 4.0,          # m/s para estimar el ancho antes de calcular
        "alto_trazado_m": 0.35,       # alto del conducto, el mismo en todo el recorrido; el ancho lo pone el cálculo
        "margen_esquina_m": 0.80,     # de la esquina a la primera y a la última rejilla, como mínimo
        "cuello_m": 0.15,             # de la cara del conducto a la rejilla
    },
    # Solo dibujo 3D (no entra en cálculo ni mediciones)
    "dibujo": {
        "compuerta_largo": 0.20,      # m, REPRESENTATIVO: largo de compuerta sin dato de catálogo
    },
}


def load_config(path: str | None = None) -> dict:
    """Devuelve la configuración por defecto, sobrescrita con un JSON si existe."""
    cfg = copy.deepcopy(DEFAULTS)
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            _deep_update(cfg, json.load(f))
    return cfg


def _deep_update(base: dict, new: dict) -> None:
    """Mezcla `new` sobre `base` de forma recursiva (los dict anidados se combinan, no se sustituyen)."""
    for k, v in new.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_update(base[k], v)
        else:
            base[k] = v


def interp(table, x):
    """Interpolación lineal en una tabla [[x, y], ...] ordenada."""
    if x <= table[0][0]:
        return table[0][1]
    for (x0, y0), (x1, y1) in zip(table, table[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return table[-1][1]


def step_lookup(table, x):
    """Primer valor cuyo umbral 'hasta' es >= x (tablas de espesor)."""
    for limit, val in table:
        if x <= limit:
            return val
    return table[-1][1]
