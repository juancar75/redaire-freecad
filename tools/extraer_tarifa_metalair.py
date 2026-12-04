# SPDX-License-Identifier: GPL-3.0-or-later
"""Extrae las tablas de la tarifa MetalAir 2026 (PDF) a redaire/catalogs/tarifas/metalair_2026.json.

Uso:  python tools/extraer_tarifa_metalair.py Tarifa_metalAir_2026.pdf
Necesita ``pdftotext`` (poppler). El PDF no se guarda en el repositorio.

Las columnas se asignan por posición en el texto maquetado (pdftotext -layout): cada número
va a la cabecera más cercana. Páginas = páginas del PDF (la impresa es 1-2 menos).
"""
import json
import re
import subprocess
import sys
from pathlib import Path

NUM = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?")


def page(pdf, n):
    return subprocess.run(["pdftotext", "-layout", "-f", str(n), "-l", str(n), pdf, "-"],
                          capture_output=True, text=True, check=True).stdout.splitlines()


def val(s):
    return float(s.replace(".", "").replace(",", "."))


def tokens(line):
    return [(m.start(), m.end(), m.group()) for m in NUM.finditer(line)]


def pairs_page(pdf, n, names):
    """Página de varias tablas Ø → € lado a lado (cabeceras 'DIÁMETRO')."""
    lines = page(pdf, n)
    hdr = next(l for l in lines if l.count("DIÁMETRO") == len(names))
    starts = [m.start() for m in re.finditer("DIÁMETRO", hdr)]
    out = {k: {} for k in names}
    for l in lines[lines.index(hdr) + 1:]:
        tk = tokens(l)
        if len(tk) < 2 or "," in tk[0][2]:
            continue
        for i in range(0, len(tk) - 1, 2):
            d, p = tk[i], tk[i + 1]
            if "," in d[2] or "," not in p[2]:
                break
            col = min(range(len(starts)), key=lambda j: abs(starts[j] + 4 - d[0]))
            out[names[col]][str(int(val(d[2])))] = val(p[2])
    return out


def grid(lines, hdr_pred):
    """Tabla D/d: cabecera con los d; valores alineados a la derecha.

    La cabecera lleva tabuladores (posiciones no fiables), así que las posiciones de columna
    se toman agrupando los finales de número de todas las filas del bloque y las etiquetas, del orden de la cabecera.
    """
    out = {}
    i = 0
    while i < len(lines):
        if not hdr_pred(lines[i]):
            i += 1
            continue
        labels = [str(int(val(t))) for _, _, t in tokens(lines[i])]
        rows = []
        i += 1
        while i < len(lines) and not hdr_pred(lines[i]) and not lines[i].strip().startswith(("Nota", "tarifa")):
            tk = tokens(lines[i])
            if len(tk) >= 2 and "," not in tk[0][2]:
                rows.append((str(int(val(tk[0][2]))), tk[1:]))
            i += 1
        ends = []                      # columnas = grupos de finales de número (±3 car.)
        for e in sorted(e for _, tk in rows for _, e, _ in tk):
            if ends and e - ends[-1][-1] <= 3:
                ends[-1].append(e)
            else:
                ends.append([e])
        ends = [sum(g) / len(g) for g in ends]
        assert len(ends) == len(labels), (labels, ends)
        for row, tk in rows:
            for _, e, t in tk:
                j = min(range(len(ends)), key=lambda j: abs(ends[j] - e))
                out.setdefault(row, {})[labels[j]] = val(t)
    return out


ROW = re.compile(r"^\s*(\d{3,4})(?:\s*[-/]\s*(\d{3,4}))?\s")


def rows_page(pdf, n, cols, pair):
    """Tabla de filas «Ø» (o «Ø interior-Ø exterior» si pair) con una columna por pieza, en orden."""
    out = {}
    for l in page(pdf, n):
        m = ROW.match(l)
        if not m or bool(m.group(2)) != pair:
            continue
        nums = [val(t) for _, _, t in tokens(l[m.end():])]
        assert len(nums) == len(cols), (n, l, nums)
        key = f"{m.group(1)}-{m.group(2)}" if pair else m.group(1)
        out[key] = dict(zip(cols, nums))
    return out


def main(pdf):
    t = {}
    # p4 tubo helicoidal: Ø → espesor → €/ml
    lines = page(pdf, 4)
    hdr = next(l for l in lines if "0,5" in l and "1,0" in l)
    cols = [((s + e) / 2, tt) for s, e, tt in tokens(hdr)]
    tubo = {}
    for l in lines[lines.index(hdr) + 1:]:
        tk = tokens(l)
        if len(tk) >= 2 and "," not in tk[0][2]:
            d = str(int(val(tk[0][2])))
            if int(d) < 80:            # número de página, no un Ø
                continue
            tubo[d] = {min(cols, key=lambda c: abs(c[0] - (s + e) / 2))[1].replace(",", "."): val(x)
                       for s, e, x in tk[1:]}
    t["tubo_helicoidal"] = tubo
    t.update(pairs_page(pdf, 5, ["codo_30", "codo_45", "codo_60", "codo_90"]))
    t.update(pairs_page(pdf, 6, ["te_90", "te_45", "derivacion", "injerto_90", "injerto_45"]))
    t.update(pairs_page(pdf, 7, ["manguito", "manguito_fibra", "compuerta_regulacion",
                                 "gorro_chino", "caperuza"]))
    t.update(pairs_page(pdf, 8, ["manguito_pestana", "tapa", "abrazadera", "abrazadera_placa",
                                 "abrazadera_jabalcon"]))
    is_hdr = lambda l: l.strip().startswith("D/d")
    t["reduccion"] = grid(page(pdf, 13), is_hdr)
    t["te_reduccion_90"] = grid(page(pdf, 14), is_hdr)
    # pp. 22-27 pared doble (Ø interior-Ø exterior); pp. 28-29 aislado por dentro con espuma
    man = ["tubo_ml", "codo_45", "codo_90", "te_90", "manguito"]
    rap = ["liso_1m", "helicoidal_ml", "codo_45", "codo_90", "te_90"]
    for pg, var in ((22, "galva_galva"), (23, "inox_galva"), (24, "inox_inox")):
        t[f"doble_pared_{var}_manguitos"] = rows_page(pdf, pg, man, True)
    for pg, var in ((25, "galva_galva"), (26, "inox_galva"), (27, "inox_inox")):
        t[f"doble_pared_{var}_cierre_rapido"] = rows_page(pdf, pg, rap, True)
    ais = ["tubo_ml", "manguito", "codo_45", "codo_90", "te_90", "tapa"]
    t["aislado_interior_10"] = rows_page(pdf, 28, ais, False)
    t["aislado_interior_20"] = rows_page(pdf, 29, ais, False)
    return t


if __name__ == "__main__":
    tablas = main(sys.argv[1])
    dst = Path(__file__).resolve().parents[1] / "redaire/catalogs/tarifas/metalair_2026.json"
    base = json.loads(dst.read_text(encoding="utf-8")) if dst.exists() else {}
    for e in base.get("erratas", {}).get("corregidas", []):   # erratas confirmadas del PDF
        assert tablas[e["tabla"]][e["fila"]][e["columna"]] == e["pdf"], e
        tablas[e["tabla"]][e["fila"]][e["columna"]] = e["valor"]
    base["tablas"] = tablas
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: len(v) for k, v in tablas.items()})
