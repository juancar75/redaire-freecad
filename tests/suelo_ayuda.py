# SPDX-License-Identifier: GPL-3.0-or-later
"""Del DXF y las cargas a los inventarios sin FreeCAD, para las pruebas: lo mismo que hace ``redagua/gui`` con sus objetos."""
from redagua.core import suelo_auto as auto
from redagua.core import suelo_calculo as calc
from redagua.core import suelo_codigo as cod
from redagua.core import suelo_inventario as iv
from redagua.core import suelo_juntas as jun
from redagua.core import suelo_medicion as med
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
    cat, paso = med.catalogo(marca), auto.paso_y_puertas(p)
    gs, grupos, por_n = [], [], {s.n: s for s in p.salas}
    for i, (c, filas) in enumerate(zip(p.colectores, auto.traza(p, ((cat or {}).get("colector") or {}).get("medidas"), Z, reserva=reserva)), 1):
        circ, calculos, van = [], [], {}
        areas = {s.n: sum(y.area_m2 for t, _, y, _ in filas if t is s) for s, *_ in filas}
        veces = {s.n: sum(t is s for t, *_ in filas) for s, *_ in filas}
        for s, x, e, partes in filas:
            xs, ys = [a for a, _ in e.puntos], [b for _, b in e.puntos]
            circ.append({"id": f"S{s.n}#{x.espiral}", "salida": x.salida + 1, "sala": f"S{s.n}", "partes": partes, "diametro": 16.0, "estado": "Correcto",
                         "centro": ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)})
            van[s.n] = van.get(s.n, 0) + 1
            calculos.append(auto.calculo_de(s, e, partes, areas[s.n], cod.completo(cod.circuito(f"C{i}", x.salida + 1), s.nombre.capitalize(), van[s.n], veces[s.n])))
        orden = sorted(range(len(circ)), key=lambda k: circ[k]["salida"])
        grupos.append(([calculos[k] for k in orden], calc.del_catalogo(cat)))
        gs.append({
            "id": f"Col{i}", "codigo": f"C{i}", "nombre": f"C{i}", "planta": "Baja", "pos": (*c.punto, 0.0), "sentido": c.sentido, "salidas": len(filas) + reserva,
            "catalogo": cat, "circuitos": [circ[k] for k in orden],
            "salas": [{"id": f"S{s.n}", "nombre": s.nombre.capitalize(), "contorno": s.contorno, "z": 0.0, "carga": s.carga_W, "muebles": s.muebles,
                       "mortero_mm": 45.0, "termostato": {"pos": (*s.termostato[0], 1500.0), "sentido": s.termostato[1]} if s.termostato else None}
                      for s in (por_n[k] for k in c.salas)] + [
                {"id": f"S{s.n}", "nombre": s.nombre.capitalize(), "contorno": s.contorno, "z": 0.0, "carga": 0.0, "mortero_mm": 45.0, "paso": True} for s in paso[i - 1][0]],
            "puertas": [{"centro": q.centro, "ancho": q.ancho, "salas": [f"S{n}" for n in q.lados]} for q in paso[i - 1][1]], **g})
    jun.prepara(gs)
    return [iv.inventario({**x, "resultado": r}) for x, r in zip(gs, calc.calcular_juntos(grupos))]
