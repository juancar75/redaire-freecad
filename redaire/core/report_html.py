# SPDX-License-Identifier: GPL-3.0-or-later
"""Informe de cálculo en HTML (botón *Calcular e informe*), una página para todas las redes.

Por cada red (circuito): resumen, avisos, **listado por recorridos** del ventilador a cada
terminal con el camino crítico primero (el formato del listado de conductos de EasyDuct: pieza a
pieza, con la ΔP acumulada hasta el final), tabla de tramos, piezas especiales, terminales, mediciones y piezas
UNE 100716/100717. Usa las mismas filas que el panel de resultados y el CSV (core/report.py),
así los tres dicen lo mismo. Se imprime a PDF desde el navegador.
"""
from __future__ import annotations

import datetime as _dt
import html
from typing import Iterable, List, Tuple

from .. import __version__
from .report import (FIT_HEAD, HANG_HEAD, PATH_HEAD, REG_HEAD, SEG_HEAD, TERM_HEAD, UNE_HEAD, bom_rows,
                     fitting_rows, hanger_rows, path_rows, segment_rows, summary_rows, terminal_rows,
                     registro_rows, une_rows)

CSS = """
body{font-family:Segoe UI,Arial,sans-serif;font-size:12px;color:#1d2733;margin:24px}
h1{font-size:20px;margin:0 0 4px} h2{font-size:16px;margin:28px 0 6px;border-bottom:2px solid #2c5f8a}
h3{font-size:13px;margin:16px 0 4px;color:#2c5f8a} h4{font-size:12px;margin:10px 0 2px} .meta{color:#5a6b7b;margin-bottom:16px}
table{border-collapse:collapse;margin:4px 0 8px;width:100%} th,td{border:1px solid #c9d3dc;padding:2px 5px;text-align:left}
th{background:#eef3f7} td.n{text-align:right} tr.crit td{background:#fff4e0}
.ok{color:#1b7a3a;font-weight:600} .bad{color:#b3261e;font-weight:600} .avisos li{margin:2px 0}
@media print{h2{page-break-before:always} h2.first{page-break-before:avoid}}
"""


def _esc(x) -> str:
    return html.escape("" if x is None else str(x))


def _num_like(x) -> bool:
    s = str(x).replace(",", ".").replace(" ", "")
    try:
        float(s)
        return True
    except ValueError:
        return False


def _table(head: List[str], rows: Iterable[list], crit: Iterable[int] = ()) -> str:
    crit = set(crit)
    out = ["<table><tr>" + "".join(f"<th>{_esc(h)}</th>" for h in head) + "</tr>"]
    for i, r in enumerate(rows):
        cls = ' class="crit"' if i in crit else ""
        out.append(f"<tr{cls}>" + "".join(
            f'<td class="n">{_esc(c)}</td>' if _num_like(c) else f"<td>{_esc(c)}</td>" for c in r) + "</tr>")
    out.append("</table>")
    return "\n".join(out)


def critical_order(res) -> Tuple[List[list], int]:
    """Filas de tramos con el camino crítico primero (en su orden) y luego el resto por número.

    Devuelve (filas, nº de tramos del camino crítico).
    """
    rows = segment_rows(res)
    by_id = {r[0]: r for r in rows}
    route = []
    if res.critical_terminal and res.critical_terminal in res.terminals:
        route = [s for s in res.terminals[res.critical_terminal].route if s in by_id]
    rest = [r for r in rows if r[0] not in route]
    return [by_id[s] for s in route] + rest, len(route)


def balance_parts(res) -> List[str]:
    """Tabla de equilibrado (core/balance.py): apertura y compuerta por terminal no crítico."""
    from .balance import balance
    try:
        b = balance(res, getattr(getattr(res, "settings", None), "air_temp", 20.0))
    except Exception:
        return []
    if b is None or not (b.items or b.ok):
        return []
    rows = [[i.terminal, f"{i.excess:.1f}", i.opening or "—",
             "—" if i.opening_lwa is None else f"{i.opening_lwa:.0f}",
             i.segment or "—", "—" if i.damper_angle is None else f"{i.damper_angle:.0f}",
             f"{i.residual:.1f}", "; ".join(i.notes) or i.source] for i in b.items]
    head = ["Terminal", "Exceso (Pa)", "Apertura", "LwA con apertura dB(A)", "Tramo compuerta",
            "Ángulo mariposa (°)", "Queda (Pa)", "Fuente / nota"]
    txt = (f"Tolerancia {b.tolerance:.1f} Pa (5 % del ΔP crítico, mínimo 2 Pa; criterio RedAire). "
           f"Equilibrados sin regular: {', '.join(b.ok) or 'ninguno'}.")
    return ["<h3>Equilibrado (aperturas de catálogo y compuertas de mariposa, SMACNA 1990 tabla 14-18)</h3>",
            f"<p>{_esc(txt)}</p>", _table(head, rows) if rows else "<p>Todos los ramales dentro de tolerancia.</p>"]


def network_section(res, label: str, first: bool = False) -> str:
    """Bloque HTML de una red."""
    st = getattr(res, "settings", None)
    name = label or getattr(st, "circuit_label", "") or "Red"
    ok = "ok" if res.validated else "bad"
    summ = [r for r in summary_rows(res) if r[0] not in ("Aviso", "Fabricación")]
    warns = [r[1] for r in summary_rows(res) if r[0] in ("Aviso", "Fabricación")]
    seg, ncrit = critical_order(res)
    h2 = '<h2 class="first">' if first else "<h2>"
    parts = [f"{h2}{_esc(name)}</h2>",
             f'<p>Estado: <span class="{ok}">{_esc(res.status)}</span></p>',
             "<h3>Resumen</h3>", _table(["Concepto", "Valor"], summ)]
    fs = getattr(res, "fan_selection", None)
    if fs is not None and fs.model:                      # curva del ventilador con el punto de trabajo
        from .fan_chart import svg
        chart = svg(fs.family, fs.model, fs.setting, fs.q, fs.required)
        if chart:
            parts += [f"<h3>Curva del ventilador: {_esc(fs.family)} {_esc(fs.model)} "
                      f"{_esc(fs.setting or '')}</h3>", chart,
                      f'<p class="nota">Curvas del catálogo del fabricante ({_esc(fs.source)}). Punto: caudal de la '
                      "red y presión necesaria; discontinua: curva de la red.</p>"]
    if warns:
        parts += ["<h3>Avisos</h3>", '<ul class="avisos">' + "".join(f"<li>{_esc(w)}</li>" for w in warns) + "</ul>"]
    paths = path_rows(res)
    if paths:
        parts.append("<h3>Listado por recorridos (del ventilador a cada terminal, el crítico primero)</h3>")
        for title, rows in paths:
            parts += [f"<h4>{_esc(title)}</h4>", _table(PATH_HEAD, rows)]
    parts += [f"<h3>Tramos (camino crítico primero: {ncrit} tramos sombreados)</h3>",
              _table(SEG_HEAD, seg, range(ncrit)),
              "<h3>Piezas especiales</h3>", _table(FIT_HEAD, fitting_rows(res)),
              "<h3>Terminales</h3>", _table(TERM_HEAD, terminal_rows(res)),
              *balance_parts(res),
              "<h3>Mediciones</h3>", _table(["Capítulo", "Descripción", "Cantidad", "m2", "kg"], bom_rows(res))]
    hang = hanger_rows(res)
    if hang:
        parts += ["<h3>Soportes (SMACNA DCS 2005 / IG C-10; comprobaciones UNE-EN 12236)</h3>",
                  _table(HANG_HEAD, hang)]
    une = une_rows(res)
    if une:
        parts += ["<h3>Piezas UNE 100716 / 100717</h3>", _table(UNE_HEAD, une)]
    regs = registro_rows(res)
    if regs:
        parts += ["<h3>Registros de inspección y limpieza (UNE-EN 12097:2007)</h3>", _table(REG_HEAD, regs)]
    return "\n".join(parts)


def html_report(items: List[Tuple[object, str]], title: str = "Red de conductos", date=None) -> str:
    """Informe completo. ``items``: [(Result, etiqueta del circuito)]."""
    date = date or _dt.date.today()
    head = (f"<!DOCTYPE html><html lang=\"es\"><head><meta charset=\"utf-8\"><title>{_esc(title)}</title>"
            f"<style>{CSS}</style></head><body>"
            f"<h1>{_esc(title)} — cálculo de redes de conductos</h1>"
            f'<div class="meta">RedAire {__version__} · {date.strftime("%d/%m/%Y")} · '
            f"{len(items)} red(es). Pérdidas de piezas: SMACNA HVAC Systems Duct Design (1990); "
            "medición: UNE 100716 / UNE 100717.</div>")
    idx = ""
    if len(items) > 1:
        idx = "<h3>Redes</h3>" + _table(["Red", "Estado", "Caudal (m3/h)", "ΔP crítica (Pa)"], [
            [lab or getattr(getattr(r, "settings", None), "circuit_label", "") or "Red", r.status,
             f"{r.q_total:.0f}", "-" if r.dp_critical is None else f"{r.dp_critical:.1f}"] for r, lab in items])
    body = "\n".join(network_section(r, lab, i == 0) for i, (r, lab) in enumerate(items))
    return head + idx + body + "</body></html>"


def write_html(items, path: str, title: str = "Red de conductos") -> str:
    """Escribe el informe en UTF-8 y devuelve la ruta."""
    with open(path, "w", encoding="utf-8") as f:
        f.write(html_report(items, title))
    return path
