# SPDX-License-Identifier: GPL-3.0-or-later
"""Tablas de resultados (listas de filas) reutilizadas por la CLI, la GUI y el CSV."""
from __future__ import annotations

import csv
from collections import defaultdict

from .model import SYSTEM_LABELS
from .solver import Result


def _f(x, nd=1):
    """Número con nd decimales, o 'PENDIENTE' si es None (nunca un 0 silencioso)."""
    return "PENDIENTE" if x is None else f"{x:.{nd}f}"


SEG_HEAD = ["Tramo", "Desde", "Hasta", "Q (m3/h)", "Nº term.", "L (m)", "Sección", "v (m/s)",
            "R (Pa/m)", "ΔP fricción", "ΔP accesorios", "ΔP tramo", "ΔP acumulada", "Material",
            "Chapa (m2)", "Esp. SMACNA", "Esp. adoptado", "kg", "Cumple", "Tubos", "Cuelgues",
            "Fuente espesor", "Medida fija", "v máx (m/s)", "Límite de velocidad"]


def segment_rows(res: Result):
    """Filas de la pestaña Tramos (cabecera SEG_HEAD)."""
    rows = []
    for s in sorted(res.segments.values(), key=lambda s: int(s.id[1:])):
        rows.append([s.id, s.n_from, s.n_to, f"{s.q:.0f}", s.n_terminals, f"{s.length:.2f}",
                     s.section.label() if s.section else "-", f"{s.v:.2f}", f"{s.r:.2f}",
                     f"{s.dp_friction:.1f}", _f(s.dp_fittings), _f(s.dp_total), _f(s.dp_cum),
                     s.material, f"{s.sheet_m2:.2f}",
                     "-" if s.thickness_nominal is None else s.thickness_nominal,
                     ("PENDIENTE" if s.thickness_src else "-") if s.thickness is None else s.thickness,
                     f"{s.kg:.1f}", "sí" if s.size_ok else "NO",
                     "-" if s.tubes is None else s.tubes,
                     "-" if s.hangers is None else (
                         f"{s.hangers} pares ({(s.hanger_info or {}).get('trapeze_key', '?')}, varilla "
                         f"{s.hanger_rod} mm)" if s.section and s.section.shape == "rectangular"
                         else f"{s.hangers} (varilla {s.hanger_rod} mm)"),
                     s.thickness_src or "-",
                     ({"ancho": "ancho bloqueado", "alto": "alto bloqueado"}.get(getattr(s, "lock", ""), "sí")
                      if getattr(s, "locked", False) else (
                         "cuello rejilla" if "cuello" in (getattr(s, "size_src", "") or "") else
                         "boca plenum" if getattr(s, "size_src", "") else "-")),
                     f"{s.v_max:.1f}" if s.v_max else "-", s.v_max_src or "-"])
    return rows


FIT_HEAD = ["Pieza", "Tipo", "Nudo", "Tramo salida", "Paso", "Ángulo", "Entrada", "Salida",
            "v salida", "K", "ΔP (Pa)", "Fuente", "Fabricación"]


def fitting_rows(res: Result):
    """Filas de la pestaña Piezas (cabecera FIT_HEAD), con K y su fuente."""
    rows = []
    for f in sorted(res.fittings.values(), key=lambda f: int(f.id[1:])):
        rows.append([f.id, f.kind, f.node, f.seg_out, f.path or "-", f.angle, f.size_in, f.size_out,
                     f"{f.v_out:.2f}", _f(f.k, 3), _f(f.dp), f.source, f.detail or "-"])
    return rows


TERM_HEAD = ["Terminal", "Nombre", "Nudo", "Q (m3/h)", "Modelo", "Medida", "ΔP propio", "LwA dB(A)",
             "Alcance X (m)", "Vk (m/s)", "ΔP total", "Exceso a regular", "Crítico", "Fuente ΔP",
             "Colocación"]


def terminal_rows(res: Result):
    """Filas de la pestaña Terminales (cabecera TERM_HEAD): modelo, medida, ΔP, ruido, regulación."""
    rows = []
    for t in sorted(res.terminals.values(), key=lambda t: int(t.id[1:])):
        rows.append([t.id, t.name, t.node, f"{t.q:.0f}", t.model, t.size or "-", _f(t.dp_terminal),
                     "-" if t.lwa is None else f"{t.lwa:.0f}", "-" if t.throw is None else f"{t.throw:.1f}",
                     "-" if t.vk is None else f"{t.vk:.1f}", _f(t.dp_total), _f(t.imbalance),
                     "← CRÍTICO" if t.critical else "", t.dp_source,
                     (getattr(t, "fit_note", "") or "-").replace("AVISO: ", "")])
    return rows


def summary_rows(res: Result, settings=None):
    """Filas de la pestaña Resumen: estado, caudal, camino crítico, ventilador, avisos y estanquidad."""
    st = getattr(res, "settings", None)
    rows = [["Estado", res.status],
            ["Circuito (desglose de mediciones)", getattr(st, "circuit_label", "") or "-"],
            ["Tipo de red / clase de presión", f"{SYSTEM_LABELS.get(res.system, res.system)} / {res.pressure:+.0f} Pa"
             + (f" ({res.pressure_class_src})" if getattr(res, "pressure_class_src", "") else "")],
            ["Clase de sellado (SMACNA C-1)", res.seal_class],
            ["Librería de accesorios", res.library],
            ["Caudal total (m3/h)", f"{res.q_total:.0f}"],
            ["ΔP camino crítico (Pa)", _f(res.dp_critical)],
            ["Terminal crítico", critical_name(res) or "-"],
            ["ΔP requerida ventilador (Pa)", _f(res.fan_dp_required)]]
    if res.fan_point:
        rows.append(["Punto de trabajo", f"{res.fan_point[0]:.0f} m3/h a {res.fan_point[1]:.0f} Pa"])
    if getattr(res, "fan_selection", None) is not None:
        from .equipment import fan_rows
        rows += fan_rows(res.fan_selection)
    snd = getattr(res, "fan_sound", None)
    if snd is not None:
        from .fan_sound import SIDE_LABELS
        if snd.lwa:
            for side, vals in snd.lwa.items():
                rows.append([f"Ventilador: LwA {SIDE_LABELS.get(side, side)} 63-8000 Hz (dB(A))",
                             "/".join(f"{v:.0f}" for v in vals) + f" · total {snd.total_a(side):.0f} dB(A) ({snd.status})"])
            rows.append(["Ventilador: fuente del ruido", snd.source])
        rows += [["Ventilador: nota (ruido)", n] for n in snd.notes]
    if getattr(res, "fan_power_w", None):
        from .une_en16798 import sfp, sfp_category
        p = sfp(res.q_total, res.fan_power_w)
        rows.append(["SFP del ventilador (UNE-EN 16798-3, tabla 16)",
                     f"{p:.0f} W/(m³/s) → {sfp_category(p)} ({res.fan_power_w:.0f} W absorbidos)"])
    if res.une and res.une.total:
        rows.append(["Superficie rectangular UNE 100716 (m2)", f"{res.une.total:.2f}"])
    if res.une and res.une.total_ml:
        rows.append(["Circular/oval UNE 100717 (ml)", f"{res.une.total_ml:.2f}"])
    if st is not None and getattr(st, "duct_type", None):
        from .insulation import DUCT_TYPES, MATERIALS
        from .insulation import DOUBLE_WALL, UNIONS
        txt = DUCT_TYPES.get(st.duct_type, st.duct_type)
        if st.duct_type == "climaver":
            from .climaver import product
            pr = product(st.climaver)
            m2 = sum(s.climaver_m2 for s in res.segments.values()) + sum(ln.m2 for ln in res.ins_lines)
            txt += f": {pr['label']} {pr['e']:g} mm, {m2:.2f} m² UNE 92315 (cara exterior)"
        if st.duct_type == "doble_pared":
            txt += f" {DOUBLE_WALL.get(st.double_wall, st.double_wall)}, {UNIONS.get(st.union, st.union)}"
        if st.duct_type not in ("sin_aislar", "climaver"):
            es = sorted({round(s.insulation_mm, 1) for s in res.segments.values() if s.section})
            txt += (f", {MATERIALS.get(st.insulation_material, {}).get('label', st.insulation_material).lower()} "
                    f"{'/'.join(f'{e:g}' for e in es)} mm ({st.location})")
            m2 = sum(s.insulation_m2 for s in res.segments.values())
            if m2:
                m2 += sum(ln.m2 for ln in res.ins_lines)
                txt += f", {m2:.2f} m² de aislamiento"
        rows.append(["Tipo de conducto", txt])
    fc = getattr(res, "fancoil", None)
    if fc is not None:
        rows.append(["Fancoil", fc.text])
    if st is not None and getattr(st, "nc", 0):
        from .acoustic import LOCATIONS, SRC, row_nc
        rows.append(["Criterio acústico", f"NC {st.nc:g} (fila {row_nc(st.nc)} de la tabla), "
                     f"{LOCATIONS.get(st.duct_zone, st.duct_zone).lower()}; troncal 100 %, ramales 80 %, "
                     f"ramales finales 50 % — {SRC}"])
    tot_m2 = sum(s.sheet_m2 for s in res.segments.values())
    tot_kg = sum(s.kg for s in res.segments.values())
    rows.append(["Superficie conducto perímetro × eje (m2)", f"{tot_m2:.2f}"])
    rows.append(["Peso chapa (kg)", f"{tot_kg:.1f}"])
    settings = settings or getattr(res, "settings", None)
    if settings is not None:
        from .une_en1507 import check
        rows += check(res, settings.leak_class, settings.signed_pressure)
    for w in res.warnings:
        rows.append(["Aviso", w])
    for w in res.fabrication_issues:
        rows.append(["Fabricación", w])
    return rows


def bom_rows(res: Result):
    """Mediciones agrupadas: m de conducto por sección y nº de piezas por tipo."""
    duct = defaultdict(lambda: [0.0, 0.0, 0.0, 0, 0])
    for s in res.segments.values():
        if not s.section:
            continue
        key = (s.material, s.section.shape, s.section.label(), s.thickness)
        d = duct[key]
        d[0] += s.length
        d[1] += s.sheet_m2
        d[2] += s.kg
        d[4] += s.hangers or 0
    rows = []
    for (m, shape, lab, t), v in sorted(duct.items(), key=lambda kv: str(kv[0])):
        desc = f"{m} {shape} {lab}" + (f" e={t} mm" if t else " e=PENDIENTE")
        rows.append(["Conducto", desc, f"{v[0]:.2f} m", f"{v[1]:.2f} m2", f"{v[2]:.1f} kg"])
        if v[4]:
            rows.append(["Soportación", f"cuelgues {lab} (SMACNA C-10)", f"{v[4]} ud", "", ""])
    if res.une and res.une.pieces:
        from .measure_une import summary_rows as une_rows
        rows += une_rows(res.une)
    pieces = defaultdict(int)
    for f in res.fittings.values():
        if f.kind == "adicional":
            continue  # no es una pieza de conducto
        desc = f"{f.kind} {f.path} {f.size_in}→{f.size_out}".replace("  ", " ")
        if f.kind == "codo":
            desc = f"codo {f.angle:.0f}° {f.size_out}" + (f" {f.detail}" if f.detail else "")
        pieces[desc] += 1
    rows += [["Pieza especial", d, f"{n} ud", "", ""] for d, n in sorted(pieces.items())]
    terms = defaultdict(int)
    for t in res.terminals.values():
        terms[f"{t.model} {t.size}" if t.model != "manual" else f"{t.name} ({t.q:.0f} m3/h)"] += 1
    rows += [["Terminal", d, f"{n} ud", "", ""] for d, n in sorted(terms.items())]
    return rows


PATH_HEAD = ["Ref.", "Tipo", "Q (m3/h)", "De (mm)", "Ancho/Ø (mm)", "Alto (mm)", "v (m/s)", "L (m)",
             "R (Pa/m)", "ΔP (Pa)", "ΔP acumulada hasta el final (Pa)"]


def _fit_label(f) -> str:
    """Nombre de la pieza con su tabla de origen (como «Codo CR3-1» en EasyDuct, aquí SMACNA)."""
    import re
    m = re.search(r"Tabla (14-\d+[A-Z]?)", f.source or "")
    tab = f" (SMACNA {m.group(1)})" if m else ""
    if f.kind == "codo":
        return f"Codo {f.angle:.0f}°{tab}"
    if f.kind == "reduccion":
        return f"Transición{tab}"
    if f.kind == "derivacion":
        return f"Te, {'paso recto' if f.path == 'recto' else 'ramal'}{tab}"
    if f.kind == "adicional":
        return f"Pérdida localizada: {f.detail}" if f.detail else "Pérdida localizada"
    if f.kind == "pantalon":
        return f"Pantalón, {f.subtype}{tab}"
    return f.kind


def path_rows(res: Result):
    """Listado por recorridos, como el de EasyDuct: [(título, filas)], el camino crítico primero.

    Cada recorrido va del ventilador a un terminal: por tramo, sus piezas (en el nudo de entrada),
    el tramo recto y las pérdidas localizadas del final; y el terminal. Los recorridos siguientes
    empiezan donde se separan de los ya listados. «ΔP acumulada hasta el final» = pérdida desde esa
    fila hasta la salida del terminal (incluida la fila), como la columna de EasyDuct.
    """
    out = []
    listed = set()
    terms = sorted(res.terminals.values(), key=lambda t: -(t.dp_total if t.dp_total is not None else -1))
    for t in terms:
        route = [s for s in t.route if s in res.segments]
        start = next((i for i, s in enumerate(route) if s not in listed), len(route))
        elems = []                                   # (ref, tipo, q, de, a, b, v, L, R, dp)
        for sid in route[start:]:
            sr = res.segments[sid]
            sec = sr.section
            fits = [res.fittings[f] for f in sr.fittings if f in res.fittings]
            for f in [f for f in fits if f.kind != "adicional"]:
                elems.append((f.id, _fit_label(f), f.q_out, None, None, None, f.v_out, None, None, f.dp))
            if sec is not None:
                circ = sec.shape == "circular"
                elems.append((sid, "Tramo recto", sr.q, sec.de_mm, sec.a, None if circ else sec.b, sr.v,
                               sr.length, sr.r, sr.dp_friction))
            for f in [f for f in fits if f.kind == "adicional"]:
                elems.append((f.id, _fit_label(f), f.q_out, None, None, None, None, None, None, f.dp))
        elems.append((t.name or t.id, f"Terminal {t.model} {t.size}".strip() if t.model != "manual" else "Terminal",
                      t.q, None, None, None, None, None, None, t.dp_terminal))
        rem = None
        if t.dp_total is not None:
            before = res.segments[route[start - 1]].dp_cum if start > 0 else 0.0
            rem = t.dp_total - (before or 0.0)
        rows = []
        for ref, kind, q, de, a, b, v, L, R, dp in elems:
            acum = "-" if rem is None else f"{rem:.1f}"
            g = lambda x, nd: "-" if x is None else f"{x:.{nd}f}"     # vacío = no aplica
            rows.append([ref, kind, g(q, 0), g(de, 0), g(a, 0), g(b, 0), g(v, 2), g(L, 2), g(R, 2),
                         _f(dp), acum])
            if rem is not None:
                rem = None if dp is None else rem - dp
        listed.update(route)
        title = f"{t.name or t.id}" + (" — camino crítico" if t.critical else "") + \
            (f" (desde el nudo {res.segments[route[start]].n_from})" if 0 < start < len(route) else "")
        out.append((title, rows))
    return out


HANG_HEAD = ["Tramo", "Sección", "L (m)", "Soportes", "Separación (m)", "Varilla Ø (mm)", "Fleje (mm)",
             "Trapecio (SMACNA 5-3M)", "Carril equivalente", "Carga vano (kg)", "Anclaje ×3 (kg)",
             "UNE-EN 12236", "Fuente"]


def critical_name(res: Result) -> str:
    """Marca del terminal crítico como la ve el técnico (RE-15), no su id interno (R5)."""
    t = (getattr(res, "terminals", None) or {}).get(res.critical_terminal)
    return (getattr(t, "name", "") or res.critical_terminal or "") if res.critical_terminal else ""


def hanger_rows(res: Result):
    """Soportes por tramo: SMACNA (tamaños y separación) + comprobaciones UNE-EN 12236."""
    rows = []
    for s in sorted(res.segments.values(), key=lambda s: int(s.id[1:]) if s.id[1:].isdigit() else 0):
        i = s.hanger_info
        if not s.hangers or not i:
            continue
        chk = i.get("en12236") or {}
        rect = s.section.shape == "rectangular"
        if chk.get("ok"):
            verdict = "CUMPLE"
        elif chk.get("notes"):
            verdict = "NO CUMPLE: " + "; ".join(chk["notes"])
        else:                                 # sin datos para comprobarlo (p. ej. trapecio sin espesor)
            verdict = "PENDIENTE"
        detail = "; ".join(x for x in (chk.get("vertical"), chk.get("deflection")) if x)
        rows.append([s.id, s.section.label(), f"{s.length:.2f}", f"{s.hangers} {('par' if s.hangers == 1 else 'pares') if rect else 'ud'}",
                     f"{i.get('spacing', 0):.1f}", str(i.get("rod")), str(i.get("strap") or "-"),
                     (i.get("trapeze") or "PENDIENTE").split(" (")[0] if rect else "-",
                     i.get("strut") or "-", _f(chk.get("load_kg")), _f(chk.get("anchor_kg")),
                     f"{verdict}" + (f" ({detail})" if detail else ""),
                     (i.get("src") or "") + ("; " + i["note"] if i.get("note") else "")])
    return rows


UNE_HEAD = ["Norma", "Pieza", "Ref.", "Medida", "L (m)", "Fórmula", "Medido", "Ud", "Nota"]


REG_HEAD = ["Registro", "Tramo", "Posición (m)", "Conducto", "Abertura A x B (mm)", "Cara", "Aislado",
            "Motivo", "Fuente"]


def registro_rows(res: Result):
    """Registros de inspección y limpieza (UNE-EN 12097, core/registros.py): emplazamiento, tamaño y tipo (4.1)."""
    return [[r.id, r.seg, f"{r.pos_m:.2f}", r.duct, r.size, r.face, "sí" if r.insulated else "no", r.reason, r.note]
            for r in getattr(res, "registros", []) or []]


def une_rows(res: Result):
    """Filas de la pestaña Piezas UNE (detalle pieza a pieza de UNE 100716/100717)."""
    if not res.une:
        return []
    return [[p.norm, p.kind, p.ref, p.size, f"{p.length:.2f}", f"{p.s_formula:.2f}", f"{p.s:.2f}", p.unit,
             (f"mínimo 1 {p.unit}. " if p.s > p.s_formula else "") + p.note] for p in res.une.pieces]


def write_csv(res: Result, path: str) -> None:
    """Exporta todas las tablas a un CSV con separador ';' (abre directo en Excel español)."""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        for title, head, rows in (("RESUMEN", ["Concepto", "Valor"], summary_rows(res)),
                                  ("TRAMOS", SEG_HEAD, segment_rows(res)),
                                  ("PIEZAS ESPECIALES", FIT_HEAD, fitting_rows(res)),
                                  ("TERMINALES", TERM_HEAD, terminal_rows(res)),
                                  ("MEDICIONES", ["Capítulo", "Descripción", "Cantidad", "m2", "kg"],
                                   bom_rows(res)),
                                  ("PIEZAS UNE 100716 / 100717", UNE_HEAD, une_rows(res)),
                                  ("REGISTROS UNE-EN 12097", REG_HEAD, registro_rows(res))):
            w.writerow([title])
            w.writerow(head)
            w.writerows(rows)
            w.writerow([])


def text_report(res: Result) -> str:
    """Informe en texto plano (lo usa la CLI)."""
    def table(head, rows):
        """Tabla de texto con columnas alineadas."""
        cols = list(zip(*([head] + [[str(c) for c in r] for r in rows]))) if rows else [[h] for h in head]
        widths = [max(len(str(c)) for c in col) for col in cols]
        fmt = lambda r: "  ".join(str(c).ljust(w) for c, w in zip(r, widths))
        return "\n".join([fmt(head), fmt(["-" * w for w in widths])] + [fmt(r) for r in rows])

    parts = ["== RESUMEN ==", table(["Concepto", "Valor"], summary_rows(res)),
             "\n== TRAMOS ==", table(SEG_HEAD[:13], [r[:13] for r in segment_rows(res)]),
             "\n== PIEZAS ESPECIALES ==", table(FIT_HEAD, fitting_rows(res)),
             "\n== TERMINALES ==", table(TERM_HEAD, terminal_rows(res))]
    return "\n".join(parts)
