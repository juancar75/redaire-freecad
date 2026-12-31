# SPDX-License-Identifier: GPL-3.0-or-later
"""Todo lo que hay en un suelo radiante, pieza a pieza, con su código, su zona, su colector, sus puertos y su medición. Sin FreeCAD ni Qt.

Es la única fuente del plano, el DXF, las tablas, la medición, el BC3 y el IFC: por eso dicen lo mismo (reglas de Juancar, 2026-12-31: todo
identificado, «todo tiene que tener un reflejo de IFC» y poder medir desde él). :func:`inventario` lo saca de lo dibujado.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from . import suelo_calculo as calc
from . import suelo_codigo as cod
from . import suelo_juntas as jun
from . import suelo_medicion as med
from . import suelo_regulacion as reg
from . import suelo_trazado as tz

Pt = Tuple[float, float]
ENTRADA, SALIDA, AMBOS = "Entrada", "Salida", "Entrada o salida"
LIBRE = "LIBRE"
PENDIENTE = med.PENDIENTE
#: conceptos de la medición, en su orden
TUBO, COLECTOR, RACOR, CABEZAL, TERMOSTATO, CAJA, MODULO, CABLE, PANEL, BANDA, MORTERO = (
    "tubo", "colector", "racor", "cabezal", "termostato", "caja", "modulo", "cable", "panel", "banda", "mortero")
ARMARIO, MARCO, LLAVES, CURVA, JUNTA, FUNDA = "armario", "marco", "llaves", "curva", "junta", "funda"
CONCEPTOS = (TUBO, RACOR, CURVA, FUNDA, COLECTOR, LLAVES, ARMARIO, MARCO, CABEZAL, TERMOSTATO, CAJA, MODULO, CABLE, PANEL, BANDA, JUNTA, MORTERO)
UNIDAD = {TUBO: "m", CABLE: "m", BANDA: "m", JUNTA: "m", PANEL: "m²", MORTERO: "m³", "tuberia": "m", "aislante": "m"}          # lo demás, en unidades
#: colores de lo que se dibuja con ``geo["solidos"]``: [(«prisma», contorno, z, alto, color) o («tubo», tramos, radio, color)]
COLORES = {"naranja": (0.95, 0.50, 0.05), "morado": (0.55, 0.15, 0.65), "celeste": (0.35, 0.75, 0.90), "negro": (0.15, 0.15, 0.15), "chapa": (0.78, 0.80, 0.82),
           "blanco": (0.97, 0.97, 0.97), "rojo": (0.86, 0.16, 0.12), "azul": (0.10, 0.40, 0.85), "azul_claro": (0.30, 0.65, 0.95), "laton": (0.80, 0.68, 0.38), "gris": (0.55, 0.60, 0.65),
           "verde": (0.10, 0.50, 0.25), "acero": (0.70, 0.74, 0.78), "aislante": (0.35, 0.35, 0.38, 0.7)}                # el cuarto número, transparencia
#: mm. HIPÓTESIS cuando el catálogo no lo da: banda (grueso y alto), junta (grueso y alto), armario (alto y fondo) y panel (base y tetones)
MEDIDAS = {"banda": (10.0, 150.0), "junta": (10.0, 100.0), "armario": (930.0, 120.0), "panel": (24.0, 22.0)}
EJE_TUBO = 55.0                                  # profundidad del eje del tubo bajo el suelo acabado

#: mm, representación en la pared: caja de conexiones y módulo que la amplía (HIPÓTESIS: no son las del fabricante)
ANCHO_CAJA = {CAJA: 250.0, MODULO: 140.0}


@dataclass
class Puerto:
    """Punto de conexión de una pieza. ``conecta``: código del puerto al que va unido, o cadena vacía si está libre."""
    codigo: str
    nombre: str
    sentido: str
    red: str                                     # Agua | Señal | Eléctrica
    medida: str
    pos: Tuple[float, float, float]
    conecta: str = ""
    nota: str = ""                               # por qué está sin conectar

    @property
    def estado(self) -> str:
        """Conectado, libre o por conectar."""
        return f"Conectado a {self.conecta}" if self.conecta else self.nota or LIBRE


@dataclass
class Pieza:
    """Una cosa del proyecto. ``medicion`` 0: va incluida en otra (``incluida_en``)."""
    codigo: str
    tipo: str
    nombre: str
    colector: str
    zona: str = ""                               # código de la zona (Z1.02)
    sala: str = ""
    medicion: float = 0.0
    incluida_en: str = ""
    datos: Dict[str, object] = field(default_factory=dict)
    puertos: List[Puerto] = field(default_factory=list)
    rel: Dict[str, object] = field(default_factory=dict)      # códigos relacionados
    geo: Dict[str, object] = field(default_factory=dict)      # tramos, cilindros, contorno, caja…
    id: str = ""                                 # identidad estable (no cambia si cambia el código)

    @property
    def unidad(self) -> str:
        """Unidad de su medición."""
        return UNIDAD.get(self.clase, "ud")

    @property
    def clase(self) -> str:
        """Tipo sin su variante: «codo|32» es un codo."""
        return self.tipo.split("|")[0]


@dataclass
class Zona:
    """Una sala de un colector, con sus circuitos y su canal."""
    codigo: str
    n: int
    sala: str
    contorno: List[Pt]
    z: float
    area_m2: float
    circuitos: List[str]
    carga_W: float
    termostato: str = ""
    canal: str = ""
    cabezales: List[str] = field(default_factory=list)
    bornes: List[str] = field(default_factory=list)            # el de cada cabezal (CX1.A01b)
    cable: str = ""
    cable_m: float = 0.0
    muebles: List[List[Pt]] = field(default_factory=list)
    id: str = ""


@dataclass
class Inventario:
    """Todo lo de un colector."""
    codigo: str
    nombre: str
    planta: str
    piezas: List[Pieza]
    zonas: List[Zona]
    resultado: calc.Resultado
    catalogo: dict
    materiales: List[med.Material]
    rollos: List[med.Rollo]
    planta_colector: List[Pt]
    conexion: str = reg.CABLE
    avisos: List[str] = field(default_factory=list)
    id: str = ""

    def de(self, tipo: str) -> List[Pieza]:
        """Piezas de un tipo."""
        return [p for p in self.piezas if p.tipo == tipo]

    def pieza(self, codigo: str) -> Pieza:
        """La pieza de ese código."""
        return next(p for p in self.piezas if p.codigo == codigo)


def inventario(g: dict) -> Inventario:
    """Inventario de un colector. ``g``: id, codigo, nombre, planta, pos, sentido, salidas, resultado, catalogo, conexion, altura_cable,
    circuitos [{id, salida, sala (id), partes (tramos de ``tz.curvado``), centro, calculo, diametro, estado}] y
    salas [{id, nombre, contorno, z, carga, muebles, mortero_mm, termostato: {pos, sentido} o None, paso: sin circuitos, solo pasan tubos}].
    De ``suelo_juntas.prepara``, si se conocen los huecos de paso: juntas, huecos, lineas y sin_partir."""
    if "lineas" not in g:
        jun.prepara([g])
    c, cat, r = g["codigo"], g.get("catalogo") or {}, g["resultado"]
    marca, pos, sen = cat.get("fabricante", PENDIENTE), tuple(g["pos"]), tuple(g["sentido"])
    cs = sorted(zip(g["circuitos"], r.circuitos), key=lambda x: x[0]["salida"])
    salas = {s["id"]: s for s in g["salas"]}
    orden = list(dict.fromkeys(x["sala"] for x, _ in cs))                 # zona 1: la de la primera salida; las de paso, al final
    orden += [s["id"] for s in g["salas"] if s.get("paso") and s["id"] not in orden]
    piezas: List[Pieza] = []
    zonas: List[Zona] = []
    cx, radio = cod.caja(c), g.get("conexion", reg.CABLE) == reg.RADIO
    alto_cable = g.get("altura_cable") or reg.DEFAULTS["altura_cable"]
    pcaja = tz.al_mundo((0.0, 30.0, reg.DEFAULTS["altura_caja"]), pos, sen)
    mcat = {k: cat.get(k) or {} for k in ("tubo", "colector", "racor", "cabezal", "termostato", "caja", "modulo", "cable", "panel", "banda", "aditivo", "armario", "llaves",
                                       "curva", "junta", "funda")}

    medidas = {**tz.COLECTOR, **(mcat["colector"].get("medidas") or {})}

    def fabrica(k):
        """Fabricante, modelo y referencia de una pieza, del catálogo."""
        d = mcat[k]
        return {"Fabricante": marca, "Modelo": d.get("nombre", PENDIENTE), "Referencia": d.get("ref") or PENDIENTE}
    for n, sid in enumerate(orden, 1):
        s = salas[sid]
        area = round(tz.area(s["contorno"]) / 1e6, 2)
        zonas.append(Zona(cod.de("Z", c, n), n, s["nombre"], list(s["contorno"]), s["z"], area,
                          [cod.circuito(c, x["salida"]) for x, _ in cs if x["sala"] == sid], s.get("carga", 0.0),
                          muebles=list(s.get("muebles") or []), id=sid))
    zona_de = {z.id: z for z in zonas}

    # circuitos, cabezales, racores
    medida_tubo = {}
    partes_n: Dict[str, int] = {}
    conecta: Dict[str, str] = {}
    for x, k in cs:
        i, z, cc = x["salida"], zona_de[x["sala"]], cod.circuito(c, x["salida"])
        partes_n[z.id] = kn = partes_n.get(z.id, 0) + 1
        ntot = len(z.circuitos)
        esp = mcat["tubo"].get("espesor", calc.DEFAULTS["espesor"])
        medida = medida_tubo[i] = f"Ø{x['diametro']:g}x{esp:g}".replace(".", ",")
        largo = round(sum(t.largo for q in x["partes"] for t in q) / 1000, 2)
        ida, ret = f"C{i}-ida", f"C{i}-retorno"
        radios = [t.radio for q in x["partes"] for t in q if t.radio]
        minimo = mcat["tubo"].get("radio_min_mm") or 5 * x["diametro"]
        justas = sum(q < minimo - 1 for q in radios)
        tr = [t for q in x["partes"] for t in q]
        conecta[ida], conecta[ret] = cc + "/I", cc + "/R"
        piezas.append(Pieza(cc, TUBO, cod.completo(cc, z.sala, kn, ntot), c, z.codigo, z.sala, largo, "",
                            {"Parte": f"{kn}/{ntot}", "Salida": i, "Trazado": x["estado"], **fabrica("tubo"), "Medida": medida,
                             "Curvas": len(radios), "Radio_minimo_dibujado_mm": round(min(radios, default=0.0)), "Radio_minimo_fabricante_mm": minimo,
                             "Curvas_mas_cerradas": justas},
                            [Puerto(cc + "/I", "Entrada del circuito", ENTRADA, "Agua", medida, tr[0].a, cod.puerto(c, ida)),
                             Puerto(cc + "/R", "Salida del circuito", SALIDA, "Agua", medida, tr[-1].b, cod.puerto(c, ret))],
                            {"calculo": k, "salida": i, "parte": (kn, ntot)}, {"partes": x["partes"], "centro": x["centro"],
                                                                              "radio": x["diametro"] / 2}, x["id"]))
        for clave in (ida, ret):
            p = cod.puerto(c, clave)
            piezas.append(Pieza("RC" + p[1:], RACOR, f"Racor de {p}", c, z.codigo, z.sala, 1, "", {**fabrica("racor"), "Puerto": p, "Circuito": cc},
                                rel={"puerto": p, "circuito": cc}, geo={"clave": clave}, id=f"{x['id']}|{clave}"))
        # curva guía al pie del colector y fundas en juntas y muros
        for clave, pre, k_, que in ((ida, "I", 0, "ida"), (ret, "R", 3, "retorno")):
            q = x["partes"][k_]
            pies = [t for t in q if t.radio and abs(t.eje[2]) < 0.9 and min(t.a[2], t.b[2]) < salas[z.id]["z"] - EJE_TUBO + 1]
            if mcat["curva"] and pies:
                piezas.append(Pieza(cod.de("G" + pre, c, i), CURVA, f"Curva guía de {cc}, {que}", c, z.codigo, z.sala, 1, "",
                                    {**fabrica("curva"), "Circuito": cc, "Radio_mm": round(pies[0].radio)}, rel={"circuito": cc},
                                    geo={"solidos": [("tubo", pies[:1], x["diametro"] / 2 + 4, "negro")]}, id=f"{x['id']}|{clave}"))
            ss, largo_f = jun.cruces(q, g["lineas"]), mcat["funda"].get("largo_mm") or jun.DEFAULTS["funda"]
            for n_, s_ in enumerate(ss):
                codigo = cod.de("F" + pre, c, i) + (chr(97 + n_) if len(ss) > 1 else "")
                piezas.append(Pieza(codigo, FUNDA, f"Funda de {cc}, {que}", c, z.codigo, z.sala, 1, "",
                                    {**fabrica("funda"), "Circuito": cc, "Longitud_mm": largo_f}, rel={"circuito": cc},
                                    geo={"solidos": [("tubo", tz.recorta(q, s_ - largo_f / 2, s_ + largo_f / 2),
                                                      x["diametro"] / 2 + (mcat["funda"].get("espesor_mm") or 5), "celeste")]},
                                    id=f"{x['id']}|{clave}|{n_}"))

    # termostatos, cables y caja
    canales = mcat["caja"].get("canales") or 0
    mx, cuantos = cod.modulo(c), [(z.n, len(z.circuitos)) for z in zonas if salas[z.id].get("termostato")]
    ampliada = reg.con_modulo(cuantos, mcat["caja"], mcat["modulo"])
    cajas = [mcat["caja"]] + ([mcat["modulo"]] if ampliada else [])
    pmod = tz.al_mundo((200.0, 30.0, reg.DEFAULTS["altura_caja"]), pos, sen)
    de_caja = [b for q in mcat["caja"].get("bornes") or () for b in q]
    bornes = reg.reparte_bornes(cuantos, [b for q in cajas for b in q["bornes"]]) if all(q.get("bornes") for q in cajas) else None
    pcx: List[Puerto] = []
    pmx: List[Puerto] = []
    for z in zonas:
        t = salas[z.id].get("termostato")
        if not t:
            continue
        z.termostato, z.canal = cod.de("T", c, z.n), f"{cx}.{z.n:02d}"
        z.cabezales = [cod.de("A", c, int(k.rsplit(".", 1)[1])) for k in z.circuitos]
        w = cod.de("W", c, z.n)
        en_mx = ampliada and z.n > canales
        borne = f"{mx if en_mx else cx}.T{z.n:02d}"
        z.bornes = [f"{cx if b in de_caja else mx}.A{b}" for b in bornes[z.n]] if bornes else [f"{cx}.A{a.rsplit('.', 1)[1]}" for a in z.cabezales]
        rel = {"zona": z.codigo, "canal": z.canal, "circuitos": z.circuitos, "cabezales": z.cabezales}
        piezas.append(Pieza(z.termostato, TERMOSTATO, f"{z.termostato} · {z.sala}", c, z.codigo, z.sala, 1, "",
                            {**fabrica("termostato"), "Conexion": reg.RADIO if radio else reg.CABLE, "Altura_mm": round(t["pos"][2] - z.z)},
                            [] if radio else [Puerto(z.termostato + "/X", "Señal del termostato", SALIDA, "Señal", "", tuple(t["pos"]), w + "/A")],
                            rel, {"pos": tuple(t["pos"]), "sentido": tuple(t["sentido"])}, z.id))
        if not radio:
            ruta = reg.ruta_cable(pcaja, sen, t["pos"], z.z + alto_cable, z.n - 1)
            z.cable, z.cable_m = w, round(tz.largo(ruta) / 1000, 2)
            piezas.append(Pieza(w, CABLE, f"{w} · {z.termostato} a {z.canal}", c, z.codigo, z.sala, z.cable_m, "",
                                {**fabrica("cable"), "Desde": z.termostato, "Hasta": borne, "Recorrido": "Propuesto, por el techo"},
                                [Puerto(w + "/A", "Extremo del termostato", ENTRADA, "Señal", "", ruta[-1], z.termostato + "/X"),
                                 Puerto(w + "/B", "Extremo de la caja", SALIDA, "Señal", "", ruta[0], borne)], rel, {"ruta": ruta}, z.id))
        (pmx if en_mx else pcx).append(Puerto(borne, f"Canal {z.n}: termostato", ENTRADA, "Señal", "", pmod if en_mx else pcaja, "" if radio else w + "/B",
                          f"Por radio con {z.termostato}" if radio else ""))
        for a, q in zip(z.cabezales, z.bornes):
            i = int(a.rsplit(".", 1)[1])
            pt = next(p for p in tz.puertos(g["salidas"], medidas) if p.clave == f"C{i}-retorno")
            alto = medidas["alto_retorno"] + medidas["diametro_barra"] / 2 + 57
            pa = tz.al_mundo((pt.pos[0], pt.pos[1], alto), pos, sen)
            suyo = q.startswith(mx + ".")
            (pmx if suyo else pcx).append(Puerto(q, f"Canal {z.n}: cabezal {a}", SALIDA, "Señal", "", pmod if suyo else pcaja, a + "/X"))
            piezas.append(Pieza(a, CABEZAL, f"{a} · abre {cod.circuito(c, i)}", c, z.codigo, z.sala, 1, "", {**fabrica("cabezal"), "Borne": q},
                                [Puerto(a + "/X", "Señal de la caja", ENTRADA, "Señal", "", pa, q)],
                                {**rel, "circuito": cod.circuito(c, i), "valvula": cod.de("V", c, i)}, {"clave": f"C{i}-retorno:cabezal"},
                                next(x["id"] for x, _ in cs if x["salida"] == i)))
    mandos = [z for z in zonas if z.canal]
    if mandos:
        usados, puestos = {z.n for z in mandos}, {b for z in mandos for b in z.bornes}
        tope = canales + (mcat["modulo"].get("canales") or 0 if ampliada else 0)
        for n in range(1, tope + 1):
            if n not in usados:
                m = n > canales
                (pmx if m else pcx).append(Puerto(f"{mx if m else cx}.T{n:02d}", f"Canal {n}: termostato", ENTRADA, "Señal", "", pmod if m else pcaja))
        if bornes:
            for lista, q, donde, d in ((pcx, cx, pcaja, mcat["caja"]), (pmx, mx, pmod, mcat["modulo"] if ampliada else {})):
                lista += [Puerto(f"{q}.A{b}", f"Borne {b}: cabezal", SALIDA, "Señal", "", donde) for x in d.get("bornes") or () for b in x if f"{q}.A{b}" not in puestos]
        pcx += [Puerto(cx + ".L", "Alimentación eléctrica", ENTRADA, "Eléctrica", "", pcaja, "", "Por conectar: cuadro eléctrico"),
                Puerto(cx + ".B", "Orden de marcha a la bomba o al generador", SALIDA, "Señal", "", pcaja, "", "Por conectar: producción")]
        piezas.append(Pieza(cx, CAJA, f"{cx} · Caja de conexiones de {c}", c, "", "", 1, "",
                            {**fabrica("caja"), "Canales": canales or PENDIENTE, "Canales_usados": sum(z.n <= (canales or z.n) for z in mandos),
                             "Cabezales": sum(b.startswith(cx + ".") for b in puestos), **({"Modulo": mx} if ampliada else {})}, pcx, {},
                            {"pos": pcaja, "sentido": sen}, g["id"]))
        if ampliada:
            pcx.append(Puerto(cx + ".M", "Conector del módulo que la amplía", SALIDA, "Señal", "", pcaja, mx + ".E"))
            pmx.append(Puerto(mx + ".E", "Conector a la caja", ENTRADA, "Señal", "", pmod, cx + ".M"))
            piezas.append(Pieza(mx, MODULO, f"{mx} · Módulo que amplía {cx}", c, "", "", 1, "",
                                {**fabrica("modulo"), "Canales": mcat["modulo"].get("canales") or PENDIENTE, "Canales_usados": sum(z.n > canales for z in mandos),
                                 "Cabezales": sum(b.startswith(mx + ".") for b in puestos), "Caja": cx, "Medidas": "Representación: las del módulo están PENDIENTES"},
                                pmx, {}, {"pos": pmod, "sentido": sen}, g["id"]))

    # colector, con sus piezas
    ps = []
    for p in tz.puertos(g["salidas"], medidas):
        i = p.clave[1:].split("-")[0] if p.clave.startswith("C") else ""
        sentido = {"C-ida": SALIDA, "C-retorno": ENTRADA, "general-ida": ENTRADA, "general-retorno": SALIDA}.get(
            ("C" if i else p.clave.split("-")[0]) + "-" + p.barra, AMBOS)
        nota = LIBRE if i else ("Por conectar: red general" if p.clave.startswith("general") else "De servicio")
        ps.append(Puerto(cod.puerto(c, p.clave), p.nombre, sentido, "Agua", medida_tubo.get(int(i), "") if i else PENDIENTE,
                         tz.al_mundo(p.pos, pos, sen), conecta.get(p.clave, ""), nota))
    cil = [(k, col, tz.al_mundo(a, pos, sen), tz.al_mundo(b, pos, sen), r_) for k, col, a, b, r_ in tz.piezas_colector(g["salidas"], medidas)]
    ref = (mcat["colector"].get("salidas") or {}).get(str(g["salidas"]))
    libres = [p.codigo for p in ps if p.estado == LIBRE]
    if mcat["llaves"]:
        piezas.append(Pieza(cod.propio("LL", c), LLAVES, f"Llaves de corte de {c}", c, "", "", 1, "", {**fabrica("llaves"), "Puertos": f"{c}.IG, {c}.RG"},
                            geo={"cilindros": [q for q in cil if q[0].startswith("general")]}, id=g["id"]))
    piezas += _armario(c, g, mcat["armario"], marca)
    con_racor = {p.geo["clave"] for p in piezas if p.tipo == RACOR}
    piezas.insert(0, Pieza(c, COLECTOR, f"{c} · {g['nombre']}" if g["nombre"] != c else c, c, "", "", 1, "",
                           {**fabrica("colector"), "Referencia": ref or PENDIENTE, "Salidas": g["salidas"], "Circuitos": len(cs),
                            "Puertos_libres": ", ".join(libres) or "Ninguno", "Medidas": "Las del fabricante, salvo la altura de montaje" if mcat["colector"].get("medidas") else
                            "Genéricas, no las del fabricante"}, ps, {},
                           {"cilindros": [q for q in cil if ":" not in q[0] and q[0] not in con_racor and not (mcat["llaves"] and q[0].startswith("general"))]}, g["id"]))
    for q in cil:                                    # caudalímetros y válvulas: van dentro del colector
        clave, _, parte = q[0].partition(":")
        i = int(clave[1:].split("-")[0]) if parte else 0
        if parte in ("caudalimetro", "valvula"):
            cc = cod.circuito(c, i)
            z = next((z for z in zonas if cc in z.circuitos), None)
            pre, que = ("Q", "Caudalímetro") if parte == "caudalimetro" else ("V", "Válvula termostática")
            k = next((p.rel["calculo"] for p in piezas if p.codigo == cc), None)
            piezas.append(Pieza(cod.de(pre, c, i), parte, f"{que} de {cc}" if z else f"{que} de la salida {i} (libre)", c, z.codigo if z else "",
                                z.sala if z else "", 0, c, {"Circuito": cc if z else LIBRE, **({"Caudal_ajuste_l_h": round(calc.caudal_l_h(r, k), 1)} if k else {})},
                                rel={"circuito": cc if z else ""}, geo={"cilindros": [q]}, id=f"{g['id']}|{i}"))
    for p in piezas:                                 # la geometría de lo que va en el colector
        if p.tipo in (RACOR, CABEZAL):
            p.geo["cilindros"] = [q for q in cil if q[0] == p.geo["clave"]]
    # lo que se mide por sala
    for z in zonas:
        s = salas[z.id]
        espesor = s["mortero_mm"] + g["circuitos"][0]["diametro"]
        cont = [(x, y) for x, y in z.contorno]
        base = {"contorno": cont, "z": z.z}
        mp = mcat["panel"]
        trozos = jun.banda(cont, [j for j in g["huecos"] if z.id in j.salas])
        grueso, alto = mcat["banda"].get("medidas_mm") or MEDIDAS["banda"]
        fondo = z.z - EJE_TUBO - g["circuitos"][0]["diametro"] / 2 - (mp.get("base_mm") or MEDIDAS["panel"][0])      # apoyo del panel
        piezas += [
            Pieza(cod.de("PA", c, z.n), PANEL, f"Panel aislante de {z.sala}", c, z.codigo, z.sala, z.area_m2, "",
                  {**fabrica("panel"), "Superficie_colocada_m2": z.area_m2}, geo={**base, "placa": mp.get("placa_mm"), "base": mp.get("base_mm") or MEDIDAS["panel"][0]}, id=z.id),
            Pieza(cod.de("BP", c, z.n), BANDA, f"Banda perimetral de {z.sala}", c, z.codigo, z.sala, round(sum(math.dist(*t) for t in trozos) / 1000, 2), "",
                  {**fabrica("banda"), "Grueso_mm": grueso, "Alto_mm": alto},
                  geo={**base, "trozos": trozos, "solidos": [("prisma", _tira(cont, a, b, grueso), fondo, alto, "naranja") for a, b in trozos]}, id=z.id),
            Pieza(cod.de("MO", c, z.n), MORTERO, f"Mortero de {z.sala}", c, z.codigo, z.sala, round(z.area_m2 * espesor / 1000, 3), "",
                  {"Espesor_mm": espesor, "Sobre_el_tubo_mm": s["mortero_mm"], "Aditivo": fabrica("aditivo")["Modelo"],
                   **({"Aditivo_kg": round(round(z.area_m2 * espesor / 1000, 3) * mcat["aditivo"]["kg_por_m3"], 2)} if mcat["aditivo"] else {})}, geo={**base, "espesor": espesor}, id=z.id)]
    grueso, alto = mcat["junta"].get("medidas_mm") or MEDIDAS["junta"]
    for n, j in enumerate(g["juntas"], 1):
        z = next((zona_de[i] for i in j.salas if i in zona_de and zona_de[i].circuitos), None) or next((zona_de[i] for i in j.salas if i in zona_de), None)
        nombres = [salas[i]["nombre"] if i in salas else g.get("nombres", {}).get(i, i) for i in j.salas]
        z0 = z.z - EJE_TUBO - g["circuitos"][0]["diametro"] / 2
        util = min(alto, salas[z.id]["mortero_mm"] + g["circuitos"][0]["diametro"])                                   # hasta la cara del mortero
        piezas.append(Pieza(cod.de("JU", c, n), JUNTA, "Junta entre " + " y ".join(nombres) if len(nombres) > 1 else f"Junta de {nombres[0]}", c, z.codigo, z.sala,
                            round(j.largo / 1000, 2), "", {**fabrica("junta"), "Motivo": j.motivo, "Estado": "PROPUESTA: la aprueba la dirección de obra",
                                                           "Criterio": jun.CRITERIO}, rel={"motivo": j.motivo},
                            geo={"a": j.a, "b": j.b, "solidos": [("prisma", _barra(j.a, j.b, grueso), z0, util, "morado")]}, id=f"{'+'.join(sorted(j.salas))}|{n}"))
    piezas.sort(key=lambda p: (0 if p.tipo == COLECTOR else 1,))
    avisos = reg.avisos([(z.canal, z.sala, len(z.cabezales)) for z in mandos], mcat["caja"], mcat["modulo"] if ampliada else None)
    if ampliada:
        avisos.append(f"{cx} lleva el módulo que la amplía ({mx}, {mcat['modulo']['nombre']}): son {len(mandos)} termostatos y {sum(n for _, n in cuantos)} cabezales, "
                      "y no caben en los bornes de la caja sola.")
    avisos += calc.sobre_diseno(r.circuitos, cat) + ([cat["aviso_panel"]] if cat.get("aviso_panel") else [])
    avisos += [f"{z.codigo} ({z.sala}) no tiene termostato: sus circuitos quedan siempre abiertos." for z in zonas if z.circuitos and not z.termostato]
    justas = sum(p.datos["Curvas_mas_cerradas"] for p in piezas if p.tipo == TUBO)
    if justas:
        avisos.append(f"{justas} curvas del centro de las espirales salen dibujadas con menos radio del que pide el fabricante "
                      f"({next(p.datos['Radio_minimo_fabricante_mm'] for p in piezas if p.tipo == TUBO):g} mm, doblando con ayuda): en obra se abren en bucle.")
    if g.get("puertas") is None:
        avisos.append("No sé dónde están las puertas, así que faltan las juntas de los huecos de paso y su perfil.")
    if g["juntas"]:
        avisos.append(f"Las {len(g['juntas'])} juntas son una propuesta ({jun.CRITERIO}): la UNE-EN 1264-4 deja el plano de juntas a quien proyecta el edificio.")
    if g["sin_partir"]:
        avisos.append("Losa de más de 40 m² o de 8 m sin sitio para una junta entre circuitos: " + ", ".join(g["sin_partir"]) + ". Hay que repartir sus circuitos de otra forma.")
    largas = jun.alargadas([(z.sala, z.contorno) for z in zonas])
    if largas:
        avisos.append("Losas más del doble de largas que de anchas (Uponor aconseja partirlas; no es exigencia de norma): " + ", ".join(largas) + ".")
    if libres:
        avisos.append("Puertos libres del colector: " + ", ".join(libres) + ".")
    rect = _rect(g["salidas"], pos, sen)
    inv = Inventario(c, g["nombre"], g["planta"], piezas, zonas, r, cat, [], [], rect, reg.RADIO if radio else reg.CABLE, avisos, g["id"])
    inv.materiales, inv.rollos = med.de_inventario(inv, g.get("pasos") or ())
    en_rollo = {n.split(" ")[0]: i for i, q in enumerate(inv.rollos, 1) for n, _ in q.cortes}
    for p in inv.de(TUBO):
        if p.codigo in en_rollo:
            p.datos["Referencia"] = mcat["tubo"]["rollos"][f"{inv.rollos[en_rollo[p.codigo] - 1].largo_m:.0f}"]
        p.datos["Rollo"] = f"{en_rollo[p.codigo]} ({inv.rollos[en_rollo[p.codigo] - 1].largo_m:.0f} m)" if p.codigo in en_rollo else PENDIENTE
    return inv


def _tira(cont, a: Pt, b: Pt, d: float) -> List[Pt]:
    """Rectángulo de grueso ``d`` pegado por dentro a un trozo de pared."""
    n = tz.pared_de(cont, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))[1]
    return [a, b, (b[0] + n[0] * d, b[1] + n[1] * d), (a[0] + n[0] * d, a[1] + n[1] * d)]


def _barra(a: Pt, b: Pt, d: float) -> List[Pt]:
    """Rectángulo de grueso ``d`` centrado en un segmento."""
    L = math.dist(a, b)
    n = (-(b[1] - a[1]) / L * d / 2, (b[0] - a[0]) / L * d / 2)
    return [(a[0] + n[0], a[1] + n[1]), (b[0] + n[0], b[1] + n[1]), (b[0] - n[0], b[1] - n[1]), (a[0] - n[0], a[1] - n[1])]


def _armario(c: str, g: dict, d: dict, marca: str) -> List[Pieza]:
    """El armario del colector y su marco con puerta, del ancho que da el fabricante para sus salidas; sin catálogo, el que hace falta y PENDIENTE."""
    n, pos, sen, m = g["salidas"], tuple(g["pos"]), tuple(g["sentido"]), tz.COLECTOR
    op = next((q for q in d.get("opciones") or () if q["salidas"][0] <= n <= q["salidas"][1]), {})
    x1 = (n - 1) / 2 * m["entre_salidas"] + m["extremo"]
    ancho = float(op.get("ancho") or math.ceil((2 * x1 + 160) / 50) * 50)
    alto, fondo = d.get("alto_mm") or MEDIDAS["armario"][0], d.get("fondo_mm") or MEDIDAS["armario"][1]
    z0, xc, e = -90.0, -10.0, 3.0

    def pl(xa, xb, ya, yb):
        return [tz.al_mundo(q, pos, sen)[:2] for q in ((xa, ya, 0), (xb, ya, 0), (xb, yb, 0), (xa, yb, 0))]
    a, b, z = xc - ancho / 2, xc + ancho / 2, pos[2] + z0
    chapas = [("prisma", pl(a, b, 0, e), z + 200, alto - 200, "chapa"), ("prisma", pl(a, a + e, 0, fondo), z, alto, "chapa"),
              ("prisma", pl(b - e, b, 0, fondo), z, alto, "chapa"), ("prisma", pl(a, b, 0, fondo), z + alto - e, e, "chapa")]
    comun = {"Fabricante": marca, "Ancho_mm": ancho, "Alto_mm": alto, "Fondo_mm": fondo, "Salidas": n,
             "Montaje": "Empotrado: se dibuja por delante de la pared. Comprobar el grueso del tabique"}
    ar, ma, planta = cod.propio("AR", c), cod.propio("MA", c), pl(a, b, 0, fondo)
    return [Pieza(ar, ARMARIO, f"Armario del colector {c}", c, "", "", 1, "", {**comun, "Modelo": d.get("nombre", PENDIENTE), "Referencia": op.get("ref") or PENDIENTE},
                  geo={"solidos": chapas, "planta": planta}, id=g["id"]),
            Pieza(ma, MARCO, f"Marco y puerta de {ar}", c, "", "", 1, "", {**comun, "Modelo": d.get("marco", PENDIENTE), "Referencia": op.get("marco") or PENDIENTE,
                                                                          "Armario": ar}, geo={"solidos": [("prisma", pl(a - 27, b + 27, fondo, fondo + 16), pos[2] + 109, 650.0, "blanco")]},
                  id=g["id"])]


def _rect(n: int, pos, sen) -> List[Pt]:
    """Rectángulo del colector en planta."""
    m = tz.COLECTOR
    x = (n - 1) / 2 * m["entre_salidas"] + m["extremo"] + 80
    return [tz.al_mundo(q, pos, sen)[:2] for q in ((-x, 0, 0), (x, 0, 0), (x, 130, 0), (-x, 130, 0))]


def placas(contorno: Sequence[Pt], placa: Optional[Sequence[float]]) -> List[Tuple[Pt, Pt]]:
    """Juntas de las placas del panel dentro de la sala, desde una esquina; sin medidas de placa, ninguna."""
    if not placa:
        return []
    out = []
    x0, x1 = min(p[0] for p in contorno), max(p[0] for p in contorno)
    y0, y1 = min(p[1] for p in contorno), max(p[1] for p in contorno)
    for eje, (lo, hi, paso) in enumerate(((x0, x1, placa[0]), (y0, y1, placa[1]))):
        for k in range(1, math.ceil((hi - lo) / paso)):
            v = lo + k * paso
            cortes = sorted(a[1 - eje] + (v - a[eje]) / (b[eje] - a[eje]) * (b[1 - eje] - a[1 - eje])
                            for a, b in tz._lados(contorno) if (a[eje] - v) * (b[eje] - v) < 0)
            for a, b in zip(cortes[::2], cortes[1::2]):
                out.append(((v, a), (v, b)) if eje == 0 else ((a, v), (b, v)))
    return out


# ------------------------------------------------------------------ tablas (las mismas en pantalla, plano y CSV)
CAB_CIRCUITOS = ("Circuito", "Zona", "Sala", "Parte", "Colector", "Impulsión", "Retorno", "Paso mm", "Tubo m", "W", "l/h", "Tubo mbar", "Colector mbar", "Ajuste mbar",
                 "Rollo")
CAB_ZONAS = ("Zona", "Sala", "m²", "Carga W", "Colector", "Circuitos")
CAB_CONEXIONES = ("Termostato", "Sala", "Canal", "Abre los circuitos", "Cabezales", "Bornes", "Cable", "Cable m")
CAB_PUERTOS = ("Puerto", "Qué es", "Sentido", "Red", "Medida", "Estado")


def filas_circuitos(v: Inventario) -> List[tuple]:
    """Una fila por circuito."""
    out = []
    for p in v.de(TUBO):
        k, i = p.rel["calculo"], p.rel["salida"]
        paso = f"{k.paso_mm:.0f}" + (f"/{k.paso_fachada_mm:.0f}" if k.area_fachada_m2 and k.paso_fachada_mm else "")
        out.append((p.codigo, p.zona, p.sala, p.datos["Parte"], v.codigo, cod.puerto(v.codigo, f"C{i}-ida"), cod.puerto(v.codigo, f"C{i}-retorno"), paso,
                    fijo(p.medicion), f"{k.q * k.area_m2:.0f}", f"{calc.caudal_l_h(v.resultado, k):.0f}", f"{k.dp_mbar:.0f}",
                    f"{k.dp_colector_mbar:.0f}" if v.resultado.con_colector else "-", f"{k.ajuste_mbar:.0f}", str(p.datos.get("Rollo", ""))))
    return out


def fijo(x: float, dec: int = 1) -> str:
    """Número con sus decimales fijos y coma, para que las columnas casen."""
    return f"{x:.{dec}f}".replace(".", ",")


def _rango(cs: Sequence[str]) -> str:
    """«C1.02 a C1.05» si van seguidos; si no, la lista."""
    if not cs:
        return "De paso"
    ns = [int(c.rsplit(".", 1)[1]) for c in cs]
    return f"{cs[0]} a {cs[-1]}" if len(cs) > 2 and ns == list(range(ns[0], ns[0] + len(ns))) else ", ".join(cs)


def filas_zonas(v: Inventario) -> List[tuple]:
    """Una fila por sala."""
    return [(z.codigo, z.sala, fijo(z.area_m2), f"{z.carga_W:.0f}", v.codigo, _rango(z.circuitos)) for z in v.zonas]


def _bornes(bs: Sequence[str]) -> str:
    """«CX1.A01a, A01b · MX1.A07»: la caja se dice una vez."""
    cajas = dict.fromkeys(b.split(".")[0] for b in bs)
    return " · ".join(f"{q}." + ", ".join(b.split(".")[1] for b in bs if b.startswith(q + ".")) for q in cajas)


def filas_conexiones(v: Inventario) -> List[tuple]:
    """Qué termostato manda en qué canal y qué abre."""
    return [(z.termostato, z.sala, z.canal, _rango(z.circuitos), _rango(z.cabezales), _bornes(z.bornes), z.cable or "Por radio",
             fijo(z.cable_m) if z.cable else "-") for z in v.zonas if z.termostato]


def filas_puertos(v: Inventario) -> List[tuple]:
    """Todos los puertos del colector, de la caja y de su módulo, con su estado."""
    return [(q.codigo, q.nombre, q.sentido, q.red, q.medida or "-", q.estado) for p in v.piezas if p.tipo in (COLECTOR, CAJA, MODULO) for q in p.puertos]


def revisa(vs: Sequence[Inventario]) -> List[str]:
    """Fallos de identificación: códigos vacíos o repetidos, y puertos unidos a algo que no existe o que no les corresponde."""
    out, vistos, puertos = [], set(), {}
    for v in vs:
        for p in v.piezas:
            if not p.codigo or not p.nombre:
                out.append(f"Hay algo sin código en {v.codigo}: {p.tipo} {p.nombre}".strip())
            if p.codigo in vistos:
                out.append(f"Código repetido: {p.codigo}.")
            vistos.add(p.codigo)
            for q in p.puertos:
                puertos[q.codigo] = q
    for q in puertos.values():
        if q.conecta and (q.conecta not in puertos or puertos[q.conecta].conecta != q.codigo):
            out.append(f"El puerto {q.codigo} dice que va a {q.conecta}, y {q.conecta} no va a él.")
    return out


def sin_conectar(vs: Sequence[Inventario]) -> List[Tuple[str, str]]:
    """(puerto, por qué) de los puertos que no van a nada, sin los de servicio."""
    return [(q.codigo, q.estado) for v in vs for p in v.piezas for q in p.puertos if not q.conecta and q.nota != "De servicio"
            and not q.nota.startswith("Por radio")]
