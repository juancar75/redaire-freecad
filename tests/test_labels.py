# SPDX-License-Identifier: GPL-3.0-or-later
"""Etiquetas de planta y DXF de la red."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from redaire.core import dxf, load_config, solve  # noqa: E402
from redaire.core import dxf_out, labels as lb  # noqa: E402
from test_core import _rect_side_grilles  # noqa: E402


def _res():
    net = _rect_side_grilles()
    return net, solve(net)


def _completo():
    cfg = load_config()
    cfg["etiquetas"] = dict(cfg["etiquetas"], modo="completo")
    return cfg


def test_labels():
    net, res = _res()
    items = lb.labels(net, res, _completo())
    tr = [i for i in items if i.kind == "tramo"]
    assert tr and all("m³/h" in i.text and "m/s" in i.text for i in tr)
    s = res.segments[tr[0].ref]
    assert s.section.label() in tr[0].text and lb._num(s.q) in tr[0].text
    assert all(-90 < i.angle <= 90 for i in items)
    assert not [i for i in tr if res.segments[i.ref].length < 0.6]        # sin cuellos de rejilla
    te = [i for i in items if i.kind == "terminal"]
    assert len(te) == len(res.terminals) and all(i.node_xy for i in te)
    assert [i for i in items if i.kind == "equipo"]
    assert lb._num(1234.5) == "1.234" or lb._num(1234.5) == "1.235"
    assert lb._num(3.25, 1) in ("3,2", "3,3")


def test_por_planta():
    a = lb.Label("tramo", "T1", "x", 0, 0, 3000)
    b = lb.Label("tramo", "T2", "x", 0, 0, 6500)
    out = lb.by_floor([a, b], [("Planta 1", 3000.0), ("Baja", 0.0), ("Planta 2", 6000.0)])
    assert out["Planta 1"] == [a] and out["Planta 2"] == [b] and out["Baja"] == []
    assert lb.by_floor([a], []) == {"": [a]}


def test_dxf(tmp_path):
    net, res = _res()
    items = lb.labels(net, res, _completo())
    p = str(tmp_path / "red.dxf")
    # colocación de planta: origen (1000, 500) escala 1, giro 0 → vuelve a coordenadas del plano
    to = lambda q: dxf.unplace_point(q, origin=(1000.0, 500.0))
    dxf_out.write(p, items, to)
    d = dxf.read(p)                                                   # nuestro lector lo abre
    assert {"RA_EJES", "RA_CONDUCTOS", "RA_TERMINALES"} <= set(d.layers) and not d.warnings
    raw = open(p, encoding="cp1252").read()
    for lay in dxf_out.LAYERS:
        assert lay in raw
    assert raw.count("\nTEXT\n") == sum(len(i.text.split("\n")) for i in items if i.text) and "m³/h" in raw
    tr = next(i for i in items if i.axis)
    x0 = tr.axis[0][0] + 1000.0
    assert f"{x0:.3f}" in raw                                         # deshecha la colocación
    n_ax = sum(1 for i in items if i.axis and i.kind != "flecha")
    assert len(d.layers["RA_EJES"]) == n_ax and len(d.layers["RA_CONDUCTOS"]) == 2 * n_ax
    n_fl = sum(1 for i in items if i.kind == "flecha")
    assert n_fl == sum(1 for i in items if i.kind == "tramo") and raw.count("\nSOLID\n") == n_fl


def test_flechas_sentido_del_aire():
    """Impulsión: del equipo a las rejillas; retorno: al revés (labels.py)."""
    import copy
    net, res = _res()
    fl = [i for i in lb.labels(net, res, load_config()) if i.kind == "flecha"]
    assert fl
    for f in fl:
        s = res.segments[f.ref]
        a, b = net.nodes[s.n_from].xyz, net.nodes[s.n_to].xyz
        assert f.axis[0] == (a[0], a[1]) and f.axis[1] == (b[0], b[1])
        (p0, p1), tri = lb.arrow_shape(f)
        assert (p1[0] - p0[0]) * (b[0] - a[0]) + (p1[1] - p0[1]) * (b[1] - a[1]) > 0
    net2 = copy.deepcopy(net)
    net2.settings.system = "retorno"
    fl2 = [i for i in lb.labels(net2, res, load_config()) if i.kind == "flecha"]
    assert all(f2.axis == (f.axis[1], f.axis[0]) for f, f2 in zip(fl, fl2))


def test_leyenda(tmp_path):
    """Modo por defecto: marcas cortas en planta y la tabla aparte (terminales iguales agrupados)."""
    net, res = _res()
    items = lb.labels(net, res, load_config())
    tr = [i for i in items if i.kind == "tramo"]
    assert all(i.text == i.ref for i in tr)
    assert all(i.text == res.terminals[i.ref].name for i in items if i.kind == "terminal")
    tabs = {t: (h, r) for t, h, r in lb.legend(items)}
    assert set(tabs) == {"Equipos", "Conductos", "Terminales"}
    head, rows = tabs["Conductos"]
    assert len(rows) == len(tr) and rows[0][1] == res.segments[rows[0][0]].section.label()
    head, rows = tabs["Terminales"]
    assert sum(int(r[-1]) for r in rows) == len(res.terminals)
    assert any("," in r[0] for r in rows)                     # R-01, R-02... en una fila
    p = str(tmp_path / "l.dxf")
    dxf_out.write(p, items, legend=lb.legend(items))
    raw = open(p, encoding="cp1252").read()
    assert "RA_LEYENDA" in raw and "CONDUCTOS" in raw and "Caudal (m³/h)" in raw
    assert "TERMINALES" in lb.legend_text(lb.legend(items))


def _sheet(arch=(), **lam):
    from redaire.core import sheet as sh
    net, res = _res()
    cfg = load_config()
    cfg["lamina"] = dict(lam)

    def make(hm):
        c = load_config()
        if hm:
            c["etiquetas"] = dict(c["etiquetas"], altura_texto=hm, separacion=hm * 2 / 3)
        return lb.labels(net, res, c)
    info = {"obra": "Oficina de prueba", "plano": "Climatización · conductos · Planta baja", "numero": "C-01",
            "empresa": "Ingeniería de Ejemplo, S.L.", "autor": "Técnico de Ejemplo", "titulacion": "ITI · Col. 00000"}
    return sh.build(make, info, arch, cfg), net, res


def test_lamina_escala_cajetin_y_dxf(tmp_path):
    from redaire.core import sheet as sh
    s, net, res = _sheet()
    assert s.paper == "A3" and s.scale in sh.SCALES and s.scale <= 100
    W, H = sh.PAPERS[s.paper]
    # todo dentro del marco y la red en el hueco del dibujo (a la izquierda de la columna)
    vx, vy, vw, vh = sh.viewport(s.paper, sh.legend_size(lb.legend(lb.labels(net, res, load_config())), 2.5))
    for p in s.prims:
        for x, y in p.pts:
            assert sh.MARGIN_L - 1e-6 <= x <= W - sh.MARGIN + 1e-6 and sh.MARGIN - 1e-6 <= y <= H - sh.MARGIN + 1e-6
        if p.layer in ("RA_CONDUCTOS", "RA_FLECHAS", "RA_TERMINALES"):
            assert all(vx - 1e-6 <= x <= vx + vw + 1e-6 for x, _ in p.pts)
    txt = [p.text for p in s.prims if p.kind == "text"]
    assert f"1:{s.scale}" in txt and "C-01" in txt and "Técnico de Ejemplo" in txt
    firma = [p for p in s.prims if p.kind == "text" and p.text == "Técnico de Ejemplo"][0]
    assert firma.align == "r" and firma.pts[0][0] > W - sh.MARGIN - 5      # firma a la derecha
    assert sum(1 for p in s.prims if p.layer == "RA_FLECHAS" and p.fill) == \
        sum(1 for i in lb.labels(net, res, load_config()) if i.kind == "flecha")
    assert {round(p.h, 6) for p in s.prims if p.layer == "RA_ETIQUETAS"} <= {2.5, 3.5}   # 2,5 mm; equipo 1,4 veces
    path = sh.write_dxf(s, str(tmp_path / "lamina.dxf"))
    d = dxf.read(path)
    assert {"RA_MARCO", "RA_CAJETIN", "RA_CONDUCTOS"} <= set(d.layers) and not d.warnings


def test_lamina_pdf(tmp_path):
    from redaire.core import pdf_out
    s, _, _ = _sheet(arch=[[(-5000.0, -5000.0), (60000.0, -5000.0)]], papel="A1", escala=50)
    assert s.paper == "A1" and s.scale == 50
    p = pdf_out.write(s, str(tmp_path / "lamina.pdf"))
    raw = open(p, "rb").read()
    assert raw.startswith(b"%PDF-1.4") and raw.rstrip().endswith(b"%%EOF")
    import re
    import zlib
    start = int(re.search(rb"startxref\n(\d+)", raw).group(1))
    assert raw[start:start + 4] == b"xref"
    for m in re.finditer(rb"(\d+) 0 obj", raw):                     # tabla xref coherente
        assert f"{m.start():010d}".encode() in raw[start:]
    body = zlib.decompress(re.search(rb"stream\n(.*)\nendstream", raw, re.S).group(1))
    assert b"(C-01) Tj" in body and b"1:50" in body and "Técnico".encode("cp1252") in body
    # la arquitectura se recorta al hueco del dibujo
    assert all(p.pts[1][0] - p.pts[0][0] < 841 for p in s.prims if p.layer == "RA_ARQ")


def test_leyenda_celdas_largas_en_varias_lineas():
    """Una lista larga de marcas no ensancha la leyenda hasta el marco: pasa a varias líneas (y la leyenda
    queda separada del marco)."""
    from redaire.core import sheet as sh
    marks = ", ".join(f"R1-EX-01-{i}" for i in range(18))
    tables = [("Terminales", ["Marcas", "Modelo", "Uds."], [[marks, "KOOLAIR 20-DH", "18"]])]
    w, hgt = sh.legend_size(tables, 2.5)
    assert w < (sh.CELL_CHARS + 30) * 0.6 * 2.5 + 6 * 2.5
    texts = [p.text for p in sh.legend_prims(0.0, 0.0, 2.5, tables) if p.kind == "text"]
    assert sum(1 for t in texts if t.startswith("R1-EX-01")) == 4 and "R1-EX-01-17" in texts[-3]
    assert hgt == sh.legend_size([("T", ["M", "Mo", "U"], [["x", "y", "z"]])], 2.5)[1] + 3 * 2 * 2.5
