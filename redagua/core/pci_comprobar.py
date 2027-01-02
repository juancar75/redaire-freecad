# SPDX-License-Identifier: GPL-3.0-or-later
"""Comprobaciones de la red de BIE, el depósito, el grupo y la aspiración, y qué cambiar si algo falla. Sin FreeCAD.

NO CUMPLE es solo para lo que incumple una norma; lo recomendable sale como REVISAR y lo que no se ha dicho, como PENDIENTE.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from . import pci_normas as N
from . import pci_red as R

CU, NO, RE, PE, DA = N.CUMPLE, N.NO_CUMPLE, N.REVISAR, N.PENDIENTE, N.DATO
CABECERA = ("Qué", "Comprobación", "Valor", "Límite", "Resultado", "Norma", "Notas")


@dataclass
class Comprobacion:
    """Una línea de la tabla de comprobaciones."""
    grupo: str
    titulo: str
    valor: str
    limite: str
    veredicto: str
    norma: str
    nota: str = ""

    def fila(self) -> tuple:
        """Para la tabla y el CSV."""
        return self.grupo, self.titulo, self.valor, self.limite, self.veredicto, self.norma, self.nota


def f(x: float, d: int = 2) -> str:
    """Número con coma decimal."""
    return f"{x:.{d}f}".replace(".", ",")


def _bies(red: R.Red, r: R.Resultado) -> List[Comprobacion]:
    out, g, nc = [], "BIE", len(r.bajo)

    def pon(*a):
        out.append(Comprobacion(g, *a))
    lim = {b: N.BIE[x["tipo"]] for b, x in red.bies.items()}
    # con tipos mezclados, la peor es la que menos margen tiene sobre su propio mínimo
    c, b = min(((c, b) for c in r.bajo for b in c.abiertas), key=lambda x: x[0].p[x[1]] - lim[x[1]]["p_min"])
    con = f"Peor de {nc} combinaciones: {' y '.join(c.abiertas)}, con el depósito en su nivel más bajo"
    pon("Presión mínima en la entrada", f"{f(c.p[b])} bar en {b}", f"≥ {f(lim[b]['p_min'], 1)} bar", CU if c.p[b] >= lim[b]["p_min"] else NO, N.RIPCI_54, con)
    c, b = min(((c, b) for c in r.bajo for b in c.abiertas), key=lambda x: x[0].q[x[1]] - lim[x[1]]["q_min"])
    pon("Caudal mínimo", f"{f(c.q[b], 1)} l/min en {b}", f"≥ {f(lim[b]['q_min'], 0)} l/min", CU if c.q[b] >= lim[b]["q_min"] else NO, N.RIPCI_54, "Q = K·√P")
    alto = max(r.normal, key=lambda c: c.p_max)
    b = max(alto.abiertas, key=lambda b: alto.p[b])
    pon("Presión máxima, abiertas a la vez", f"{f(alto.p_max)} bar en {b}", f"≤ {f(N.P_MAX_BAR, 1)} bar", CU if alto.p_max <= N.P_MAX_BAR else NO, N.RIPCI_54,
        f"Con {' y '.join(alto.abiertas)} y el depósito lleno")
    sola, n = r.solas[-1], sum(c.p_max > N.P_MAX_BAR for c in r.solas)
    pon("Presión máxima, una sola abierta", f"{f(sola.p_max)} bar en {sola.peor}", f"≤ {f(N.P_MAX_BAR, 1)} bar", CU if not n else NO, N.RIPCI_54,
        "Se mide con el agua abierta y vale para todas las BIE" + (f". La superan {n} de {len(red.bies)}: reductores de presión o un grupo de menos altura" if n else ""))
    bajo = [b for b, x in red.bies.items() if x["K"] < N.BIE[x["tipo"]]["K"]]
    if bajo:
        pon("Factor K", ", ".join(bajo), "≥ " + f(N.BIE[red.bies[bajo[0]]["tipo"]]["K"], 0), NO, N.RIPCI_53)
    zb = min(red.bies, key=lambda b: red.nudos[b][2])
    est = (r.cuarto.z_normal + r.curva[0][1] - red.nudos[zb][2] / 1000) / N.MCA_POR_BAR
    pon("Presión con todo cerrado y la bomba en marcha", f"{f(est)} bar en {zb}", "la de servicio de la BIE", DA, "Ficha de la BIE",
        "Es la mayor que verá la red: la BIE y la tubería tienen que admitirla. La bomba principal no para sola")
    v, t = max(((N.velocidad(abs(r.peor.caudal[t.n]), t.d), t) for t in red.tramos), key=lambda x: x[0])
    pon("Velocidad máxima en la red", f"{f(v)} m/s en {t.n}, DN{t.dn}", f"≤ {f(N.DEFAULTS['v_red'], 1)} m/s", CU if v <= N.DEFAULTS["v_red"] else RE,
        "Recomendación", "No es exigencia de norma")
    return out


def comprobar(red: R.Red, d: dict, r: R.Resultado, q_nominal: Optional[float] = None) -> List[Comprobacion]:
    """Todas las comprobaciones del cálculo. ``q_nominal``: m³/h del grupo."""
    out = _bies(red, r)

    def pon(g, *a):
        out.append(Comprobacion(g, *a))

    def falta(g, titulo, norma, limite, *claves):
        fal = [N.ROTULO[k] for k in claves if d.get(k) is None]
        if fal:
            pon(g, titulo, "sin dato", limite, PE, norma, "Falta: " + "; ".join(fal))
        return bool(fal)
    sim = min(int(d["simultaneas"]), len(red.bies))
    solo25 = all(b["tipo"] == 25 for b in red.bies.values())
    # el caudal que tiene que dar, por lo menos: el de las BIE que más piden
    q_min = sum(sorted((N.BIE[b["tipo"]]["q_min"] for b in red.bies.values()), reverse=True)[:sim])
    q_real = max(c.q_bomba for c in r.normal if set(c.abiertas) == set(r.peor.abiertas))

    g, U = "Depósito", N.UNE + ", 4.2.3"
    v_min, v_real, util = q_min * N.MINUTOS / 1000, q_real * N.MINUTOS / 1000, None
    if not falta(g, "Volumen útil", U, f"≥ {f(v_min, 1)} m³", "dep_numero", "dep_superficie_m2", "dep_nivel_m", "toma_dn", "toma_recta", "placa", "llenado_auto"):
        nm, exp = R.nivel_minimo(d)
        util = d["dep_numero"] * d["dep_superficie_m2"] * max(d["dep_nivel_m"] - nm, 0.0)
        k = 1.0 if d["llenado_auto"] else N.EXTRA_SIN_LLENADO
        pon(g, "Volumen útil, caudal mínimo de norma", f"{f(util, 1)} m³", f"≥ {f(v_min * k, 1)} m³", CU if util >= v_min * k else NO, U,
            f"No se aprovechan los {f(nm * 1000, 0)} mm de abajo: {exp}." + ("" if k == 1 else " Sin llenado automático se exige un 30 % más."))
        pon(g, "Volumen útil, caudal que saldrá de verdad", f"{f(util, 1)} m³, {f(util * 1000 / q_real / k, 0)} min", f"≥ {f(v_real * k, 1)} m³, 60 min",
            CU if util >= v_real * k else RE, U + " y RIPCI", f"Con {' y '.join(r.peor.abiertas)} la red descarga {f(q_real, 0)} l/min, y el mínimo son {f(q_min, 0)}")
    if d.get("llenado_auto") and util is not None and not falta(g, "Tiempo de llenado", U, f"≤ {f(N.HORAS_LLENADO, 0)} h", "llenado_lmin") and d["llenado_lmin"]:
        h = util * 1000 / d["llenado_lmin"] / 60
        pon(g, "Tiempo de llenado", f"{f(h, 1)} h", f"≤ {f(N.HORAS_LLENADO, 0)} h", CU if h <= N.HORAS_LLENADO else NO, U)

    g = "Grupo"
    if q_nominal:
        ap = f"{N.UNE}, " + ("6.4" if solo25 and q_nominal / .06 <= N.Q_LIMITE_64 else "6.5")
        hn, h14 = N.altura_bomba(r.curva, q_nominal), N.altura_bomba(r.curva, 1.4 * q_nominal)
        if hn is None:
            pon(g, "Caudal nominal dentro de la curva", f"{f(q_nominal, 1)} m³/h", "", NO, ap, "La curva no llega")
        else:
            pon(g, "Sobrecarga: altura al 140 % del caudal", f"{f(h14, 1)} m" if h14 else "la curva no llega", f"≥ {f(.7 * hn, 1)} m",
                (CU if h14 >= .7 * hn else NO) if h14 else PE, ap, f"A {f(1.4 * q_nominal, 1)} m³/h")
        pon(g, "Caudal nominal frente al mínimo", f"{f(q_nominal, 1)} m³/h", f"≥ {f(q_min * .06, 1)} m³/h", CU if q_nominal >= q_min * .06 else NO, N.RIPCI_54)
        pon(g, "Caudal real frente al nominal", f"{f(q_real * .06, 1)} m³/h", f"{f(q_nominal, 1)} m³/h", DA, "Cálculo", "El grupo trabaja donde su curva corta a la de la red")
    if not falta(g, "Colector de impulsión", N.UNE + ", 6.4.9.1", f"≥ DN{N.DN_IMPULSION}", "impulsion_dn"):
        pon(g, "Colector de impulsión", f"DN{d['impulsion_dn']}", f"≥ DN{N.DN_IMPULSION}", CU if d["impulsion_dn"] >= N.DN_IMPULSION else NO, N.UNE + ", 6.4.9.1")
    falta(g, "Pérdida en las válvulas de la impulsión", "Cálculo", "", "impulsion_leq_m")

    g = "Aspiración"
    if not falta(g, "Diámetro", N.UNE + ", 6.4.8", f"≥ DN{N.DN_ASPIRACION_CARGA} en carga, DN{N.DN_ASPIRACION_NEGATIVA} si no", "en_carga", "asp_dn"):
        mn = N.DN_ASPIRACION_CARGA if d["en_carga"] else N.DN_ASPIRACION_NEGATIVA
        pon(g, "Diámetro", f"DN{d['asp_dn']}", f"≥ DN{mn}", CU if d["asp_dn"] >= mn else NO, N.UNE + ", 6.4.8." + ("1" if d["en_carga"] else "2"))
    a, U = r.cuarto.asp, N.UNE + ", 6.5.3.2.1"
    if a and q_nominal:
        v = N.velocidad(q_nominal / .06, a["d"])
        pon(g, "Velocidad al caudal nominal", f"{f(v)} m/s", f"≤ {f(N.V_ASPIRACION, 1)} m/s", CU if v <= N.V_ASPIRACION else (RE if solo25 else NO), U)
    if q_nominal and not falta(g, "NPSH disponible", U, f"≥ {f(N.NPSH_MIN, 0)} m", "altitud_m", "temperatura_c", "asp_dn", "asp_longitud_m", "asp_codos", "asp_valvulas",
                               "eje_m", "toma_dn", "toma_recta", "placa"):
        t = N.tablas()["npsh_temperatura_m"]
        menos, ha = t[min((x for x in t if x >= d["temperatura_c"]), default=max(t))], r.cuarto.z_bajo - r.cuarto.z_eje
        for nom, q, req in (("nominal", q_nominal, d.get("npshr_nominal_m")), ("al 140 %", 1.4 * q_nominal, d.get("npshr_140_m"))):
            j = N.perdida_mca(a["L"] + a["leq"], q / .06, a["d"], d["C"])
            x = 10 - d["altitud_m"] / 800 - menos + ha - j
            nota = f"10 − altitud/800 − {f(menos)} por temperatura {'+' if ha >= 0 else '−'} {f(abs(ha))} de agua − {f(j)} de pérdidas"
            if nom == "nominal":
                pon(g, "NPSH disponible, caudal nominal", f"{f(x)} m", f"≥ {f(N.NPSH_MIN, 0)} m" + (f" y > {f(req)} de la bomba" if req else ""),
                    CU if x >= N.NPSH_MIN and (not req or x > req) else NO, U, nota)
            else:
                pon(g, "NPSH disponible al 140 %", f"{f(x)} m", f"≥ {f(req + 1)} m" if req else "≥ el de la bomba + 1 m", PE if not req else CU if x >= req + 1 else NO, U,
                    nota + ("" if req else ". Falta el NPSH de la bomba a ese caudal"))
    return out


def resumen(lista: Sequence[Comprobacion]) -> str:
    """El peor resultado de la lista."""
    return next((v for v in (NO, PE, RE) if any(c.veredicto == v for c in lista)), CU)


# ------------------------------------------------------------------ elegir grupo y proponer cambios
def _red_cumple(red: R.Red, r: R.Resultado) -> bool:
    return not any(c.veredicto == NO for c in _bies(red, r))


def elige_grupo(red: R.Red, d: dict, grupos: Sequence[dict]) -> Dict[str, object]:
    """{modelo: Resultado, o el motivo por el que no vale} de cada grupo, en su orden (de menos a más altura)."""
    out: Dict[str, object] = {}
    for g in grupos:
        try:
            r = R.calcular(red, d, g["curva"])
            out[g["modelo"]] = r if _red_cumple(red, r) else "; ".join(f"{c.titulo.lower()}: {c.valor}" for c in _bies(red, r) if c.veredicto == NO)
        except N.Duda as e:
            out[g["modelo"]] = str(e)
    return out


def que_cambiar(red: R.Red, d: dict, modelo: str, grupos: Sequence[dict]) -> List[str]:
    """Si la red no cumple con ese grupo, los cambios ya comprobados que la arreglan: otro grupo, o la tubería un diámetro mayor."""
    act = next((g for g in grupos if g["modelo"] == modelo), None)
    out = []
    valen = [m for m, r in elige_grupo(red, d, grupos).items() if not isinstance(r, str) and m != modelo]
    if valen:
        out.append(f"Con {valen[0]} en lugar de {modelo or 'este grupo'}, cumple sin tocar la tubería.")
    mayor = copy.deepcopy(red)
    for t in mayor.tramos:
        t.dn = N.dn_siguiente(t.dn) or t.dn
    for g in ([act] if act else []) + ([] if valen else [g for g in grupos if g is not act]):
        try:
            if _red_cumple(mayor, R.calcular(mayor, d, g["curva"])):
                out.append(f"Con toda la tubería un diámetro mayor y {g['modelo']}, cumple.")
                break
        except N.Duda:
            pass
    return out or ["Ningún grupo del catálogo cumple, ni con la tubería un diámetro mayor: hacen falta reductores de presión, otro recorrido u otro grupo."]
