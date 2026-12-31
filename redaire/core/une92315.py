# SPDX-License-Identifier: GPL-3.0-or-later
"""Medición UNE 92315:2022: conductos aislantes (CLIMAVER) y aislamiento de conductos metálicos.

Solo valores y cláusulas (la norma no se guarda en el repositorio):

* Todo se mide por la **cara exterior del aislamiento** (cap. 3 y 4).
* Cap. 3, conductos de material aislante (CLIMAVER): tramo recto, codos y reducciones
  S = 2·(a+b)·L; codo rectangular L = L1+L2+L3 por la cara exterior (fig. 3); reducción con la
  sección mayor en toda su longitud (fig. 4); injertos y tes S = 2(a1+b1)·L1 + 2(a2+b2)·L2 con
  L2 hasta la cara exterior OPUESTA del conducto principal (así lo acota la fig. 5); pantalón, suma de las tres secciones.
* Cap. 4, aislamiento de conductos metálicos: recto S = 2·(a+b)·L, circular S = Pm·L; codos
  S = P·L con L la longitud mayor del arco (4.3); reducciones S = (Pm·L)·1,4 con Pm en la mitad
  (4.4); injertos y tes S = P1·L1 + P2·L2 con L2 hasta el eje del principal (4.5); pantalón ×1,4
  (4.6, con los ejes del común y de las piernas + 40 %); superficies irregulares, cajeados y tolvas: recargo
  del 40 %. En CLIMAVER la te se dibuja como el injerto recto de la fig. 5 (no con los codos de la bifurcación
  de chapa de la UNE 100716) y el codo que cambia de medida, como codo y reducción aparte (3.2 y 3.3).

Cómo lo aplica RedAire: cada tramo se mide por su eje entre nudos (perímetro exterior del
aislamiento × longitud) y las piezas añaden lo que la norma cuenta de más o de menos respecto
del eje. Criterios propios (la norma no los fija): largo de reducción (``une100716`` /
``une100717`` ``reduction_length``), radio de codo (``fittings.rect_elbow_rw`` o R/D del codo
circular) y reparto de la reducción, entera en el tramo que sale, como se dibuja. El injerto atraviesa el ancho
del principal si es horizontal y el alto si es una bajada o subida.

La norma no da fórmula para las tapas de los finales de conducto ni para la cara a 45° del zapato: no se suman.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List

UNE = "UNE 92315:2022"


@dataclass
class Line:
    """Superficie de una pieza que se suma (o resta) a la medición por ejes."""
    ref: str          # id de la pieza
    seg: str          # tramo al que se imputa
    kind: str
    m2: float
    note: str


def ext_perimeter_m(sec, e_mm: float) -> float:
    """Perímetro exterior del aislamiento (m)."""
    if sec.shape == "circular":
        return math.pi * (sec.a + 2 * e_mm) / 1000
    return 2 * (sec.a + (sec.b or sec.a) + 4 * e_mm) / 1000


def mode(duct_type: str) -> str:
    """'aislante' (cap. 3), 'aislamiento' (cap. 4) o '' (no se mide por esta norma)."""
    return {"climaver": "aislante", "aislado_exterior": "aislamiento"}.get(duct_type, "")


def _zapato(net, res, f, si, so):
    """(ancho, alto) del ramal si la derivación es un zapato de CLIMAVER (como lo dibuja core/geom3d)."""
    if net is None:
        return None
    at = [x for x in res.fittings.values() if x.node == f.node and x.kind == "derivacion"]
    if not any(x.path == "recto" for x in at) and len(at) < 2:
        return None              # zapato con paso recto, o te al final del principal (dos ramales o más)
    from .climaver import zapato_dims
    pos = {nid: n.xyz for nid, n in net.nodes.items()}

    def unit(sr):
        a, b = pos.get(sr.n_from), pos.get(sr.n_to)
        if a is None or b is None:
            return None
        v = [b[i] - a[i] for i in range(3)]
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return tuple(x / n for x in v)
    u_in, d = unit(si), unit(so)
    if u_in is None or d is None:
        return None
    from .termgeo import neck_along
    return zapato_dims(si.section, so.section, u_in, d, neck_along(net, res.segments, so.id))


def _vertical(net, sr) -> bool:
    """¿El tramo es una bajada o subida? (sin posiciones: no)."""
    if net is None or sr.n_from not in net.nodes or sr.n_to not in net.nodes:
        return False
    a, b = net.nodes[sr.n_from].xyz, net.nodes[sr.n_to].xyz
    return abs(b[2] - a[2]) > 0.7 * (math.dist(a, b) or 1.0)


def _bajada(net, si, so) -> bool:
    """¿El injerto ``so`` atraviesa el alto del principal ``si`` (bajada o subida desde un conducto horizontal)?"""
    return _vertical(net, so) and not _vertical(net, si) and si.section.shape != "circular"


def _lado(net, si, so) -> float:
    """Lado interior (mm) del principal que atraviesa el injerto."""
    return (si.section.b or si.section.a) if _bajada(net, si, so) else si.section.a


def fitting_lines(res, duct_type: str, cfg: dict, net=None) -> List[Line]:
    """Correcciones por pieza respecto de la medición por ejes (``net``: posiciones de los nudos, para el
    zapato de CLIMAVER)."""
    m = mode(duct_type)
    if not m:
        return []
    from .une_en1506 import rect_elbow_center_radius_mm
    segs = res.segments
    rw = cfg.get("fittings", {}).get("rect_elbow_rw", 1.0)
    out: List[Line] = []
    c = lambda x: f"{x:.2f}".replace(".", ",")
    tes_t: dict = {}                     # te en T sin zapatos: el que llega se abre a los dos lados
    for f in res.fittings.values():
        if f.kind == "derivacion":
            tes_t.setdefault(f.node, []).append(f)
    tes_t = {n: fs for n, fs in tes_t.items()
             if len(fs) > 1 and not any(x.path == "recto" or x.subtype == "zapato" for x in fs)}
    for f in res.fittings.values():
        so, si = segs.get(f.seg_out), segs.get(f.seg_in)
        if m == "aislante" and f.kind == "derivacion" and f.path == "ramal" and so is not None and \
                so.section is not None and so.section.shape == "circular" and si is not None and si.section is not None:
            # salida circular a un difusor (manual CLIMAVER 3.3): zapato cuadrado de CLIMAVER con tapa y manguito
            # corona; el ramal circular no es CLIMAVER, así que el zapato se mide entero aquí
            zd = _zapato(net, res, f, si, so)
            if zd is not None:
                from .climaver import CORONA_SRC, ZAPATO_MM
                e = si.insulation_mm or 25.0
                lz = ZAPATO_MM / 1000
                w, h = (zd[0] + 2 * e) / 1000, (zd[1] + 2 * e) / 1000
                side = (_lado(net, si, so) + 2 * e) / 1000
                m2 = 2 * (w + h) * (lz + side)
                out.append(Line(f.id, so.id, "zapato", m2,
                                f"{UNE} 3.4 por la cara exterior: zapato {zd[0]:.0f}x{zd[1]:.0f} para el "
                                f"manguito corona Ø{so.section.a:.0f} ({CORONA_SRC}), L2 hasta la cara opuesta del principal: "
                                f"2·({c(w)}+{c(h)})·{c(lz + side)} = {c(m2)} m² (medida del zapato: criterio RedAire, "
                                "VERIFICAR; la norma no cuenta la tapa)"))
            continue
        if so is None or so.section is None or not so.insulation_mm:
            continue
        e = so.insulation_mm
        P = ext_perimeter_m(so.section, e)
        if f.kind == "codo" and f.angle:
            th = math.radians(f.angle)
            w = (f.bend_w or so.section.a) / 1000
            w_ext = w + 2 * e / 1000
            if m == "aislante" and f.subtype == "tres piezas":
                # codo MTR (manual CLIMAVER: dos cambios de θ/2): 3.2.2, L = L1 + L2 + L3 por la cara exterior, con
                # los tramos que dibuja RedAire (radio al eje R/W, ingletes a w/2·tan(θ/4) de las bocas)
                r = rect_elbow_center_radius_mm(w * 1000, rw) / 1000
                t = r * math.tan(th / 2)
                g = min(w / 2 * math.tan(th / 4) + 0.01, t)
                L = 2 * g + 2 * (t - g) * math.cos(th / 2) + 2 * w_ext * math.tan(th / 4)
                extra = P * (L - 2 * t)
                note = f"{UNE} 3.2.2: codo MTR de tres piezas, L1+L2+L3 = {c(L)} m por la cara exterior"
            elif m == "aislante" and f.subtype == "redondo":
                # codo por tapas, curvo: 3.2.1, L = arco exterior (fig. 2)
                r = rect_elbow_center_radius_mm(w * 1000, rw) / 1000
                L = th * (r + w_ext / 2)
                extra = P * (L - 2 * r * math.tan(th / 2))
                note = f"{UNE} 3.2.1: codo curvo, L = arco exterior {c(L)} m (R = {c(r)} m, criterio)"
            elif m == "aislante":        # codo rectangular en escuadra (tacón), L1+L2 por la cara exterior
                extra = P * w_ext * math.tan(th / 2)
                note = f"{UNE} 3.2.2: L por la cara exterior (+{c(w_ext * math.tan(th / 2))} m)"
            else:                        # longitud mayor del arco
                r = (f.rd or 1.0) * w if so.section.shape == "circular" else rw * w
                extra = P * max(0.0, th * (r + w_ext / 2) - 2 * r * math.tan(th / 2))
                note = f"{UNE} 4.3: arco mayor (R = {c(r)} m, criterio)"
            out.append(Line(f.id, so.id, "codo", extra, note))
        elif f.kind == "reduccion" and si is not None and si.section is not None:
            key = "une100717" if so.section.shape in ("circular", "oval") else "une100716"
            l_red = cfg.get(key, {}).get("reduction_length", 0.30)
            if m == "aislante" and so.section.shape == "rectangular" and si.section.shape == "rectangular":
                from .climaver import reduction_length_mm       # 7 a 1 del manual, como se dibuja (core/geom3d)
                d = max(abs(si.section.a - so.section.a), abs((si.section.b or 0) - (so.section.b or 0)))
                l_red = reduction_length_mm(d, l_red * 1000) / 1000
            Pi = ext_perimeter_m(si.section, si.insulation_mm or e)
            if m == "aislante":          # sección mayor en toda la reducción, que va en el tramo que sale
                l_red = min(l_red, so.length)
                extra = max(0.0, Pi - P) * l_red
                note = f"{UNE} 3.3: sección mayor en L = {c(l_red)} m (largo: criterio)"
            else:                        # (Pm·L)·1,4
                extra = 0.4 * (Pi + P) / 2 * l_red
                note = f"{UNE} 4.4: (Pm·L)·1,4 con L = {c(l_red)} m (largo: criterio)"
            out.append(Line(f.id, so.id, "reduccion", extra, note))
        elif f.kind == "pantalon" and m == "aislamiento" and si is not None and si.section is not None:
            # 4.6: (P1·l1 + P2·l2 + P3·l3)·1,4; los ejes ya cuentan la pieza (mitad en el común, mitad en las
            # piernas): se suma el 40 %
            l_red = cfg.get("une100716", {}).get("reduction_length", 0.30)
            Pc = ext_perimeter_m(si.section.envelope() if getattr(si.section, "n", 1) > 1 else si.section,
                                 si.insulation_mm or e)
            n_leg = getattr(so.section, "n", 1)
            Pl = n_leg * ext_perimeter_m(so.section.single() if n_leg > 1 else so.section, e)
            extra = 0.4 * (Pc + Pl) * l_red / 2
            out.append(Line(f.id, so.id, "pantalon", extra,
                            f"{UNE} 4.6: pantalón ×1,4 con L = {c(l_red)} m (largo: criterio)"))
        elif f.kind == "derivacion" and f.path == "recto" and m == "aislante":
            # la te lleva la medida del que llega y la reducción va detrás, entera en el tramo que sigue (core/geom3d)
            if si is None or si.section is None or so.section == si.section or \
                    (so.section.shape, si.section.shape) != ("rectangular", "rectangular") or \
                    so.section.n != si.section.n:
                continue
            from .climaver import reduction_length_mm
            d = max(abs(si.section.a - so.section.a), abs((si.section.b or 0) - (so.section.b or 0)))
            l_red = min(reduction_length_mm(d, cfg.get("une100716", {}).get("reduction_length", 0.30) * 1000) / 1000,
                        so.length)
            extra = (ext_perimeter_m(si.section, si.insulation_mm or e) - P) * l_red * so.section.n
            if extra > 1e-9:             # si el que sigue es mayor, ya está medido con la sección mayor
                out.append(Line(f.id, so.id, "reduccion", extra,
                                f"{UNE} 3.3: reducción tras la te, sección mayor en L = {c(l_red)} m (largo: criterio)"))
        elif f.kind == "derivacion" and f.path == "ramal" and m == "aislante" \
                and si is not None and si.section is not None:
            # fig. 5: L2 se acota hasta la cara exterior opuesta del principal: el eje cuenta hasta el centro y falta
            # medio lado del principal
            if f.node in tes_t:
                continue                 # te en T: los dos ramales son el conducto que pasa y el injerto es el que llega
            half = (_lado(net, si, so) + 2 * e) / 2000
            out.append(Line(f.id, so.id, "derivacion", P * half,
                            f"{UNE} 3.4, fig. 5: L2 hasta la cara exterior opuesta del principal (+{c(half)} m; lado "
                            f"atravesado: el {'alto' if _bajada(net, si, so) else 'ancho'})"))
    if m == "aislante":                  # te en T: el que llega se mide hasta la cara opuesta de los ramales
        for node, fs in tes_t.items():
            si = segs.get(fs[0].seg_in)
            outs = [segs[x.seg_out] for x in fs if segs[x.seg_out].section is not None]
            if si is None or si.section is None or si.section.shape != "rectangular" or not outs:
                continue
            e = si.insulation_mm or 25.0
            half = max(_lado(net, x, si) + 2 * e for x in outs) / 2000
            out.append(Line(fs[0].id, si.id, "derivacion", ext_perimeter_m(si.section, e) * half,
                            f"{UNE} 3.4, fig. 5: te en T, el conducto que llega hasta la cara opuesta (+{c(half)} m)"))
    if m == "aislante":                  # te al final del principal con zapatos: el principal sigue y acaba en tapa
        tee_extra = cfg.get("une100717", {}).get("tee_body_extra", 0.10)
        nodes = {}
        for f in res.fittings.values():
            if f.kind == "derivacion":
                nodes.setdefault(f.node, []).append(f)
        for node, fs in nodes.items():
            if len(fs) < 2 or any(x.path == "recto" for x in fs) or not any(x.subtype == "zapato" for x in fs):
                continue
            si = segs.get(fs[0].seg_in)
            if si is None or si.section is None:
                continue
            zds = [_zapato(net, res, x, si, segs[x.seg_out]) for x in fs if x.subtype == "zapato"]
            half = max(zd[0] for zd in zds if zd) / 2000 + tee_extra / 2
            e = si.insulation_mm or 25.0
            P = ext_perimeter_m(si.section, e)
            out.append(Line(fs[0].id, si.id, "final", P * half,
                            f"{UNE} 3.1: te al final del principal con zapatos: el principal sigue {c(half)} m pasado el "
                            "eje de los ramales (largo: criterio RedAire; la norma no cuenta la tapa)"))
    return out
