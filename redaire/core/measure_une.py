# SPDX-License-Identifier: GPL-3.0-or-later
"""Medición de conductos de chapa por piezas: UNE 100716:2012 (rectangular, m²) y
UNE 100717:2013 (circular y oval, metros lineales por diámetro).

UNE 100716:2012 (rectangular), contrastada con el texto de la norma (noviembre 2012).

Fórmulas (apartado 3; metros y m²; toda pieza con S < 1 m² se mide como 1 m²):
  conducto recto (3.2), codo (3.3), reducción (3.6):  S = 2(A+B)·(L+UT)
  bifurcación (3.9):  S = 2(A1+B1)·(L1+UT) + 2(A2+B2)·(L2+UT), L2 = desarrollo de un codo de 90°;
      doble (3.10, el tronco se abre a los dos lados): los dos codos de 90°; triple (3.11): tronco + dos codos
  codo recto (3.4, el codo que no cabe con radio):  S = 2(A+B)·(C+D+UT)
  transformación rectangular-circular (3.13):  S = (C+C)·2·L, C = mayor de A, B, Ø (mín. 0,250 m);
      concéntrica: L = 2,00 si H ≤ C/2 + 50 mm; si no, L = 2,00 + exceso de H (ver nota)
  UT (3.1): vaina 0,024; perfil integral 20: 0,120 y 30: 0,170 («a determinar por cada fabricante»).
  Codo: L es el desarrollo por la generatriz exterior (así lo acota la figura 2). Codo recto,
  codo reducción, reducción, zapato y desvío: con la boca de mayor perímetro.

Lo que la norma no fija porque depende de la pieza fabricada (criterio RedAire, configurable):
  - radio del codo (R/W = 1,0), largo de las reducciones y transformaciones (0,30 m), largo
    máximo de cada pieza recta entre uniones (1,50 m) y lo que ocupa la bifurcación sobre el
    tronco (L1 = radio al eje del codo mayor de los ramales, con la pared interior del codo en la del tronco);
  - transformación con H > C/2 + 50: la norma escribe «L = 2,00 + (H1 − H)» sin definir H1; se
    toma el exceso de H sobre C/2 + 50 mm (INTERPRETACIÓN, VERIFICAR).
Los tramos rectos se miden descontando lo que ocupan las piezas en sus extremos.

UNE 100717:2013 (circular y oval), apartado 4, resultado en ml, contrastada con el texto de la
norma (noviembre 2013):
  tubo recto: L = longitud del tramo;  codo: L = desarrollo exterior (generatriz exterior);
  reducción: L = longitud, a la boca de mayor Ø;  te simple: L = L1 + L2 + Ø/2;
  cruz simple: L = L1 + L2 + L3 + Ø  (L1 cuerpo, L2/L3 injertos, Ø del cuerpo);
  injerto plano (circular sobre conducto plano o rectangular): 1 ml (4.13); tapa: 1 ml (4.15);
  transformación: UNE 100716 hasta Ø1250; más de Ø1250, ØE = (A+B+L+Ø)/3 y L ≥ 1 m (4.18);
  toda pieza con L < 1 ml se mide como 1 ml; boca de mayor Ø (oval: mayor perímetro) (4.1).
Tapas también en rectangular (UNE 100716 3.14): S = (A+B)·0,8, mínimo 1 m². Se ponen en los
fondos de saco y en los extremos con rejilla de conducto (21-SVC/21-DVC).
La norma no da largos de cuerpo ni de injerto (dependen de la pieza fabricada); criterio
RedAire, configurable: R/D del codo según SMACNA IG C-7; cuerpo de la te L1 = Ø ramal + 0,10 m;
injerto 0,10 m; reducción 0,30 m; tubo comercial 3 m. (El anexo B, informativo, dibuja una te
Ø300 con ramal Ø200 a 45° de cuerpo 650 mm e injerto 350 mm.)
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional

UT_VALUES = {"vaina": 0.024, "perfil20": 0.120, "perfil30": 0.170}
NORM = "UNE 100716:2012"
NORM_R = "UNE 100717:2013"


@dataclass
class Piece:
    """Una línea de medición UNE: pieza, medida, longitud de cálculo, fórmula y resultado."""
    kind: str            # recto | codo | reduccion | bifurcacion
    ref: str             # tramo o pieza de cálculo
    size: str
    length: float        # m (L, o L1 + L2 en bifurcación)
    s_formula: float     # m² (100716) o ml (100717) según fórmula
    s: float             # medida final (mínimo 1 m² / 1 ml)
    note: str = ""
    unit: str = "m2"
    norm: str = NORM


@dataclass
class UneMeasurement:
    """Resultado de la medición UNE: piezas, totales por norma y avisos."""
    pieces: List[Piece] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def total(self) -> float:
        """m² de rectangular (UNE 100716)."""
        return sum(p.s for p in self.pieces if p.unit == "m2")

    @property
    def total_ml(self) -> float:
        """ml de circular/oval (UNE 100717)."""
        return sum(p.s for p in self.pieces if p.unit == "ml")


def _perim(a_mm: float, b_mm: float) -> float:
    """Perímetro (m) de una sección rectangular a x b en mm."""
    return 2 * (a_mm + b_mm) / 1000


def _piece(kind, ref, size, perim, L, ut, note=""):
    """Pieza rectangular UNE 100716: m² = perímetro × L (+ unión) con mínimo 1 m² por pieza."""
    sf = perim * (L + ut)
    return Piece(kind, ref, size, L, sf, max(sf, 1.0), note)


def capped_ends(net, res):
    """Extremos cerrados con tapa: [(tramo, nudo)] de los fondos de saco y de los extremos con una
    rejilla montada sobre el lateral del conducto (21-SVC/21-DVC)."""
    from .terminals import catalogs
    ends = []
    term_at = {}
    for t in net.terminals.values():
        term_at.setdefault(t.node, []).append(t)
    for sid, s in res.segments.items():
        if s.section is None:
            continue
        node = s.n_to
        if any(o.n_from == node for o in res.segments.values()):
            continue
        ts = term_at.get(node, [])
        lateral = [t for t in ts if catalogs().get(t.model, {}).get("type") == "rejilla para conducto circular"]
        if not ts or (lateral and len(lateral) == len(ts)):
            ends.append((sid, node))
    return ends


def is_transformation(a, b) -> bool:
    """True si una pieza une sección rectangular con circular u oval (UNE 100716, 3.13)."""
    shapes = {a.shape, b.shape}
    return "rectangular" in shapes and len(shapes) == 2


def transformation_piece(ref, s_in, s_out, h_m: float, eccentric: bool = False) -> Piece:
    """Transformación rectangular-circular (UNE 100716, 3.13): S = (C+C)·2·L, con L = 2,00 concéntrica o 2,20
    excéntrica (+ exceso de H si H > C/2 + 50)."""
    dims = [d for sec in (s_in, s_out) for d in ((sec.a, sec.b) if sec.shape == "rectangular" else (sec.a,)) if d]
    c_mm = max(max(dims), 250.0)
    lim = c_mm / 2 + 50.0
    h_mm = h_m * 1000
    l0 = 2.20 if eccentric else 2.00
    L = l0 if h_mm <= lim else l0 + (h_mm - lim) / 1000
    rect = s_in if s_in.shape == "rectangular" else s_out
    rnd = s_out if rect is s_in else s_in
    d_mm = rnd.a if rnd.shape == "circular" else rnd.perimeter_m * 1000 / math.pi
    if d_mm > 1250:
        # UNE 100717, 4.18: Ø > 1250 -> ml con ØE = (A + B + L + Ø)/3, L generatriz (mín. 1 m)
        slant = math.hypot(h_m, (max(rect.a, rect.b) - d_mm) / 2000)
        Lg = max(slant, 1.0)
        de = (rect.a / 1000 + rect.b / 1000 + Lg + d_mm / 1000) / 3
        return Piece("transformacion", ref, f"Ø{de * 1000:.0f}", Lg, Lg, Lg,
                     f"UNE 100717 4.18 (Ø > 1250) {s_in.label()}→{s_out.label()}: ØE = (A+B+L+Ø)/3, "
                     f"L = {Lg:.2f} m", "ml", NORM_R)
    l0s = "2,20" if eccentric else "2,00"
    note = f"3.13 {'excéntrica' if eccentric else 'concéntrica'}: C = {c_mm / 1000:.3f} m, H = {h_mm:.0f} mm"
    note += f", L = {l0s}" if h_mm <= lim else f", L = {l0s} + exceso de H (INTERPRETACIÓN, VERIFICAR)"
    sf = (c_mm / 1000) * 2 * 2 * L
    return Piece("transformacion", ref, f"{s_in.label()}→{s_out.label()}", L, sf, max(sf, 1.0), note)


def grille_transformation(ref, face, grille_size: str, cfg: dict, length_m: Optional[float] = None) -> Piece:
    """Embocadura de rejilla: del final del conducto a la boca de la rejilla (core/embocadura.py).

    Se mide como reducción UNE 100716 (3.6): boca de mayor perímetro × (L + unión), con L el
    largo de la embocadura o, si no se da, el de fabricación de reducciones (criterio,
    `une100716.reduction_length`).
    """
    m = cfg.get("une100716", {})
    ut = UT_VALUES.get(m.get("union", "vaina"), m.get("union_m", 0.024))
    l_red = round(length_m, 3) if length_m else m.get("reduction_length", 0.30)
    L, H = (float(x) for x in grille_size.lower().split("x"))
    big = max(face.perimeter_m, _perim(L, H))
    return _piece("reduccion", ref, f"{face.label()}→{grille_size} (embocadura de rejilla)", big, l_red, ut,
                  f"embocadura de rejilla: L = {l_red} m (criterio); boca de mayor perímetro (3.6)")


def piece_length(cfg: dict) -> float:
    """Largo de la pieza recta rectangular de taller (m): el fijado, o el de la unión transversal."""
    m = cfg.get("une100716", {})
    if m.get("max_piece_length"):
        return float(m["max_piece_length"])
    table = m.get("piece_length") or {}
    return float(table.get(m.get("union", "vaina"), 1.25))


def rect_pieces(L: float, lp: float, min_rest: float = 0.30):
    """Troceo de un tramo recto de L m en piezas de taller: [(largo, nota)].

    Piezas enteras de ``lp`` y una **pieza de ajuste** con el resto. Si el resto es más corto
    que ``min_rest`` (criterio: no fabricar trocitos), se junta con la última entera y se parten
    en dos iguales. Un tramo más corto que una pieza es una sola pieza.
    """
    if L <= lp + 1e-9:
        return [(L, "")]
    n = int(L // lp + 1e-9)
    rest = L - n * lp
    if rest < 1e-6:
        return [(lp, "")] * n
    if rest >= min_rest:
        return [(lp, "")] * n + [(rest, "pieza de ajuste")]
    half = (lp + rest) / 2
    return [(lp, "")] * (n - 1) + [(half, "ajuste repartido en dos")] * 2


def measure(net, res, cfg: dict) -> UneMeasurement:
    """Medición de chapa por piezas según UNE 100716 (rectangular) y UNE 100717 (circular/oval).

    Recorre tramos y piezas del resultado; los tramos rectos se trocean en piezas de
    piezas de taller (``rect_pieces``) y cada pieza especial se mide con su regla de la norma.
    """
    m = cfg.get("une100716", {})
    ut = UT_VALUES.get(m.get("union", "vaina"), m.get("union_m", 0.024))
    rw = cfg.get("fittings", {}).get("rect_elbow_rw", 1.0)
    l_red = m.get("reduction_length", 0.30)
    l_max = piece_length(cfg)
    min_rest = m.get("min_rest_length", 0.30)
    out = UneMeasurement()
    segs = res.segments
    measure_round(net, res, cfg, out)
    rect = {sid for sid, s in segs.items() if s.section and s.section.shape == "rectangular"}
    if not rect:
        return out

    cut = defaultdict(float)   # m descontados de cada tramo recto
    bif: Dict[str, list] = {}  # nudo → ramales de la bifurcación (rectangular)
    # codo reducción (UNE 100716 3.5): codo de radio y reducción en el mismo nudo y tramo = una sola pieza
    elbow_at = {(f.node, f.seg_out) for f in res.fittings.values() if f.kind == "codo" and f.subtype != "tacón"}
    red_at = {(f.node, f.seg_out) for f in res.fittings.values() if f.kind == "reduccion"
              and f.seg_in in segs and not is_transformation(segs[f.seg_in].section, segs[f.seg_out].section)}
    codo_red = elbow_at & red_at
    st = getattr(res, "settings", None)
    # transformación de cuadrado a redondo excéntrica: con eje guía en una cara, o en CLIMAVER (core/geom3d la dibuja
    # con la cara de arriba recta, petición de Juancar)
    exc = getattr(st, "guide", "centro") in ("arriba", "abajo") or getattr(st, "duct_type", "") == "climaver"
    for f in res.fittings.values():
        so = segs[f.seg_out]
        si = segs.get(f.seg_in)
        if si is not None and is_transformation(si.section, so.section) and \
                (f.kind == "reduccion" or (f.kind == "derivacion" and f.path == "recto")):
            # reducción del solver o paso recto de una te que sigue en circular: transformación (3.13)
            if f.seg_out in rect or si.id in rect:
                cut[f.seg_out] += l_red / 2
                cut[si.id] += l_red / 2
                out.pieces.append(transformation_piece(f.id, si.section, so.section, l_red, eccentric=exc))
            if f.kind == "reduccion":
                continue
        if f.kind == "derivacion" and f.path == "ramal" and f.subtype == "zapato" and \
                "transformación" in (f.detail or "") and si is not None and so.section is not None:
            # CLIMAVER: zapato (UNE 92315) y, tras él, transformación excéntrica de cuadrado a Ø (3.13)
            from .une92315 import _zapato
            zd = _zapato(net, res, f, si, so)
            if zd is not None:
                from .section import Section
                out.pieces.append(transformation_piece(f.id, Section("rectangular", zd[0], zd[1]), so.section,
                                                       l_red, eccentric=True))
        if f.seg_out not in rect:
            continue
        sec = so.section
        if f.kind == "pantalon" and si is not None:
            # pantalón (UNE 100716 3.12, fig. 11): una pieza, S = 2(A+B)·(L+UT) con A x B la boca común y L el largo de
            # la pieza (largo de fabricación, criterio); se toma la boca de mayor perímetro (común o bulto de las piernas)
            cut[f.seg_out] += l_red / 2
            cut[si.id] += l_red / 2
            common, legs = (si.section, sec) if getattr(sec, "n", 1) > 1 else (sec, si.section)
            env = legs.envelope() if getattr(legs, "n", 1) > 1 else legs
            perim = max(common.perimeter_m, 2 * (env.a + env.b) / 1000)
            out.pieces.append(_piece("pantalon", f.id, f"{si.section.label()} / {sec.label()}", perim, l_red,
                                     ut, f"pantalón (3.12, fig. 11; {f.subtype}): boca común {common.label()}, "
                                     f"L = {l_red:.2f} m (largo de fabricación, criterio)"))
            continue
        if f.kind == "codo" and f.subtype == "tacón":
            # no cabe el codo de radio: codo recto de la UNE 100716 3.4 (fig. 3), S = 2(A+B)·(C+D+UT), con C y D
            # los lados exteriores desde cada boca hasta la esquina (como lo dibuja core/geom3d)
            w = f.bend_w / 1000
            tang = w / 2 * math.tan(math.radians(f.angle) / 2)
            cut[f.seg_out] += tang
            if si is not None:
                cut[si.id] += tang
            c = d = tang + w / 2
            big = max(sec.perimeter_m, si.section.perimeter_m if si else 0)
            out.pieces.append(_piece("codo recto", f.id, sec.label(), big, c + d, ut,
                                     f"codo recto (3.4, fig. 3): C = D = {c:.2f} m"))
        elif f.kind == "codo":
            from .une_en1506 import rect_elbow_center_radius_mm
            w = f.bend_w / 1000
            if (f.node, f.seg_out) in codo_red and si is not None:     # codo reducción: radio con la boca mayor
                w = max(w, (si.section.a if abs(f.bend_w - sec.a) < 1e-6 else si.section.b) / 1000)
            rc = rect_elbow_center_radius_mm(w * 1000, rw) / 1000     # r interior ≥ 100 mm (UNE-EN 1505)
            tang = rc * math.tan(math.radians(f.angle) / 2)
            cut[f.seg_out] += tang
            if si is not None:
                cut[si.id] += tang
            big = max(sec.perimeter_m, si.section.perimeter_m if si else 0)
            if (f.node, f.seg_out) in codo_red and si is not None:
                # codo reducción (3.5, fig. 4): la reducción va dentro del codo; L = desarrollo exterior con el ancho
                # mayor de las dos bocas, boca de mayor perímetro
                L = math.radians(f.angle) * (rc + w / 2)
                out.pieces.append(_piece("codo reduccion", f.id, f"{f.size_in}→{f.size_out}", big, L, ut,
                                         f"codo reducción (3.5, fig. 4): L = desarrollo exterior; R/W {rw} (criterio)"))
                continue
            L = math.radians(f.angle) * (rc + w / 2)
            out.pieces.append(_piece("codo", f.id, sec.label(), big, L, ut,
                                     f"L = desarrollo exterior (3.3, fig. 2); R/W {rw} (criterio)"))
        elif f.kind == "reduccion" and (f.node, f.seg_out) in codo_red:
            continue                                       # va dentro del codo reducción
        elif f.kind == "reduccion":
            cut[f.seg_out] += l_red / 2
            if si is not None:
                cut[si.id] += l_red / 2
            big = max(sec.perimeter_m, si.section.perimeter_m if si else 0)
            out.pieces.append(_piece("reduccion", f.id, f"{f.size_in}→{f.size_out}", big, l_red, ut,
                                     f"L = {l_red} m (largo de fabricación, criterio); boca de mayor "
                                     "perímetro (3.6)"))
        elif f.kind == "derivacion" and f.path == "recto" and si is not None and si.section != sec:
            # el tronco cambia de medida tras la te: reducción al principio del tramo de salida
            cut[f.seg_out] += l_red
            big = max(sec.perimeter_m, si.section.perimeter_m)
            out.pieces.append(_piece("reduccion", f.id, f"{f.size_in}→{f.size_out}", big, l_red, ut,
                                     f"tras la te; L = {l_red} m (largo de fabricación, criterio); boca de "
                                     "mayor perímetro (3.6)"))
        elif f.kind == "derivacion" and f.path == "ramal" and "cuello de rejilla" in (so.size_src or ""):
            # cuello recto de rejilla lateral: cuello de la UNE 100716 (3.17, fig. 19), S = 2(A+B)·(L+UT), con L desde
            # la cara del tronco hasta la rejilla
            main = si.section if si else sec
            l2 = max(so.length - main.a / 2000, 0.0)
            cut[f.seg_out] += so.length
            out.pieces.append(_piece("cuello", f.id, f"{sec.label()} sobre {main.label()}",
                                     sec.perimeter_m, l2, ut,
                                     "cuello (3.17, fig. 19): L = desde la cara del tronco hasta la rejilla"))
        elif f.kind == "derivacion" and f.path == "ramal" and si is not None and \
                si.section.shape in ("circular", "oval"):
            # ramal rectangular que sale de un conducto circular u oval: injerto rectangular sobre circular
            # (UNE 100717 4.16, fig. 15): ØE = 2(A+B)/π, 1 ml
            de = 2 * (sec.a + sec.b) / math.pi
            cut[f.seg_out] += cfg.get("une100717", {}).get("tap_length", 0.10)
            out.pieces.append(_ml("injerto rectangular", f.id, f"ØE {de:.0f} ({sec.label()} sobre "
                                  f"{si.section.label()})", 1.0,
                                  "UNE 100717 4.16: ØE = 2(A+B)/π, L = 1 ml"))
        elif f.kind == "derivacion" and f.path == "ramal":
            bif.setdefault(f.node, []).append(f)

    # bifurcaciones (UNE 100716 3.9 a 3.11): cada ramal a 90° es un codo de 90° (L = desarrollo exterior) que sale
    # del tronco con su pared interior en la del tronco, como lo dibuja core/geom3d; con paso recto, el tronco
    # lleva además su tramo L1 hasta el nudo (lo que ocupa el codo mayor)
    from .une_en1506 import rect_elbow_center_radius_mm
    for node, rams in bif.items():
        si = segs.get(rams[0].seg_in)
        main = si.section if si else segs[rams[0].seg_out].section
        straight = [f for f in res.fittings.values() if f.node == node and f.kind == "derivacion"
                    and f.path == "recto"]
        parts, notes, l_parts = [], [], []
        occ = 0.0
        for f in rams:
            sec = segs[f.seg_out].section
            wb = sec.a / 1000                              # ancho del ramal (en planta)
            rc = rect_elbow_center_radius_mm(sec.a, rw) / 1000
            l2 = math.pi / 2 * (rc + wb / 2)              # desarrollo exterior del codo de 90°
            o = max(main.a / 2000 - wb / 2, 0.0)
            cut[f.seg_out] += o + rc
            occ = max(occ, rc)
            parts.append(sec.perimeter_m * (l2 + ut))
            l_parts.append(l2)
            notes.append(f"{sec.label()} L = {l2:.2f}")
        if si is not None:
            cut[si.id] += occ
        kind = "bifurcacion"
        if not straight and len(rams) == 2:
            kind = "bifurcacion doble"
        elif straight and len(rams) == 2:
            kind = "bifurcacion triple"
        ref_no = {"bifurcacion": "3.9, fig. 8", "bifurcacion doble": "3.10, fig. 9",
                  "bifurcacion triple": "3.11, fig. 10"}.get(kind, "3.9")
        l1 = 0.0
        if straight:
            l1 = occ                                       # el tronco hasta el nudo, a lo largo del codo mayor
            parts.insert(0, main.perimeter_m * (l1 + ut))
        sf = sum(parts)
        out.pieces.append(Piece(kind, rams[0].id, f"{main.label()} / " + " / ".join(segs[f.seg_out].section.label()
                                                                                for f in rams),
                                l1 + sum(l_parts), sf, max(sf, 1.0),
                                f"{ref_no}: ramales con codo de 90° ({'; '.join(notes)})"
                                + (f"; tronco L1 = {l1:.2f} m" if straight else "")))

    for sid, node in capped_ends(net, res):
        if sid in rect:
            sec = segs[sid].section
            sf = (sec.a + sec.b) / 1000 * 0.8
            out.pieces.append(Piece("tapa", sid, sec.label(), 0.0, sf, max(sf, 1.0),
                                    "UNE 100716 3.14 tapa: S = (A+B)·0,8"))
    for sid in sorted(rect, key=lambda s: int(s[1:])):
        s = segs[sid]
        L = s.length - cut[sid]
        if L < 0:
            out.warnings.append(f"{sid}: las piezas de los extremos ocupan más que el tramo ({s.length:.2f} m)")
            L = 0.0
        if L <= 1e-6:
            continue
        for li, note in rect_pieces(L, l_max, min_rest):
            out.pieces.append(_piece("recto", sid, s.section.label(), s.section.perimeter_m, li, ut, note))
    return out


def _ml(kind, ref, size, L, note=""):
    """Pieza circular/oval UNE 100717 en metros lineales, con mínimo 1 ml por pieza."""
    return Piece(kind, ref, size, L, L, max(L, 1.0), note, "ml", NORM_R)


def measure_round(net, res, cfg: dict, out: UneMeasurement) -> None:
    """Parte UNE 100717 (ml por pieza): tubos de largo comercial, codos, reducciones, tes y cruces."""
    m = cfg.get("une100717", {})
    st = net.settings
    tube = st.tube_length
    l_red = m.get("reduction_length", 0.30)
    body_extra = m.get("tee_body_extra", 0.10)
    l_inj = m.get("tap_length", 0.10)
    segs = res.segments
    # el flexible no es conducto de chapa: va aparte, por conexión (Result.flex)
    rnd = {sid for sid, s in segs.items() if s.section and s.section.shape in ("circular", "oval")
           and s.material != "flexible"}
    if not rnd:
        return
    major = lambda sec: sec.a if sec.shape == "circular" else sec.perimeter_m * 1000 / math.pi
    cut = defaultdict(float)
    by_node = defaultdict(list)
    for f in res.fittings.values():
        to_flex = f.kind == "derivacion" and f.path == "ramal" and f.seg_out in segs and \
            segs[f.seg_out].material == "flexible"          # boca de la derivación al flexible: injerto
        if f.seg_out in rnd or to_flex:
            by_node[f.node].append(f)
    for node, fits in by_node.items():
        branches = [f for f in fits if f.kind == "derivacion" and f.path == "ramal"]
        straight = [f for f in fits if f.kind == "derivacion" and f.path == "recto"]
        for f in fits:
            if f.kind == "codo":
                sec = segs[f.seg_out].section
                d = major(sec) / 1000
                rc = (f.rd or 1.0) * d
                tang = rc * math.tan(math.radians(f.angle) / 2)
                cut[f.seg_out] += tang
                cut[f.seg_in] += tang
                L = math.radians(f.angle) * (rc + d / 2)
                out.pieces.append(_ml("codo", f.id, sec.label(), L,
                                      f"generatriz exterior (4.3); R/D {f.rd} (criterio: SMACNA C-7)"))
            elif f.kind == "reduccion":
                if f.seg_in in segs and is_transformation(segs[f.seg_in].section, segs[f.seg_out].section):
                    continue                     # transformación: se mide en m² (UNE 100716, 3.13)
                si_, so_ = segs[f.seg_in].section, segs[f.seg_out].section
                lr, src = l_red, "criterio de fabricación"
                if si_.shape == "circular" and so_.shape == "circular":
                    from .une_en1506 import reduction_length_mm
                    lr = reduction_length_mm(si_.a, so_.a, cfg.get("fittings", {}).get("contraction_angle", 30.0)) / 1000
                    src = "UNE-EN 1506 5.4.5, cono + solapes"
                cut[f.seg_out] += lr / 2
                cut[f.seg_in] += lr / 2
                out.pieces.append(_ml("reduccion", f.id, f"{f.size_in}→{f.size_out}", lr,
                                      f"L = {lr:.2f} m ({src}) a la boca de mayor Ø (UNE 100717 4.4)"))
        if branches and segs[branches[0].seg_in].section.shape == "rectangular":
            # ramal circular que sale de un conducto rectangular: injerto (collarín)
            for b in branches:
                if b.subtype == "zapato":        # CLIMAVER: zapato con manguito corona (UNE 92315, partida aparte)
                    continue
                cut[b.seg_out] += l_inj
                out.pieces.append(_ml("injerto plano", b.id, segs[b.seg_out].section.label(), 1.0,
                                      f"UNE 100717 4.13 injerto plano sobre {segs[b.seg_in].section.label()}: "
                                      "L = 1 ml"))
            branches = []
        ders = branches + straight
        y_split = len(ders) == 2 and all(15 <= (f.angle or 0) <= 75 for f in ders)
        if y_split:
            # derivación en Y (UNE 100717 4.10 simple, 4.11 cónica si las piernas son menores que el cuerpo):
            # L = L1 + L2 + L3, sin Ø (cuerpo L1 y las dos piernas)
            body = segs[ders[0].seg_in].section
            d = major(body) / 1000
            legs = [segs[f.seg_out].section for f in ders]
            conical = any(major(x) < major(body) - 1e-6 for x in legs)
            l1 = d / 2 + (l_red if conical else 0.0)
            l_leg = max(major(x) for x in legs) / 1000 + l_inj
            cut[ders[0].seg_in] += l1
            for f in ders:
                cut[f.seg_out] += l_leg
            L = l1 + 2 * l_leg
            kind = "derivacion conica" if conical else "derivacion"
            out.pieces.append(_ml(kind, ders[0].id, f"{body.label()} a " + "/".join(x.label() for x in legs), L,
                                  f"L = L1 + L2 + L3 ({'4.11' if conical else '4.10'}); L1 = Ø/2"
                                  + (f" + cono {l_red} m" if conical else "")
                                  + f", piernas Ø + {l_inj} m (criterio de fabricación)"))
            branches, straight = [], []
        if branches:
            body = segs[branches[0].seg_in].section
            d = major(body) / 1000
            l1 = max(major(segs[b.seg_out].section) for b in branches) / 1000 + body_extra
            # te o cruz cónica (4.6, 4.9): el paso recto sale menor que el cuerpo; el cono va en el cuerpo de la pieza
            conical = any(f.size_in != f.size_out for f in straight)
            lc = l_red if conical else 0.0
            cut[branches[0].seg_in] += l1 / 2
            for f in straight:
                cut[f.seg_out] += l1 / 2 + lc
            for b in branches:
                cut[b.seg_out] += d / 2 + l_inj
            if len(branches) == 1:
                L = l1 + lc + l_inj + d / 2
                kind, ref_no = ("te conica", "4.6") if conical else ("te", "4.5")
                note = "L = L1 + L2 + Ø/2"
            else:
                L = l1 + lc + l_inj * len(branches) + d
                kind, ref_no = ("cruz conica", "4.9") if conical else ("cruz", "4.8")
                note = "L = L1 + L2 + L3 + Ø"
            sizes = "/".join(segs[b.seg_out].section.label() for b in branches)
            if conical:
                sizes += " salida " + "/".join(f.size_out for f in straight)
            out.pieces.append(_ml(kind, branches[0].id, f"{body.label()} ramal {sizes}", L,
                                  f"{note} ({ref_no}); L1 = Ø ramal + {body_extra} m"
                                  + (f" + cono {l_red} m" if conical else "")
                                  + f", L2 = {l_inj} m (criterio de fabricación)"))
        elif straight and segs[straight[0].seg_in].section.shape != "rectangular":
            for f in straight:
                if f.size_in != f.size_out:
                    cut[f.seg_out] += l_red
                    out.pieces.append(_ml("reduccion", f.id, f"{f.size_in}→{f.size_out}", l_red,
                                          f"tras el injerto; L = {l_red} m (criterio de fabricación)"))
    for sid, node in capped_ends(net, res):
        if sid in rnd:
            out.pieces.append(_ml("tapa", sid, segs[sid].section.label(), 1.0, "UNE 100717 4.15 tapa: L = 1 ml"))
    for sid in sorted(rnd, key=lambda s: int(s[1:])):
        s = segs[sid]
        L = s.length - cut[sid]
        if L < 0:
            out.warnings.append(f"{sid}: las piezas de los extremos ocupan más que el tramo ({s.length:.2f} m)")
            L = 0.0
        if L <= 1e-6:
            continue
        n_full = int(L // tube + 1e-9)
        rest = L - n_full * tube
        for _ in range(n_full):
            out.pieces.append(_ml("tubo", sid, s.section.label(), tube))
        if rest > 1e-3:
            out.pieces.append(_ml("tubo", sid, s.section.label(), rest,
                                  "resto de tramo" + (" (mínimo 1 ml)" if rest < 1 else "")))


def summary_rows(um: UneMeasurement):
    """Filas resumen (capítulo, descripción, cantidad, m², kg) para la tabla de mediciones."""
    agg: Dict[tuple, List[float]] = defaultdict(lambda: [0, 0.0])
    for p in um.pieces:
        k = (p.norm, p.unit, p.kind, p.size)
        agg[k][0] += 1
        agg[k][1] += p.s
    return [[norm, f"{kind} {size}", f"{n} ud", f"{s:.2f} {unit}", ""]
            for (norm, unit, kind, size), (n, s) in sorted(agg.items())]
