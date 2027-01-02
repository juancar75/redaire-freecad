# SPDX-License-Identifier: GPL-3.0-or-later
"""Coordenadas de los IFC en el documento: cada plano IFC cae en su sitio y el IFC que sale vuelve al de arquitectura.

Revit, ArchiCAD y los demás programas guardan el origen y el norte de maneras distintas (``core/georef.py``). Aquí:

* al cargar en una planta un IFC **nuevo** se coloca su plano: el primero, junto al origen y sin girar; los demás, sobre los
  que ya hay. Se dice por qué dato ha casado y se avisa si no casa, si las cotas no coinciden o si los pilares no caen
  unos sobre otros;
* si luego se mueve el plano de la planta, van con él las vigas, pilares y locales que salieron del IFC;
* al exportar, el modelo se lleva a las coordenadas del IFC de arquitectura.

Lo que dice el archivo queda en la planta (``CoordenadasIFC``), para exportar aunque el archivo ya no esté.
"""
from __future__ import annotations

import json
import math
import os

import FreeCAD as App

from ..core import dxf, georef

PROP = "CoordenadasIFC"
TOL = 10.0               # mm: plantas del mismo IFC que ya no están donde las pone el archivo


def datos(floor) -> dict:
    """Lo guardado en la planta: {"marco", "elevacion", "centro", "objetos"} (vacío si su plano no es un IFC)."""
    if (getattr(floor, "TipoPlano", "") or "") != "IFC":
        return {}
    try:
        return json.loads(getattr(floor, PROP, "") or "{}")
    except ValueError:
        return {}


def _guarda(floor, d: dict) -> None:
    if not hasattr(floor, PROP):
        floor.addProperty("App::PropertyString", PROP, "RedAire",
                          "Origen, norte y unidades del IFC de la planta (JSON); lo usa la exportación a IFC")
        try:
            floor.setEditorMode(PROP, 2)
        except Exception:
            pass
    setattr(floor, PROP, json.dumps(d, ensure_ascii=False))


def pose(floor, elevacion=None) -> georef.Pose:
    """Del archivo de la planta al modelo, tal como está colocada ahora (sin su escala)."""
    from . import floors as fl
    x, y = dxf.place_point((0.0, 0.0), **fl.placement_args(floor))
    return georef.Pose(float(floor.Giro), x, y, 0.0 if elevacion is None else float(floor.Cota) - float(elevacion))


def _escala_1(floor) -> bool:
    return abs((floor.Escala or 1.0) - 1.0) < 1e-6


def _referencia(f):
    """(Referencia, si se sabe la cota de su suelo en el archivo) de una planta con plano IFC, o None."""
    from . import floors as fl
    t = fl.template_of(f)
    if t is None or (getattr(f, "TipoPlano", "") or "") != "IFC" or not _escala_1(f):
        return None
    d = datos(f)
    try:                                           # plantas de versiones anteriores: se mira en su archivo
        marco = georef.Marco.de_dict(d["marco"]) if d.get("marco") else georef.leer(f.ArchivoDXF)
        if "centro" in d:
            if d["centro"] is None:                # plano sin nada que cortar: no sirve de referencia
                return None
            centro = pose(f).aplica(d["centro"])
        else:
            b = t.Shape.BoundBox
            centro = ((b.XMin + b.XMax) / 2.0, (b.YMin + b.YMax) / 2.0)
    except Exception:
        return None
    z = d.get("elevacion")
    return georef.Referencia(marco, pose(f, z), centro, f.Label), z is not None


def _centro(d):
    """Centro del plano en las coordenadas del archivo (None si no tiene nada)."""
    pts = [p for pls in d.layers.values() for pl in pls for p in pl]
    if not pts:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0


def coloca(floor, path: str, d, plan, opts: dict) -> None:
    """Antes de dibujar el plano IFC: lo coloca si el archivo es nuevo en la planta (o ha cambiado de coordenadas), guarda su
    marco y deja lo que hay que decir en ``d.coordenadas`` y los avisos en ``d.warnings``."""
    from . import floors as fl
    m = plan.marco
    antes = datos(floor)
    viejo = antes.get("marco") or {}
    ahora = m.a_dict()
    mismo = path == floor.ArchivoDXF
    cambiado = mismo and bool(viejo) and any(viejo.get(k) != ahora[k] for k in ("sitio", "mapa"))
    otra_planta = mismo and opts.get("planta_guid") != fl.plan_options(floor).get("planta_guid")
    c = _centro(d)
    guardado = {"marco": ahora, "elevacion": plan.elevation, "centro": c}
    c = c or (m.sitio.x, m.sitio.y)
    d.warnings.extend(m.avisos)
    if mismo and not cambiado and not otra_planta:
        if antes.get("objetos"):
            guardado["objetos"] = antes["objetos"]
        _guarda(floor, guardado)
        return
    propia = _referencia(floor)
    otras = [r for r in (_referencia(f) for f in fl.floors(floor.Document) if f is not floor) if r]
    otras.sort(key=lambda r: r[0].marco.a_dict() != ahora)          # antes, las del mismo archivo
    if not mismo or cambiado:
        e = None
        for r in ([propia] if propia else []) + otras:
            x = georef.encaja(m, c, r[0])
            if x.por != "nada":
                e = x
                break
        if e is None:
            e = georef.encaja(m, c, otras[0][0] if otras else None)
        if cambiado:
            d.warnings.append("Este IFC ha cambiado de coordenadas desde la última vez: lo he vuelto a colocar.")
        ox, oy = round(c[0]), round(c[1])
        floor.Escala, floor.Giro = 1.0, e.pose.giro % 360.0
        floor.OrigenX, floor.OrigenY = ox, oy
        floor.DesplazamientoX, floor.DesplazamientoY = e.pose.aplica((ox, oy))
        guardado["objetos"] = [floor.Giro, *_xy(floor)]             # los de antes no se mueven: el edificio es el mismo
        d.coordenadas = f"Coordenadas: {m.frase()}."
        if e.por == "nada":
            d.warnings.append(e.texto)
        elif e.por == "primero":
            if math.hypot(m.sitio.x, m.sitio.y) > georef.LEJOS:
                d.coordenadas += (" Aquí lo pongo junto al origen y sin girar, para dibujar con precisión; el IFC que exportes "
                                  "volverá a sus coordenadas.")
        else:
            d.coordenadas += f" {e.texto}"
    elif antes.get("objetos"):
        guardado["objetos"] = antes["objetos"]
    _guarda(floor, guardado)
    for r, con_cota in otras:                                       # ¿y las cotas de los dos archivos?
        x = georef.encaja(m, c, r)
        if con_cota and x.por != "nada":
            aviso = georef.aviso_cota(x.pose.z + plan.elevation, float(floor.Cota), floor.Label, r.nombre)
            if aviso:
                d.warnings.append(aviso)
            break


def _kw(floor):
    from . import floors as fl
    return fl.placement_args(floor)


def _xy(floor) -> tuple:
    return dxf.place_point((0.0, 0.0), **_kw(floor))


# ------------------------------------------------------------------ vigas, pilares y locales del IFC
def objetos_en(floor) -> None:
    """Apunta que los objetos del IFC de la planta están donde su plano."""
    d = datos(floor)
    if d:
        d["objetos"] = [float(floor.Giro), *_xy(floor)]
        _guarda(floor, d)


def lleva_objetos(floor) -> int:
    """Si el plano se ha movido, mueve igual lo que salió de él (con los retoques del técnico). Devuelve cuántos."""
    d = datos(floor)
    if not d.get("objetos") or not _escala_1(floor):
        return 0
    era = georef.Pose(*d["objetos"])
    rel = pose(floor).por(era.inversa())
    if abs(rel.giro) < 1e-6 and math.hypot(rel.x, rel.y) < 0.01:
        return 0
    n = 0
    for o in floor.Document.Objects:
        if getattr(o, "OrigenIFC", "") and getattr(o, "Planta", "") == floor.Label and hasattr(o, "Puntos"):
            o.Puntos = [App.Vector(*rel.aplica((p.x, p.y)), p.z) for p in o.Puntos]
            o.Proxy.execute(o)
            n += 1
    objetos_en(floor)
    return n


def aviso_pilares(floor) -> str:
    """Aviso si los pilares de la planta no caen sobre los de las demás ("" si cuadran o no se puede saber)."""
    from . import alinear_tool as at
    from ..core import alinear as al
    try:
        plantas = at.con_plano(floor.Document)
        if floor not in plantas or len(plantas) < 2:
            return ""
        r = [at.rasgos_de(f) for f in plantas]
        i = plantas.index(floor)
        base = next((j for j in sorted(range(len(r)), key=lambda j: -len(r[j].pilares)) if j != i), 0)
        p = al.alinear_todas(r, [at.actual(f) for f in plantas], base)[i]
    except (OSError, ValueError):
        return ""
    if p.estado == "dudosa":
        return (f"No veo claro que los pilares de {floor.Label} caigan sobre los de {plantas[base].Label}: compruébalo con "
                "«Alinear solas las plantas…».")
    if p.estado != "clara":
        return ""
    mm = al.desplazamiento(r[i], at.actual(floor), p.opciones[0])
    return (f"Ojo: los pilares de {floor.Label} no caen sobre los de {plantas[base].Label} (unos {mm:.0f} mm). Míralo con "
            "«Alinear solas las plantas…».")


# ------------------------------------------------------------------ exportar
def de_exportacion(doc) -> tuple:
    """(datos para georef.escribe o None, frase para el técnico)."""
    from . import floors as fl
    from .openbim import project_info
    con = [(f, datos(f)) for f in fl.floors(doc)]
    con = [(f, d) for f, d in con if d.get("marco") and d.get("elevacion") is not None]
    if not con:
        return None, ""
    if any(not _escala_1(f) for f, _ in con):
        con = [(f, d) for f, d in con if _escala_1(f)]
        if not con:
            return None, ("Ojo: el plano IFC está reescalado, así que el IFC sale con el origen del modelo y no con el de "
                          "arquitectura.")
    arq = project_info(doc).get("fichero")
    f, d = next(((f, d) for f, d in con if f.ArchivoDXF == arq), con[0])
    p = pose(f, d["elevacion"]).inversa()
    frase = f"Coordenadas: las mismas que «{os.path.basename(f.ArchivoDXF)}», así que los dos se abren uno sobre otro."
    mal = []
    for g, e in con:
        if g is f or g.ArchivoDXF != f.ArchivoDXF:
            continue
        q = pose(g, e["elevacion"])
        c = (g.OrigenX, g.OrigenY)
        a = p.aplica(q.aplica(c))
        sep = max(math.hypot(a[0] - c[0], a[1] - c[1]), abs(q.z + p.z))
        if sep > TOL:
            mal.append(f"{g.Label} ({sep:.0f} mm)")
    if mal:
        frase += (f" Ojo: cuadra con {f.Label}, pero estas plantas están aquí a otra distancia o cota que en ese archivo: "
                  f"{', '.join(mal)}.")
    return {"pose": {"giro": p.giro, "x": p.x, "y": p.y, "z": p.z}, "marco": d["marco"]}, frase
