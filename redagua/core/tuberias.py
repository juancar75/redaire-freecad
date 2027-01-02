# SPDX-License-Identifier: GPL-3.0-or-later
"""Las tuberías de una bomba de calor y de sus fancoils como líneas con su diámetro, para quien tenga que mirar por dónde pasan (los sectores de incendio).
Solo lee los inventarios ya calculados. Sin FreeCAD."""
from typing import List, Tuple

Linea = Tuple[str, List[tuple], float]


def lineas(inventarios) -> List[Linea]:
    """[(código y nombre, [puntos], Ø exterior en mm con su aislamiento)] de los tubos y los desagües."""
    out: List[Linea] = []
    for v in inventarios:
        grueso = {}                                  # {tramo: grueso mayor de su coquilla}
        for p in v.piezas:
            if p.tipo.startswith("aislante|"):
                t = str(p.datos.get("Tramo", ""))
                grueso[t] = max(grueso.get(t, 0.0), float(p.datos.get("Grueso_mm") or 0.0))
        for p in v.piezas:
            if p.tipo.split("|")[0] not in ("tuberia", "desague") or len(p.geo.get("eje") or []) < 2:
                continue
            radios = [s[2] for s in p.geo.get("solidos", []) if s[0] == "tubo"]
            d = 2 * max(radios) if radios else 0.0
            out.append((f"{p.codigo} ({p.nombre})", [tuple(q) for q in p.geo["eje"]], d + 2 * grueso.get(p.codigo, 0.0) if d else 0.0))
    return out
