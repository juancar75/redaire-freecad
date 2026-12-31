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


def fabricantes() -> Dict[str, dict]:
    """Catálogos instalados: fabricante → datos."""
    out = {}
    for f in sorted(glob.glob(os.path.join(CATALOGOS, "*.json"))):
        with open(f, encoding="utf-8") as fh:
            d = json.load(fh)
        out[d["fabricante"]] = d
    return out


def catalogo(nombre: str) -> Optional[dict]:
    """Catálogo de un fabricante, o ``None`` si no se ha elegido."""
    return fabricantes().get(nombre)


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
                    lineas=list(o.circuitos))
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
                 lineas=[(f"{o.colector}, {o.salidas} salidas", 1)], nota=f"{o.salidas} salidas")
    if c:
        ref = c["salidas"].get(str(o.salidas))
        m.referencia, m.compra = (ref, "1 ud") if ref else (PENDIENTE, PENDIENTE)
        m.nota += "" if ref else ": no hay en este catálogo"
    out.append(m)
    c = cat.get("racor")
    n2 = 2 * len(o.circuitos)
    out.append(Material(c["nombre"] if c else "Racor de tubo a colector", "ud", n2, c["ref"] if c else PENDIENTE,
                        f"{n2} ud" if c else PENDIENTE, _pag(c), [(x, 2) for x, _ in o.circuitos], "dos por circuito"))
    c = cat.get("panel")
    m = Material(c["nombre"] if c else "Panel aislante", "m²", area, c["ref"] if c else PENDIENTE, pagina=_pag(c),
                 lineas=[(s[0], s[1]) for s in o.salas], nota="todo el suelo, también bajo los muebles")
    if c and c["area_m2"]:
        k = math.ceil(area * (1 + a["recorte_panel"]) / c["area_m2"] - 1e-9)
        m.compra = f"{k} paneles" + (f" ({math.ceil(k / c['por_caja'])} cajas de {c['por_caja']})" if c["por_caja"] else "")
        m.nota += f"; {a['recorte_panel'] * 100:.0f} % de recortes"
    mod = c.get("modulo_mm") if c else None
    malos = sorted({p for p in o.pasos if mod and p % mod})
    if malos:
        m.nota += (f". OJO: sus tetones van cada {mod} mm y el paso de {' y '.join(f'{p:.0f}' for p in malos)} mm no encaja: "
                   f"usa múltiplos de {mod}")
    out.append(m)
    c = cat.get("banda")
    out.append(Material(c["nombre"] if c else "Banda perimetral", "m", perim, c["ref"] if c else PENDIENTE,
                        f"{math.ceil(perim / c['m_por_rollo'])} × {c['m_por_rollo']} m" if c and c["m_por_rollo"] else PENDIENTE,
                        _pag(c), [(s[0], s[2]) for s in o.salas], "perímetro entero, sin descontar puertas"
                        + (f". {c['nota']}" if c and c.get("nota") else "")))
    e = a["mortero_mm"] + o.d_ext
    out.append(Material("Mortero", "m³", area * e / 1000, "—", f"{_coma(math.ceil(area * e / 100) / 10)} m³", "",
                        [(s[0], s[1] * e / 1000) for s in o.salas], f"espesor supuesto de {e:.0f} mm, {a['mortero_mm']:.0f} sobre "
                        "el tubo; sin descontar tubo ni tetones"))
    out.append(Material("Aditivo del mortero", "kg", 0.0, nota="falta la dosificación del fabricante"))
    return out, plan


def filas(ms: Sequence[Material]) -> List[tuple]:
    """Tabla de materiales para la pantalla y el CSV."""
    return [(m.concepto, m.referencia, _coma(m.medicion, 2 if m.unidad == "m³" else 1) if m.medicion else PENDIENTE, m.unidad,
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


def bc3(obras: Sequence[Tuple[str, Sequence[Material], Sequence[Rollo], str]], titulo: str = "Suelo radiante",
        fecha: Optional[_dt.date] = None) -> str:
    """BC3 (FIEBDC-3) sin precios: una partida por material con su línea de medición por circuito o sala. Lo que no tiene
    medición no va."""
    from redaire.core.bc3 import _clean, _num
    from redaire import __version__
    d = (fecha or _dt.date.today()).strftime("%d%m%y")
    partidas: Dict[tuple, list] = {}
    for nombre, ms, _, _ in obras:
        for m in ms:
            if m.medicion:
                partidas.setdefault((m.concepto, m.referencia, m.unidad), []).append((nombre, m))
    out = [f"~V|RedIFC|FIEBDC-3/2002|RedAgua {__version__}|{_clean(titulo)}|ANSI|", "~K|\\2\\2\\3\\2\\2\\2\\2\\EUR\\|0|",
           f"~C|RAIZ##||{_clean(titulo)}|0|{d}|0|", "~D|RAIZ##|SR1#\\1\\1\\|", f"~C|SR1#||Suelo radiante|0|{d}|0|"]
    cuerpo, hijos = [], ""
    for i, ((con, ref, ud), usos) in enumerate(partidas.items(), 1):
        cod = f"SR1.{i:02d}"
        lineas = [(f"{nombre}: {c}" if len(obras) > 1 else c, round(q, 3)) for nombre, m in usos for c, q in m.lineas]
        total = sum(q for _, q in lineas)
        hijos += f"{cod}\\1\\{_num(total)}\\"
        cuerpo += [f"~C|{cod}|{ud.replace('²', '2').replace('³', '3')}|{_clean(con)}|0|{d}|0|",
                   f"~T|{cod}|{_clean(con)}. Referencia: {ref if ref != '—' else 'sin referencia de fabricante'}. "
                   f"{_clean('; '.join(dict.fromkeys(m.nota for _, m in usos if m.nota)))}|",
                   f"~M|SR1#\\{cod}||{_num(total)}|" + "".join(f"\\{_clean(c)}\\1\\{_num(q)}\\\\\\" for c, q in lineas) + "|"]
    return "\r\n".join(out + [f"~D|SR1#|{hijos}|"] + cuerpo) + "\r\n"
