# SPDX-License-Identifier: GPL-3.0-or-later
"""Los fancoils para refrescar en verano, pieza a pieza: código, puertos, medición y forma, con la misma bomba de calor del suelo radiante. Sin FreeCAD ni Qt.

Como ``generador`` para la red general, es la única fuente del plano, el DXF, la medición, el BC3, el IFC, la memoria y FreeCAD. :func:`con_fancoils` recibe los
datos de la bomba de calor, los colectores y la carga de frío de cada sala, y devuelve la bomba de calor (con sitio para la válvula de cambio) y los fancoils.

=========  ==================================  =========  ==========================================
CF1        circuito de agua fría               VF1        válvula que manda el agua al suelo o a los fancoils
FC1        fancoil                             ACF1       su actuador
FC1.I …    sus puertos: I, R, D, E y S         CF1.I03    tramo 3 de la ida (R: del retorno)
TF1        mando de pared de FC1               CDF1.01    codo · TEF1.01 te · ADF1.01 adaptador
WF1        cable de TF1 a FC1                  AIF1.I03   aislamiento de CF1.I03
DF1        desagüe de condensados de FC1       LFI1       llave de la ida de FC1 · LFR1 la del retorno
MF1        válvula de tres vías de FC1         PFI1       purgador de la ida de FC1 · PFR1 el del retorno
=========  ==================================  =========  ==========================================

La red va por el techo del pasillo, al lado de la del suelo, y cada fancoil en un tabique que arranca del pasillo; si puede ser, el de un baño o una cocina, para que el
desagüe baje por dentro sin bomba. Es una PROPUESTA; las medidas de :data:`DEFAULTS`, HIPÓTESIS editables.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from . import fancoil_calculo as fc
from . import generador as gn
from . import generador_calculo as gc
from . import suelo_inventario as iv
from . import suelo_medicion as med
from . import suelo_trazado as tz

E, S, AMB, PENDIENTE = gn.E, gn.S, gn.AMB, med.PENDIENTE
AGUA, CONDENSA, SENAL, ELEC = "Agua de climatización", "Condensados", gn.SENAL, gn.ELEC
CODIGO = "CF1"
_barra, _largo, _n = gn._barra, gn._largo, gn._n
#: mm, en los ejes de la unidad interior (x, a lo ancho del pasillo; z, sobre el suelo)
DEFAULTS = {"x_ida": 700.0, "x_retorno": 850.0, "z_red": 2310.0, "z_ramal": 2430.0, "y_ida": 180.0, "y_retorno": 300.0, "sube_ida": 140.0, "sube_retorno": 313.0,
            "z_fancoil": 2000.0, "al_pasillo": 400.0, "hondo": (42.0, 120.0), "z_puertos": (200.0, 120.0), "baja": 150.0, "llave": 80.0, "z_cable": 2478.0, "z_mando": 1650.0,
            "tabique": 100.0, "z_desague": (600.0, 500.0), "d_desague": 32.0, "pendiente": 0.02, "d_ramal": "25"}
TIPOS = ("pared",)
med.CRITERIOS.update({
    "fancoil": "unidades, con su válvula de tres vías incluida si el fabricante la trae montada", "valvula_fancoil": "unidades, una por cada fancoil que no la trae montada",
    "valvula_cambio": "unidades, con su actuador incluido", "mando": "unidades, uno por fancoil",
    "desague": "longitud del eje, del fancoil al punto de conexión con el saneamiento, sin sifón. Recorrido propuesto"})
med.CAPITULOS["SR3#"] = "Fancoils"
med.DEL_FANCOIL.update(("fancoil", "valvula_fancoil", "valvula_cambio", "mando", "desague"))
iv.UNIDAD["desague"] = "m"


@dataclass
class Fancoils:
    """Todo lo de los fancoils de una planta. Tiene lo que piden las funciones del inventario de un colector (codigo, piezas, zonas, materiales)."""
    codigo: str
    nombre: str
    planta: str
    piezas: List[iv.Pieza]
    tramos: List[gn.Tramo]
    calculo: dict
    catalogo: dict
    materiales: List[med.Material] = field(default_factory=list)
    avisos: List[str] = field(default_factory=list)
    zonas: list = field(default_factory=list)
    rollos: list = field(default_factory=list)
    memoria: list = field(default_factory=list)
    id: str = ""

    de = gn.Generador.de
    pieza = gn.Generador.pieza

    @property
    def pieza_de_rotulo(self) -> tuple:
        """Las que llevan su código escrito sobre la planta en FreeCAD."""
        return tuple(u["c"] for u in self.calculo["us"])


class _Obra(gn._Obra):
    """Las piezas, con el código de este circuito."""

    def pone(self, codigo, tipo, nombre, *a, zona="", **k):
        p = super().pone(codigo, tipo, nombre, *a, **k)
        p.colector, p.zona = CODIGO, zona
        return p

    def sigue(self, pre: str) -> str:
        self.n[pre] = self.n.get(pre, 0) + 1
        return f"{pre}1.{self.n[pre]:02d}"


@dataclass
class _Sitio:
    """Dónde va un fancoil, en los ejes de la unidad interior: ``y`` de la cara del tabique, hacia dónde mira (+1, -1 en y), a qué lado del pasillo está (s)."""
    zona: iv.Zona
    y: float
    mira: int
    s: int
    x0: float                                    # cara de la sala en la pared del pasillo
    hasta: float                                 # largo del tabique
    junto: str = ""                              # sala del otro lado
    desagua: str = ""                            # sala con desagüe al otro lado, o la suya


def _mira(q):
    return 1 if q > 0 else -1


def _sitios(z: iv.Zona, zonas, L, pasillo) -> List[_Sitio]:
    """Tabiques de una sala que arrancan de la pared del pasillo, a escuadra con él."""
    c = [L((*p, z.z))[:2] for p in z.contorno]
    xs, ys = [p[0] for p in pasillo], [p[1] for p in pasillo]
    cx = sum(p[0] for p in c) / len(c)
    s = 1 if cx > (min(xs) + max(xs)) / 2 else -1
    cara = max(xs) if s > 0 else min(xs)
    out = []
    for a, b in zip(c, c[1:] + c[:1]):
        if abs(a[1] - b[1]) > 1 or abs(a[0] - b[0]) < 300:
            continue
        x0 = min((a[0], b[0]), key=lambda x: abs(x - cara))
        if not 0 <= (x0 - cara) * s <= 400 or not min(ys) <= a[1] <= max(ys):     # no llega al pasillo
            continue
        m = (x0 + s * 800.0, a[1])
        mira = 1 if tz.dentro((m[0], m[1] + 50), c) else -1
        otra = next((o.sala for o in zonas if o.id != z.id and tz.dentro((m[0], m[1] - mira * 250), [L((*p, o.z))[:2] for p in o.contorno])), "")
        moj = [x for x in (otra, z.sala) if x.lower().startswith(gn.HUMEDOS)]
        out.append(_Sitio(z, a[1], mira, s, x0, abs(a[0] - b[0]), otra, moj[0] if moj else ""))
    return out


def _elige_sitio(ss: List[_Sitio], largo: float, a: dict, pared, L) -> Optional[_Sitio]:
    """El que ha señalado el técnico o, si no, uno en el que quepa: antes con desagüe; si no, mejor fuera de la pared de la
    unidad interior, por donde bajan sus cables y salen sus tubos; y, entre iguales, el más cercano a la máquina."""
    if pared is not None:
        y = L((*pared, 0.0))[1]
        return min(ss, key=lambda q: abs(q.y - y)) if ss else None
    caben = [q for q in ss if q.hasta >= a["al_pasillo"] + largo + a["baja"] + 50]
    return min(caben, key=lambda q: (not q.desagua, abs(q.y) < 300, q.y)) if caben else None


def tabiques(g: dict, vs: Sequence[iv.Inventario]) -> Dict[str, List[Tuple[str, tuple]]]:
    """Los tabiques de cada sala en los que se puede colgar un fancoil: sala → [(junto a qué sala está, un punto suyo)]. El punto es lo que pide ``pared``."""
    pi, si = tuple(g["pos_int"]), tuple(g["sentido_int"])

    def L(p):
        dx, dy = p[0] - pi[0], p[1] - pi[1]
        return (si[1] * dx - si[0] * dy, si[0] * dx + si[1] * dy, p[2] - pi[2])
    zonas = list({z.id: z for v in vs for z in v.zonas}.values())
    pasillo = [L((*p, pi[2]))[:2] for p in g["sala"]]
    return {z.sala: [("Junto a " + s.junto if s.junto else "El que no tiene sala detrás", tuple(tz.al_mundo((s.x0 + s.s * 800.0, s.y, 0.0), pi, si)[:2])) for s in _sitios(z, zonas, L, pasillo)] for z in zonas}


def con_fancoils(g: dict, vs: Sequence[iv.Inventario], f: dict) -> Tuple[gn.Generador, Fancoils]:
    """(bomba de calor, fancoils). ``g``: lo mismo que ``generador.generador``. ``f``: id, salas ([{sala, total_W, sensible_W, hora, modelo, pared}], los tres últimos si se
    saben: ``pared`` es un punto del tabique elegido), simultanea_W, fabricante, tipo y, si se quieren cambiar, las claves de :data:`DEFAULTS` y ``fancoil_calculo.DEFAULTS``."""
    a = {**fc.DEFAULTS, **DEFAULTS, **{k: v for k, v in f.items() if k in DEFAULTS or k in fc.DEFAULTS}}
    dg = {**g, "sube_ida": a["sube_ida"], "sube_retorno": a["sube_retorno"], **{k: a[k] for k in fc.DEFAULTS}}
    prueba = _fancoils(dg, gn.generador(dg, copy.deepcopy(list(vs))), vs, f, a)
    gen = gn.generador({**dg, "agua_fancoils_l": prueba.calculo["agua_l"]}, vs)
    return gen, _fancoils(dg, gen, vs, f, a)


def _fancoils(g: dict, gen: gn.Generador, vs, f: dict, a: dict) -> Fancoils:
    cat, red = fc.catalogos()[f.get("fabricante") or "Panasonic"], gc.redes()[g.get("fabricante_red") or "Uponor"]
    tipo = f.get("tipo") or "pared"
    if tipo not in TIPOS:
        raise tz.Duda(f"Los fancoils de tipo «{tipo}» todavía no se saben dibujar. Por ahora, solo de: {', '.join(TIPOS)}.")
    if not f.get("salas"):
        raise tz.Duda("Falta la carga de refrigeración de las salas: de ella salen el modelo y el caudal de cada fancoil.")
    marca, mred = cat["fabricante"], red["fabricante"]
    pi, si, z0 = tuple(g["pos_int"]), tuple(g["sentido_int"]), g["pos_int"][2]
    ob = _Obra(red, cat, f["id"])

    def W(p):
        return tz.al_mundo(p, pi, si)

    def L(p):
        dx, dy = p[0] - pi[0], p[1] - pi[1]
        return (si[1] * dx - si[0] * dy, si[0] * dx + si[1] * dy, p[2] - z0)
    zonas = list({z.id: z for v in vs for z in v.zonas}.values())
    ter = {t.zona: t for v in vs for t in v.de(iv.TERMOSTATO)}
    pasillo = [L((*p, z0))[:2] for p in g["sala"]]

    # ---------------------------------------------------------------- salas, modelos y sitios
    us, fallan = [], []
    for c in f["salas"]:
        z = next((z for z in zonas if z.sala.strip().lower() == c["sala"].strip().lower()), None)
        if z is None:
            fallan.append(f"{c['sala']}: no encuentro esa sala en el plano.")
            continue
        q = fc.CargaFrio(z.sala, float(c["total_W"]), float(c["sensible_W"]) if c.get("sensible_W") else None, c.get("hora") or "")
        m, v = fc.elige(cat, q, tipo, c.get("modelo") or "", a)
        ss = _sitios(z, zonas, L, pasillo)
        st = _elige_sitio(ss, m["medidas_mm"][0], a, c.get("pared"), L)
        if st is None:
            fallan.append(f"{z.sala}: " + (f"no cabe un {m['modelo']} en los tabiques que dan al pasillo" if ss else "no tiene ningún tabique que llegue al pasillo de la unidad interior, y es lo que sé trazar por ahora") + ".")
            continue
        us.append({"q": q, "m": m, "v": v, "st": st, "z": z})
    if fallan:
        raise tz.Duda("No puedo colocar todos los fancoils. " + " ".join(fallan))
    us.sort(key=lambda u: (-u["st"].s, -u["st"].y))           # numerados por orden de sala, no por el tubo
    for i, u in enumerate(us, 1):
        m, st = u["m"], u["st"]
        u["n"], u["c"] = i, f"FC{i}"
        u["l_h"], u["dp_kPa"] = m["l_h"][1], m["dp_kPa"][1]
        u["total_W"], u["sensible_W"] = fc.capacidad(m, 1.0, a)
        der = -st.mira * st.s < 0                        # mirándolo de frente, ¿el pasillo queda a la derecha?
        lado = "derecha" if der else "izquierda"
        u["junto"] = lado in m["ref"]                    # conexiones hacia el pasillo; si no las hay de ese lado, los tubos siguen hasta el otro
        u["lado"] = lado if u["junto"] else ("izquierda" if der else "derecha")
        x_a = st.x0 + st.s * a["al_pasillo"]
        x_b = x_a + st.s * m["medidas_mm"][0]
        u["xs"], u["x_con"], u["k"] = (x_a, x_b), x_a if u["junto"] else x_b, -st.s if u["junto"] else st.s
        h0, h1 = a["hondo"] if st.s * st.mira < 0 else a["hondo"][::-1]          # que la ida y el retorno del último no se crucen
        u["yi"], u["yr"] = st.y + st.mira * h0, st.y + st.mira * h1
    # ---------------------------------------------------------------- red
    p_vc1, p_vc2 = (L(next(q.pos for q in gen.pieza(c).puertos if q.codigo == c + "." + k)) for c, k in (("VC1", "B"), ("VC2", "A")))
    v_f = (p_vc1[0], p_vc1[1], p_vc1[2] + a["sube_ida"] / 2)
    t_r = (p_vc2[0], p_vc2[1], p_vc2[2] + a["sube_retorno"] - 45)
    q_t = sum(u["l_h"] for u in us)
    t_i = a["t_ida_frio"]
    salto = sum(u["total_W"] for u in us) / 1.163 / q_t
    t_m = t_i + salto / 2
    tramos: List[gn.Tramo] = []
    tes: Dict[str, tuple] = {}

    def tramo(k, de, a_, d, l_h, pts, sirve):
        t = gn.Tramo(f"{CODIGO}.{k}", de, a_, d, l_h, [tuple(q) for q in tz.limpia(pts)], AGUA, circula=", ".join(u["c"] for u in sorted(sirve, key=lambda u: u["n"])))
        tramos.append(t)
        return t
    zc, zr = a["z_ramal"], a["z_red"]
    for sen, x, y_k, ini in (("I", a["x_ida"], "yi", [v_f, (v_f[0], a["y_ida"], v_f[2]), (a["x_ida"], a["y_ida"], v_f[2]), (a["x_ida"], a["y_ida"], zr)]),
                             ("R", a["x_retorno"], "yr", [t_r, (t_r[0], a["y_retorno"], t_r[2]), (a["x_retorno"], a["y_retorno"], t_r[2]), (a["x_retorno"], a["y_retorno"], zr)])):
        orden = sorted(us, key=lambda u, y_k=y_k: u[y_k])
        n, de, queda, ramales, base = 1, "VF1.C" if sen == "I" else "TEF1.00.C", list(orden), [], 0 if sen == "I" else 50

        def pon(k, x1, x2, d, q, pts, sirve, sen=sen):
            """Un tramo, siempre en el sentido del agua."""
            return tramo(f"{sen}{k:02d}", x1, x2, d, q, pts, sirve) if sen == "I" else tramo(f"{sen}{k:02d}", x2, x1, d, q, pts[::-1], sirve)

        def ramal(u, k, a_mano, pre, sen=sen, y_k=y_k):
            """Del pasillo al fancoil, por el techo."""
            j = 0 if sen == "I" else 1
            y, zp, x_c, k_ = u[y_k], a["z_fancoil"] + a["z_puertos"][j], u["x_con"], u["k"]
            x_b = x_c + k_ * a["baja"]
            pts = pre + [(x_b, y, zc), (x_b, y, zp), (x_c + k_ * a["llave"], y, zp)]
            u["p" + sen] = (x_c, y, zp)
            return pon(k, a_mano, f"LF{sen}{u['n']}." + ("A" if sen == "I" else "B"), a["d_ramal"], u["l_h"], pts, [u])
        for u in orden[:-1]:
            q = sum(w["l_h"] for w in queda)
            d = gc.diametro(red, q, t_m, a)
            q2 = q - u["l_h"]
            ult = len(queda) == 2
            d_s = a["d_ramal"] if ult else gc.diametro(red, q2, t_m, a)
            te, p = f"TEF1.{base + len(ramales) + 1:02d}", (x, u[y_k], zr)
            tes[te] = (d, a["d_ramal"], d_s, p, q, u["l_h"], sen)
            pon(n, de, te + ".A", d, q, ini + [p], queda)
            ramales.append((te, u))
            n, de, ini, queda = n + 1, te + ".B", [p], queda[1:]
        u = queda[0]                                     # el último sube al techo en cuanto sale de la te, para pasar por encima de la red del suelo
        y1 = ini[-1][1] + (200.0 if ramales else 0.0)
        ramal(u, n, de, ini + [(x, y1, zr), (x, y1, zc), (x, u[y_k], zc)])
        for te, u in ramales:
            n += 1
            p = tes[te][3]
            ramal(u, n, te + ".C", [p, (x, p[1], zc)])
    # ---------------------------------------------------------------- piezas
    sal = g.get("nombre_sala", "")
    pas = next((z.codigo for z in zonas if z.sala == sal), "")
    prop = {"Situacion": "PROPUESTA: a confirmar en obra"}
    simul = float(f.get("simultanea_W") or sum(u["q"].total_W for u in us))
    for u in us:
        st, m, c, n, q, zn, sl = u["st"], u["m"], u["c"], u["n"], u["q"], u["z"].codigo, u["z"].sala
        x0, x1 = sorted(u["xs"])
        f_, h_ = m["medidas_mm"][1:]
        za = a["z_fancoil"]
        caja = [W((x, st.y + st.mira * y, 0))[:2] for x, y in ((x0, 0), (x1, 0), (x1, f_), (x0, f_))]
        x_d, x_m = u["x_con"] - u["k"] * 60, (x0 + x1) / 2
        agua = fc.condensado_l_h(u["total_W"], u["sensible_W"])
        v = u["v"]
        cable_x = u["xs"][0] + st.s * 200
        ref = m["ref"][u["lado"]]
        trae = u["lado"] == "derecha"
        ob.pone(c, "fancoil|" + ref, f"Fancoil de pared {m['modelo']}", 1, {
            "Fabricante": marca, "Modelo": f"{m['modelo']}, de pared, conexiones a la {u['lado']}", "Referencia": ref, "Pagina": str(m["pagina"]),
            "Carga_total_W": round(q.total_W, 1), "Carga_sensible_W": round(q.sensible_W, 1) if q.sensible_W else PENDIENTE, "Hora_de_la_carga": q.hora or PENDIENTE,
            "Potencia_total_W": round(u["total_W"], 1), "Potencia_sensible_W": round(u["sensible_W"], 1), "Velocidad_de_calculo": "Media",
            "Velocidad_necesaria": _velocidad(v), "Caudal_l_h": u["l_h"], "DP_bateria_kPa": u["dp_kPa"], "Temp_ida_C": t_i, "Temp_retorno_C": round(t_i + u["total_W"] / 1.163 / u["l_h"], 1),
            "Temp_interior_C": a["t_sala"], "Caudal_aire_m3h": m["m3_h"][1], "Presion_sonora_dBA": m["presion_sonora_dBA"][1], "Consumo_W": m["consumo_W"][1],
            "Condensado_l_h": round(agua, 2), "Peso_kg": m["peso_kg"], "Medidas_mm": " x ".join(f"{x:g}" for x in m["medidas_mm"]), "Lleva_dentro": f"MF{n}" if trae else "Nada", **prop},
                [("I", "Ida de agua fría", E, AGUA, cat["conexion"], W(u["pI"]), ""), ("R", "Retorno de agua fría", S, AGUA, cat["conexion"], W(u["pR"]), ""),
                 ("D", "Desagüe de la bandeja", S, CONDENSA, PENDIENTE, W((x_d, st.y, za + 30)), ""), ("E", "Alimentación eléctrica a 230 V", E, ELEC, "", W((x_m, st.y, za + 100)), "Por conectar: cuadro eléctrico"),
                 ("S", "Mando de pared", AMB, SENAL, "", W((cable_x, st.y + st.mira * 60, za + h_)), "")],
                [("prisma", caja, z0 + za, h_, "blanco"), ("prisma", [W((x, st.y + st.mira * y, 0))[:2] for x, y in ((x0 + 60, f_), (x1 - 60, f_), (x1 - 60, f_ + 4), (x0 + 60, f_ + 4))], z0 + za + 20, 50.0, "negro")],
                sala=sl, zona=zn, planta=caja, rel={"circuito": CODIGO})
        y_v = u["yi"]
        ob.pone(f"MF{n}", "valvula_fancoil|" + m["valvula"], f"Válvula de tres vías de {c}, con motor", 0 if trae else 1,
                {"Fabricante": marca, "Modelo": "Incluido en " + c if trae else f"Kit de válvula de tres vías con motor para {m['modelo']}", "Referencia": "—" if trae else m["valvula"],
                 "Pagina": str(m["pagina"]), "Caudal_l_h": u["l_h"], "DP_kPa": PENDIENTE, "Fancoil": c}, solidos=[_barra(W((u["x_con"] - u["k"] * 40, y_v, za + 200)), W((u["x_con"] - u["k"] * 100, y_v, za + 200)), 18, "laton")],
                en=c if trae else "", sala=sl, zona=zn)
        for sen, que in (("I", "ida"), ("R", "retorno")):
            p = u["p" + sen]
            o = (p[0] + u["k"] * a["llave"], p[1], p[2])
            pa, pb = (o, p) if sen == "I" else (p, o)
            ob.pone(f"LF{sen}{n}", "llave|3/4", f"Llave de corte de {c}, {que}", 1, {**ob.fab(None, "", 'Llave de esfera de 3/4"'), "Caudal_l_h": u["l_h"], "Fancoil": c},
                    [("A", "Entrada", E, AGUA, '3/4"', W(pa), ""), ("B", "Salida", S, AGUA, '3/4"', W(pb), "")], [_barra(W(pa), W(pb), 18, "laton")], sala=sl, zona=zn)
            alto = (p[0] + u["k"] * a["baja"], p[1], zc)
            cod_t = next(t.codigo for t in tramos if t.a == f"LFI{n}.A" or t.de == f"LFR{n}.B") if sen == "I" else next(t.codigo for t in tramos if t.de == f"LFR{n}.B")
            ob.pone(f"PF{sen}{n}", "purgador", f"Purgador manual de {cod_t}", 1, {**ob.fab(None, "", "Purgador manual DN 15, con su toma"), "Nota": "punto alto del ramal", "Tramo": cod_t},
                    solidos=[_barra(W(alto), W((alto[0], alto[1], alto[2] + 55)), 10, "laton")], sala=sl, zona=zn, rel={"tramo": cod_t})
        # condensados: por dentro del tabique hasta la altura de un sifón
        propia = st.desagua == sl
        zd = a["z_desague"][0 if propia else 1]
        yd = [st.y - st.mira * 30.0, st.y + st.mira * 20.0 if propia else st.y - st.mira * (a["tabique"] + 20.0)]
        pd = [(x_d, st.y, za + 30), (x_d, yd[0], za + 30), (x_d, yd[0], zd)] + ([(x_d, yd[1], zd)] if st.desagua else [])
        largo = round(_largo(pd) / 1000, 2)
        d_d = a["d_desague"]
        ob.pone(f"DF{n}", f"desague|{d_d:g}", f"Desagüe de condensados de {c}", largo, {
            **ob.fab(None, "", f"Tubo de desagüe de {d_d:g} mm"), "Longitud_m": largo, "Seccion": f"Ø{d_d:g}", "Condensado_l_h": round(agua, 2), "Pendiente_minima_pct": a["pendiente"] * 100,
            "Vierte_en": st.desagua or PENDIENTE, "Nota": "diámetro y pendiente, HIPÓTESIS", "Recorrido": "PROPUESTA, por dentro del tabique", "Desde": c + ".D"},
                [("A", "Bandeja del fancoil", E, CONDENSA, f"Ø{d_d:g}", W(pd[0]), ""),
                 ("B", "Al saneamiento, con sifón", S, CONDENSA, f"Ø{d_d:g}", W(pd[-1]), f"Por conectar: sifón de {st.desagua}" if st.desagua else "Por conectar: no hay desagüe al lado. A fachada, con una bomba de condensados o a un sifón nuevo")],
                [("tubo", tz.curvado([W(p) for p in pd], 20.0, d_d / 2), d_d / 2, "verde")], sala=sl, zona=zn, eje=[W(p) for p in pd], color="verde")
        ob.une(c + ".D", f"DF{n}.A")
        # mando y cable
        t = ter.get(zn)
        pos = t.geo["pos"] if t else W((st.x0, st.y + st.mira * (f_ + 400), 0))
        sen_t = t.geo["sentido"] if t else tuple(round(x, 6) for x in (W((st.s, 0, 0))[i] - W((0, 0, 0))[i] for i in (0, 1)))
        pm = (pos[0], pos[1], z0 + a["z_mando"])
        lm = L(pm)
        w_ = (sen_t[1], -sen_t[0])
        ob.pone(f"TF{n}", "mando", f"Mando de {c}", 1, {"Fabricante": marca, "Modelo": cat["mando"]["nombre"], "Referencia": cat["mando"]["ref"], "Pagina": str(cat["mando"]["pagina"]), "Conexion": "Cable",
                                                         "Temp_interior_C": a["t_sala"], "Altura_mm": a["z_mando"], "Fancoil": c, **prop},
                [("A", "Cable al fancoil", AMB, SENAL, "", pm, "")],
                [("prisma", [(pm[0] + w_[0] * i + sen_t[0] * j, pm[1] + w_[1] * i + sen_t[1] * j) for i, j in ((-43, 0), (43, 0), (43, 20), (-43, 20))], pm[2] - 43, 86.0, "blanco")], sala=sl, zona=zn, planta=[pm[:2]])
        xs_ = lm[0] + st.s * 12
        pw = [pm, W((xs_, lm[1], a["z_mando"])), W((xs_, lm[1], a["z_cable"])), W((xs_, st.y + st.mira * 60, a["z_cable"])), W((cable_x, st.y + st.mira * 60, a["z_cable"])), W((cable_x, st.y + st.mira * 60, za + h_))]
        pw = [tuple(p) for p in tz.limpia(pw)]
        mw = round(_largo(pw) / 1000, 2)
        ob.pone(f"WF{n}", "cable|mando", f"Cable de TF{n} a {c}", mw, {**ob.fab(None, "", "Cable del mando del fancoil"), "Nota": "tipo y sección, del manual del mando", "Longitud_m": mw, "Desde": f"TF{n}.A", "Hasta": c + ".S", "Recorrido": "PROPUESTA"},
                [("A", f"Extremo de TF{n}", E, SENAL, "", pw[0], ""), ("B", "Extremo de " + c, S, SENAL, "", pw[-1], "")], [_barra(p, r, 4, "verde") for p, r in zip(pw, pw[1:])], sala=sl, zona=zn, eje=pw, color="verde")
        ob.une(f"TF{n}.A", f"WF{n}.A")
        ob.une(f"WF{n}.B", c + ".S")
    # válvula de cambio y te del retorno
    m14 = 'R 1 1/4"'
    arriba = (p_vc1[0], p_vc1[1], p_vc1[2] + a["sube_ida"])
    ob.pone("VF1", "valvula_cambio", "Válvula de cambio: suelo en invierno, fancoils en verano", 1, {
        **ob.fab(None, "", "Válvula de tres vías motorizada de 1 1/4\", todo o nada, para calor y frío"), "Caudal_l_h": round(q_t, 1), "DP_kPa": PENDIENTE, "Posicion_invierno": "A hacia B: suelo radiante", "Posicion_verano": "A hacia C: fancoils",
        "Nota": "antes de la primera te, para que el agua fría no llegue al suelo; la orden de la serie M, por confirmar con el fabricante", "Lleva_dentro": "ACF1"},
            [("A", "De la unidad interior", E, AGUA, m14, W(p_vc1), ""), ("B", "Al suelo radiante", S, AGUA, m14, W(arriba), ""), ("C", "A los fancoils", S, AGUA, m14, W(v_f), ""),
             ("S", "Orden de cambio", E, SENAL, "", W((v_f[0], v_f[1] - 50, v_f[2])), "Por conectar: salida de la bomba de calor para cerrar el suelo en frío (serie M, PENDIENTE)")],
            [_barra(W(p_vc1), W(arriba), 24, "laton"), _barra(W(v_f), W((v_f[0], v_f[1] + 50, v_f[2])), 24, "laton")], sala=sal, zona=pas, planta=[W(v_f)[:2]])
    ob.pone("ACF1", "actuador", "Actuador de la válvula de cambio", 0, {"Modelo": "Incluido en VF1", "Valvula": "VF1"}, solidos=[_barra(W((v_f[0] - 25, v_f[1], v_f[2])), W((v_f[0] - 65, v_f[1], v_f[2])), 30, "negro")],
            en="VF1", sala=sal, zona=pas)
    dm = next(t.d for t in gen.tramos if t.a == "TEF1.00.A")
    primero = {s_: next(t for t in tramos if x_ in (t.de, t.a)) for s_, x_ in (("I", "VF1.C"), ("R", "TEF1.00.C"))}
    tes["TEF1.00"] = (dm, primero["R"].d, dm, t_r, q_t, q_t, "G")
    for te, (d, d2, d3, p, _, _, sen) in tes.items():
        clave = f"{d}-{d2}-{d3}"
        der = (0, 1, 0) if sen == "G" else (0, 0, 1)
        eje = (0, 0, -1) if sen == "G" else (0, 1, 0)
        r = red["tubos"][d]["d_ext"] / 2 + 5
        pa, pb, pc = (tuple(x + k * e for x, e in zip(p, v_)) for v_, k in ((eje, -45), (eje, 45), (der, 45)))
        # el sentido del agua, no el del código: en el retorno, la te recoge
        sa, sb, sc = {"I": (E, S, S), "R": (S, E, E), "G": (E, S, E)}[sen]
        ob.pone(te, "te|" + clave, f"Te {clave}" + (" del retorno de los fancoils" if sen == "G" else ""), 1, ob.fab(red["tes"].get(clave), mred, f"Te reducida {clave}"),
                [("A", "Hacia la máquina" if sen != "G" else "Retorno del suelo", sa, AGUA, f"Ø{d}", W(p), ""), ("B", "Paso recto" if sen != "G" else "A la unidad interior", sb, AGUA, f"Ø{d3}", W(p), ""),
                 ("C", "Derivación", sc, AGUA, f"Ø{d2}", W(p), "")],
                [_barra(W(pa), W(pb), r, "negro"), _barra(W(p), W(pc), red["tubos"][d2]["d_ext"] / 2 + 5, "negro")], sala=sal, zona=pas, planta=[W(p)[:2]])
    aisla = {}
    for t in tramos:
        _pon_tramo(ob, t, W, red, tes, us, t_i if t.codigo[4] == "I" else t_i + salto, a, aisla, sal, pas)
    # ---------------------------------------------------------------- uniones
    for t in tramos:
        for otro, mio in ((t.de, t.codigo + ".A"), (t.a, t.codigo + ".B")):
            ob.une(otro, mio)
    for u in us:
        ob.une(f"LFI{u['n']}.B", u["c"] + ".I")
        ob.une(u["c"] + ".R", f"LFR{u['n']}.A")
    de_gen = {q.codigo: q for p in gen.piezas for q in p.puertos}
    for suyo, mio in (("VC1.B", "VF1.A"), (next(t.codigo for t in gen.tramos if t.de == "VF1.B") + ".A", "VF1.B"), (next(t.codigo for t in gen.tramos if t.a == "TEF1.00.A") + ".B", "TEF1.00.A"), ("VC2.A", "TEF1.00.B")):
        de_gen[suyo].conecta, de_gen[suyo].nota, ob.puertos[mio].conecta = mio, "", suyo
    # ---------------------------------------------------------------- resultado
    comun = [t for t in gen.tramos if t.codigo in ("TG1.I01", "TG1.R01")]
    dp_comun = sum((gc.mbar_m(red["tubos"][t.d], q_t, t_m, red.get("factor_60C", 1.0)) or 0.0) * t.metros
                   + gc.perdida_local((red["tubos"][t.d].get("zeta") or {}).get("codo", 0) * t.codos, red["tubos"][t.d], q_t, t_m) for t in comun)
    caminos = {u["c"]: sum(t.dp_mbar for t in tramos if u["c"] in t.circula.split(", ")) + u["dp_kPa"] * 10 for u in us}
    crit = max(caminos, key=caminos.get)
    litros = {t.codigo: _largo(t.pts) / 1000 * gc.litros_m(red["tubos"][t.d]) for t in tramos}
    agua = sum(litros.values())
    ref = gen.calculo["maquina"]["ref"]
    c = {"us": us, "caudal_l_h": q_t, "t_ida": t_i, "t_retorno": t_i + salto, "salto": salto, "caminos": caminos, "critico": crit, "dp_comun_mbar": dp_comun, "dp_kPa": (caminos[crit] + dp_comun) / 10,
         "disponible_kPa": gc.altura_bomba(gc.generadores()[g.get("fabricante") or "Panasonic"], q_t), "agua_l": agua, "circula_l": agua + gen.calculo["volumen"]["red_maquina"], "suma_W": sum(u["q"].total_W for u in us),
         "simultanea_W": simul, "simultanea_dicha": bool(f.get("simultanea_W")), "maquina": ref, "frio": fc.frio_maquina(cat, ref, simul), "aislante": aisla, "ajustes": a,
         "aislante_fuera": fc.aislante_frio(red["tubos"][comun[0].d]["d_ext"], True, a) if comun else None, "fuente_cargas": f.get("fuente_cargas") or PENDIENTE, "volumen_referencia": gc.generadores()[g.get("fabricante") or "Panasonic"].get("volumen_min_referencia"),
         "disipa_W": [u["total_W"] for u in us]}
    out = Fancoils(CODIGO, "Fancoils para refrescar", gen.planta, ob.piezas, tramos, c, {"fuente": f"{cat['fuente']} {red['fuente']}", "marca": marca, "condiciones": cat["condiciones"]}, id=f["id"])
    out.materiales = gn.materiales(out, red, {**gn.DEFAULTS, **a})
    out.avisos = _avisos(out, gen)
    from .fancoil_memoria import memoria
    out.memoria = memoria(out, gen)
    return out


def _velocidad(v: Optional[float]) -> str:
    """En palabras, la velocidad que hace falta el día peor."""
    if v is None:
        return "No llega ni a la máxima"
    if v <= 1.0:
        return "Media o menos"
    return f"Media más un {math.ceil((v - 1) * 100 - 1e-6)} % de lo que va hasta la máxima"


def _pon_tramo(ob, t, W, red, tes, us, temp, a, aisla, sal, pas) -> None:
    """Un tramo de tubo con su cálculo, sus codos, sus adaptadores y su aislamiento."""
    c, mred = red["tubos"][t.d], red["fabricante"]
    pts = [W(q) for q in t.pts]
    giros = range(1, len(pts) - 1)
    z_, sen = c.get("zeta") or {}, t.codigo[4]
    t.codos, t.metros, t.v_ms = len(giros), round(_largo(pts) / 1000, 2), gc.velocidad(c, t.l_h)
    t.r_mbar_m = gc.mbar_m(c, t.l_h, temp, red.get("factor_60C", 1.0)) or 0.0
    loc = gc.perdida_local(z_.get("codo", 0) * len(giros), c, t.l_h, temp)
    for otro in (t.de, t.a):
        cod_ = otro.rsplit(".", 1)[0]
        te = tes.get(cod_)
        if te is None:
            loc += gc.perdida_local(z_.get("adaptador", 0), c, t.l_h, temp)
        elif not otro.endswith(".A") or te[6] == "G":    # la te cuenta una vez, en el tramo del lado de los fancoils, con la velocidad de ese tramo
            loc += gc.perdida_local(z_.get("derivacion" if otro.endswith(".C") else "paso", 0), c, t.l_h, temp)
    t.dp_local_mbar, t.dp_mbar = loc, t.r_mbar_m * t.metros + loc
    u = next((u for u in us if t.circula == u["c"]), None)
    es_ramal = u is not None
    sl, zn = (u["z"].sala, u["z"].codigo) if es_ramal else (sal, pas)
    color = "azul_claro" if sen == "I" else "azul"
    eje = tz.curvado(pts, 1.6 * c["d_ext"], c["d_ext"] / 2)
    ob.pone(t.codigo, "tuberia|" + t.d, f"{'Ida' if sen == 'I' else 'Retorno'} de agua fría, {t.de.rsplit('.', 1)[0]} a {t.a.rsplit('.', 1)[0]}", t.metros,
            {**ob.fab(c, mred, ""), "Seccion": f"Ø{c['d_ext']:g} x {c['espesor']:g}".replace(".", ","), "Longitud_m": t.metros, "Codos": t.codos, "Caudal_l_h": round(t.l_h, 1), "Velocidad_ms": round(t.v_ms, 3),
             "DP_por_metro_mbar": round(t.r_mbar_m, 2), "DP_accesorios_kPa": round(loc / 10, 3), "DP_tramo_kPa": round(t.dp_mbar / 10, 3), "Temp_agua_C": round(temp, 1), "Da_servicio_a": t.circula,
             "Desde": t.de, "Hasta": t.a, "Recorrido": "PROPUESTA"},
            [("A", "Entrada del tramo", E, AGUA, f"Ø{t.d}", pts[0], ""), ("B", "Salida del tramo", S, AGUA, f"Ø{t.d}", pts[-1], "")], [("tubo", eje, c["d_ext"] / 2, color)], sala=sl, zona=zn, eje=pts, color=color,
            rel={"circuito": CODIGO})
    for i in giros:
        arco = [x for x in eje if x.radio and math.dist(x.medio, pts[i]) < 3 * c["d_ext"]][:1] or [tz.Tramo(gn._hacia(pts[i], pts[i - 1], 20), gn._hacia(pts[i], pts[i + 1], 20))]
        ob.pone(ob.sigue("CDF"), "codo|" + t.d, f"Codo de {t.codigo}", 1, {**ob.fab(red["codos"].get(t.d), mred, f"Codo de {t.d} mm a 90°"), "Tramo": t.codigo, "Caudal_l_h": round(t.l_h, 1),
                                                                         "DP_kPa": round(gc.perdida_local(z_.get("codo", 0), c, t.l_h, temp) / 10, 3)}, solidos=[("tubo", arco, c["d_ext"] / 2 + 5, "negro")], sala=sl, zona=zn, rel={"tramo": t.codigo})
    for otro, p, sig in ((t.de, pts[0], pts[1]), (t.a, pts[-1], pts[-2])):
        fin = otro.rsplit(".", 1)[0]
        if fin in tes:
            continue
        clave = t.d + ("-R1 1/4 macho" if fin == "VF1" else "-R3/4 macho")
        ob.pone(ob.sigue("ADF"), "adaptador|" + clave, f"Adaptador de {t.codigo} a {fin}", 1, {**ob.fab(red["adaptadores"].get(clave), mred, f"Adaptador de {clave.replace('-', ' mm a ', 1)}"), "Tramo": t.codigo},
                solidos=[_barra(p, gn._hacia(p, sig, min(45.0, 0.45 * math.dist(p, sig))), c["d_ext"] / 2 + 6, "laton")], sala=sl, zona=zn, rel={"tramo": t.codigo})
    x = aisla.setdefault(t.d, fc.aislante_frio(c["d_ext"], False, a))
    e_ = x["pone_mm"]
    ob.pone("AIF1." + t.codigo.split(".")[1], f"aislante|{t.d}-{e_:.0f}-frio", f"Aislamiento de {t.codigo}", t.metros,
            {**ob.fab(None, "", f"Coquilla de célula cerrada para tubo de {t.d} mm, {e_:.0f} mm de grueso, con las juntas pegadas"), "Grueso_mm": e_, "Minimo_RITE_mm": x["rite_mm"], "Minimo_sin_condensar_mm": x["condensa_mm"],
             "Manda": x["manda"], "Conductividad_W_mK": a["lambda_aislante"], "Acabado": "Mate, no aluminio brillante", "Tramo": t.codigo, "Norma": "RITE, IT 1.2.4.2.1, y UNE-EN ISO 12241"},
            solidos=[("tubo", tz.curvado(pts, 1.6 * c["d_ext"] + e_, c["d_ext"] / 2 + e_), c["d_ext"] / 2 + e_, "aislante")], sala=sl, zona=zn, rel={"tramo": t.codigo})


def _avisos(x: Fancoils, gen) -> List[str]:
    """Lo que tiene que saber quien proyecta."""
    c, a = x.calculo, x.calculo["ajustes"]
    out = ["Los fancoils son solo para refrescar: en invierno calienta el suelo. Su situación y el recorrido de sus tubos son una PROPUESTA, por el techo del pasillo y pegados al techo de cada sala (HIPÓTESIS: 2,50 m de alto)."]
    fr = c["frio"]
    pide = f"{_n(c['simultanea_W'] / 1000)} kW de frío " + ("a la vez" if c["simultanea_dicha"] else "sumando las puntas de todas las salas, aunque no coincidan (falta la carga simultánea)")
    if not fr:
        out.append(f"Las salas piden {pide}. La potencia en frío de {c['maquina']} está {PENDIENTE}: no está en el catálogo de RedAgua.")
    elif not fr["modo"]:
        out.append(f"{c['maquina']} NO LLEGA: las salas piden {pide} y da {_n(fr['confort_kW'])} en su modo más potente.")
    else:
        out.append(f"{c['maquina']} llega en modo {fr['modo']}: las salas piden {pide} y da {_n(fr['kW'])}, con 35 °C fuera y agua a 7 °C. {fr['nota'][0].upper() + fr['nota'][1:]}.")
    for u in c["us"]:
        q = u["q"]
        if u["v"] is None:
            out.append(f"{u['c']} ({q.sala}): el {u['m']['modelo']} no llega ni a la velocidad máxima. Hacen falta dos o uno mayor.")
        elif u["v"] > 1:
            out.append(f"{u['c']} ({q.sala}): el día peor tiene que pasar de la velocidad media, con algo más de ruido.")
        if q.sensible_W is None:
            out.append(f"{u['c']} ({q.sala}): falta su carga sensible. Está elegido solo por la total, que no basta para saber si llega.")
        if not u["junto"]:
            out.append(f"{u['c']} ({q.sala}): el {u['m']['modelo']} no se fabrica con las conexiones hacia el pasillo; sus tubos siguen por encima hasta el otro lado.")
        if not u["st"].desagua:
            out.append(f"{u['c']} ({q.sala}): no tiene un desagüe al lado. Hay que decidir si va a fachada, con una bomba de condensados o a un sifón nuevo.")
    out.append(f"La potencia de catálogo ({x.catalogo['condiciones'].split(';')[0]}) está rebajada un {(1 - a['factor_aire']) * 100:.0f} % porque la sala estará a {_n(a['t_sala'], 0)} °C. Es una HIPÓTESIS: confirmarla con el programa del fabricante.")
    if c["disponible_kPa"] is None:
        out.append(f"El caudal ({_n(c['caudal_l_h'], 0)} l/h) se sale de la curva de la bomba de la máquina.")
    elif c["dp_kPa"] > c["disponible_kPa"]:
        out.append(f"La bomba de la máquina no puede: hacen falta {_n(c['dp_kPa'])} kPa y da {_n(c['disponible_kPa'])}.")
    out.append(f"Pérdida de carga: faltan las válvulas de tres vías (VF1 y las de los fancoils) y las llaves, {PENDIENTE} del fabricante. Quedan {_n((c['disponible_kPa'] or 0) - c['dp_kPa'], 0)} kPa de margen para ellas.")
    out.append(f"En verano circulan {_n(c['circula_l'], 0)} l, sin contar lo de dentro de los fancoils. El mínimo de la serie M está {PENDIENTE} (era de {c['volumen_referencia']}): puede hacer falta un depósito de inercia.")
    out.append("Mientras la máquina calienta el agua sanitaria no refresca: programarlo de noche o a primera hora. En cada sala hay dos mandos, el del suelo y el del fancoil.")
    out.append("El aislamiento va continuo y con las juntas pegadas, también en válvulas, tes y soportes: por una junta abierta condensa aunque el espesor sea el bueno. Las conexiones de la unidad interior están muy juntas y allí no caben dos coquillas enteras: envolverlas con una plancha. No están medidas las piezas de aislar válvulas.")
    faltan = sorted({p.datos["Modelo"] for p in x.piezas if p.clase == "te" and p.datos["Referencia"] == PENDIENTE})
    if faltan:
        out.append(f"{', '.join(faltan)}: sin referencia en el catálogo de RedAgua. Si no existe, una te mayor con su reducción.")
    return out


# ------------------------------------------------------------------ tablas
CAB_FANCOILS = ("Fancoil", "Sala", "Carga W", "Sensible W", "Modelo", "Da W", "Sensible W", "Velocidad", "l/h", "Batería kPa", "Recorrido kPa", "Condensado l/h", "Desagüe", "Mando", "Cable m")
CAB_TRAMOS = gn.CAB_TRAMOS[:-1] + ("Aislante mm", "Sirve a")


def filas_fancoils(x: Fancoils) -> List[tuple]:
    """Una fila por fancoil."""
    out = []
    for u in x.calculo["us"]:
        q, n = u["q"], u["n"]
        out.append((u["c"], q.sala, _n(q.total_W, 0), _n(q.sensible_W, 0) if q.sensible_W else PENDIENTE, u["m"]["modelo"], _n(u["total_W"], 0), _n(u["sensible_W"], 0),
                    "No llega" if u["v"] is None else "Media" if u["v"] <= 1 else f"Media + {math.ceil((u['v'] - 1) * 100 - 1e-6)} %", _n(u["l_h"], 0), _n(u["dp_kPa"]), _n(x.calculo["caminos"][u["c"]] / 10),
                    _n(fc.condensado_l_h(u["total_W"], u["sensible_W"]), 2), u["st"].desagua or PENDIENTE, f"TF{n}", _n(x.pieza(f"WF{n}").medicion)))
    return out


def filas_tramos(x: Fancoils) -> List[tuple]:
    """Una fila por tramo."""
    ais = {p.datos["Tramo"]: f"{p.datos['Grueso_mm']:.0f}" for p in x.de("aislante")}
    return [(t.codigo, t.de, t.a, f"Ø{t.d}", _n(t.metros, 2), _n(t.l_h, 0), _n(t.v_ms, 2), _n(t.r_mbar_m, 2), _n(t.dp_local_mbar), _n(t.dp_mbar), str(t.codos), ais[t.codigo], t.circula) for t in x.tramos]


def filas_calculo(x: Fancoils) -> List[tuple]:
    """El resumen del cálculo."""
    c, fr = x.calculo, x.calculo["frio"]
    return [("Carga de frío", f"{_n(c['simultanea_W'] / 1000)} kW a la vez; {_n(c['suma_W'] / 1000)} sumando puntas" if c["simultanea_dicha"] else f"{_n(c['suma_W'] / 1000)} kW sumando puntas; simultánea, {PENDIENTE}"),
            ("Bomba de calor en frío", f"{c['maquina']}: {_n(fr['eficiencia_kW'])} kW en modo eficiencia y {_n(fr['confort_kW'])} en confort" if fr else f"{c['maquina']}: {PENDIENTE}"),
            ("Caudal", f"{_n(c['caudal_l_h'], 0)} l/h ({_n(c['caudal_l_h'] / 60)} l/min)"), ("Ida y retorno", f"{_n(c['t_ida'])} y {_n(c['t_retorno'])} °C"),
            (f"Pérdida hasta {c['critico']}, el peor", f"{_n(c['caminos'][c['critico']] / 10)} kPa + {_n(c['dp_comun_mbar'] / 10)} hasta la unidad exterior = {_n(c['dp_kPa'])} kPa, sin válvulas"),
            ("Bomba de la máquina", f"{_n(c['disponible_kPa'], 0)} kPa disponibles" if c["disponible_kPa"] else "Fuera de su curva"),
            ("Agua", f"{_n(c['agua_l'], 0)} l en los tubos de los fancoils; circulan {_n(c['circula_l'], 0)} en verano"),
            *[(f"Aislamiento de Ø{d}", f"{x_['pone_mm']:.0f} mm: {x_['rite_mm']:.0f} por el RITE y {_n(x_['condensa_mm'])} para no condensar, a {_n(x_['t_aire'], 0)} °C y {x_['hr'] * 100:.0f} %") for d, x_ in sorted(c["aislante"].items())]]


filas_equipos, filas_puertos = gn.filas_equipos, gn.filas_puertos
CAB_CALCULO, CAB_EQUIPOS, CAB_PUERTOS = gn.CAB_CALCULO, gn.CAB_EQUIPOS, gn.CAB_PUERTOS
