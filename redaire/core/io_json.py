# SPDX-License-Identifier: GPL-3.0-or-later
"""Lectura/escritura de redes en JSON (para tests, CLI y sin FreeCAD).

Formato:
{
  "settings": {"shape": "circular", "target_friction": 1.0, ...},
  "lines": [[[x1,y1,z1],[x2,y2,z2]], ...],              # mm
  "terminals": [{"at":[x,y,z], "flow":300, "dp":20, "name":"D1", "kind":"difusor"}],
  "source": {"at":[x,y,z], "name":"UTA", "extra_dp":150, "fan_curve":[[m3h,Pa], ...]}
}
"""
from __future__ import annotations

import json
from dataclasses import fields

from .model import Network, Settings


def network_from_dict(d: dict) -> Network:
    """Construye un Network desde el dict del formato JSON (lines, source, terminals, settings)."""
    names = {f.name for f in fields(Settings)}
    settings = Settings(**{k: v for k, v in d.get("settings", {}).items() if k in names})
    lines = [(tuple(a), tuple(b)) for a, b in d["lines"]]
    net = Network.from_lines(lines, settings)
    for t in d.get("terminals", []):
        net.add_terminal(tuple(t["at"]), t["flow"], t.get("dp", 20.0), t.get("kind", "difusor"),
                         t.get("name", ""), t.get("model", "manual"), t.get("size"), t.get("lwa_max", 35.0))
    s = d.get("source")
    if s:
        net.set_source(tuple(s["at"]), s.get("name", "Ventilador"),
                       [tuple(p) for p in s.get("fan_curve", [])], s.get("extra_dp", 0.0))
    return net


def load_network(path: str) -> Network:
    """Lee un fichero JSON de red (ver examples/oficina.json) y devuelve el Network."""
    with open(path, encoding="utf-8") as f:
        return network_from_dict(json.load(f))
