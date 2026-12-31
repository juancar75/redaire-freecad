# SPDX-License-Identifier: GPL-3.0-or-later
"""GlobalId de IFC estables: el mismo elemento conserva su GlobalId de una exportación a otra (lo que permite
comparar versiones, enlazar incidencias BCF y que el coordinador BIM no vea «todo nuevo» en cada entrega).

GlobalId = UUID v5 (espacio de nombres propio de RedAire) de «documento | red | identidad del elemento»,
comprimido a 22 caracteres con el alfabeto de IFC (como ifcopenshell.guid.compress). La identidad no usa los
números de tramo (se renumeran al calcular): un tramo es la pareja de puntos de sus nudos (redondeados a
10 mm), una pieza su nudo y su tipo, un terminal o un equipo su objeto de FreeCAD.
"""
from __future__ import annotations

import uuid
from typing import Dict, Tuple

# Dirección antigua del repositorio, a propósito: de ella salen los GlobalId; cambiarla cambiaría todos los IFC.
NS = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/juancar75/redaire-freecad")   # espacio de RedAire
_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"


def compress(hex32: str) -> str:
    """UUID (32 hex) → GlobalId IFC de 22 caracteres."""
    n = int(hex32.replace("-", ""), 16)
    out = []
    for _ in range(22):
        out.append(_CHARS[n % 64])
        n //= 64
    return "".join(reversed(out))


def expand(g: str) -> str:
    """GlobalId IFC de 22 caracteres → UUID (32 hex)."""
    n = 0
    for c in g:
        n = n * 64 + _CHARS.index(c)
    return f"{n:032x}"


def stable(*parts: str) -> str:
    """GlobalId estable de las partes dadas."""
    return compress(uuid.uuid5(NS, "|".join(str(p) for p in parts)).hex)


def _pt(xyz, step: float = 10.0) -> str:
    return ",".join(str(int(round(c / step))) for c in xyz)


def element_tokens(net, res, pl, term_objects: Dict[str, str] = None) -> Dict[tuple, str]:
    """Identidad estable de cada elemento de la red (clave del cálculo → texto)."""
    term_objects = term_objects or {}
    out = {}
    for sid, sr in res.segments.items():
        a, b = net.nodes[sr.n_from].xyz, net.nodes[sr.n_to].xyz
        out[("seg", sid)] = f"seg:{_pt(a)}>{_pt(b)}"
        out[("ins", sid)] = out[("seg", sid)] + ":aislamiento"
    seen: Dict[Tuple[str, str], int] = {}
    for i, f in enumerate(getattr(pl, "fittings", []) or []):
        node = net.nodes.get(f.node) if hasattr(net.nodes, "get") else None
        where = _pt(node.xyz) if node is not None else f"n{f.node}"
        k = (where, f.kind)
        seen[k] = seen.get(k, 0) + 1
        out[("fit", i)] = f"fit:{f.kind}:{where}:{seen[k]}"
    for tid, t in res.terminals.items():
        out[("term", tid)] = f"term:{term_objects.get(t.name, t.name or tid)}"
    return out
