# SPDX-License-Identifier: GPL-3.0-or-later
"""RedAire VMC: recuperador, colectores (plénums) y bocas de la vivienda de doble flujo (sin FreeCAD).

Los datos salen del catálogo del fabricante en ``catalogs/vmc_doble_flujo/*.json`` (de momento S&P:
DOMEO 210, PLENUM UNI IMP 8 / EXT 6+1 y bocas BDOP), con su fuente. Lo que el catálogo no da queda
PENDIENTE o VERIFICAR; aquí no se inventa ningún dato.

Criterio de la red (catálogo S&P «Accesorios de montaje», pág. 71, y esquema DOMEO): cada boca va a una
tobera del plénum de su lado; los secos al plénum de impulsión y los húmedos al de extracción; la boca de la
cocina a la tobera Ø125 del plénum de extracción.
"""
import glob
import json
import math
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import vmc as M

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs", "vmc_doble_flujo")
LADOS = ("impulsion", "extraccion")
LADO_TXT = {"impulsion": "Impulsión", "extraccion": "Extracción"}
TOBERAS = ("impulsion", "extraccion", "toma", "descarga")
SRC_TABLA41 = "CTE DB-HS 3, tabla 4.1: abertura de admisión o de extracción ≥ 4·q (cm², q en l/s)"
CARA_TECHO_MM = 300.0     # criterio RedAire (se pregunta): cara superior del recuperador a 300 mm del techo

_CACHE: Dict[str, dict] = {}


def catalogos() -> Dict[str, dict]:
    """Catálogos de doble flujo por fabricante (``catalogs/vmc_doble_flujo/*.json``)."""
    if not _CACHE:
        for path in sorted(glob.glob(os.path.join(DIR, "*.json"))):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            _CACHE[data["fabricante"]] = data
    return _CACHE


def fabricantes() -> List[str]:
    return list(catalogos())


def catalogo(fabricante: Optional[str] = None) -> dict:
    cats = catalogos()
    return cats.get(fabricante) or next(iter(cats.values()))


def recuperador(modelo: str, fabricante: Optional[str] = None) -> dict:
    """Datos del recuperador con lo que hereda de otro modelo (``bocas_de``, ``curvas_de``)."""
    recs = catalogo(fabricante)["recuperadores"]
    d = dict(recs[modelo])
    for key, src in (("bocas", "bocas_de"), ("curvas", "curvas_de")):
        if key not in d and d.get(src) in recs:
            d[key] = recs[d[src]].get(key)
            d.setdefault("cuello_mm", recs[d[src]].get("cuello_mm"))
            d.setdefault("cuello_nota", recs[d[src]].get("cuello_nota"))
    return d


def recuperadores(fabricante: Optional[str] = None) -> List[str]:
    return list(catalogo(fabricante)["recuperadores"])


# ------------------------------------------------------------------ recuperador
@dataclass
class OpcionRecuperador:
    modelo: str
    cubre: bool                 # el caudal de la vivienda cabe en el caudal máximo a 100 Pa del catálogo
    texto: str


def opciones_recuperador(q_m3h: float, fabricante: Optional[str] = None) -> List[OpcionRecuperador]:
    """Modelos del catálogo con si cubren el caudal de la vivienda (caudal máximo a 100 Pa de la tabla).

    La presión disponible frente a la de la red se comprueba con el cálculo de pérdidas (paso 6)."""
    out = []
    for m in recuperadores(fabricante):
        d = recuperador(m, fabricante)
        qmax = float(d.get("q_max_100Pa_m3h") or 0)
        ok = q_m3h <= qmax
        ef = d.get("eficiencia_pct")
        t = (f"{m}: hasta {qmax:g} m³/h a 100 Pa, eficiencia {ef} %, {d.get('potencia_w')} W, "
             f"{d.get('presion_sonora_dba')} dB(A)")
        t += "" if ok else f" · NO llega a {q_m3h:g} m³/h"
        out.append(OpcionRecuperador(m, ok, t.replace(".", ",")))
    return out


def modelo_sugerido(q_m3h: float, fabricante: Optional[str] = None) -> Optional[str]:
    """El primero del catálogo que cubre el caudal (None si ninguno)."""
    return next((o.modelo for o in opciones_recuperador(q_m3h, fabricante) if o.cubre), None)


def _rot(x: float, y: float, ang_deg: float) -> Tuple[float, float]:
    a = math.radians(ang_deg)
    return (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))


@dataclass
class Tobera:
    nombre: str                       # impulsion, extraccion, toma, descarga
    texto: str
    d: float
    base: Tuple[float, float, float]  # centro en la cara superior de la caja
    punta: Tuple[float, float, float] # centro en la punta del cuello: ahí empieza el conducto


def toberas(modelo: str, origen=(0.0, 0.0, 0.0), angulo: float = 0.0,
            fabricante: Optional[str] = None) -> Dict[str, Tobera]:
    """Toberas del recuperador en coordenadas absolutas.

    ``origen`` es el centro de la base de la caja; el ancho va en X local (izquierda a derecha mirando la tapa
    de filtros, que da a -Y) y el fondo en Y (+Y hacia la pared del soporte mural); se gira ``angulo`` en Z."""
    d = recuperador(modelo, fabricante)
    med = d["medidas_mm"]
    diam = float(str(d.get("conexion", "Ø125")).strip("Ø"))
    alto, cuello = float(med["alto"]), float(d.get("cuello_mm") or 0)
    out = {}
    for k, b in (d.get("bocas") or {}).items():
        x, y = _rot(float(b["x"]) - float(med["ancho"]) / 2, float(b["y"]), angulo)
        base = (origen[0] + x, origen[1] + y, origen[2] + alto)
        out[k] = Tobera(k, b.get("nombre", k), diam, base, (base[0], base[1], base[2] + cuello))
    return out


def cota_recuperador(cota_planta: float, altura_libre: float, modelo: str, techo_mm: float = CARA_TECHO_MM,
                     fabricante: Optional[str] = None) -> float:
    """Cota de la base del recuperador con su cara superior a ``techo_mm`` del techo (mm)."""
    alto = float(recuperador(modelo, fabricante)["medidas_mm"]["alto"])
    return float(cota_planta) + float(altura_libre) - float(techo_mm) - alto


# ------------------------------------------------------------------ colectores
def colectores(fabricante: Optional[str] = None) -> Dict[str, dict]:
    return catalogo(fabricante)["colectores"]


def colector_de(lado: str, fabricante: Optional[str] = None) -> str:
    """Plénum del catálogo para impulsión o extracción."""
    return next(m for m, d in colectores(fabricante).items() if d["funcion"] == lado)


def salidas(colector: str, fabricante: Optional[str] = None) -> Dict[str, int]:
    return dict(colectores(fabricante)[colector]["salidas"])


# ------------------------------------------------------------------ bocas
@dataclass
class BocaNecesaria:
    """Una boca que hace falta en un recinto."""
    recinto: str
    kind: str
    lado: str                    # impulsion / extraccion
    q_ls: float
    sugerida: str
    cocina: bool = False
    abertura_cm2: float = 0.0    # tabla 4.1: 4·q
    avisos: List[str] = field(default_factory=list)

    @property
    def q_m3h(self) -> float:
        return round(self.q_ls * 3.6, 1)


def bocas_catalogo(fabricante: Optional[str] = None) -> Dict[str, dict]:
    return catalogo(fabricante)["bocas"]


def boca_sugerida(q_m3h: float, fabricante: Optional[str] = None) -> Tuple[str, List[str]]:
    """La boca más pequeña cuyo rango de caudal (aletas abiertas) incluye el caudal, con sus avisos."""
    cat = bocas_catalogo(fabricante)
    orden = sorted(cat, key=lambda m: cat[m]["d"])
    for m in orden:
        if cat[m]["q_min_m3h"] <= q_m3h <= cat[m]["q_max_m3h"]:
            return m, []
    if q_m3h < cat[orden[0]]["q_min_m3h"]:
        m = orden[0]
        return m, [f"{fmt(q_m3h)} m³/h está por debajo del rango de la {m} ({cat[m]['q_min_m3h']}-"
                   f"{cat[m]['q_max_m3h']} m³/h): regulación fuera de catálogo, VERIFICAR"]
    m = orden[-1]
    return m, [f"{fmt(q_m3h)} m³/h supera el rango de la {m} (hasta {cat[m]['q_max_m3h']} m³/h): "
               "reparte el caudal en dos bocas"]


def en_rango(modelo: str, q_m3h: float, fabricante: Optional[str] = None) -> bool:
    b = bocas_catalogo(fabricante).get(modelo)
    return bool(b) and b["q_min_m3h"] <= q_m3h <= b["q_max_m3h"]


def fmt(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def bocas_necesarias(c: M.Caudales, fabricante: Optional[str] = None) -> List[BocaNecesaria]:
    """Una boca por recinto y lado con caudal: impulsión en los secos, extracción en los húmedos."""
    out = []
    for r in c.recintos:
        for lado, q in (("impulsion", r.q_imp), ("extraccion", r.q_ext)):
            if q <= 0:
                continue
            m, av = boca_sugerida(q * 3.6, fabricante)
            out.append(BocaNecesaria(r.name, r.kind, lado, q, m, cocina=lado == "extraccion" and "cocina" in r.kind,
                                     abertura_cm2=round(4 * q, 1), avisos=av))
    return out


@dataclass
class BocaColocada:
    recinto: str
    lado: str
    modelo: str
    q_ls: float = 0.0


def comprobar_bocas(need: List[BocaNecesaria], placed: List[BocaColocada],
                    colector_imp: Optional[str] = None, colector_ext: Optional[str] = None,
                    fabricante: Optional[str] = None) -> Tuple[List[BocaNecesaria], List[str]]:
    """Bocas que faltan y avisos (modelo fuera de rango, toberas del plénum que no llegan)."""
    have = {(b.recinto, b.lado): b for b in placed}
    falta = [n for n in need if (n.recinto, n.lado) not in have]
    avisos = []
    for n in need:
        b = have.get((n.recinto, n.lado))
        if b is not None and not en_rango(b.modelo, n.q_m3h, fabricante):
            avisos.append(f"{n.recinto}: la {b.modelo} no cubre {fmt(n.q_m3h)} m³/h con las aletas abiertas")
    for b in placed:
        if not any((n.recinto, n.lado) == (b.recinto, b.lado) for n in need):
            avisos.append(f"{b.recinto}: boca de {LADO_TXT[b.lado].lower()} sin caudal en ese recinto (sobra)")
    avisos += toberas_avisos(need, colector_imp, colector_ext, fabricante)
    return falta, avisos


def toberas_avisos(need: List[BocaNecesaria], colector_imp: Optional[str], colector_ext: Optional[str],
                   fabricante: Optional[str] = None) -> List[str]:
    """¿Llegan las toberas de los plénums para una boca por tobera? (la cocina, a la Ø125 del de extracción)."""
    out = []
    imp = [n for n in need if n.lado == "impulsion"]
    ext = [n for n in need if n.lado == "extraccion" and not n.cocina]
    coc = [n for n in need if n.lado == "extraccion" and n.cocina]
    if colector_imp:
        s = salidas(colector_imp, fabricante)
        if len(imp) > sum(s.values()):
            out.append(f"{colector_imp}: {len(imp)} bocas de impulsión y solo {sum(s.values())} toberas")
    if colector_ext:
        s = salidas(colector_ext, fabricante)
        n80 = s.get("Ø80", 0)
        n125 = s.get("Ø125", 0)
        if len(ext) > n80:
            out.append(f"{colector_ext}: {len(ext)} bocas de baños y aseos y solo {n80} toberas Ø80")
        if len(coc) > n125:
            out.append(f"{colector_ext}: {len(coc)} bocas de cocina y solo {n125} tobera Ø125")
    return out


def resumen_bocas(need: List[BocaNecesaria], falta: List[BocaNecesaria]) -> str:
    return f"{len(need) - len(falta)} de {len(need)} bocas colocadas"
