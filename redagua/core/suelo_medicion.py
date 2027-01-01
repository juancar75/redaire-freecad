# SPDX-License-Identifier: GPL-3.0-or-later
"""Mediciones del suelo radiante: rollos de tubo, materiales por fabricante y BC3. Sin FreeCAD ni Qt.

Dos cosas distintas, que no se mezclan:

* **Medición**: lo que se instala (metros de tubo por circuito, m² de panel…). Es lo que va al presupuesto (BC3).
* **Compra**: en qué unidades lo vende el fabricante (rollos, cajas). Cada circuito va de una pieza, sin empalmes bajo el mortero,
  así que los rollos no salen de dividir los metros totales: hay que repartir los circuitos en ellos.

Los catálogos están en ``redagua/catalogs/suelo/*.json``, con su fuente y página. Lo que falta sale como PENDIENTE.
"""
from __future__ import annotations

import csv
import datetime as _dt
import glob
import json
import math
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

CATALOGOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs", "suelo")
SIN_ELEGIR = "Sin elegir"
PENDIENTE = "PENDIENTE"
#: HIPÓTESIS editables: punta de cada circuito para cortar y conectar, recortes de panel y mortero sobre el tubo
DEFAULTS = {"punta_m": 1.0, "recorte_panel": 0.05, "mortero_mm": 45.0}

#: cómo se mide cada pieza. Ninguna UNE de las usadas (1264-2 a -5) fija cómo medir para presupuesto: donde la 1264-4 manda en lo que se
#: instala, se cita; la forma de medirlo es un criterio propio y así se dice
CRITERIO_PROPIO = "Criterio propio (la UNE-EN 1264 no fija cómo se mide)"
CRITERIOS = {
    "tubo": "longitud del eje del tubo, de puerto a puerto del colector (espiral más ida y retorno). Sin puntas ni sobrantes, que van en la compra",
    "colector": "unidades, con sus caudalímetros y válvulas incluidos",
    "racor": "unidades, dos por circuito",
    "cabezal": "unidades, uno por circuito",
    "termostato": "unidades, uno por sala",
    "caja": "unidades, una por colector",
    "modulo": "unidades, uno por cada caja en la que no caben todos los cabezales o termostatos",
    "cable": "longitud del recorrido propuesto, de la caja al termostato. Sin puntas ni reserva",
    "armario": "unidades, uno por colector",
    "marco": "unidades, uno por armario",
    "llaves": "juegos de dos (ida y retorno), uno por colector",
    "curva": "unidades, dos por circuito: ida y retorno al pie del colector",
    "junta": "longitud del perfil: el ancho del hueco de paso o el de la losa que parte. Propuesta, a falta del plano de juntas del edificio",
    "funda": "unidades de 0,3 m, una por tubo y por cada muro o junta que cruza (UNE-EN 1264-4, 4.2.2.9.4)",
    "panel": "superficie de la sala entre paramentos, también bajo los muebles, y la de los pasillos por los que pasan los tubos. Sin recortes ni "
             "solapes, que van en la compra",
    "banda": "perímetro de la sala, menos los huecos de paso que llevan junta. Los pilares sueltos dentro de la sala no están incluidos. La UNE-EN 1264-4 (4.2.2.2) pide "
             "banda en paredes, pilares y marcos",
    "aditivo": "volumen de mortero por la dosis del fabricante",
    "mortero": "superficie de la sala por el espesor total, diámetro del tubo incluido, también en los pasillos por los que pasan los tubos. Sin descontar tubo ni tetones",
}
#: bomba de calor y red general (core/generador.py)
CRITERIOS.update({
    "tuberia": "longitud del eje, de pieza a pieza y por el vértice de los codos, sin descontarlos. Recorrido propuesto; sin recortes, que van en la compra",
    "aislante": "la misma longitud que su tubería, sin descontar accesorios ni llaves",
    "codo": "unidades", "te": "unidades", "adaptador": "unidades, uno por cada extremo de tubo que va a una rosca",
    "bomba": "unidades, con su bomba, su filtro y su válvula de seguridad incluidos", "interior": "unidades, con depósito, válvula de tres vías, resistencia y vaso incluidos",
    **{k: "unidades" for k in ("llave", "anticongelante", "diferencial", "vaso", "llenado", "retencion", "reductora", "purgador", "pasamuros", "soporte", "bandeja", "circulador")}, "cable_marcha": "longitud del recorrido propuesto. Sin puntas ni reserva"})


def criterio(tipo: str) -> str:
    """Cómo se ha medido un tipo de pieza, sin atribuir a una norma lo que no dice."""
    tipo = "cable_marcha" if tipo.startswith("cable|") else tipo.split("|")[0]
    return f"{CRITERIO_PROPIO}: {CRITERIOS[tipo]}." if tipo in CRITERIOS else ""


def fabricantes() -> Dict[str, dict]:
    """Catálogos instalados: fabricante → datos."""
    out = {}
    for f in sorted(glob.glob(os.path.join(CATALOGOS, "*.json"))):
        with open(f, encoding="utf-8") as fh:
            d = json.load(fh)
        out[d["fabricante"]] = d
    return out


#: qué panel, si no se dice otro
MAS_BARATO = "El más barato que cumpla"


def paneles(nombre: str) -> List[str]:
    """Lo que se puede elegir como panel de un fabricante; lo primero, lo que va por defecto."""
    return [MAS_BARATO] + [q["nombre"] for q in (fabricantes().get(nombre) or {}).get("paneles", ())]


def catalogo(nombre: str, panel: str = MAS_BARATO, r_min: float = 0.75) -> Optional[dict]:
    """Catálogo de un fabricante, o ``None`` si no se ha elegido. Si tiene varios paneles (de más barato a más caro), ``panel`` es el que se quiere;
    por defecto, el primero que llega a ``r_min`` (m²K/W). El tubo es el que pide ese panel."""
    cat = fabricantes().get(nombre)
    ops = (cat or {}).get("paneles")
    if ops:
        p = next((q for q in ops if q["nombre"] == panel), None) or next((q for q in ops if q["r_m2K_W"] >= r_min - 1e-6), None) or max(ops, key=lambda q: q["r_m2K_W"])
        cat["panel"], cat["tubo"] = p, {**cat["tubo"], **p.get("tubo", {})}
        if p["r_m2K_W"] < r_min - 1e-6:
            cat["aviso_panel"] = (f"El panel ({p['nombre']}) tiene {_coma(p['r_m2K_W'], 2)} m²K/W y el suelo está calculado con {_coma(r_min, 2)}: "
                                  "falta otra capa de aislante debajo o un panel mejor.")
    return cat


# ------------------------------------------------------------------ rollos
@dataclass
class Rollo:
    """Un rollo y los circuitos que se cortan de él."""
    largo_m: float
    cortes: List[Tuple[str, float]] = field(default_factory=list)

    @property
    def sobrante_m(self) -> float:
        """Metros que quedan en el rollo."""
        return self.largo_m - sum(m for _, m in self.cortes)


def rollos(circuitos: Sequence[Tuple[str, float]], largos: Sequence[float], punta_m: float = DEFAULTS["punta_m"]) -> List[Rollo]:
    """Rollos que hay que comprar para que cada circuito salga de una pieza, con los menos metros posibles y, a igualdad, menos
    rollos. Hasta 10 circuitos es el mejor reparto; con más, el mejor de varios tanteos."""
    largos = sorted(largos)
    piezas = sorted(((n, m + punta_m) for n, m in circuitos), key=lambda x: -x[1])
    largas = [n for n, m in piezas if m > largos[-1]]
    if largas:
        raise ValueError(f"No hay rollo de una pieza para {', '.join(largas)}: el mayor es de {largos[-1]:.0f} m.")

    def rollo(m):
        return next((x for x in largos if x >= m - 1e-9), None)
    if len(piezas) <= 10:
        n = len(piezas)
        suma = [sum(piezas[i][1] for i in range(n) if s >> i & 1) for s in range(1 << n)]
        mejor: List[tuple] = [(0.0, 0, 0)] + [(math.inf, 0, 0)] * ((1 << n) - 1)      # (metros, rollos, último grupo)
        for s in range(1, 1 << n):
            g, bajo = s, s & -s
            while g:
                if g & bajo:                         # el grupo lleva siempre la primera pieza que falta: sin repetir repartos
                    r = rollo(suma[g])
                    if r is not None:
                        a = mejor[s ^ g]
                        mejor[s] = min(mejor[s], (a[0] + r, a[1] + 1, g))
                g = (g - 1) & s
        out, s = [], (1 << n) - 1
        while s:
            g = mejor[s][2]
            out.append(Rollo(rollo(suma[g]), [piezas[i] for i in range(n) if g >> i & 1]))
            s ^= g
    else:
        planes = []
        for tope in largos:                          # llenar rollos de hasta este largo y ajustar cada uno al menor que valga
            plan: List[Rollo] = []
            for nombre, m in piezas:
                caben = [r for r in plan if r.sobrante_m >= m]
                if caben:
                    min(caben, key=lambda r: r.sobrante_m).cortes.append((nombre, m))
                else:
                    plan.append(Rollo(max(tope, rollo(m)), [(nombre, m)]))
            for r in plan:
                r.largo_m = rollo(sum(m for _, m in r.cortes))
            planes.append(plan)
        out = min(planes, key=lambda p: (sum(r.largo_m for r in p), len(p)))
    return sorted(out, key=lambda r: -r.largo_m)


# ------------------------------------------------------------------ materiales
@dataclass
class Obra:
    """Lo que se mide de un colector y sus salas."""
    colector: str
    salidas: int
    circuitos: List[Tuple[str, float]]               # nombre y metros reales de tubo
    salas: List[Tuple[str, float, float]]            # nombre, m² de suelo y m de perímetro
    d_ext: float = 16.0
    pasos: Sequence[float] = ()                      # pasos de tubo usados (mm)
    lineas: Dict[str, List[Tuple[str, float]]] = field(default_factory=dict)   # por tipo de pieza, ya medido (código y cantidad)


@dataclass
class Material:
    """Línea de la tabla de materiales. ``compra`` o ``referencia`` en PENDIENTE cuando falta el dato."""
    concepto: str
    unidad: str
    medicion: float
    referencia: str = PENDIENTE
    compra: str = PENDIENTE
    pagina: str = ""
    lineas: List[Tuple[str, float]] = field(default_factory=list)   # desglose de la medición
    nota: str = ""
    tipo: str = ""                                   # tipo de pieza del inventario (suelo_inventario)

    @property
    def total(self) -> float:
        """Suma del desglose: la misma cifra en la tabla, el BC3 y el IFC."""
        return round(sum(q for _, q in self.lineas), 3) if self.lineas else self.medicion


CAB_CRITERIOS = ("Material", "Ud.", "Cómo se ha medido")


def filas_criterios(obras: Sequence[Sequence[Material]]) -> List[tuple]:
    """Una fila por material medido, con su criterio."""
    return list(dict.fromkeys((m.concepto, m.unidad, criterio(m.tipo)) for ms in obras for m in ms if criterio(m.tipo)))


CABECERA = ("Concepto", "Referencia", "Medición", "Ud.", "Compra", "Página", "Nota")


def _coma(x: float, dec: int = 1) -> str:
    s = f"{x:.{dec}f}"
    return (s.rstrip("0").rstrip(".") if dec else s).replace(".", ",")


def _pag(d) -> str:
    return str(d["pagina"]) if d and d.get("pagina") else ""


def materiales(o: Obra, cat: Optional[dict], ajustes=None) -> Tuple[List[Material], List[Rollo]]:
    """Tabla de materiales de un colector con las referencias de su fabricante, y el reparto en rollos."""
    a, cat, plan = {**DEFAULTS, **(ajustes or {})}, cat or {}, []
    area, perim = sum(s[1] for s in o.salas), sum(s[2] for s in o.salas)
    out = []
    t = cat.get("tubo")
    tubo = Material(t["nombre"] if t else f"Tubo de {o.d_ext:.0f} mm", "m", sum(m for _, m in o.circuitos), pagina=_pag(t),
                    lineas=list(o.circuitos), tipo="tubo")
    if t:
        plan = rollos(o.circuitos, [float(x) for x in t["rollos"]], a["punta_m"])
        n = {}
        for r in plan:
            n[r.largo_m] = n.get(r.largo_m, 0) + 1
        tubo.referencia = " + ".join(t["rollos"][f"{x:.0f}"] for x in n)
        tubo.compra = " + ".join(f"{k} × rollo {x:.0f} m" for x, k in n.items())
        tubo.nota = f"sobran {_coma(sum(r.sobrante_m for r in plan), 0)} m; {_coma(a['punta_m'])} m de punta por circuito"
    out.append(tubo)
    c = cat.get("colector")
    m = Material(c["nombre"] if c else "Colector con caudalímetros y válvulas", "ud", 1, pagina=_pag(c),
                 lineas=[(f"{o.colector}, {o.salidas} salidas", 1)], nota=f"{o.salidas} salidas", tipo="colector")
    if c:
        ref = c["salidas"].get(str(o.salidas))
        m.referencia, m.compra = (ref, "1 ud") if ref else (PENDIENTE, PENDIENTE)
        m.nota += "" if ref else ": no hay en este catálogo"
    out.append(m)
    c = cat.get("racor")
    n2 = 2 * len(o.circuitos)
    out.append(Material(c["nombre"] if c else "Racor de tubo a colector", "ud", n2, c["ref"] if c else PENDIENTE,
                        f"{n2} ud" if c else PENDIENTE, _pag(c), [(x, 2) for x, _ in o.circuitos], "dos por circuito", "racor"))
    out += _accesorios(o, cat) + _regulacion(o, cat)
    c = cat.get("panel")
    m = Material(c["nombre"] if c else "Panel aislante", "m²", area, c["ref"] if c else PENDIENTE, pagina=_pag(c),
                 lineas=[(s[0], s[1]) for s in o.salas], nota="colocado en todo el suelo, también bajo los muebles", tipo="panel")
    if c and c["area_m2"]:
        k = math.ceil(area * (1 + a["recorte_panel"]) / c["area_m2"] - 1e-9)
        m.compra = f"{k} {c.get('envase', 'paneles')}" + (f" ({math.ceil(k / c['por_caja'])} cajas de {c['por_caja']})" if c["por_caja"] else "")
        m.nota += (f"; se compran {_coma(k * c['area_m2'])} m², con un {a['recorte_panel'] * 100:.0f} % de recortes supuesto: "
                   f"{_coma(k * c['area_m2'] - area)} m² sobran o se van en recortes")
    mod = c.get("modulo_mm") if c else None
    malos = sorted({p for p in o.pasos if mod and p % mod})
    pasos = c.get("pasos_mm") if c and not c.get("paso_libre") else None
    fuera = sorted({p for p in o.pasos if pasos and p not in pasos})
    if c and c.get("nota"):
        m.nota += f". {c['nota']}"
    if fuera:
        m.nota += f". OJO: no admite el paso de {' y '.join(f'{p:.0f}' for p in fuera)} mm; admite {', '.join(f'{p:.0f}' for p in pasos)}"
    if malos:
        m.nota += (f". OJO: sus tetones van cada {mod} mm y el paso de {' y '.join(f'{p:.0f}' for p in malos)} mm no encaja: "
                   f"usa múltiplos de {mod}")
    out.append(m)
    c = cat.get("banda")
    out.append(Material(c["nombre"] if c else "Banda perimetral", "m", perim, c["ref"] if c else PENDIENTE,
                        f"{math.ceil(perim / c['m_por_rollo'])} × {c['m_por_rollo']} m" if c and c["m_por_rollo"] else PENDIENTE,
                        _pag(c), [(s[0], s[2]) for s in o.salas], "perímetro, menos los huecos con junta"
                        + (f". {c['nota']}" if c and c.get("nota") else ""), "banda"))
    if "mortero" in o.lineas:                            # cada sala con su espesor
        v = sum(q for _, q in o.lineas["mortero"])
        out.append(Material("Mortero", "m³", v, "—", f"{_coma(math.ceil(v * 10 - 1e-9) / 10)} m³", "", list(o.lineas["mortero"]),
                            "con el espesor de cada sala; sin descontar tubo ni tetones", "mortero"))
        return out + _por_definir(cat, o.lineas["mortero"], o.lineas), plan
    e = a["mortero_mm"] + o.d_ext
    out.append(Material("Mortero", "m³", area * e / 1000, "—", f"{_coma(math.ceil(area * e / 100) / 10)} m³", "",
                        [(s[0], s[1] * e / 1000) for s in o.salas], f"espesor supuesto de {e:.0f} mm, {a['mortero_mm']:.0f} sobre "
                        "el tubo; sin descontar tubo ni tetones", "mortero"))
    return out + _por_definir(cat, out[-1].lineas), plan


def _por_definir(cat: dict, mortero: Sequence[Tuple[str, float]], o_lineas: Optional[dict] = None) -> List[Material]:
    """El aditivo, con la dosis del fabricante si la da, y lo que hace falta y todavía no se puede medir: sale como PENDIENTE, no se calla."""
    c = cat.get("aditivo")
    ad = Material("Aditivo del mortero", "kg", 0.0, nota="falta la dosificación del fabricante")
    if c:
        ls = [(n, round(q * c["kg_por_m3"], 2)) for n, q in mortero]
        kg = round(sum(q for _, q in ls), 2)
        n = math.ceil(kg / c["kg_envase"] - 1e-9)
        ad = Material(c["nombre"], "kg", kg, c["ref"], f"{n} × envase {c['kg_envase']} kg", _pag(c), ls, c["nota"], "aditivo")
    if o_lineas and ("funda" in o_lineas or "junta" in o_lineas):
        return [ad]
    return [ad,
            Material("Funda aislante del tubo en las juntas", "m", 0.0, nota="la UNE-EN 1264-4 (4.2.2.9.4) la pide, de unos 0,3 m por tubo, donde "
                     "ida y retorno crucen una junta de movimiento o perimetral: falta el plano de juntas")]


#: piezas de regulación que se miden: tipo, clave del catálogo, concepto si no hay catálogo, unidad
_REGULACION = (("cabezal", "Cabezal electrotérmico", "ud"), ("termostato", "Termostato de sala", "ud"),
               ("caja", "Caja de conexiones", "ud"), ("modulo", "Módulo que amplía la caja de conexiones", "ud"),
               ("cable", "Cable de termostato (tipo y sección, según fabricante)", "m"))
#: accesorios del sistema, igual
_ACCESORIOS = (("curva", "Curva guía del tubo", "ud"), ("funda", "Funda aislante del tubo en juntas y muros, de 0,3 m", "ud"), ("llaves", "Juego de llaves de corte", "ud"),
               ("armario", "Armario del colector", "ud"), ("marco", "Marco y puerta del armario", "ud"), ("junta", "Perfil de junta de movimiento", "m"))
#: lo pequeño va en el BC3 dentro de la partida de lo que acompaña, como parte proporcional
DENTRO_DE = {"racor": "tubo", "curva": "tubo", "funda": "tubo", "llaves": "colector", "marco": "armario", "aditivo": "mortero"}


def padre(tipo: str) -> str:
    """Tipo de la partida que lleva dentro a otra en el BC3, o cadena vacía. Los codos, tes y adaptadores, en la tubería de su diámetro."""
    clase, _, clave = tipo.partition("|")
    return "tuberia|" + clave.split("-")[0] if clase in ("codo", "te", "adaptador") else DENTRO_DE.get(tipo, "")


#: por qué no lleva otras piezas que se ven en un suelo radiante
NO_LLEVA = (("Codos", "cada circuito es un tubo continuo que se curva, sin uniones bajo el mortero"),
            ("Film de polietileno", "solo si puede subir humedad del forjado: a decidir en obra"))
#: y lo que depende de cómo sujete el panel el tubo
_NO_LLEVA = {"tetones": (("Grapas", "el panel de tetones ya sujeta el tubo; son para panel liso"), ("Cinta de unión", "los paneles de tetones solapan unos con otros")),
             "autofijación": (("Grapas", "el tubo lleva una cinta que se agarra sola al tejido del panel"), ("Cinta de unión aparte", "cada rollo de panel trae su cinta de solape"))}


def no_lleva(cat: Optional[dict]) -> List[Tuple[str, str]]:
    """Las piezas que este sistema no lleva, y por qué."""
    return list(NO_LLEVA[:1]) + list(_NO_LLEVA.get(((cat or {}).get("panel") or {}).get("fijacion"), ())) + list(NO_LLEVA[1:])


def _accesorios(o: Obra, cat: dict) -> List[Material]:
    """Curvas guía, fundas, llaves, armario con su marco y juntas."""
    out = []
    for tipo, concepto, ud in _ACCESORIOS:
        ls = o.lineas.get(tipo)
        if not ls:
            continue
        c = cat.get(tipo) or {}
        if tipo in ("armario", "marco"):                 # la referencia depende de las salidas
            d = cat.get("armario") or {}
            op = next((q for q in d.get("opciones") or () if q["salidas"][0] <= o.salidas <= q["salidas"][1]), {})
            c = {"nombre": f"{d.get('nombre' if tipo == 'armario' else 'marco')}, {op['ancho']} mm", "ref": op["ref" if tipo == "armario" else "marco"], "pagina": d.get("pagina"),
                 "nota": f"{o.salidas} salidas" + (f"; {d['nota']}" if tipo == "armario" and d.get("nota") else "")} if op else {}
        m = Material(c.get("nombre", concepto), ud, round(sum(q for _, q in ls), 3), c.get("ref") or PENDIENTE, pagina=_pag(c), lineas=list(ls), nota=c.get("nota", ""), tipo=tipo)
        if c.get("ref"):
            n = math.ceil(m.medicion * 1000 / c["largo_mm"] - 1e-9) if ud == "m" else round(m.medicion)
            m.compra = (f"{n} tiras de {_coma(c['largo_mm'] / 1000)} m" if ud == "m" else f"{n} ud") + (
                f" ({math.ceil(n / c['por_caja'])} caja{'s' if n > c['por_caja'] else ''} de {c['por_caja']})" if c.get("por_caja") else "")
        if tipo == "junta":
            m.nota = "; ".join(x for x in ("PROPUESTA de juntas, a aprobar por la dirección de obra", m.nota) if x)
        out.append(m)
    return out


def _regulacion(o: Obra, cat: dict) -> List[Material]:
    """Cabezales, termostatos, caja y cable."""
    out = []
    for tipo, concepto, ud in _REGULACION:
        ls = o.lineas.get(tipo)
        if not ls:
            continue
        c = cat.get(tipo) or {}
        m = Material(c.get("nombre", concepto), ud, round(sum(q for _, q in ls), 3), c.get("ref") or PENDIENTE, pagina=_pag(c), lineas=list(ls),
                     nota=c.get("nota", ""), tipo=tipo)
        if ud == "ud" and c.get("ref"):
            m.compra = f"{m.medicion:.0f} ud"
        if tipo == "cable" and c.get("m_por_rollo"):
            m.compra = f"{math.ceil(m.medicion / c['m_por_rollo'] - 1e-9)} × {c['m_por_rollo']} m"
        if tipo == "cable":
            m.nota = "; ".join(x for x in ("recorrido propuesto, por el techo; sin puntas ni reserva", m.nota) if x)
        out.append(m)
    return out


def de_inventario(v, pasos: Sequence[float] = ()) -> Tuple[List[Material], List[Rollo]]:
    """Materiales y rollos de un ``suelo_inventario.Inventario``: cada pieza, una línea con su código."""
    ls: Dict[str, List[Tuple[str, float]]] = {}
    for p in v.piezas:
        if p.medicion:
            ls.setdefault(p.tipo, []).append((p.nombre if p.nombre.startswith(p.codigo) else f"{p.codigo} · {p.nombre}", p.medicion))
    o = Obra(v.codigo, sum(1 for q in v.pieza(v.codigo).puertos if ".I" in q.codigo and q.codigo[-1].isdigit()), ls["tubo"],
             [(n, a, b) for (n, a), (_, b) in zip(ls["panel"], ls["banda"])], 2 * v.de("tubo")[0].geo["radio"], pasos, ls)
    ms, plan = materiales(o, v.catalogo)
    for m in ms:
        if m.tipo in ls:                             # las líneas, con el código de su pieza
            m.lineas = ls[m.tipo]
            m.medicion = m.total
        if m.tipo in DENTRO_DE:
            m.nota = "; ".join(x for x in (m.nota, f"en el BC3 va dentro de la partida de {DENTRO_DE[m.tipo]}") if x)
    return ms, plan


def filas(ms: Sequence[Material]) -> List[tuple]:
    """Tabla de materiales para la pantalla y el CSV."""
    return [(m.concepto, m.referencia, _coma(m.medicion, 3 if m.unidad == "m³" else 2) if m.medicion else PENDIENTE, m.unidad,
             m.compra, m.pagina, m.nota) for m in ms]


CABECERA_ROLLOS = ("Rollo", "Circuitos que salen de él", "Usado m", "Sobra m")


def filas_rollos(plan: Sequence[Rollo]) -> List[tuple]:
    """De qué rollo se corta cada circuito."""
    return [(f"{i}: {r.largo_m:.0f} m", " + ".join(f"{n} ({_coma(m)} m)" for n, m in r.cortes), _coma(r.largo_m - r.sobrante_m),
             _coma(r.sobrante_m)) for i, r in enumerate(plan, 1)]


def escribe_csv(obras: Sequence[Tuple[str, Sequence[Material], Sequence[Rollo], str]], ruta: str) -> None:
    """CSV para Excel en español: por colector (nombre, materiales, rollos, fuente), sus materiales y sus rollos."""
    with open(ruta, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        for nombre, ms, plan, fuente in obras:
            w.writerow([nombre])
            w.writerow(CABECERA)
            w.writerows(filas(ms))
            if plan:
                w.writerow([])
                w.writerow(CABECERA_ROLLOS)
                w.writerows(filas_rollos(plan))
            w.writerow([f"Fuente: {fuente}"])
            w.writerow([])
        w.writerow(["Criterio de medición"])
        w.writerow(CAB_CRITERIOS)
        w.writerows(filas_criterios([ms for _, ms, _, _ in obras]))
        w.writerow([])
        w.writerow(["Desglose pieza a pieza"])
        w.writerow(("Colector", "Material", "Pieza", "Medición", "Ud."))
        for nombre, ms, _, _ in obras:
            w.writerows((nombre, m.concepto, c, _coma(q, 3), m.unidad) for m in ms for c, q in m.lineas)


#: capítulos del BC3
CAPITULOS = {"SR1#": "Suelo radiante", "SR2#": "Bomba de calor, ACS y red general"}
_DEL_GENERADOR = ("anticongelante", "diferencial", "llenado", "retencion", "reductora", "purgador", "pasamuros", "soporte", "bandeja")


#: los suyos los añade core/fancoil.py
DEL_FANCOIL: set = set()


def capitulo(tipo: str) -> str:
    """En qué capítulo del BC3 va un material."""
    if tipo.split("|")[0] in DEL_FANCOIL:
        return "SR3#"
    return "SR2#" if "|" in tipo or tipo in _DEL_GENERADOR else "SR1#"


def bc3(obras: Sequence[Tuple[str, Sequence[Material], Sequence[Rollo], str]], titulo: str = "Suelo radiante",
        fecha: Optional[_dt.date] = None) -> str:
    """BC3 (FIEBDC-3) sin precios: una partida por material principal, con su línea de medición por circuito o sala y su descompuesto. Lo que lo
    acompaña (:data:`DENTRO_DE`: racores, curvas guía, fundas, llaves, marco, aditivo…) va en el descompuesto como parte proporcional, no en
    una partida suelta. Lo que no tiene medición no va."""
    from redaire.core.bc3 import _clean, _num
    from redaire import __version__
    d = (fecha or _dt.date.today()).strftime("%d%m%y")
    partidas: Dict[tuple, list] = {}
    for nombre, ms, _, _ in obras:
        tipos = {m.tipo for m in ms if m.medicion}
        for m in ms:
            if m.medicion and padre(m.tipo) not in tipos:
                partidas.setdefault((m.tipo, m.concepto, m.referencia, m.unidad), []).append((nombre, m, [
                    x for x in ms if x.medicion and padre(x.tipo) == m.tipo] if m.tipo else []))
    caps = [c for c in CAPITULOS if any(capitulo(k[0]) == c for k in partidas)] or ["SR1#"]
    out = [f"~V|RedIFC|FIEBDC-3/2002|RedAgua {__version__}|{_clean(titulo)}|ANSI|", "~K|\\2\\3\\4\\2\\2\\2\\2\\EUR\\|0|",
           f"~C|RAIZ##||{_clean(titulo)}|0|{d}|0|", "~D|RAIZ##|" + "".join(f"{c}\\1\\1\\" for c in caps) + "|"]
    out += [f"~C|{c}||{_clean(CAPITULOS[c])}|0|{d}|0|" for c in caps]
    cuerpo, hijos, simples = [], dict.fromkeys(caps, ""), {}

    def ref_de(r):
        return f"Referencia: {r}" if r != "—" else "sin referencia de fabricante"

    def simple(con, ref, ud):
        """Código del material en el descompuesto; el mismo si ya ha salido."""
        if (con, ref, ud) not in simples:
            simples[(con, ref, ud)] = f"SRM.{len(simples) + 1:02d}"
        return simples[(con, ref, ud)]
    van = dict.fromkeys(caps, 0)
    for (tipo, con, ref, ud), usos in partidas.items():
        cap = capitulo(tipo)
        van[cap] += 1
        cod = f"{cap[:-1]}.{van[cap]:02d}"
        lineas = [(f"{nombre}: {c}" if len(obras) > 1 and "." not in c.split(" ")[0] else c, round(q, 3)) for nombre, m, _ in usos for c, q in m.lineas]
        total = sum(q for _, q in lineas)
        partes: Dict[tuple, float] = {}
        for x in (x for _, _, xs in usos for x in xs):
            partes[(x.concepto, x.referencia, x.unidad)] = partes.get((x.concepto, x.referencia, x.unidad), 0.0) + x.medicion
        hijos[cap] += f"{cod}\\1\\{_num(total)}\\"
        desc = "".join(f"{simple(*k)}\\1\\{q:.4f}\\" for k, q in [((con, ref, ud), 1.0)] + [(k, v / total) for k, v in partes.items()])
        incluye = "; ".join(f"{c}, {_coma(v, 2)} {u} ({ref_de(r)})" for (c, r, u), v in partes.items())
        cuerpo += [f"~C|{cod}|{ud.replace('²', '2').replace('³', '3')}|{_clean(con)}|0|{d}|0|", f"~D|{cod}|{desc}|",
                   f"~T|{cod}|{_clean(con)}. {_clean(ref_de(ref))}. "
                   f"{_clean('; '.join(dict.fromkeys(m.nota for _, m, _ in usos if m.nota)))}"
                   f"{_clean('. Incluida la parte proporcional de: ' + incluye) if incluye else ''}"
                   f"{_clean('. ' + criterio(tipo)) if criterio(tipo) else ''}|",
                   f"~M|{cap}\\{cod}||{_num(total)}|" + "".join(f"\\{_clean(c)}\\1\\{_num(q)}\\\\\\" for c, q in lineas) + "|"]
    cuerpo += [f"~C|{c}|{ud.replace('²', '2').replace('³', '3')}|{_clean(con + (' · ' + ref if ref != '—' else ''))}|0|{d}|3|" for (con, ref, ud), c in simples.items()]
    return "\r\n".join(out + [f"~D|{c}|{hijos[c]}|" for c in caps] + cuerpo) + "\r\n"
