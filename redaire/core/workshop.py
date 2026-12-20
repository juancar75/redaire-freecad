# SPDX-License-Identifier: GPL-3.0-or-later
"""Despiece de taller y lista de materiales (para fabricar y para comprar).

Parte de las mismas piezas que la medición UNE 100716/100717 (``res.une.pieces``): rectangular
troceado en piezas de largo de fabricación, tubo helicoidal en largos comerciales y su resto,
codos, reducciones y transformaciones, tes, cruces, injertos y tapas. A cada pieza le añade lo
que pide el taller: **marca**, medidas, ángulo y radio interior de los codos, espesor y material
del tramo, tipo de unión, superficie real de chapa (sin los mínimos de 1 m²/1 ml de la norma) y
peso. Luego agrupa las piezas iguales.

Lista de materiales: chapa por material y espesor (m² y kg, con el % de solapes de la
configuración), tubo helicoidal por Ø (ml y tubos comerciales), piezas circulares por tipo,
manguitos tubo-tubo, cuelgues, terminales y compuertas.

Criterios RedAire (marcados en las notas; ninguna norma los fija): manguito en cada unión
tubo-tubo (piezas especiales con extremos macho); peso = m² × espesor × densidad del acero
de la configuración; radio interior de codo rectangular = radio al eje − W/2 (UNE-EN 1505,
≥ 100 mm). Lo que no se calcula (aislamiento, sellador, tacos de anclaje) no se inventa.
"""
from __future__ import annotations

import csv
import html
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .. import __version__

SYSTEM_PREFIX = {"impulsion": "I", "retorno": "R", "extraccion": "E", "admision": "A", "expulsion": "X"}
KIND_NAMES = {"recto": "Recto", "tubo": "Tubo helicoidal", "codo": "Codo", "reduccion": "Reducción",
              "transformacion": "Transformación", "bifurcacion": "Te (ramal)", "te": "Te", "cruz": "Cruz",
              "injerto": "Injerto", "injerto plano": "Injerto plano", "tapa": "Tapa",
              "pantalon": "Pantalón", "codo recto": "Codo recto", "codo reduccion": "Codo reducción",
              "bifurcacion doble": "Bifurcación doble", "bifurcacion triple": "Bifurcación triple",
              "cuello": "Cuello", "te conica": "Te cónica", "cruz conica": "Cruz cónica",
              "derivacion": "Derivación", "derivacion conica": "Derivación cónica",
              "injerto rectangular": "Injerto rectangular sobre circular"}


@dataclass
class ShopPiece:
    mark: str
    circuit: str
    kind: str
    shape: str
    size: str
    length_m: Optional[float]           # largo real de la pieza (None: se define por sus medidas)
    detail: str
    material: str
    thickness: Optional[float]
    joint: str
    area_m2: float
    kg: Optional[float]
    ref: str
    note: str = ""


@dataclass
class Workshop:
    pieces: List[ShopPiece] = field(default_factory=list)
    materials: List[list] = field(default_factory=list)       # [concepto, descripción, cantidad, ud, nota]
    warnings: List[str] = field(default_factory=list)


def _esp(t: Optional[float]) -> str:
    return "PENDIENTE" if t is None else f"{t:.2f}".replace(".", ",")


def _seg_for(res, ref: str):
    if ref in res.segments:
        return res.segments[ref]
    f = res.fittings.get(ref)
    return res.segments.get(f.seg_out) if f is not None else None


def pieces(res, cfg: dict, prefix: str = "", circuit: str = "") -> Tuple[List[ShopPiece], List[str]]:
    """Piezas de taller de una red, con marca correlativa (prefijo del circuito)."""
    from .une_en1506 import rect_elbow_center_radius_mm
    out, warns = [], []
    une = getattr(res, "une", None)
    if une is None:
        return out, ["sin medición UNE: calcula la red"]
    m = cfg.get("une100716", {})
    union = m.get("union", "vaina")
    l_red = m.get("reduction_length", 0.30)
    rw = cfg.get("fittings", {}).get("rect_elbow_rw", 1.0)
    dens = cfg.get("sheet", {}).get("steel_density", 7850.0)
    for i, pc in enumerate(une.pieces, 1):
        seg = _seg_for(res, pc.ref)
        f = res.fittings.get(pc.ref)
        sec = seg.section if seg else None
        shape = sec.shape if sec else "?"
        t = seg.thickness if seg else None
        mat = seg.material if seg else "?"
        detail, note = "", pc.note
        # superficie: la de la fórmula UNE sin el mínimo de 1 m² (rectangular) o perímetro × L (circular)
        if pc.unit == "m2":
            area = pc.s_formula
            joint = union
        else:
            per = sec.perimeter_m if sec else 0.0
            area = per * pc.length
            joint = "helicoidal" if pc.kind == "tubo" else "macho (manguito)"
        # largo real: rectos, tubos y reducciones; la transformación mide 2,00 m por convenio UNE,
        # en taller es el largo de fabricación; el resto de piezas se definen por sus medidas
        phys = pc.length if pc.kind in ("recto", "tubo", "reduccion") else l_red if pc.kind == "transformacion" else None
        if pc.kind in ("codo", "codo reduccion") and f is not None:
            if shape == "rectangular":
                w = f.bend_w
                r_int = rect_elbow_center_radius_mm(w, rw) - w / 2
                detail = f"{f.angle:.0f}°, W {w:.0f} × H {f.bend_h:.0f}, R int {r_int:.0f} mm"
            else:
                d = sec.a if sec else 0
                rd = f"{f.rd:g}".replace(".", ",") if f.rd else "?"
                detail = f"{f.angle:.0f}°, R/D {rd}" + (f", {f.gores} gajos" if f.gores else "") + \
                    (f", R eje {f.rd * d:.0f} mm" if f.rd and d else "")
        elif pc.kind in ("reduccion", "transformacion") and f is not None:
            detail = f"{f.size_in} → {f.size_out}, L {pc.length * 1000:.0f} mm"
        elif pc.kind in ("bifurcacion", "bifurcacion doble", "bifurcacion triple", "te", "cruz", "injerto",
                         "injerto plano", "te conica", "cruz conica", "derivacion", "derivacion conica",
                         "injerto rectangular", "cuello", "codo recto", "pantalon"):
            detail = pc.size
        elif pc.kind in ("recto", "tubo"):
            detail = f"L {pc.length * 1000:.0f} mm"
        kg = None if t is None else area * t / 1000 * dens
        if t is None:
            warns.append(f"{pc.ref}: espesor PENDIENTE (sin tabla SMACNA): peso sin calcular")
        out.append(ShopPiece(f"{prefix}{i:03d}", circuit, pc.kind, shape, pc.size, phys, detail, mat, t,
                             joint, area, kg, pc.ref, note))
    return out, warns


def grouped(ps: List[ShopPiece]) -> List[list]:
    """Piezas iguales juntas: [tipo, forma, medida, detalle, material, espesor, L (mm), uds, marcas, m², kg]."""
    g: "OrderedDict[tuple, list]" = OrderedDict()
    for p in ps:
        key = (p.circuit, p.kind, p.size, p.detail, p.material, p.thickness,
               "-" if p.length_m is None else round(p.length_m * 1000))
        g.setdefault(key, []).append(p)
    rows = []
    for (circ, kind, size, detail, mat, t, lmm), items in g.items():
        area = sum(x.area_m2 for x in items)
        kg = None if any(x.kg is None for x in items) else sum(x.kg for x in items)
        marks = items[0].mark if len(items) == 1 else f"{items[0].mark} … {items[-1].mark}" \
            if _consecutive(items) else ", ".join(x.mark for x in items)
        rows.append([circ, KIND_NAMES.get(kind, kind), size, detail, mat, _esp(t), lmm, len(items), marks,
                     round(area, 2), None if kg is None else round(kg, 1)])
    return rows


def _consecutive(items) -> bool:
    nums = []
    for x in items:
        try:
            nums.append(int(x.mark.split("-")[-1]))
        except ValueError:
            return False
    return nums == list(range(nums[0], nums[0] + len(nums)))


def materials(items, cfg: dict, tube_length: float = 3.0) -> List[list]:
    """Lista de materiales de varias redes: items = [(res, piezas)]."""
    over = cfg.get("sheet", {}).get("overlap_pct", 0.0)
    rows: List[list] = []
    sheet: Dict[tuple, list] = defaultdict(lambda: [0.0, 0.0, False])
    tube: Dict[tuple, list] = defaultdict(lambda: [0.0, 0, 0])
    fit: Dict[str, int] = defaultdict(int)
    joints = 0
    hang: Dict[str, int] = defaultdict(int)
    terms: Dict[str, int] = defaultdict(int)
    damp: Dict[str, int] = defaultdict(int)
    insul: Dict[str, float] = defaultdict(float)
    panel: Dict[str, list] = defaultdict(lambda: [0.0, 0.0])
    for res, ps in items:
        by_seg = defaultdict(int)
        for p in ps:
            if p.shape == "rectangular" or p.kind == "transformacion":
                k = (p.material, p.thickness)
                sheet[k][0] += p.area_m2 * (1 + over / 100)
                if p.kg is None:
                    sheet[k][2] = True
                else:
                    sheet[k][1] += p.kg * (1 + over / 100)
            elif p.kind == "tubo":
                k = (p.material, p.size, p.thickness)
                tube[k][0] += p.length_m
                tube[k][1] += 1
                if abs(p.length_m - tube_length) < 1e-6:
                    tube[k][2] += 1
                by_seg[p.ref] += 1
            else:
                fit[f"{KIND_NAMES.get(p.kind, p.kind)} {p.size}" + (f" ({p.detail})" if p.kind == "codo" else "")
                    + f" · {p.material} e={_esp(p.thickness)}"] += 1
        joints += sum(max(n - 1, 0) for n in by_seg.values())
        from .fabrication import hanger_text
        for s in res.segments.values():
            if s.hangers:
                hang[hanger_text(s.section.label(), s.hanger_info, s.hanger_rod)] += s.hangers
        st = getattr(res, "settings", None)
        for s in res.segments.values():
            if s.panel_m2 > 0:
                from .climaver import product
                k = product(getattr(st, "climaver", "neto"))["label"] + f" {s.insulation_mm:g} mm"
                x = sum(ln.m2 for ln in getattr(res, "ins_lines", []) if ln.seg == s.id)
                waste = 1 + float(getattr(st, "panel_waste_pct", 0.0) or 0.0) / 100
                panel[k][0] += (s.panel_m2 + x * (s.panel_m2 / s.climaver_m2 if s.climaver_m2 else 1.0)) * waste
                panel[k][1] += s.climaver_m2 + x
            if s.insulation_m2 > 0:
                s_extra = sum(ln.m2 for ln in getattr(res, "ins_lines", []) if ln.seg == s.id)
                from .insulation import MATERIALS
                mat = MATERIALS.get(getattr(st, "insulation_material", ""), {}).get("label", "aislamiento")
                insul[f"{mat} e={s.insulation_mm:g} mm".replace(".", ",")] += s.insulation_m2 + s_extra
        for t in res.terminals.values():
            terms[f"{t.model} {t.size}".strip() if t.model != "manual" else f"{t.name} (sin modelo)"] += 1
        for f in res.fittings.values():
            if f.kind == "adicional" and f.subtype not in ("", "genérica"):
                damp[f"{f.subtype} {f.size_in}"] += 1
    for (mat, t), (m2, kg, pend) in sorted(sheet.items(), key=lambda kv: str(kv[0])):
        rows.append(["Chapa", f"{mat} e={_esp(t)} mm", round(m2, 2), "m²",
                     ("kg PENDIENTE (espesor sin tabla)" if pend else f"{kg:.1f} kg")
                     + (f"; incluye {over:g} % de solapes" if over else "")])
    for desc, (pm2, mm2) in sorted(panel.items()):
        rows.append(["Panel CLIMAVER", desc, round(pm2, 2), "m²",
                     f"perímetro interior + pliegues y solapa (manual CLIMAVER) + merma de la red; "
                     f"medición {mm2:.2f} m²".replace(".", ",")])
    lt = f"{tube_length:g}".replace(".", ",")
    for (mat, size, t), (ml, n, full) in sorted(tube.items(), key=lambda kv: str(kv[0])):
        rows.append(["Tubo helicoidal", f"{mat} {size} e={_esp(t)} mm", round(ml, 2), "ml",
                     f"{full} tubos de {lt} m + {n - full} trozos cortados"])
    for desc, n in sorted(fit.items()):
        rows.append(["Pieza circular", desc, n, "ud", ""])
    if joints:
        rows.append(["Manguito", "unión tubo-tubo", joints, "ud",
                     "criterio: un manguito por unión entre tubos del mismo tramo; revisar con el fabricante"])
    for desc, n in sorted(hang.items()):
        rect = desc.startswith("Soporte de trapecio")
        rows.append(["Soporte" if rect else "Cuelgue", desc, n, "ud",
                     "SMACNA DCS 2005 5-1M/5-3M; UNE-EN 12236" if rect else "SMACNA IG C-10; UNE-EN 12236"])
    for desc, m2 in sorted(insul.items()):
        rows.append(["Aislamiento", desc, round(m2, 2), "m²", "cara exterior del aislamiento con piezas (UNE 92315:2022 cap. 4); "
                     "λ y densidad representativos: VERIFICAR con la ficha"])
    for desc, n in sorted(terms.items()):
        rows.append(["Terminal", desc, n, "ud", ""])
    for desc, n in sorted(damp.items()):
        rows.append(["Compuerta", desc, n, "ud", ""])
    return rows


def build(items, cfg: dict) -> Workshop:
    """items = [(Result, etiqueta del circuito)] -> despiece y materiales de todas las redes."""
    ws = Workshop()
    per = []
    used = defaultdict(int)
    for res, label in items:
        st = getattr(res, "settings", None)
        pre = SYSTEM_PREFIX.get(getattr(st, "system", ""), "P")
        used[pre] += 1
        prefix = f"{pre}{used[pre]}-"
        ps, w = pieces(res, cfg, prefix, label or getattr(st, "circuit_label", "") or "")
        ws.pieces += ps
        ws.warnings += w
        per.append((res, ps))
    tl = next((getattr(getattr(r, "settings", None), "tube_length", None) for r, _ in per), None) or 3.0
    ws.materials = materials(per, cfg, tl)
    return ws


# ---------------------------------------------------------------- salidas
PIECE_HEAD = ["Marca", "Circuito", "Pieza", "Forma", "Medida", "Detalle", "Material", "Espesor (mm)",
              "L (mm)", "Unión", "Chapa (m², UNE sin mínimos)", "Peso (kg)", "Tramo/pieza de cálculo"]
GROUP_HEAD = ["Circuito", "Pieza", "Medida", "Detalle", "Material", "Espesor (mm)", "L (mm)", "Uds", "Marcas",
              "Chapa (m²)", "Peso (kg)"]
MAT_HEAD = ["Concepto", "Descripción", "Cantidad", "Ud", "Nota"]


def piece_rows(ws: Workshop) -> List[list]:
    return [[p.mark, p.circuit, KIND_NAMES.get(p.kind, p.kind), p.shape, p.size, p.detail, p.material,
             _esp(p.thickness), "-" if p.length_m is None else round(p.length_m * 1000), p.joint,
             round(p.area_m2, 3),
             "PENDIENTE" if p.kg is None else round(p.kg, 2), p.ref] for p in ws.pieces]


def write_csv(ws: Workshop, path: str) -> str:
    """CSV con ';' (Excel en español): materiales, piezas agrupadas y piezas una a una."""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        for title, head, rows in (("LISTA DE MATERIALES", MAT_HEAD, ws.materials),
                                  ("DESPIECE AGRUPADO", GROUP_HEAD, grouped(ws.pieces)),
                                  ("DESPIECE POR MARCA", PIECE_HEAD, piece_rows(ws))):
            w.writerow([title])
            w.writerow(head)
            w.writerows([[str(c).replace(".", ",") if isinstance(c, float) else c for c in r] for r in rows])
            w.writerow([])
    return path


def _table(head, rows) -> str:
    e = lambda x: html.escape("" if x is None else str(x))
    return ("<table><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table>")


def write_html(ws: Workshop, path: str, title: str) -> str:
    import datetime as _dt
    css = ("body{font-family:Segoe UI,Arial,sans-serif;font-size:11px;margin:20px;color:#1d2733}"
           "h1{font-size:18px}h2{font-size:14px;border-bottom:2px solid #2c5f8a;margin-top:22px}"
           "table{border-collapse:collapse;width:100%}th,td{border:1px solid #c9d3dc;padding:2px 4px}"
           "th{background:#eef3f7}.meta{color:#5a6b7b}@media print{h2{page-break-before:always}h2.first{page-break-before:avoid}}")
    parts = [f"<!DOCTYPE html><html lang=\"es\"><head><meta charset=\"utf-8\"><title>{html.escape(title)}</title>"
             f"<style>{css}</style></head><body><h1>{html.escape(title)} — despiece de taller</h1>"
             f"<div class=\"meta\">RedAire {__version__} · {_dt.date.today():%d/%m/%Y} · {len(ws.pieces)} piezas. "
             "Piezas según la medición UNE 100716/100717; espesores SMACNA DCS 2005. Marca = circuito (I impulsión, "
             "R retorno, E extracción, A admisión, X expulsión) + nº de red + nº de pieza.</div>"]
    if ws.warnings:
        parts.append("<h2 class=\"first\">Avisos</h2><ul>" + "".join(f"<li>{html.escape(w)}</li>" for w in ws.warnings[:50])
                     + ("<li>…</li>" if len(ws.warnings) > 50 else "") + "</ul>")
    h2 = "<h2>" if ws.warnings else '<h2 class="first">'
    parts += [f"{h2}Lista de materiales</h2>", _table(MAT_HEAD, ws.materials),
              "<h2>Despiece agrupado (piezas iguales)</h2>", _table(GROUP_HEAD, grouped(ws.pieces)),
              "<h2>Despiece por marca</h2>", _table(PIECE_HEAD, piece_rows(ws)), "</body></html>"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(parts))
    return path
