# SPDX-License-Identifier: GPL-3.0-or-later
"""Planos DXF inventados (sin datos de obra) para probar el reconocimiento de arquitectura (core/arq.py):
una vivienda de tres locales con puertas y un pilar, y un garaje con rayas de plazas, coches y rectángulos."""


def ent(kind, *pairs):
    return f"0\n{kind}\n" + "".join(f"{c}\n{v}\n" for c, v in pairs)


def line(layer, a, b):
    return ent("LINE", (8, layer), (10, a[0]), (20, a[1]), (11, b[0]), (21, b[1]))


def poly(layer, pts, closed=True):
    body = "".join(f"10\n{x}\n20\n{y}\n" for x, y in pts)
    return f"0\nLWPOLYLINE\n8\n{layer}\n90\n{len(pts)}\n70\n{1 if closed else 0}\n" + body


def arc(layer, c, r, a0, a1):
    return ent("ARC", (8, layer), (10, c[0]), (20, c[1]), (40, r), (50, a0), (51, a1))


def text(layer, p, s, h=200):
    return ent("TEXT", (8, layer), (10, p[0]), (20, p[1]), (40, h), (1, s))


def mtext(layer, p, s, h=200):
    return ent("MTEXT", (8, layer), (10, p[0]), (20, p[1]), (40, h), (71, 5), (1, s))


def make(entities, blocks="", units=4):
    head = f"0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n{units}\n0\nENDSEC\n"
    blk = f"0\nSECTION\n2\nBLOCKS\n{blocks}0\nENDSEC\n" if blocks else ""
    return head + blk + f"0\nSECTION\n2\nENTITIES\n{entities}0\nENDSEC\n0\nEOF\n"


def vivienda() -> str:
    """Vivienda 10 × 8 m (muro de 250 mm): dormitorio abajo a la izquierda, cocina arriba a la izquierda y salón a
    la derecha con un pilar de 300 × 300. Capas A-MUROS, A-PUERTAS, S-COLS y A-ROTULOS."""
    e = ""
    W = "A-MUROS"
    e += poly(W, [(0, 0), (10000, 0), (10000, 8000), (0, 8000)])
    e += poly(W, [(250, 250), (9750, 250), (9750, 7750), (250, 7750)])
    # tabique vertical x = 5000-5100 con puerta y = 1000-1800
    for x in (5000, 5100):
        e += line(W, (x, 250), (x, 1000)) + line(W, (x, 1800), (x, 7750))
    e += line(W, (5000, 1000), (5100, 1000)) + line(W, (5000, 1800), (5100, 1800))
    # tabique horizontal y = 4000-4100 (de x = 250 a 5000) con puerta x = 2000-2800
    for y in (4000, 4100):
        e += line(W, (250, y), (2000, y)) + line(W, (2800, y), (5000, y))
    e += line(W, (2000, 4000), (2000, 4100)) + line(W, (2800, 4000), (2800, 4100))
    D = "A-PUERTAS"
    e += arc(D, (5100, 1000), 800, 0, 90) + line(D, (5100, 1000), (5900, 1000))       # abre hacia el salón
    e += arc(D, (2000, 4000), 800, 270, 360) + line(D, (2000, 4000), (2000, 3200))    # abre hacia el dormitorio
    e += poly("S-COLS", [(7000, 4000), (7300, 4000), (7300, 4300), (7000, 4300)])
    T = "A-ROTULOS"
    e += text(T, (1500, 2200), "DORMITORIO 1") + text(T, (1500, 1800), "S=17,89 m²", 150)
    e += mtext(T, (2600, 6000), r"{\fArial|b1;COCINA}\PSu: 17,34 m2")
    e += text(T, (6500, 6000), "SALÓN-COMEDOR")
    e += text(T, (4000, 8500), "VIVIENDA 1ºA")
    return make(e)


def garaje() -> str:
    """Garaje 40 × 20 m: fila de 10 plazas abajo (rayas, numeradas 1-10), fila de 10 arriba (rayas y 6 bloques
    COCHE de 4,4 × 1,8), 4 plazas rectangulares de 2,4 × 4,8 en medio y una plaza de moto de 1,0 × 2,2."""
    e = poly("MUROS", [(-300, -300), (40300, -300), (40300, 20300), (-300, 20300)])
    e += poly("MUROS", [(0, 0), (40000, 0), (40000, 20000), (0, 20000)])
    for k in range(11):
        x = 1000 + 2500 * k
        e += line("PLAZAS", (x, 0), (x, 5000)) + line("PLAZAS", (x, 15000), (x, 20000))
    for k in range(10):
        e += text("PLAZAS", (2150 + 2500 * k, 2500), str(k + 1), 300)
    blocks = ent("BLOCK", (8, "0"), (2, "COCHE_TURISMO"), (10, 0), (20, 0)) + poly("0", [
        (0, 0), (1800, 0), (1800, 4400), (0, 4400)]) + ent("ENDBLK", (8, "0"))
    for k in range(6):
        e += ent("INSERT", (8, "VEHICULOS"), (2, "COCHE_TURISMO"), (10, 1350 + 2500 * k), (20, 15300))
    for k in range(4):
        x = 8000 + 2600 * k
        e += poly("PLAZAS", [(x, 8000), (x + 2400, 8000), (x + 2400, 12800), (x, 12800)])
    e += poly("PLAZAS", [(30000, 9000), (31000, 9000), (31000, 11200), (30000, 11200)])
    e += poly("S-COLS", [(20000, 7000), (20400, 7000), (20400, 7400), (20000, 7400)])
    return make(e, blocks)


def garaje_con_sala() -> str:
    """El garaje de :func:`garaje` con una sala de ventiladores cerrada en la esquina de arriba a la derecha
    (interior 34000-40000 × 14000-20000, muro de 200 mm, rótulo «SALA DE VENTILADORES A PLENUM»), para el
    recorrido del garaje desde el menú (tests/freecad_real/clics_real.py, ``garaje_menu``)."""
    base = garaje()
    head, body = base.split("2\nENTITIES\n", 1)
    e = poly("MUROS", [(33800, 13800), (40000, 13800), (40000, 20000), (33800, 20000)])
    e += poly("MUROS", [(34000, 14000), (40000, 14000), (40000, 20000), (34000, 20000)])
    e += text("A-ROTULOS", (34500, 18800), "SALA DE VENTILADORES A PLENUM", 200)
    return head + "2\nENTITIES\n" + e + body


# pilares de un edificio de 40 × 20 m, a distancias desiguales (mm)
PILARES = [(x, y) for x in (0, 5200, 11000, 15800, 22400, 27000, 34100, 40000) for y in (0, 6100, 13300, 20000)]


def planta_dxf(dx=0.0, dy=0.0, pilares=PILARES, asc=(0.0, 0.0), coords=lambda x, y: (x, y)):
    """Planta de ese edificio para alinear: pilares, un ascensor con su aspa y su rótulo, y la fachada, desplazada
    (``dx``, ``dy``); ``asc`` mueve solo el ascensor."""
    def caja(x, y, a, b):
        return [coords(px + dx, py + dy) for px, py in ((x, y), (x + a, y), (x + a, y + b), (x, y + b))]
    e = "".join(poly("PILARES", caja(x - 200, y - 200, 400, 400)) for x, y in pilares)
    x, y = 18000 + asc[0], 8000 + asc[1]
    a, b, c, d = caja(x, y, 1600, 1800)
    e += poly("NUCLEO", [a, b, c, d]) + line("NUCLEO", a, c) + line("NUCLEO", b, d)
    e += text("ROTULOS", coords(x + 800 + dx, y + 900 + dy), "ASCENSOR")
    return make(e + poly("MUROS", caja(-300, -300, 40600, 20600)))
