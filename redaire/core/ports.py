# SPDX-License-Identifier: GPL-3.0-or-later
"""Puertos de conexión de cada elemento BIM y qué puerto se une con cuál (sin FreeCAD).

Para el IFC (IfcDistributionPort + IfcRelConnectsPorts) cada elemento tiene puertos en sus
bocas, y en cada nudo de la red se encadenan así (orientación de la red: desde el equipo):

    nudo con una salida:  tramo entrante ─ [codo] ─ [reducción] ─ tramo saliente
    derivación:           tramo entrante ─ te ─ [reducción] ─ paso recto
                                            └──────────────── ramal (boca en la pared de la te)
    extremo:              tramo entrante ─ terminal
    raíz:                 ventilador (o recuperador) ─ primer tramo

Nombres de puerto: «a» = boca del lado del equipo, «b» = la otra; ramales de la te «r1, r2…».
Sentido del aire (FlowDirection de IFC): en impulsión y expulsión el aire sale del equipo,
así que «a» es entrada (SINK) y «b» salida (SOURCE); en retorno, extracción y admisión va
hacia el equipo y se invierten. El terminal tiene un puerto «a» y el ventilador uno «b».
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .geom3d import elbow_end
from .model import POSITIVE_SYSTEMS

Key = Tuple


@dataclass
class Port:
    """Boca de un elemento: nombre, sentido del aire y posición (mm)."""
    name: str
    direction: str               # SOURCE | SINK
    point: Tuple[float, float, float]


@dataclass
class PortPlan:
    """Puertos por elemento y conexiones entre ellos."""
    ports: Dict[Key, List[Port]] = field(default_factory=dict)
    links: List[Tuple[Key, str, Key, str]] = field(default_factory=list)
    root: Optional[Tuple[Key, str, Tuple[float, float, float]]] = None   # dónde se conecta el equipo
    notes: List[str] = field(default_factory=list)


def _dir(name: str, positive: bool) -> str:
    """SOURCE/SINK de un puerto según su nombre y el sentido del aire de la red."""
    out_side = name != "a"
    return "SOURCE" if out_side == positive else "SINK"


def plan_ports(net, res, plan3d, settings, has_fan: bool) -> PortPlan:
    """Puertos y conexiones de una red ya calculada y con su plan 3D."""
    pp = PortPlan()
    positive = settings.system in POSITIVE_SYSTEMS
    pos = {nid: n.xyz for nid, n in net.nodes.items()}
    segs = plan3d.segments

    def add(key, name, point):
        pp.ports.setdefault(key, []).append(Port(name, _dir(name, positive), tuple(point)))

    for sid, sg in segs.items():
        add(("seg", sid), "a", sg.start)
        add(("seg", sid), "b", sg.end)
    by_node: Dict[str, list] = {}
    for i, f in enumerate(plan3d.fittings):
        key = ("fit", i)
        by_node.setdefault(f.node, []).append((key, f))
        add(key, "a", f.start)
        if f.kind == "codo":
            add(key, "b", elbow_end(f))
        else:
            add(key, "b", f.end)
        for j, (_, pt) in enumerate(getattr(f, "branch_starts", []), 1):
            add(key, f"r{j}", pt)

    rs = res.segments
    into = {s.n_to: sid for sid, s in rs.items() if sid in segs}
    outs: Dict[str, List[str]] = {}
    for sid, s in rs.items():
        if sid in segs:
            outs.setdefault(s.n_from, []).append(sid)
    terms_at: Dict[str, List[str]] = {}
    for tid, t in res.terminals.items():
        terms_at.setdefault(t.node, []).append(tid)

    def link(k1, p1, k2, p2):
        pp.links.append((k1, p1, k2, p2))

    for node, sin in into.items():
        chain = [(("seg", sin), "b")]           # último puerto libre de la cadena
        fits = by_node.get(node, [])
        body = next(((k, f) for k, f in fits if f.kind == "derivacion"), None)
        children = outs.get(node, [])
        if body is not None:
            bk, bf = body
            link(*chain[-1], bk, "a")
            branch_segs = {so: j for j, (so, _) in enumerate(bf.branch_starts, 1)}
            for so in children:
                if so in branch_segs:
                    link(bk, f"r{branch_segs[so]}", ("seg", so), "a")
                else:                            # paso recto, con reducción si la hay
                    red = next((k for k, f in fits if f.kind == "reduccion"), None)
                    if red is not None:
                        link(bk, "b", red, "a")
                        link(red, "b", ("seg", so), "a")
                    else:
                        link(bk, "b", ("seg", so), "a")
        elif children:
            last = chain[-1]
            for kind in ("compuerta", "codo", "reduccion"):
                k = next((k for k, f in fits if f.kind == kind), None)
                if k is not None:
                    link(*last, k, "a")
                    last = (k, "b")
            link(*last, ("seg", children[0]), "a")
        for tid in terms_at.get(node, []):
            if children:
                pp.notes.append(f"Terminal {res.terminals[tid].name} a mitad de tramo: sin puerto conectado")
                continue
            add(("term", tid), "a", pos[node])
            emb = next((k for k, f in fits if f.kind == "embocadura"), None)
            if emb is not None:                     # conducto -> embocadura -> rejilla
                link(("seg", sin), "b", emb, "a")
                link(emb, "b", ("term", tid), "a")
            else:
                link(("seg", sin), "b", ("term", tid), "a")

    root = net.source.node if net.source else None
    first = outs.get(root, [])
    if first:
        pt = segs[first[0]].start
        pp.root = (("seg", first[0]), "a", pt)
        if has_fan:
            add(("fan",), "b", pt)
            link(("fan",), "b", ("seg", first[0]), "a")
            pp.root = (("fan",), "b", pt)
        if len(first) > 1:
            pp.notes.append("Del equipo salen varios tramos: solo el primero queda conectado por puerto")
    return pp


def key_id(tag: str, key: Key) -> str:
    """Identificador único de un elemento en el modelo: '<red>:seg:T3', '<red>:fit:2'..."""
    return ":".join([tag] + [str(k) for k in key])


def encode(pp: PortPlan, tag: str) -> Dict[Key, Dict[str, str]]:
    """Propiedades 'IdRedAire', 'Puertos' y 'Conexiones' (texto) para cada elemento."""
    out: Dict[Key, Dict[str, str]] = {}
    for key, ports in pp.ports.items():
        out[key] = {"IdRedAire": key_id(tag, key),
                    "Puertos": ";".join(f"{p.name},{p.direction},{p.point[0]:.1f},{p.point[1]:.1f},{p.point[2]:.1f}"
                                        for p in ports),
                    "Conexiones": ""}
    for k1, p1, k2, p2 in pp.links:
        for a, pa, b, pb in ((k1, p1, k2, p2), (k2, p2, k1, p1)):
            if a in out:
                c = out[a]["Conexiones"]
                out[a]["Conexiones"] = (c + ";" if c else "") + f"{pa}>{key_id(tag, b)}#{pb}"
    return out
