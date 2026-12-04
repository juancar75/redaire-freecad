# SPDX-License-Identifier: GPL-3.0-or-later
"""Consulta de resultados por elemento («consultar resultados» de EasyDuct), sin FreeCAD.

* ``nearest``: qué tramo, pieza o terminal hay junto a un punto pinchado.
* ``describe``: su justificación de cálculo (filas etiqueta–valor) y sus avisos.
* ``warn_points``: dónde poner los símbolos de aviso en el modelo.
"""
from __future__ import annotations

import math
import re
from typing import List, Optional, Tuple

Vec = Tuple[float, float, float]


def _c(x, d=1):
    return "—" if x is None else f"{x:,.{d}f}".replace(",", "#").replace(".", ",").replace("#", ".")


def _dist_seg(p, a, b):
    u = [y - x for x, y in zip(a, b)]
    L2 = sum(c * c for c in u)
    t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, sum((pp - x) * c for pp, x, c in zip(p, a, u)) / L2))
    q = [x + t * c for x, c in zip(a, u)]
    return math.dist(p, q)


def nearest(net, res, p: Vec, reach: float = 600.0) -> Optional[Tuple[str, str, float]]:
    """(tipo, id, distancia) del elemento más cercano a p: 'term', 'fit' o 'seg'. None si nada a mano."""
    xyz = lambda n: net.nodes[n].xyz
    best = None

    def take(kind, ident, d):
        nonlocal best
        if best is None or d < best[2]:
            best = (kind, ident, d)

    for t in res.terminals.values():                     # los terminales mandan si están cerca
        d = math.dist(p, xyz(t.node))
        if d <= reach * 0.6:
            take("term", t.id, d * 0.5)
    for f in res.fittings.values():
        seg = res.segments.get(f.seg_out)
        half = max(seg.section.a, seg.section.b or 0) / 2 if seg is not None and seg.section else 150.0
        d = math.dist(p, xyz(f.node))
        if d <= half + 100:
            take("fit", f.id, d * 0.8)
    for s in res.segments.values():
        half = max(s.section.a, s.section.b or 0) / 2 if s.section else 150.0
        d = _dist_seg(p, xyz(s.n_from), xyz(s.n_to))
        if d <= half + reach:
            take("seg", s.id, d)
    return best


def _warns_for(res, *keys) -> List[str]:
    out = []
    for w in res.warnings:
        for k in keys:
            if k and re.search(rf"(?<![\w-]){re.escape(k)}(?![\w-])", w):
                out.append(w)
                break
    return out


def describe(net, res, kind: str, ident: str) -> Tuple[str, List[Tuple[str, str]], List[str]]:
    """(título, filas, avisos) del elemento."""
    if kind == "seg":
        s = res.segments[ident]
        sec = s.section.label() if s.section else "—"
        rows = [("Caudal", f"{_c(s.q, 0)} m³/h"), ("Sección", sec)]
        if s.section_free is not None:
            rows.append(("Sección libre (aislado por dentro)", s.section_free.label()))
        rows += [("Velocidad", f"{_c(s.v, 2)} m/s"),
                 ("Velocidad máxima", f"{_c(s.v_max, 1)} m/s — {s.v_max_src}" if s.v_max else "—"),
                 ("Pérdida unitaria", f"{_c(s.r, 2)} Pa/m"), ("Longitud", f"{_c(s.length, 2)} m"),
                 ("ΔP fricción", f"{_c(s.dp_friction)} Pa"),
                 ("ΔP piezas", "PENDIENTE" if s.dp_fittings is None else f"{_c(s.dp_fittings)} Pa"),
                 ("ΔP acumulada", "PENDIENTE" if s.dp_cum is None else f"{_c(s.dp_cum)} Pa"),
                 ("Terminales aguas abajo", str(s.n_terminals)), ("Material", s.material or "—")]
        if s.thickness is not None:
            rows.append(("Espesor de chapa", f"{_c(s.thickness, 2)} mm ({s.thickness_src or 'SMACNA'})"))
        if s.sheet_m2:
            rows.append(("Superficie de chapa", f"{_c(s.sheet_m2, 2)} m²"))
        if s.hangers:
            info = s.hanger_info or {}
            sp = info.get("spacing")
            rows.append(("Soportes", f"{s.hangers}" + (f" cada {_c(sp, 2)} m" if sp else "")
                         + (f" ({info.get('src')})" if info.get("src") else "")))
        if s.insulation_mm:
            rows.append(("Aislamiento", f"{_c(s.insulation_mm, 0)} mm ({s.insulation_src or '—'})"))
        if getattr(s, "size_src", ""):
            rows.append(("Medida fijada por", s.size_src))
        if not s.size_ok:
            rows.append(("Cumple límites", "NO"))
        title = f"Tramo {ident} · {sec}"
        return title, rows, _warns_for(res, ident)
    if kind == "fit":
        f = res.fittings[ident]
        rows = [("Tipo", f.kind + (f" ({f.path})" if f.path else "") + (f" {f.angle:.0f}°" if f.angle else "")),
                ("Entrada → salida", f"{f.size_in or '—'} → {f.size_out or '—'}"),
                ("Caudal salida", f"{_c(f.q_out, 0)} m³/h"),
                ("Velocidad entrada / salida", f"{_c(f.v_in, 2)} / {_c(f.v_out, 2)} m/s"),
                ("Coeficiente K", "PENDIENTE" if f.k is None else _c(f.k, 2)),
                ("ΔP", "PENDIENTE" if f.dp is None else f"{_c(f.dp)} Pa"),
                ("Fuente", f.source or "—")]
        if f.detail:
            rows.append(("Detalle", f.detail))
        title = f"Pieza {ident} · {f.kind}"
        warns = _warns_for(res, ident)
        if f.k is None:
            warns.append("Coeficiente pendiente: la pieza no está en las tablas (PENDIENTE)")
        return title, rows, warns
    t = res.terminals[ident]
    rows = [("Modelo", t.model), ("Medida", t.size or "—"), ("Caudal", f"{_c(t.q, 0)} m³/h"),
            ("ΔP del terminal", "PENDIENTE" if t.dp_terminal is None else f"{_c(t.dp_terminal)} Pa"),
            ("ΔP hasta aquí (total)", "PENDIENTE" if t.dp_total is None else f"{_c(t.dp_total)} Pa"),
            ("Exceso sobre el camino crítico", "camino crítico" if t.critical else
             ("—" if t.imbalance is None else f"{_c(t.imbalance)} Pa")),
            ("LwA", "—" if t.lwa is None else f"{_c(t.lwa, 0)} dB(A)"),
            ("Velocidad efectiva (Vk)", "—" if t.vk is None else f"{_c(t.vk, 2)} m/s"),
            ("Alcance", "—" if t.throw is None else f"{_c(t.throw, 1)} m"),
            ("Datos de", t.dp_source)]
    if t.fit_note:
        rows.append(("Colocación", t.fit_note))
    warns = _warns_for(res, t.name, ident)
    for txt in (t.dp_source, t.fit_note):
        if txt and "AVISO" in txt and txt not in warns:
            warns.append(txt[txt.index("AVISO"):])
    return f"Terminal {t.name} · {t.model}", rows, warns


def warn_points(net, res) -> List[Tuple[Vec, str, str, str]]:
    """[(punto, tipo, id, aviso)] de los elementos con avisos, para marcarlos en el modelo."""
    xyz = lambda n: net.nodes[n].xyz
    out = []
    for s in res.segments.values():
        w = describe(net, res, "seg", s.id)[2]
        if w:
            a, b = xyz(s.n_from), xyz(s.n_to)
            out.append((tuple((x + y) / 2 for x, y in zip(a, b)), "seg", s.id, w[0]))
    for f in res.fittings.values():
        w = describe(net, res, "fit", f.id)[2]
        if w:
            out.append((tuple(xyz(f.node)), "fit", f.id, w[0]))
    for t in res.terminals.values():
        w = describe(net, res, "term", t.id)[2]
        if w:
            out.append((tuple(xyz(t.node)), "term", t.id, w[0]))
    return out


def html(title: str, rows, warns) -> str:
    """Ficha en HTML para el panel."""
    tr = "".join(f'<tr><td style="color:#555;padding:2px 10px 2px 0">{k}</td><td><b>{v}</b></td></tr>'
                 for k, v in rows)
    w = "".join(f'<li style="color:#b8281d">{x}</li>' for x in warns)
    return (f'<h3 style="margin:0 0 6px 0">{title}</h3><table>{tr}</table>'
            + (f'<p style="margin:8px 0 2px 0"><b>Avisos</b></p><ul style="margin:0">{w}</ul>' if warns
               else '<p style="color:#1f9a55;margin-top:8px">✔ Sin avisos</p>'))
