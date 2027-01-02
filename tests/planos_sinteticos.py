# SPDX-License-Identifier: GPL-3.0-or-later
"""Planos DXF inventados (sin datos de obra) para probar el reconocimiento de arquitectura (core/arq.py):
una vivienda de tres locales con puertas y un pilar, y un garaje con rayas de plazas, coches y rectángulos."""
import math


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


def sotano_sectores(copia: bool = False) -> str:
    """Sótano inventado para los sectores de incendio: garaje de 40 × 20 m con 10 plazas, cinco trasteros a un pasillo, escalera,
    sala de bombas, sala de extractores y un cuarto sin rótulo. Los recintos van en SUPUTIL menos el vestíbulo de la escalera,
    que solo está en MUROS. ``copia``: la planta otra vez, 100 m a la derecha, como en los planos con una copia de instalación."""
    import math
    salas = [(0, 0, 40000, 20000), (42400, 0, 46400, 5000), (0, 20200, 20000, 21400)]
    salas += [(i * 4000, 21600, i * 4000 + 3800, 24600) for i in range(5)]
    salas += [(40200, 6000, 44200, 10000), (40200, 10200, 44200, 14200), (40200, 14400, 44200, 18400)]
    vestibulo = (40200, 0, 42200, 3000)
    puertas = [(40100, 1000), (42300, 1000), (40100, 7000), (40100, 11000), (40100, 15000)]      # paredes verticales
    abajo = [(10000, 20100)] + [(i * 4000 + 1000, 21500) for i in range(5)]                       # paredes horizontales
    e = ""
    for dx in (0, 100000) if copia else (0,):
        def r(c):
            return [(c[0] + dx, c[1]), (c[2] + dx, c[1]), (c[2] + dx, c[3]), (c[0] + dx, c[3])]
        for c in salas:
            e += poly("MUROS", r(c)) + poly("SUPUTIL", r(c))
        e += poly("MUROS", r(vestibulo)) + poly("MUROS", r((-300, -300, 46700, 24900)))
        for x, y in puertas + abajo:
            pts = [(x + dx + 900 * math.cos(math.radians(9 * i)), y + 900 * math.sin(math.radians(9 * i))) for i in range(11)]
            e += poly("PUERTAS", pts, False)
        for k in range(10):
            x = 1000 + 2600 * k + dx
            e += poly("PLAZAS", [(x, 1000), (x + 2400, 1000), (x + 2400, 5800), (x, 5800)])
        for p, t in (((41000, 8000), "CUARTO PCI"), ((41000, 12000), "SALA DE EXTRACTORES")):
            e += text("ROTULOS", (p[0] + dx, p[1]), t, 250)
    return make(e)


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


#: vivienda_suelo: (nombre, contorno interior x0 y0 x1 y1, puerta x0 x1, muebles x0 y0 x1 y1)
SUELO = (("SALÓN", (0, 0, 7000, 4300), (2700, 4300), ()),
         ("COCINA", (7100, 0, 11700, 4300), (7300, 8100),
          ((7100, 0, 11700, 620), (11080, 620, 11700, 3300), (8700, 1750, 9900, 2450))),
         ("DORMITORIO 1", (0, 5700, 3600, 9500), (2600, 3400), ()),
         ("BAÑO", (3700, 5700, 5800, 9500), (3850, 4650), ((3700, 8600, 5800, 9500), (5250, 6900, 5800, 7600))),
         ("DORMITORIO 2", (5900, 5700, 8800, 9500), (6100, 6900), ()),
         ("DORMITORIO 3", (8900, 5700, 11700, 9500), (9100, 9900), ()))


def vivienda_suelo() -> str:
    """Vivienda inventada de 12,3 × 10,1 m para el suelo radiante: seis salas a los lados de un pasillo (y de 4400 a
    5600), con puertas, muebles de cocina, ducha y lavabo."""
    W, D, M, T = "A-MUROS", "A-PUERTAS", "A-MOBILIARIO", "A-ROTULOS"
    e = poly(W, [(-300, -300), (12000, -300), (12000, 9800), (-300, 9800)])
    pasillo = {4400: [], 5600: []}
    for n, (x0, y0, x1, y1), (p0, p1), muebles in SUELO:
        sur = y0 == 0
        yp, yo, yc = (y1, y0, 4400) if sur else (y0, y1, 5600)
        e += poly(W, [(p0, yp), (x0, yp), (x0, yo), (x1, yo), (x1, yp), (p1, yp)], closed=False)
        pasillo[yc].append((p0, p1))
        for p in (p0, p1):
            e += line(W, (p, yp), (p, yc))
        hojas = [(p0, 1)] if p1 - p0 <= 900 else [(p0, 1), (p1, -1)]
        for p, s in hojas:                                                 # hojas hacia dentro de la sala
            a0 = {(True, 1): 270, (True, -1): 180, (False, 1): 0, (False, -1): 90}[(sur, s)]
            e += arc(D, (p, yp), 800, a0, a0 + 90) + line(D, (p, yp), (p, yp + (-800 if sur else 800)))
        for a, b, c, d in muebles:
            e += poly(M, [(a, b), (c, b), (c, d), (a, d)])
        e += text(T, (x0 + 300, (y0 + y1) / 2), n)
    for y, ps in pasillo.items():
        x = 0
        for p0, p1 in sorted(ps):
            e += line(W, (x, y), (p0, y))
            x = p1
        e += line(W, (x, y), (11700, y))
    e += line(W, (0, 4400), (0, 5600)) + line(W, (11700, 4400), (11700, 5600))
    return make(e)


def _tabiques(salas, hojas, ancho, alto) -> str:
    """Muros y puertas de una vivienda de salas rectangulares. ``hojas``: (x, y) de la bisagra, dirección del hueco, dirección de la hoja, y
    grueso del muro que atraviesa (dx, dy)."""
    W, D = "A-MUROS", "A-PUERTAS"
    e = poly(W, [(-250, -250), (ancho, -250), (ancho, alto), (-250, alto)])
    lados = []
    for x0, y0, x1, y1 in salas.values():
        lados += [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x0, y1), (x1, y1)), ((x0, y0), (x0, y1))]
    huecos = []
    for (x, y), u, h, g in hojas:
        a, b = (x, y), (x + 800 * u[0], y + 800 * u[1])
        for c in ((0, 0), g):
            huecos.append(((a[0] + c[0], a[1] + c[1]), (b[0] + c[0], b[1] + c[1])))
        for q in (a, b):
            e += line(W, q, (q[0] + g[0], q[1] + g[1]))
        fin = (x + 800 * h[0], y + 800 * h[1])
        a0, a1 = sorted(math.degrees(math.atan2(v[1], v[0])) % 360 for v in (u, h))
        if a1 - a0 > 180:
            a0, a1 = a1, a0
        e += line(D, a, fin) + arc(D, a, 800, a0, a1)
    for a, b in lados:
        i = 0 if a[1] == b[1] else 1
        cortes = sorted((p[i], q[i]) for p, q in huecos if p[1 - i] == q[1 - i] == a[1 - i] and p[i] >= a[i] and q[i] <= b[i])
        t = a[i]
        for c0, c1 in cortes + [(b[i], b[i])]:
            if c0 > t:
                e += line(W, (t, a[1]) if i == 0 else (a[0], t), (c0, a[1]) if i == 0 else (a[0], c0))
            t = c1
    return e


def piso_suelo() -> str:
    """Piso inventado de 14 × 9 m: pasillo de lado a lado, salón con ventanal, cocina con encimera en L (bloque), tres dormitorios, despacho, baño, y
    baño del dormitorio principal con la puerta al dormitorio, y terraza. Sofá y cama dibujados, que no quitan tubo."""
    M, T, V = "A-MOBILIARIO", "A-ROTULOS", "A-VENTANAS"
    salas = {"SALON-COMEDOR": (0, 0, 6000, 3300), "COCINA": (6100, 0, 9600, 3300), "PASILLO": (0, 3400, 13700, 4500),
             "DORMITORIO 1": (9700, 0, 13700, 3300), "DESPACHO": (0, 4600, 2400, 8000), "DORM. PPAL.": (2500, 4600, 6000, 9000),
             "BAÑO 2": (6100, 4600, 8300, 6800), "BAÑO 1": (8400, 4600, 10600, 6800), "DORMITORIO 2": (10700, 4600, 13700, 8000)}
    hojas = [((4000, 3300), (1, 0), (0, -1), (0, 100)), ((8000, 3300), (1, 0), (0, -1), (0, 100)),
             ((10000, 3300), (1, 0), (0, -1), (0, 100)), ((9000, 4600), (1, 0), (0, 1), (0, -100)),
             ((11000, 4600), (1, 0), (0, 1), (0, -100)), ((1000, 4600), (1, 0), (0, 1), (0, -100)),
             ((6100, 5200), (0, 1), (1, 0), (-100, 0)), ((4300, 4600), (1, 0), (0, 1), (0, -100))]
    e = _tabiques(salas, hojas, 13950, 9250)
    e += poly(V, [(1500, -250), (4500, -250), (4500, 0), (1500, 0)]) + poly(V, [(11000, -250), (12200, -250), (12200, 0), (11000, 0)])
    e += poly(M, [(8300, 7400), (8301, 7400)]) + poly(M, [(500, 500), (2900, 500), (2900, 1400), (500, 1400)])      # sofá
    e += poly(M, [(3000, 7000), (4500, 7000), (4500, 9000), (3000, 9000)])                                          # cama
    e += ent("INSERT", (8, M), (2, "ENCIMERA"), (10, 6100), (20, 0))
    e += poly(M, [(6100, 6050), (6800, 6050), (6800, 6800), (6100, 6800)])                                          # ducha del baño 2
    e += poly(M, [(8400, 6100), (10100, 6100), (10100, 6800), (8400, 6800)]) + poly(M, [(8600, 6250), (9900, 6250), (9900, 6650),
                                                                                       (8600, 6650)])               # bañera
    for n, (x0, y0, x1, y1) in salas.items():
        e += text(T, (x0 + 500, (y0 + y1) / 2 + 300), n)
    e += text(T, (6500, 8200), "TERRAZA")
    b = ent("BLOCK", (8, "0"), (2, "ENCIMERA"), (10, 0), (20, 0)) + poly("0", [(0, 0), (3500, 0), (3500, 600), (0, 600)]) + \
        poly("0", [(0, 600), (600, 600), (600, 2400), (0, 2400)]) + poly("0", [(1200, 100), (1900, 100), (1900, 500), (1200, 500)]) + \
        ent("ENDBLK")
    return make(e, b)


def casa_grande() -> str:
    """Casa inventada de 22 × 12 m con un salón de cuatro circuitos y más de doce en total: no caben en un colector."""
    M, T, V = "A-MOBILIARIO", "A-ROTULOS", "A-VENTANAS"
    salas = {"SALÓN": (0, 0, 9000, 6000), "COCINA": (9100, 0, 13500, 6000), "DESPACHO": (13600, 0, 17500, 6000), "GIMNASIO": (17600, 0, 22000, 6000),
             "PASILLO": (0, 6100, 22000, 7600), "DORMITORIO 1": (0, 7700, 4800, 12000), "BAÑO 1": (4900, 7700, 7400, 12000),
             "DORMITORIO 2": (7500, 7700, 11500, 12000), "DORMITORIO 3": (11600, 7700, 15600, 12000), "BAÑO 2": (15700, 7700, 18000, 12000),
             "DORMITORIO 4": (18100, 7700, 22000, 12000)}
    sur, norte = ((1, 0), (0, -1), (0, 100)), ((1, 0), (0, 1), (0, -100))
    hojas = [((x, 6000), *sur) for x in (4000, 11000, 15000, 19500)] + [((x, 7700), *norte) for x in (2000, 5800, 9000, 13200, 16400, 19600)]
    e = _tabiques(salas, hojas, 22250, 12250)
    for x0, x1 in ((1500, 6500), (18500, 21000)):
        e += poly(V, [(x0, -250), (x1, -250), (x1, 0), (x0, 0)])
    e += poly(M, [(9100, 0), (13500, 0), (13500, 600), (9100, 600)])                                                # encimera
    e += poly(M, [(4900, 11200), (7400, 11200), (7400, 12000), (4900, 12000)]) + poly(M, [(15700, 11200), (18000, 11200), (18000, 12000), (15700, 12000)])
    for n, (x0, y0, x1, y1) in salas.items():
        e += text(T, (x0 + 500, (y0 + y1) / 2 + 300), n)
    return make(e)


CARGAS_CASA = """Local;T. int. (°C);Calefacción (W)
Salón;21;3.300
Cocina;20;1.250
Despacho;20;1.150
Gimnasio;18;1.300
Dormitorio 1;20;1.050
Dormitorio 2;20;880
Dormitorio 3;20;870
Dormitorio 4;20;900
Baño 1;24;520
Baño 2;24;490
"""


CARGAS_PISO = """Local;Superficie (m²);T. int. (°C);Calefacción (W);Refrigeración (W)
Salón comedor;19,8;21;1.650;2.900
Cocina;11,6;20;620;1.100
Dormitorio 1;13,2;20;740;900
Dormitorio principal;15,4;20;910;980
Dormitorio 2;10,2;20;690;720
Baño 1;4,8;24;310;
Baño 2;4,8;24;290;
Despacho;8,2;20;480;500
Pasillo;15,1;20;180;
Total;103,1;;5.870;6.600
"""


#: carga de verano de la misma casa (inventada): total y sensible en la peor orientación, y la de toda la vivienda a la vez
CARGAS_VERANO = """Local;Refrigeración total W;Refrigeración sensible W;Hora
Dormitorio 1;770;650;17:00
Dormitorio 2;530;470;17:00
Dormitorio 3;530;470;17:00
Dormitorio 4;540;480;17:00
Salón;2260;1970;17:00
Cocina;1010;940;17:00
Despacho;680;620;17:00
Gimnasio;1220;860;17:00
Simultánea;7457;;17:00
"""


def garaje_bie() -> str:
    """Garaje inventado de 60 × 40 m para el PCI: una salida a cada lado, un núcleo de escalera en medio con su puerta, pilares y plazas."""
    L = []

    def pared(a, b, *huecos):
        """Pared con puertas de 900 mm: (distancia desde ``a``)."""
        k = math.dist(a, b)
        u = ((b[0] - a[0]) / k, (b[1] - a[1]) / k)
        g = math.degrees(math.atan2(u[1], u[0]))
        ini = 0.0
        for h in huecos:
            p, q = ((a[0] + u[0] * x, a[1] + u[1] * x) for x in (h, h + 900))
            L.append(line("MUROS", (a[0] + u[0] * ini, a[1] + u[1] * ini), p))
            L.append(line("PUERTAS", p, (p[0] - u[1] * 900, p[1] + u[0] * 900)))
            L.append(arc("PUERTAS", p, 900, g % 360, (g + 90) % 360))
            ini = h + 900
        L.append(line("MUROS", (a[0] + u[0] * ini, a[1] + u[1] * ini), b))
    pared((0, 0), (60000, 0))
    pared((60000, 0), (60000, 40000), 4500)
    pared((60000, 40000), (0, 40000))
    pared((0, 40000), (0, 0), 19500)
    pared((25000, 15000), (32000, 15000), 2500)
    pared((32000, 15000), (32000, 24000))
    pared((32000, 24000), (25000, 24000))
    pared((25000, 24000), (25000, 15000))
    L += [poly("PILARES", [(x - 200, y - 200), (x + 200, y - 200), (x + 200, y + 200), (x - 200, y + 200)]) for x in range(7500, 60000, 7500) for y in (7500, 30000)]
    L += [poly("PLAZAS", [(x, 100), (x + 2500, 100), (x + 2500, 5100), (x, 5100)]) for x in range(10000, 50000, 2500)]
    return make("".join(L))
