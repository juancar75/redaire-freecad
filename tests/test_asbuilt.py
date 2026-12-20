# SPDX-License-Identifier: GPL-3.0-or-later
"""As-built de garaje (core/asbuilt.py): reconstruir conductos y rejillas de un plano inventado.

El plano imita lo que exporta Revit: cada tramo es un rectángulo cerrado con su eje dibujado, el codo son dos
arcos (y el eje en arco), la reducción un trapecio, las rejillas rectángulos con lamas encima del conducto y las
etiquetas «A x B mm», «m3/h» y «RR-01 (500 m3/h)». Todo dibujado a escala ×2, como la instalación del ejemplo
real, para comprobar que la escala se deduce de las etiquetas.

Red (mm reales): principal 600x300 de x = 0 a 4800, reducción a 400x250 hasta x = 5000, recto hasta 9000, codo a
izquierdas de radio de eje 600 y subida 400x250 hasta y = 5000; ramal 300x200 hacia abajo en x = 2500 (te) hasta
y = −4000; rejillas 1000x300 en (1000, 0) y (9600, 3000).
"""
import math

from planos_sinteticos import arc, line, make, poly, text

from redaire.core import asbuilt, dxf

K = 2.0          # escala del dibujo de instalación
EX, ET = "CONDUCTOS_DE_EXTRACCION", "ETIQUETAS"


def _s(pts):
    return [(x * K, y * K) for x, y in pts]


def _rect(x0, y0, x1, y1):
    return poly(EX, _s([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))


def _grille(c, horizontal=True):
    cx, cy = c
    a, b = (500, 150) if horizontal else (150, 500)
    e = _rect(cx - a, cy - b, cx + a, cy + b)
    for k in range(1, 4):                      # lamas
        if horizontal:
            y = cy - b + k * 2 * b / 4
            e += line(EX, (K * (cx - a), K * y), (K * (cx + a), K * y))
        else:
            x = cx - a + k * 2 * a / 4
            e += line(EX, (K * x, K * (cy - b)), (K * x, K * (cy + b)))
    return e


def _label(p, size, flow, tag):
    x, y = p
    h = 150 * K
    return (text(ET, (K * x, K * y + 1.5 * h), tag, h) + text(ET, (K * x, K * y), size, h)
            + text(ET, (K * x, K * y - 1.5 * h), flow, h))


def plano() -> str:
    e = ""
    # principal 600x300, eje dibujado
    e += _rect(0, -300, 4800, 300) + line(EX, (0, 0), (4800 * K, 0))
    # reducción 600 → 400
    e += poly(EX, _s([(4800, -300), (5000, -200), (5000, 200), (4800, 300)]))
    # recto 400x250 hasta el codo
    e += _rect(5000, -200, 9000, 200) + line(EX, (5000 * K, 0), (9000 * K, 0))
    # codo de 90° a izquierdas, centro (9000, 600): caras r = 400 y 800, eje r = 600
    for r in (400, 600, 800):
        e += arc(EX, (9000 * K, 600 * K), r * K, 270, 360)
    # subida 400x250 (polilínea en U, abierta por abajo, como deja Revit junto al codo)
    e += poly(EX, _s([(9400, 600), (9400, 5000), (9800, 5000), (9800, 600)]), closed=False)
    # ramal 300x200 hacia abajo, tapa apoyada en la cara del principal
    e += _rect(2350, -4000, 2650, -300)
    # rejillas
    e += _grille((1000, 0)) + _grille((9600, 3000), horizontal=False)
    # etiquetas
    e += _label((1200, 1200), "600 x 300 mm", "1000 m3/h", "11")
    e += _label((6500, 900), "400 x 250 mm", "500 m3/h", "12")
    e += _label((3200, -2500), "300 x 200 mm", "0 m3/h", "13")
    e += text(ET, (K * 1000, K * 700), "RR-01 (500 m3/h)", 150 * K)
    e += text(ET, (K * 10300, K * 3000), "RR-02 (500 m3/h)", 150 * K)
    e += text(ET, (K * 3000, K * 8000), "Nº Rejillas: 2 de 1000x300 mm", 150 * K)
    return make(e)


def _read(**kw):
    d = dxf.parse(plano())
    roles = asbuilt.guess_layers(d)
    return d, roles, asbuilt.read(d, roles, **kw)


def test_capas_propuestas():
    d = dxf.parse(plano())
    roles = asbuilt.guess_layers(d)
    assert roles["extraccion"] == [EX]
    assert ET in roles["etiquetas"]
    assert roles["impulsion"] == []


def test_escala_deducida_de_las_etiquetas():
    _, _, ab = _read()
    assert ab.escala == 2.0
    assert "CONFIRMAR" in ab.escala_src
    # forzada por el técnico
    _, _, ab1 = _read(escala=2.0)
    assert ab1.escala_src == "elegida por el técnico"


def test_tramos_medidas_y_red_conectada():
    _, _, ab = _read()
    med = sorted(t.medida for t in ab.tramos)
    assert med.count("600x300") == 2           # partido por la te del ramal
    assert "400x250" in med and "300x200" in med
    t400 = next(t for t in ab.tramos if t.medida == "400x250")
    # recto + codo (esquina de tangentes en (9600, 0)) + subida, en un solo tramo
    assert math.isclose(t400.longitud_m, 4.7 + 5.0, abs_tol=0.05)
    assert any(math.dist(p, (9600, 0)) < 5 for p in t400.eje)
    assert t400.caudal_m3h == 500 and t400.etiqueta == "12"
    ramal = next(t for t in ab.tramos if t.medida == "300x200")
    # el ramal llega hasta el eje del principal (te)
    assert any(abs(p[1]) < 5 and abs(p[0] - 2500) < 5 for p in ramal.eje)
    assert math.isclose(ramal.longitud_m, 4.0, abs_tol=0.05)
    # todo conectado: cada tramo conoce a sus vecinos
    ids = {t.id for t in ab.tramos}
    for t in ab.tramos:
        assert set(t.conecta[0] + t.conecta[1]) <= ids
    assert sum(1 for t in ab.tramos if t.conecta[0] or t.conecta[1]) == len(ab.tramos)


def test_rejillas_con_nombre_y_caudal():
    _, _, ab = _read()
    assert len(ab.rejillas) == 2
    by = {r.nombre: r for r in ab.rejillas}
    assert set(by) == {"RR-01", "RR-02"}
    assert by["RR-01"].medida == "1000x300" and by["RR-01"].caudal_m3h == 500
    assert math.dist(by["RR-01"].pos, (1000, 0)) < 5
    assert math.dist(by["RR-02"].pos, (9600, 3000)) < 5
    assert by["RR-02"].tramo == next(t.id for t in ab.tramos if t.medida == "400x250")


def test_lamas_y_ejes_no_son_conductos():
    _, _, ab = _read()
    # ningún tramo de anchos raros (lamas a 75 mm, medio conducto entre cara y eje)
    assert all(t.alto_mm for t in ab.tramos), [t.medida for t in ab.tramos]


def test_red_de_redaire_y_medicion():
    _, _, ab = _read()
    net, avisos = asbuilt.to_network(ab, "extraccion")
    assert avisos == []
    assert len(net.terminals) == 2
    assert {t.name for t in net.terminals.values()} == {"RR-01", "RR-02"}
    # una sola red: todo conectado
    adj = net.adjacency()
    seen, todo = set(), [next(iter(adj))]
    while todo:
        n = todo.pop()
        if n not in seen:
            seen.add(n)
            for sid in adj[n]:
                sg = net.segments[sid]
                todo += [sg.n1, sg.n2]
    assert seen == set(net.nodes)
    # medidas bloqueadas
    assert {(s.fixed_w, s.fixed_h) for s in net.segments.values()} >= {(600, 300), (400, 250), (300, 200)}
    m = asbuilt.measure(ab)
    assert m["rejillas"][("extraccion", "1000x300")] == 2
    # a mano: 600x300 → 1,8 m de perímetro × 4,9 m; 400x250 → 1,3 × 9,7; 300x200 → 1,0 × 4,0 (+ uniones)
    assert 1.8 * 4.9 + 1.3 * 9.7 + 1.0 * 4.0 <= m["m2_rect"] <= 1.15 * (1.8 * 4.9 + 1.3 * 9.7 + 1.0 * 4.0) + 3


def test_sin_etiqueta_pregunta_el_alto():
    e = _rect(0, -300, 4800, 300)
    d = dxf.parse(make(e))
    ab = asbuilt.read(d, {"extraccion": [EX], "etiquetas": []})
    assert ab.escala == 1.0 and "CONFIRMAR" in ab.escala_src
    assert len(ab.tramos) == 1 and ab.tramos[0].alto_mm is None
    assert any("qué alto" in a for a in ab.avisos)
    m = asbuilt.measure(ab)
    assert m["m2_rect"] == 0 and any("sin alto" in a for a in m["avisos"])


def test_calculo_y_medicion_une_de_la_red():
    """La red reconstruida se calcula con el solver de RedAire y se mide por piezas (UNE 100716)."""
    from redaire.core import measure_une, solver
    from redaire.core.data import DEFAULTS
    _, _, ab = _read()
    net, _ = asbuilt.to_network(ab, "extraccion")
    net.set_source((9600.0, 5000.0, 0.0))
    res = solver.solve(net)
    secs = {s.section.label() for s in res.segments.values() if s.section}
    assert {"600x300", "400x250"} <= secs              # las medidas del plano, no las del dimensionado
    um = measure_une.measure(net, res, DEFAULTS)
    kinds = {p.kind for p in um.pieces}
    assert {"recto", "codo", "reduccion"} <= kinds
