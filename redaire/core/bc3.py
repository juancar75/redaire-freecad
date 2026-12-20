# SPDX-License-Identifier: GPL-3.0-or-later
"""Exportación de mediciones a BC3 (FIEBDC-3) para Presto.

Qué se exporta (mediciones y, si hay tarifa de fabricante, precios a PVP con descuento visible):

    RAIZ##  Red de conductos
    ├── RA1#  Conductos rectangulares (UNE 100716, m²)  partidas por material y espesor
    ├── RA2#  Conductos circulares y ovales (UNE 100717, ml)  partidas por material y medida
    ├── RA3#  Rejillas y difusores (ud)  partidas por modelo y medida
    ├── RA6#  Compuertas (ud)  partidas por tipo y sección
    ├── RA8#  Registros de inspección y limpieza (ud)  UNE-EN 12097, por medida (core/registros.py)
    └── RA4#  Soportación (ud)  cuelgues por Ø (SMACNA C-10)

Cada partida lleva sus líneas de medición (~M), una por pieza UNE (tubo, codo, reducción,
bifurcación...) con su tramo de cálculo en el comentario, para poder revisarla en Presto.

Varias redes (circuitos) van al mismo BC3: las partidas iguales se juntan y su medición se
**desglosa por circuito** con una línea de cabecera ("Impulsión · Sótano 1 · UTA-01"), sus
piezas y una línea de subtotal parcial (tipo 1 de FIEBDC-3).

Precios (core/tarifa.py, opcional): las partidas con material de tarifa llevan descomposición
con el recurso del fabricante a **PVP de tarifa** y el descuento como **factor** (1 − dto) en
la línea ~D, así Presto lo enseña y lo recalcula; nunca un neto fijo. Valora:
  - RA2 circular de la tarifa (galvanizado): tubo helicoidal €/ml por Ø y espesor. La medición
    UNE 100717 ya convierte codos, tes y reducciones en metros lineales, así que el ml de partida
    se valora a precio de tubo (criterio RedAire; la norma no fija el precio).
  - RA6 compuertas de regulación circulares (ud) y RA4 abrazadera del cuelgue (la varilla y el
    anclaje no están en la tarifa: se avisa en el texto).
Lo que no está en la tarifa (rectangular, oval, inox, terminales, equipos) va sin precio.

Formato: el que exporta Presto 8.8 (contrastado en el proyecto presupuestos-bc3,
docs/bc3/matriz-registros.md): ``FIEBDC-3/2002``, juego ``ANSI`` (Windows-1252), fin de
línea CRLF, ``~K|\\2\\2\\3\\2\\2\\2\\2\\EUR\\|0|`` y códigos de 12 caracteres como máximo
(un Presto antiguo los corta).
"""
from __future__ import annotations

import datetime as _dt
from collections import OrderedDict
from typing import Dict, List, Optional, Tuple

from .. import __version__
from .section import parse_label

MAX_CODE = 12


class EquipItem:
    """Equipo para el capítulo RA5 que no es recuperador ni ventilador de catálogo (fancoil...).

    Va en ud y **sin precio** (no hay tarifa de equipos): ``summary`` y ``text`` ya redactados.
    """
    def __init__(self, kind: str, model: str, summary: str, text: str, qty: float = 1.0, chapter: str = "RA5"):
        self.kind, self.model, self.summary, self.text, self.qty = kind, model, summary, text, qty
        self.chapter = chapter            # capítulo del BC3 (RA5 equipos; RA3 rejillas de admisión natural)
        self.unit = "ud"                  # ml en el cableado de la detección de gases


def silencer_item(label: str, attenuation: str = "") -> EquipItem:
    """Partida de un silenciador circular de catálogo («S&P SIL-CZ 630 L=945»), en ud y sin precio."""
    att = f", atenuación por inserción {attenuation} dB (125-8000 Hz)" if attenuation else ""
    text = (f"Silenciador circular {label} mm, envolvente de chapa y lana de roca, según "
            f"catálogo del fabricante{att}, incluso bridas, juntas y montaje.")
    return EquipItem("silenciador", label, f"Silenciador {label}"[:60], text, 1.0)


def co_item(central: bool, modelo: str = "", element: str = "", gases: str = "CO") -> EquipItem:
    """Partida de detección de gases de garaje (detector de CO o de CO + NO2, central o panel de alarma), en ud y
    sin precio."""
    mod = (modelo or "").strip()
    element = element or ("central" if central else "detector")
    if element == "panel de alarma":
        text = (f"Panel de alarma óptico-acústico {mod + ' ' if mod else ''}con el mensaje «Atmósfera peligrosa - "
                "No acceder» y pictograma de toxicidad, activado por la central al nivel de alarma (UNE 100166 "
                "4.24), incluso montaje y conexionado.")
        return EquipItem("panel alarma CO", mod or "panel", "Panel de alarma de atmósfera peligrosa", text, 1.0)
    if element == "detector" and "NO2" in (gases or ""):
        text = (f"Detector de monóxido de carbono y dióxido de nitrógeno {mod + ' ' if mod else ''}para garaje "
                "(UNE 23300 / UNE-EN 50545-1), instalado a 1,5-2 m del suelo, incluso montaje y conexionado a la "
                "central.")
        return EquipItem("detector CO+NO2", mod or "detector", "Detector de CO y NO2", text, 1.0)
    if central:
        text = (f"Central de detección de monóxido de carbono {mod + ' ' if mod else ''}para garaje, que activa "
                "los extractores al umbral de CO del proyecto (CTE DB-HS HS 3 3.1.4.2-7), incluso montaje, "
                "conexionado y puesta en marcha.")
        return EquipItem("central CO", mod or "central", "Central de detección de CO", text, 1.0)
    text = (f"Detector de monóxido de carbono {mod + ' ' if mod else ''}para garaje, instalado a 1,5-2 m del "
            "suelo, incluso montaje y conexionado a la central.")
    return EquipItem("detector CO", mod or "detector", "Detector de CO", text, 1.0)


def co_cable_item(metres: float, floor: str = "") -> EquipItem:
    """Cableado de bus de la detección de gases de una planta (ml): árbol mínimo central-aparatos por techo con
    bajadas y 10 % de reserva (core/gas_detection.cable_length, criterio RedAire)."""
    text = ("Cableado de bus de la detección de gases (central, detectores y paneles), cable apantallado según el "
            "fabricante de la central, bajo tubo o bandeja, medido en árbol de recorrido mínimo con bajadas y 10 % "
            "de reserva, incluso conexionado.")
    item = EquipItem("cable CO", "bus", "Cableado de bus de detección de gases", text, round(metres, 1))
    item.unit = "ml"
    return item


def fan_panel_item(n_fans: int, start: str = "", smoke: bool = True, modelo: str = "",
                   kw: float = 0.0) -> EquipItem:
    """Partida del cuadro eléctrico de mando y protección de los ventiladores del garaje, en ud y sin precio."""
    mod = (modelo or "").strip()
    pot = f", {kw:.1f} kW instalados" if kw > 0 else ""
    arr = f" con arranque por {start}" if start and start != "directo" else (" con arranque directo" if start else "")
    humo = (" Mando de emergencia para evacuación de humo (CTE DB-SI SI 3-8) con prioridad sobre la detección de "
            "CO, sin protecciones térmicas que paren los motores y alimentado desde la fuente de emergencia."
            if smoke else "")
    text = (f"Cuadro eléctrico de mando y protección {mod + ' ' if mod else ''}de {n_fans} ventilador(es) de "
            f"garaje{pot}{arr}, con maniobra automática desde la central de detección de CO (CTE DB-HS HS 3 "
            f"3.1.4.2-7), mando manual marcha/paro por ventilador y señalización de marcha y fallo.{humo} "
            "Incluso envolvente, aparamenta, cableado interior, montaje, conexionado y puesta en marcha.")
    return EquipItem("cuadro mando", mod or "cuadro", "Cuadro de mando de ventiladores", text, 1.0)


def fire_panel_item(n_fans: int, modelo: str = "") -> EquipItem:
    """Partida del cuadro de mando para bomberos de la extracción de humos del garaje, en ud y sin precio."""
    mod = (modelo or "").strip()
    text = (f"Cuadro de mando para bomberos {mod + ' ' if mod else ''}de la ventilación y extracción de humos del "
            f"garaje, junto al acceso, para {n_fans} ventilador(es): selector manual automático/marcha/paro por "
            "ventilador con prioridad sobre el cuadro de mando y la central de CO (CTE DB-SI SI 3-8), "
            "señalización de marcha y fallo, cerradura y rótulo «BOMBEROS». Incluso montaje y conexionado al "
            "cuadro de mando.")
    return EquipItem("cuadro bomberos", mod or "bomberos", "Cuadro de bomberos (extracción de humos)", text, 1.0)


def fan_mount_item(fan: str, mounting: str, smoke: bool = False) -> Optional[EquipItem]:
    """Partida del montaje del ventilador ``fan`` (ud, sin precio): kit de suspensión si va colgado del techo,
    bancada si va en el suelo; None en pared o cubierta (va con sus accesorios)."""
    f400 = (" Varillas, anclajes y amortiguadores aptos para la clasificación de temperatura del ventilador "
            "de humos (anclaje metálico, sin tacos plásticos).") if smoke else ""
    if mounting == "colgado del techo":
        text = (f"Kit de suspensión a forjado del ventilador {fan}: 4 varillas roscadas de acero galvanizado con "
                "anclajes metálicos al forjado, 4 amortiguadores de muelle a tracción elegidos por el peso del "
                f"equipo (VERIFICAR con el peso real), tuercas y arandelas.{f400} Incluso montaje y nivelación.")
        return EquipItem("suspensión", fan, f"Kit de suspensión {fan}"[:60], text, 1.0)
    if mounting == "apoyado en el suelo":
        text = (f"Bancada para el ventilador {fan} apoyado en el suelo: perfiles de acero galvanizado o dado de "
                "hormigón y 4 soportes antivibratorios elegidos por el peso del equipo (VERIFICAR con el peso "
                f"real).{f400} Incluso anclajes, montaje y nivelación.")
        return EquipItem("bancada", fan, f"Bancada {fan}"[:60], text, 1.0)
    return None


def natural_grille_item(ancho: float, alto: float, modelo: str = "", libre_pct: float = 0.0,
                        medida: str = "") -> EquipItem:
    """Partida de una rejilla de admisión natural de garaje (sin conducto), en ud y sin precio.
    ``modelo`` «KOOLAIR 210-TA» con ``medida`` LxH del catálogo, u otro modelo con su % de área libre."""
    mod = (modelo or "").strip()
    if mod == "KOOLAIR 210-TA" and medida:
        med = medida.replace(" ", "")
        text = (f"Persiana de toma de aire exterior KOOLAIR 210-TA de {med} mm, con malla antipájaros, según "
                "catálogo KOOLAIR Serie 100-200, para admisión natural de garaje (CTE DB-HS HS 3), incluso "
                "marco, fijación y remates.")
        return EquipItem("rejilla natural", f"{mod} {med}", f"Persiana KOOLAIR 210-TA {med}", text, 1.0,
                         chapter="RA3")
    if mod.startswith("KOOLAIR V60"):
        med = (medida or f"{ancho:.0f}x{alto:.0f}").replace(" ", "")
        text = (f"Rejilla intumescente de transferencia KOOLAIR V60 de {med} mm, clasificación EI 120 (EN 1364-5), "
                "material intumescente y fundas termoplásticas con cintas PALUSOL, área libre aproximada del 60 %, "
                "según catálogo KOOLAIR serie V, colocada centrada en el espesor del muro, fijada con 4 tornillos y "
                "sellada con masilla intumescente, para ventilación natural de local (CTE DB-HS 3 / DB-SI).")
        return EquipItem("rejilla natural", f"KOOLAIR V60 {med}", f"Rejilla intumescente KOOLAIR V60 {med}", text, 1.0,
                         chapter="RA3")
    med = f"{ancho:.0f}x{alto:.0f}"
    libre = f", área libre {libre_pct:g} % según ficha del fabricante" if libre_pct else ""
    text = (f"Rejilla de admisión natural de aire exterior {mod + ' ' if mod and mod != 'manual' else ''}de "
            f"{med} mm{libre}, para ventilación de garaje (CTE DB-HS HS 3), incluso marco, fijación y remates.")
    return EquipItem("rejilla natural", f"{mod} {med}".strip(), f"Rejilla admisión natural {med}"[:60],
                     text, 1.0, chapter="RA3")


def accessory_item(acc, fan: str) -> EquipItem:
    """Partida de un accesorio de montaje de ventilador (core.fan_accessories.Accessory), sin precio."""
    note = f" {acc.note[0].upper()}{acc.note[1:]}." if acc.note else ""
    text = (f"{acc.name} {acc.code}, accesorio de montaje para ventilador {fan}, según {acc.source}, "
            f"incluso montaje.{note}")
    return EquipItem("accesorio", acc.code, f"{acc.code} {acc.name}"[:60], text, float(acc.qty))


def fancoil_item(model_name: str, fc) -> Optional[EquipItem]:
    """Partida de un fancoil de conductos (core.equipment.FancoilCheck) con su punto de trabajo."""
    if not model_name or fc is None:
        return None
    from .equipment import cooling_text, heating_text
    parts = [f"Fancoil de conductos {model_name}, según catálogo del fabricante"]
    if fc.speed:
        esp = f", presión disponible {fc.dp:.0f} Pa" if fc.dp is not None else ""
        parts.append(f"velocidad {fc.speed}, caudal de la red {fc.q:.0f} m3/h{esp}")
    for t in (cooling_text(fc.cooling), heating_text(fc.heating)):
        if t:
            parts.append(t)
    parts.append("incluso conexión a conductos, hidráulica, de condensados y eléctrica")
    ok = {True: "cumple", False: "NO cumple"}.get(fc.ok, "PENDIENTE")
    text = "; ".join(parts) + f". Comprobación RedAire: {ok}."
    return EquipItem("fancoil", model_name, f"Fancoil {model_name}", text)


class _Partida:
    """Partida en construcción: código, unidad, resumen, texto largo y líneas de medición."""

    def __init__(self, code: str, unit: str, summary: str, text: str = ""):
        self.code, self.unit, self.summary, self.text = code, unit, summary, text
        self.lines: List[Tuple[str, str, float]] = []   # (circuito, comentario, cantidad)
        self.decomp: List[Tuple[str, float, float]] = []  # (recurso, factor = 1 − dto, rendimiento)

    @property
    def total(self) -> float:
        """Medición total de la partida (suma de sus líneas, 2 decimales)."""
        return round(sum(q for _, _, q in self.lines), 2)

    def by_circuit(self) -> "OrderedDict[str, List[Tuple[str, float]]]":
        """Líneas agrupadas por circuito, en el orden en que aparecen."""
        out: "OrderedDict[str, List[Tuple[str, float]]]" = OrderedDict()
        for circ, cm, q in self.lines:
            out.setdefault(circ, []).append((cm, q))
        return out


def _clean(s: str) -> str:
    """Quita los separadores del formato (| ~ \\) y saltos de línea."""
    for ch in "|~\\\r\n":
        s = s.replace(ch, " ")
    s = s.replace("→", ">")  # no existe en Windows-1252
    return " ".join(s.split())


def _num(x: float) -> str:
    """Número con punto decimal y sin ceros sobrantes (como Presto)."""
    s = f"{x:.3f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def _seg_of(res, ref: str):
    """Tramo al que pertenece una pieza UNE (ref = id de tramo o de pieza especial)."""
    if ref in res.segments:
        return res.segments[ref]
    f = res.fittings.get(ref)
    return res.segments.get(f.seg_out) if f else None


def _main_size(size: str) -> str:
    """Medida de la boca mayor de una pieza ('Ø400→Ø315' -> 'Ø400'; 'Ø400 ramal ...' -> 'Ø400')."""
    parts = [p.strip() for p in size.replace(" ramal ", "→").split("→") if p.strip()]
    best, best_area = parts[0] if parts else size, -1.0
    for p in parts:
        try:
            shape, a, b = parse_label(p.split()[0] if "oval" not in p else p)
        except ValueError:
            continue
        area = a * a if shape == "circular" else a * (b or a)
        if area > best_area:
            best, best_area = p, area
    return best


def _items(res_or_items, settings=None) -> List[tuple]:
    """Normaliza la entrada: un Result o una lista de (Result, Settings)."""
    if isinstance(res_or_items, (list, tuple)):
        return [(r, s if s is not None else getattr(r, "settings", None)) for r, s in res_or_items]
    return [(res_or_items, settings if settings is not None else getattr(res_or_items, "settings", None))]


class _Recurso:
    """Recurso de fabricante (material, tipo 3): PVP de tarifa y texto con la fuente."""

    def __init__(self, code: str, unit: str, summary: str, pvp: float, text: str):
        self.code, self.unit, self.summary, self.pvp, self.text = code, unit, summary, pvp, text


def build_partidas(res_or_items, settings=None, equipment=None, tarifa=None,
                   recursos: Optional[Dict[str, "_Recurso"]] = None) -> "OrderedDict[str, List[_Partida]]":
    """Agrupa la medición de una o varias redes en capítulos y partidas (sin escribir nada).

    ``res_or_items``: un Result, o una lista de (Result, Settings) para varios circuitos.
    Cada línea guarda la etiqueta de su circuito (Settings.circuit_label) para el desglose.
    ``equipment``: lista de (RecoveryResult o FanSelection, etiqueta) para el capítulo de equipos.
    ``tarifa``: core.tarifa.Tarifa para valorar (o None); los recursos usados se dejan en ``recursos``.
    """
    chapters: "OrderedDict[str, List[_Partida]]" = OrderedDict(
        (k, []) for k in ("RA1", "RA2", "RA7", "RA3", "RA6", "RA8", "RA4", "RA5"))
    index: Dict[tuple, _Partida] = {}
    for res, st in _items(res_or_items, settings):
        _add_network(res, st, chapters, index, tarifa, recursos if recursos is not None else {})
    for rec, label in equipment or []:
        if rec is None or not rec.model:
            continue
        if isinstance(rec, EquipItem):
            key = (rec.kind, rec.model, rec.text)
            summary, text = rec.summary, rec.text
        elif hasattr(rec, "fans"):          # recuperador (core.equipment.RecoveryResult)
            key = ("E", rec.family, rec.model)
            summary = f"Recuperador {rec.family} {rec.model}"
            text = (f"Recuperador de calor {rec.family} modelo {rec.model}, filtración impulsión "
                    f"{rec.fans['impulsion'].filters} y extracción {rec.fans['extraccion'].filters}, "
                    f"según catálogo del fabricante. Comprobación RedAire: {rec.status}.")
        else:                             # ventilador de catálogo (core.equipment.FanSelection)
            key = ("V", rec.family, rec.model, rec.setting)
            summary = f"Ventilador {rec.family} {rec.model} {rec.setting or ''}".strip()
            motor = f", motor {rec.motor_kw:g} kW" if rec.motor_kw is not None else ""
            text = (f"Ventilador {rec.family} {rec.model}, ajuste {rec.setting}{motor}, según catálogo del "
                    f"fabricante. Comprobación RedAire: {rec.status}.")
        chap = getattr(rec, "chapter", "RA5")
        if key not in index:
            p = _Partida(f"{chap}.{len(chapters[chap]) + 1:03d}", getattr(rec, "unit", "ud"), summary, text)
            chapters[chap].append(p)
            index[key] = p
        index[key].lines.append(("", label, float(getattr(rec, "qty", 1.0))))
    return OrderedDict((k, v) for k, v in chapters.items() if v)


def _diam(label: str) -> Optional[float]:
    """Ø en mm de una etiqueta circular ('Ø200' → 200), o None si no es circular."""
    try:
        shape, a, _ = parse_label(label.split()[0])
    except (ValueError, IndexError):
        return None
    return float(a) if shape == "circular" else None


def _price(p: "_Partida", tarifa, recursos, code: str, unit: str, summary: str, price, extra: str = "",
           rend: float = 1.0) -> None:
    """Pone en la partida el recurso de tarifa (PVP) con el factor de descuento, una sola vez.

    Las notas internas (tarifa, página, descuento, criterio) van en el texto del **recurso**, no
    en el de la partida: el presupuesto lo ve el cliente.
    """
    if price is None or tarifa is None or p.decomp:
        return
    code = code[:MAX_CODE]
    if code not in recursos:
        note = f" {price.note[:1].upper() + price.note[1:]}." if price.note else ""
        recursos[code] = _Recurso(code, unit, f"{summary} {tarifa.fabricante}", price.pvp,
                                  f"{summary}. PVP {tarifa.source(price.table)}; el descuento va como "
                                  f"factor (1 - dto) en la descomposición de la partida.{note}{extra}")
    p.decomp.append((code, tarifa.factor, rend))


def _add_network(res, settings, chapters, index, tarifa=None, recursos=None) -> None:
    """Añade las líneas de medición de una red a las partidas (creándolas si hace falta)."""
    recursos = recursos if recursos is not None else {}
    pre = (tarifa.fabricante[:3].upper() if tarifa else "")
    circ = getattr(settings, "circuit_label", "") or ""
    pclass = getattr(settings, "pressure_class", None)
    leak = getattr(settings, "leak_class", None)
    crit = ", ".join(x for x in (f"clase de presión {pclass:.0f} Pa" if pclass else "",
                                 f"estanquidad clase {leak} (UNE-EN 1507/12237)" if leak else "") if x)

    def partida(chap: str, key: tuple, unit: str, summary: str, text: str) -> _Partida:
        """Partida del capítulo para esa clave (la crea con el siguiente código si no existe)."""
        if key not in index:
            n = len(chapters[chap]) + 1
            p = _Partida(f"{chap}.{n:03d}", unit, summary, text)
            chapters[chap].append(p)
            index[key] = p
        return index[key]

    # --- conductos según la medición UNE (rectangular m², circular/oval ml)
    from .insulation import DOUBLE_WALL, UNIONS
    dtype = getattr(settings, "duct_type", "sin_aislar") if settings else "sin_aislar"
    une = getattr(res, "une", None)
    for pc in (une.pieces if une else []):
        seg = _seg_of(res, pc.ref)
        mat = seg.material if seg else "?"
        t_flex = None
        if mat == "flexible":            # injerto de la derivación al flexible: la boca es de chapa, no flexible
            mat = "galvanizado"
            from . import fabrication as fab
            from .data import load_config
            d = seg.section.a if seg.section is not None else 0.0
            t_nom, _src = fab.round_thickness(d, getattr(settings, "signed_pressure", 0.0), spiral=True)
            t_flex = fab.commercial(t_nom, load_config()["sheet"]["commercial_thickness"]) if t_nom else None
        t = t_flex if t_flex is not None else (seg.thickness if seg else None)
        e_ins = 0.0 if t_flex is not None else (seg.insulation_mm if seg else 0.0)
        esp = f"e={t:.2f} mm".replace(".", ",") if t is not None else "espesor PENDIENTE"
        rc = getattr(seg, "reinforcement_code", "") if seg else ""
        if rc and t is not None:
            esp += f" con refuerzo SMACNA clase {rc}"          # partida aparte: lleva perfiles de refuerzo
        ei = f"{e_ins:g}".replace(".", ",")
        # tipo de conducto en la partida (lo ve el cliente: sin notas internas)
        if dtype == "doble_pared":
            dw = DOUBLE_WALL.get(settings.double_wall, settings.double_wall)
            kind_s = f" pared doble {dw}"
            kind_t = (f" de pared doble preaislado ({dw}, {UNIONS.get(settings.union, settings.union)}) "
                      f"con {ei} mm de aislamiento entre chapas")
            tkey = ("DP", settings.double_wall, settings.union, round(e_ins, 1))
        elif dtype == "aislado_interior":
            kind_s = f" aislado interior {ei} mm"
            kind_t = f" aislado por dentro con espuma elastomérica de {ei} mm"
            tkey = ("AI", round(e_ins, 1))
        else:
            kind_s = kind_t = ""
            tkey = ()
        note = " (mínimo 1 m² UNE)" if pc.unit == "m2" and pc.s > pc.s_formula + 1e-9 else \
               " (mínimo 1 ml UNE)" if pc.unit == "ml" and pc.s > pc.s_formula + 1e-9 else ""
        comment = f"{pc.ref} {pc.kind} {pc.size} L={pc.length:.2f} m{note}".replace(".", ",")
        if pc.unit == "m2":
            p = partida("RA1", ("R", mat, t, rc, crit) + tkey, "m2",
                        f"Conducto rectangular{kind_s} chapa {mat} {esp}",
                        f"Conducto rectangular{kind_t} de chapa {mat}, {esp}, medido por piezas según "
                        f"UNE 100716:2012 (S = 2(A+B)·(L+UT), mínimo 1 m² por pieza), incluso "
                        f"uniones, piezas especiales, sellado y pequeño material. {crit[:1].upper() + crit[1:]}.")
        else:
            main = _main_size(pc.size)
            shape = "oval" if "oval" in main else "circular"
            p = partida("RA2", ("C", mat, shape, main, t, crit) + tkey, "ml",
                        f"Conducto {shape} helicoidal{kind_s} {mat} {main} {esp}",
                        f"Conducto {shape} helicoidal{kind_t} de chapa {mat}, {main}, medido por piezas "
                        f"según UNE 100717:2013 (metros lineales; codos por generatriz exterior, "
                        f"te L1+L2+Ø/2, mínimo 1 ml por pieza), {esp}, incluso uniones y sellado. "
                        f"{crit[:1].upper() + crit[1:]}.")
            d = _diam(main)
            incl = " Codos, tes y reducciones incluidos por la longitud equivalente UNE 100717 (criterio RedAire)."
            if tarifa and d and dtype in ("doble_pared", "aislado_interior"):
                pr = tarifa.insulated_tube(dtype, d, e_ins, settings.double_wall, settings.union)
                if pr is not None:
                    if dtype == "doble_pared":
                        v = {"galva_galva": "G", "inox_galva": "I", "inox_inox": "X"}.get(settings.double_wall, "D")
                        code = f"{pre}D{v}{'M' if settings.union == 'manguitos' else 'R'}{pr.row.replace('-', '')}"
                        desc = f"Tubo pared doble {DOUBLE_WALL.get(settings.double_wall, '')} Ø{pr.row.replace('-', '/')}"
                    else:
                        code = f"{pre}AI{pr.table[-2:]}{d:.0f}"
                        desc = f"Tubo aislado interior espuma {pr.table[-2:]} mm Ø{d:.0f}"
                    _price(p, tarifa, recursos, code, "ml", desc, pr, incl)
            elif tarifa and d and mat == tarifa.material:
                pr = tarifa.tube(d, t)
                if pr is not None:
                    e = f"{pr.thickness:g}".replace(".", ",")
                    _price(p, tarifa, recursos, f"{pre}T{d:.0f}E{round(pr.thickness * 10):02d}", "ml",
                           f"Tubo helicoidal {mat} Ø{d:.0f} e={e} mm", pr, incl)
        p.lines.append((circ, comment, round(pc.s, 2)))

    # --- conexiones flexibles a difusores (core/flexible.py): ml por conexión y un manguito cada una
    ins_flex = dtype not in ("sin_aislar",)
    for fx in getattr(res, "flex", []) or []:
        d = fx["d"]
        dl = f"Ø{d:.0f}"
        p = partida("RA2", ("FLEX", d, ins_flex), "ml",
                    f"Conducto flexible{' aislado' if ins_flex else ''} {dl}",
                    f"Conducto flexible{' aislado térmicamente' if ins_flex else ''} {dl} según UNE-EN 13180, "
                    "para conexión de la red con el difusor, instalado totalmente desplegado, con curvas de "
                    "radio igual o mayor que su diámetro y longitud no mayor de 1,5 m por conexión (RITE "
                    "IT 1.3.4.2.10.3), incluso abrazaderas, cinta y pequeño material.")
        p.lines.append((circ, f"{fx['terminal']} {dl} L={fx['m']:.2f} m".replace(".", ","), round(fx["m"], 2)))
        corona = _lleva_corona(res, (fx.get("tramos") or [None])[0])
        if dtype == "climaver" and corona:   # manual CLIMAVER 3.3: zapato con tapa y manguito corona de chapa
            pm = partida("RA2", ("MCOR", d), "ud", f"Manguito corona {dl}",
                         f"Manguito corona de chapa galvanizada {dl} con garras dobladas hacia el interior, en la "
                         "tapa del zapato del conducto CLIMAVER, para la conexión del flexible del difusor (manual "
                         "de montaje CLIMAVER, 3.3), incluso cinta CLIMAVER y sellado.")
        else:
            pm = partida("RA2", ("MFLEX", d), "ud", f"Manguito para flexible {dl}",
                         f"Manguito de unión de conducto flexible {dl} con la derivación de chapa, incluso "
                         "abrazadera y sellado.")
        if tarifa:
            _price(pm, tarifa, recursos, f"{pre}MF{d:.0f}", "ud", f"Manguito fibra/biflex Ø{d:.0f}",
                   tarifa.piece("manguito_flexible", d))
        pm.lines.append((circ, f"{fx['terminal']}", 1.0))

    # --- conexión a máquina (manual de montaje CLIMAVER 3.1): marco de PERFIVER H atornillado al bastidor
    mm = getattr(res, "machine_mouth", None)
    if mm and dtype == "climaver":
        pp = partida("RA2", ("PERFH", 0), "ml", "Perfil PERFIVER H en conexión a máquina",
                     "Perfil de aluminio PERFIVER H en el perímetro de la boca del equipo para la conexión del "
                     "conducto CLIMAVER, fijado al bastidor con tornillos rosca chapa o remaches (dos junto a los "
                     "extremos y el resto cada 15-20 cm) y sellado con cinta CLIMAVER (manual de montaje CLIMAVER, "
                     "3.1), incluso pequeño material.")
        pp.lines.append((circ, f"boca {mm['size']}", round(mm["perimetro_m"], 2)))

    # --- registros de inspección y limpieza (core/registros.py, UNE-EN 12097): ud por medida y aislamiento
    for rg in getattr(res, "registros", []) or []:
        if not rg.a:
            continue
        ins = bool(rg.insulated)
        if dtype == "climaver":
            p = partida("RA8", ("REGCV", rg.a, rg.b), "ud",
                        f"Puerta de acceso en conducto de lana mineral {rg.size} mm",
                        f"Puerta de acceso de inspección y limpieza en conducto de panel de lana mineral, con "
                        f"abertura de {rg.a:.0f}x{rg.b:.0f} mm como mínimo según UNE-EN 12097, ventana cortada en el "
                        "panel con perfil en H en el canto y tapa del mismo panel sellada con cinta de aluminio, "
                        "de apertura fácil y cierre estanco, según el manual de montaje del fabricante, apta para "
                        "limpieza con cepillos no metálicos (UNE-EN 13403), incluso pequeño material.")
            p.lines.append((circ, f"{rg.id} {rg.seg} {rg.duct}".strip(), 1.0))
            continue
        p = partida("RA8", ("REG", rg.a, rg.b, ins), "ud",
                    f"Registro de inspección y limpieza {rg.size} mm{' aislado' if ins else ''}",
                    f"Registro de inspección y limpieza de conducto con abertura oval o rectangular de "
                    f"{rg.a:.0f}x{rg.b:.0f} mm como mínimo según UNE-EN 12097, de apertura fácil y cierre "
                    "estanco con la misma clase de estanquidad y resistencia que la red"
                    + (", con tapa aislada que mantiene la continuidad del aislamiento" if ins else "")
                    + ", con tornillería o remaches que no dificulten la limpieza (sin elementos "
                    "puntiagudos a menos de 1 m del registro), incluso refuerzo del conducto, junta y "
                    "pequeño material.")
        p.lines.append((circ, f"{rg.id} {rg.seg} {rg.duct}".strip(), 1.0))

    # --- CLIMAVER: m² por la cara exterior (UNE 92315 según el manual de Isover)
    if dtype == "climaver":
        from . import climaver as cv
        pr = cv.product(settings.climaver)
        e = f"{pr['e']:g}"
        p = partida("RA1", ("CV", settings.climaver, crit), "m2",
                    f"Conducto {pr['label']} {e} mm",
                    f"Conducto rectangular autoportante de panel de lana de vidrio {pr['label']} de {e} mm, "
                    f"reacción al fuego {pr['fire']}, construido en obra, medido por la cara exterior"
                    + (" según UNE 92315:2022" if settings.ins_measure == "une92315" else " entre ejes")
                    + ", incluso piezas especiales, cinta y cola {pr['label'].split()[0]}, refuerzos y "
                    f"pequeño material. {crit[:1].upper() + crit[1:]}.")
        for sr in sorted(res.segments.values(), key=lambda s: int(s.id[1:]) if s.id[1:].isdigit() else 0):
            if sr.climaver_m2 <= 0:
                continue
            p.lines.append((circ, f"{sr.id} {sr.section.label()} L={sr.length:.2f} m".replace(".", ","),
                            round(sr.climaver_m2, 2)))
            p.panel = getattr(p, "panel", 0.0) + sr.panel_m2
        for ln in getattr(res, "ins_lines", []):
            sr = res.segments[ln.seg]
            p.lines.append((circ, f"{ln.ref} {ln.kind} (UNE 92315)", round(ln.m2, 2)))
            p.panel = getattr(p, "panel", 0.0) + ln.m2 * (sr.panel_m2 / sr.climaver_m2 if sr.climaver_m2 else 1.0)
        panels = getattr(tarifa, "panels", None) if tarifa else None
        price = panels.panel(settings.climaver) if panels else None
        if price is not None and p.total > 0:
            waste = float(getattr(settings, "panel_waste_pct", 0.0) or 0.0)
            code = f"{panels.fabricante[:3].upper()}CV{settings.climaver.upper().replace('_', '')}"[:MAX_CODE]
            rend = round(p.panel / p.total * (1 + waste / 100), 4)
            how = ("por la cara exterior con piezas (UNE 92315:2022)" if settings.ins_measure == "une92315"
                   else "por la cara exterior entre ejes, sin piezas")
            w = f"{waste:g}".replace(".", ",")
            if code not in recursos:
                recursos[code] = _Recurso(
                    code, "m2", f"Panel {pr['label']} {e} mm {panels.fabricante}", price.pvp,
                    f"Panel {pr['label']} {e} mm ({price.note}). PVP {panels.source('climaver')}; el descuento "
                    f"va como factor (1 - dto) en la descomposición. Rendimiento = m² de panel (perímetro "
                    f"interior + {'30' if pr['e'] >= 40 else '20'} cm de pliegues y solapa, manual CLIMAVER) por "
                    f"m² medido {how}, más {w} % de merma (criterio; el manual recomienda 10-15 % en piezas "
                    f"irregulares). Cola y soportes sin valorar en esta partida.")
            p.decomp = [(code, panels.factor, rend)]
            tp = panels.tape(cv.TAPE.get(settings.climaver, "360"))
            if tp is not None:
                tcode = f"{panels.fabricante[:3].upper()}CINTA{tp.row.upper()}"[:MAX_CODE]
                if tcode not in recursos:
                    recursos[tcode] = _Recurso(
                        tcode, "ud", f"{tp.note.split(',')[0]} {panels.fabricante}", tp.pvp,
                        f"{tp.note}. PVP {panels.source('cinta')}; descuento como factor. Rendimiento: "
                        f"{cv.TAPE_M_PER_M2:g} m de cinta por m² de conducto (criterio tomado de la partida de "
                        f"CYPE «Conducto de lana mineral») entre los m del rollo.".replace(".5 m", ",5 m"))
                p.decomp.append((tcode, panels.factor, round(cv.TAPE_M_PER_M2 / 50, 4)))

    # --- aislamiento exterior (m² por la cara exterior del aislamiento, UNE 92315:2022 cap. 4)
    from .insulation import MATERIALS
    st_ = settings
    ins_by_seg = {}
    for ln in getattr(res, "ins_lines", []):
        ins_by_seg.setdefault(ln.seg, []).append(ln)
    for sr in sorted(res.segments.values(), key=lambda s: int(s.id[1:]) if s.id[1:].isdigit() else 0):
        if sr.insulation_m2 <= 0:
            continue
        mat = getattr(st_, "insulation_material", "") if st_ else ""
        lab = MATERIALS.get(mat, {}).get("label", mat or "aislamiento")
        e = f"{sr.insulation_mm:g}".replace(".", ",")
        p = partida("RA7", ("AIS", mat, round(sr.insulation_mm, 1)), "m2",
                    f"Aislamiento de conducto {lab.lower()} e={e} mm",
                    f"Aislamiento térmico exterior de conducto con {lab.lower()} de {e} mm de espesor, "
                    f"medido por la cara exterior del aislamiento "
                    + ("según UNE 92315:2022" if getattr(st_, "ins_measure", "une92315") == "une92315"
                       else "entre ejes") + ", incluso solapes, "
                    "cinta de sellado y remates. Espesor según RITE IT 1.2.4.2.2.")
        p.lines.append((circ, f"{sr.id} {sr.section.label()} L={sr.length:.2f} m".replace(".", ","),
                        round(sr.insulation_m2, 2)))
        for ln in ins_by_seg.get(sr.id, []):
            p.lines.append((circ, f"{ln.ref} {ln.kind} (UNE 92315)", round(ln.m2, 2)))

    # --- terminales
    for t in sorted(res.terminals.values(), key=lambda t: t.id):
        if t.model != "manual" and t.size:
            p = partida("RA3", ("T", t.model, t.size), "ud", f"{t.model} {t.size}",
                        f"Terminal {t.model} medida {t.size}, según catálogo del fabricante, "
                        f"incluso conexión a conducto y regulación.")
        else:
            p = partida("RA3", ("T", "manual"), "ud", "Rejilla/difusor (modelo a definir)",
                        "Terminal de impulsión/retorno sin modelo de catálogo asignado en RedAire: "
                        "definir modelo y medida antes de valorar.")
        p.lines.append((circ, f"{t.name} Q={t.q:.0f} m3/h", 1.0))

    # --- compuertas (ud), por tipo y sección
    for f in sorted(res.fittings.values(), key=lambda f: f.id):
        if f.kind != "adicional" or f.subtype in ("", "genérica"):
            continue
        lab = f.size_in or "?"
        mdl = next((x for x in (f.detail or "").split(": ") if x.startswith("KOOLAIR FD")), "")
        p = partida("RA6", ("D", f.subtype, lab, mdl), "ud", f"{f.subtype.capitalize()} {lab}" + (f" {mdl}" if mdl else ""),
                    f"{f.subtype.capitalize()} para conducto {lab}"
                    + (f", {mdl} (EN 15650, hasta EI 120 S según su instalación)" if mdl else
                       ", según catálogo del fabricante") + " "
                    "(pérdida de carga de cálculo " + (f"{f.dp:.1f} Pa" if f.dp is not None else "PENDIENTE")
                    + "), incluso montaje y conexión.")
        d = _diam(lab)
        if tarifa and d and f.subtype == "regulación":
            _price(p, tarifa, recursos, f"{pre}CR{d:.0f}", "ud", f"Compuerta de regulación Ø{d:.0f}",
                   tarifa.piece("compuerta", d))
        p.lines.append((circ, f"{f.detail} nudo {f.node} Q={f.q_in:.0f} m3/h", 1.0))

    # --- soportación (circular SMACNA IG C-10; rectangular SMACNA DCS 5-1M/5-3M), UNE-EN 12236
    from .fabrication import hanger_text
    for s in sorted(res.segments.values(), key=lambda s: int(s.id[1:]) if s.id[1:].isdigit() else 0):
        if s.hangers:
            lab = s.section.label() if s.section else "?"
            info = s.hanger_info or {}
            rect = bool(s.section) and s.section.shape == "rectangular"
            if info.get("climaver"):
                from .climaver import support_text
                key = ("SCV", lab, info["spacing"])
                summ = f"Soporte CLIMAVER conducto {lab}"
                txt = support_text(lab, info) + " (manual de montaje CLIMAVER), incluso anclaje."
            elif rect:
                key = ("S", lab, str(s.hanger_rod), info.get("trapeze_key"))
                summ = f"Soporte trapecio conducto {lab}"
                txt = (hanger_text(lab, info) + ". Tamaños según SMACNA HVAC Duct Construction Standards "
                       "2005 tablas 5-1M y 5-3M; anclaje, varillas y perfil comprobados según UNE-EN 12236 "
                       "(coeficientes 3 y 1,5, flecha ≤ 0,4 %). Incluso anclaje y tornillería.")
            else:
                key = ("S", lab, str(s.hanger_rod))
                summ = f"Cuelgue conducto {lab} varilla {s.hanger_rod} mm"
                txt = (f"Cuelgue para conducto {lab} con varilla roscada de {s.hanger_rod} mm, "
                       f"separación según SMACNA Inspection Guide Tabla C-10; anclaje según UNE-EN 12236.")
            p = partida("RA4", key, "ud", summ, txt)
            d = _diam(lab)
            if tarifa and d:
                _price(p, tarifa, recursos, f"{pre}AB{d:.0f}", "ud", f"Abrazadera simple Ø{d:.0f}",
                       tarifa.piece("abrazadera", d),
                       " Varilla roscada y anclaje: sin precio en la tarifa, valorar aparte.")
            p.lines.append((circ, f"{s.id} L={s.length:.2f} m".replace(".", ","), float(s.hangers)))


CHAPTER_NAMES = {
    "RA1": "Conductos rectangulares",
    "RA2": "Conductos circulares y ovales (UNE 100717)",
    "RA3": "Rejillas y difusores",
    "RA4": "Soportación",
    "RA5": "Equipos",
    "RA6": "Compuertas",
    "RA8": "Registros de inspección y limpieza",
    "RA7": "Aislamiento de conductos",
}


def _m_lines(p: _Partida) -> str:
    """Campo de líneas de ~M: tipo\\comentario\\uds\\largo\\ancho\\alto\\ por línea.

    Con un solo circuito sin etiqueta, líneas simples. Si no, por cada circuito: cabecera (solo
    comentario), sus líneas y un subtotal parcial (tipo 1).
    """
    groups = p.by_circuit()
    plain = len(groups) == 1 and not next(iter(groups))
    out = []
    for circ, lines in groups.items():
        if not plain:
            out.append(f"\\{_clean(circ) or 'Sin circuito'}\\\\\\\\\\")
        out += [f"\\{_clean(cm)}\\1\\{_num(q)}\\\\\\" for cm, q in lines]
        if not plain:
            out.append(f"1\\Subtotal {_clean(circ) or 'sin circuito'}\\\\\\\\\\")
    return "".join(out)


def to_bc3(res, title: str = "Red de conductos", settings=None, date: Optional[_dt.date] = None,
           equipment=None, tarifa=None) -> str:
    """Texto BC3 completo de una red o de varias (sin codificar; ver write_bc3).

    ``res``: un Result, o una lista de (Result, Settings) para exportar varios circuitos juntos.
    ``equipment``: lista de (RecoveryResult, etiqueta) para el capítulo RA5 Equipos.
    ``tarifa``: core.tarifa.Tarifa para valorar a PVP con descuento visible (None = sin precios).
    """
    date = date or _dt.date.today()
    d = date.strftime("%d%m%y")
    recursos: Dict[str, _Recurso] = {}
    chapters = build_partidas(res, settings, equipment, tarifa, recursos)
    title = _clean(title) or "Red de conductos"
    out = [f"~V|RedAire|FIEBDC-3/2002|RedAire {__version__}|{title}|ANSI|",
           "~K|\\2\\2\\3\\2\\2\\2\\2\\EUR\\|0|",
           f"~C|RAIZ##||{title}|0|{d}|0|",
           "~D|RAIZ##|" + "".join(f"{c}#\\1\\1\\" for c in chapters) + "|",
           "~T|RAIZ##|Mediciones generadas por RedAire (FreeCAD).|"]
    for c, parts in chapters.items():
        out.append(f"~C|{c}#||{CHAPTER_NAMES[c]}|0|{d}|0|")
        out.append(f"~D|{c}#|" + "".join(f"{p.code}\\1\\{_num(p.total)}\\" for p in parts) + "|")
        for p in parts:
            assert len(p.code) <= MAX_CODE, p.code
            out.append(f"~C|{p.code}|{p.unit}|{_clean(p.summary)}|{'' if p.decomp else 0}|{d}|0|")
            if p.decomp:
                out.append(f"~D|{p.code}|" + "".join(f"{c}\\{_num(fa)}\\{_num(r)}\\" for c, fa, r in p.decomp) + "|")
            if p.text:
                out.append(f"~T|{p.code}|{_clean(p.text)}|")
            out.append(f"~M|{c}#\\{p.code}||{_num(p.total)}|{_m_lines(p)}|")
    for r in recursos.values():          # recursos de fabricante: material (tipo 3) a PVP
        out.append(f"~C|{r.code}|{r.unit}|{_clean(r.summary)}|{_num(r.pvp)}|{d}|3|")
        out.append(f"~T|{r.code}|{_clean(r.text)}|")
    return "\r\n".join(out) + "\r\n"


def write_bc3(res, path: str, title: str = "Red de conductos", settings=None, equipment=None,
              tarifa=None) -> int:
    """Escribe el BC3 en Windows-1252 (lo que espera Presto). Devuelve el nº de partidas."""
    text = to_bc3(res, title, settings, equipment=equipment, tarifa=tarifa)
    with open(path, "w", encoding="cp1252", errors="replace", newline="") as f:
        f.write(text)
    return sum(len(v) for v in build_partidas(res, settings, equipment).values())


def _lleva_corona(res, sid) -> bool:
    """CLIMAVER: el flexible sale de la tapa de un zapato con manguito corona (manual 3.3); no si sale de una
    transformación de chapa (zapato que no cabe o final del principal que sigue en circular)."""
    into = {x.n_to: k for k, x in res.segments.items()}
    seen = set()
    while sid and sid not in seen:
        seen.add(sid)
        f = next((f for f in res.fittings.values() if f.kind == "derivacion" and f.seg_out == sid), None)
        if f is not None:
            return f.subtype == "zapato" and "manguito corona" in (f.detail or "")
        s = res.segments.get(sid)
        if s is not None and s.section is not None and s.section.shape == "rectangular":
            return True                         # sale directamente del conducto CLIMAVER: tapa y manguito corona
        if s is not None and s.section is not None and s.section.shape == "circular" and \
                getattr(s, "material", "") != "flexible":
            return False                        # sale de un conducto circular de chapa
        sid = into.get(s.n_from) if s is not None else None
    return False
