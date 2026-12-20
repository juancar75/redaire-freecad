# SPDX-License-Identifier: GPL-3.0-or-later
"""Elementos del documento que van al plano DXF además de los conductos (ver ``core/plan_extras.py``)."""
from __future__ import annotations

import FreeCAD as App

from ..core import plan_extras as px
from . import objects


def _xy(o):
    b = o.Placement.Base
    return (float(b.x), float(b.y)), float(b.z)


def _edges_xy(shape):
    """Líneas en planta de las aristas de una forma (curvas discretizadas)."""
    out = []
    for e in getattr(shape, "Edges", []) or []:
        try:
            pts = e.discretize(12)
        except Exception:
            pts = [v.Point for v in e.Vertexes]
        if len(pts) >= 2:
            out.append([(float(p.x), float(p.y)) for p in pts])
    return out


def _min_z(shape, default=0.0):
    try:
        return float(shape.BoundBox.ZMin)
    except Exception:
        vs = [v.Point.z for v in getattr(shape, "Vertexes", [])]
        return min(vs) if vs else default


def _data(*parts) -> str:
    return ", ".join(str(p) for p in parts if p not in (None, "", 0, 0.0, "-"))


def collect(doc, layers=None, scale: float = 1.0):
    """[Extra] del documento. ``layers``: capas a incluir (None = las que van por defecto)."""
    want = set(layers) if layers is not None else {k for k, _n, on in px.LAYER_CHOICES if on}
    out = []

    def add(e):
        if e.layer in want:
            out.append(e)

    for o in doc.Objects:
        t = objects.proxy_type(o)
        name = o.Name
        try:
            if t == "RedAire_GarageZone" and len(getattr(o, "Puntos", []) or []) >= 3:
                pts = [(v.x, v.y) for v in o.Puntos]
                add(px.Extra("zona", float(o.Puntos[0].z), [pts], data=f"{getattr(o, 'Area', 0):.0f} m²"))
            elif t == "RedAire_Room" and len(getattr(o, "Puntos", []) or []) >= 3:
                pts = [(v.x, v.y) for v in o.Puntos]
                cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
                add(px.Extra("local", float(o.Puntos[0].z), [pts], at=(cx, cy), mark=o.Label,
                             data=_data(getattr(o, "Tipo", ""), f"{getattr(o, 'Area', 0):.1f} m²",
                                        f"{getattr(o, 'CaudalExigido', 0):.0f} m³/h"
                                        if getattr(o, "CaudalExigido", 0) else "")))
            elif t == "RedAire_FanRoom" and len(getattr(o, "Puntos", []) or []) >= 3:
                pts = [(v.x, v.y) for v in o.Puntos]
                cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
                add(px.Extra("local", float(getattr(o, "Suelo", 0.0)), [pts], at=(cx, cy), mark=o.Label,
                             data=_data("Sala-plenum de humos " + _plenum_fire(o) if getattr(o, "Plenum", False)
                                        else "Sala de ventiladores", f"{getattr(o, 'Area', 0):.1f} m²",
                                        f"h {getattr(o, 'AlturaLibre', 0):.0f} mm")))
            elif t == "RedAire_DwellingRoom" and len(getattr(o, "Puntos", []) or []) >= 3:
                pts = [(v.x, v.y) for v in o.Puntos]
                cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
                q = (f"adm {getattr(o, 'CaudalAdmision', 0):g} l/s" if getattr(o, "CaudalAdmision", 0) else "") + \
                    (f"ext {getattr(o, 'CaudalExtraccion', 0):g} l/s" if getattr(o, "CaudalExtraccion", 0) else "")
                add(px.Extra("local_vivienda", float(o.Puntos[0].z), [pts], at=(cx, cy), mark=o.Label,
                             data=_data(f"Vivienda {getattr(o, 'Vivienda', '')}", q, getattr(o, "Abertura", ""))))
            elif t == "RedAireVMC_Recinto" and len(getattr(o, "Puntos", []) or []) >= 3:   # banco RedAire VMC
                pts = [(v.x, v.y) for v in o.Puntos]
                cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
                add(px.Extra("local_vivienda", float(o.Puntos[0].z), [pts], at=(cx, cy), mark=o.Label,
                             data=_data(f"Vivienda {getattr(o, 'Vivienda', '')}", getattr(o, "Funcion", ""),
                                        f"{getattr(o, 'Area', 0):.1f} m²",
                                        f"imp {getattr(o, 'CaudalImpulsion', 0):g} l/s"
                                        if getattr(o, "CaudalImpulsion", 0) else "",
                                        f"ext {getattr(o, 'CaudalExtraccion', 0):g} l/s"
                                        if getattr(o, "CaudalExtraccion", 0) else "")))
            elif t == "RedAire_Structure" and len(getattr(o, "Puntos", []) or []) >= 3:
                kind = "pilar" if getattr(o, "Tipo", "viga") == "pilar" else "viga"
                add(px.Extra(kind, float(getattr(o, "Suelo", 0.0)), [[(v.x, v.y) for v in o.Puntos]]))
            elif t == "RedAire_CODetector":
                c, z = _xy(o)
                kind = objects.co_element(o)
                kind = kind if kind in px.KINDS else "detector"
                gases = str(getattr(o, "Gases", "") or "")
                add(px.Extra(kind, z, px.symbol(kind, c, scale), at=c, mark=o.Label,
                             data=_data(gases if kind == "detector" else "", getattr(o, "Modelo", ""))))
            elif t == "RedAire_FanPanel":
                c, z = _xy(o)
                kind = "bomberos" if getattr(o, "TipoCuadro", "mando") == "bomberos" else "cuadro"
                add(px.Extra(kind, z, px.symbol(kind, c, scale), at=c, mark=o.Label,
                             data=_data(getattr(o, "Modelo", ""))))
            elif t == "RedAire_NaturalOpening":
                c, z = _xy(o)
                add(px.Extra("natural", z, px.symbol("natural", c, scale), at=c, mark=o.Label,
                             data=_data(getattr(o, "ModeloRejilla", ""), getattr(o, "Medida", ""))))
            elif t == "RedAire_Source":
                c, z = _xy(o)
                bb = getattr(getattr(o, "Shape", None), "BoundBox", None)
                poly = ([[(bb.XMin, bb.YMin), (bb.XMax, bb.YMin), (bb.XMax, bb.YMax), (bb.XMin, bb.YMax)]]
                        if bb is not None and getattr(bb, "XLength", 0) > 1 else px.symbol("equipo", c, scale))
                add(px.Extra("equipo", z, poly, at=c, mark=o.Label,
                             data=_data(getattr(o, "Modelo", "") or getattr(o, "Catalogo", ""),
                                        getattr(o, "TemperaturaHumos", ""))))
            elif t == "RedAire_ExtraLoss":
                c, z = _xy(o)
                sil = getattr(o, "Silenciador", "no") not in ("no", "")
                kind = "silenciador" if sil else "compuerta"
                add(px.Extra(kind, z, px.symbol(kind, c, scale), at=c, mark=o.Label,
                             data=_data(getattr(o, "Silenciador", "") if sil else "")))
            elif t == "RedAire_NoisePoint":
                c, z = _xy(o)
                lim = float(getattr(o, "LimiteDBA", 0) or 0)
                add(px.Extra("ruido", z, px.symbol("ruido", c, scale), at=c, mark=o.Label,
                             data=_data(f"{getattr(o, 'NivelDBA', 0):.0f} dB(A)"
                                        + (f" / límite {lim:.0f}" if lim else ""), getattr(o, "Estado", ""))))
            elif t == "RedAire_FittingChoice":
                c, z = _xy(o)
                add(px.Extra("pieza", z, px.symbol("pieza", c, scale), at=c, mark=o.Label,
                             data=_data(getattr(o, "Pieza", ""))))
            elif hasattr(o, "Forjados") and hasattr(o, "CotaCubierta") and getattr(o, "Shape", None) is not None:
                v = o.Shape.Vertexes[-1].Point                 # boca de expulsión: radio de 3 m en la cubierta
                c = (v.x, v.y)
                add(px.Extra("boca", float(o.CotaCubierta),
                             [px.circle(c, 3000.0, 48)] + px.symbol("detector", c, scale), at=c, mark=o.Label,
                             data=_data(f"boca a {(v.z - o.CotaCubierta) / 1000:.1f} m sobre la cubierta",
                                        "radio 3 m (HS 3, 3.2.1.4)")))
            elif name.startswith("Voronoi_") and getattr(o, "Shape", None) is not None:
                add(px.Extra("zona_extraccion", _min_z(o.Shape), _edges_xy(o.Shape), closed=False))
            elif name.startswith(("DeteccionBien_", "DeteccionHuecos_")) and getattr(o, "Shape", None) is not None:
                add(px.Extra("zona_deteccion", _min_z(o.Shape), _edges_xy(o.Shape), closed=False))
            elif name.startswith("CFD") and o.TypeId == "Part::Feature" and getattr(o, "Shape", None) is not None:
                add(px.Extra("cfd", _min_z(o.Shape), _edges_xy(o.Shape), closed=False))
        except Exception:                      # un objeto raro no para el plano
            continue
    try:                                       # tramos con conducto EI o foseado
        from .fire_duct_tool import plan_extras
        for e in plan_extras(doc, scale):
            add(e)
    except Exception as e:
        App.Console.PrintWarning(f"RedAire: conductos EI en el plano: {e}\n")
    return out


def _plenum_fire(room) -> str:
    """Resistencia de la sala-plenum: EI t si es sector, si no E300 60 (DB-SI SI 3-8 c)."""
    sec = str(getattr(room, "Sector", "") or "")
    return sec if sec[:2].upper() == "EI" else "E300 60"
