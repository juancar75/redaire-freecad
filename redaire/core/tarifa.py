# SPDX-License-Identifier: GPL-3.0-or-later
"""Tarifas de fabricante para valorar el BC3 (PVP de tarifa + descuento visible).

Regla de presupuestos: el material de fabricante va **siempre a PVP de tarifa** y el descuento
se ve y se recalcula en Presto: en la descomposición de la partida, el recurso lleva el PVP y la
línea ~D el factor (1 − descuento). Nunca se escribe un neto fijo.

Las tarifas están en redaire/catalogs/tarifas/<archivo>.json (tablas extraídas del PDF del
fabricante con tools/, con la página de origen). Sin interpolar: un Ø o espesor que no está en
la tabla queda sin precio (PENDIENTE). Si el espesor de cálculo no está en la tarifa para ese
Ø, se toma el inmediato superior y se avisa.

Configuración (load_config): ``"tarifa": {"archivo": "metalair_2026", "descuento_pct": 0}``;
archivo vacío = BC3 sin precios.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Dict, Optional

TARIFA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs", "tarifas")

#: tabla de la tarifa para cada pieza de RedAire (codos por ángulo aparte)
PIECE_TABLES = {
    "te": "te_90",
    "injerto": "injerto_90",
    "tapa": "tapa",
    "compuerta": "compuerta_regulacion",
    "abrazadera": "abrazadera",
    "manguito": "manguito",
    "manguito_flexible": "manguito_fibra",     # manguito fibra/biflex (MetalAir pág. 5)
}


@dataclass
class Price:
    """Precio de un recurso de tarifa: PVP unitario, de dónde sale y avisos."""
    pvp: float
    unit: str
    table: str
    page: Optional[int]
    note: str = ""
    thickness: Optional[float] = None   # espesor de tarifa adoptado (tubo)
    row: str = ""                       # fila de la tabla (pared doble: «Ø interior-Ø exterior»)


def available() -> Dict[str, str]:
    """Tarifas instaladas: archivo → nombre."""
    out = {}
    if os.path.isdir(TARIFA_DIR):
        for fn in sorted(os.listdir(TARIFA_DIR)):
            if fn.endswith(".json"):
                with open(os.path.join(TARIFA_DIR, fn), encoding="utf-8") as f:
                    out[fn[:-5]] = json.load(f).get("nombre", fn[:-5])
    return out


class Tarifa:
    """Tarifa de un fabricante cargada en memoria."""

    def __init__(self, data: dict, archivo: str = "", descuento_pct: float = 0.0):
        self.data = data
        self.archivo = archivo
        self.fabricante = data.get("fabricante", archivo.upper())
        self.nombre = data.get("nombre", archivo)
        self.material = data.get("material", "")
        self.tables = data["tablas"]
        self.pages = data.get("paginas_pdf", {})
        self.rules = data.get("reglas", {})
        self.descuento_pct = float(descuento_pct or 0.0)
        # erratas del PDF sin precio correcto: esas entradas no se valoran
        self.panels: Optional["Tarifa"] = None   # tarifa de paneles (CLIMAVER), de «tarifa_paneles»
        self.sin_precio = {(e["tabla"], dd) for e in data.get("erratas", {}).get("sin_precio", [])
                           for dd in e["diametros"]}

    @property
    def factor(self) -> float:
        """Factor de la línea de descomposición: 1 − descuento (lo que Presto recalcula)."""
        return round(1.0 - self.descuento_pct / 100.0, 4)

    def _d(self, table: str, d: float) -> Optional[str]:
        """Clave de Ø en la tabla (Ø80 de accesorio → Ø100 si la tarifa lo dice)."""
        key = str(int(round(d)))
        t = self.tables.get(table, {})
        if key not in t and key == "80" and table != "tubo_helicoidal" and self.rules.get("accesorio_80_como_100"):
            return "100" if "100" in t else None
        return key if key in t else None

    def tube(self, d: float, thickness: Optional[float]) -> Optional[Price]:
        """€/ml de tubo helicoidal Ø d con el espesor de cálculo (o el inmediato superior de la tarifa)."""
        key = self._d("tubo_helicoidal", d)
        if key is None or thickness is None:
            return None
        row = self.tables["tubo_helicoidal"][key]
        es = sorted((float(e), p) for e, p in row.items())
        ok = [(e, p) for e, p in es if e >= thickness - 1e-6]
        if not ok:
            return None
        e, p = ok[0]
        c = lambda x: f"{x:g}".replace(".", ",")
        note = "" if abs(e - thickness) < 1e-6 else \
            f"espesor de cálculo {c(thickness)} mm no tarifado para Ø{key}: se toma {c(e)} mm"
        return Price(p, "ml", "tubo_helicoidal", self.pages.get("tubo_helicoidal"), note, e)

    def piece(self, kind: str, d: float, angle: Optional[float] = None) -> Optional[Price]:
        """PVP de una pieza por Ø: codo (por ángulo 30/45/60/90), te, injerto, tapa, compuerta, abrazadera."""
        if kind == "codo":
            if angle is None:
                return None
            a = min((30, 45, 60, 90), key=lambda x: abs(x - angle))
            if abs(a - angle) > 7.5:
                return None
            table = f"codo_{a}"
        else:
            table = PIECE_TABLES.get(kind)
        if not table:
            return None
        key = self._d(table, d)
        if key is None or (table, key) in self.sin_precio:
            return None
        note = "accesorio Ø80 a precio de Ø100 (tarifa)" if key != str(int(round(d))) else ""
        return Price(self.tables[table][key], "ud", table, self.pages.get(table), note)

    def insulated_tube(self, duct_type: str, d: float, e_mm: float, double_wall: str = "galva_galva",
                       union: str = "manguitos") -> Optional[Price]:
        """€/ml de tubo circular preaislado: pared doble (Ø interior-Ø exterior) o aislado por dentro.

        Pared doble: fila con el Ø interior = Ø de cálculo y el menor Ø exterior cuya cámara
        (D − d)/2 llega al espesor de aislamiento; si ninguna llega, la mayor y se avisa.
        Aislado por dentro: tabla de 10 o 20 mm (la menor que llega al espesor); Ø por debajo del
        primero de la tabla, al precio del primero (regla de la tarifa).
        """
        di = int(round(d))
        c = lambda x: f"{x:g}".replace(".", ",")
        if duct_type == "doble_pared":
            table = f"doble_pared_{double_wall}_{union}"
            rows = self.tables.get(table, {})
            col = "tubo_ml" if union == "manguitos" else "helicoidal_ml"
            opts = sorted((int(k.split("-")[1]), k) for k in rows if int(k.split("-")[0]) == di)
            if not opts:
                return None
            ok = [(D, k) for D, k in opts if (D - di) / 2 >= e_mm - 1e-6]
            D, k = ok[0] if ok else opts[-1]
            note = f"fila Ø{k.replace('-', '/')}: cámara (D − d)/2 = {c((D - di) / 2)} mm (criterio RedAire; " \
                   f"aislante y λ según el fabricante, VERIFICAR)"
            if not ok:
                note += f"; no llega al espesor de cálculo {c(e_mm)} mm"
            return Price(rows[k][col], "ml", table, self.pages.get(table), note, (D - di) / 2, k)
        if duct_type == "aislado_interior":
            tabs = [(10.0, "aislado_interior_10"), (20.0, "aislado_interior_20")]
            ok = [(e, t) for e, t in tabs if e >= e_mm - 1e-6 and t in self.tables]
            if not ok:
                return None
            e, table = ok[0]
            rows = self.tables[table]
            first = min(int(k) for k in rows)
            notes = []
            if di < first:
                if table == "aislado_interior_20":    # la tarifa: por debajo de Ø250, 10 mm
                    return None
                notes.append(f"Ø{di} a precio de Ø{first} (tarifa)")
                key = str(first)
            else:
                key = str(di)
            if key not in rows:
                return None
            if abs(e - e_mm) > 1e-6:
                notes.append(f"espesor de cálculo {c(e_mm)} mm: se toma el de tarifa {c(e)} mm")
            return Price(rows[key]["tubo_ml"], "ml", table, self.pages.get(table), "; ".join(notes), e, key)
        return None

    def panel(self, key: str) -> Optional[Price]:
        """€/m² de panel de conducto (CLIMAVER) por producto."""
        row = self.tables.get("climaver", {}).get(key)
        if not row:
            return None
        return Price(row["pvp"], "m2", "climaver", self.pages.get("climaver"), f"código {row['kd']}",
                     row.get("e"), key)

    def tape(self, key: str) -> Optional[Price]:
        """€/rollo de cinta CLIMAVER."""
        row = self.tables.get("cinta", {}).get(key)
        if not row:
            return None
        return Price(row["pvp"], "ud", "cinta", self.pages.get("cinta"),
                     f"{row['label']}, rollo de {row['m']} m, código {row['kd']}", None, key)

    def source(self, table: str) -> str:
        """Referencia de origen para los textos: 'Tarifa de precios 2026 metalAir, pág. PDF 4'."""
        pg = self.pages.get(table)
        return f"{self.nombre}" + (f", pág. {pg} del PDF" if pg else "")


def load(archivo: str, descuento_pct: float = 0.0) -> Tarifa:
    """Carga redaire/catalogs/tarifas/<archivo>.json (o una ruta a un JSON)."""
    path = archivo if archivo.endswith(".json") and os.path.exists(archivo) else \
        os.path.join(TARIFA_DIR, f"{archivo}.json")
    with open(path, encoding="utf-8") as f:
        return Tarifa(json.load(f), os.path.splitext(os.path.basename(path))[0], descuento_pct)


def from_config(cfg: Optional[dict]) -> Optional[Tarifa]:
    """Tarifa indicada en la configuración (clave ``tarifa``), o None si no hay."""
    t = (cfg or {}).get("tarifa") or {}
    if not t.get("archivo"):
        return None
    out = load(t["archivo"], t.get("descuento_pct") or 0.0)
    p = (cfg or {}).get("tarifa_paneles") or {}
    if p.get("archivo"):
        out.panels = load(p["archivo"], p.get("descuento_pct") or 0.0)
    return out
