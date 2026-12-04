# SPDX-License-Identifier: GPL-3.0-or-later
"""Velocidad máxima del aire en conductos según el ruido admisible en la sala.

Fuente: ASHRAE, *Duct Systems Design Guide* (H. Behls, 2019), tabla 3-1 (= tabla 8-16),
reproducida de ASHRAE Handbook—HVAC Applications 2019, cap. 49, tabla 8. Solo valores.
Velocidad máxima (fpm) por ubicación del conducto y RC/NC de la sala contigua, para conducto
rectangular y circular; notas: ramales ≈ 80 % y ramales finales a las salidas ≤ 50 %; codos y
otras piezas generan más ruido, reducir en consecuencia.

Cómo lo aplica RedAire (criterios):
* NC intermedio: se toma la fila de NC inmediatamente inferior (más restrictiva); por debajo
  de 25, la de «25 o menos»; por encima de 45, la de 45.
* Oval: columna de rectangular (HIPÓTESIS, del lado de la seguridad).
* Troncal = el camino que sale del equipo siguiendo, en cada nudo, el tramo de más caudal;
  ramal = el resto; ramal final = el tramo que llega a un terminal.
* El límite acústico se combina con las velocidades máximas de la red: manda el menor.
"""
from __future__ import annotations

from typing import Dict, Optional, Tuple

SRC = "ASHRAE Duct Systems Design Guide (2019), tabla 3-1"
FPM = 0.00508            # 1 fpm = 0,00508 m/s

#: ubicación → {NC: (rectangular fpm, circular fpm)}
TABLE: Dict[str, Dict[int, Tuple[float, float]]] = {
    "patinillo": {45: (3500, 5000), 35: (2500, 3500), 25: (1700, 2500)},      # en patinillo o sobre techo de placa
    "techo_registrable": {45: (2500, 4500), 35: (1750, 3000), 25: (1200, 2000)},
    "visto": {45: (2000, 3900), 35: (1450, 2600), 25: (950, 1700)},           # dentro del local
}
LOCATIONS = {
    "patinillo": "En patinillo o sobre falso techo continuo (placa)",
    "techo_registrable": "Sobre falso techo registrable (acústico)",
    "visto": "Visto, dentro del local",
}
BRANCH = 0.80
RUNOUT = 0.50


def row_nc(nc: float) -> int:
    """Fila de la tabla para un NC: la inmediatamente inferior (25, 35 o 45)."""
    return 45 if nc >= 45 else 35 if nc >= 35 else 25


def vmax(nc: float, location: str, shape: str, role: str) -> Tuple[Optional[float], str]:
    """(m/s, fuente) para un tramo. ``role``: troncal | ramal | final. None si no hay criterio."""
    if not nc or location not in TABLE:
        return None, ""
    r = row_nc(nc)
    rect, rnd = TABLE[location][r]
    base = (rnd if shape == "circular" else rect) * FPM
    f = {"troncal": 1.0, "ramal": BRANCH, "final": RUNOUT}.get(role, 1.0)
    pct = f" × {f * 100:.0f} %" if f != 1.0 else ""
    col = "circular" if shape == "circular" else "rectangular"
    v = f"{base * f:.1f}".replace(".", ",")
    return base * f, f"NC {nc:g} (fila {r}), {LOCATIONS[location].lower()}, {col}, {role}{pct}: {v} m/s — {SRC}"


def roles(root: str, children: dict, oriented: dict, node_q: dict, term_nodes: set) -> Dict[str, str]:
    """Papel de cada tramo: troncal (el de más caudal desde el equipo), ramal o final."""
    out: Dict[str, str] = {}
    trunk = set()
    n = root
    while children.get(n):
        sid = max(children[n], key=lambda s: node_q[oriented[s][1]])
        trunk.add(sid)
        n = oriented[sid][1]
    for sid, (a, b) in oriented.items():
        if b in term_nodes and not children.get(b):
            out[sid] = "final"
        elif sid in trunk:
            out[sid] = "troncal"
        else:
            out[sid] = "ramal"
    return out
