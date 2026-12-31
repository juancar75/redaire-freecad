# SPDX-License-Identifier: GPL-3.0-or-later
"""Del DXF y las cargas a los inventarios sin FreeCAD, para las pruebas: lo mismo que hace ``redagua/gui`` con sus objetos."""
from redagua.core import suelo_auto as auto
from redagua.core import suelo_calculo as calc
from redagua.core import suelo_codigo as cod
from redagua.core import suelo_inventario as iv
from redagua.core import suelo_medicion as med
from redagua.core import suelo_trazado as tz
from redaire.core import arq, dxf

Z = -55.0


def propuesta(plano: str, cargas: str, ruta, modulo=0.0, pasos=(100, 150, 200), **k):
    """(dibujo, propuesta) de un plano y sus cargas."""
    d = dxf.parse(plano.encode())
    salas = auto.leer(d, arq.roles_dict(arq.classify_layers(d)))
    with open(ruta, "w", encoding="utf-8") as fh:
        fh.write(cargas)
    assert not auto.casa(salas, auto.lee_cargas(str(ruta)))
    return d, auto.propon(salas, modulo, pasos=pasos, **k)


def inventarios(p: auto.Propuesta, marca="Uponor", reserva=0, **g):
    """Inventario de cada colector de una propuesta."""
    gs, grupos, puestos, por_n = [], [], [], {s.n: s for s in p.salas}
    datos = {s.n: tz.Sala(s.contorno, s.entrada, auto._espirales(s, 120.0), s.muebles) for s in p.salas if s.con_suelo}
    for i, c in enumerate(p.colectores, 1):
        ds = [datos[n] for n in c.salas]
        cs = tz.conectar(ds, c.punto, c.sentido, p.muros, ajenas=[x for n, x in datos.items() if n not in c.salas], obstaculos=puestos)
        puestos = puestos + auto.tubos_de(cs)
        n, circ, calculos, van = len(cs) + reserva, [], [], {}
        for x in cs:
            s, e, pos = por_n[c.salas[x.sala]], ds[x.sala].espirales[x.espiral], (*c.punto, 0.0)
            q = [(a, b, Z) for a, b in e.puntos]
            m = len(q) // 2
            baja = {k: tz.bajante(f"C{x.salida + 1}-{k}", n, r[0], Z, pos, c.sentido, ((med.catalogo(marca) or {}).get("colector") or {}).get("medidas")) + [(a, b, Z) for a, b in r] for k, r in (("ida", x.ida), ("retorno", x.retorno))}
            partes = [tz.curvado(baja["ida"], 40, 8), tz.curvado(q[:m + 1], 80, 8), tz.curvado(q[m:], 80, 8), tz.curvado(baja["retorno"][::-1], 40, 8)]
            tr = [t for r in partes for t in r]
            xs, ys = [a for a, _ in e.puntos], [b for _, b in e.puntos]
            circ.append({"id": f"S{s.n}#{x.espiral}", "salida": x.salida + 1, "sala": f"S{s.n}", "partes": partes, "diametro": 16.0, "estado": "Correcto",
                         "centro": ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)})
            van[s.n] = van.get(s.n, 0) + 1
            calculos.append(calc.Circuito(cod.completo(cod.circuito(f"C{i}", x.salida + 1), s.nombre.capitalize(), van[s.n], len(ds[x.sala].espirales)),
                                          e.area_m2, e.area_fachada_m2, s.paso, s.paso_ventanal, sum(t.largo for t in tr) / 1000,
                                          s.carga_W * e.area_m2 / sum(y.area_m2 for y in ds[x.sala].espirales), s.t_interior,
                                          curvas=[(t.angulo, t.radio) for t in tr if t.radio]))
        orden = sorted(range(len(circ)), key=lambda k: circ[k]["salida"])
        grupos.append(([calculos[k] for k in orden], calc.del_catalogo(med.catalogo(marca))))
        gs.append({
            "id": f"Col{i}", "codigo": f"C{i}", "nombre": f"C{i}", "planta": "Baja", "pos": (*c.punto, 0.0), "sentido": c.sentido, "salidas": n,
            "catalogo": med.catalogo(marca), "circuitos": [circ[k] for k in orden],
            "salas": [{"id": f"S{s.n}", "nombre": s.nombre.capitalize(), "contorno": s.contorno, "z": 0.0, "carga": s.carga_W, "muebles": s.muebles,
                       "mortero_mm": 45.0, "termostato": {"pos": (*s.termostato[0], 1500.0), "sentido": s.termostato[1]} if s.termostato else None}
                      for s in (por_n[k] for k in c.salas)], **g})
    return [iv.inventario({**x, "resultado": r}) for x, r in zip(gs, calc.calcular_juntos(grupos))]
