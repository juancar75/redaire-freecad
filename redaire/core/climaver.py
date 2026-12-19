# SPDX-License-Identifier: GPL-3.0-or-later
"""Conducto autoportante de panel de lana de vidrio CLIMAVER (Saint-Gobain Isover).

Fuentes (no se copian textos, solo valores y referencias):
* Fichas técnicas Isover de CLIMAVER Neto, Plus R, A2 Plus, APTA: λ_D 0,032 W/(m·K) a 10 °C;
  paneles de 25 mm (Neto, Plus R, A2) y 40 mm (APTA, A2 APTA, STAR); presión hasta 800 Pa
  (dato del fabricante, ensayado según UNE-EN 13403); velocidad hasta 18 m/s; aire hasta 90 °C;
  estanquidad clase D (UNE-EN 12237).
* UNE-EN 13403:2003 (conductos de planchas de material aislante; anula la UNE 100105:1984), contrastada
  con el texto de la norma (29/11/2026):
  - 4.2 (p. 8): los conductos y uniones aguantan sin rotura 2,5 veces la presión positiva que da el
    fabricante (mínimo 200 Pa): la presión de uso es la del fabricante, no la de ensayo;
  - 4.3, tablas 2 y 3 (p. 8): clases A, B y C con f_máx = 0,027 / 0,009 / 0,003 · Ps^0,65 l/(s·m²),
    los mismos coeficientes que la UNE-EN 1507; ensayo a 400 Pa en clase A y hasta 1500 Pa en B y C;
  - 4.4 (p. 9): abombamientos y hendiduras no mayores del 3 % del ancho de la pared o 30 mm (el mayor);
  - 4.6 (p. 9): registros según la ENV 12097 y limpieza con cepillos no metálicos (acrílicos, nailon);
  - 4.7.4 (p. 10): resistencia al vapor de la cara exterior ≥ 140 m²·h·Pa/mg;
  - 5 (pp. 10-11), restricciones: nada de partículas sólidas ni gases corrosivos, exterior o enterrado
    sin protección, extracción de humos de cocinas o laboratorios, aire por debajo de -30 °C; en lana
    mineral, montantes de más de 10 m sin soporte adicional, aire a más de 90 °C y superficie exterior
    a más de 60 °C.
* Manual de montaje CLIMAVER 2026 (Isover):
  - p. 89, separación máxima de refuerzos perimetrales según lado y presión (instalación
    típica, recomendación del fabricante);
  - p. 90, retorno (presión negativa): fijación interior tipo sándwich cada 400 mm como máximo;
  - p. 91, distancia máxima entre soportes según lado mayor: < 900 mm 2,40 m;
    900-1.500 mm 1,80 m; > 1.500 mm 1,20 m;
  - p. 92, perfil en U 15×25 mm de chapa galvanizada 0,8 mm con varilla roscada M4 mínimo;
  - pp. 109-110, medición según UNE 92315: superficie por la cara exterior, S = 2·(a+b)·L
    con el perímetro exterior del conducto aislado; material: medidas interiores + 20 cm
    (25 mm) o + 30 cm (40 mm) para espesores, pliegues y solapa; merma recomendada 10-15 %
    en piezas irregulares (no la recoge la norma).
* UNE 92315:2022 «Criterios de medición y cuantificación para trabajos de aislamiento térmico
  de conductos» (anula la de 2007; el manual escribe también «UNE 93215», errata), cap. 3:
  ver core/une92315.py.

* Manual de montaje CLIMAVER 2026, figuras por el Método del Tramo Recto (MTR):
  - pp. 40-43 codo 90°, pp. 44-48 desvíos, anexo III p. 101 codo de tres piezas (dos cambios de
    dirección de 45° separados 15 cm como mínimo);
  - anexo III pp. 100-106: ensayo de codo curvo («redondo») y codo de tres piezas en CLIMAVER PLUS R
    (tramo recto + codo + tramo recto, 300x300 y 390x310 mm); tabla 2 (p. 105) ΔP en mm c.a. de 1 a
    22 m/s; a 10 m/s: redondo 390x310 4,60, tres piezas 390x310 3,70, redondo 300x300 2,60, tres
    piezas 300x300 2,40. Con Pv = 0,6·v² (ρ = 1,2) salen K 0,75 / 0,60 / 0,42 / 0,39, iguales a
    22 m/s (22,26 y 17,91 mm c.a.): K constante. Se toma la sección mayor ensayada (lado seguro). El
    montaje incluye los tramos rectos de ensayo, así que la K va del lado seguro (VERIFICAR).
  - p. 64 reducciones: relación 7 a 1 entre la reducción y su longitud; cuellos rectos de 7-10 cm;
  - p. 76 salida de ventilador: tramo recto de 1,5 a 2,5 veces la dimensión mayor de la boca y
    reducciones con inclinación máxima de 15°;
  - pp. 83-85 puerta de acceso (registro): ventana cortada en el panel, perfil PERFIVER H en el
    canto y tapa encintada; los casos obligatorios, los de la UNE-EN 12097;
  - pp. 51-62 derivaciones (simple a 45°, pantalón, triple, zapato), pp. 77-82 conexión a rejillas y
    difusores (zapato a 45° con manguito corona, flexible ≤ 1,5 m).

Rugosidad: en CLIMAVER Plus R y Neto, la de chapa galvanizada (0,09 mm): el Manual de conductos CLIMAVER de
Isover (nov. 2021, 6.2.1.1) dice que sus pérdidas ensayadas son prácticamente las del gráfico de ASHRAE de chapa
galvanizada (Plus R de 0 a 15 m/s, Neto de 0 a 10 m/s), y en 6.3.1.2 que sus coeficientes de piezas son los de la
chapa (ASHRAE Fundamentals). El resto de productos, sin ensayo publicado: la del material ``panel_lana_vidrio``,
0,9 mm (ASHRAE Duct Systems Design Guide 2019, pág. 20, «Fibrous glass duct, rigid», 0,003 ft).

Medida del conducto en RedAire: la **interior** (la de cálculo); la exterior suma 2·espesor.
"""
from __future__ import annotations

import math
from typing import Optional, Tuple

#: productos: espesor (mm), λ a 10 °C, reacción al fuego, apto para exterior
PRODUCTS = {
    "neto": {"label": "CLIMAVER Neto", "e": 25.0, "lambda": 0.032, "fire": "B-s1,d0", "exterior": False,
             "roughness_mm": 0.09, "v_tested": 10.0},
    "plus_r": {"label": "CLIMAVER Plus R", "e": 25.0, "lambda": 0.032, "fire": "B-s1,d0", "exterior": False,
               "roughness_mm": 0.09, "v_tested": 15.0},
    "a2_neto": {"label": "CLIMAVER A2 Neto", "e": 25.0, "lambda": 0.032, "fire": "A2 (ver ficha)", "exterior": False},
    "a2_plus": {"label": "CLIMAVER A2 Plus", "e": 25.0, "lambda": 0.032, "fire": "A2 (ver ficha)", "exterior": False},
    "apta": {"label": "CLIMAVER APTA", "e": 40.0, "lambda": 0.032, "fire": "ver ficha", "exterior": False},
    "a2_apta": {"label": "CLIMAVER A2 APTA", "e": 40.0, "lambda": 0.032, "fire": "A2 (ver ficha)", "exterior": False},
    "star": {"label": "CLIMAVER STAR", "e": 40.0, "lambda": 0.032, "fire": "ver ficha", "exterior": True,
             "note": "λ de STAR no verificada: se toma 0,032 (VERIFICAR con la ficha)"},
}

#: cinta por m² de conducto (rendimiento de la partida de CYPE «Conducto de lana mineral»: criterio)
TAPE_M_PER_M2 = 1.5
#: cinta de cada producto (criterio RedAire: STAR la suya de exteriores; el resto, la 360 de aluminio)
TAPE = {"star": "star"}

#: anexo III, tabla 2 (p. 105): K del codo de 90° (ΔP/Pv) de la sección mayor ensayada (390x310)
ELBOW_K90 = {"redondo": 0.75, "tres piezas": 0.60}
ELBOW_TYPES = tuple(ELBOW_K90)
ELBOW_SRC = "Isover, manual CLIMAVER 2026, anexo III tabla 2 (p. 105)"
THREE_PIECE_MIN_MM = 150.0          # anexo III p. 101: los dos cambios de 45° separados 15 cm como mínimo
REDUCTION_RATIO = 7.0               # p. 64: 7 a 1
ZAPATO_MM = 100.0                   # pp. 61-62: zapato MTR, cortes a 22,5° y 45° separados 7-10 cm (se toma 10)
FAN_STRAIGHT = (1.5, 2.5)           # p. 76: tramo recto a la salida del ventilador, en veces el lado mayor

MAX_PRESSURE_PA = 800.0
MAX_VELOCITY = 18.0
MAX_AIR_TEMP_C = 90.0                # UNE-EN 13403 5 (p. 11), lana mineral
MIN_AIR_TEMP_C = -30.0               # UNE-EN 13403 5 (p. 11)
MAX_VERTICAL_M = 10.0                # UNE-EN 13403 5 (p. 11): montante sin soporte adicional
NORM = "UNE-EN 13403:2003"
SRC = "Isover, manual de montaje CLIMAVER 2026"
CONDUCTOS_SRC = "Isover, Manual de conductos CLIMAVER (nov. 2021)"

#: p. 89: (lado hasta mm, [separación mm para <200, 200-400, 401-600, 601-800 Pa]); None = sin refuerzo
REINFORCEMENT = [
    (400, [None, None, None, None]),
    (500, [None, None, None, 1200]),
    (599, [None, None, 1200, 600]),
    (750, [None, 1200, 600, 600]),
    (899, [1200, 1200, 600, 600]),
    (1050, [1200, 1200, 600, 600]),
    (1199, [1200, 600, 600, 600]),
    (1499, [600, 600, 400, 400]),
    (math.inf, [600, 600, 400, 400]),
]


def elbow_k(angle_deg: float, kind: str, angle_factor=None) -> tuple:
    """(K referida a la velocidad del codo, fuente) de un codo CLIMAVER MTR. Otros ángulos: la K de 90°
    por el factor de ángulo de la configuración (``angle_factor``: [(grados, factor)]), si lo hay."""
    k90 = ELBOW_K90.get(kind, ELBOW_K90["redondo"])
    f = 1.0
    if angle_factor and abs(angle_deg - 90.0) > 0.5:
        from .data import interp
        f = interp(angle_factor, angle_deg)
    src = f"{ELBOW_SRC}: codo {kind} 90° K {k90:g}" + (f" × {f:.2f} por ángulo {angle_deg:.0f}° (factor genérico)"
                                                       if f != 1.0 else "")
    return k90 * f, src


def reduction_length_mm(d_mm: float, minimum: float = 0.0) -> float:
    """Largo de una reducción CLIMAVER con la relación 7 a 1 de la p. 64 (``d_mm``: cambio de lado mayor)."""
    return max(minimum, REDUCTION_RATIO * abs(d_mm))


#: Manual de conductos CLIMAVER (nov. 2021) 6.2.1.1: en Plus R y Neto las pérdidas por rozamiento ensayadas son
#: «prácticamente iguales» a las del gráfico de ASHRAE de chapa galvanizada, de 0 a 15 m/s (Plus R) y de 0 a 10 m/s
#: (Neto, que se recomienda a baja velocidad por acústica): rugosidad de chapa galvanizada. El resto de productos,
#: sin ensayo publicado: la del panel de lana de vidrio rígido de ASHRAE (core/data.py).
ROUGHNESS_SRC = f"{CONDUCTOS_SRC} 6.2.1.1"


#: 3.3 «Conexión a difusor» (pp. 81-83): salida circular con «zapato» (salida a 45°), tapa en su extremo y manguito
#: corona de chapa con garras dobladas hacia dentro; manguitos y flexibles Isover de Ø102 a Ø406
CORONA_SRC = f"{SRC}, 3.3 «Conexión a difusor» (pp. 81-83)"
CORONA_D = (102.0, 406.0)
CORONA_HOLGURA_MM = 50.0     # zapato para un manguito Ø D: interior (D + esto) × (D + esto) (criterio RedAire: VERIFICAR)
CORONA_LARGO_MM = 50.0       # largo dibujado del manguito corona fuera de la tapa (representativo)


TAPA_MM = 25.0               # tapa de panel CLIMAVER donde va el manguito corona (espesor del panel)


def tapa_corona(trunk, out) -> bool:
    """El conducto CLIMAVER rectangular sigue en circular: se cierra con una tapa y el circular sale de un manguito
    corona en ella (manual 3.3; el manual no tiene pieza de cuadrado a redondo en panel). Hace falta que el
    manguito quepa en la tapa (Ø ≤ lado menor del rectangular)."""
    return (trunk is not None and out is not None and trunk.shape == "rectangular" and out.shape == "circular"
            and getattr(trunk, "n", 1) == 1 and getattr(out, "n", 1) == 1 and out.a <= min(trunk.a, trunk.b) + 1.0)


def corona_zapato_mm(d_mm: float) -> float:
    """Lado interior del zapato cuadrado que lleva en su tapa el manguito corona de Ø d (criterio RedAire)."""
    return float(d_mm) + CORONA_HOLGURA_MM


def zapato_dims(trunk, branch, u_in, d) -> Optional[Tuple[float, float]]:
    """Ramificación lateral «zapato» (manual CLIMAVER 2026, 2.4.4, pp. 60-62; con ramal circular a un difusor, 3.3:
    zapato cuadrado de ``corona_zapato_mm`` con tapa y manguito corona): la derivación de una cara del
    ramal principal cuando el ramal es más bajo que el principal (medido perpendicular al plano del giro). El ramal
    sale a 90° y su cara de aguas arriba se une al principal a 45°. Solo con el principal horizontal (cara lateral
    o de abajo/arriba) y el ramal a 90°. Devuelve (ancho del ramal a lo largo del principal, alto del ramal) en mm,
    o None si no es zapato. Convención de RedAire: tramo horizontal con «a» en horizontal y «b» en vertical; el
    ramal vertical hereda los ejes del principal (su «a» queda perpendicular al plano del giro)."""
    if trunk is None or branch is None or trunk.shape != "rectangular" or getattr(trunk, "n", 1) > 1 \
            or getattr(branch, "n", 1) > 1 or branch.shape not in ("rectangular", "circular"):
        return None
    dc = branch.a if branch.shape == "circular" else None   # salida a un difusor: tapa y manguito corona (3.3)
    nu = sum(x * x for x in u_in) ** 0.5 or 1.0
    nd = sum(x * x for x in d) ** 0.5 or 1.0
    u_in, d = [x / nu for x in u_in], [x / nd for x in d]
    if abs(u_in[2]) > 0.17 or abs(sum(u_in[i] * d[i] for i in range(3))) > 0.17:
        return None
    vertical = abs(d[2]) > 0.98
    if dc is not None:
        # el manual recomienda siempre el zapato para el flexible (3.3): de lado D + holgura y, como mucho, del alto
        # del principal; sin zapato solo si el manguito no cabe en el alto del principal
        ht = trunk.a if vertical else trunk.b
        if dc > ht + 1.0:
            return None
        return corona_zapato_mm(dc), min(corona_zapato_mm(dc), ht)
    hb, wb = (branch.a, branch.b) if vertical else (branch.b, branch.a)
    ht = trunk.a if vertical else trunk.b                 # lado del principal perpendicular al plano del giro
    if hb >= ht - 1.0:
        return None
    return wb, hb


#: Manual de conductos CLIMAVER (Isover, nov. 2021) 6.3.1.2, «Y simétrica y sección rectangular» (r/b0 = 1,5,
#: Q1 = Q0/2): C según A1/A0
Y_SYM_A = (0.5, 1.0)
Y_SYM_C = {"divergente": (0.30, 0.25), "convergente": (0.23, 0.07)}


#: 6.3.1.2, «Derivación a bisel y conducto rectangular», fila θ = 45°: Cd (en derivación) según Vd/Ve
BEVEL45_V = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0)
BEVEL45_C = (0.87, 0.74, 0.63, 0.54, 0.45, 0.38, 0.29, 0.24, 0.23, 0.30, 0.51, 0.76, 1.0)


def zapato_c(v_ratio: float) -> Tuple[float, str]:
    """C del zapato (ramal con la entrada a 45°): la derivación a bisel de 45° del manual de conductos (6.3.1.2),
    interpolada en Vd/Ve. Hipótesis: el manual no da el zapato; es la pieza publicada que más se le parece."""
    x = min(max(v_ratio, BEVEL45_V[0]), BEVEL45_V[-1])
    for i in range(len(BEVEL45_V) - 1):
        if BEVEL45_V[i] <= x <= BEVEL45_V[i + 1]:
            t = (x - BEVEL45_V[i]) / (BEVEL45_V[i + 1] - BEVEL45_V[i])
            c = BEVEL45_C[i] + t * (BEVEL45_C[i + 1] - BEVEL45_C[i])
            break
    out = " (fuera de tabla: valor del extremo)" if x != v_ratio else ""
    return c, (f"{CONDUCTOS_SRC} 6.3.1.2: derivación a bisel de 45°, Vd/Ve {v_ratio:.2f} → C {c:.2f}{out} — "
               "HIPÓTESIS: el manual no da el zapato y es la pieza publicada que más se le parece; sobre la mayor "
               "Pv de entrada y ramal (lado seguro): VERIFICAR")


def y_symmetric_c(a_ratio: float, converging: bool) -> Tuple[float, str]:
    """C de la Y simétrica rectangular del manual de conductos (interpolado en A1/A0 entre 0,5 y 1, sin extrapolar)."""
    kind = "convergente" if converging else "divergente"
    c0, c1 = Y_SYM_C[kind]
    x = min(max(a_ratio, Y_SYM_A[0]), Y_SYM_A[1])
    c = c0 + (c1 - c0) * (x - Y_SYM_A[0]) / (Y_SYM_A[1] - Y_SYM_A[0])
    out = " (fuera de tabla: valor del extremo)" if x != a_ratio else ""
    return c, (f"{CONDUCTOS_SRC} 6.3.1.2: Y simétrica rectangular, flujo {kind}, A1/A0 {a_ratio:.2f} → C {c:.2f}"
               f"{out}; tabla para r/b0 = 1,5 y sobre la Pv del común (lado seguro): VERIFICAR")


def product(key: str) -> dict:
    """Datos del producto (por defecto, Neto)."""
    return PRODUCTS.get(key) or PRODUCTS["neto"]


def _pressure_col(p_pa: float) -> int:
    p = abs(p_pa)
    return 0 if p < 200 else 1 if p <= 400 else 2 if p <= 600 else 3


def reinforcement(a_mm: float, b_mm: float, p_pa: float) -> Optional[float]:
    """Separación máxima de refuerzos perimetrales (mm) según el lado mayor y la presión; None = sin refuerzo."""
    side = max(a_mm, b_mm)
    col = _pressure_col(p_pa)
    for top, seps in REINFORCEMENT:
        if side <= top:
            return seps[col]
    return None


def support_spacing(a_mm: float, b_mm: float) -> float:
    """Distancia máxima entre soportes horizontales (m) según el lado mayor (manual p. 91)."""
    side = max(a_mm, b_mm)
    return 2.40 if side < 900 else 1.80 if side <= 1500 else 1.20


def supports(a_mm: float, b_mm: float, length_m: float) -> Tuple[int, float]:
    """(número de soportes, separación m) de un tramo recto."""
    s = support_spacing(a_mm, b_mm)
    return max(1, math.ceil(length_m / s - 1e-9)), s


def outer_dims(a_mm: float, b_mm: float, e_mm: float) -> Tuple[float, float]:
    """Medidas exteriores del conducto (interior + 2·espesor)."""
    return a_mm + 2 * e_mm, b_mm + 2 * e_mm


def measured_m2(a_mm: float, b_mm: float, e_mm: float, length_m: float) -> float:
    """Medición UNE 92315:2022 cap. 3: perímetro exterior × longitud (tramo por su eje)."""
    ao, bo = outer_dims(a_mm, b_mm, e_mm)
    return 2 * (ao + bo) / 1000 * length_m


def panel_m2(a_mm: float, b_mm: float, e_mm: float, length_m: float) -> float:
    """Panel necesario: perímetro interior + 20 cm (25 mm) o 30 cm (40 mm), por la longitud."""
    extra = 0.30 if e_mm >= 40 else 0.20
    return (2 * (a_mm + b_mm) / 1000 + extra) * length_m


def support_text(sec_label: str, info: dict) -> str:
    """Texto del soporte para listados y BC3."""
    s = f"{info['spacing']:.2f}".replace(".", ",")
    return (f"Soporte CLIMAVER para {sec_label}: perfil en U 15x25 mm de chapa galvanizada 0,8 mm "
            f"y 2 varillas roscadas M4 mínimo, cada {s} m como máximo")


def tapas(res):
    """[(pieza, Ø)] de cada sitio donde el conducto CLIMAVER rectangular sigue en circular con tapa y manguito
    corona (reducción del solver o paso recto de una te)."""
    segs = res.segments
    out = []
    for f in res.fittings.values():
        if f.kind == "reduccion" or (f.kind == "derivacion" and f.path == "recto"):
            si, so = segs.get(f.seg_in), segs.get(f.seg_out)
            if si is not None and so is not None and tapa_corona(si.section, so.section):
                out.append((f, so.section.a))
    return out
