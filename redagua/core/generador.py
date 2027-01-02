# SPDX-License-Identifier: GPL-3.0-or-later
"""La bomba de calor, el ACS y la red general hasta los colectores, pieza a pieza: código, puertos, medición y forma. Sin FreeCAD ni Qt.

Como ``suelo_inventario`` para el suelo radiante, es la única fuente del plano, el DXF, la medición, el BC3, el IFC y FreeCAD. :func:`generador` recibe los
inventarios de los colectores ya hechos y les conecta la general (C1.IG, C1.RG) y la orden de marcha (CX1.B).

========  ====================================  ========  ==========================================
BC1       bomba de calor, unidad exterior       UI1       unidad interior con el depósito de ACS
TG1.I03   tramo 3 de la ida general             TG1.R03   tramo 3 del retorno (B: bypass, L: llenado, V: vaso, F: agua fría, C: ACS, H: su retorno)
CD1.01    codo                                  TE1.01    te · AD1.01 adaptador · AI1.I03 aislamiento de TG1.I03
VC1       llave de corte                        VA1       válvula anticongelante
VD1       válvula de presión diferencial        VE2       vaso de expansión que se añade · VE3 el del ACS
BR1       bomba de recirculación del ACS        GL1       grupo de llenado
                                                PU1       purgador manual · PM1 pasamuros
WB1       cable de señal                        BA1…      lo que va dentro de las unidades: bomba, filtro, válvula de tres vías…
========  ====================================  ========  ==========================================

La situación de las unidades y el recorrido son una PROPUESTA; las medidas de :data:`DEFAULTS`, HIPÓTESIS editables.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from . import generador_calculo as gc
from . import suelo_calculo as calc
from . import suelo_inventario as iv
from . import suelo_medicion as med
from . import suelo_trazado as tz

Pt = Tuple[float, float]
E, S, AMB = iv.ENTRADA, iv.SALIDA, iv.AMBOS
PENDIENTE = med.PENDIENTE
AGUA, AFS, ACS, SANEA, SENAL, ELEC = "Agua", "Agua fría", "ACS", "Desagüe", "Señal", "Eléctrica"
#: mm sobre el suelo de la planta, y separaciones
DEFAULTS = {"alto_ida": 2350.0, "alto_retorno": 2250.0, "alto_ext_ida": 2170.0, "alto_ext_retorno": 2050.0, "alto_ac": 2170.0, "alto_af": 2070.0, "alto_cable": 2480.0,
            "entre_ejes": 300.0, "separa_ida": 250.0, "separa_retorno": 140.0, "bypass": 600.0, "llenado": 1100.0, "vaso": 600.0, "vaso_acs": 1460.0, "fin_acs": 2000.0,
            "pared_ext": 250.0, "d_acs": "", "aparatos": {}, "k_retencion": 4.5, "k_llave": 0.5, "d_llenado": "20", "recorte_barra": 0.05, "acs_retorno_m": 15.0,
            "grifo": 1000.0, "entra_local": 500.0, "separa_retorno_acs": 220.0, "une_retorno": 700.0, "bomba_retorno": 2600.0,
            # con fancoils (core/fancoil.py): sitio para su válvula de cambio sobre VC1 y su te sobre VC2, y el agua que añaden
            "sube_ida": 0.0, "sube_retorno": 0.0, "agua_fancoils_l": 0.0}
#: salas con agua caliente, por su nombre
HUMEDOS = ("baño", "aseo", "cocina", "lavadero")
#: unidades que no son «ud»
METROS = ("tuberia", "aislante", "cable")
ROTULO = {"tuberia": "Tubería", "aislante": "Aislamiento", "codo": "Codo", "te": "Te", "adaptador": "Adaptador"}


@dataclass
class Tramo:
    """Un tramo de tubo, de pieza a pieza, con su cálculo."""
    codigo: str
    de: str
    a: str
    d: str                                       # clave del catálogo: 25, 32, 40…
    l_h: float
    pts: List[tuple]
    red: str = AGUA
    corte: Optional[float] = None                # distancia (mm) a la que cruza la fachada
    codos: int = 0
    metros: float = 0.0
    v_ms: float = 0.0
    r_mbar_m: float = 0.0
    dp_mbar: float = 0.0
    dp_local_mbar: float = 0.0
    circula: str = ""                            # colectores a los que da servicio


@dataclass
class Generador:
    """Todo lo de la bomba de calor. Tiene lo que piden las funciones del inventario de un colector (codigo, piezas, zonas, materiales)."""
    codigo: str
    nombre: str
    planta: str
    piezas: List[iv.Pieza]
    tramos: List[Tramo]
    calculo: dict
    catalogo: dict
    materiales: List[med.Material] = field(default_factory=list)
    avisos: List[str] = field(default_factory=list)
    zonas: list = field(default_factory=list)
    rollos: list = field(default_factory=list)
    id: str = ""

    #: las que llevan su código escrito sobre la planta en FreeCAD
    pieza_de_rotulo = ("BC1", "UI1")

    def de(self, clase: str) -> List[iv.Pieza]:
        """Piezas de una clase."""
        return [p for p in self.piezas if p.clase == clase]

    def pieza(self, codigo: str) -> iv.Pieza:
        """La pieza de ese código."""
        return next(p for p in self.piezas if p.codigo == codigo)


def _largo(pts) -> float:
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def _parte(pts, s: float):
    """Una línea quebrada, cortada a ``s`` mm de su principio."""
    a = [pts[0]]
    for i, (p, q) in enumerate(zip(pts, pts[1:])):
        d = math.dist(p, q)
        if s <= d:
            m = tuple(x + (y - x) * s / d for x, y in zip(p, q))
            return a + [m], [m] + list(pts[i + 1:])
        s -= d
        a.append(q)
    return list(pts), []


def _hacia(a, b, d: float):
    """Punto a ``d`` mm de ``a`` en dirección a ``b``."""
    L = math.dist(a, b) or 1.0
    return tuple(x + (y - x) * d / L for x, y in zip(a, b))


def _x_pared(contorno: Sequence[Pt], y: float, lado: int) -> Optional[float]:
    """Dónde está la pared a un lado u otro del eje, en los ejes de la unidad interior."""
    xs = []
    for a, b in zip(contorno, list(contorno[1:]) + [contorno[0]]):
        if (a[1] - y) * (b[1] - y) < 0:
            xs.append(a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]))
    xs = [x for x in xs if x * lado > 0]
    return min(xs, key=abs) if xs else None


class _Obra:
    """Las piezas mientras se van poniendo."""

    def __init__(self, red: dict, gen: dict, id_: str):
        self.red, self.gen, self.id = red, gen, id_
        self.piezas: List[iv.Pieza] = []
        self.puertos: Dict[str, iv.Puerto] = {}
        self.n: Dict[str, int] = {}

    def pone(self, codigo, tipo, nombre, medicion=1.0, datos=None, puertos=(), solidos=(), en="", sala="", rel=None, **geo) -> iv.Pieza:
        """Añade una pieza. ``puertos``: [(sufijo, nombre, sentido, red, medida, posición, nota)]."""
        ps = [iv.Puerto(f"{codigo}.{k}", n, s, r, m, tuple(pos), "", nota) for k, n, s, r, m, pos, nota in puertos]
        p = iv.Pieza(codigo, tipo, nombre, "BC1", "", sala, medicion, en, dict(datos or {}), ps, rel or {}, {"solidos": list(solidos), **geo}, f"{self.id}|{codigo}")
        self.piezas.append(p)
        self.puertos.update({q.codigo: q for q in ps})
        return p

    def une(self, a: str, b: str) -> None:
        """Conecta dos puertos."""
        self.puertos[a].conecta, self.puertos[b].conecta = b, a

    def sigue(self, pre: str) -> str:
        """Siguiente código de una serie: CD1.01, CD1.02…"""
        self.n[pre] = self.n.get(pre, 0) + 1
        return f"{pre}1.{self.n[pre]:02d}"

    @staticmethod
    def fab(d: Optional[dict], marca: str, nombre: str) -> dict:
        """Fabricante, modelo, referencia y página, o PENDIENTE."""
        d = d or {}
        return {"Fabricante": marca if d.get("ref") else PENDIENTE, "Modelo": d.get("nombre", nombre), "Referencia": d.get("ref") or PENDIENTE,
                "Pagina": str(d.get("pagina") or ""), **({"Nota": d["nota"]} if d.get("nota") else {})}


def _barra(a, b, r, color):
    return ("tubo", [tz.Tramo(tuple(a), tuple(b))], r, color)


def dormitorios(vs: Sequence[iv.Inventario]) -> int:
    """Dormitorios que se reconocen por el nombre de las salas."""
    return len({z.id for v in vs for z in v.zonas if z.sala.lower().startswith(("dorm", "habitaci"))})


def generador(g: dict, vs: Sequence[iv.Inventario]) -> Generador:
    """La bomba de calor de unos colectores. ``g``: id, planta, pos_int, sentido_int (centro de la trasera, en el suelo, y hacia dónde mira), pos_ext,
    sentido_ext, sala (contorno de la sala de la unidad interior) y, si se quieren cambiar, fabricante, fabricante_red, maquina (referencia), dormitorios y las
    claves de :data:`DEFAULTS` y ``generador_calculo.DEFAULTS``."""
    if not vs:
        raise ValueError("Faltan los colectores: la bomba de calor se calcula con lo que piden.")
    a = {**gc.DEFAULTS, **DEFAULTS, **{k: v for k, v in g.items() if k in gc.DEFAULTS or k in DEFAULTS}}
    cat, red = gc.generadores()[g.get("fabricante") or "Panasonic"], gc.redes()[g.get("fabricante_red") or "Uponor"]
    ext, inte, acc = cat["exterior"], cat["interior"], cat["accesorios"]
    marca, mred = cat["fabricante"], red["fabricante"]
    vs = list(vs)
    q_agua, q_salas, t_ret = gc.potencia_suelo([v.resultado for v in vs])
    t_ida = vs[0].resultado.impulsion
    n_dorm = int(g.get("dormitorios") or 0) or dormitorios(vs)
    acs = gc.acs(n_dorm, a, inte["acs_bruto_l"])
    caudal = {v.codigo: sum(calc.caudal_l_h(v.resultado, c) for c in v.resultado.circuitos) for v in vs}
    q_t = sum(caudal.values())
    pi, si, pe, se = tuple(g["pos_int"]), tuple(g["sentido_int"]), tuple(g["pos_ext"]), tuple(g["sentido_ext"])
    if abs(si[0] * se[0] + si[1] * se[1] + 1) > 1e-6:
        raise tz.Duda("La unidad exterior tiene que ir al otro lado de la pared de la interior, dándole la espalda: es lo que sé trazar por ahora.")
    z0, ob = pi[2], _Obra(red, cat, g["id"])

    def M(x, y, z):
        """De los ejes de la unidad interior (x, a lo ancho; y, hacia la sala; z, sobre el suelo) a los del proyecto."""
        return tz.al_mundo((x, y, z), pi, si)

    def L(p):
        """Al revés."""
        dx, dy = p[0] - pi[0], p[1] - pi[1]
        return (si[1] * dx - si[0] * dy, si[0] * dx + si[1] * dy, p[2] - z0)
    cont = [L((*p, z0))[:2] for p in g["sala"]] if g.get("sala") else []
    ancho, fondo, alto = inte["medidas_mm"]

    # ---------------------------------------------------------------- puertos de las unidades
    ui = {k: (ancho / 2 - x, inte["fondo_puertos_mm"], alto + inte["alto_puertos_mm"][k]) for k, x in inte["puertos"].items()}
    soporte = acc["soporte"]["alto_mm"]
    be = {k: L(tz.al_mundo((-x, -ext["saliente_mm"], h + soporte), pe, se)) for k, (x, h) in ext["puertos"].items()}
    # agua caliente: hasta dónde llega y si hace falta retorno. De su consumo sale la máquina
    locales, lejos, humedos = _agua_caliente(vs, L, ui["AC"], a)
    qi_acs = sum(x["l_s"] for x in humedos)              # lo que pueden pedir todos los grifos, y lo que pasa a la vez (UNE 149201)
    qc_acs = gc.caudal_calculo(qi_acs)
    a["d_acs"] = a["d_acs"] or gc.diametro_acs(red, qc_acs, a)
    ret = None
    if lejos:
        af0, ac0, x_h = ui["AF"], ui["AC"], ui["AC"][0] + a["separa_retorno_acs"]
        y_h = locales[-1]["y"]
        p_h1 = [(ac0[0], y_h, a["alto_ac"]), (x_h, y_h, a["alto_ac"]), (x_h, a["bomba_retorno"], a["alto_ac"])]
        p_h2 = [(x_h, a["bomba_retorno"] - 440, a["alto_ac"]), (x_h, a["une_retorno"], a["alto_ac"]), (x_h, a["une_retorno"], a["alto_af"]), (af0[0], a["une_retorno"], a["alto_af"])]
        m_ida = (a["alto_ac"] - ac0[2] + y_h - ac0[1]) / 1000
        ret = gc.retorno_acs(red, a["d_acs"], m_ida, (_largo(p_h1) + _largo(p_h2)) / 1000, 4, len(locales) + 1, 6, a, qc_acs * 3600)
        acs = {**acs, "kWh_retorno": ret["kWh_dia"], "kWh_dia": acs["kWh_dia"] + ret["kWh_dia"]}
    maq, compara = gc.elige(cat, q_agua, acs, ret["kWh_dia"] if ret else 0.0, a)
    if g.get("maquina"):
        maq = next(m for m in cat["maquinas"] if m["ref"] == g["maquina"])
    dep = (inte["acs_l"], maq["P_menos7_kW"], inte["t_carga_max"], acs, ret["kWh_dia"] if ret else 0.0, a)
    deposito = {**gc.deposito_acs(*dep), "sonda": a["sonda"], "sonda_max": gc.sonda_mas_alta(*dep)}
    w_e, f_e, h_e = maq["medidas_mm"]
    dv, r25 = 110.0, 28.0                                # llave: largo y radio con que se dibujan (HIPÓTESIS)

    # ---------------------------------------------------------------- colectores, del más cercano al más lejano
    cs = []
    for v in vs:
        ps = {q.codigo: q for q in v.pieza(v.codigo).puertos}
        i, r = ps[v.codigo + ".IG"], ps[v.codigo + ".RG"]
        c0 = v.planta_colector
        m = tuple((c0[0][k] + c0[1][k]) / 2 for k in (0, 1))
        u = (i.pos[0] - m[0], i.pos[1] - m[1])           # hacia fuera del colector, a lo largo de su pared
        w = (c0[1][0] - c0[0][0], c0[1][1] - c0[0][1])
        lw = math.hypot(*w)
        s = math.copysign(1.0, u[0] * w[0] + u[1] * w[1])
        d = (w[0] / lw * s, w[1] / lw * s)
        cs.append({"v": v, "i": i, "r": r, "d": d, "iv": L((i.pos[0] + d[0] * a["separa_ida"], i.pos[1] + d[1] * a["separa_ida"], i.pos[2])),
                   "rv": L((r.pos[0] + d[0] * a["separa_retorno"], r.pos[1] + d[1] * a["separa_retorno"], r.pos[2]))})
    cs.sort(key=lambda c: c["iv"][1])
    if cs[0]["iv"][1] < a["llenado"] + 300:
        raise tz.Duda(f"El colector {cs[0]['v'].codigo} queda al lado o detrás de la unidad interior: no cabe la red general. Gírala o aléjala.")
    xi = ui["IG"][0]
    dentro = not cont or tz.dentro((xi + a["entre_ejes"], 1500.0), cont)
    lado = 1 if dentro else -1
    xr = xi + lado * a["entre_ejes"]
    zi, zr = a["alto_ida"], a["alto_retorno"]
    ultimo = cs[-1]
    yb = min(ultimo["iv"][1], ultimo["rv"][1]) - a["bypass"]

    tramos: List[Tramo] = []

    def tramo(cod_, de, a_, d, l_h, pts, red_=AGUA, circula="", **k):
        t = Tramo(f"TG1.{cod_}", de, a_, d, l_h, [tuple(q) for q in tz.limpia(pts)], red_, circula=circula, **k)
        tramos.append(t)
        return t
    todos = ", ".join(c["v"].codigo for c in cs)
    dm = gc.diametro(red, q_t, t_ida, a)
    d_e = next((k for k in sorted(red["tubos"], key=int) if gc.d_int(red["tubos"][k]) >= ext["d_int_mm"] - 1e-6), max(red["tubos"], key=int))
    # unidad exterior – interior: sale, corre por la fachada, sube, la cruza y baja a su puerto
    fuera = -(a["pared_ext"] + (pi[0] * si[0] + pi[1] * si[1]) - _cara(g, si))       # cara exterior de la fachada, en y
    frio = bool(a["sube_ida"])                           # en verano pasa agua fría por aquí: su aislamiento es más grueso
    e_f = {}
    if frio:
        from .fancoil_calculo import aislante_frio
        e_f = {ex: aislante_frio(red["tubos"][d_e]["d_ext"], ex, a)["pone_mm"] for ex in (False, True)}
    ali = red["tubos"][d_e]["d_ext"] / 2 + max(gc.aislante_mm(red["tubos"][d_e]["d_ext"], True, ext["aislante_min_mm"]), e_f.get(True, 0.0))
    for k, sen, ui_k, y_f, z_f, va, vc in (("I", 1, "IB", fuera - 3 * ali, a["alto_ext_ida"], "VA1", "VC3"), ("R", -1, "RB", fuera - ali, a["alto_ext_retorno"], "VA2", "VC4")):
        p, u_ = be[k], ui[ui_k]
        q0 = (p[0], p[1] + 60.0, p[2])                   # tras la válvula anticongelante, pegada al puerto
        y_f = max(y_f, q0[1] + 5.0)
        pts = [q0, (p[0], y_f, p[2]), (u_[0], y_f, p[2]), (u_[0], y_f, z_f), (u_[0], u_[1], z_f), (u_[0], u_[1], u_[2] + dv)]
        s_f = _largo(pts[:4]) + (fuera + a["pared_ext"] / 2 - y_f)
        total = _largo(pts)
        if sen > 0:
            tramo("I01", "VA1.B", "VC3.A", d_e, q_t, pts, circula=todos, corte=s_f)
        else:
            pts[-1] = u_                                 # sin llave: el camino a la válvula de seguridad y al vaso no se puede cerrar (UNE-EN 12828)
            total = _largo(pts)
            tramo("R01", "UI1.RB", "VA2.A", d_e, q_t, pts[::-1], circula=todos, corte=total - s_f)
    # ida: de la unidad interior al colector más lejano
    pos_te: Dict[str, tuple] = {}
    ini, de = [(xi, ui["IG"][1], ui["IG"][2] + dv + a["sube_ida"]), (xi, ui["IG"][1], zi)], "VF1.B" if frio else "VC1.B"
    p_ida = de
    n, queda = 2, list(cs)
    tes = []                                             # (código, tubo principal, derivación, punto, dirección de la derivación, red, l/h)
    ramales = []
    for c in cs[:-1]:
        q, cod_v = sum(caudal[x["v"].codigo] for x in queda), c["v"].codigo
        d, d2 = gc.diametro(red, q, t_ida, a), gc.diametro(red, caudal[cod_v], t_ida, a)
        te, p = f"TE1.{len(tes) + 1:02d}", (xi, c["iv"][1], zi)
        tes.append((te, d, d2, p, (math.copysign(1, c["iv"][0] - xi), 0, 0), q, "ida", c))
        tramo(f"I{n:02d}", de, te + ".A", d, q, ini + [p], circula=", ".join(x["v"].codigo for x in queda))
        n, de, ini, queda = n + 1, te + ".B", [p], queda[1:]
        ramales.append((te, d2, c))
    qf, cf = caudal[ultimo["v"].codigo], ultimo["v"].codigo
    df = gc.diametro(red, qf, t_ida, a)
    te_b = f"TE1.{len(tes) + 1:02d}"
    p = (xi, yb, zi)
    tes.append((te_b, df, "25" if df != "25" else df, p, (0, 0, -1), qf, "ida", None))
    tramo(f"I{n:02d}", de, te_b + ".A", df, qf, ini + [p], circula=cf)
    li = L(ultimo["i"].pos)
    tramo(f"I{n + 1:02d}", te_b + ".B", cf + ".IG", df, qf, [p, (xi, ultimo["iv"][1], zi), (*ultimo["iv"][:2], zi), ultimo["iv"], li], circula=cf)
    n += 2
    for te, d2, c in ramales:
        tramo(f"I{n:02d}", te + ".C", c["v"].codigo + ".IG", d2, caudal[c["v"].codigo], [(xi, c["iv"][1], zi), (*c["iv"][:2], zi), c["iv"], L(c["i"].pos)], circula=c["v"].codigo)
        n += 1
    # retorno, en el sentido del agua
    te_br = f"TE1.{len(tes) + 1:02d}"
    p = (xr, yb, zr)
    tramo("R02", cf + ".RG", te_br + ".A", df, qf, [L(ultimo["r"].pos), ultimo["rv"], (*ultimo["rv"][:2], zr), (xr, ultimo["rv"][1], zr), p], circula=cf)
    tes.append((te_br, df, "25" if df != "25" else df, p, (-lado, 0, 0), qf, "retorno", None))
    n, de, ini, van = 3, te_br + ".B", [p], [ultimo]
    ram_r = []
    for c in reversed(cs[:-1]):
        te, p = f"TE1.{len(tes) + 1:02d}", (xr, c["rv"][1], zr)
        q = sum(caudal[x["v"].codigo] for x in van)
        tramo(f"R{n:02d}", de, te + ".A", gc.diametro(red, q, t_ida, a), q, ini + [p], circula=", ".join(x["v"].codigo for x in van))
        van.append(c)
        qn = sum(caudal[x["v"].codigo] for x in van)
        d, d2 = gc.diametro(red, qn, t_ida, a), gc.diametro(red, caudal[c["v"].codigo], t_ida, a)
        tes.append((te, d, d2, p, (math.copysign(1, c["rv"][0] - xr), 0, 0), qn, "retorno", c))
        ram_r.append((te, d2, c))
        n, de, ini = n + 1, te + ".B", [p]
    x_n = _x_pared(cont, a["llenado"], lado) or xr + lado * 640.0
    x_v = x_n - lado * 165.0
    for y, k in ((a["llenado"], "L"), (a["vaso"], "V")):
        te, p = f"TE1.{len(tes) + 1:02d}", (xr, y, zr)
        tramo(f"R{n:02d}", de, te + ".A", dm, q_t, ini + [p], circula=todos)
        tes.append((te, dm, a["d_llenado"], p, (lado, 0, 0), q_t, "retorno", None))
        pos_te[k] = (te, p)
        n, de, ini = n + 1, te + ".B", [p]
    rg = ui["RG"]
    p_ret = "TEF1.00.A" if frio else "VC2.A"
    tramo(f"R{n:02d}", de, p_ret, dm, q_t, ini + [(xr, rg[1], zr), (rg[0], rg[1], zr), (rg[0], rg[1], rg[2] + dv + a["sube_retorno"])], circula=todos)
    n += 1
    for te, d2, c in ram_r:
        tramo(f"R{n:02d}", c["v"].codigo + ".RG", te + ".C", d2, caudal[c["v"].codigo], [L(c["r"].pos), c["rv"], (*c["rv"][:2], zr), (xr, c["rv"][1], zr)], circula=c["v"].codigo)
        n += 1
    # bypass, llenado, vaso, agua fría y ACS
    db = next(t[2] for t in tes if t[0] == te_b)
    xm = (xi + xr) / 2
    tramo("B01", te_b + ".C", "VD1.A", db, 0.0, [(xi, yb, zi), (xi, yb, zr), (xm - lado * 45, yb, zr)])
    tramo("B02", "VD1.B", te_br + ".C", db, 0.0, [(xm + lado * 45, yb, zr), (xr, yb, zr)])
    z_gl, z_ve = 1500.0, 1800.0
    d20 = a["d_llenado"]
    tramo("L01", "GL1.B", pos_te["L"][0] + ".C", d20, 0.0, [(x_n - lado * 80, a["llenado"], z_gl + 60), (x_n - lado * 80, a["llenado"], zr), pos_te["L"][1]])
    tramo("V01", pos_te["V"][0] + ".C", "VE2.A", d20, 0.0, [pos_te["V"][1], (x_v, a["vaso"], zr), (x_v, a["vaso"], z_ve)])
    x_s = _x_pared(cont, a["vaso_acs"], -lado)
    x_s = (x_s + lado * 125.0) if x_s is not None else ui["AF"][0] - lado * 90.0
    af, ac, ya, yf = ui["AF"], ui["AC"], a["vaso_acs"], a["fin_acs"]
    zaf, zac, dac = a["alto_af"], a["alto_ac"], a["d_acs"]
    q_acs = qc_acs * 3600
    tramo("F01", "RT1.B", "TE1.90.A", dac, q_acs, [(af[0], ya + 200, zaf), (af[0], ya, zaf)], AFS)
    if ret:
        p = (af[0], a["une_retorno"], zaf)
        tramo("F02", "TE1.90.B", "TE1.91.A", dac, q_acs, [(af[0], ya, zaf), p], AFS)
        tramo("F04", "TE1.91.B", "UI1.AF", dac, q_acs, [p, (af[0], af[1], zaf), af], AFS)
        tes.append(("TE1.91", dac, ret["d"], p, (1, 0, 0), q_acs, "af", None))
    else:
        tramo("F02", "TE1.90.B", "UI1.AF", dac, q_acs, [(af[0], ya, zaf), (af[0], af[1], zaf), af], AFS)
    tramo("F03", "TE1.90.C", "VE3.A", dac, 0.0, [(af[0], ya, zaf), (af[0], ya, zaf - 90), (x_s, ya, zaf - 90), (x_s, ya, 1760.0)], AFS)
    tramo("C01", "UI1.AC", "VC6.A", dac, q_acs, [ac, (ac[0], ac[1], zac), (ac[0], yf - 90, zac)], ACS)
    if ret:                                              # ida hasta el último local, con una te en cada uno, y vuelta al agua fría del depósito
        de, y, qi = "VC6.B", yf, qi_acs
        for k, x in enumerate(locales):
            te, p = f"TE1.{92 + k}", (ac[0], x["y"], zac)
            q = gc.caudal_calculo(qi) * 3600
            tramo(f"C{k + 2:02d}", de, te + ".A", dac, q, [(ac[0], y, zac), p], ACS)
            fin = x is locales[-1]                       # la última: de frente al local y, de lado, el retorno
            tes.append((te, dac, ret["d"] if fin else dac, p, (1, 0, 0) if fin else (0, 0, -1), q, "acs", {**x, "fin": fin}))
            x["te"], de, y, qi = te, te + ".B", x["y"], qi - x["l_s"]
        tramo("H01", te + ".C", "VC7.A", ret["d"], ret["l_h"], p_h1, ACS)
        tramo("H02", "VC8.B", "TE1.91.C", ret["d"], ret["l_h"], p_h2, ACS)

    # ---------------------------------------------------------------- unidades
    def caja(x0, x1, y0, y1, z, h, color):
        return ("prisma", [M(x, y, 0)[:2] for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], z0 + z, h, color)

    def W(p):
        return M(*p)

    def caja_e(x0, x1, y0, y1, z, h, color):
        return ("prisma", [tz.al_mundo((x, y, 0), pe, se)[:2] for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], pe[2] + z, h, color)
    prop = {"Situacion": "PROPUESTA: a confirmar en obra"}
    n_h = len([v for v in vs if v.de(iv.CAJA)])
    be_w = {k: M(*p) for k, p in be.items()}
    s_ext = tz.al_mundo((300.0, 0.0, 900.0), pe, se)
    e_ext = tz.al_mundo((360.0, 0.0, 900.0), pe, se)
    ob.pone("BC1", "bomba|" + maq["ref"], "Bomba de calor, unidad exterior", 1, {
        **ob.fab(maq, marca, ""), "Potencia_a_menos_7_kW": maq["P_menos7_kW"], "Consumo_a_menos_7_kW": maq.get("consumo_menos7_kW", {}).get("45", PENDIENTE),
        "Refrigerante": maq.get("refrigerante", PENDIENTE), "Sonido_dBA": maq.get("sonido_dBA", PENDIENTE), "Peso_kg": maq.get("peso_kg", PENDIENTE),
        "Medidas_mm": " x ".join(f"{x:g}" for x in maq["medidas_mm"]), "Electrica": maq.get("electrica", PENDIENTE), "Lleva_dentro": "BA1, FM1, VS1", **prop},
            [("I", "Ida hacia la unidad interior", S, AGUA, ext["medida"], be_w["I"], ""), ("R", "Retorno de la unidad interior", E, AGUA, ext["medida"], be_w["R"], ""),
             ("E", "Alimentación eléctrica", E, ELEC, "", e_ext, "Por conectar: cuadro eléctrico"), ("S", "Señal con la unidad interior", AMB, SENAL, "", s_ext, ""),
             ("D", "Desagüe del desescarche", S, SANEA, "", tz.al_mundo((0, f_e / 2, soporte), pe, se), "Por conectar: desagüe o drenaje exterior")],
            [caja_e(-w_e / 2, w_e / 2, 0, f_e, soporte, h_e, "blanco")] + [("tubo", [tz.Tramo(tz.al_mundo((-w_e / 4, f_e, soporte + h), pe, se), tz.al_mundo((-w_e / 4, f_e + 25, soporte + h), pe, se))],
                                                                           h_e / 5, "gris") for h in (h_e * 0.27, h_e * 0.73)]
            + [_barra(be_w[k], tz.al_mundo((-ext["puertos"][k][0], 0, ext["puertos"][k][1] + soporte), pe, se), 21.0, "laton") for k in ("I", "R")], sala="Exterior",
            planta=[tz.al_mundo((x, y, 0), pe, se)[:2] for x, y in ((-w_e / 2, 0), (w_e / 2, 0), (w_e / 2, f_e), (-w_e / 2, f_e))])
    sal = g.get("nombre_sala", "")
    ob.pone("UI1", "interior|" + inte["ref"], "Unidad interior con depósito de ACS", 1, {
        **ob.fab(inte, marca, ""), "ACS_l": inte["acs_l"], "Medidas_mm": " x ".join(f"{x:g}" for x in inte["medidas_mm"]), "Peso_kg": inte["peso_kg"], "Electrica": inte["electrica"],
        "Lleva_dentro": "DA1, V31, RE1, VE1", **prop},
            [("IB", "Llegada de la unidad exterior", E, AGUA, inte["medida"], W(ui["IB"]), ""), ("RB", "Vuelta a la unidad exterior", S, AGUA, inte["medida"], W(ui["RB"]), ""),
             ("IG", "Ida a los colectores", S, AGUA, inte["medida"], W(ui["IG"]), ""), ("RG", "Retorno de los colectores", E, AGUA, inte["medida"], W(ui["RG"]), ""),
             ("AF", "Agua fría al depósito", E, AFS, inte["medida_acs"], W(ui["AF"]), ""), ("AC", "Agua caliente sanitaria", S, ACS, inte["medida_acs"], W(ui["AC"]), ""),
             ("D", "Vaciado del depósito y descarga de su válvula de seguridad", S, SANEA, "Rc 1/2\"", M(0, 20, 120), "Por conectar: desagüe, con embudo a la vista"),
             ("E", "Alimentación eléctrica", E, ELEC, "", M(-200, 10, 1500), "Por conectar: cuadro eléctrico"), ("S", "Señal con la unidad exterior", AMB, SENAL, "", M(-240, 10, 1500), "")]
            + [(f"H{k}", "Orden de calefacción (borne «Optional thermostat 1», todas en paralelo)", E, SENAL, "", M(-60 - 30 * k, 10, 1500), "") for k in range(1, n_h + 1)]
            + ([("X", "Salida para la bomba de recirculación del ACS (borne «Extra pump»)", S, ELEC, "", M(-180, 10, 1500), "")] if ret else []),
            [caja(-ancho / 2, ancho / 2, 0, fondo, 0, alto, "blanco"), caja(-90, 90, fondo, fondo + 6, alto - 420, 130, "negro")]
            + [_barra(W((ui[k][0], ui[k][1], alto)), W(ui[k]), 21.0 if k[-1] in "GB" else 13.0, "laton") for k in ui], sala=sal,
            planta=[M(x, y, 0)[:2] for x, y in ((-ancho / 2, 0), (ancho / 2, 0), (ancho / 2, fondo), (-ancho / 2, fondo))])
    for cod_, tipo, nom, en, sol, dat in (
            ("BA1", "circulador", "Bomba de circulación", "BC1", _barra(tz.al_mundo((-300, 120, 500), pe, se), tz.al_mundo((-300, 240, 500), pe, se), 60, "negro"),
             {"Presion_disponible_kPa": round(gc.altura_bomba(cat, q_t) or 0.0, 1) or PENDIENTE, "Caudal_l_h": round(q_t, 1)}),
            ("FM1", "filtro", "Filtro magnético", "BC1", _barra(tz.al_mundo((-430, 150, 300), pe, se), tz.al_mundo((-430, 150, 420), pe, se), 35, "negro"), {}),
            ("VS1", "seguridad", "Válvula de seguridad de la calefacción", "BC1", _barra(tz.al_mundo((-200, 150, 700), pe, se), tz.al_mundo((-200, 150, 770), pe, se), 18, "laton"), {}),
            ("DA1", "deposito", f"Depósito de ACS de {inte['acs_l']} l", "UI1", _barra(M(0, 320, 250), M(0, 320, 1150), 240, "acero"), {"Litros": inte["acs_l"], "Demanda_l_dia": acs["l_dia"]}),
            ("V31", "tres_vias", "Válvula de tres vías: calefacción o ACS", "UI1", _barra(M(150, 120, 1300), M(230, 120, 1300), 25, "laton"), {}),
            ("RE1", "resistencia", f"Resistencia de apoyo de {inte['resistencia_kW']} kW", "UI1", _barra(M(-150, 150, 1250), M(-150, 150, 1500), 45, "negro"), {"Potencia_kW": inte["resistencia_kW"]}),
            ("VE1", "vaso", f"Vaso de expansión de {inte['vaso_l']} l", "UI1", _barra(M(0, 130, 1200), M(0, 230, 1200), 130, "rojo"), {"Litros": inte["vaso_l"], "Precarga_bar": inte["precarga_bar"]})):
        ob.pone(cod_, tipo, nom, 0, {"Fabricante": marca, "Modelo": "Incluido en " + en, **dat}, solidos=[sol], en=en, sala="Exterior" if en == "BC1" else sal)

    # ---------------------------------------------------------------- tes, tramos, codos, adaptadores y aislamiento
    tes.append(("TE1.90", dac, dac, (af[0], ya, zaf), (0, 0, -1), q_acs, "af", None))
    te_de = {t[0]: t for t in tes}
    for te, d, d2, p, der, q, lado_, loc_ in tes:
        eje = (0, 1, 0) if lado_ in ("ida", "acs") else (0, -1, 0)
        clave = f"{d}-{d2}-{d}"
        r = red["tubos"][d]["d_ext"] / 2 + 5
        pa, pb, pc = (tuple(x + k * e for x, e in zip(p, v_)) for v_, k in ((eje, -45), (eje, 45), (der, 45)))
        libre = f"Por conectar: fontanería, {loc_['sala']}" if lado_ == "acs" else ""
        md, md2, rd = f"Ø{d}", f"Ø{d2}", {"af": AFS, "acs": ACS}.get(lado_, AGUA)
        ob.pone(te, "te|" + clave, f"Te {clave}", 1, ob.fab(red["tes"].get(clave), mred, f"Te reducida {clave}"),
                [("A", "Llegada", E, rd, md, W(p), ""), ("B", "Paso recto", S, rd, md, W(p), libre if lado_ == "acs" and loc_["fin"] else ""),
                 ("C", "Derivación", {"ida": S, "retorno": E, "af": AMB, "acs": S}[lado_], rd, md2, W(p), libre if lado_ == "acs" and not loc_["fin"] else "")],
                [_barra(W(pa), W(pb), r, "negro"), _barra(W(p), W(pc), red["tubos"][d2]["d_ext"] / 2 + 5, "negro")], sala=sal, planta=[W(p)[:2]], local=loc_["sala"] if lado_ == "acs" else "")
    for t in tramos:
        c = red["tubos"][t.d]
        pts = [W(q) for q in t.pts]
        giros = [i for i in range(1, len(pts) - 1)]
        t.codos, t.metros = len(giros), round(_largo(pts) / 1000, 2)
        temp = a["t_acs"] if t.red == ACS else a["t_fria"] if t.red == AFS else t_ret if t.codigo[4] == "R" else t_ida
        z_ = c.get("zeta") or {}
        if t.l_h:
            t.v_ms = gc.velocidad(c, t.l_h)
            t.r_mbar_m = gc.mbar_m(c, t.l_h, temp, red.get("factor_60C", 1.0)) or (gc.mbar_m_formula(c, t.l_h, temp, a) if t.red in (ACS, AFS) else 0.0)
            loc = gc.perdida_local(z_.get("codo", 0) * len(giros), c, t.l_h, temp)
            for otro in (t.de, t.a):
                te = te_de.get(otro.rsplit(".", 1)[0])
                if te and (te[6] == "ida") == (otro == t.de):                    # la te se cuenta una vez, en el tramo que sale (ida) o que llega (retorno)
                    ct = red["tubos"][te[1]]
                    if te[7] is not None or otro.endswith((".A", ".B")):
                        loc += gc.perdida_local(ct["zeta"]["derivacion" if otro.endswith(".C") else "paso"], ct, te[5], temp)
                elif not te and not otro.startswith("TEF"):
                    loc += gc.perdida_local(z_.get("adaptador", 0), c, t.l_h, temp)
            t.dp_local_mbar = loc
            t.dp_mbar = t.r_mbar_m * t.metros + loc
        color = {AFS: "azul_claro", ACS: "naranja"}.get(t.red, "azul" if t.codigo[4] in "RLV" else "rojo")
        eje = tz.curvado(pts, 1.6 * c["d_ext"], c["d_ext"] / 2)
        que = {"I": "Ida general", "R": "Retorno general", "B": "Bypass", "L": "Llenado", "V": "Expansión", "F": "Agua fría al depósito", "C": "Ida de ACS", "H": "Retorno de ACS"}[t.codigo[4]]
        s_ent, s_sal = t.de, t.a
        hid = {"Caudal_l_h": round(t.l_h, 1), "Velocidad_ms": round(t.v_ms, 3), "DP_por_metro_mbar": round(t.r_mbar_m, 2), "DP_accesorios_kPa": round(t.dp_local_mbar / 10, 3),
               "DP_tramo_kPa": round(t.dp_mbar / 10, 3)} if t.l_h else {"Caudal_l_h": "Sin caudal en proyecto" if t.red == AGUA else "Sin caudal en proyecto: solo absorbe la dilatación"}
        ob.pone(t.codigo, "tuberia|" + t.d, f"{que}, {t.de.rsplit('.', 1)[0]} a {t.a.rsplit('.', 1)[0]}", t.metros,
                {**ob.fab(c, mred, ""), "Seccion": f"Ø{c['d_ext']:g} x {c['espesor']:g}".replace(".", ","), "Longitud_m": t.metros, "Codos": t.codos, **hid, "Da_servicio_a": t.circula or "—",
                 "Desde": s_ent, "Hasta": s_sal, "Recorrido": "PROPUESTA"},
                [("A", "Entrada del tramo", E, t.red, f"Ø{t.d}", pts[0], ""), ("B", "Salida del tramo", S, t.red, f"Ø{t.d}", pts[-1], "")],
                [("tubo", eje, c["d_ext"] / 2, color)], sala=sal, eje=pts, color=color)
        for i in giros:
            k = ob.sigue("CD")
            m = red["codos"].get(t.d)
            arco = [x for x in eje if x.radio and math.dist(x.medio, pts[i]) < 3 * c["d_ext"]][:1] or [tz.Tramo(_hacia(pts[i], pts[i - 1], 20), _hacia(pts[i], pts[i + 1], 20))]
            ob.pone(k, "codo|" + t.d, f"Codo de {t.codigo}", 1, {**ob.fab(m, mred, f"Codo de {t.d} mm a 90°"), "Tramo": t.codigo}, solidos=[("tubo", arco, c["d_ext"] / 2 + 5, "negro")], sala=sal,
                    rel={"tramo": t.codigo})
        for extremo, p, sig in ((t.de, pts[0], pts[1]), (t.a, pts[-1], pts[-2])):
            if extremo.rsplit(".", 1)[0] in te_de or extremo.startswith("TEF"):
                continue
            fin = extremo.rsplit(".", 1)[0]
            clave = _rosca(t.d, fin, extremo, red)
            m = red["adaptadores"].get(clave)
            ob.pone(ob.sigue("AD"), "adaptador|" + clave, f"Adaptador de {t.codigo} a {fin}", 1, {**ob.fab(m, mred, f"Adaptador de {clave.replace('-', ' mm a ', 1)}"), "Tramo": t.codigo},
                    solidos=[_barra(p, _hacia(p, sig, min(45.0, 0.45 * math.dist(p, sig))), c["d_ext"] / 2 + 6, "laton")], sala=sal, rel={"tramo": t.codigo})
        if t.codigo[4] in "IRBCH":
            trozos = [("", pts, False)]
            if t.corte:
                x, y = _parte(pts, t.corte)
                trozos = [("e", x, True), ("i", y, False)] if t.codigo.endswith("I01") else [("i", x, False), ("e", y, True)]
            for suf, q, ex in trozos:
                e_ = max(gc.aislante_mm(c["d_ext"], ex, ext["aislante_min_mm"] if t.corte else 0.0), e_f.get(ex, 0.0) if t.corte else 0.0)
                ob.pone(t.codigo.replace("TG", "AI") + suf, f"aislante|{t.d}-{e_:.0f}{'-ext' if ex else ''}", f"Aislamiento de {t.codigo}" + (", fuera" if ex else ", dentro" if suf else ""),
                        round(_largo(q) / 1000, 2), {**ob.fab(None, "", f"Coquilla para tubo de {t.d} mm, {e_:.0f} mm de grueso" + (", con protección para intemperie" if ex else "")), "Grueso_mm": e_,
                                                     "Tramo": t.codigo, "Norma": "RITE, IT 1.2.4.2.1, con 0,040 W/(m·K)"},
                        solidos=[("tubo", tz.curvado(q, 1.6 * c["d_ext"] + e_, c["d_ext"] / 2 + e_), c["d_ext"] / 2 + e_, "aislante")], sala=sal, rel={"tramo": t.codigo})

    # ---------------------------------------------------------------- valvulería, vasos y grupos
    def inline(cod_, tipo, nom, pa, pb, red_, medida, dat, r=r25, color="laton", mando=True, ea="Entrada", sb="Salida", nb="", sa="", mas=()):
        """Una llave o similar, entre dos puntos."""
        m = tuple((x + y) / 2 for x, y in zip(pa, pb))
        sol = [_barra(W(pa), W(pb), r, color)]
        if mando:
            v_ = (1, 0, 0) if abs(pa[0] - pb[0]) < 1 else (0, 0, 1)
            sol.append(_barra(W(m), W(tuple(x + 60 * k for x, k in zip(m, v_))), 8, "rojo"))
        return ob.pone(cod_, tipo, nom, 1, dat, [("A", ea, E, red_, medida, W(pa), sa), ("B", sb, S, red_, medida, W(pb), nb), *mas], sol, sala=sal if not cod_.startswith("VA") else "Exterior")
    llave = "Llave de esfera de {}"

    def generico(nom, nota=""):
        return {**ob.fab(None, "", nom), **({"Nota": nota} if nota else {})}
    arriba = {k: (*ui[k][:2], ui[k][2] + dv) for k in ui}
    inline("VC1", "llave|1 1/4", "Llave de corte de la ida general", ui["IG"], arriba["IG"], AGUA, inte["medida"], generico(llave.format('1 1/4"')))
    inline("VC2", "llave|1 1/4", "Llave de corte del retorno general", arriba["RG"], ui["RG"], AGUA, inte["medida"], generico(llave.format('1 1/4"')))
    inline("VC3", "llave|1 1/4", "Llave de corte de la llegada de la exterior", arriba["IB"], ui["IB"], AGUA, inte["medida"], generico(llave.format('1 1/4"')))
    an = {**ob.fab(acc["anticongelante"], marca, ""), "Nota": acc["anticongelante"]["nota"] + ". Rosca de 1\": su unión con el tubo de 40 está por definir, VERIFICAR"}
    inline("VA1", "anticongelante", "Válvula anticongelante de la ida", be["I"], (be["I"][0], be["I"][1] + 60, be["I"][2]), AGUA, '1"', an, mando=False)
    inline("VA2", "anticongelante", "Válvula anticongelante del retorno", (be["R"][0], be["R"][1] + 60, be["R"][2]), be["R"], AGUA, '1"', an, mando=False)
    inline("VD1", "diferencial", "Válvula de presión diferencial (bypass)", (xm - lado * 45, yb, zr), (xm + lado * 45, yb, zr), AGUA, PENDIENTE,
           generico("Válvula de presión diferencial regulable", "abre cuando los termostatos cierran circuitos, para que la máquina no se quede sin caudal"))
    vaso = _volumenes(vs, tramos, red, inte)
    vaso["fancoils"] = a["agua_fancoils_l"]
    vaso["total"] += vaso["fancoils"]
    ve = gc.vaso(vaso["total"], t_ida, cat, a, vaso["red_maquina"])
    ob.pone("VE2", "vaso|calefaccion", f"Vaso de expansión de calefacción de {ve['anadir_l']} l", 1, {
        **generico(f"Vaso de expansión de membrana de {ve['anadir_l']} l, para calefacción"), "Litros": ve["anadir_l"], "Precarga_bar": inte["precarga_bar"], "Norma": "UNE 100155 y UNE-EN 12828"},
            [("A", "Conexión al retorno", AMB, AGUA, PENDIENTE, M(x_v, a["vaso"], z_ve), "")],
            [_barra(M(x_v, a["vaso"], z_ve - 300), M(x_v, a["vaso"], z_ve - 20), 115 + ve["anadir_l"], "rojo"), _barra(M(x_v, a["vaso"], z_ve - 20), M(x_v, a["vaso"], z_ve), 10, "laton")], sala=sal,
            planta=[M(x_v, a["vaso"], 0)[:2]])
    x_g = x_n - lado * 80
    ob.pone("GL1", "llenado", "Grupo de llenado con desconector y manómetro", 1, {
        **generico("Grupo de llenado DN 15 con desconector, retención, filtro y manómetro", "la UNE 100155 pide separar esta agua de la de la red pública"), "Norma": "UNE 100155"},
            [("A", "Agua fría de la red", E, AFS, "DN 15", M(x_g, a["llenado"], z_gl - 200), "Por conectar: fontanería"), ("B", "Al retorno general", S, AGUA, "DN 15", M(x_g, a["llenado"], z_gl + 60), "")],
            [_barra(M(x_g, a["llenado"], z_gl - 200), M(x_g, a["llenado"], z_gl + 60), 24, "laton"), _barra(M(x_g, a["llenado"], z_gl), M(x_g - lado * 70, a["llenado"], z_gl), 30, "gris")], sala=sal,
            planta=[M(x_g, a["llenado"], 0)[:2]])
    y0 = ya + 200
    inline("RT1", "retencion", "Válvula de retención del agua fría", (af[0], y0 + 80, zaf), (af[0], y0, zaf), AFS, inte["medida_acs"], generico('Válvula de retención de 3/4"'), 20, mando=False)
    inline("VR1", "reductora", "Válvula reductora de presión a 3,5 bar", (af[0], y0 + 170, zaf), (af[0], y0 + 80, zaf), AFS, inte["medida_acs"],
           generico('Válvula reductora de presión de 3/4", a 3,5 bar', "la pide el manual de la unidad interior"), 24, mando=False)
    inline("VC5", "llave|3/4", "Llave de corte del agua fría", (af[0], yf, zaf), (af[0], y0 + 170, zaf), AFS, inte["medida_acs"], generico(llave.format('3/4"')), 18, ea="Agua fría de la red", sa="Por conectar: fontanería")
    inline("VC6", "llave|3/4", "Llave de corte del agua caliente", (ac[0], yf - 90, zac), (ac[0], yf, zac), ACS, inte["medida_acs"], generico(llave.format('3/4"')), 18, sb="Agua caliente hacia los grifos", nb="" if ret else "Por conectar: fontanería")
    if ret:
        y, x_h = a["bomba_retorno"], ac[0] + a["separa_retorno_acs"]
        inline("VC7", "llave|3/4", "Llave de corte del retorno de ACS", (x_h, y, zac), (x_h, y - 90, zac), ACS, 'R 3/4"', generico(llave.format('3/4"')), 18)
        inline("BR1", "circulador|acs", "Bomba de recirculación del ACS", (x_h, y - 90, zac), (x_h, y - 270, zac), ACS, PENDIENTE,
               {**generico("Bomba de recirculación para agua sanitaria", "la manda la unidad interior por horario (salida «Extra pump»); consumo máximo de esa salida, VERIFICAR"), "Caudal_l_h": round(ret["l_h"], 1),
                "DP_kPa": round(ret["dp_kPa"], 2), "Norma": "CTE DB-HS 4"}, 45, "negro", mando=False,
               mas=[("E", "Alimentación", E, ELEC, "", M(x_h, y - 180, zac + 45), "")])
        inline("RT2", "retencion", "Válvula de retención del retorno de ACS", (x_h, y - 270, zac), (x_h, y - 350, zac), ACS, 'R 3/4"', generico('Válvula de retención de 3/4"'), 20, mando=False)
        inline("VC8", "llave|3/4", "Llave de corte del retorno de ACS", (x_h, y - 350, zac), (x_h, y - 440, zac), ACS, 'R 3/4"', generico(llave.format('3/4"')), 18)
    ob.pone("VE3", "vaso|acs", "Vaso de expansión del ACS de 10 l", 1, {**generico("Vaso de expansión de 10 l para agua sanitaria, a 3,5 bar", "lo recomienda el manual de la unidad interior"), "Litros": 10, "Precarga_bar": 3.5},
            [("A", "Conexión al agua fría", AMB, AFS, inte["medida_acs"], M(x_s, ya, 1760.0), "")], [_barra(M(x_s, ya, 1460), M(x_s, ya, 1740), 110, "blanco"),
                                                                                                _barra(M(x_s, ya, 1740), M(x_s, ya, 1760), 10, "laton")], sala=sal, planta=[M(x_s, ya, 0)[:2]])
    for k, (p, t, donde) in enumerate((((xi, 200.0, zi), tramos_de(tramos, p_ida), sal), ((xr, 200.0, zr), tramos_a(tramos, p_ret), sal),
                                       ((ui["IB"][0], -20.0, a["alto_ext_ida"]), "TG1.I01", sal), ((ui["RB"][0], -20.0, a["alto_ext_retorno"]), "TG1.R01", sal)), 1):
        ob.pone(f"PU{k}", "purgador", f"Purgador manual de {t}", 1, {**generico("Purgador manual DN 15, con su toma", "punto alto. Manual: el fabricante no admite purgadores automáticos dentro de casa (R290)"), "Tramo": t},
                solidos=[_barra(W(p), W((p[0], p[1], p[2] + 75)), 10, "laton")], sala=donde, rel={"tramo": t})
    # señal y órdenes de marcha
    zc = a["alto_cable"]

    def cable(cod_, tipo, nom, de, a_, pts, dat, red_=SENAL):
        m = round(_largo(tz.limpia(pts)) / 1000, 2)
        pts = [tuple(q) for q in tz.limpia(pts)]
        ob.pone(cod_, tipo, nom, m, {**dat, "Desde": de, "Hasta": a_, "Recorrido": "PROPUESTA"},
                [("A", "Extremo de " + de.split(".")[0], E, red_, "", pts[0], ""), ("B", "Extremo de " + a_.split(".")[0], S, red_, "", pts[-1], "")],
                [_barra(p, q, 5, "verde") for p, q in zip(pts, pts[1:])], sala=sal, eje=pts, color="verde")
        for x, y in ((de, cod_ + ".A"), (cod_ + ".B", a_)):
            if x in ob.puertos and y in ob.puertos:
                ob.une(x, y)
        return m
    ls, xc = L(s_ext), -ancho / 2 + 40
    cable("WB1", "cable|2x0,75", "Señal entre las dos unidades", "BC1.S", "UI1.S", [s_ext, W((ls[0], fuera - 20, ls[2])), W((xc, fuera - 20, ls[2])), W((xc, fuera - 20, 1950.0)), W((xc, 10, 1950.0)),
                                                                                  W((-240, 10, 1950.0)), M(-240, 10, 1500)], generico("Cable de señal de 2 x 0,75 mm²", "sección mínima del manual de la unidad exterior"))
    k = 0
    for v in vs:
        for cx in v.de(iv.CAJA):
            k += 1
            b = next(q for q in cx.puertos if q.codigo.endswith(".B"))
            p = L(b.pos)
            hacia = math.copysign(60.0 + 25 * k, xi - p[0])
            fin = M(-60 - 30 * k, 10, 1500)
            f = L(fin)
            cod_ = f"WB{k + 1}"
            m = cable(cod_, "cable|3x0,5", f"Orden de marcha de {cx.codigo}", b.codigo, f"UI1.H{k}", [b.pos, W((p[0], p[1], zc)), W((p[0] + hacia, p[1], zc)), W((p[0] + hacia, 10, zc)), W((f[0], 10, zc)), fin],
                      generico("Cable de 3 x 0,5 mm²", "la caja cierra el contacto cuando algún termostato pide calor; tipo de contacto de la caja, VERIFICAR"))
            b.conecta, b.nota = cod_ + ".A", ""
            ob.puertos[cod_ + ".A"].conecta = b.codigo
            if m > 50:
                ob.piezas[-1].datos["Aviso"] = "Más de 50 m, el máximo de la máquina"
    if ret:
        x_h, y = ac[0] + a["separa_retorno_acs"], a["bomba_retorno"] - 180
        cable(f"WB{k + 2}", "cable|2x1,5", "Alimentación de la bomba de recirculación", "UI1.X", "BR1.E", [M(-180, 10, 1500), M(-180, 10, zc), M(x_h, 10, zc), M(x_h, y, zc), M(x_h, y, zac + 45)],
              generico("Cable de 2 x 1,5 mm²", "sección mínima del manual de la unidad interior para la bomba extra"), ELEC)
    # pasamuros y apoyos
    e_p = a["pared_ext"]
    for k, (x, z, r, que) in enumerate(((ui["IB"][0], a["alto_ext_ida"], 55, "de la ida"), (ui["RB"][0], a["alto_ext_retorno"], 55, "del retorno"), (xc, 1950.0, 25, "de los cables")), 1):
        ob.pone(f"PM{k}", "pasamuros", f"Pasamuros {que}, sellado", 1, {**generico("Pasamuros sellado", "la unidad lleva R290: ningún hueco abierto en la pared junto a ella"), "Largo_mm": e_p},
                solidos=[_barra(W((x, fuera, z)), W((x, fuera + e_p, z)), r, "gris")], sala=sal)
    for k, x in enumerate((-w_e / 2 + 200, w_e / 2 - 200), 1):
        ob.pone(f"SP{k}", "soporte", "Base de suelo de la unidad exterior", 1, ob.fab(acc["soporte"], marca, ""), solidos=[caja_e(x - 65, x + 65, -85, f_e + 85, 0, soporte, "negro")], sala="Exterior")
    ob.pone("RB1", "bandeja", "Resistencia de la bandeja de BC1", 1, ob.fab(acc["resistencia_bandeja"], marca, ""), solidos=[caja_e(-w_e / 2 + 100, w_e / 2 - 100, 60, f_e - 60, soporte, 15, "naranja")], sala="Exterior")

    # ---------------------------------------------------------------- uniones
    for x, y in (("BC1.I", "VA1.A"), ("VA2.B", "BC1.R"), ("VC3.B", "UI1.IB"), ("UI1.IG", "VC1.A"), ("VC2.B", "UI1.RG"), ("VC5.B", "VR1.A"), ("VR1.B", "RT1.A"),
                 *((("VC7.B", "BR1.A"), ("BR1.B", "RT2.A"), ("RT2.B", "VC8.A")) if ret else ())):
        ob.une(x, y)
    for t in tramos:
        for otro, mio in ((t.de, t.codigo + ".A"), (t.a, t.codigo + ".B")):
            if otro in ob.puertos:
                ob.une(otro, mio)
            elif otro.startswith(("VF1.", "TEF1.")):     # los une core/fancoil.py
                ob.puertos[mio].nota = "Por conectar: fancoils"
            else:                                        # un colector
                q = next(q for v in vs for q in v.pieza(v.codigo).puertos if q.codigo == otro)
                q.conecta, q.nota, q.medida = mio, "", 'G 1"'
                ob.puertos[mio].conecta = otro

    # ---------------------------------------------------------------- resultado
    por_c = {c["v"].codigo: (sum(t.dp_mbar for t in tramos if c["v"].codigo in t.circula.split(", ")), c["v"].resultado.dp_mbar) for c in cs}
    crit = max(por_c, key=lambda k: sum(por_c[k]))
    disp = gc.altura_bomba(cat, q_t)
    # presión del agua caliente hasta el último local, desde la reductora; sin el depósito ni el ramal del local, que no tienen dato
    suyos = [t for t in tramos if t.red in (ACS, AFS) and t.l_h and t.codigo[4] in "FC"]
    v34 = qc_acs / 0.314                                 # valvulería de 3/4", 20 mm de paso
    baja = sum(t.dp_mbar for t in suyos) / 10 + (a["k_retencion"] + 2 * a["k_llave"]) * v34 ** 2 / 2
    sube = (a["alto_ac"] - a["alto_af"]) / 1000 * 9.81
    tubo_acs = {"l_s_instalado": qi_acs, "l_s": qc_acs, "d": a["d_acs"], "v_ms": gc.velocidad(red["tubos"][a["d_acs"]], qc_acs * 3600) if qc_acs else 0.0, "dp_kPa": baja, "kPa_final": a["p_reductora_kPa"] - baja - sube,
                "humedos": humedos}
    c = {"q_agua_W": q_agua, "q_salas_W": q_salas, "t_ida": t_ida, "t_retorno": t_ret, "caudal_l_h": q_t, "acs": acs, "maquina": maq, "compara": compara, "por_colector": por_c, "critico": crit,
         "dp_kPa": sum(por_c[crit]) / 10, "disponible_kPa": disp, "vaso": ve, "volumen": vaso, "t_exterior": a["t_exterior"], "horas_acs": deposito["h_dia"], "deposito": deposito, "tubo_acs": tubo_acs,
         "acs_lejos": lejos, "locales": locales, "retorno_acs": ret, "ajustes": a}
    out = Generador("BC1", "Bomba de calor y red general", g["planta"], ob.piezas, tramos, c, {"fuente": f"{cat['fuente']} {red['fuente']}"}, id=g["id"])
    out.materiales = materiales(out, red, a)
    out.avisos = _avisos(out, vs, cat, ext, g, L, cont)
    return out


def _agua_caliente(vs, L, ac, a) -> tuple:
    """(locales con agua caliente por el orden en que los sirve el tubo del pasillo, los que quedan a más de 15 m de tubo, todos). La distancia es la del tubo, no
    en línea recta: hasta el centro de su mueble (o del local), con la bajada al grifo."""
    out, dichos = [], {k.strip().lower(): v for k, v in a["aparatos"].items()}
    for z in {z.id: z for v in vs for z in v.zonas if z.sala.lower().startswith(HUMEDOS)}.values():
        c = [L((*p, z.z)) for p in (z.muebles[0] if getattr(z, "muebles", None) else z.contorno)]
        q = [sum(p[i] for p in c) / len(c) for i in (0, 1)]
        y = min(L((*p, z.z))[1] for p in z.contorno) + a["entra_local"]
        m = (a["alto_ac"] - ac[2]) + abs(y - ac[1]) + abs(q[1] - y) + abs(q[0] - ac[0]) + a["alto_ac"] - a["grifo"]
        q_ls, aps = gc.caudal_instalado(z.sala, dichos.get(z.sala.lower()))
        out.append({"sala": z.sala, "y": y, "m": m / 1000, "l_s": q_ls, "aparatos": aps, "supuesto": z.sala.lower() not in dichos})
    lejos = [(x["sala"], x["m"]) for x in out if x["m"] >= a["acs_retorno_m"]]
    sirve = sorted((x for x in out if x["y"] > a["bomba_retorno"] + 300), key=lambda x: x["y"])
    return sirve, (lejos if sirve else []), out


def _cara(g: dict, s: Pt) -> float:
    """Cota, en la dirección ``s``, de la cara de dentro de la fachada: la pared de la sala que queda detrás de la unidad interior."""
    p = g["pos_int"]
    if not g.get("sala"):
        return p[0] * s[0] + p[1] * s[1] - 100.0
    c, n = list(g["sala"]), (-s[1], s[0])
    t, out = p[0] * n[0] + p[1] * n[1], []
    for a, b in zip(c, c[1:] + c[:1]):
        ta, tb = (q[0] * n[0] + q[1] * n[1] for q in (a, b))
        if (ta - t) * (tb - t) < 0:
            k = (t - ta) / (tb - ta)
            out.append(sum((a[i] + (b[i] - a[i]) * k) * s[i] for i in (0, 1)))
    aqui = p[0] * s[0] + p[1] * s[1]
    return max((x for x in out if x <= aqui + 1), default=aqui - 100.0)


def tramos_de(ts: Sequence[Tramo], puerto: str) -> str:
    """Código del tramo que sale de un puerto."""
    return next(t.codigo for t in ts if t.de == puerto)


def tramos_a(ts: Sequence[Tramo], puerto: str) -> str:
    """Código del tramo que llega a un puerto."""
    return next(t.codigo for t in ts if t.a == puerto)


def _rosca(d: str, pieza: str, puerto: str, red: dict) -> str:
    """Clave del adaptador que hace falta entre un tubo y una pieza."""
    if puerto.endswith((".IG", ".RG")) and pieza != "UI1":
        return d + "-G1 tuerca"
    if pieza in ("VC1", "VC2", "VC3", "VF1"):
        return d + "-R1 1/4 macho"
    if pieza == "VD1":
        return d + "-R1 macho"
    if pieza == "UI1":
        return d + ("-R1 1/4 hembra" if puerto.endswith("B") else "-R3/4 hembra")
    return d + {"VA1": "-1 pulgada", "VA2": "-1 pulgada"}.get(pieza, "-R3/4 macho")


def _volumenes(vs, tramos, red, inte) -> dict:
    """Litros de agua: tubo del suelo, red general, máquina, total y los que circulan aunque se cierren todos los termostatos."""
    suelo = 0.0
    for v in vs:
        e = (v.catalogo.get("tubo") or {}).get("espesor", calc.DEFAULTS["espesor"])
        suelo += sum(p.medicion * math.pi * (2 * p.geo["radio"] - 2 * e) ** 2 / 4000 for p in v.de(iv.TUBO))
    lit = {t.codigo: _largo(t.pts) / 1000 * gc.litros_m(red["tubos"][t.d]) for t in tramos if t.red == AGUA}
    yb = next(i for i, t in enumerate(tramos) if t.a.endswith(".A") and t.a.startswith("TE1") and any(x.codigo == "TG1.B01" and x.de[:6] == t.a[:6] for x in tramos))
    te_b, te_r = tramos[yb].a[:6], next(t.a[:6] for t in tramos if t.codigo == "TG1.B02")
    fuera = {t.codigo for t in tramos if t.de == te_b + ".B" or t.a == te_r + ".A" or (len(t.circula.split(", ")) == 1 and t.de.endswith(".C")) or (t.a.endswith(".C") and t.codigo[4] == "R")}
    siempre = sum(x for k, x in lit.items() if k not in fuera and k[4] in "IRB") + inte["agua_propia_l"]
    return {"suelo": suelo, "red": sum(lit.values()), "maquina": float(inte["agua_propia_l"]), "red_maquina": inte["agua_propia_l"] + lit["TG1.I01"] + lit["TG1.R01"], "total": suelo + sum(lit.values()) + inte["agua_propia_l"], "siempre": siempre}


def materiales(g: Generador, red: dict, a: dict) -> List[med.Material]:
    """Una línea por material, con sus piezas."""
    grupos: Dict[str, List[iv.Pieza]] = {}
    for p in g.piezas:
        if p.medicion:
            grupos.setdefault(p.tipo, []).append(p)
    out = []
    for tipo, ps in grupos.items():
        d, m = ps[0].datos, med.Material(ps[0].datos["Modelo"], ps[0].unidad, 0.0, ps[0].datos["Referencia"], PENDIENTE, ps[0].datos.get("Pagina", ""), tipo=tipo)
        m.lineas = [(f"{p.codigo} · {p.nombre}", p.medicion) for p in ps]
        m.medicion = m.total
        nota = [d["Nota"]] if d.get("Nota") else []
        if ps[0].clase == "tuberia":
            b = red["tubos"][ps[0].tipo.split("|")[1]]["barra_m"]
            n = math.ceil(m.medicion * (1 + a["recorte_barra"]) / b - 1e-9)
            m.compra = f"{n} barra{'s' if n > 1 else ''} de {b} m"
            nota.append(f"con un {a['recorte_barra'] * 100:.0f} % de recortes supuesto")
        elif d["Referencia"] != PENDIENTE and m.unidad == "ud":
            m.compra = f"{m.medicion:.0f} ud"
        elif m.unidad == "m" and ps[0].clase == "cable":
            nota.append("recorrido propuesto, sin puntas ni reserva")
        if med.padre(tipo):
            nota.append("en el BC3 va dentro de la partida de su tubería")
        m.nota = "; ".join(nota)
        out.append(m)
    orden = ["bomba", "interior", "bandeja", "soporte", "anticongelante", "tuberia", "codo", "te", "adaptador", "aislante", "llave", "diferencial"]
    return sorted(out, key=lambda m: (orden.index(m.tipo.split("|")[0]) if m.tipo.split("|")[0] in orden else len(orden)))


def _n(x: float, d: int = 1) -> str:
    return iv.fijo(x, d)


def _veredicto(d: dict) -> str:
    """Cumple o no el depósito, y por cuánto."""
    if not d["cumple"]:
        return f"NO CUMPLE, le faltan {_n(-d['margen_kWh'], 2)} kWh"
    return "cumple al límite, sin margen" if d["margen_kWh"] < 0.1 else f"cumple, con {_n(d['margen_kWh'], 2)} kWh de margen"


def _avisos(g: Generador, vs, cat, ext, datos, L, cont) -> List[str]:
    """Lo que tiene que saber quien proyecta: por qué esa máquina, lo que va justo y lo que falta."""
    c, m = g.calculo, g.calculo["maquina"]
    out = [f"La situación de {g.codigo} y UI1 y el recorrido de la red son una PROPUESTA: tubo por el techo del pasillo, con falso techo (HIPÓTESIS)."]
    t24 = lambda f: f"{f['ref']}, {_n(f['h_suelo'])} h de suelo y {_n(f['h_acs'])} de ACS" + ("" if f["basta"] else ", no llega")          # noqa: E731
    out.append(f"Máquina: a {_n(c['t_exterior'], 0)} °C el agua del suelo lleva {_n(c['q_agua_W'] / 1000)} kW ({_n(c['q_salas_W'] / 1000)} de las salas y el resto hacia abajo) y el ACS pide "
               f"{_n(c['acs']['kWh_dia'])} kWh al día. En las 24 h del día de proyecto: " + "; ".join(t24(f) for f in c["compara"]) + ".")
    f = next(f for f in c["compara"] if f["ref"] == m["ref"])
    if not f["basta"]:
        falta = (f["h_dia"] - 24) * m["P_menos7_kW"]
        out.append(f"{m['ref']} no llega: ese día faltan {_n(f['h_dia'] - 24)} h de máquina, {_n(falta, 0)} kWh, que pondría la resistencia de apoyo RE1, de {_n(cat['interior']['resistencia_kW'], 0)} kW"
                   + (f". El retorno de ACS pierde {_n(c['acs']['kWh_retorno'])} kWh al día: con su bomba por horario, falta menos" if c["retorno_acs"] else "") + ".")
    d, t = c["deposito"], c["tubo_acs"]
    tope = f"cumple con la sonda a {_n(d['sonda_max'] * 100, 0)} % de la altura o más abajo" if d["sonda_max"] else "no cumple con la sonda a ninguna altura"
    out.append(f"Depósito de ACS por la UNE-EN 12831-3: {_veredicto(d)}. La altura de la sonda es una HIPÓTESIS "
               f"({_n(d['sonda'] * 100, 0)} %): {tope}. PENDIENTE de Panasonic. Lleno da {_n(d['l_grifo_lleno'], 0)} l de agua a {_n(c['ajustes']['t_grifo'], 0)} °C, y {_n(d['l_grifo_arranca'], 0)} l "
               "cuando vuelve a calentar. La norma reparte el agua por horas: dos bañeras seguidas piden más.")
    tope = cat["interior"].get("recarga_max_min") or math.inf
    if d["recarga_min"] > tope:
        out.append(f"La recarga más larga del depósito dura {d['recarga_min']} min, y la máquina sale de fábrica con un tope de {tope}: subirlo en su mando, o volverá a calefacción con el depósito a medias.")
    sup = [x for x in t["humedos"] if x["supuesto"]]
    if sup:
        out.append("Aparatos con agua caliente supuestos (HIPÓTESIS): " + "; ".join(f"{x['sala']}, {' y '.join(x['aparatos'])}" for x in sup) + ". De ellos sale el caudal del ACS; se cambian en la propiedad AparatosACS.")
    if t["humedos"]:
        if not 0.5 <= t["v_ms"] <= 3.5:
            out.append(f"El agua caliente va a {_n(t['v_ms'], 2)} m/s, fuera de los 0,5 a 3,5 m/s de la UNE 149201.")
        out.append(f"Presión del agua caliente: con 3,5 bar en la reductora llegan {_n(t['kPa_final'], 0)} kPa al final de la ida, sin contar lo que pierde el depósito (PENDIENTE de Panasonic) ni el ramal del local. "
                   "La UNE 149201 pide 100 kPa en el grifo. Falta la presión de la red.")
    fuera_ = [x["sala"] for x in t["humedos"] if c["retorno_acs"] and x["sala"] not in [y["sala"] for y in c["locales"]]]
    if fuera_:
        out.append(f"{', '.join(fuera_)}: su agua caliente cuenta en el caudal, pero queda antes de la primera te; su ramal hay que trazarlo aparte.")
    if c["disponible_kPa"] is None:
        out.append(f"El caudal ({_n(c['caudal_l_h'], 0)} l/h) se sale de la curva de la bomba de la máquina.")
    elif c["dp_kPa"] > c["disponible_kPa"]:
        out.append(f"La bomba de la máquina no puede: hacen falta {_n(c['dp_kPa'])} kPa y da {_n(c['disponible_kPa'])}.")
    ajuste = [(k, sum(c["por_colector"][c["critico"]]) - sum(x)) for k, x in c["por_colector"].items() if k != c["critico"]]
    out += [f"Equilibrado entre colectores: a {k} le sobran {_n(x, 0)} mbar respecto a {c['critico']}; se quitan cerrando sus caudalímetros por igual." for k, x in ajuste if x > 5]
    ve, vo = c["vaso"], c["volumen"]
    if ve["agua_l"] > ve["agua_max_l"]:
        out.append(f"Agua de la instalación: {_n(ve['agua_l'], 0)} l, y Panasonic pide otro vaso por encima de {ve['agua_max_l']:.0f}: se añade VE2, de {ve['anadir_l']} l. Por la UNE 100155 solo harían falta "
                   f"{_n(ve['une_l'])} l, y por la UNE-EN 12828, {_n(ve['en_12828_l'])}.")
    suma = ve["trae_l"] + ve["anadir_l"]
    out.append(f"Vaso por la UNE-EN 12828: hacen falta {_n(ve['en_12828_l'])} l y hay {_n(suma, 0)}. Con toda el agua a {_n(cat['interior']['t_carga_max'], 0)} °C, que no pasa porque el suelo va a {_n(c['t_ida'], 0)}, pediría "
               f"{_n(ve['en_12828_max_l'])}" + (", y también cabe." if suma >= ve["en_12828_max_l"] else "."))
    out.append(f"Seguridad por la UNE-EN 12828: entre BC1 y UI1 solo lleva llave la ida (VC3), para que la resistencia RE1 no se pueda quedar sin la válvula de seguridad VS1, que está en BC1. VS1 abre a {_n(c['ajustes']['p_valvula_bar'], 0)} bar; "
               f"su tamaño es {PENDIENTE} (mínimo DN 15) y su desagüe tiene que quedar a la vista. El manómetro del llenado, hasta {_n(1.5 * c['ajustes']['p_valvula_bar'], 0)} bar como poco. La llave de VE2, si se pone, bloqueada en abierto.")
    out.append(f"Volumen mínimo de agua de la serie M: {PENDIENTE}, no lo he encontrado en sus manuales (era de {cat['volumen_min_referencia']}). Con todos los termostatos cerrados circulan "
               f"{_n(vo['siempre'], 0)} l por el bypass. Panasonic dice que esta unidad no necesita depósito de inercia: pedírselo por escrito, o dejar los baños siempre abiertos.")
    if c["retorno_acs"]:
        r = c["retorno_acs"]
        out.append("Retorno de ACS: el CTE DB-HS 4 lo pide con 15 m o más de tubo hasta un grifo, y hay " + " y ".join(f"{_n(d, 0)} m hasta {s}" for s, d in c["acs_lejos"])
                   + f" (supuesto en el centro de su mueble). Va por el pasillo hasta el último local, con la bomba BR1 a {_n(r['l_h'], 0)} l/h. El anillo pierde {_n(r['kWh_dia'])} kWh al día si no para nunca, "
                   "y ya cuentan al elegir la máquina; con el horario de la unidad interior, menos. Los ramales a cada local, desde sus tes, son de fontanería.")
        out.append(f"Con el ACS por el pasillo, el falso techo queda por debajo de {_n((c['ajustes']['alto_ac'] - 37.5) / 1000, 2)} m.")
    z = ext["zona_R290_mm"]
    out.append(f"La unidad exterior lleva R290: en {z['ancho'] / 1000:.1f} x {z['delante_detras'] / 1000:.1f} m a su alrededor no puede haber ventanas, puertas, desagües ni focos de ignición. ".replace(".", ",", 2)
               + "Los pasamuros van sellados.")
    if m["ref"].endswith("8"):
        out.append("La máquina es trifásica: hay que tener suministro trifásico en la vivienda.")
    out.append("Vaciado: por las llaves de llenado y vaciado de los colectores; la UNE 100155 pide DN 20, VERIFICAR la suya. Soportes del tubo: separación del fabricante, PENDIENTE; no están medidos.")
    for t in g.tramos:
        if t.l_h and not t.r_mbar_m:
            out.append(f"{t.codigo}: su caudal se sale de la tabla de pérdidas del tubo.")
    if cont:
        for t in g.tramos:
            if t.codigo[4] in "IR" and not t.corte and any(not tz.dentro(p[:2], cont) for p in t.pts[1:-1]):
                out.append(f"{t.codigo} se sale de la sala de la unidad interior: revisar por dónde pasa.")
    return out


# ------------------------------------------------------------------ tablas
CAB_TRAMOS = ("Tramo", "De", "A", "Tubo", "m", "l/h", "m/s", "mbar/m", "Accesorios mbar", "Total mbar", "Codos", "Aislante mm")
CAB_EQUIPOS = ("Código", "Qué es", "Modelo", "Referencia", "Pág.")
CAB_PUERTOS = iv.CAB_PUERTOS
CAB_CALCULO = ("Dato", "Valor")


def filas_tramos(g: Generador) -> List[tuple]:
    """Una fila por tramo."""
    ais = {}
    for p in g.de("aislante"):
        ais.setdefault(p.datos["Tramo"], []).append(f"{p.datos['Grueso_mm']:.0f}" + (" fuera" if p.codigo.endswith("e") else ""))
    out = []
    for t in g.tramos:
        q = bool(t.l_h)
        out.append((t.codigo, t.de, t.a, f"Ø{t.d}", _n(t.metros, 2), _n(t.l_h, 0) if q else "-", _n(t.v_ms, 2) if q else "-", _n(t.r_mbar_m, 2) if q else "-", _n(t.dp_local_mbar) if q else "-",
                    _n(t.dp_mbar) if q else "-", str(t.codos), " y ".join(ais.get(t.codigo, ["-"]))))
    return out


def filas_equipos(g: Generador) -> List[tuple]:
    """Las máquinas, la valvulería y lo que llevan dentro; sin tubos ni accesorios del tubo."""
    return [(p.codigo, p.nombre, str(p.datos.get("Modelo", "")), str(p.datos.get("Referencia", "—")), str(p.datos.get("Pagina", ""))) for p in g.piezas
            if p.clase not in ("tuberia", "codo", "te", "adaptador", "aislante")]


def filas_puertos(g: Generador) -> List[tuple]:
    """Todos los puertos, con su estado."""
    return [(q.codigo, q.nombre, q.sentido, q.red, q.medida or "-", q.estado) for p in g.piezas for q in p.puertos]


def filas_calculo(g: Generador) -> List[tuple]:
    """El resumen del cálculo."""
    c = g.calculo
    acs, ve, vo, m = c["acs"], c["vaso"], c["volumen"], c["maquina"]
    crit = c["por_colector"][c["critico"]]
    return [("Máquina", f"{m['ref']}, {_n(m['P_menos7_kW'], 0)} kW a {_n(c['t_exterior'], 0)} °C"), ("Calor que lleva el agua del suelo", f"{_n(c['q_agua_W'] / 1000)} kW ({_n(c['q_salas_W'] / 1000)} de las salas)"),
            ("Ida y retorno", f"{_n(c['t_ida'])} y {_n(c['t_retorno'])} °C"), ("Caudal", f"{_n(c['caudal_l_h'], 0)} l/h ({_n(c['caudal_l_h'] / 60)} l/min)"),
            ("ACS", f"{acs['dormitorios']} dormitorios, {_n(acs['personas'], 0)} personas, {_n(acs['l_dia'], 0)} l/día a 60 °C"), ("Calor del ACS", f"{_n(acs['kWh_dia'])} kWh/día, {_n(c['horas_acs'])} h de máquina" + (f", con {_n(acs['kWh_retorno'])} del retorno" if c["retorno_acs"] else "")),
            ("Depósito de ACS, UNE-EN 12831-3", f"{_veredicto(c['deposito'])}, sobre un mínimo de {_n(c['deposito']['minimo_kWh'], 1)}, con la sonda a {_n(c['deposito']['sonda'] * 100, 0)} % (HIPÓTESIS); recarga de {c['deposito']['recarga_min']} min"),
            ("Tubo de ACS, UNE 149201", f"{_n(c['tubo_acs']['l_s_instalado'], 2)} l/s instalados, {_n(c['tubo_acs']['l_s'], 2)} de cálculo; Ø{c['tubo_acs']['d']} a {_n(c['tubo_acs']['v_ms'], 2)} m/s; {_n(c['tubo_acs']['dp_kPa'], 0)} kPa hasta el final"),
            *([("Retorno de ACS", f"{_n(c['retorno_acs']['l_h'], 0)} l/h en Ø{c['retorno_acs']['d']}; la bomba, {_n(c['retorno_acs']['dp_kPa'])} kPa más su válvula de retención")] if c["retorno_acs"] else []),
            (f"Pérdida hasta {c['critico']}, el peor", f"{_n(crit[0] / 10)} kPa de red + {_n(crit[1] / 10)} de colector y circuito = {_n(c['dp_kPa'])} kPa"),
            ("Bomba de la máquina", f"{_n(c['disponible_kPa'], 0)} kPa disponibles" if c["disponible_kPa"] else "Fuera de su curva"),
            ("Agua de la instalación", f"{_n(vo['total'], 0)} l ({_n(vo['suelo'], 0)} suelo, {_n(vo['red'], 0)} red, {_n(vo['maquina'], 0)} máquina" + (f", {_n(vo['fancoils'], 0)} fancoils" if vo.get("fancoils") else "") + ")"),
            ("Vaso de expansión", f"{_n(ve['une_l'])} l por UNE 100155, {_n(ve['en_12828_l'])} por UNE-EN 12828, {_n(ve['fabricante_l'])} por Panasonic; trae {ve['trae_l']:.0f} y se añade uno de {ve['anadir_l']}"),
            ("Volumen siempre abierto", f"{_n(vo['siempre'], 0)} l; mínimo de la serie M: {PENDIENTE}")]
